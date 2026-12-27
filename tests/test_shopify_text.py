"""The listing rules in code (api/shopify_text.py): US spelling, the checks, what's cut or dropped when they fail twice,
and what the chat model is told. No paid calls."""

import json
import re

import httpx
import numpy as np
import pytest

from api import shopify_text as st
from api.settings import get_settings
from api.shopify_claims import from_json
from engine.ai import AIError, KieProvider
from tests.database import FUNKYS_CLAIMS

FUNKYS = from_json(FUNKYS_CLAIMS)

LISTS = {
    "tags": "Abstract Art Bathroom Bedroom Bestseller Blue Livingroom Mural New Nursery Office Red Sale".split()
    + ["Wallpaper", "Kids Room", "Peel and Stick", "Pre-pasted"],
    "colours": dict.fromkeys(("Blue", "Red", "Yellow", "Gold", "Geometric", "Multicolor"), "id"),
    "themes": dict.fromkeys(("Art", "Modern", "Floral", "Botanical", "Other"), "id"),
    "methods": {},
}
NOTHING_TAKEN = {"title": set(), "seo_title": set(), "meta": set()}
NAMES = [
    "Blue wave mural",
    "Blue and red wave wallpaper",
    "Abstract blue sea mural",
    "Rolling blue wave wallpaper",
]
WORDS = "tall crests roll under the sun while pale foam curls along each deep line of the painted water and fades away"


def good_answer() -> dict:
    """A mural's answer that passes every check."""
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
        "design_alt": "Tall blue waves with pale foam under a small red sun",
        "alt_names": list(NAMES),
    }


def facts(kind="mural", audience="any") -> dict:
    return {
        "id": 1,
        "sku": "EV200",
        "name": "2 EV200 waves",
        "kind": kind,
        "design": {"subject": "waves", "style": ["abstract"], "audience": audience, "palette_hex": ["#0000ff"]},
        "claims": FUNKYS,
        "names": ["Funky Designs", "Lotus Wallpapers"],
    }


def check(changes: dict | None = None, f: dict | None = None, taken=NOTHING_TAKEN) -> list[str]:
    f = f or facts()
    raw = good_answer() | (changes or {})
    return st.problems(st.tidy(raw), f, st.offered(LISTS, f), taken)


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
    assert st.spelled_html(html, "us") == '<p class="grey">Gray <a href="/grey-wall">cozy</a></p>\n<div>Color</div>'


def test_tidy_puts_small_things_right():
    t = st.tidy(
        {
            "title": " Grey  Waves & Sun Mural Wallpaper. ",
            "seo_title": "Grey Waves Wall Mural Wallpaper | Sun and Sea",
            "meta_sentence": "Grey waves",
            "subtitle": "A cosy mural.",
            "design_alt": "Grey waves…",
            "alt_names": ["grey wave  mural.", "", "A cosy wallpaper"],
        }
    )
    assert t["title"] == "Gray Waves and Sun Mural Wallpaper"
    assert t["seo_title"].endswith("| Sun & Sea") and t["meta_sentence"] == "Gray waves."
    assert t["subtitle"] == "A cozy mural" and t["design_alt"] == "Gray waves"
    assert t["alt_names"] == ["Gray wave mural", "A cozy wallpaper"]
    assert st.tidy(t) == t  # again changes nothing
    bold = ["**Wave mural** and **sun**", "a **wave  mural**, **sea**, **sky**, **foam**"]  # a repeat, and a fifth
    assert st.tidy({"paragraphs": bold})["paragraphs"] == [
        "**Wave mural** and **sun**",
        "a wave mural, **sea**, **sky**, foam",
    ]
    assert st.tidy(["not an object"])["title"] == ""  # an answer out of shape fails the checks, not the Save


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
        ({"meta_sentence": "Bring " + good_answer()["meta_sentence"][:-8]}, 'not "Bring"'),
        ({"subtitle": "Rolling blue wave mural wallpaper with a small red sun"}, "exactly once"),
        ({"paragraphs": good_answer()["paragraphs"][:3]}, "paragraphs: 3, there must be 4"),
        ({"paragraphs": [p.replace("**", "") for p in good_answer()["paragraphs"]]}, "0 phrases in **bold**"),
        ({"metallic": ["gold", "silver"]}, "The gold and silver effects are part of the printed artwork."),
        ({"colors": ["Blue", "Purple"]}, "colors: not on the list: Purple"),
        ({"colors": []}, "colors: pick one to three"),
        ({"tags": ["Sale"]}, "tags: not on the list: Sale"),
        ({"design_alt": ""}, "design_alt: it's missing"),
        ({"design_alt": "Image of blue waves"}, 'design_alt: take out "Image of"'),
        ({"design_alt": "x" * 126}, "design_alt: 126 characters"),
        ({"alt_names": NAMES[:3]}, "alt_names: 3, there must be 4 or 5"),
        ({"alt_names": [*NAMES, "blue  wave mural"]}, "alt_names: two are the same"),
        ({"alt_names": [*NAMES, "Tall blue waves"]}, '"Tall blue waves": it must say "mural" or "wallpaper"'),
        ({"alt_names": [*NAMES, "Blue wave mural " + "with foam " * 5]}, "characters, at most 60"),
    ],
)
def test_a_rule_broken_is_named(changes, said):
    assert any(said in p for p in check(changes)), check(changes)


