# Review: Shopify listing rules research (19 Dec 2026)

Audit of [shopify-listing-rules-2026-12-19.md](shopify-listing-rules-2026-12-19.md) against [SHOPIFY_PLAN.md](../SHOPIFY_PLAN.md), [shopify-shop-read-2026-12-19.md](shopify-shop-read-2026-12-19.md), the Step 1 codebase (`api/shopify_draft.py`, `engine/choose.py`, `scripts/guide_template.py`), and primary Google/Shopify documentation.

## Verdict

The research is unusually disciplined: all 20 character-count examples check out, nearly all cited Google/Shopify limits and SEO study figures match their primary sources, and Section 8 is candid about unknowns. **Do not approve Section 2 as written yet.** There is one structural Step 2 blocker (the text-only inputs in the codebase do not contain the visual facts Section 2 demands), five platform-policy errors/omissions, and several rule contradictions and code-check edge cases that will break or misbehave when implemented.

---

## 1. Critical Step 2 blocker (codebase proof)

### The text-only pipeline does not have the facts Section 2 requires

- **What the rules demand:**
  - `L26`: "Only facts it was given: the design's description, each room's description, mural or pattern."
  - `L28`: "No sentence that would fit any other design, and no two fields with the same text."
  - `L62–66`: Four paragraphs (140–200 words) describing what the design shows, its colors, **how the artwork looks (paint/texture/metallic effects)**, 2–5 rooms + pairings, and interior styles — plus 6 more distinct fields (Title, SEO title, Meta description, Short description, Subtitle, Design alt text).
  - `L75`: Room alt texts in the form `[design phrase] [in / behind / beside] [room] with [2–3 things its description names]`.
