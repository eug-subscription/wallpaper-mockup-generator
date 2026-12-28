"""A Shopify draft's text, written by the chat model by the shop's listing rules (SHOPIFY_PLAN.md, step 2; the rules:
docs/reports/shopify-listing-rules-2026-12-19.md, section 2, approved by the owner on 19 Dec 2026).

The model sees the design as a copy at most 1024 px on the long side, for description only (CLAUDE.md non-negotiable
1), with what the app knows: mural or pattern, the design's description, and the shop's own colours, themes and tags to
pick from. It answers once. Code puts right what it can by itself (US spelling, spaces, final full stops) and checks the
rest; when a check fails, the model is asked once more, told what failed. What still fails is cut to length or dropped,
and the draft is made all the same: the owner checks it before it goes live.

The text doesn't depend on the rooms picked, so it's written in the background while they render (19 Dec 2026). A room
photo's alt text is joined by the code (`room_alts`): one of the design's short names, then the room's own ending
("behind a cream sofa in a living room"), written once per room from its bare wall as Shopify's square shows it
(api/alt_tails.py).

Never from the model: the sizes, materials and delivery (the model product's fixed blocks), the URL handle, and what the
shop says on every draft (api/shopify_claims.py): the meta description's ending, the measuring guide's alt text, and
its own tags. Those are added at Save.
"""

import json
import logging
import re
import unicodedata
from collections.abc import Callable, Iterable

import numpy as np

from api.choose import ai_provider
from api.settings import get_settings
from api.shopify_claims import Claims, said_name
from engine.ai import AIError

log = logging.getLogger(__name__)

EFFORT = "low"  # how much the model thinks: half the cost of kie.ai's "high" (owner, 19 Dec 2026, side by side)

# What the product is: kept from the model product when it has them (Mural only on murals; owner, 19 Dec 2026)
KIND_TAGS = ("Wallpaper", "Mural")
NEVER_TAGS = ("Sale", "Bestseller", "New")  # status tags (owner): New only where the shop puts it on every draft
KIDS_TAGS = ("Nursery", "Kids Room")  # only on children's designs
NOT_COLOURS = ("Floral", "Animal", "Camouflage", "Geometric", "Striped", "Multicolor")  # the Color field's patterns
NOT_THEMES = ("Other",)
MAX_PICKS = 3  # colours, and themes

# characters: fewest and most asked for, and the most the draft may have (a cut is the last resort)
TITLE = (35, 60, 70)
SEO_TITLE = (45, 60, 60)
META_SENTENCE = (90, 105, 110)  # with its full stop; the shop's ending takes the other 50 of Shopify's 160
SHORT = (130, 190, 190)
SUBTITLE = (45, 65, 70)  # 70: the theme's metafield
ALT_MAX = 125
ALT_NAMES = (4, 5)  # how many short names of the design
ALT_NAME_MAX = 60  # characters each: 44 at most in the test (19 Dec 2026)
ALT_TAIL_MAX = 80  # characters of a room's ending: 73 at most in the test, so a name and an ending fit ALT_MAX
PARAGRAPHS = 4
PARAGRAPH_WORDS = (30, 60)
DESCRIPTION_WORDS = (140, 200)
BOLD = (2, 4)
HANDLE_MAX = 60

METALS = ("gold", "silver", "rose gold", "copper", "bronze")
PRINTED = "part of the printed artwork"

DESIGN = "design"  # the design on its own, beside the rooms' slots ("01"…"10"), in the text's `alts`

ROOMS = {
    "living": "living room",
    "dining": "dining room",
    "kids": "kids' room",
    "office": "home office",
    "hall": "hallway",
    "other": "room",
}

# --- US spelling ---------------------------------------------------------------------------------------------------

# British stem -> US stem (owner, 19 Dec 2026: "must be US spelling everywhere"). A stem matches the start of a word.
_US = {
    "grey": "gray",
    "cosy": "cozy",
    "cosier": "cozier",
    "cosiest": "coziest",
    "cosily": "cozily",
    "cosiness": "coziness",
    "panelled": "paneled",
    "panelling": "paneling",
    "mould": "mold",
    "centre": "center",
    "centred": "centered",
    "metre": "meter",
    "theatre": "theater",
    "fibre": "fiber",
    "lustre": "luster",
    "sombre": "somber",
    "favourit": "favorit",
    "flavour": "flavor",
    "harbour": "harbor",
    "neighbour": "neighbor",
    "honour": "honor",
    "humour": "humor",
    "savour": "savor",
    "splendour": "splendor",
    "vapour": "vapor",
    "vigour": "vigor",
    "parlour": "parlor",
    "armour": "armor",
    "odour": "odor",
    "jewellery": "jewelry",
    "jewelled": "jeweled",
    "bevelled": "beveled",
    "enamelled": "enameled",
    "pencilled": "penciled",
    "labelled": "labeled",
    "modelled": "modeled",
    "modelling": "modeling",
    "travell": "travel",
    "marvellous": "marvelous",
    "woollen": "woolen",
    "tranquillity": "tranquility",
    "pyjama": "pajama",
    "artefact": "artifact",
    "aluminium": "aluminum",
    "plough": "plow",
    "chequered": "checkered",
    "moustache": "mustache",
    "storey": "story",
    "storeys": "stories",
    "storeyed": "storied",
    "whilst": "while",
    "amongst": "among",
}
for _verb in (
    "accessor character custom emphas energ harmon maxim minim modern neutral optim organ personal real recogn revital "
    "romantic special styl symbol util visual"
).split():
    _US |= {_verb + "ise": _verb + "ize", _verb + "ising": _verb + "izing", _verb + "isation": _verb + "ization"}
# not greyhound or sombrero
_BRITISH = re.compile(r"colour|\b(?:" + "|".join(sorted(_US, key=len, reverse=True)) + r")(?!hound|ro)", re.I)
_US["colour"] = "color"  # anywhere in a word: watercolour, multicoloured