def test_a_pattern_ends_in_wallpaper():
    f = facts("pattern")
    ok = {
        "title": "Blue Wave and Red Sun Coastal Wallpaper",
        "seo_title": "Blue Wave Wallpaper | Abstract Red Sun & Calm Sea",
        "alt_names": [n.replace("mural", "wallpaper") for n in NAMES],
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
        "a subtle, luminous finish",
        "a Glossy finish",
        "shimmering rose gold finish",
        "metallic finishes",
    ],
)
def test_banned_words(text):
    assert st._banned(text, facts())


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
        "luminous gold veins, a metallic shine",
        "shimmering edges and a finish line",
        "a matte finish",
    ],
)
def test_words_that_are_fine(text):
    assert st._banned(text, facts()) == []


def test_every_metal_is_said_to_be_printed():
    """Another texture's "part of the printed artwork" doesn't cover the gold."""
    f, body = facts(), good_answer()["paragraphs"]

    def said(line: str, *metals: str) -> tuple[list[str], str]:
        raw = good_answer() | {"metallic": list(metals)}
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
    good = good_answer()
    taken = st.taken_by(
        [
            {"title": "Blue  wave mural wallpaper WITH red sun", "seo": {"title": None, "description": None}},
            {"title": "x", "seo": {"title": good["seo_title"].replace("&", "and"), "description": None}},
            {"title": "y", "seo": {"title": None, "description": st.meta_description(good["meta_sentence"], FUNKYS)}},
        ]
    )
    failed = check(taken=taken)
    assert [p.split(":")[0] for p in failed] == ["title", "seo_title", "meta_sentence"]


# --- what goes on the draft -------------------------------------------------------------------------------------------


def test_the_draft_is_made_whatever_failed():
    f = facts()
    raw = good_answer() | {
        "title": "Blue Wave Mural Wallpaper with a Small Red Sun over the Sea and a Golden Evening Sky",
        "seo_title": "Blue Wave Wall Mural Wallpaper | Abstract Small Red Sun over Sea and Sky",
        "meta_sentence": "Blue wave mural " + "with rolling crests " * 8,
        "short_description": "Blue wave mural " + "with rolling crests " * 12,
        "subtitle": "Rolling blue wave mural with pale foam and a small red sun over the calm sea",
        "metallic": ["gold"],
        "colors": ["blue", "Purple", "Red", "Yellow", "Gold", "Geometric"],
        "themes": ["Other", "modern"],
        "tags": ["abstract", "Sale", "Bestseller", "Brand new", "Mural", "Nursery"],
        "design_alt": "wave " * 40,
        "alt_names": ["Photo of blue waves", "Blue waves", *NAMES[:2], NAMES[0], "Blue wave mural " * 5],
    }
    t = st.clean_text(raw, LISTS, f)
    assert (
        t["title"] == "Blue Wave Mural Wallpaper with a Small Red Sun over the Sea"
    )  # a whole word, nothing left hanging
    assert len(t["seo_title"]) <= 60 and len(t["subtitle"]) <= 70 and len(t["short_description"]) <= 190
    assert "…" not in str(t) and t["short_description"].endswith(".")
    said = st.seo_description(t, FUNKYS)
    assert said.endswith(f". {FUNKYS.meta_ending}") and 120 < len(said) <= 160
    assert t["colours"] == ["Blue", "Red", "Yellow"] and t["themes"] == ["Modern"]
    # the colours the shop has a tag for; never a status tag, a new one or a children's one. The shop's own are added at
    # Save (shopify_draft.Step.set_text)
    assert t["tags"] == ["Abstract", "Blue", "Red"]
    assert "The gold effect is part of the printed artwork." in t["paragraphs"][1]
    assert list(t["alts"]) == ["design"] and len(t["alts"]["design"]) <= 125  # the rooms' are joined at Save
    assert t["alt_names"] == NAMES[:2]  # the good ones, once each
    empty = st.clean_text({}, LISTS, f | {"name": "2 EV200 grey waves"})  # no answer
    assert empty["title"] == "2 EV200 gray waves" and empty["alt_names"] == ["2 EV200 gray waves"]


