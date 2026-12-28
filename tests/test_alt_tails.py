"""The endings of the room photos' alt texts (api/alt_tails.py): what's described, when it's replayed, and the backfill
of rooms prepared before they existed. Save's side is in tests/test_shopify.py. No paid calls."""

import cv2
import numpy as np
import pytest

from api import alt_tails, library
from api import db as dbmod
from api.models import Mockup, now
from engine.ai import AIError, AIUnavailable
from tests.test_library import add, env  # noqa: F401 - env is a fixture
from tests.test_products import room, synthetic_room

READY = {"state": "ready", "approved_at": now(), "approved_by": "owner", "prepared_at": now()}


class Eyes:
    """Stands in for the chat model: one ending per picture, or an error."""

    def __init__(self, error=None):
        self.seen, self.error = [], error

    def describe(self, image, prompt, schema, reasoning_effort=None):
        if self.error:
            raise self.error
        self.seen.append(image)
        return {"alt_tail": f"behind sofa {image.shape[0]} in a living room"}


def a_room(data_dir, **kw) -> int:
    mid = add(**(READY | kw))
    synthetic_room(data_dir / "mockups" / str(mid), 200)
    with dbmod.session(1) as s:
        s.get(Mockup, mid).descriptor_json = {"room": room()}
    return mid


def stored(mid: int) -> dict | None:
    with dbmod.session(1) as s:
        return s.get(Mockup, mid).descriptor_json.get("shopify_crops")


def test_both_default_squares_of_the_bare_wall(env):  # noqa: F811
    directory = env / "data" / "mockups" / "1"
    synthetic_room(directory, 200)
    eyes = Eyes()
    crops = alt_tails.describe_room(eyes, directory, {"room": room()})
    plate = cv2.imread(str(directory / "preview_plate.jpg"))
    h, w = plate.shape[:2]
    assert set(crops) == {"default", "detail"} and len(eyes.seen) == 2
    for image in eyes.seen:
        assert image.shape[0] == pytest.approx(image.shape[1], abs=1)
    whole = next(i for i in eyes.seen if i.shape[0] == h)
    x = round(crops["default"]["box"][0] * w)
    assert np.array_equal(whole, plate[:, x : x + whole.shape[1]])  # the plate itself, cut: nothing on the wall


def test_prepared_again_only_a_moved_square_is_described_again(env):  # noqa: F811
    directory = env / "data" / "mockups" / "1"
    synthetic_room(directory, 200)
    eyes, descriptor = Eyes(), {"room": room()}
    first = alt_tails.describe_room(eyes, directory, descriptor)
    # prepared again: the database's endings are gone, and the mockup's record answers
    assert alt_tails.describe_room(eyes, directory, descriptor) == first and len(eyes.seen) == 2
    # a dog found at the right edge moves the whole room's square, and that one is described anew
    dog = {"subjects": [{"kind": "dog", "box": [0.85, 0.8, 0.13, 0.15]}]}
    again = alt_tails.describe_room(eyes, directory, descriptor | {"shopify_crops": first} | dog)
    assert again["default"]["box"][0] > first["default"]["box"][0] + 0.01 and len(eyes.seen) in (3, 4)
    assert (again["detail"] == first["detail"]) == (len(eyes.seen) == 3)


def test_a_new_room_is_described_as_its_prepared(env):  # noqa: F811
    directory = env / "data" / "mockups" / "1"
    synthetic_room(directory, 200)

    class Describer:
        def describe(self, image, prompt, schema):
            return room(people=0)

    eyes, descriptor = Eyes(), {}
    library._describe_room(descriptor, Describer(), None, directory, directory / "record", lambda: eyes)
    assert descriptor["room"]["room_type"] == "living" and set(descriptor["shopify_crops"]) == {"default", "detail"}
    down, left = Eyes(AIUnavailable("down")), {}
    (directory / "record").rename(directory / "gone")
    library._describe_room(left, Describer(), None, directory, directory / "record", lambda: down)
    assert "room" in left and "shopify_crops" not in left  # the preparation goes on; Save or the backfill does it


def test_the_backfill_does_the_approved_rooms_that_lack_them(env):  # noqa: F811
    data_dir = env / "data"
    a, b = a_room(data_dir, drive_file_id="a"), a_room(data_dir, drive_file_id="b")
    waiting = a_room(data_dir, drive_file_id="c", approved_at=None)
    eyes = Eyes()
    assert alt_tails.backfill(1, data_dir, lambda: eyes) == 2
    assert stored(a) and stored(b) and stored(waiting) is None and len(eyes.seen) == 4
    with dbmod.session(1) as s:
        assert s.get(Mockup, a).descriptor_json["room"]["room_type"] == "living"  # the rest kept
    assert alt_tails.backfill(1, data_dir, lambda: pytest.fail("nothing to ask")) == 0  # run again as the app starts


def test_a_damaged_room_never_stops_the_backfill(env):  # noqa: F811
    # a missing or damaged picture stopped it with an error nobody expected (review R2)
    data_dir = env / "data"
    broken = []
    for k, (name, data) in enumerate(
        [
            ("preview_plate.jpg", None),
            ("preview_plate.jpg", b"not a picture"),
            ("template.npz", None),
            ("template.npz", b"PK not a template"),
            ("meta.json", b"{"),
        ]
    ):
        mid = a_room(data_dir, drive_file_id=f"b{k}")
        path = data_dir / "mockups" / str(mid) / name
        path.unlink()
        if data is not None:
            path.write_bytes(data)
        broken.append(mid)
    good = a_room(data_dir, drive_file_id="good")  # after them all
    with pytest.raises(AIError) as failed:  # at the end, so it shows under the bell
        alt_tails.backfill(1, data_dir, lambda: Eyes())
    assert str(failed.value).endswith(f"5 of 6 rooms: {broken}")
    assert stored(good) and not any(map(stored, broken))


def test_a_new_rooms_damaged_picture_doesnt_fail_its_preparation(env):  # noqa: F811
    directory = env / "data" / "mockups" / "1"
    synthetic_room(directory, 200)

    class Describer:
        def describe(self, image, prompt, schema):
            (directory / "preview_plate.jpg").unlink()
            return room()

    descriptor = {}
    library._describe_room(descriptor, Describer(), None, directory, directory / "record", lambda: Eyes())
    assert "room" in descriptor and "shopify_crops" not in descriptor
