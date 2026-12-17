"""The plate check inside the whole preparation, with a stand-in image model (RENDER_ENGINE §3.2, §3.5, §3.8): old
wallpaper between a plant's leaves isn't a changed room, a real change still is, a new plate is really new, and a wall
taller than its ceiling is flagged."""

import cv2
import numpy as np
import pytest

from engine.ai import AIError
from engine.prep import describe, pipeline
from engine.prep.fix import Fix
from engine.prep.pipeline import PLATE_ASKS, check_gaps, prepare_mockup
from engine.prep.plate import verify
from engine.prep.record import Record, RecordedAI, RecordedSegmenter
from engine.prep.segment import Mask

H, W = 600, 800
PAINT, PATTERN, LEAF = (205, 215, 222), (30, 45, 35), (60, 170, 110)


class Room:
    """A room with dark wallpaper, a white ceiling and a wooden floor, and a trailing plant that SAM masks as one blob.
    `photo` is the original; `clean` the image model's plate: light paint on the wall, also between the leaves."""

    def __init__(self):
        yy, xx = np.mgrid[:H, :W]
        rng = np.random.default_rng(1)
        self.ceiling, self.floor = yy < 60, yy >= 520
        self.leaves = np.zeros((H, W), bool)
        for x, y in rng.integers((420, 160), (620, 440), (70, 2)):
            self.leaves |= ((xx - x) / 11) ** 2 + ((yy - y) / 8) ** 2 < 1
        self.plant = (xx > 400) & (xx < 640) & (yy > 140) & (yy < 460)
        self.wall = ~self.ceiling & ~self.floor & ~self.plant  # as SAM sees it
        self.window = (xx > 680) & (yy > 150) & (yy < 400)
        self.wall &= ~self.window
        self.photo, self.clean = self._room(PATTERN), self._room(PAINT)
        self.gaps = self.plant & ~self.leaves

    def _room(self, wall):
        img = np.full((H, W, 3), wall, np.uint8)
        if wall == PATTERN:
            img[:, ::40] = img[::40] = (60, 90, 70)
        img[self.ceiling], img[self.floor], img[self.window] = (235, 235, 235), (70, 110, 150), (250, 240, 225)
        img[270:280, 680:] = (40, 70, 100)  # the window's bar
        img[self.leaves] = LEAF
        return img


class Sam:
    def __init__(self, room):
        self.masks = {"wall": room.wall, "ceiling": room.ceiling, "floor": room.floor, "plant": room.plant}
        self.masks["window"] = room.window
        self.asked = 0

    def segment_many(self, image, prompts):
        self.asked += len(prompts)
        return {p: [Mask(0.9, self.masks[p])] if p in self.masks else [] for p in prompts}


class Model:
    """describe, the plates in turn (by attempt number), and a key painted on whatever light wall the plate shows."""

    def __init__(self, plate, **descriptor):
        self.plate = plate
        self.descriptor = {"is_room_photo": True, "target_wall": "the back wall", "wall_has": ["wallpaper"]}
        self.descriptor |= {"visible_wall_width_in": 150} | descriptor
        self.plates, self.keys, self.described = [], [], 0

    def describe(self, image, prompt, schema):
        self.described += 1
        return dict(self.descriptor) if prompt == describe.PROMPT else {"paper_on": "the back wall", "surfaces": 1}

    def edit_image(self, image, instruction, size="4K", variant=0):
        if "chroma-key" not in instruction:
            self.plates.append(variant)
            return self.plate(variant)
        self.keys.append(variant)
        out = image.copy()
        y0, y1 = round(image.shape[0] * 60 / H), round(image.shape[0] * 520 / H)
        light = np.abs(image.astype(int) - PAINT).max(-1) < 25
        light[:y0] = light[y1:] = False
        out[light] = (255, 0, 255) if "magenta" in instruction else (0, 255, 0)
        return out


@pytest.fixture
def room(monkeypatch):
    monkeypatch.setattr(pipeline, "plate_size", lambda h, w: (w * 2, h * 2))  # a small plate, for speed
    return Room()


def boxed(img):
    """A real change away from the wall: something dark in the window."""
    out = img.copy()
    out[180:260, 720:780] = (20, 20, 20)
    return out


def _keep(room):
    g = round(0.03 * W)
    return ~cv2.dilate(room.wall.astype(np.uint8), np.ones((2 * g + 1,) * 2, np.uint8)).astype(bool)


