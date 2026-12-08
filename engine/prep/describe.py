"""Mockup description by the vision model (RENDER_ENGINE §3.1, HANDOVER §6.1): preparation hints and descriptor."""

PROMPT = """You prepare interior photos for a wallpaper mockup tool. The "target wall" is the main wall where \
wallpaper would be shown: usually the largest, most frontal wall, or a clear feature wall. Describe this photo.
- is_room_photo: false for product shots (such as wallpaper rolls), flat artwork, or close-ups without a wall.
- target_wall: where the target wall is in the photo, in a few words (for example "the wall behind the bed").
- wall_has: what is on the target wall now: "wallpaper" for any patterned or textured wallpaper, "mural" for a large \
picture across the wall, "art" for framed pictures or posters, "text" for writing, "logo", "mirror", "shelves", "tv", \
or "nothing".
- geometry: "frontal" if the target wall faces the camera, "angled" if it recedes in perspective, "corner" if two \
walls of similar size meet in the middle, "multiple_walls" otherwise.
- framed_area: where wallpaper would sit inside a frame on that wall: "arch", "niche", "panel" (a moulded panel), \
"headboard" (a headboard surround), "wainscot_above" (above wainscoting or panelling), or "none".
- ceiling_height_in: your estimate of the floor-to-ceiling height of the target wall in inches, judged from doors \
(about 80 in tall), beds, sofas, tables and windows.
- visible_wall_width_in: your estimate of the real-world width in inches of the part of the target wall visible in \
the photo, from its leftmost to its rightmost visible point, judged from furniture (a queen bed is 60 in wide, a \
nightstand about 20 in, a sofa 80-90 in, a dining chair 18 in).
- The other fields describe the photo for picking mockups later."""

_STR = {"type": "string"}
_STRS = {"type": "array", "items": _STR}

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "is_room_photo": {"type": "boolean"},
        "target_wall": _STR,
        "wall_has": {
            "type": "array",
            "items": {
                "type": "string",
                "enum": ["wallpaper", "mural", "art", "text", "logo", "mirror", "shelves", "tv", "nothing"],
            },
        },
        "geometry": {"type": "string", "enum": ["frontal", "angled", "corner", "multiple_walls"]},
        "framed_area": {
            "type": "string",
            "enum": ["none", "arch", "niche", "panel", "headboard", "wainscot_above"],
        },
        "ceiling_height_in": {"type": "number"},
        "visible_wall_width_in": {"type": "number"},
        "room_type": {
            "type": "string",
            "enum": [
                "bedroom",
                "living",
                "dining",
                "kids",
                "nursery",
                "office",
                "hall",
                "bathroom",
                "kitchen",
                "other",
            ],
        },
        "style": _STRS,
        "theme_tags": _STRS,
        "palette_hex": _STRS,
        "light": {"type": "string", "enum": ["warm", "neutral", "cool"]},
        "shot_type": {"type": "string", "enum": ["wide", "medium", "detail"]},
        "candid": {"type": "boolean"},
        "people": {"type": "integer"},
        "pets": _STRS,
        "notes": _STR,
    },
}
SCHEMA["required"] = list(SCHEMA["properties"])

NEEDS_CLEAN = {"wallpaper", "mural", "art", "text", "logo"}

# Where the wallpaper goes (owner, 8 Dec 2026): every surface that has wallpaper or a mural in the photo, otherwise
# the target wall; inside a frame, only inside it. A second, separate call, so the descriptor above stays cached.
SURFACES_PROMPT = """You prepare interior photos for a wallpaper mockup tool. Say where the new wallpaper goes.
- paper_on: every wall surface that is covered by wallpaper or a mural in this photo now, on every wall, in a few \
words each (for example "the back wall behind the bed and the left wall beside the door", or "the three moulded \
panels on the left wall"). If no surface has wallpaper or a mural, the main wall where wallpaper would be shown: \
usually the largest, most frontal wall, or a clear feature wall. When the wallpaper sits inside a frame, panel, arch \
or niche, or above wainscoting, say that it goes only inside the frame or above the wainscoting.
- surfaces: how many separate surfaces that is (each wall, panel or framed area counts once).
- walls: on how many different walls those surfaces are."""

SURFACES_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {"paper_on": _STR, "surfaces": {"type": "integer"}, "walls": {"type": "integer"}},
    "required": ["paper_on", "surfaces", "walls"],
}