def us_spelling(text: str) -> str:
    """British spellings swapped for US ones, keeping capitals."""
    return _BRITISH.sub(lambda m: _as(m.group(), _US[m.group().lower()]), text)


def _as(was: str, now: str) -> str:
    return now.upper() if was.isupper() else now.capitalize() if was[0].isupper() else now


# US stem -> British stem, for a shop that sells in British English: only stems with one meaning (a "story" is told too,
# and a "meter" parks)
_UK = {
    "gray": "grey",
    "cozy": "cosy",
    "cozier": "cosier",
    "coziest": "cosiest",
    "cozily": "cosily",
    "coziness": "cosiness",
    "paneled": "panelled",
    "paneling": "panelling",
    "center": "centre",
    "centered": "centred",
    "centering": "centring",
    "theater": "theatre",
    "fiber": "fibre",
    "luster": "lustre",
    "somber": "sombre",
    "favorit": "favourit",
    "flavor": "flavour",
    "harbor": "harbour",
    "neighbor": "neighbour",
    "savor": "savour",
    "splendor": "splendour",
    "parlor": "parlour",
    "jewelry": "jewellery",
    "jeweled": "jewelled",
    "beveled": "bevelled",
    "woolen": "woollen",
    "tranquility": "tranquillity",
    "pajama": "pyjama",
    "aluminum": "aluminium",
    "checkered": "chequered",
    "mustache": "moustache",
}
_AMERICAN = re.compile(r"color(?!ado|ation|ant)|\b(?:" + "|".join(sorted(_UK, key=len, reverse=True)) + ")", re.I)
_UK["color"] = "colour"  # anywhere in a word: watercolor, multicolored


def uk_spelling(text: str) -> str:
    """The other way round."""
    return _AMERICAN.sub(lambda m: _as(m.group(), _UK[m.group().lower()]), text)


def spelled(text: str, how: str | None) -> str:
    """A text in the shop's spelling: US unless it's set to UK."""
    return uk_spelling(text) if how == "uk" else us_spelling(text)


def spelled_html(html: str, how: str | None) -> str:
    """The same in HTML: its text only, never its tags (a link's address may hold a British word)."""
    return re.sub(r"[^<>]+(?=<|$)", lambda m: spelled(m.group(), how), html)


# --- what the rules ban ----------------------------------------------------------------------------------------------

# only words with one meaning here: "best quality", not "best"; 24", not "1970". "Paper" is left to the prompt: it can
# be the artwork's
OWN_NAME = "the shop's name is never in the text"
_BANNED = [
    (re.compile(pattern, re.I), why)
    for pattern, why in (
        (r"\betsy\b", OWN_NAME),
        (
            r"\b\d+(?:[.,]\d+)?[\s-]?(?:inch(?:es)?|ft|feet|foot|cm|mm|m|met(?:er|re)s?|yards?)\b"
            r"|(?<!\d{3})\d\s?(?:[\"”″]|['’′](?!s))"
            r"|\b\d+(?:[.,]\d+)?\s?in\b(?=\.?\s*(?:x|by|wide|tall|long|high)\b|\s*[,;)]|\.?\s*$)",
            "no measurements",
        ),
        (
            r"\bpolyester\b|\bvinyl\b|\bnon-?woven\b|\bpvc\b|\bpeel(?:[ -]and[ -]| ?& ?)stick\b|\bpre-?pasted\b"
            r"|\b(?:self-)?adhesive\b",
            "nothing about what it's made of or how it goes up",
        ),
        (r"\bsamples?\b|\bcustom[ -](?:siz|made|fit)\w*|\bmade[ -]to[ -]measure\b", "no samples or custom sizing"),
        (
            r"\bsale\b|\bdiscount\w*|\bshipping\b|\bdelivery\b|\bprices?\b|\bpriced\b|\$\s?\d",
            "no prices, sales, shipping or delivery",
        ),
        (r"\b(?:best|high|highest|top|premium|superior)[ -]quality\b|\bbest wallpaper\b|\bpremium\b", "no praise"),
        (
            r"\bremovable\b|\bwashable\b|\bwipeable\b|\bwater-?proof\b|\bwater[ -]resistant\b|\beco-?friendly\b"
            r"|\bnon-?toxic\b",
            "no claims the app can't prove",
        ),
        (  # of the artwork's shine ("a subtle, luminous finish", LW555): it can be read as the material's
            r"\b(?:luminous|glossy|metallic|shimmering)(?:,?\s+(?!and\b)[\w-]+){0,2}\s+finish(?:es)?\b",
            "a finish is the material's: say what shines in the artwork instead",
        ),
        (r"https?:|www\.|\w\.com\b", "no links"),
        ("[\U0001f000-\U0001faff\u2600-\u27bf\u2b00-\u2bff\ufe0f]", "no emoji or symbols"),
    )
]
_CAPITALS = re.compile(r"\b[A-Z]{3,}\b")
_ABBREVIATIONS = {"USA", "NYC", "ABC", "DNA", "UFO", "III", "VII", "VIII", "XIV", "XVI", "XIX"}
# the bare wall itself, in a room's ending: it has wallpaper on it in the listing. Not "wall sconces" or "wall molding"
_BARE_WALL = re.compile(
    r"\bwallpapers?\b|\b(?:plain|blank|empty|bare|textured) (?:\w+ )?walls?\b"
    r"|\bwall(?:'s)? (?:texture|color|surface)\b",
    re.I,
)
_IMAGE_WORDS = re.compile(r"\bmock-?ups?\b|\b(?:image|picture|photo|photograph) of\b", re.I)
# a meta description opens with the design, not with an instruction to the shopper
_INSTRUCTIONS = set(
    "add bring celebrate cover create discover dive elevate embrace enhance enjoy enrich escape experience explore "
    "fill give introduce invite let make refresh revitalize set shop step style surround transform turn update upgrade "
    "welcome wrap".split()
)


