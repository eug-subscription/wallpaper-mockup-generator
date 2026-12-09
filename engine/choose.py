"""Choosing the 10 (HANDOVER §6): room and design descriptors, scoring, slot filling and the library-gaps report.

The chat model sees the design only as a copy at most 1024 px on the long side, for description (CLAUDE.md
non-negotiable 1). It sees each room once, as its plate: the room as the listing will show it, wall cleaned. After the
two descriptions, rating is a text-only call and the rest is code.
"""

import json
import re
from collections import Counter

import numpy as np

from engine.color import lab_of

ROOM_TYPES = ("bedroom", "living", "dining", "kids", "nursery", "office", "hall", "bathroom", "kitchen", "other")
KIDS_ROOMS = ("kids", "nursery")
# the vision model doesn't always keep to the enums: map its own words, most specific first
_ROOM_WORDS = (
    ("nursery", "nursery"),
    ("kid", "kids"),
    ("child", "kids"),
    ("play", "kids"),
    ("bed", "bedroom"),
    ("living", "living"),
    ("lounge", "living"),
    ("dining", "dining"),
    ("office", "office"),
    ("study", "office"),
    ("hall", "hall"),
    ("entry", "hall"),
    ("foyer", "hall"),
    ("corridor", "hall"),
    ("bath", "bathroom"),
    ("powder", "bathroom"),
    ("kitchen", "kitchen"),
)

_STR = {"type": "string"}
_STRS = {"type": "array", "items": _STR}

ROOM_PROMPT = """You help pick room photos for a wallpaper shop's product listings. New wallpaper will cover the \
main wall in this photo, so ignore whatever is on that wall now. Describe the room around it.
- room_type: bedroom, living, dining, kids (a child's bedroom or playroom), nursery, office, hall, bathroom, kitchen \
or other.
- style: one to four interior styles, such as japandi, boho, coastal, tropical, scandi, mid-century, modern, \
traditional, classic, glam, rustic, industrial, minimalist, eclectic or vintage.
- theme_tags: up to six themes the room's furniture and decor suggest, not the wall: such as kids, tropical, beach, \
botanical, luxury, cosy, romantic, moody or playful.
- palette_hex: the three to five main colours of the furniture, floor and decor, not of the main wall, as #rrggbb.
- light: warm, neutral or cool.
- shot_type: "wide" when the photo shows most of a room, or a whole wall with the furniture around it; "medium" for \
a vignette (a bed, sofa, desk or table with the wall behind it); "detail" for a close-up where the wall fills most \
of the photo and furniture is cut off at the edges.
- candid: true when the photo feels like a lived-in moment (an unmade bed, someone reading, a pet asleep, a cup left \
on a table), false for a staged, showroom look.
- people: how many people are visible.
- pets: the kinds of animals visible, such as "dog" or "cat"; empty when there are none.
- summary: one short sentence about the room, for the shop's staff."""

ROOM_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "room_type": {"type": "string", "enum": list(ROOM_TYPES)},
        "style": _STRS,
        "theme_tags": _STRS,
        "palette_hex": _STRS,
        "light": {"type": "string", "enum": ["warm", "neutral", "cool"]},
        "shot_type": {"type": "string", "enum": ["wide", "medium", "detail"]},
        "candid": {"type": "boolean"},
        "people": {"type": "integer"},
        "pets": _STRS,
        "summary": _STR,
    },
}
ROOM_SCHEMA["required"] = list(ROOM_SCHEMA["properties"])

DESIGN_PROMPT = """This is a {kind} design from a wallpaper shop. Describe it so room photos can be matched to it.
- subject: what it shows, in a few words.
- style: one to four styles, such as watercolour, abstract, botanical, geometric, vintage, minimalist, tropical, \
damask, chinoiserie or art deco.
- theme_tags: up to six themes, such as floral, kids, animals, tropical, beach, landscape, luxury or romantic.
- audience: "kids" when it's clearly for children (cartoons, cute animals, toys), "adult" when it doesn't suit a \
child's room, "any" when it suits both.
- palette_hex: its three to five main colours as #rrggbb.
- mood: one to three words, such as calm, bold, moody, playful or fresh.
- focal: true only when it shows a figure, an animal or a building that would look wrong cut in half, such as a \
rider on a horse or a portrait; false for leaves, flowers, landscapes, abstract and all-over art, which can be \
cropped anywhere."""

