"""The listing rules in code (api/shopify_text.py): US spelling, the checks, what's cut or dropped when they fail twice,
and what the chat model is told. No paid calls."""

import numpy as np
import pytest

from api import shopify_text as st
from api.settings import get_settings
from engine.ai import AIError

LISTS = {
    "tags": "Abstract Art Bathroom Bedroom Bestseller Blue Livingroom Mural New Nursery Office Red Sale".split()
    + ["Wallpaper", "Kids Room", "Peel and Stick", "Pre-pasted"],
    "colours": dict.fromkeys(("Blue", "Red", "Yellow", "Gold", "Geometric", "Multicolor"), "id"),
    "themes": dict.fromkeys(("Art", "Modern", "Floral", "Botanical", "Other"), "id"),
    "methods": {},
}
NOTHING_TAKEN = {"title": set(), "seo_title": set(), "meta": set()}
WORDS = "tall crests roll under the sun while pale foam curls along each deep line of the painted water and fades away"


def good_answer(alts: list[str]) -> dict:
    """A mural's answer that passes every check, with alt texts for these images."""
    filler = " ".join([WORDS] * 2).split()

    def paragraph(start: str, n: int) -> str:
        return " ".join((start.split() + filler)[:n]) + "."

    return {
        "title": "Blue Wave Mural Wallpaper with Red Sun",
        "seo_title": "Blue Wave Wall Mural Wallpaper | Abstract Red Sun & Sea",
        "meta_sentence": "Blue wave wall mural with tall rolling crests, pale foam and a small red sun above a calm "
        "horizon.",
        "short_description": "Abstract blue wave mural with tall rolling crests, pale curling foam and a small red "
        "sun. A calm, graphic scene for modern and coastal interiors.",
        "subtitle": "Rolling blue wave mural with pale foam and a small red sun",
        "paragraphs": [
            paragraph("This **blue wave mural wallpaper** shows", 40),
            paragraph("The **red sun over blue waves** sits where", 40),
            paragraph("It suits a living room or a bedroom where", 40),
            paragraph("Modern and coastal homes suit it when", 40),
        ],
        "metallic": [],
        "colors": ["Blue", "Red"],
        "themes": ["Modern"],
        "tags": ["Abstract", "Bathroom"],
        "alts": {k: f"Blue wave mural in a room, number {k}" for k in alts},
    }


def facts(kind="mural", audience="any", images=("01", "03")) -> dict:
    room = {
        "room_type": "living",
        "summary": "A cosy living room with a beige sofa.",
        "detail": False,
        "close_up": False,
    }
    return {
        "id": 1,
        "sku": "EV200",
        "name": "2 EV200 waves",
        "kind": kind,
        "design": {"subject": "waves", "style": ["abstract"], "audience": audience, "palette_hex": ["#0000ff"]},
        "images": {k: dict(room) for k in images},
    }


def check(changes: dict | None = None, f: dict | None = None, taken=NOTHING_TAKEN) -> list[str]:
    f = f or facts()
    raw = good_answer([*f["images"], st.DESIGN]) | (changes or {})
    return st.problems(st.tidy(raw, f), f, st.offered(LISTS, f), taken)


# --- what code puts right by itself --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "british, us",
    [
        ("Watercolour in grey and multicoloured greys", "Watercolor in gray and multicolored grays"),
        ("A COSY room, Cosier panelling, stylised mouldings", "A COZY room, Cozier paneling, stylized moldings"),
        ("the centre, centred, a centrepiece, theatres", "the center, centered, a centerpiece, theaters"),
        ("harmonises, organised, emphasising", "harmonizes, organized, emphasizing"),
        ("a sombre, two-storeyed house of three storeys", "a somber, two-storied house of three stories"),
        # the same in both, or another word: left alone
        ("greyhound, sombreros, emphasis, modernism, contour, velour, stylish, hours", None),
    ],
)
def test_us_spelling(british, us):
    assert st.us_spelling(british) == (us or british)


def test_us_spelling_in_html_leaves_tags_alone():
    html = '<p class="grey">Grey <a href="/grey-wall">cosy</a></p>\n<div>Colour</div>'
    assert st.us_spelling_html(html) == '<p class="grey">Gray <a href="/grey-wall">cozy</a></p>\n<div>Color</div>'