def _banned(text: str, facts: dict) -> list[str]:
    """What a text may not say, by the listing rules, of a product: `facts` has its SKU and its shop's names."""
    sku = facts.get("sku", "")
    out = [f'"{m.group()}" ({why})' for rx, why in _BANNED if (m := rx.search(text))]
    if own := said_name(facts.get("names") or [], text):
        out.append(f'"{own}" ({OWN_NAME})')
    out += [f'"{w}" (no capitals for emphasis)' for w in _CAPITALS.findall(text) if w not in _ABBREVIATIONS][:1]
    # a short or letters-only SKU could be an ordinary word
    if len(sku) > 2 and re.search(r"\d", sku) and re.search(rf"\b{re.escape(sku)}\b", text, re.I):
        out.append(f'"{sku}" (never the SKU)')
    return out


# --- small helpers ---------------------------------------------------------------------------------------------------


def _space(value) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _list(value) -> list[str]:
    return [x for x in map(_space, value) if x] if isinstance(value, list) else []


def norm(text: str) -> str:
    """For comparing texts: whatever the capitals and spaces, with "&" as "and"."""
    return _space(str(text or "").replace("&", " and ")).casefold()


def cut(text: str, limit: int) -> str:
    """At most `limit` characters, ending at a whole word, with no "…" and no word left hanging ("… in Blue and")."""
    if len(text) <= limit:
        return text
    text = text[: limit + 1].rsplit(" ", 1)[0] if " " in text[: limit + 1] else text[:limit]
    return re.sub(r"(?:[\s,;:|&–—…-]+|\s(?:and|or|with|in|of|on|the|a|an))+$", "", text, flags=re.I)


def _sentence(text: str, limit: int) -> str:
    """The same, ending in a full stop."""
    return text if len(text) <= limit else cut(text, limit - 1).rstrip(".") + "."


def picks(chosen: Iterable | None, allowed: Iterable[str]) -> list[str]:
    """The chosen labels that are in the shop's list, as the shop spells them, once each: never a new one."""
    canon = {a.lower(): a for a in allowed}
    found = (canon.get(str(x).strip().lower()) for x in chosen or [])
    return list(dict.fromkeys(x for x in found if x))


def is_kids(facts: dict) -> bool:
    return (facts.get("design") or {}).get("audience") == "kids"


def claims_in(facts: dict) -> Claims:
    """What the product's shop says on every draft (shopify_draft.facts_of): nothing when it has set nothing."""
    return facts.get("claims") or Claims()


def every_draft_tags(facts: dict) -> tuple[str, ...]:
    """The shop's own tags for this draft."""
    c = claims_in(facts)
    return c.tags if is_kids(facts) else (*c.tags, *c.tags_not_kids)


def _a_claim(tag: str) -> bool:
    """A tag that says what the wallpaper is made of, how it goes up, or that it's a bargain, such as Peel and Stick:
    the shop's to put on its drafts, never the model's to pick."""
    return any(rx.search(tag) for rx, _ in _BANNED) or re.search(r"\bbest ?sell|\bclearance\b", tag, re.I) is not None


def offered(lists: dict, facts: dict) -> dict[str, list[str]]:
    """What the model may pick from: the shop's own lists, without what the rules leave out or the code adds."""

    def without(labels, *skip) -> list[str]:
        gone = {s.lower() for s in skip}
        return [x for x in labels if x.lower() not in gone]

    kids = () if is_kids(facts) else KIDS_TAGS
    own = (*claims_in(facts).tags, *claims_in(facts).tags_not_kids)
    tags = [t for t in lists["tags"] if not _a_claim(t)]
    return {
        "colours": without(lists["colours"], *NOT_COLOURS),
        "themes": without(lists["themes"], *NOT_THEMES),
        "tags": without(tags, *NEVER_TAGS, *KIND_TAGS, *own, *kids),
    }


def taken_by(products: list[dict]) -> dict[str, set[str]]:
    """The titles, SEO titles and meta descriptions the shop's products already have, to keep a new one's different."""
    seo = [p.get("seo") or {} for p in products]
    return {
        "title": {norm(p["title"]) for p in products},
        "seo_title": {norm(s["title"]) for s in seo if s.get("title")},
        "meta": {norm(s["description"]) for s in seo if s.get("description")},
    }


def handle(title: str) -> str:
    """The product's address: the title's keywords, at most 60 characters, words dropped from the end
    (`blue-gold-floral-mosaic-wallpaper`). No SKU (owner, 19 Dec 2026)."""
    plain = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower().replace("'", "")
    words = [w for w in re.findall(r"[a-z0-9]+", plain) if w not in ("and", "in", "with", "the")]
    while len("-".join(words)) > HANDLE_MAX:
        words.pop()
    return "-".join(words)


# --- the prompt ------------------------------------------------------------------------------------------------------

_STR = {"type": "string"}
_STRS = {"type": "array", "items": _STR}


def _object(properties: dict) -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": properties,
        "required": list(properties),
    }


TAIL_SCHEMA = _object({"alt_tail": _STR})


def schema(offer: dict) -> dict:
    def some_of(labels) -> dict:
        return {"type": "array", "items": {"type": "string", "enum": list(labels)}} if labels else _STRS

    return _object(
        {
            "title": _STR,
            "seo_title": _STR,
            "meta_sentence": _STR,
            "short_description": _STR,
            "subtitle": _STR,
            "paragraphs": _STRS,
            "metallic": some_of(METALS),
            "colors": some_of(offer["colours"]),
            "themes": some_of(offer["themes"]),
            "tags": some_of(offer["tags"]),
            "design_alt": _STR,
            "alt_names": _STRS,
        }
    )


# the shop's country and its English, by its spelling
MARKETS = {
    "us": (
        "US",
        "US English only: color, gray, cozy, paneling, watercolor. The descriptions above may use British "
        "spelling: don't copy it.",
    ),
    "uk": (
        "UK",
        "British English only: colour, grey, cosy, panelling, watercolour. The descriptions above may use US "
        "spelling: don't copy it.",
    ),
}