def test_old_wallpaper_between_leaves_is_not_a_changed_room(room):
    keep = _keep(room)
    assert not verify(room.photo, room.clean, keep).ok  # what flagged the live mockup
    v, photo = check_gaps(room.photo, room.clean, keep, room.wall, room.plant)
    assert v.ok
    deep = cv2.erode(room.gaps.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    assert np.abs(photo[deep].astype(int) - PAINT).max() < 5  # its colours won't come back
    assert (photo[room.window] == room.photo[room.window]).all()


def test_a_real_change_still_fails(room):
    thing_in_plant = room.clean.copy()
    cv2.circle(thing_in_plant, (520, 300), 40, (40, 40, 190), -1)
    for changed in (boxed(room.clean), thing_in_plant):
        assert check_gaps(room.photo, changed, _keep(room), room.wall, room.plant) is None


def test_preparation_papers_between_the_leaves(room):
    ai = Model(lambda n: room.clean)
    p = prepare_mockup(room.photo, Sam(room), ai=ai)
    assert "plate_changed_room" not in p.issues and "key_failed" not in p.issues
    assert p.metrics["plate_gaps"] and ai.plates == [0, 1]
    assert set(ai.keys) == {1}  # a fresh key: one recorded on the smudged plate has nothing between the leaves
    deep = cv2.erode(room.gaps.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)
    deep = cv2.resize(deep.astype(np.uint8), (W * 2, H * 2), interpolation=cv2.INTER_NEAREST).astype(bool)
    assert p.plate[deep].mean() > 180  # no dark smudge of old wallpaper
    assert p.template.alpha[deep].mean() > 0.95


def test_a_retry_that_passes_is_kept_as_before(room):
    """A mockup already marked good keeps its plate: the gaps count only once both tries have failed."""
    smudged = np.where(room.gaps[..., None], room.photo, room.clean)  # leaves the old wall there, so it passes
    ai = Model(lambda n: smudged if n else room.clean)
    p = prepare_mockup(room.photo, Sam(room), ai=ai)
    assert "plate_changed_room" not in p.issues and not p.metrics["plate_gaps"]
    assert ai.plates == [0, 1] and 1 not in ai.keys  # its recorded key is replayed


def test_preparation_flags_a_changed_room_after_a_retry(room):
    ai = Model(lambda n: boxed(room.clean))
    p = prepare_mockup(room.photo, Sam(room), ai=ai)
    assert "plate_changed_room" in p.issues and p.state != "ready"
    assert ai.plates == [0, 1] and not p.metrics["plate_gaps"]


def test_a_new_plate_is_a_new_one_and_is_then_kept(room, tmp_path):
    ai, sam = Model(lambda n: boxed(room.clean) if n < PLATE_ASKS else room.clean), Sam(room)

    def prepare():
        record = Record(tmp_path / "record")
        return prepare_mockup(
            room.photo, RecordedSegmenter(sam, record), ai=RecordedAI(ai, record), first_plate=record.first_plate()
        )

    assert "plate_changed_room" in prepare().issues
    described, segmented = ai.described, sam.asked
    assert "plate_changed_room" in prepare().issues  # prepared again: the same plates, nothing asked
    assert (ai.plates, ai.described, sam.asked) == ([0, 1], described, segmented)
    Record(tmp_path / "record").new_plate()
    assert "plate_changed_room" not in prepare().issues
    assert ai.plates == [0, 1, PLATE_ASKS, PLATE_ASKS + 1]  # numbers the shared cache hasn't seen either
    assert ai.described == described and sam.asked == 2 * segmented  # the photo is the same; its masks are the plate's
    asked = len(ai.plates), len(ai.keys), sam.asked
    assert "plate_changed_room" not in prepare().issues  # and from now on the new plate is replayed
    assert (len(ai.plates), len(ai.keys), sam.asked) == asked


def test_a_ghosted_mockup_is_put_right_with_one_new_key(room, tmp_path, monkeypatch):
    """365 and 369: prepared again, the recorded plate and masks are replayed and the colours line up. Only the key is
    asked again, once: the recorded one was painted on the doubled outlines (Kitchen in California's wall edge)."""
    shifted = cv2.warpAffine(room.clean, np.float32([[1, 0, 0], [0, 1, 2]]), (W, H), borderMode=cv2.BORDER_REPLICATE)
    ai, sam = Model(lambda n: shifted), Sam(room)

    def prepare():
        record = Record(tmp_path / "record")
        return prepare_mockup(room.photo, RecordedSegmenter(sam, record), ai=RecordedAI(ai, record))

    with monkeypatch.context() as before:
        before.setattr(pipeline, "align", lambda photo, edited, keep: (photo, 0.0))
        ghosted = prepare()
    asked = ai.described, len(ai.plates), sam.asked
    assert ai.keys == [1]  # 1 for the gaps between the leaves (above); 2 is added for the drift
    p = prepare()
    assert (ai.described, len(ai.plates), sam.asked) == asked and ai.keys == [1, 3]
    prepare()
    assert (ai.described, len(ai.plates), sam.asked) == asked and ai.keys == [1, 3]  # and from then on it's free
    assert p.metrics["plate_drift"] == pytest.approx(4, abs=1)  # plate px, twice the photo's
    want = cv2.resize(shifted, (W * 2, H * 2), interpolation=cv2.INTER_CUBIC)
    bar = np.s_[520:580, 1500:1580]  # the window's bar, well away from the wall
    off = lambda q: np.abs(q.plate[bar].astype(int) - want[bar]).mean()  # noqa: E731
    assert off(p) < off(ghosted) / 2


def test_both_of_the_models_stretches_are_taken_out(room, tmp_path):
    """Kitchen in California: the model's copies of a 4:3 photo are 0.45% wider, the plate and the key alike."""
    room.plant = room.leaves = cabinet = np.zeros((H, W), bool)  # a plain wall and no plant, but a cabinet
    cabinet = cabinet.copy()
    cabinet[300:520, 60:200] = True
    room.wall = ~room.ceiling & ~room.floor & ~room.window & ~cabinet
    room.photo = room._room(PAINT)
    room.photo[cabinet] = (40, 60, 80)
    room.photo[320:500, 125:135] = (120, 150, 180)  # the gap between its doors, and a bar down the window: the key's
    room.photo[150:400, 735:745] = (40, 70, 100)  # stretch shows only away from its paint

    def stretch(img, k=1.00446):
        M = np.float64([[k, 0, (k - 1) / 2], [0, 1, 0]])
        return cv2.warpAffine(img, M, img.shape[1::-1], flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)

    class Stretching(Model):
        def edit_image(self, image, instruction, size="4K", variant=0):
            if "chroma-key" not in instruction:
                image = cv2.resize(image, (W * 2, H * 2), interpolation=cv2.INTER_CUBIC)
                self.plates.append(variant)
                return stretch(image)
            return stretch(super().edit_image(image, instruction, size, variant))

    class StretchedSam(Sam):  # it's shown the stretched plate
        def segment_many(self, image, prompts):
            out = super().segment_many(image, prompts)
            return {
                p: [Mask(m.score, stretch(m.mask.astype(np.uint8) * 255) > 127) for m in ms] for p, ms in out.items()
            }

    ai = Stretching(None, wall_has=[])
    record = Record(tmp_path / "record")
    prepare = lambda: prepare_mockup(  # noqa: E731
        room.photo, RecordedSegmenter(StretchedSam(room), record), ai=RecordedAI(ai, record)
    )
    p = prepare()
    assert p.metrics["plate_stretch"][0] == pytest.approx(0.45, abs=0.05) == p.metrics["key_stretch"][0]
    assert ai.keys == [4]  # a key painted on a stretched plate (0) isn't used
    want = cv2.resize(room.photo, (W * 2, H * 2), interpolation=cv2.INTER_CUBIC).astype(int)
    assert np.percentile(np.abs(p.plate - want), 99.5) < 12
    paper = p.template.alpha[500] > p.template.alpha.max() / 2  # beside the window, whose left side is at x = 681
    assert np.flatnonzero(~paper[1000:])[0] + 1000 == pytest.approx(681 * 2, abs=2)
    assert p.metrics["sharp_edges"] is True
    soft = prepare_mockup(
        room.photo, RecordedSegmenter(StretchedSam(room), record), ai=RecordedAI(ai, record), fix=Fix(soft_edges=True)
    )
    assert soft.metrics["sharp_edges"] is False
    assert ai.keys == [4] and len(ai.plates) == 1  # prepared again: free


def test_the_old_key_is_kept_when_a_new_one_fails(room, tmp_path, monkeypatch):
    shifted = cv2.warpAffine(room.clean, np.float32([[1, 0, 0], [0, 1, 2]]), (W, H), borderMode=cv2.BORDER_REPLICATE)

    class NoNewKey(Model):
        def edit_image(self, image, instruction, size="4K", variant=0):
            if "chroma-key" in instruction and variant == 3:
                self.keys.append(variant)
                raise AIError("refused")
            return super().edit_image(image, instruction, size, variant)

    ai, sam, record = NoNewKey(lambda n: shifted), Sam(room), Record(tmp_path / "record")
    p = prepare_mockup(room.photo, RecordedSegmenter(sam, record), ai=RecordedAI(ai, record))
    assert ai.keys == [3, 3, 1]  # the new key and its retry, then the old one
    assert p.metrics["matte"] == "key" and "key_failed" not in p.issues


def test_a_plate_in_place_keeps_its_key(room, tmp_path):
    ai, sam = Model(lambda n: room.clean), Sam(room)
    p = prepare_mockup(room.photo, sam, ai=ai)
    assert p.metrics["plate_drift"] < 2 and ai.keys == [1]


def test_a_wall_taller_than_its_ceiling_is_put_right_or_flagged(room, monkeypatch):
    room.floor[:] = False  # hidden, so the scale comes from the width estimate: here far too wide
    ai = lambda: Model(lambda n: room.clean, visible_wall_width_in=220)  # noqa: E731
    p = prepare_mockup(room.photo, Sam(room), ai=ai())
    area = p.template.area_in
    assert area[3] - area[1] == pytest.approx(96, abs=2) and p.metrics["scale_raised"] > 1.25
    assert "wall_too_tall" not in p.issues and "floor_not_visible" in p.issues
    monkeypatch.setattr("engine.prep.geometry._holding", lambda *a: None)  # where the lines can't tell: still flagged
    p = prepare_mockup(room.photo, Sam(room), ai=ai())
    assert "wall_too_tall" in p.issues and p.state != "ready"