def test_only_what_the_draft_still_gets_wrong_is_told():
    f = facts()
    wrong = (
        good_answer()
        | {
            "title": "Blue Mural",
            "seo_title": "Blue Wave Wall Mural Wallpaper | Abstract Small Red Sun over Sea and Sky",  # cut to fit
            "tags": ["Abstract", "Brand new"],  # dropped
            "alt_names": ["Photo of blue waves", *NAMES[:3]],  # dropped
            "metallic": ["gold"],  # its line is added
        }
    )
    failed = check(wrong)
    assert {re.split("[:,]", p)[0] for p in failed} == {"title", "seo_title", "tags", "alt_names", "paragraph 2"}
    t = st.clean_text(wrong | {"unfixed": failed}, LISTS, f, NOTHING_TAKEN)
    assert t["unfixed"] == ["title: 10 characters, it must have 35 to 60: make it longer"]
    assert st.clean_text(good_answer() | {"unfixed": []}, LISTS, f)["unfixed"] == []

    taken = {"title": {st.norm(good_answer()["title"])}, "seo_title": set(), "meta": set()}
    t = st.clean_text(good_answer() | {"unfixed": check(taken=taken)}, LISTS, f, taken)
    assert st.still_wrong(t["unfixed"]) == [
        "Title: another product in the shop has this one: add another true detail of this design"
    ]


def test_failed_checks_by_the_names_people_know():
    stored = [  # as texts from before 27 Dec 2026 have them
        "alt_names: 3, there must be 4 or 5",
        'alt_names, "Photo of blue waves": say what it shows, not that it is a photo',
        "tags: not on the list: Beach",
        "seo_title: no word twice (blue)",
        'paragraph 2: take out "vinyl" (nothing about what it\'s made of or how it goes up)',
        "paragraphs: 5 phrases in **bold**, there must be 2 to 4 different ones",
    ]
    assert st.still_wrong(stored) == [
        "SEO title: no word twice (blue)",
        'Description, paragraph 2: take out "vinyl" (nothing about what it\'s made of or how it goes up)',
        "Description: 5 phrases in **bold**, there must be 2 to 4 different ones",
    ]
    assert st.still_wrong(None) == []


def test_cut_leaves_no_dots():
    assert st.cut("Blue waves in a living… room with a sofa", 24) == "Blue waves in a living"


def test_a_childrens_design():
    f = facts(audience="kids")
    offer = st.offered(LISTS, f)
    assert {"Nursery", "Kids Room"} <= set(offer["tags"]) and not {"Sale", "Office", "Mural"} & set(offer["tags"])
    t = st.clean_text(good_answer() | {"tags": ["Nursery"]}, LISTS, f)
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
    p = st.prompt(f, st.offered(LISTS, f))
    assert '"subject": "waves"' in p and "The photos in the listing" not in p  # nothing about the rooms picked
    # "for children": false led to "designed for adult spaces" (19 Dec 2026)
    assert "for children" not in p and '"for children": true' in st.prompt(facts(audience="kids"), st.offered(LISTS, f))
    assert 'says "mural" or "wallpaper"' in p
    assert 'says "wallpaper", never "mural"' in st.prompt(facts("pattern"), st.offered(LISTS, f))
    assert "only from: Blue, Red, Yellow, Gold." in p and "Geometric," not in p.split("- colors:")[1].split("\n")[0]
    assert "Wall Mural Wallpaper" in p and "Wall Mural Wallpaper" not in st.prompt(
        facts("pattern"), st.offered(LISTS, f)
    )
    assert "#0000ff" not in p


class Model:
    """Answers in turn from `answers`; an exception is raised."""

    def __init__(self, *answers):
        self.answers, self.prompts, self.efforts = list(answers), [], []

    def describe(self, image, prompt, schema, reasoning_effort=None):
        self.prompts.append(prompt)
        self.efforts.append(reasoning_effort)
        got = self.answers.pop(0)
        if isinstance(got, Exception):
            raise got
        return got

    def ask(self, prompt, schema, reasoning_effort=None):
        return self.describe(None, prompt, schema, reasoning_effort)