RULES = """Rules for every field:
- {english}
- Say only what you can see in the picture or were told above. Never guess or invent.
- Never mention: the shop's name, codes or numbers from the working name, Etsy; measurements (inches, feet, cm; \
"large" is fine); what the wallpaper is made of or how it goes up (polyester, vinyl, paper, adhesive, peel and stick, \
pre-pasted); samples or custom sizes; prices, sales, shipping or delivery; praise such as "best quality", "premium" \
or "high quality"; removable, washable, waterproof, eco-friendly or non-toxic; links; emoji; words in capitals.
- Never call the artwork's shine a finish ("a luminous finish", "a metallic finish"): that would be the material's. \
Say what shines instead.
- No sentence that would fit any other design: each one names something this design shows. No two fields share the \
same text."""

ALT_RULES = """- Each is one line of at most 125 characters, with no full stop at the end, and all are different.
- The design in a few words, then in, behind or beside what, in which room, naming only what the photo's description \
names: "Blue and gold floral wallpaper behind a beige sofa in a living room with a brass lamp".
- Never "image of", "photo of", "mockup" or a code."""

PROMPT = """You write product listings for a {country} online shop that sells wallpaper. Write the listing for the \
design in the picture.

What the shop knows:
- It's a {kind}.
- What an assistant saw in it: {design}
- The staff's working name for it, a hint at best: it may hold codes, file names or words you must leave out: "{name}"

{rules}

Fields. Count characters with spaces, and stay inside each range:
- title: {title}
- seo_title: 48 to 58 characters, never over 60. The design and what it is, then " | ", then a second true phrase \
about the design (its motif, style or colors). Use "&", not "and". No word appears twice. {seo_title}. If the style is \
one few people search for (such as Bauhaus), add a searched word that's true of it (geometric, abstract, floral). Not \
the same as the title.
- meta_sentence: one sentence of 92 to 103 characters about the design: what it is, the motif, the colors. It starts \
with the design itself, never with an instruction such as Create, Bring or Transform.
- short_description: 140 to 180 characters, one or two sentences: what the design shows, its colors and the kind of \
interior it suits.
- subtitle: one line of 48 to 62 characters. Only the first word and names start with a capital; no full stop. It says \
"{noun}" exactly once and isn't the title.
- paragraphs: exactly four, of 35 to 50 words each, 150 to 190 words in all:
  1. What it is and what it shows. The design, the words "{product}" and its main colors come in the first 160 \
characters.
  2. Its colors and how the artwork looks. Say once that any paint, canvas or texture effect is part of the \
artwork.{metal}
  3. Two to five rooms it suits, and what to pair it with.{scene}
  4. The interior styles it suits.
  Across the four, put **two asterisks** round 2 to 4 different phrases that name this design, such as "blue and gold \
floral wallpaper", never general ones such as "modern wallpaper". Use the main phrase at most twice in all. No \
headings, lists or links.
- metallic: which metallic effects the design shows, if any: shiny, foil-like or glittering gold, silver and so on. \
Not flat yellow, mustard or gray. Usually none.
- colors: its one to three main colors, the main one first, only from: {colours}.
- themes: one to three that fit, the most specific first, only from: {themes}. None if none fits.
- tags: every one that's true of the design, only from: {tags}. Include Bathroom unless the design clearly doesn't \
suit one. A place name (California, Colorado, Florida) only if the design shows that place.
- design_alt: the alt text for the picture of the design on its own: its motif and colors. One line of at most 125 \
characters, with no full stop at the end. Never "image of", "photo of" or "mockup".
- alt_names: four or five different short names for this design, of 4 to 8 words each. The shop's code puts one in \
front of each room photo's description, such as "Blue and gold floral wallpaper" + "behind a beige sofa in a living \
room". So each is a plain noun phrase that names the motif and one or two colors and says {name_words}, with only the \
first word and names starting with a capital, and no room, furniture or full stop.

An example from another {noun} listing, for the form only. Never reuse its words:
{example}"""

KINDS = {
    "mural": {
        "kind": "mural: one large scene across the whole wall, not a repeating pattern. The picture is all of it",
        "noun": "mural",
        "name_words": '"mural" or "wallpaper"',
        "product": "mural wallpaper",
        "title": '40 to 58 characters, never over 70: "[Style or subject] Mural Wallpaper in [up to 3 colors]" or '
        '"[Style or subject] Mural Wallpaper with [main motif]". It always says Mural and never says Pattern. Title '
        'Case, "and" not "&", no "|" or dashes, commas only in a list of colors.',
        "seo_title": 'It contains "Wall Mural Wallpaper" exactly, so name the design in one to three words before it',
        "scene": " You can say it's one panoramic scene, not a repeating pattern.",
        "example": {
            "title": "Bauhaus Mural Wallpaper in Blue, Red and Yellow",
            "seo_title": "Bauhaus Wall Mural Wallpaper | Blue, Red & Yellow Geometry",
            "meta_sentence": "Bauhaus wall mural with a large red circle, bold blue blocks, yellow shapes and fine "
            "black lines.",
            "subtitle": "Blue Bauhaus mural with a bold red circle and yellow accents",
        },
    },
    "pattern": {
        "kind": "repeating wallpaper. The picture is one repeat, which tiles across the whole wall",
        "noun": "wallpaper",
        "name_words": '"wallpaper", never "mural"',
        "product": "wallpaper",
        "title": '37 to 58 characters, never over 70: "[1 or 2 colors] [motif] [style] Wallpaper". It ends in the word '
        'Wallpaper and never says Pattern. Title Case, "and" not "&", no "|" or dashes, commas only in a list of '
        "colors.",
        "seo_title": 'It contains "Wallpaper"',
        "scene": "",
        "example": {
            "title": "Blue and Gold Floral Mosaic Wallpaper",
            "seo_title": "Blue & Gold Floral Mosaic Wallpaper | Botanical Stripes",
            "meta_sentence": "Blue and gold floral mosaic wallpaper with cobalt flowers, ivory blossoms and warm "
            "golden panels.",
            "subtitle": "Rich blue botanical wallpaper with warm gold mosaic details",
        },
    },
}