DESIGN_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "subject": _STR,
        "style": _STRS,
        "theme_tags": _STRS,
        "audience": {"type": "string", "enum": ["adult", "kids", "any"]},
        "palette_hex": _STRS,
        "mood": _STRS,
        "focal": {"type": "boolean"},
    },
}
DESIGN_SCHEMA["required"] = list(DESIGN_SCHEMA["properties"])

RATE_PROMPT = """You pick room photos for a wallpaper shop's product listing. The {kind} design below goes on the \
main wall of each room. For each room:
- score: 0 to 1, how well the room suits this design in a listing photo: matching style and theme, room colours that \
go with the design's, and whether a shopper for this design would picture it in this room.
- themed: true when the room itself is themed to the design: a kids' room for a kids' design, a tropical or coastal \
room for a tropical design, a botanical room for a botanical one, and so on.
- reason: why, in under 15 words, for the shop's staff.
People and pets in a photo are welcome (some listing photos need them): don't mark a room down for them, judge the \
room itself.

Design: {design}

Rooms (id: description):
{rooms}"""

RATE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "ratings": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "id": {"type": "integer"},
                    "score": {"type": "number"},
                    "themed": {"type": "boolean"},
                    "reason": _STR,
                },
                "required": ["id", "score", "themed", "reason"],
            },
        }
    },
    "required": ["ratings"],
}

# The set of 10 in listing order (decision 4, HANDOVER §6.3): (slot, need, label)
SLOTS = (
    (1, "wide", "Wide room, best match"),
    (2, "wide_other", "Wide room, another room type"),
    (3, "detail", "Detail close-up"),
    (4, "detail", "Detail close-up"),
    (5, "person", "With a person"),
    (6, "pet", "With a pet"),
    (7, "candid", "Candid moment"),
    (8, "themed", "Room themed to the design"),
    (9, "themed", "Room themed to the design"),
    (10, "themed", "Room themed to the design"),
)
SCARCE = ("person", "pet", "candid")  # kept back from earlier slots when a room is the only one that has it
# a room fits a slot only when the model rates it this well for the design; otherwise the slot takes the next best
# (owner, 9 Dec 2026, for the person, pet and candid slots; then every slot, after a poor wide room became a hero)
SUITS = 0.6
# a mural with a main subject skips walls that would show less than this share of the artwork: on narrow walls the
# subject was cut (owner's round-1 notes, 9 Dec 2026: "head cut off" on walls showing 33% and 44%; all kept ≥ 68%)
FOCAL_MIN_SHARE = 0.6
MAX_PER_ROOM_TYPE = 3
WEIGHTS = {"ai": 0.7, "palette": 0.2, "light": 0.1}
SAME_TYPE_PENALTY = 0.15  # per earlier pick of the same room type
PORTRAIT_PENALTY = 0.15  # slot 1 is cropped 4:3 landscape for Etsy (HANDOVER §8)
PORTRAIT_BELOW = 0.9  # width / height


def _words(values, limit: int) -> list[str]:
    out = []
    for v in values or []:
        w = str(v).strip().lower().replace("_", " ")
        if w and w not in out:
            out.append(w)
    return out[:limit]


def _hex(values) -> list[str]:
    """#rrggbb colours from the model's list. It garbles them at times: stray text round a colour, or several in one
    entry with the later ones missing their # ("#082c35乱18858a乱43ccbf"). A bare run of six hex digits counts when it
    has a digit in it, so words such as "facade" don't."""
    out = []
    for v in values or []:
        for m in re.finditer(r"(#?)(?<![0-9a-fA-F])([0-9a-fA-F]{6})(?![0-9a-fA-F])", str(v)):
            if (m.group(1) or re.search(r"\d", m.group(2))) and (h := "#" + m.group(2).lower()) not in out:
                out.append(h)
    return out[:5]


def room_type(value: str) -> str:
    v = str(value).strip().lower()
    if v in ROOM_TYPES:
        return v
    return next((t for word, t in _ROOM_WORDS if word in v), "other")