- **What the codebase actually gives Step 2:**
  - [SHOPIFY_PLAN.md:44](../SHOPIFY_PLAN.md#L44): Step 2 is **"text only, from what the app already knows"**.
  - [api/shopify_draft.py:188-210](../../api/shopify_draft.py#L188-L210) (`facts_of`): passes only `id`, `sku`, `name`, `kind`, `repeat_in`, `p.design_json`, and per-room `slot`, `label`, `room_type`, and `room.get("summary", "")`.
  - [engine/choose.py:79-105](../../engine/choose.py#L79-L105) (`DESIGN_PROMPT` / `DESIGN_SCHEMA`): `design_json` contains only 7 compact fields — `subject` ("in a few words"), `style` (1–4 words), `theme_tags` (≤6), `audience`, `palette_hex` (3–5 `#rrggbb` hex codes), `mood` (1–3 words), `focal` (bool). It has **no field for paint/texture effects, composition details, or whether a hex like `#c8a24b` is metallic gold vs. flat ochre/mustard**.
  - [engine/choose.py:59](../../engine/choose.py#L59) (`ROOM_PROMPT`): `room["summary"]` is `"one short sentence about the room, for the shop's staff"`, not guaranteed to name 2–3 decor objects. Meanwhile `facts_of()` drops existing `room` fields (`style`, `theme_tags`, `light`, `shot_type`, `people`, `pets`).
- **Result:** With current inputs, a text-only model cannot produce EV181/EV164-grade detail (`L173–176`, `L192–193`: `"cobalt flowers, leafy stems, ivory blossoms and warm gold-toned panels"`) or reliably detect metallic effects (`L64`) without either **hallucinating visual facts** (violating `L26`) or emitting **generic boilerplate** across ~260–320 total words (violating `L28`).
- **Additional upstream leak:** [engine/choose.py:49-50,81,86](../../engine/choose.py#L49-L50) prompt the vision model with British English (`cosy`, `colours`, `watercolour`), feeding British spelling into `facts_of()` before Step 2 runs.
- **Fix required before Step 2:** Either pass the 1024 px design preview into Step 2's call (already permitted for description by `CLAUDE.md` non-negotiable 1, see [engine/choose.py:3](../../engine/choose.py#L3)), or expand `DESIGN_SCHEMA` (visual composition, finish/metallic/texture cues) and pass full room descriptors (`style`, `light`, `shot_type`, `people`, `pets`, plus richer furniture list in `summary`). Also switch `engine/choose.py` prompt examples to US English.

---

## 2. Factual errors and misstated platform rules

### 2.1 Direct handle setting on a draft is documented — not "unverified" (`L134`, `L306`)

- **Claim (`L306`):** Lists *"Whether the app can set the address on a draft directly"* under *"What couldn't be verified"* and proposes a fallback workaround (duplicate under a fake keyword+SKU title, then rename).
- **Proof:** Shopify Admin GraphQL `ProductUpdateInput` explicitly supports `handle: String` (and `redirectNewHandle: Boolean`). [api/shopify_draft.py:99,564](../../api/shopify_draft.py#L564) already executes `productUpdate(product: $p)` in `set_text()`. Passing `"handle"` in that mutation is standard documented API behavior; the fake-title workaround is unnecessary.

### 2.2 Google Shopping does not ban your own brand/shop name in titles (`L27`, `L265` vs `L271`)

- **Claim (`L27`, `L265`):** Attributes banning `"Funky Designs"` in titles to Google Shopping (`answer/6324415`: *"not allowed in Shopping titles or descriptions (shop name...)"*).
- **Proof:** Google Merchant Center [`answer/6324415`](https://support.google.com/merchants/answer/6324415) prohibits promotional text and non-brand retailer suffixes, **not** the product's brand — it recommends including `brand` when differentiating. Meanwhile the report's own `L271` cites [`answer/6324351`](https://support.google.com/merchants/answer/6324351): for custom/in-house products, your shop name **is** the `brand`.
- **Correction:** Leaving `"Funky Designs"` out of titles and SEO titles is still the right **Practice / Judgement** call (60-char SEO budget; McAlpin Q1 2025 found Google strips brands in ~63% of title rewrites), but it should be labelled **Practice / Judgement**, not a Google Shopping prohibition.

### 2.3 Google's AI text disclosure rule is a requirement ("must"), not "should" (`L227`)

- **Claim (`L227`):** *"Google says AI-written titles and descriptions should be sent in separate, labelled fields."*
- **Proof:** Google Merchant Center [`answer/14743464`](https://support.google.com/merchants/answer/14743464) states that AI-generated titles and descriptions **must** be submitted via `structured_title` / `structured_description` with `digital_source_type: trained_algorithmic_media` instead of standard `title` / `description` (and confirms Google prioritizes standard `title`/`description` if both are supplied).
- **Correction:** The report's practical default (proceed because Shopify's Google & YouTube app lacks support, human-edit drafts, watch Merchant Center) is realistic, but the policy status must be recorded accurately as a **mandatory specification requirement**, not optional advice.

### 2.4 Google Shopping image risks are misframed and miss two real issues (`L230`, `L269`)

- **Claim (`L230`, `L269`):** *"Google bans text on the main image and says additional ones must meet the same rules."*
- **Proof 1 (policy scope):** Google [`answer/12158684`](https://support.google.com/merchants/answer/12158684) specifically prohibits **promotional overlays, calls to action, prices/shipping text, watermarks, and retailer logos/badges**, not literally all text. [`answer/6324370`](https://support.google.com/merchants/answer/6324370) permits staging and in-use context on additional images while maintaining baseline image quality/overlay compliance.
- **Proof 2 (missed brand overlay in codebase):** [scripts/guide_template.py:31,152](../../scripts/guide_template.py#L152) renders `"Funky Designs"` in a 78.8 px header bar at the top of the Shopify measuring guide (`11-how-to-measure`). That is a **retailer brand/logo overlay** directly implicating `12158684`, not just neutral instructional text.
- **Proof 3 (omitted `image_link` vs `lifestyle_image_link` check):** [SHOPIFY_PLAN.md:14](../SHOPIFY_PLAN.md#L14) makes Slot 1's staged room mockup image #1 (`image_link`) and the standalone artwork (`00-design.webp`) image #2. Google [`answer/6324350`](https://support.google.com/merchants/answer/6324350) recommends a solid white/neutral background for `image_link` and has a separate `lifestyle_image_link` for staged room shots (staged `image_link` is allowed when the product is clearly depicted without overlays). Check 3 (`L237`) should verify how Google renders image #1 as well as the guides.

### 2.5 Sending `short_description` to Google Shopping (`L56`, `L228`) has an unstated SEO/matching cost

- **Claim (`L56`, `L228`):** Recommends mapping `custom.product_short_description` (130–190 chars) as Google Shopping's description via Shopify Channel Mapping to avoid the fixed blocks' delivery/capitals/symbols.
- **Proof:**
  - Google [`answer/6324468`](https://support.google.com/merchants/answer/6324468) recommends **500–1,000 characters** and emphasizes including key product attributes (material, size, type) for Shopping query matching.
  - Section 2 (`L27`) explicitly **bans** `short_description` from mentioning materials, application methods, or sizes.
  - Using bare `short_description` as Google's `description` strips `"peel and stick"` (the report's #1 keyword at 201,000/mo on Google, `L279`), `"vinyl"`, `"pre-pasted"`, `"traditional"`, and dimensions from the Shopping feed description.
- **Better option:** Shopify Channel Mapping ([`channel-mapping`](https://help.shopify.com/en/manual/online-sales-channels/channel-mapping)) supports **combining fields and typed text**. If you remap Google's description later, combine `short_description` (or a clean metafield holding the 4 paragraphs) with a policy-clean static sentence naming the 4 materials/methods, rather than sending bare 130–190 char `short_description`.

---

## 3. Internal contradictions, rule flaws, and Step 1 code mismatches

### 3.1 `Removal type = Removable` contradicts the report's own evidence bar (`L27`, `L101`, `L125`, `L215`, `L221`)

- **Proof:** `L27` bans `"removable"` from text as unproven/fixed-block scope, and `L215` asks the owner (*"Facts only you have"*) whether Pre-pasted and Traditional papers come off dry. Yet `L101`, `L125`, and `L221` instruct setting `Removal type = Removable` on both model products **before Step 2**.
- Because `shopify.wallpaper-removal-type` is a **product-level** metafield (not variant-level), setting `Removable` implies it for all 4 application methods. That contradicts the stricter standard the report applies to `"Responsibly sourced"` (`L210`) and `"PVC-free"` (`L248`). Leave `Removal type` empty until `L215` is confirmed.

### 3.2 Unbudgeted shop-wide uniqueness scan (`L112`, `L129`, `L133–136`)

- **Proof:** `L112` requires code checks on every Save confirming that `title`, `SEO title`, and `meta description` are **"not already in the shop"**.
- [api/shopify_draft.py:81-84,442-451](../../api/shopify_draft.py#L442-L451) (`Step.lists`) currently reads only `productTags` and `metaobjects` — it does **not** fetch existing products. Checking all 556+ products requires paginating `products(first: 250)` (≥3 GraphQL pages per Save, scaling linearly with catalog size), plus defining whether Drafts/Archived products count and how normalization (case, `&` vs `and`, whitespace) works.
- Neither [SHOPIFY_PLAN.md](../SHOPIFY_PLAN.md) nor Section 3's *"What this changes in the plan"* (`L133–136`) accounts for this extra API work.

### 3.3 Existing bugs/mismatches in `api/shopify_draft.py` against Section 2 (`L112`, `L116`)

Inspecting [api/shopify_draft.py:229-265](../../api/shopify_draft.py#L229-L265) shows four concrete adjustments needed in Step 2 (only one of which — `70/320 → 60/160` — is noted in `L116`):

1. **Ellipsis leak on alt text truncation:** `_one_line()` (`L231`) appends `"…"` (U+2026) when cutting, and `clean_text()` (`L251`) strips only `.!?,;:`. A truncated alt text will end in `"…"`, violating *"no trailing punctuation"* ([SHOPIFY_PLAN.md:137](../SHOPIFY_PLAN.md#L137)).
2. **Silent alt-text deletion on duplicate:** `clean_text()` (`L252`: `if alt and alt not in alts.values()`) drops duplicate alt texts to `""`, contradicting `L112` (*"one for each image"*).
3. **Hard vs. soft limits unspecified for `short_description` and `title`:** `clean_text()` (`L255, L259`) caps `title` at `255` (rule `L31`: never over `70`) and `short_description` at `600`, while `L56` gives `130–190` without stating whether `190` is a hard retry cap or a soft target (unlike Title/SEO/Meta, which explicitly state *"never over X"*).
4. **Meta description fallback truncation order (`L50–51`, `L116`):** Cutting the concatenated meta description at `160` would chop the fixed 49-char ending. Code must truncate the **model sentence** to `≤110` chars (ensuring terminal `.` before the space), then append the 49-char ending. Also note: by the report's own mobile display figure (`120` chars, `L53`), appending the fixed ending at char `91–106` means mobile SERPs will routinely cut off the 4-method list mid-word (`"Peel and stick, pre-pasted..."`).

### 3.4 Deterministic tag rules misassigned to the LLM & over-broad room tagging (`L85–86`, `L89`, `L110`)

- **Always-on room tags (`L85`, `L89`):** Requiring `Bedroom, Livingroom and Office always` on every product has two flaws:
  1. If a tag is truly always applied, it belongs in **Code** (`SHOP_WIDE_TAGS` in [api/shopify_draft.py:46](../../api/shopify_draft.py#L46)), not the **Chat model** (`L110`).
  2. Tagging `Nursery` and `Kids Room` designs with `Office` and `Livingroom` puts children's murals in unrelated collections and directly contradicts `L89` (*"tags fill your collections, and AI shopping channels now read them, so a wrong one misleads"*). It also exceeds live shop practice ([shopify-shop-read-2026-12-19.md:31](shopify-shop-read-2026-12-19.md#L31): *"Most also have Bathroom and Office"*, not all).
  - **Fix:** Apply `Bedroom`, `Livingroom`, `Office` by default only when `audience != "kids"` (or let the model pick room tags based on `audience` and room suitability), and verify whether `"Kids Room"` exists in the live 60-tag list (it is not among the 42 collection tags in [shopify-shop-read-2026-12-19.md:40](shopify-shop-read-2026-12-19.md#L40)).
- **Color-to-tag sync (`L86`, `L110`):** *"Every colour in the Color field is also a tag, when the shop has that tag"* is deterministic and should be enforced in **Code** (intersecting chosen `colours` with `lists["tags"]`), not delegated to the LLM (`L110`). Per [shopify-shop-read-2026-12-19.md:37,40](shopify-shop-read-2026-12-19.md#L37), 11 of the 18 allowed colors are collection tags and 7 (`Bronze`, `Silver`, `Clear`, `Rose gold`, `Navy`, `Purple`, `Red`) are not (with `Red` in the 60 shop tags, `L75`).

### 3.5 Banned-word & metallic code-check edge cases (`L27`, `L64`, `L112`)

If `L112` implements *"the banned words above, as whole words"* literally on every model field, four immediate false positives / gaps occur:

1. **`words in capitals` (`L27`):** Rejecting all uppercase tokens breaks legitimate acronyms (`3D`, `UV`, `US`, `UK`, `NY`, `LA`, `DIY`) and Roman numerals (`II`, `III` — cf. competitor Photowall's `Circles Mid-Century III`, `L293`). Google [`answer/6324415`](https://support.google.com/merchants/answer/6324415) explicitly allows standard acronyms. Needs an explicit allowlist or a check targeting shouting words (≥3 uppercase letters not on an acronym allowlist).
2. **`sizes` (`L27`):** Must mean numeric dimensions/units (`24"`, `100x80`, `ft`, `cm`, `in`, `custom sizing`), not size adjectives like `"large"` (used in EV181's own approved examples on `L173`, `L174`, `L176`).
3. **`best` (`L27`):** A whole-word ban on `best` rejects benign room-pairing English (`"works best in"`, `"best suited for"`). Ban promotional phrases (`"best quality"`, `"best price"`, `"the best wallpaper"`, `"bestseller"`) instead of bare `"best"`.
4. **`materials` (`L27`) & metallics (`L64`):** `L27` bans `polyester, vinyl, non-woven, PVC` but omits `paper` (two of the four materials are paper), and does not distinguish product substrates from visual art motifs (e.g., faux wood paneling — note `paneling` is in `L25` — or watercolor paper texture). For `L64`, specify behavior when **two** metallic colors are picked (e.g. Gold + Silver), and note that choosing `"Gold"` for a flat mustard/ochre tone (no Mustard/Ochre exists in the shop's 24-color list, [shopify-shop-read-2026-12-19.md:37](shopify-shop-read-2026-12-19.md#L37)) would trigger `"The gold effect is part of the printed artwork."` even with no metallic effect.

### 3.6 Subtitle rule (`L13`, `L59`) works around a 1-line theme bug (`L247`)

- **Proof:** `L59` justifies requiring `"wallpaper"` or `"mural"` in every subtitle because *"on your pages the subtitle is the closest thing to [a main title]"*, while `L247` states *"The theme shows no product title on the product page, and the page has no main heading (H1)... It's one change in the theme, for every product."*
- **Implication:** Once the theme renders the product title as `<h1>` (which already contains `"Mural Wallpaper"` or `"Wallpaper"`), forcing `"wallpaper"`/`"mural"` into the subtitle immediately underneath repeats the product noun twice at the top of the page. Fix the theme `<h1>` first; treat `"wallpaper"`/`"mural"` in the subtitle as an optional style choice rather than an H1 substitute.

---

## 4. Verified correct (audit check)

| Area checked | Result | Proof |
|---|---|---|
| Character counts & arithmetic (`L51`, `L78`, `L170–194`) | **20/20 exact** | Verified in Python: meta ending `49` (+1 space = `50`; `90–105 + 50 = 140–155`), measuring guide `108`, materials guide `112`, all EV181 and EV164 lengths exact (EV181 opening `L176` is `158` rendered plain text, `162` with `**`). |
| Step 1 code limits (`L116`) | **Confirmed** | [api/shopify_draft.py:62-64,257-258](../../api/shopify_draft.py#L257-L258): `seo_title` = `70`, `seo_description` = `320`, `SUBTITLE_MAX` = `70`, `SHORT_DESCRIPTION_MAX` = `600`, `ALT_MAX` = `125`. |
| Google Search title & snippet docs (`L258`, `L260`) | **Confirmed** | Google `title-link` & `snippet`: no hard `<title>` char limit (pixel truncation), uses main visual title / `<h1>` as fallback, rewrites boilerplate/site-name repetition, generates most snippets from page content. |
| Google Search variant structured data (`L271`) | **Confirmed** | Google `product-variants` docs require a unique variant identifier (e.g., `sku` or `gtin`) per `Product` inside `ProductGroup`. |
| Google Merchant Center core limits (`L265–271`) | **Confirmed** (except §§2.2–2.4 above) | `6324415` (150 max / ~70 visible; sample title starts with `"sample"`), `6324468` (5,000 max / 160–500 critical window; no promotional text, shipping, links), `6324487` (up to 3 colors separated by `/`, primary first; `"multicolor"` invalid), `7162856` (sample representation), Google category `2334` = `Home & Garden > Decor > Wallpaper`. |
| Shopify SEO, alt text, Catalog & Channels (`L258`, `L262`, `L272–273`, `L297`, `L299`) | **Confirmed** | `adding-keywords` (70 max / 60 recommended title, 160 meta description, ≥250 words per product page); `add-alt-text` (125 recommended / 512 max); `global-catalog-extension` (`catalog.filters.attributes` supports only `Color`, `Size`, `Target gender`); `optimizing-products` (AI channels read tags, type, vendor, collections); `channel-mapping` (metafield mapping & value combining); `product-variant-publishing` (released **7 May 2026**). |
| Industry studies (`L258`, `L260`, `L262`) | **Confirmed** | McAlpin Q1 2025 (~76.04% title rewrites, ~63% brand removals); Zyppy (51–55 / 51–60 char lowest rewrite rate); Ahrefs 2020 (62.78% ≈ 63% meta description rewrites); NN/g 2014 (20% e-commerce task failures from missing/unclear product info). |
| Live-edit transparency (`L210`, `L309`) | **Internally consistent** | Differences in EV181 between [shopify-shop-read-2026-12-19.md](shopify-shop-read-2026-12-19.md) (179 short desc, 160 meta, 2 methods, no sustainability) and this report (187, 163, 4 methods, `Responsibly sourced`) are explicitly accounted for on `L210` and `L309`. |

---

## 5. Not independently verified in this audit

To avoid assumptions, the following claims in the report were **not** independently re-verified from this workspace (no live Shopify Admin API or live web fetch access in sandbox):

1. **Live-shop audit counts (Sections 4 and 6):** all 556-product and 13-recent-product statistics (27 film-reel short descriptions, 14 woodland bears, 25 Nov 1–19 products, 53 `-copy` handles, 16 shared SEO titles, 42 shared meta descriptions, 7 duplicate SKUs, etc.).
2. **Live storefront rendered HTML (`myfunkydesigns.com`):** whether `<title>` omits the shop name suffix, whether product pages truly lack an `<h1>`, and whether empty alt text falls back to product title.
3. **Raw `Shopify/product-taxonomy` `v2026-08` YAML contents (`L126`, `L231`, `L299`):** exact attribute count on `Wallpaper` (10) vs `Wall Murals` (5), and whether Shopify's `Finish` attribute omits `Semi-gloss`.
4. **Search demand & competitor sample (`L275–293`):** eRank monthly volume figures, 5-year Google Trends averages (28 vs 14), and the 18 competitor product pages.

---

## 6. Changes to make before approving Section 2

1. **Resolve the Step 2 visual-input gap (§1):** decide whether Step 2's text call receives the 1024 px design preview (simplest, solves visual detail + metallic detection) or whether `DESIGN_SCHEMA` and `ROOM_PROMPT`/`facts_of()` are expanded first; fix British prompt words in `engine/choose.py`.
2. **Use `productUpdate(handle: ...)` directly (§2.1):** drop the "unverified" caveat and fake-title copy workaround in `L134` / `L306`.
3. **Fix three Merchant Center details (§2.2–2.5):** relabel `"no Funky Designs"` as **Practice / Judgement**; note `structured_title`/`structured_description` as a **mandatory** Google spec (still pragmatically deferred); inspect `"Funky Designs"` header on `11-how-to-measure` and image #1 in Quick Check 3; do **not** map bare `short_description` to Google Shopping without appending materials/methods.
4. **Hold `Removal type = Removable` until `L215` is answered (§3.1):** do not bake an unverified product-level claim into both model products.
5. **Tighten code-vs-LLM boundaries and validator rules (§3.2–3.5):**
   - Move color-to-tag syncing to **Code**; make `Office`/`Livingroom` conditional on `audience != "kids"` (and verify `"Kids Room"` exists in live tags).
   - Explicitly add the paginated shop-wide uniqueness query to Step 2's plan (or drop SEO/meta uniqueness checks and check title only).
   - Define hard caps for `short_description` (190 vs 600), acronym allowlist for capitals, numeric-only pattern for `sizes`, phrase-level bans for `best`, multi-metallic handling for `L64`, sentence-first truncation for `meta_description`, and fix `_one_line` ellipsis + duplicate-alt dropping in `api/shopify_draft.py`.
6. **Fix the theme `<h1>` before treating subtitle as an H1 substitute (§3.6).**