def market(facts: dict) -> dict[str, str]:
    """What the prompts say of the shop's country, and their rules in its English."""
    country, english = MARKETS[claims_in(facts).spelling or "us"]
    return {"country": country, "rules": RULES.format(english=english)}


def prompt(facts: dict, offer: dict) -> str:
    words = KINDS[facts["kind"]]
    design = {k: v for k, v in facts["design"].items() if k in ("subject", "style", "theme_tags", "mood") and v}
    if is_kids(facts):  # said only when true: `false` led to "designed for adult spaces" (19 Dec 2026)
        design["for children"] = True
    return PROMPT.format(
        kind=words["kind"],
        design=json.dumps(design, ensure_ascii=False),
        name=_space(facts["name"])[:200],
        **market(facts),
        title=words["title"],
        seo_title=words["seo_title"],
        noun=words["noun"],
        product=words["product"],
        metal=f' Unless metallic is empty, say it as: "The gold effect is {PRINTED}.", with its metal.',
        scene=words["scene"],
        colours=", ".join(offer["colours"]) or "(none)",
        themes=", ".join(offer["themes"]) or "(none)",
        tags=", ".join(offer["tags"]) or "(none)",
        name_words=words["name_words"],
        example=json.dumps(words["example"], ensure_ascii=False, indent=1),
    )


ALTS_PROMPT = """You write the alt texts for new photos in a {country} online shop's wallpaper listing.

The product: {title}. {short}
The design on its own: {design}

The new photos, and where the wall with this design is in each:
{rooms}

The listing's alt texts so far, which yours must all differ from:
{others}

{rules}

Write alts, a text for each new photo by its number:
{alt_rules}"""


def alts_prompt(facts: dict, text: dict, tails: dict[str, str]) -> str:
    alts = text.get("alts") or {}
    return ALTS_PROMPT.format(
        title=text["title"],
        short=text.get("short_description", ""),
        design=alts.get(DESIGN) or (facts["design"] or {}).get("subject", ""),
        rooms="\n".join(f"- {k}: {tail}" for k, tail in tails.items()),
        others="\n".join(f"- {a}" for a in alts.values() if a) or "- none",
        alt_rules=ALT_RULES,
        **market(facts),
    )


TAIL_PROMPT = """The picture is a room photo from a US wallpaper shop's listing, cut to a square. The shop has it down \
as a {room}. Its plain, empty wall is where a wallpaper will go.
Write alt_tail: the end of the photo's alt text. The shop's code puts the wallpaper's name in front of it, such as \
"Blue and gold floral wallpaper" + "behind a curved cream sofa in a living room with wall sconces".
- 50 to 75 characters. It starts with a small-letter word that says where the wall is: behind, above, beside, around \
or in. Then one to three things in the picture, and the room.
- Name only what you can see inside this picture. A person or an animal in it is always named.
- Never the wallpaper, the wall's color or that it's plain or empty.
- US English (gray, cozy, paneling). No full stop at the end. Never "image of", "photo of" or "mockup"."""

TAKEN = """

Another product in the shop already has these. Write different ones, with another true detail of this design:
{texts}"""

AGAIN = """

You answered this before:
{answer}

It failed these checks:
{failed}

Answer again in full. Fix every one of them and leave the rest as it was."""


# --- the checks ------------------------------------------------------------------------------------------------------


def _bold_once(paragraphs: list[str]) -> list[str]:
    """Each bold phrase bold the first time only, and at most BOLD[1] of them; the rest become plain text."""
    seen: list[str] = []

    def keep(m: re.Match) -> str:
        phrase = norm(m.group(1))
        if phrase in seen or len(seen) == BOLD[1]:
            return m.group(1)
        seen.append(phrase)
        return m.group()

    return [re.sub(r"\*\*(.+?)\*\*", keep, p) for p in paragraphs]


def tidy(raw: dict, how: str | None = None) -> dict:
    """The answer with what code can put right by itself: the shop's spelling (`how`), spaces, "&" and "and", full
    stops, phrases in bold twice."""
    raw = raw if isinstance(raw, dict) else {}

    def line(key: str) -> str:
        return spelled(_space(raw.get(key)), how)

    def sentence(key: str) -> str:
        return s.rstrip(" .,;:") + "." if (s := line(key)) and s[-1] not in "!?" else s

    return {
        "title": re.sub(r"\s*&\s*", " and ", line("title")).rstrip(" ."),
        "seo_title": re.sub(r"\s+and\s+", " & ", line("seo_title"), flags=re.I).rstrip(" ."),
        "meta_sentence": sentence("meta_sentence"),
        "short_description": sentence("short_description"),
        "subtitle": line("subtitle").rstrip(" ."),
        "paragraphs": _bold_once([spelled(p, how) for p in _list(raw.get("paragraphs"))]),
        "metallic": picks(_list(raw.get("metallic")), METALS),
        "colors": _list(raw.get("colors")),
        "themes": _list(raw.get("themes")),
        "tags": _list(raw.get("tags")),
        "design_alt": _phrase(raw.get("design_alt"), how),
        "alt_names": [n[:1].upper() + n[1:] for n in (_phrase(x, how) for x in _list(raw.get("alt_names")))],
    }


def _phrase(value, how: str | None = None) -> str:
    return spelled(_space(value), how).rstrip(" .…!?,;:")


def tidy_alts(raw: dict, keys: Iterable[str], how: str | None = None) -> dict[str, str]:
    alts = raw.get("alts") if isinstance(raw, dict) and isinstance(raw.get("alts"), dict) else {}
    return {k: _phrase(alts.get(k), how) for k in keys}