def test_tidy_puts_small_things_right():
    f = facts(images=("01",))
    t = st.tidy(
        {
            "title": " Grey  Waves & Sun Mural Wallpaper. ",
            "seo_title": "Grey Waves Wall Mural Wallpaper | Sun and Sea",
            "meta_sentence": "Grey waves",
            "subtitle": "A cosy mural.",
            "alts": {"01": "A cosy room…", "99": "not asked for"},
        },
        f,
    )
    assert t["title"] == "Gray Waves and Sun Mural Wallpaper"
    assert t["seo_title"].endswith("| Sun & Sea") and t["meta_sentence"] == "Gray waves."
    assert t["subtitle"] == "A cozy mural" and t["alts"] == {"01": "A cozy room", "design": ""}
    assert st.tidy(t, f) == t  # again changes nothing
    bold = ["**Wave mural** and **sun**", "a **wave  mural**, **sea**, **sky**, **foam**"]  # a repeat, and a fifth
    assert st.tidy({"paragraphs": bold}, f)["paragraphs"] == [
        "**Wave mural** and **sun**",
        "a wave mural, **sea**, **sky**, foam",
    ]
    assert st.tidy(["not an object"], f)["title"] == ""  # an answer out of shape fails the checks, not the Save


# --- the checks ------------------------------------------------------------------------------------------------------


def test_a_good_answer_passes():
    assert check() == []


@pytest.mark.parametrize(
    "changes, said",
    [
        ({"title": "Blue Wave Mural"}, "title: 15 characters"),
        ({"title": "Blue Wave Wallpaper with a Small Red Sun"}, "title: it must say Mural"),
        ({"title": "Blue Wave Pattern Mural Wallpaper with Sun"}, "title: it never says Pattern"),
        ({"title": "Blue Wave Mural Wallpaper – Small Red Sun"}, 'title: no "|" or dashes'),
        ({"seo_title": "Blue Wave Mural Wallpaper | Abstract Red Sun & Calm Sea"}, '"Wall Mural Wallpaper"'),
        ({"seo_title": "Blue Wave Wall Mural Wallpaper | Abstract Wave & Sun"}, "no word twice (wave)"),
        ({"meta_sentence": "Bring " + good_answer([])["meta_sentence"][:-8]}, 'not "Bring"'),
        ({"subtitle": "Rolling blue wave mural wallpaper with a small red sun"}, "exactly once"),
        ({"paragraphs": good_answer([])["paragraphs"][:3]}, "paragraphs: 3, there must be 4"),
        ({"paragraphs": [p.replace("**", "") for p in good_answer([])["paragraphs"]]}, "0 phrases in **bold**"),
        ({"metallic": ["gold", "silver"]}, "The gold and silver effects are part of the printed artwork."),
        ({"colors": ["Blue", "Purple"]}, "colors: not on the list: Purple"),
        ({"colors": []}, "colors: pick one to three"),
        ({"tags": ["Sale"]}, "tags: not on the list: Sale"),
        ({"alts": {"01": "Same", "03": "same", "design": "Waves"}}, "alts 03: the same as another"),
        ({"alts": {"01": "Image of a room", "03": "x" * 126, "design": ""}}, "alts design: it's missing"),
        ({"alts": {"01": "Image of a room", "03": "x" * 126, "design": ""}}, 'alts 01: take out "Image of"'),
        ({"alts": {"01": "Image of a room", "03": "x" * 126, "design": ""}}, "alts 03: 126 characters"),
    ],
)
def test_a_rule_broken_is_named(changes, said):
    assert any(said in p for p in check(changes)), check(changes)


def test_a_pattern_ends_in_wallpaper():
    f = facts("pattern")
    ok = {
        "title": "Blue Wave and Red Sun Coastal Wallpaper",
        "seo_title": "Blue Wave Wallpaper | Abstract Red Sun & Calm Sea",
    }
    assert check(ok, f) == []
    assert any(
        "end in the word Wallpaper" in p for p in check(ok | {"title": "Blue Wave Wallpaper with a Small Red Sun"}, f)
    )


@pytest.mark.parametrize(
    "text",
    [
        "by Funky Designs",
        "by FunkyDesigns",
        "24 inches wide",
        'a 24" panel',
        "108” wide",
        "8' tall",
        "peel-and-stick",
        "PVC free",
        "order a sample",
        "on sale",
        "free shipping",
        "high quality print",
        "removable",
        "see www.shop.com",
        "lovely 🌊",
        "a BOLD look",
        "our EV200 design",
    ],
)
def test_banned_words(text):
    assert st._banned(text, "EV200")