def write(*answers) -> tuple[dict, Model]:
    model = Model(*answers)
    writer = st.CopyWriter(lambda: model, np.zeros((8, 8, 3), np.uint8))
    return writer.text(facts(), LISTS, NOTHING_TAKEN), model


def test_asked_once_more_when_a_check_fails():
    good = good_answer()
    short = good | {"title": "Blue Mural"}
    worse = good | {"title": "Blue", "subtitle": "Blue"}

    text, model = write(good)
    assert len(model.prompts) == 1 and text["unfixed"] == [] and model.efforts == ["low"]
    text, model = write(short, good)
    assert text["title"] == good["title"] and text["unfixed"] == []
    assert "- title: 10 characters, it must have 35 to 60: make it longer" in model.prompts[1]
    text, _ = write(short, worse)  # never a third time: the better of the two
    assert text["title"] == "Blue Mural" and len(text["unfixed"]) == 1
    text, _ = write(short, AIError("down"))
    assert text["title"] == "Blue Mural" and text["unfixed"]


def test_a_title_taken_since_is_asked_for_afresh(tmp_path):
    # the provider keeps its answers: a text that took two tries got the same two again, and kept its title (review R4)
    sent, good = [], good_answer()
    titles = ["Rolling Blue Wave Mural Wallpaper in Red", "Blue Sea Crest Mural Wallpaper with Red Sun"]
    answers = [good | {"subtitle": "Too short"}, good | {"title": titles[0]}, good | {"title": titles[1]}]

    def handler(request):
        sent.append(json.loads(request.content)["messages"][0]["content"][0]["text"])
        answer = {"message": {"content": json.dumps(answers[len(sent) - 1])}}
        return httpx.Response(200, json={"id": "c", "choices": [answer], "credits_consumed": 1})

    http = httpx.Client(transport=httpx.MockTransport(handler))
    ai = KieProvider("key", ["m"], "i", cache_dir=tmp_path, client=http)
    writer = st.CopyWriter(lambda: ai, np.zeros((8, 8, 3), np.uint8))
    first = st.clean_text(writer.text(facts(), LISTS, NOTHING_TAKEN), LISTS, facts())
    assert first["title"] == titles[0] and len(sent) == 2
    taken = NOTHING_TAKEN | {"title": {st.norm(titles[0])}}
    assert st.repeated(first, taken, FUNKYS) == [titles[0]]
    again = writer.text(facts(), LISTS, taken, instead_of=st.repeated(first, taken, FUNKYS))
    assert again["title"] == titles[1] and again["unfixed"] == [] and len(sent) == 3
    assert "Another product in the shop already has these." in sent[2] and f"- {titles[0]}" in sent[2]


def test_alt_texts_for_a_text_without_names():
    # a draft whose text was written before the names (LW555): a small call, told what each new photo shows
    model = Model({"alts": {"04": "Waves in a hall."}}, {"alts": {"04": "Blue waves in a grey hall."}})
    writer = st.CopyWriter(lambda: model, None)
    text = {"title": "Blue Wave Mural Wallpaper", "alts": {"01": "Waves in a hall", "design": "Blue waves"}}
    tails = {"04": "behind a brass sconce in a hallway"}
    assert writer.alts(facts(), text, tails) == {"04": "Blue waves in a gray hall"}
    assert "- 04: behind a brass sconce in a hallway" in model.prompts[0] and model.efforts == ["low", "low"]
    assert "alts 04: the same as another photo's" in model.prompts[1] and "- 01:" not in model.prompts[0]


# --- the rooms' alt texts --------------------------------------------------------------------------------------------


def test_a_rooms_alt_text_is_a_name_and_the_rooms_ending():
    tails = {f"{n:02d}": f"behind sofa {n} in a living room" for n in (1, 3, 5, 6, 7)}
    alts = st.room_alts(NAMES, tails, {st.DESIGN: "Blue waves"})
    assert alts["01"] == "Blue wave mural behind sofa 1 in a living room"
    assert [a.split(" behind")[0] for a in alts.values()] == [*NAMES, NAMES[0]]  # in turn, so neighbours differ
    later = st.room_alts(NAMES, {"02": tails["01"]}, {st.DESIGN: "Blue waves", **alts})
    assert later == {"02": f"{NAMES[1]} behind sofa 1 in a living room"}  # the turn carries on from the fifth