def normalise_room(raw: dict) -> dict:
    light, shot = str(raw.get("light", "")).lower(), str(raw.get("shot_type", "")).lower()
    return {
        "room_type": room_type(raw.get("room_type", "")),
        "style": _words(raw.get("style"), 4),
        "theme_tags": _words(raw.get("theme_tags"), 6),
        "palette_hex": _hex(raw.get("palette_hex")),
        "light": "warm" if "warm" in light else "cool" if ("cool" in light or "cold" in light) else "neutral",
        "shot_type": "wide" if "wide" in shot else "detail" if ("detail" in shot or "close" in shot) else "medium",
        "candid": bool(raw.get("candid")),
        "people": max(0, int(raw.get("people") or 0)),
        "pets": [p for p in _words(raw.get("pets"), 3) if p not in ("none", "no")],
        "summary": str(raw.get("summary", "")).strip(),
    }


SUBJECT_MIN_SCORE = 0.4  # SAM 3 masks below this score aren't trusted as the person or pet
SUBJECT_MIN_AREA = 0.002  # nor specks under 0.2% of the photo (a face in a framed photo on a shelf)


def subject_prompts(room: dict) -> list[str]:
    """What SAM 3 is asked for to keep the room's people and pets out of the crops' way: "person" when the room has
    people, and each kind of pet the vision model saw."""
    return (["person"] if room.get("people") else []) + list(dict.fromkeys(room.get("pets") or []))


def subject_boxes(masks: dict[str, list]) -> list[dict]:
    """One box per prompt in shares of the photo (x, y, w, h): the union of its trusted masks
    (engine/prep/segment.Mask)."""
    out = []
    for prompt, ms in masks.items():
        good = [m.mask for m in ms if m.score >= SUBJECT_MIN_SCORE and m.mask.mean() >= SUBJECT_MIN_AREA]
        if not good:
            continue
        union = np.logical_or.reduce(good)
        ys, xs = np.nonzero(union)
        h, w = union.shape
        box = [xs.min() / w, ys.min() / h, (xs.max() + 1 - xs.min()) / w, (ys.max() + 1 - ys.min()) / h]
        out.append({"kind": prompt, "box": [round(float(v), 4) for v in box]})
    return out


def normalise_design(raw: dict, kind: str) -> dict:
    audience = str(raw.get("audience", "")).lower()
    return {
        "kind": kind,
        "subject": str(raw.get("subject", "")).strip(),
        "style": _words(raw.get("style"), 4),
        "theme_tags": _words(raw.get("theme_tags"), 6),
        "audience": audience if audience in ("adult", "kids", "any") else "any",
        "palette_hex": _hex(raw.get("palette_hex")),
        "mood": _words(raw.get("mood"), 3),
        "focal": kind == "mural" and bool(raw.get("focal")),
    }


def rate_prompt(design: dict, rooms: dict[int, dict]) -> str:
    lines = [f"{i}: {json.dumps(r, ensure_ascii=False)}" for i, r in sorted(rooms.items())]
    return RATE_PROMPT.format(
        kind=design["kind"], design=json.dumps(design, ensure_ascii=False), rooms="\n".join(lines)
    )


def parse_ratings(answer: dict, ids) -> dict[int, dict]:
    """{id: {score, themed, reason}} for every room; a room the model skipped scores 0.5."""
    got = {}
    for r in answer.get("ratings", []):
        try:
            got[int(r["id"])] = {
                "score": float(np.clip(float(r.get("score", 0.5)), 0.0, 1.0)),
                "themed": bool(r.get("themed")),
                "reason": str(r.get("reason", "")).strip(),
            }
        except KeyError, TypeError, ValueError:
            continue
    return {i: got.get(i, {"score": 0.5, "themed": False, "reason": ""}) for i in ids}


def _lab(hexes: list[str]) -> np.ndarray:
    bgr = np.array([[int(h[5:7], 16), int(h[3:5], 16), int(h[1:3], 16)] for h in hexes], np.float32)
    return lab_of(bgr.reshape(-1, 1, 3)).reshape(-1, 3)