@pytest.mark.parametrize(
    "text",
    [
        "works best in a large room",
        "a paper lantern",
        "1920's and 1960s style",
        "a \"1970\" print, a “1960” poster and a '1950' one",
        "a funky 70s look, a funky design",
        "a 3D look in the US",
        "three waves in blue",
    ],
)
def test_words_that_are_fine(text):
    assert st._banned(text, "EV200") == []


def test_every_metal_is_said_to_be_printed():
    """Another texture's "part of the printed artwork" doesn't cover the gold."""
    f, body = facts(), good_answer([])["paragraphs"]

    def said(line: str, *metals: str) -> tuple[list[str], str]:
        raw = good_answer(["01", "03", st.DESIGN]) | {"metallic": list(metals)}
        raw["paragraphs"] = [body[0], f"{body[1]} {line}", *body[2:]]
        asked = [p for p in check(raw) if "printed artwork" in p]
        return asked, st.clean_text(raw, LISTS, f)["paragraphs"][1].removeprefix(f"{body[1]} ")

    paint = "Gold veins cross it. The watercolor texture is part of the printed artwork."
    gold = "The gold effect is part of the printed artwork."
    assert said(paint, "gold") == ([f'paragraph 2: include "{gold}"'], f"{paint} {gold}")
    assert said(gold, "gold") == ([], gold)
    # only the one that's missing
    silver = "The silver effect is part of the printed artwork."
    assert said(gold, "gold", "silver") == ([f'paragraph 2: include "{silver}"'], f"{gold} {silver}")
    both = "The **gold** and silver effects are part of the printed artwork."
    assert said(both, "gold", "silver") == ([], both)
    assert said(paint) == ([], paint)  # no metal: nothing to say


def test_texts_the_shop_already_has():
    good = good_answer([])
    taken = st.taken_by(
        [
            {"title": "Blue  wave mural wallpaper WITH red sun", "seo": {"title": None, "description": None}},
            {"title": "x", "seo": {"title": good["seo_title"].replace("&", "and"), "description": None}},
            {"title": "y", "seo": {"title": None, "description": st.meta_description(good["meta_sentence"])}},
        ]
    )
    failed = check(taken=taken)
    assert [p.split(":")[0] for p in failed] == ["title", "seo_title", "meta_sentence"]


# --- what goes on the draft -------------------------------------------------------------------------------------------


def test_the_draft_is_made_whatever_failed():
    f = facts()
    raw = good_answer(["01", "03", st.DESIGN]) | {
        "title": "Blue Wave Mural Wallpaper with a Small Red Sun over the Sea and a Golden Evening Sky",
        "seo_title": "Blue Wave Wall Mural Wallpaper | Abstract Small Red Sun over Sea and Sky",
        "meta_sentence": "Blue wave mural " + "with rolling crests " * 8,
        "short_description": "Blue wave mural " + "with rolling crests " * 12,
        "subtitle": "Rolling blue wave mural with pale foam and a small red sun over the calm sea",
        "metallic": ["gold"],
        "colors": ["blue", "Purple", "Red", "Yellow", "Gold", "Geometric"],
        "themes": ["Other", "modern"],
        "tags": ["abstract", "Sale", "Bestseller", "Brand new", "Mural", "Nursery"],
        "alts": {"01": "Same room", "03": "Same room", "design": "wave " * 40},
    }
    t = st.clean_text(raw, LISTS, f)
    assert (
        t["title"] == "Blue Wave Mural Wallpaper with a Small Red Sun over the Sea"
    )  # a whole word, nothing left hanging
    assert len(t["seo_title"]) <= 60 and len(t["subtitle"]) <= 70 and len(t["short_description"]) <= 190
    assert "…" not in str(t) and t["short_description"].endswith(".")
    assert t["seo_description"].endswith(f". {st.META_ENDING}") and 120 < len(t["seo_description"]) <= 160
    assert t["colours"] == ["Blue", "Red", "Yellow"] and t["themes"] == ["Modern"]
    # the rooms and colours the shop has a tag for; never a status tag, a new one or a children's one
    assert t["tags"] == ["Abstract", "Bedroom", "Livingroom", "Office", "Blue", "Red"]
    assert "The gold effect is part of the printed artwork." in t["paragraphs"][1]
    assert t["alts"]["01"] == t["alts"]["03"] == "Same room"  # kept: without one, the theme shows the product's title
    assert len(t["alts"]["design"]) <= 125
    assert st.clean_text({}, LISTS, f | {"name": "2 EV200 grey waves"})["title"] == "2 EV200 gray waves"  # no answer