def meta_description(sentence: str, claims: Claims) -> str:
    """The model's sentence and the shop's ending, if it has one. Too long, the sentence is cut, never the ending."""
    return " ".join(x for x in (_sentence(sentence, META_SENTENCE[2]) if sentence else "", claims.meta_ending) if x)


def seo_description(text: dict, claims: Claims) -> str:
    """A finished text's meta description, with the shop's ending as it's set now. One from before 28 Dec 2026 has its
    sentence and Funky's ending as one."""
    if "meta_sentence" in text:
        return meta_description(text["meta_sentence"], claims)
    return text.get("seo_description", "")


def _alt_problems(alts: dict[str, str], facts: dict, others: Iterable[str] = ()) -> list[str]:
    """What's wrong with alt texts, by the field each is in."""
    out, seen = [], {norm(a) for a in others if a}
    for field, alt in alts.items():
        if not alt:
            out.append(f"{field}: it's missing")
            continue
        if len(alt) > ALT_MAX:
            out.append(f"{field}: {len(alt)} characters, at most {ALT_MAX}")
        if norm(alt) in seen:
            out.append(f"{field}: the same as another photo's")
        seen.add(norm(alt))
        out += [f"{field}: take out {b}" for b in _banned_in_alt(alt, facts)]
    return out


def _banned_in_alt(text: str, facts: dict) -> list[str]:
    return _banned(text, facts) + [f'"{m.group()}"' for m in [_IMAGE_WORDS.search(text)] if m]


def _name_problems(name: str, facts: dict) -> list[str]:
    """What's wrong with one of the design's short names. A pattern's never says mural: 3 of 3 did until told not to
    (19 Dec 2026)."""
    out = [f'alt_names, "{name}": take out {b}' for b in _banned_in_alt(name, facts)]
    if len(name) > ALT_NAME_MAX:
        out.append(f'alt_names, "{name}": {len(name)} characters, at most {ALT_NAME_MAX}')
    said = {w.lower() for w in re.findall(r"\b(wallpaper|mural)s?\b", name, re.I)}
    if not said or (facts["kind"] == "pattern" and "mural" in said):
        out.append(f'alt_names, "{name}": it must say {KINDS[facts["kind"]]["name_words"]}')
    return out


def problems(t: dict, facts: dict, offer: dict, taken: dict[str, set[str]]) -> list[str]:
    """What's wrong with a tidied answer, by the listing rules, in words the model can act on."""
    out: list[str] = []
    mural = facts["kind"] == "mural"

    def length(key: str, limits: tuple[int, int, int]) -> None:
        low, high, _ = limits
        n = len(t[key])
        if not low <= n <= high:
            how = "longer" if n < low else "shorter"
            out.append(f"{key}: {n} characters, it must have {low} to {high}: make it {how}")

    for key, limits in (
        ("title", TITLE),
        ("seo_title", SEO_TITLE),
        ("meta_sentence", META_SENTENCE),
        ("short_description", SHORT),
        ("subtitle", SUBTITLE),
    ):
        length(key, limits)
        out += [f"{key}: take out {b}" for b in _banned(t[key], facts)]

    title, seo = t["title"], t["seo_title"]
    if mural and not re.search(r"\bmural\b", title, re.I):
        out.append("title: it must say Mural")
    if not mural and not re.search(r"\bwallpaper$", title, re.I):
        out.append("title: it must end in the word Wallpaper")
    if re.search(r"\bpatterns?\b", title, re.I):
        out.append("title: it never says Pattern")
    if re.search(r"[|–—]|\s-\s", title):
        out.append('title: no "|" or dashes')
    need = "Wall Mural Wallpaper" if mural else "Wallpaper"
    if need.lower() not in seo.lower():
        out.append(f'seo_title: it must contain "{need}"')
    if seo.count("|") != 1:
        out.append('seo_title: the design, then one " | ", then a second phrase')
    words = re.findall(r"[a-z]{3,}", seo.lower())
    if twice := sorted({w for w in words if words.count(w) > 1}):
        out.append(f"seo_title: no word twice ({', '.join(twice)})")
    first = re.match(r"\W*(\w+)", t["meta_sentence"])
    if first and first.group(1).lower() in _INSTRUCTIONS:
        out.append(f'meta_sentence: start with the design, not "{first.group(1)}"')
    if len(re.findall(r"\b(?:wallpaper|mural)s?\b", t["subtitle"], re.I)) != 1:
        out.append('subtitle: say "wallpaper" or "mural" exactly once')

    fields = {k: norm(t[k]) for k in ("title", "seo_title", "meta_sentence", "short_description", "subtitle")}
    for key, value in fields.items():
        if value and list(fields.values()).count(value) > 1:
            out.append(f"{key}: the same text as another field")
    for key, value in (
        ("title", title),
        ("seo_title", seo),
        ("meta", meta_description(t["meta_sentence"], claims_in(facts))),
    ):
        if norm(value) in taken[key]:
            name = "meta_sentence" if key == "meta" else key
            out.append(f"{name}: another product in the shop has this one: add another true detail of this design")

    body = t["paragraphs"]
    counts = [len(p.replace("**", "").split()) for p in body]
    if len(body) != PARAGRAPHS:
        out.append(f"paragraphs: {len(body)}, there must be {PARAGRAPHS}")
    for i, n in enumerate(counts, 1):
        if not PARAGRAPH_WORDS[0] <= n <= PARAGRAPH_WORDS[1]:
            out.append(f"paragraph {i}: {n} words, it must have {PARAGRAPH_WORDS[0]} to {PARAGRAPH_WORDS[1]}")
    if not DESCRIPTION_WORDS[0] <= sum(counts) <= DESCRIPTION_WORDS[1]:
        out.append(
            f"paragraphs: {sum(counts)} words in all, {DESCRIPTION_WORDS[0]} to {DESCRIPTION_WORDS[1]} are needed"
        )
    bold = sum(len(re.findall(r"\*\*(.+?)\*\*", p)) for p in body)
    if not BOLD[0] <= bold <= BOLD[1]:
        out.append(f"paragraphs: {bold} phrases in **bold**, there must be {BOLD[0]} to {BOLD[1]} different ones")
    for i, p in enumerate(body, 1):
        out += [f"paragraph {i}: take out {b}" for b in _banned(p, facts)]
    if metals := unprinted(t["metallic"], body):
        out.append(f'paragraph 2: include "{metal_line(metals)}"')

    for key, name in (("colors", "colours"), ("themes", "themes"), ("tags", "tags")):
        chosen, good = t[key], picks(t[key], offer[name])
        if new := [x for x in chosen if not picks([x], offer[name])]:
            out.append(f"{key}: not on the list: {', '.join(new)}")
        if key != "tags" and len(good) > MAX_PICKS:
            out.append(f"{key}: {len(good)}, at most {MAX_PICKS}")
    if offer["colours"] and not picks(t["colors"], offer["colours"]):
        out.append("colors: pick one to three from the list")

    names = t["alt_names"]
    if not ALT_NAMES[0] <= len(names) <= ALT_NAMES[1]:
        out.append(f"alt_names: {len(names)}, there must be {ALT_NAMES[0]} or {ALT_NAMES[1]}")
    if len({norm(n) for n in names}) < len(names):
        out.append("alt_names: two are the same")
    out += [p for n in names for p in _name_problems(n, facts)]
    return out + _alt_problems({"design_alt": t["design_alt"]}, facts)


