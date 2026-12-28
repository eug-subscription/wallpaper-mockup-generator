"""SAM 3 wall segmentation on fal.ai (RENDER_ENGINE §3.3, HANDOVER §14 item 2).

As tested on 7 Dec 2026: `fal-ai/sam-3/image` takes one text prompt per request, accepts the photo as a data URI,
and with `sync_mode` returns each mask inline as a black-and-white PNG at the input size, with a score. An absent
object returns no masks. `X-Fal-Store-IO: 0` asks fal not to keep the request, so neither the photo nor the masks
are stored on fal's servers or public CDN. fal reports no cost per request, so `meter` gets the listed price. `allow` is
asked before each request, as in engine/ai/kie.py.
"""

import base64
import json
import logging
import threading
import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import cv2
import httpx
import numpy as np

from engine.imaging import content_hash, data_uri, decode, encode, resize_long_side

ENDPOINT = "https://fal.run/fal-ai/sam-3/image"
SEGMENT_MAX_SIDE = 2048
USD_PER_REQUEST = 0.005  # fal.ai's price for sam-3/image (HANDOVER §14 item 2)

log = logging.getLogger(__name__)


@dataclass
class Mask:
    score: float
    mask: np.ndarray  # H×W bool at the segmented image's size


class SegmentError(RuntimeError):
    pass


class FalSam3:
    def __init__(
        self,
        fal_key: str,
        cache_dir: Path | None = None,
        client: httpx.Client | None = None,
        attempts: int = 3,
        max_side: int = SEGMENT_MAX_SIDE,
        sleep=time.sleep,
        meter: Callable[[dict], None] | None = None,
        allow: Callable[[], None] | None = None,
    ):
        if not fal_key:
            raise SegmentError("FAL_KEY is not set")
        self._key = fal_key
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self._http = client or httpx.Client(timeout=httpx.Timeout(120.0, connect=15.0))
        self._attempts = attempts
        self.max_side = max_side
        self._sleep = sleep
        self._meter = meter
        self._allow = allow or (lambda: None)
        self.stats: Counter = Counter()  # requests actually made (not cached)
        self._lock = threading.Lock()

    def segment(self, image: np.ndarray, prompt: str, max_masks: int = 5) -> list[Mask]:
        """Masks for one text prompt, best first, at the size of `image` resized to max_side."""
        small = resize_long_side(image, self.max_side)
        jpg = encode(small, ".jpg", 92)
        key = content_hash("sam3", prompt, str(max_masks), jpg)
        if self.cache_dir and (p := self.cache_dir / f"{key}.npz").is_file():
            with np.load(p) as z:
                return [Mask(float(s), m) for s, m in zip(z["scores"], z["masks"], strict=True)]
        self._allow()
        body = {
            "image_url": data_uri(jpg),
            "prompt": prompt,
            "apply_mask": False,
            "sync_mode": True,
            "return_multiple_masks": True,
            "max_masks": max_masks,
            "include_scores": True,
            "output_format": "png",
        }
        with self._lock:
            self.stats["sam3"] += 1
        out, request_id = self._call(body)
        if self._meter:
            self._meter(
                {
                    "provider": "fal",
                    "kind": "segment",
                    "model": "sam-3",
                    "credits": None,
                    "usd": USD_PER_REQUEST,
                    "ref": request_id,
                }
            )
        masks = []
        scores = out.get("scores") or []
        for i, m in enumerate(out.get("masks", [])):
            url = m["url"]
            raw = decode(
                _payload(url) if url.startswith("data:") else self._http.get(url).content, cv2.IMREAD_GRAYSCALE
            )
            if raw.shape[:2] != small.shape[:2]:
                raw = cv2.resize(raw, (small.shape[1], small.shape[0]), interpolation=cv2.INTER_NEAREST)
            masks.append(Mask(float(scores[i]) if i < len(scores) else 0.0, raw > 127))
        masks.sort(key=lambda x: -x.score)
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            np.savez_compressed(
                self.cache_dir / f"{key}.npz",
                scores=np.array([m.score for m in masks], np.float32),
                masks=np.array([m.mask for m in masks], bool).reshape(len(masks), *small.shape[:2]),
            )
        return masks

    def segment_many(self, image: np.ndarray, prompts: list[str], workers: int = 4) -> dict[str, list[Mask]]:
        with ThreadPoolExecutor(workers) as ex:
            return dict(zip(prompts, ex.map(lambda p: self.segment(image, p), prompts), strict=True))

    def _call(self, body: dict) -> tuple[dict, str | None]:
        """The answer and fal's request id."""
        last = ""
        for attempt in range(1, self._attempts + 1):
            t0 = time.perf_counter()
            try:
                r = self._http.post(
                    ENDPOINT, json=body, headers={"Authorization": f"Key {self._key}", "X-Fal-Store-IO": "0"}
                )
            except httpx.TransportError as e:
                last = type(e).__name__
                log.warning("fal sam-3 failed (%s), attempt %d", last, attempt)
            else:
                log.info("fal sam-3 %r -> HTTP %d in %.1f s", body["prompt"], r.status_code, time.perf_counter() - t0)
                if r.status_code == 200:
                    return r.json(), r.headers.get("x-fal-request-id")
                last = f"HTTP {r.status_code}: {r.text[:200]}"
                if r.status_code < 500 and r.status_code != 429:
                    raise SegmentError(f"fal sam-3: {last}")
            if attempt < self._attempts:
                self._sleep(2 ** (attempt - 1))
        raise SegmentError(f"fal sam-3: {last} (after {self._attempts} attempts)")


def _payload(uri: str) -> bytes:
    return base64.b64decode(uri.split(",", 1)[1])


def save_masks(masks: dict[str, list[Mask]], path: Path) -> None:
    """Store a segmentation result (e.g. as a test fixture): one PNG per mask plus scores.json."""
    path.mkdir(parents=True, exist_ok=True)
    index = {}
    for prompt, ms in masks.items():
        index[prompt] = []
        for i, m in enumerate(ms):
            name = f"{prompt.replace(' ', '_')}_{i}.png"
            cv2.imwrite(str(path / name), m.mask.astype(np.uint8) * 255)
            index[prompt].append({"file": name, "score": m.score})
    (path / "scores.json").write_text(json.dumps(index, indent=1))


class StoredSegmenter:
    """Serves masks saved by save_masks (golden test, offline runs)."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.index = json.loads((self.path / "scores.json").read_text())

    def segment_many(self, image: np.ndarray, prompts: list[str], workers: int = 4) -> dict[str, list[Mask]]:
        out = {}
        for p in prompts:
            out[p] = [
                Mask(e["score"], cv2.imread(str(self.path / e["file"]), cv2.IMREAD_GRAYSCALE) > 127)
                for e in self.index.get(p, [])
            ]
        return out