def test_room_alt_texts_are_all_different_and_fit():
    same = dict.fromkeys(("01", "02", "03"), "in a room")
    assert len(set(st.room_alts(NAMES[:2], same, {"05": f"{NAMES[0]} in a room"}).values())) == 2  # two names, no more
    assert len(set(st.room_alts(NAMES, same, {}).values())) == 3
    # a name that makes it too long gives way to the next; when none fits, it's cut at a whole word
    long, tail = "Blue " + "wave " * 11 + "mural", "behind " + "a sofa and " * 6 + "a bed"
    assert st.room_alts([long, "Blue wave mural"], {"01": tail}, {}) == {"01": f"Blue wave mural {tail}"}
    assert len(st.room_alts([long], {"01": tail}, {})["01"]) <= 125


def test_a_patterns_names_never_say_mural():
    f = facts("pattern")
    names = [n.replace("mural", "wallpaper") for n in NAMES]
    failed = check({"alt_names": [*names, "Blue wave mural wallpaper"]}, f)
    assert 'alt_names, "Blue wave mural wallpaper": it must say "wallpaper", never "mural"' in failed
    raw = good_answer() | {"title": "Blue Wave and Red Sun Coastal Wallpaper", "alt_names": [*NAMES, names[0]]}
    assert st.clean_text(raw, LISTS, f)["alt_names"] == [NAMES[1], NAMES[3], names[0]]
    assert st.clean_text(raw | {"alt_names": ["Blue mural"]}, LISTS, f)["alt_names"] == [raw["title"]]


def test_a_rooms_ending():
    image = np.zeros((8, 8, 3), np.uint8)
    model = Model({"alt_tail": "Behind a grey sofa in a living room."})
    assert st.alt_tail(model, image, "living") == "behind a gray sofa in a living room"
    assert "down as a living room." in model.prompts[0] and model.efforts == ["low"]
    model = Model({"alt_tail": "A photo of blank wallpaper"}, {"alt_tail": "in a kids' room"})
    assert st.alt_tail(model, image, "kids") == "in a kids' room"
    for said in ('take out "photo of"', 'take out "wallpaper"', "start with behind"):
        assert said in model.prompts[1]
    # a close-up with little but the wall in it (room 38): the wall has wallpaper on it in the listing
    model = Model({"alt_tail": "in a bathroom with subtle wall texture"}, {"alt_tail": "in a softly lit bathroom"})
    assert st.alt_tail(model, image, "bathroom") == "in a softly lit bathroom"
    fine = "above white wall molding and wall sconces in a hallway"
    assert st.alt_tail(Model({"alt_tail": fine}), image, "hall") == fine
    assert st.alt_tail(Model({}, {}), image, "hall") == "in a hallway"  # nothing usable: the room alone


@pytest.mark.parametrize(
    "bad",
    [
        "in a bathroom with subtle wall texture",
        "behind a bathtub with wallpaper in a bathroom",
        "photo of a bathtub in a bathroom",
        "a white bathtub in a bathroom",
    ],
)
def test_a_rooms_ending_wrong_twice_is_never_kept(bad):
    # it's stored with the room and used on every product after (review R1)
    image = np.zeros((8, 8, 3), np.uint8)
    assert st.alt_tail(Model({"alt_tail": bad}, {"alt_tail": bad}), image, "bathroom") == "in a bathroom"
    assert st.alt_tail(Model({"alt_tail": bad}, AIError("down")), image, "bathroom") == "in a bathroom"
    long = {"alt_tail": "behind a white bathtub, " + "a tall potted plant, " * 4 + "in a bathroom"}
    kept = st.alt_tail(Model(long, long), image, "bathroom")  # only too long: cut, not dropped
    assert kept.startswith("behind a white bathtub") and len(kept) <= 80


def test_the_models_that_write_it(monkeypatch):
    monkeypatch.setenv("KIE_API_KEY", "k")
    for copy, models in (("a-model, b-model", ["a-model", "b-model"]), ("", ["v-model"])):  # empty: the vision models
        monkeypatch.setenv("AI_COPY_MODEL", copy)
        monkeypatch.setenv("AI_VISION_MODEL", "v-model")
        get_settings.cache_clear()
        assert st.copy_provider(1).vision_models == models
    get_settings.cache_clear()
