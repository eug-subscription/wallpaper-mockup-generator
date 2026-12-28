"""Per-mockup record of every model result, replayed when the mockup is prepared again (RENDER_ENGINE §3.8).

The shared caches (engine/ai, engine/prep/segment) key each call on the exact bytes of its input image. That isn't
stable: OpenCV's resize gives slightly different pixels on arm64 and x86_64, so a mockup prepared on the owner's Mac
missed every cached call on the server, and an AI step that misses can come back different (a new plate, a new
key). A fix must change only what the admin fixed, so each mockup keeps its own record in DATA_DIR/mockups/<id>/
record/: results keyed on what was asked (the prompt, instruction, schema, size, attempt), not on the image bytes.

A record is reused only for essentially the same image: each holds a 64 px greyscale fingerprint of its input and
counts only when the new input's fingerprint is within FINGERPRINT_TOLERANCE levels on average (arm64 versus x86_64
differ by about 1; a different photo or a different plate by far more). A miss calls through to the wrapped
provider, which still has its own content-hash cache, and records the answer. The app keeps edited photos here alone,
not in that cache too (worker/jobs.py, 28 Dec 2026).

So preparing again never changes the plate. When the admin asks for a new one (new_plate), the record forgets the
plates and everything made from them, and numbers the next plates past those already asked for.
"""

import io
import json
from pathlib import Path

import cv2
import numpy as np

from engine.imaging import content_hash, decode, encode, gray
from engine.prep.plate import PLATE_ASKS
from engine.prep.segment import Mask

FIRST_PLATE = "first_plate.txt"
FINGERPRINT_SIDE = 64
FINGERPRINT_TOLERANCE = 3.0  # mean absolute difference, 0-255 levels


def fingerprint(image: np.ndarray) -> np.ndarray:
    return cv2.resize(gray(image), (FINGERPRINT_SIDE, FINGERPRINT_SIDE), interpolation=cv2.INTER_AREA)


class Record:
    def __init__(self, directory: Path):
        self.directory = Path(directory)
        self.hits = 0
        self.misses = 0

    def get(self, key: str, image: np.ndarray, suffix: str) -> Path | None:
        data, fp = self.directory / f"{key}{suffix}", self.directory / f"{key}.fp.png"
        if data.is_file() and fp.is_file():
            stored = cv2.imread(str(fp), cv2.IMREAD_GRAYSCALE)
            if (
                stored is not None
                and np.abs(stored.astype(np.float32) - fingerprint(image)).mean() <= FINGERPRINT_TOLERANCE
            ):
                self.hits += 1
                return data
        self.misses += 1
        return None

    def put(self, key: str, image: np.ndarray, suffix: str, data: bytes) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        (self.directory / f"{key}{suffix}").write_bytes(data)
        cv2.imwrite(str(self.directory / f"{key}.fp.png"), fingerprint(image))

    def first_plate(self) -> int:
        """The number (edit_image's `variant`) of the first plate to ask for: 0 until the admin asks for a new one."""
        f = self.directory / FIRST_PLATE
        return int(f.read_text()) if f.is_file() else 0

    def new_plate(self) -> None:
        """Forget the plates, the keys painted on them and their SAM masks; the descriptions of the photo stay. The
        next plates get numbers not asked for yet, so the shared cache can't answer with an old one either."""
        first = self.first_plate() + PLATE_ASKS
        self.directory.mkdir(parents=True, exist_ok=True)
        (self.directory / FIRST_PLATE).write_text(str(first))
        edits = [f for f in self.directory.glob("*.png") if not f.name.endswith(".fp.png")]
        for f in [*edits, *self.directory.glob("*.npz")]:
            f.unlink()
            f.with_name(f"{f.stem}.fp.png").unlink(missing_ok=True)


class RecordedAI:
    """An AIProvider that replays this mockup's recorded answers (engine/ai/base.py)."""

    def __init__(self, inner, record: Record):
        self.inner, self.record = inner, record

    def describe(self, image: np.ndarray, prompt: str, schema: dict) -> dict:
        key = content_hash("describe", prompt, json.dumps(schema, sort_keys=True))
        if path := self.record.get(key, image, ".json"):
            return json.loads(path.read_text())
        result = self.inner.describe(image, prompt, schema)
        self.record.put(key, image, ".json", json.dumps(result).encode())
        return result

    def edit_image(self, image: np.ndarray, instruction: str, size: str = "4K", variant: int = 0) -> np.ndarray:
        key = content_hash("edit", instruction, size, str(variant))
        if path := self.record.get(key, image, ".png"):
            return decode(path.read_bytes())
        out = self.inner.edit_image(image, instruction, size, variant=variant)
        self.record.put(key, image, ".png", encode(out, ".png"))
        return out


class RecordedSegmenter:
    """A segmenter (SAM 3) that replays this mockup's recorded masks; only missing prompts are asked."""

    def __init__(self, inner, record: Record):
        self.inner, self.record = inner, record

    def segment_many(self, image: np.ndarray, prompts: list[str]) -> dict[str, list[Mask]]:
        out: dict[str, list[Mask]] = {}
        missing = []
        for p in prompts:
            if path := self.record.get(content_hash("sam3", p), image, ".npz"):
                with np.load(path) as z:
                    out[p] = [Mask(float(s), m) for s, m in zip(z["scores"], z["masks"], strict=True)]
            else:
                missing.append(p)
        if missing:
            for p, masks in self.inner.segment_many(image, missing).items():
                out[p] = masks
                self.record.put(content_hash("sam3", p), image, ".npz", _npz(masks))
        return {p: out[p] for p in prompts}


def _npz(masks: list[Mask]) -> bytes:
    buf = io.BytesIO()
    shape = masks[0].mask.shape if masks else (0, 0)
    np.savez_compressed(
        buf,
        scores=np.array([m.score for m in masks], np.float32),
        masks=np.array([m.mask for m in masks], bool).reshape(len(masks), *shape),
    )
    return buf.getvalue()