def repeated(text: dict, taken: dict[str, set[str]], claims: Claims) -> list[str]:
    """Which of a finished text's (clean_text) title, SEO title and meta description another product has by now."""
    said = {"title": text["title"], "seo_title": text.get("seo_title"), "meta": seo_description(text, claims)}
    return [v for key, v in said.items() if v and norm(v) in taken[key]]


def unprinted(metals: list[str], paragraphs: list[str]) -> list[str]:
    """The metals no sentence says are printed. The same said of another texture doesn't count."""
    text = " ".join(paragraphs).replace("**", "").lower()
    said = [sentence for sentence in re.split(r"(?<=[.!?])\s+", text) if PRINTED in sentence]
    return [m for m in metals if not any(m in sentence for sentence in said)]


def metal_line(metals: list[str]) -> str:
    names = " and ".join(filter(None, [", ".join(metals[:-1]), metals[-1]]))
    return f"The {names} effect{'s are' if len(metals) > 1 else ' is'} {PRINTED}."


def clean_text(raw: dict, lists: dict, facts: dict, taken: dict[str, set[str]] | None = None) -> dict:
    """The answer as the draft takes it, whatever the checks said: cut to the limits, picks only from the shop's lists,
    and what the code adds (the colour tags, a missing printed-artwork line). What the shop says on every draft is added
    at Save (shopify_draft.Step.set_text).
    `unfixed` has the checks that failed twice and still fail once that's done, for the product page (still_wrong)."""
    how = claims_in(facts).spelling
    t, offer = tidy(raw, how), offered(lists, facts)
    colours = picks(t["colors"], offer["colours"])[:MAX_PICKS]
    body = t["paragraphs"][:PARAGRAPHS]
    if body and (metals := unprinted(t["metallic"], body)):
        i = min(1, len(body) - 1)
        body[i] = f"{body[i]} {metal_line(metals)}"
    title = cut(t["title"] or spelled(_space(facts["name"]), how), TITLE[2])
    names = {norm(n): n for n in t["alt_names"] if not _name_problems(n, facts)}
    fields = {
        "title": title,
        "paragraphs": body,
        "seo_title": cut(t["seo_title"], SEO_TITLE[2]),
        "short_description": _sentence(t["short_description"], SHORT[2]),
        "subtitle": cut(t["subtitle"], SUBTITLE[2]),
        "themes": picks(t["themes"], offer["themes"])[:MAX_PICKS],
    }
    tags, design_alt = picks(t["tags"], offer["tags"]), cut(t["design_alt"], ALT_MAX)
    unfixed = []
    meta = _sentence(t["meta_sentence"], META_SENTENCE[2]) if t["meta_sentence"] else ""
    if (raw or {}).get("unfixed"):
        now = t | fields | {"meta_sentence": meta, "colors": colours, "tags": tags, "design_alt": design_alt}
        left = problems(now, facts, offer, taken or {"title": set(), "seo_title": set(), "meta": set()})
        unfixed = [p for p in left if not p.startswith("alt_names")]  # the bad ones are dropped, and nobody sees them
    return (
        fields
        | {
            "meta_sentence": meta,  # the shop's ending is added at Save (seo_description)
            "colours": colours,
            # the shop's own list is looked through again: a colour it has no tag for adds none
            "tags": picks([*tags, *colours], lists["tags"]),
            "alts": {DESIGN: design_alt},  # the rooms' are joined at Save (room_alts)
            "alt_names": list(names.values())[: ALT_NAMES[1]] or [title],
            "unfixed": unfixed,
        }
    )


FIELD_NAMES = {  # as the product page and Shopify's admin call them
    "title": "Title",
    "seo_title": "SEO title",
    "meta_sentence": "SEO description",
    "short_description": "Short description",
    "subtitle": "Subtitle",
    "paragraphs": "Description",
    "colors": "Colour",
    "themes": "Theme",
    "tags": "Tags",
    "design_alt": "Alt text of the design on its own",
}


def still_wrong(unfixed: list[str] | None) -> list[str]:
    """A text's `unfixed` for the product page, each field by the name people know it by. Texts from before 27 Dec 2026
    have some that never reach a draft too: the design's short names, and picks that aren't on the shop's lists."""
    out = []
    for field, _, rest in (p.partition(": ") for p in unfixed or []):
        if not field.startswith("alt_names") and not rest.startswith("not on the list"):
            name = FIELD_NAMES.get(field) or re.sub(r"^paragraph (\d+)$", r"Description, paragraph \1", field)
            out.append(f"{name}: {rest}")
    return out