def test_cut_leaves_no_dots():
    assert st.cut("Blue waves in a living… room with a sofa", 24) == "Blue waves in a living"


def test_a_childrens_design():
    f = facts(audience="kids")
    offer = st.offered(LISTS, f)
    assert {"Nursery", "Kids Room"} <= set(offer["tags"]) and not {"Sale", "Office", "Mural"} & set(offer["tags"])
    t = st.clean_text(good_answer(["01"]) | {"tags": ["Nursery"]}, LISTS, f)
    assert "Nursery" in t["tags"] and "Office" not in t["tags"]
    assert not {"Nursery", "Kids Room"} & set(st.offered(LISTS, facts())["tags"])


def test_the_url():
    assert st.handle("Blue and Gold Floral Mosaic Wallpaper") == "blue-gold-floral-mosaic-wallpaper"
    assert st.handle("Bauhaus Mural Wallpaper in Blue, Red and Yellow") == "bauhaus-mural-wallpaper-blue-red-yellow"
    long = st.handle("Café Scene with Kids' Striped Umbrellas and Cobbled Streets Mural Wallpaper")
    assert long == "cafe-scene-kids-striped-umbrellas-cobbled-streets-mural" and len(long) <= 60


# --- the prompt and the second try ---------------------------------------------------------------------------------


def test_the_prompt_has_the_facts():
    f = facts()
    f["images"]["03"] |= {"close_up": True}
    p = st.prompt(f, st.offered(LISTS, f))
    assert "- 01: a photo of a living room: A cosy living room with a beige sofa." in p
    assert (
        "- 03: a close-up of the wall in a living room. Name the room only" in p
    )  # its description is the whole room's
    assert "only from: Blue, Red, Yellow, Gold." in p and "Geometric," not in p.split("- colors:")[1].split("\n")[0]
    assert "Wall Mural Wallpaper" in p and "Wall Mural Wallpaper" not in st.prompt(
        facts("pattern"), st.offered(LISTS, f)
    )
    assert "#0000ff" not in p


class Model:
    """Answers in turn from `answers`; an exception is raised."""

    def __init__(self, *answers):
        self.answers, self.prompts = list(answers), []

    def describe(self, image, prompt, schema):
        self.prompts.append(prompt)
        got = self.answers.pop(0)
        if isinstance(got, Exception):
            raise got
        return got

    def ask(self, prompt, schema):
        return self.describe(None, prompt, schema)


def write(*answers) -> tuple[dict, Model]:
    model = Model(*answers)
    writer = st.CopyWriter(lambda: model, np.zeros((8, 8, 3), np.uint8))
    return writer.text(facts(), LISTS, NOTHING_TAKEN), model


def test_asked_once_more_when_a_check_fails():
    good = good_answer(["01", "03", st.DESIGN])
    short = good | {"title": "Blue Mural"}
    worse = good | {"title": "Blue", "subtitle": "Blue"}

    text, model = write(good)
    assert len(model.prompts) == 1 and text["unfixed"] == []
    text, model = write(short, good)
    assert text["title"] == good["title"] and text["unfixed"] == []
    assert "- title: 10 characters, it must have 35 to 60: make it longer" in model.prompts[1]
    text, _ = write(short, worse)  # never a third time: the better of the two
    assert text["title"] == "Blue Mural" and len(text["unfixed"]) == 1
    text, _ = write(short, AIError("down"))
    assert text["title"] == "Blue Mural" and text["unfixed"]


def test_alt_texts_for_a_later_saves_rooms():
    model = Model({"alts": {"04": "Waves in a hall."}}, {"alts": {"04": "Blue waves in a grey hall."}})
    writer = st.CopyWriter(lambda: model, None)
    text = {"title": "Blue Wave Mural Wallpaper", "alts": {"01": "Waves in a hall", "design": "Blue waves"}}
    assert writer.alts(facts(images=("01", "04")), text, ["04"]) == {"04": "Blue waves in a gray hall"}
    assert "alts 04: the same as another photo's" in model.prompts[1] and "- 01:" not in model.prompts[0]


def test_the_models_that_write_it(monkeypatch):
    monkeypatch.setenv("KIE_API_KEY", "k")
    for copy, models in (("a-model, b-model", ["a-model", "b-model"]), ("", ["v-model"])):  # empty: the vision models
        monkeypatch.setenv("AI_COPY_MODEL", copy)
        monkeypatch.setenv("AI_VISION_MODEL", "v-model")
        get_settings.cache_clear()
        assert st.copy_provider().vision_models == models
    get_settings.cache_clear()