def palette_match(design_hex: list[str], room_hex: list[str]) -> float:
    """1 when every design colour has a close match among the room's colours, falling to 0 at ΔE 50 on average."""
    if not design_hex or not room_hex:
        return 0.5
    d, r = _lab(design_hex), _lab(room_hex)
    nearest = np.linalg.norm(d[:, None, :] - r[None, :, :], axis=2).min(axis=1)
    return float(np.clip(1.0 - nearest.mean() / 50.0, 0.0, 1.0))


def light_match(design_hex: list[str], light: str) -> float:
    """A warm design in warm light, a cool one in cool light; neutral either way scores between."""
    if not design_hex or light == "neutral":
        return 0.75
    b = float(_lab(design_hex)[:, 2].mean())  # Lab b*: yellow (warm) above 0, blue (cool) below
    tone = "warm" if b > 10 else "cool" if b < -5 else "neutral"
    return 0.75 if tone == "neutral" else 1.0 if tone == light else 0.5


def score(design: dict, room: dict, rating: dict) -> float:
    return (
        WEIGHTS["ai"] * rating["score"]
        + WEIGHTS["palette"] * palette_match(design["palette_hex"], room["palette_hex"])
        + WEIGHTS["light"] * light_match(design["palette_hex"], room["light"])
    )


def _fits(need: str, c: dict, picks: list[dict]) -> bool:
    room = c["room"]
    if c["ai"] < SUITS:
        return False
    if need == "wide":
        return room["shot_type"] == "wide"
    if need == "wide_other":
        first = picks[0]["room_type"] if picks and picks[0]["mockup_id"] is not None else None
        return room["shot_type"] == "wide" and room["room_type"] != first
    if need == "detail":
        return room["shot_type"] == "detail"
    if need == "person":
        return room["people"] > 0
    if need == "pet":
        return bool(room["pets"])
    if need == "candid":
        return room["candid"]
    return c["themed"]  # themed


def area_aspect(meta: dict) -> float:
    """Width / height of a template's wallpaper area, on the unfolded wall (engine/template.py, meta.json)."""
    boxes = [(meta["area_in"], meta.get("origin_in", (0, 0)))]
    boxes += [(p["area_in"], p.get("origin_in", (0, 0))) for p in meta.get("extra_planes", [])]
    x0, x1 = min(a[0] + o[0] for a, o in boxes), max(a[2] + o[0] for a, o in boxes)
    y0, y1 = min(a[1] + o[1] for a, o in boxes), max(a[3] + o[1] for a, o in boxes)
    return (x1 - x0) / max(y1 - y0, 1e-6)


def mural_share(design: dict, area: float) -> float:
    """The share of a mural's artwork a wall shows: it covers the wall and is cropped on the longer axis."""
    d = design.get("aspect") or area
    return min(area / d, d / area)