def room_alts(names: list[str], tails: dict[str, str], alts: dict[str, str]) -> dict[str, str]:
    """An alt text for each room photo: one of the design's names, in turn so that neighbours differ, then the room's
    ending. `alts` are the ones the product has already: the turn carries on from them, and none is used twice. The
    next name is taken when one would make it too long or the same as another's."""
    used, out = {norm(a) for a in alts.values()}, {}
    for i, (key, tail) in enumerate(tails.items(), sum(k != DESIGN for k in alts)):
        turn = [f"{names[(i + j) % len(names)]} {tail}" for j in range(len(names))]
        free = [a for a in turn if norm(a) not in used] or turn
        out[key] = next((a for a in free if len(a) <= ALT_MAX), cut(free[0], ALT_MAX))
        used.add(norm(out[key]))
    return out


# --- the writer ------------------------------------------------------------------------------------------------------


def copy_provider(ws: int, meter=None, allow=None):
    """The AI provider with the models that write the text: AI_COPY_MODEL, or the vision models when it's empty."""
    return ai_provider(ws, meter, models=get_settings().ai_copy_model, allow=allow)


def alt_tail(ai, image: np.ndarray, room_type: str | None) -> str:
    """The ending of a room photo's alt text, from its bare wall as cropped for the shop: never the design on it. It's
    kept with the room and used on every product, so one that still breaks a rule after two tries gives way to the room
    alone."""

    def answer(question: str) -> dict:
        got = ai.describe(image, question, TAIL_SCHEMA, reasoning_effort=EFFORT)
        tail = _phrase(got.get("alt_tail") if isinstance(got, dict) else "")
        return {"alt_tail": tail[:1].lower() + tail[1:]}

    def check(t: dict) -> list[str]:
        tail = t["alt_tail"]
        if not tail:
            return ["alt_tail: it's missing"]
        out = [f"alt_tail: take out {b}" for b in _banned_in_alt(tail, {})]
        if len(tail) > ALT_TAIL_MAX:
            out.append(f"alt_tail: {len(tail)} characters, at most 75")
        if not re.match(r"(?:behind|above|beside|around|in)\b", tail):
            out.append("alt_tail: start with behind, above, beside, around or in")
        if m := _BARE_WALL.search(tail):
            out.append(f'alt_tail: take out "{m.group()}": name the room alone if the picture shows nothing else')
        return out

    question = TAIL_PROMPT.format(room=ROOMS.get(room_type, room_type or "room"))
    tail = cut(CopyWriter._ask_twice("a room photo", question, answer, check)["alt_tail"], ALT_TAIL_MAX)
    return plain_tail(room_type) if check({"alt_tail": tail}) else tail


def plain_tail(room_type: str | None) -> str:
    """An ending that's true of any photo of the room, for when there's none of its own."""
    return f"in a {ROOMS.get(room_type, room_type or 'room')}"


class CopyWriter:
    """Writes one product's text. `provider` is called only when there's something to write, so a missing AI key never
    stops Save from reaching Drive; `design` is the design at most 1024 px on the long side."""

    def __init__(self, provider: Callable, design: np.ndarray):
        self.provider, self.design = provider, design

    def text(self, facts: dict, lists: dict, taken: dict[str, set[str]], instead_of: Iterable[str] = ()) -> dict:
        """Everything but what the code adds. `unfixed` lists the checks that failed twice. `instead_of`: what an
        earlier text of this product had that another product has taken since. It's put in the question, as the same
        question again would get the same answers from the provider's cache."""
        offer, ai = offered(lists, facts), self.provider()
        wanted = schema(offer)
        gone = "\n".join(f"- {t}" for t in instead_of)
        return self._ask_twice(
            facts["sku"],
            prompt(facts, offer) + (TAKEN.format(texts=gone) if gone else ""),
            lambda p: tidy(ai.describe(self.design, p, wanted, reasoning_effort=EFFORT), claims_in(facts).spelling),
            lambda t: problems(t, facts, offer, taken),
        )

    def alts(self, facts: dict, text: dict, tails: dict[str, str]) -> dict[str, str]:
        """Alt texts for a later Save's new rooms on a draft whose text has no short names of the design to join with
        their endings (LW555 and others written before 19 Dec 2026's change), from that text and the rooms' endings."""
        ai, others = self.provider(), (text.get("alts") or {}).values()
        wanted = _object({"alts": _object({k: _STR for k in tails})})
        got = self._ask_twice(
            facts["sku"],
            alts_prompt(facts, text, tails),
            lambda p: {"alts": tidy_alts(ai.ask(p, wanted, reasoning_effort=EFFORT), tails, claims_in(facts).spelling)},
            lambda t: _alt_problems({f"alts {k}": a for k, a in t["alts"].items()}, facts, others),
        )
        return {k: cut(a, ALT_MAX) for k, a in got["alts"].items()}

    @staticmethod
    def _ask_twice(sku: str, question: str, answer: Callable[[str], dict], check: Callable[[dict], list[str]]) -> dict:
        """The answer; when a check fails, the better of it and a second one, told what failed."""
        first = answer(question)
        failed = check(first)
        if not failed:
            return first | {"unfixed": []}
        log.info("text of %s: asking again: %s", sku, "; ".join(failed))
        again = AGAIN.format(answer=json.dumps(first, ensure_ascii=False), failed="\n".join(f"- {f}" for f in failed))
        try:
            second = answer(question + again)
        except AIError as e:  # the first answer will do: the draft is checked before it goes live
            log.warning("text of %s: the second try failed (%s)", sku, e)
            return first | {"unfixed": failed}
        left = check(second)
        if left:
            log.warning("text of %s: still not right: %s", sku, "; ".join(left))
        return second | {"unfixed": left} if len(left) <= len(failed) else first | {"unfixed": failed}