def choose(
    design: dict,
    rooms: dict[int, dict],
    ratings: dict[int, dict],
    aspects: dict[int, float],
    areas: dict[int, float] | None = None,
) -> list[dict]:
    """Fill the 10 slots in listing order (HANDOVER §6.3, §6.4) from the rooms of the design's own folder.

    rooms: {mockup_id: room descriptor}, only selectable mockups; ratings: parse_ratings(); aspects: photo width /
    height; areas: wallpaper area width / height (area_aspect).
    A slot no room fits takes the next best, marked `gap`; one detail slot may be a close-up crop of a wide pick.
    A room fits a slot only when the model rates it at least SUITS for this design.
    A mural with a main subject (`focal`) skips walls showing less than FOCAL_MIN_SHARE of it, and gets no crop.
    Each pick lists `alternatives` for a swap in review: the other rooms, those that fit the slot first, best first
    (for a close-up crop, rooms that aren't detail shots already).
    """
    areas = areas or {}
    cands = [
        {
            **ratings[i],
            "id": i,
            "room": r,
            "ai": ratings[i]["score"],
            "score": score(design, r, ratings[i]),
            "aspect": aspects.get(i, 1.0),
        }
        for i, r in rooms.items()
        if (design["audience"] != "adult" or r["room_type"] not in KIDS_ROOMS)
        and not (design.get("focal") and i in areas and mural_share(design, areas[i]) < FOCAL_MIN_SHARE)
    ]
    picks: list[dict] = []
    used: set[int] = set()
    per_type: Counter = Counter()
    for k, (slot, need, label) in enumerate(SLOTS):
        pool = [c for c in cands if c["id"] not in used and per_type[c["room"]["room_type"]] < MAX_PER_ROOM_TYPE]
        fits = [c for c in pool if _fits(need, c, picks)]
        # a room that is the only one for a later person, pet or candid slot is kept for it: an earlier slot of
        # another kind takes its next best instead (marked gap); a person, pet or candid slot may still take it
        reserved = set()
        for _, later, _ in SLOTS[k + 1 :]:
            if later in SCARCE and later != need:
                only = [c["id"] for c in pool if _fits(later, c, picks)]
                if len(only) == 1:
                    reserved.add(only[0])
        fits = [c for c in fits if c["id"] not in reserved] or (fits if need in SCARCE else [])
        pick = {"slot": slot, "need": need, "label": label, "mockup_id": None, "room_type": None, "crop": None}

        def value(c, slot=slot):
            v = c["score"] - SAME_TYPE_PENALTY * per_type[c["room"]["room_type"]]
            return v - (PORTRAIT_PENALTY if slot == 1 and c["aspect"] < PORTRAIT_BELOW else 0.0)

        def alternatives(chosen, crop=None, need=need):
            others = [c for c in cands if c["id"] != chosen and not (crop and c["room"]["shot_type"] == "detail")]
            others.sort(key=lambda c: (not _fits(need, c, picks), -value(c)))
            return [c["id"] for c in others]

        if not fits and need == "detail" and not design.get("focal") and not any(p["crop"] for p in picks):
            wide = next((p for p in picks if p["need"].startswith("wide") and not p["gap"] and p["mockup_id"]), None)
            if wide:  # "a detail crop of a wide shot can fill one" (§6.3)
                picks.append(
                    pick
                    | {k2: wide[k2] for k2 in ("mockup_id", "room_type", "score", "reason")}
                    | {"crop": "detail", "gap": False, "alternatives": alternatives(wide["mockup_id"], "detail")}
                )
                continue
        choices = fits or [c for c in pool if c["id"] not in reserved]  # a gap never takes a kept room
        if not choices:
            picks.append(pick | {"score": None, "reason": "", "gap": True, "alternatives": alternatives(None)})
            continue

        best = max(choices, key=value)
        used.add(best["id"])
        per_type[best["room"]["room_type"]] += 1
        picks.append(
            pick
            | {
                "mockup_id": best["id"],
                "room_type": best["room"]["room_type"],
                "score": round(best["score"], 3),
                "reason": best["reason"],
                "gap": not fits,
                "alternatives": alternatives(best["id"]),
            }
        )
    return picks


NEEDS = {"wide": 2, "detail": 2, "person": 1, "pet": 1, "candid": 1}


def library_gaps(rooms: dict[int, dict]) -> dict:
    """What one folder's selectable rooms can't fill well (HANDOVER §6.5): counts per slot need, room types, themes."""
    rs = list(rooms.values())
    counts = {
        "rooms": len(rs),
        "wide": sum(r["shot_type"] == "wide" for r in rs),
        "detail": sum(r["shot_type"] == "detail" for r in rs),
        "person": sum(r["people"] > 0 for r in rs),
        "pet": sum(bool(r["pets"]) for r in rs),
        "candid": sum(r["candid"] for r in rs),
        "kids": sum(r["room_type"] in KIDS_ROOMS for r in rs),
    }
    short = [f"{k}: {counts[k]} (a set needs {n})" for k, n in NEEDS.items() if counts[k] < n]
    if counts["rooms"] < len(SLOTS):
        short.insert(0, f"rooms: {counts['rooms']} (a set of {len(SLOTS)} needs {len(SLOTS)})")
    if not counts["kids"]:
        short.append("kids' rooms: 0")
    themes = Counter(t for r in rs for t in {*r["theme_tags"], *r["style"]})
    return {
        "counts": counts,
        "short": short,
        "room_types": dict(Counter(r["room_type"] for r in rs).most_common()),
        "themes": dict(themes.most_common(20)),
    }
