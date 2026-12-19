# Shopify: the listing rules (19 Dec 2026)

For [SHOPIFY_PLAN.md](../SHOPIFY_PLAN.md), "Before step 2, separately: the listing rules". **Approved by the owner on 19 Dec 2026:** step 2's prompt, schema and code checks are built from section 2. Corrected the same day after [a review](shopify-listing-rules-review-2026-12-19.md), each point checked against the code, the shop's data and Google's and Shopify's pages. Based on Google's and Shopify's own pages, SEO studies, 18 product pages from 11 competitors, search figures, and a read-only look at the live shop at about 12:20 on 19 Dec 2026: all 556 products lightly, the 30 newest in full. "The recent products" are the 13 made since 20 Nov 2026 (EV159–EV165, EV167, EV169, EV170, EV179–EV181).

## 1. Result

**Your recent products are already close to what Google and Shopify advise, so the rules mostly write down what you do now.** Titles, text lengths, the four paragraphs, the tags and the SKU in the URL all stay. None of the evidence shows that text length or wording moves a page up in Google: these rules are about showing in full, being accurate, and passing Google Shopping's checks.

What changes from today's listings:
- **US spelling everywhere** (owner, 19 Dec 2026), enforced in code on everything sent to Shopify. 12 of the 13 have a British spelling somewhere ("colour", "grey", "cosy").
- **SEO title:** no "| Funky Designs" (9 of 13 have it), and murals say "Wall Mural Wallpaper" there, which covers both phrases people search for.
- **Meta description:** opens with the design, not "Create a…" or "Refresh your…" (9 of 13), and ends with one fixed line naming the four application methods.
- **Subtitle:** says "wallpaper" or "mural" (1 of 13 does). It's the only heading about the product that shoppers see on your page.
- **Color field:** at most three real colours, no patterns such as Geometric.
- **Alt texts:** no full stop, shop name or "mockup", and the two guides get one too.
- **Category fields:** all four methods on every product (1 of 13 today), and Material filled from the model products.

**One thing must change in step 2's plan:** the chat model has to see the design. Today it would get only a few words about it ("painted floral arrangement", for one real product), too little for these rules without making things up.

**Four things to fix on the two model products first** (section 5), or every draft copies them. The main ones: EV164's description has no Vinyl or Traditional block, and EV181 says "Removable" for all four materials.

## 2. The rules (approved)

Reasons are marked by where they come from: **Google** and **Shopify** (their own pages), **Practice** (studies and SEO advice), **Shop** (your products), **Judgement** (mine). Links are in section 7.

### Every field the chat model writes
- **US English, always** (owner): color, gray, cozy, paneling, molded, watercolor. The code checks every field and alt text, as the app's own descriptions of designs and rooms have British spellings in them. *Shop: sells in the US, and its tags and colours are already US-spelled.*
- **Only what it can see or was given:** the design itself (the preview the app already keeps, at most 1024 px), its description, each room's description, mural or pattern. *Google: check all AI-written text for facts.*
- **Never:** Funky Designs, the SKU, Etsy; measurements (inches, feet, cm; "large" is fine); what it's made of or how it goes up (polyester, vinyl, paper, non-woven, PVC, peel and stick, pre-pasted); samples, custom sizing; price, sale, "free shipping", delivery; praise such as "best quality", "the best wallpaper" or "high quality" ("works best in" is fine); removable, washable, waterproof, eco-friendly, non-toxic; links, emoji, capitals for emphasis (3D or US are fine). *Google: not allowed in Shopping titles or descriptions (shop name, price, shipping, links, capitals). The rest: your fixed blocks' job, or not proven.*
- **No sentence that would fit any other design**, and no two fields with the same text. *Google: near-identical pages and mass-produced text are what it acts on.*

### Title
**35–60 characters, never over 70.**
- Mural: `[Style or subject] Mural Wallpaper in [up to 3 colors]`, or `… with [main motif]`. Always says Mural (owner).
- Pattern: `[1–2 colors] [motif] [style] Wallpaper`. Ends in Wallpaper, never says Pattern (owner).
- Title case, "and" not "&", no `|` or dashes; commas only in a list of colours.
- Different from every other title in the shop.

*Google: shoppers usually see 70 characters or fewer, so the design and product type come first. It also advises using all 150, to match more searches. Judgement: kept short, as the same title is on your site (section 5).*

### SEO title
**45–60 characters, never over 60.**
- `[design + product noun] | [a second true phrase: motif, style or colors]`, with "&" for "and". No word twice.
- Murals say **Wall Mural Wallpaper** here (owner, 19 Dec 2026: both phrases): it contains "wall mural" and "mural wallpaper" without repeating a word, and Google suggests it as a search. That leaves 36 characters for the design and the second phrase, so the design is named in one to three words: "Desert Dunes", not "Desert Dunes and Turquoise Sea". Patterns say Wallpaper.
- A style few people search for (Bauhaus) gets a searched word beside it that's true of the design (geometric, abstract, floral).
- No shop name. Not the same as the title. Never empty.

*Shopify: 60 recommended, 70 at most. Practice: 50–60 is changed least by Google, and the shop name is what it removes most. Shop: your theme adds no shop name of its own, so all 60 characters are yours; left empty, it shows the product title cut at 70.*

### Meta description
**140–155 characters, never over 160, one paragraph.**
- The chat model writes one sentence of 90–105 characters about the design: what it is, the motif, the colours. It starts with the design, not an instruction.
- The code adds the same ending to every product: "Peel and stick, pre-pasted, vinyl or traditional." (49 characters and a space). If it's too long, the sentence is cut, never the ending: to 109 characters at a whole word, then a full stop, so the whole is 160 at most.

*Shopify: 160. Practice: about 155–158 characters show on a computer and about 120 on a phone, so the design comes first. Judgement: "peel and stick wallpaper" is the most searched specific phrase, all four methods are always true, and a fixed line keeps the model out of materials.*

### Short description
**130–190 characters, never over 190 (the shop's field takes 600).** One or two sentences: what the design shows, its colours, the kind of interior. *Shop: all 13 fit.*

### Subtitle
**45–65 characters, never over 70 (the field's limit).** One line, only the first word and names in capitals, no full stop, says "wallpaper" or "mural" once, and isn't the title. *Google: wants a clear main title on the page. Shop: on your pages the subtitle is the closest thing to one (section 6).*

### Description
**Four paragraphs of 30–60 words, 140–200 in all, then the model product's fixed blocks.**
1. What it is and what it shows. The design, product noun and main colours are in the first 160 characters.
2. Colors and how the artwork looks. Any paint or texture effect is called part of the artwork. If the design looks metallic, say "The gold effect is part of the printed artwork." (or the silver, or "The gold and silver effects are…"). Not for flat yellow, mustard or gray.
3. Two to five rooms it suits, and what to pair it with. A mural can say it's one panoramic scene, not a repeating pattern.
4. The interior styles it suits.

- Bold 2–4 different phrases that name this design ("blue and gold floral wallpaper"), not general ones ("modern wallpaper"). The main phrase appears at most twice in all (both counts are my judgement: Google gives none).
- No headings, lists, links or emoji in the written part.

*Google: no preferred word count; for Shopping, the first 160–500 characters matter most. Practice: bold helps a little, only if it's rare. Shop: your four-paragraph order is also the common one among competitors.*

### Alt texts
**At most 125 characters, one line, each different, no full stop at the end.**
- **Room:** `[design phrase] [in / behind / beside] [room] with [up to 3 things its description names]`.
- **The design on its own:** the motif and colours.
- **Never** "image of", "mockup", the shop name or the SKU.
- **Measuring guide:** fixed text, not the model's: "How to measure your wall for wallpaper: standard, multiple and sloped walls, and walls with a door or window" (108).
- **Materials guide:** the file's own alt text, set once by you (section 5).

*Google: alt text is the most important thing you can say about an image, in context and without keyword lists. Shopify: 125 recommended, 512 at most. The full stop is a style choice: the 6 recent murals have one, the 7 patterns don't.*

### Tags
- **From the model product:** Wallpaper, New, Peel and Stick, Pre-pasted, and Mural on murals.
- **Added by the code:** Bedroom and Livingroom always; Office, except on children's designs (the app's design description already marks them); every colour in the Color field that the shop has as a tag.
- **The chat model:** every other shop tag that's true of the design (owner), spelled as the shop spells it. Bathroom unless it clearly doesn't suit; Nursery and Kids Room only for children's designs; California, Colorado and Florida only if the design shows them.
- Never Sale or Bestseller (owner), never a new tag.

*Shopify: tags fill your collections, and AI shopping channels now read them, so a wrong one misleads. They're not a place for extra keywords. Shop: of your 232 products tagged Nursery or Kids Room, 222 have Bedroom and 215 Livingroom, but only 26 Office.*

### URL handle
**At most 60 characters. Made by the code, not the model:** the title in lower case without "and", "in", "with", "the": `blue-gold-floral-mosaic-wallpaper`. Over 60, words drop from the end. Never changed afterwards. *Google: readable words and hyphens; words in a URL count for very little.* **Changed after approval (owner, 19 Dec 2026): no SKU.** Examples further down still have it.

### Category fields
| Field | Rule | By |
|---|---|---|
| Color | 1–3 of the shop's colours, main one first. Not its five pattern entries (Floral, Animal, Camouflage, Geometric, Striped), and not Multicolor | Model |
| Theme | 1–3 of the shop's themes, most specific first. Never Other. None fits: cleared, as planned | Model |
| Application method | All four, and Requires paste, Shopify's own term for traditional (owner, 19 Dec 2026) | Code |
| Material | Polyester, Vinyl, Paper | Code (changed 19 Dec 2026; was the model product) |
| Sustainability | Responsibly sourced (owner, 19 Dec 2026: the supplier can back it) | Code (changed 19 Dec 2026; was the model product) |
| Removal type | Removable: peel and stick is (owner, 19 Dec 2026; was empty) | Model product |
| Finish, pattern match, washability | Empty | Model product |
| Product category | Wallpaper, for murals too | Model product |

*Google: one main colour and up to two others, and no general terms like "multicolor". Shopify does allow patterns in this field; leaving them out is my judgement, as tags and theme already carry them. No limit is published for themes: 10 of your 13 have three or fewer.*

### Who does what
| Chat model | Code |
|---|---|
| Title, SEO title, the meta description's sentence, short description, subtitle, four paragraphs with bold marked, alt texts for rooms and the design, colours, themes, design tags, and which metallic effects the design shows, if any | Handle, the meta description's ending, the measuring guide's alt text, application method, shop-wide, room and colour tags, fixed blocks after the paragraphs |

**Checks in code, on every answer:**
- Lengths, and the hard limits: title 70, SEO title 60, meta description 160, short description 190, subtitle 70, alt text 125.
- Mural or Wallpaper in the title, never Pattern; "Wall Mural Wallpaper" in a mural's SEO title; "wallpaper" or "mural" in the subtitle.
- The banned words, as whole words or phrases, only where there's one meaning: "best quality", not "best"; numbers with a unit, not "large". "Paper" is left to the prompt, as it can describe the artwork. Capitals: words of three letters or more, apart from a short list of abbreviations.
- Four paragraphs and their word counts; 2–4 bold phrases; the printed-artwork line when the model says the design looks metallic, not whenever Gold is picked.
- Alt texts all different, one for each image; picks only from the shop's lists.
- Title, SEO title and meta description not already in the shop, ignoring case, spaces and "&" for "and". This reads every product once at each new draft: three pages of 250 today.
- British spellings are swapped from a short list, and an alt text's final full stop is removed.

A later Save's new rooms follow the same alt text rules.

**If a check fails:** ask once more, naming what failed. If it fails again, cut to length at a whole word with no "…", drop picks that aren't allowed, keep a repeated alt text (your theme shows the product title for an image without one), and make the draft anyway: you check it before it goes live.

**Step 1's code to adjust:** the limits (it allows 255 for the title, 70 for the SEO title, 320 for the meta description, 600 for the short description); a cut alt text ends in "…"; a repeated alt text is dropped; cutting the whole meta description would cut the fixed ending.

## 3. The plan's open choices, settled

| Choice | Recommendation | Why |
|---|---|---|
| **SKU in the URL** | ~~Keep it, on new products~~ **Dropped** (owner, 19 Dec 2026) | It neither helps nor hurts in Google, and none of the 18 competitor pages has one. But all 13 recent products do, it makes every address unique, and support can tell the product from the link. Don't change existing addresses: each change needs a redirect, for no proven gain |
| **Text lengths** | Title 35–60 · SEO title 45–60 · meta 140–155 · short 130–190 · subtitle 45–65 · description 140–200 words · alt text up to 125 | Close to what you write now; the hard limits are in section 2 |
| **Material** | **Fill:** Polyester, Vinyl, Paper | All three are in your own product text. EV181 has Vinyl and Paper; Polyester needs adding once. Little benefit today: I found no channel documented as reading it |
| **Removal type** | ~~Leave empty until you confirm it~~ **Removable** (owner, 19 Dec 2026) | Your pages say "Removable" of the two peel and stick materials and nothing of the two papers, and the field covers the whole product. EV181 has it set: clear it, or every mural draft copies it |
| **Finish** | **Leave empty** | Two materials are matte and two semi-glossy, and Shopify's list has no semi-gloss. Your fixed blocks already say it for each material |
| **Pattern match** | **Leave empty** | It depends on how the rolls are printed, which your pages don't say |
| **Washability** | **Leave empty** | Only one material of the four, the vinyl, is described as wipeable, and not which of Shopify's grades that is |
| **Unique titles** | **Yes, checked by the code** | Neither Google nor Shopify requires it, but Google asks for distinct page titles, and no two of your 556 products share a title today. On a clash, the model adds another true detail |

Material and the empty ones need no code: set or cleared on the two model products, they come with each copy. Finish, pattern match and washability don't exist as fields in your shop yet, so leaving them empty costs nothing.

**What this changed in the plan:**
- **The text call gets the design's preview** (at most 1024 px), not text only. CLAUDE.md allows it, for description, and the AI interface already has a call that takes a picture (`describe()`).
- The handle is made by the code with the SKU, not left to the copy's title, and set with `productUpdate`, which has a field for it ([Shopify](https://shopify.dev/docs/api/admin-graphql/latest/input-objects/ProductUpdateInput)).
- The check for repeated titles and SEO text reads the shop's products at each new draft.
- The measuring guide's alt text is fixed, not the chat model's.
- The optional to-do "set the mural model product's category to Wall Murals" is dropped (section 5).

## 4. Checked against the 13 recent products

| Rule | Already comply | What would change |
|---|---|---|
| Title: length, Mural / Wallpaper, no separators | **13 of 13** | Nothing |
| SEO title, 45–60 characters | **13 of 13** | |
| SEO title without the shop name | 4 of 13 | A second design phrase instead |
| SEO title says Wall Mural Wallpaper (murals) | 0 of 6 | All six: two say Wall Mural, four Mural Wallpaper |
| Meta description up to 160 / 140–155 | 11 / 9 of 13 | EV181 (163) and EV180 (165) are too long |
| Meta description opens with the design | 4 of 13 | The patterns, EV167 and EV169 open with "Create", "Refresh", "Bring" or "Discover" |
| Meta description says peel and stick | 7 of 13 | No mural does |
| Short description, 130–190 | **13 of 13** | |
| Short description without materials, samples or custom sizing | 10 of 13 | EV159–EV161 |
| Subtitle, 45–65, no full stop | **13 of 13** | |
| Subtitle says wallpaper or mural | 1 of 13 | Only EV170 does |
| Four paragraphs of 30–60 words | **13 of 13** | |
| 140–200 words in all | 12 of 13 | EV159 has 202 |
| Nothing about materials or samples in the paragraphs | 10 of 13 | EV159–EV161 |
| 2–4 bold phrases | 10 of 13 | EV170 has 5, EV160 and EV161 have 1 |
| The printed-artwork line on gold and silver designs | **7 of 7** | |
| US spelling throughout | 1 of 13 | Only EV164 |
| Tags from the shop's list, no Sale or Bestseller | **13 of 13** | |
| Every Color is also a tag | 8 of 13 | White missing on EV159, EV164, EV165; Gray on EV167; Multicolor on EV180 |
| Color: up to 3, no patterns | 10 of 13 | EV179–EV181 |
| Theme: up to 3 | 10 of 13 | EV167 (4), EV170 (5), EV169 (6) |
| All four application methods | 1 of 13 | Only EV181 |
| URL: keywords, SKU, up to 60 characters | **13 of 13** | 9 are exactly what the code would make |
| Alt texts (127 written, on 149 images and videos) | 120 within 125 characters | 58 end with a full stop, 5 have the shop's name, 4 say "mockup". 22 have none, mostly the guides |

### EV181, the mural model
| Field | Now | By the rules |
|---|---|---|
| Title | Bauhaus Mural Wallpaper in Blue, Red and Yellow (47) | The same |
| URL | `bauhaus-blue-red-yellow-geometric-mural-wallpaper-ev181` | A new one would be `bauhaus-mural-wallpaper-blue-red-yellow-ev181`. The live one stays |
| SEO title | Bauhaus Mural Wallpaper \| Blue, Red & Yellow Geometry (53) | Bauhaus Wall Mural Wallpaper \| Blue, Red & Yellow Geometry (58) |
| Meta description | Abstract wallpaper with a red circle, bold blue blocks and yellow Bauhaus-inspired geometry. Modern mural wallpaper for living rooms, bedrooms and creative spaces. (163) | Bauhaus wall mural with a large red circle, bold blue blocks, yellow shapes and fine black lines. Peel and stick, pre-pasted, vinyl or traditional. (147) |
| Short description | Bauhaus-inspired abstract mural wallpaper with a large red circle, bold blue blocks, yellow and cream shapes and fine black lines. A graphic focal point for modern and eclectic interiors. (187) | The same |
| Subtitle | Blue Bauhaus geometry with a bold red circle and yellow accents (63) | Blue Bauhaus mural with a bold red circle and yellow accents (60) |
| Description, opening | This **abstract wallpaper** brings Bauhaus-inspired geometry to a bold blue backdrop. … | This **Bauhaus mural wallpaper** sets a large red circle against a bold blue backdrop, with yellow and cream rectangles, black curves and fine intersecting lines. … (158) |
| Description, the rest | Four paragraphs, 162 words. Bold: abstract, mural, modern and blue wallpaper. "Primary colours" | Same order and length. Bold: phrases about this design. "Primary colors" |
| Color | Beige, Blue, Black, Yellow, Red, Geometric | Blue, Red, Yellow |
| Theme | Art, Modern, Retro/Vintage | The same |
| Application method | All four | The same |
| Material · removal · sustainability | Vinyl, Paper · Removable · Responsibly sourced | Polyester, Vinyl, Paper · empty until you confirm it · Responsibly sourced |
| Tags | 21 | The same |
| Alt text, the design | "…cream shapes and fine black lines." (119) | The same, without the full stop (118) |
| Alt text, guides | Measuring: none. Materials: 141 characters, with the shop's name | The two fixed texts (108 and 112) |

### EV164, the pattern model
| Field | Now | By the rules |
|---|---|---|
| Title | Blue and Gold Floral Mosaic Wallpaper (37) | The same |
| URL | `blue-gold-floral-mosaic-wallpaper-ev164` | The same |
| SEO title | Blue & Gold Floral Mosaic Wallpaper \| Funky Designs (51) | Blue & Gold Floral Mosaic Wallpaper \| Botanical Stripes (55) |
| Meta description | Create a statement wall with blue and gold floral mosaic wallpaper. Rich botanical stripes and ivory flowers in peel and stick and paper options. (145) | Blue and gold floral mosaic wallpaper with cobalt flowers, ivory blossoms and warm golden panels. Peel and stick, pre-pasted, vinyl or traditional. (147) |
| Short description | Blue and gold floral mosaic wallpaper with cobalt flowers, leafy stems, ivory blossoms and warm gold-toned panels for richly decorated interiors. (145) | The same |
| Subtitle | Rich blue botanicals with warm gold mosaic-inspired details (59) | Rich blue botanical wallpaper with warm gold mosaic details (59) |
| Description | Four paragraphs, 158 words, two bold phrases, the gold line | The same: it passes every check |
| Fixed blocks | Peel and stick, and pre-pasted only | Vinyl and Traditional added |
| Color · theme | Blue, Gold, White · Botanical, Floral, Art | The same |
| Application method | None | All four |
| Material · removal · sustainability | None | Polyester, Vinyl, Paper · empty until you confirm it · Responsibly sourced |
| Tags | 13 | White added, as it's in the Color field |
| Alt texts | 9 of 11; none on the guides | The guides' two fixed texts added |

## 5. What I need from you

### Decisions
| # | Question | Answer (19 Dec 2026) |
|---|---|---|
| 1 | **Are the rules in section 2 approved?** The most visible changes are US spelling, no shop name in the SEO title, and the fixed ending on the meta description | **Approved** |
| 2 | **Murals: which phrase goes where?** "Wall mural" is searched about twice as often as "mural wallpaper" on Google, but that includes people painting murals | **Both, in the SEO title:** "Wall Mural Wallpaper". The title keeps "Mural Wallpaper" |
| 3 | **"Responsibly sourced"**, on EV181 and 17 other products: can a supplier document back it? | **Yes.** It stays on EV181, and goes on EV164 too, as the materials are the same |

### Facts only you have
None of these blocks step 2: until you answer, the field stays empty or the claim isn't made.
- Is the peel and stick **vinyl** PVC? Your pages call the other three materials PVC-free, but not this one.
- How do the two **papers** come off the wall? Removal type stays empty until then. If they come off dry and in one piece, it can say Removable and Strippable.
- How can each material be **cleaned**: damp cloth, washing, scrubbing?
- Are **pattern rolls** printed as one continuous wall, or as repeating rolls the installer has to match?

### Fix on the model products before step 2
- [ ] **EV164, description:** paste in EV181's "Peel and Stick Vinyl" and "Traditional Wallpaper" blocks. Without them, every pattern draft sells four methods and describes two.
- [ ] **Both, Category metafields:** Material = Polyester, Vinyl, Paper. On EV181, clear Removal type. On EV164, set Sustainability = Responsibly sourced (decision 3).
- [ ] **Both, in the Google & YouTube app:** tick "This is a custom product" (in its bulk editor). None of the 30 newest products has the field set.
- [ ] **Content › Files, the materials guide** the app will attach (`FunkyDesignsmaterials.jpg`): set the alt text to "Wallpaper material guide: peel and stick polyester, peel and stick vinyl, pre-pasted paper and traditional paper".

### Where the evidence argues against the plan
None of these needs a change before step 2. I've kept your decisions in every rule.
- **The chat model writes the text.** Google says AI-written titles and descriptions must be sent in separate, labelled fields: it's a requirement, not advice. Shopify's app sends only the ordinary ones, and Google uses those when both are sent. I found no case of a product being refused for this, and nothing on whether a draft a person has checked and edited counts. **Default:** carry on, check each draft, and look again if Google flags one.
- **Fixed blocks in the description.** Google doesn't want delivery, shop policies, capitals or symbols in the description it gets, and your blocks have all four. **Default:** leave them, as they help shoppers. Shopify can now send Google another field instead, or several joined together. If you switch, send the short description plus a sentence naming the four methods: on its own it would leave out "peel and stick", your biggest search phrase. Fix the wrong short descriptions in section 6 first, as the switch applies to every product.
- **The same SKU on every variant.** Google's page on variants wants each to have its own code. **Default:** keep your decision. Google Shopping tells items apart by another ID, which Shopify makes. Just don't send the SKU as the manufacturer's part number (MPN): Google expects one for each variant. That's why "custom product" is ticked above.
- **The guides as 3rd and 4th images.** Google refuses main images with added text, graphics or shop names, and says additional ones must meet the same rules. Both guides are graphics with text, and "Funky Designs" is at the top of each. I found no product refused because of an additional image. **Default:** keep your order, and look at check 3 first. If Google flags them, take the name off both: the measuring guide is the app's template, the materials guide is your file.
- **A room as the first image.** Google says the main image shouldn't show products that aren't sold with it, and has a separate field for photos of rooms. Yours show furniture. I found no wallpaper refused for it. **Default:** keep your order, and look at check 3.
- **Short titles** (my rule, not the plan's). Google advises using all 150 characters. **Default:** 35–60, as shoppers see the same title on your site. Shopify can send Google a longer one later, without changing yours.
- **Wall Murals as the murals' category** (the plan's optional to-do). **Default:** don't. In Shopify's current list that category has no Color, Theme or Application method field, and Google puts both categories in the same place anyway.
- **Samples on Google** (not in the plan). Google says a sample's title must begin with "sample" and its picture must show the sample. Yours go out under the full product's title and picture, if they're sent. **Default:** hide them from Google & YouTube once check 4 shows it works.

### Quick checks
1. **Google & YouTube app › Settings › Product feed:** which titles and descriptions are sent, the product's or the SEO ones? The rules suit both, but the answer decides which text matters on Google Shopping.
2. **The same app › Channel mapping:** note where title, description, brand, MPN, colour and material come from.
3. **Merchant Center, one mural:** read its final title (is the size and method added?), and see which images it has, and whether the first room photo or the guides are flagged.
4. **One product:** hide its sample variants from Google & YouTube (**Manage publishing**) and see whether they leave Merchant Center.

## 6. Problems in live listings (a separate clean-up)

Outside the app, which never changes live products. Worst first.

- [ ] **Short descriptions copied from another product:** 27 products talk about a "blue film reel wall mural" for home theaters, and 14 about "woodland bears" for nurseries. Both include products made this November.
- [ ] **The 25 products made 1–19 Nov:** no SEO title on any; meta descriptions of up to 893 characters; subtitles cut off at 70; no alt text on any of 275 images; themes copied from another product ("Movies & TV" on landscapes); Sale on 15 and Bestseller on 13.
- [ ] **EV139's meta description** is Etsy research notes: "The design combines search themes that perform strongly across similar Etsy listings…".
- [ ] **British spelling:** at least 76 of your 556 products, mostly "grey" (66). 37 have "grey" in the title. Change the text, not the addresses.
- [ ] **The theme shows no product title on the product page,** and the page has no main heading (H1). Google asks for a clear main title, such as an H1. It's one change in the theme, for every product.
- [ ] **"PVC-free" in 41 product titles.** Green Mountains is one, and it also sells the vinyl option, which your page doesn't call PVC-free. Check the vinyl (section 5), then the titles.
- [ ] **53 addresses with "copy" in them,** some naming another product: the koi wallpaper (EV213) is at `moody-blue-floral-wallpaper-…-copy`. If you change one, keep Shopify's redirect.
- [ ] **Repeated SEO text:** 16 products share 6 SEO titles, and 42 share 16 meta descriptions.
- [ ] **The 13 recent products:** EV181's and EV180's meta descriptions are over 160; EV167's 4th image is the logo, not the size guide; none of the 12 size guides has alt text; 12 products don't list all four methods.
- [ ] **Tags:** New is still on 16 products from Aug 2025 to Oct 2026; "nautical wallpaper" is the only lower-case keyword tag, on one product (EV170).
- [ ] **Records:** 11 products have no SKU, 7 SKUs are each on two products (DR007, DR025, DR027, DR031, LW299, LW302, LW366), and 7 products have no type. WA010's vendor is "Wallpaper Avenue", and EV086 uses a different page template.
- [ ] **2024 products:** 24 of 1,991 images have alt text. Leave this until last.

## 7. The evidence

**Titles in Google Search.** Google sets no length limit. It asks for distinct, descriptive titles without repeated words, and may rewrite ones that are inaccurate, near-identical or repeat the site name ([Google](https://developers.google.com/search/docs/appearance/title-link)). Shopify's field takes 70 characters and it recommends 60 ([Shopify](https://help.shopify.com/en/manual/promoting-marketing/seo/adding-keywords)). *Practice:* a study of early 2025 found Google changed 76% of titles; 63% of the changes removed the brand, and 85% of the titles left alone had 30–60 characters ([summary](https://marketing4ecommerce.net/en/google-changes-meta-titles/)). Another found 51–55 characters changed least ([Zyppy](https://zyppy.com/title-tags/meta-title-tag-length/)). Many Shopify themes add the shop's name to the title by themselves. Yours doesn't: [Bauhaus](https://myfunkydesigns.com/products/bauhaus-blue-red-yellow-geometric-mural-wallpaper-ev181) shows exactly what's in the field.

**Descriptions in Google Search.** Google writes most snippets from the page itself, and uses the meta description when it describes the page better ([Google](https://developers.google.com/search/docs/appearance/snippet)). *Practice:* it replaced 63% of them in a 2020 study ([Ahrefs](https://ahrefs.com/blog/meta-description-study/)); about 155–158 characters show on a computer, 120 on a phone ([Search Engine Land](https://searchengineland.com/meta-tags-for-seo-what-you-need-to-know-454411)).

**Product text.** Google has no preferred word count ([Google](https://developers.google.com/search/docs/fundamentals/creating-helpful-content)); Shopify suggests 250 words a page ([Shopify](https://help.shopify.com/en/manual/promoting-marketing/seo/adding-keywords)), which your paragraphs and fixed blocks pass together. What Google acts on is many pages made "without adding value for users", AI-written or not, and unnatural repetition ([Google](https://developers.google.com/search/docs/essentials/spam-policies)). Blocks repeated on every product aren't a penalty risk ([Google's John Mueller, reported](https://www.searchenginejournal.com/google-duplicate-product-descriptions/420899/)). Bold helps a little, if not everything is bold ([Mueller, 2021, reported](https://www.seroundtable.com/google-bold-seo-32418.html)). *Practice:* 20% of failed tasks in one set of shop studies came from missing or unclear product information ([Nielsen Norman Group, 2014](https://www.nngroup.com/articles/product-descriptions/)).

**Google Shopping.**
- Titles: up to 150 characters, about 70 seen, and Google advises using them all; no shop name, price, shipping, or capitals for emphasis ([Google](https://support.google.com/merchants/answer/6324415?hl=en)).
- Descriptions: up to 5,000 characters, the first 160–500 matter most; size, material and pattern are worth naming; no shop name, shipping, policies, links or other products ([Google](https://support.google.com/merchants/answer/6324468?hl=en)).
- AI-written text must go in separate labelled fields ([Google](https://support.google.com/merchants/answer/14743464?hl=en)).
- Color: one main and up to two others ([Google](https://support.google.com/merchants/answer/6324487?hl=en)), no general terms like "multicolor" ([Google](https://support.google.com/merchants/answer/7052112?hl=en)).
- Images: added text, graphics or shop names on the main image mean disapproval ([Google](https://support.google.com/merchants/answer/12158684?hl=en)); additional images must meet the main image's requirements, though they may show the product in use ([Google](https://support.google.com/merchants/answer/6324370?hl=en)). The main image shouldn't include products not sold with it; room photos have their own field ([Google](https://support.google.com/merchants/answer/6324350?hl=en)).
- Samples: the title begins with "sample" ([Google](https://support.google.com/merchants/answer/6324415?hl=en)), and the image and description show the sample ([Google](https://support.google.com/merchants/answer/7162856?hl=en)).
- Brand and codes: your own shop name is the right brand if you make the product ([Google](https://support.google.com/merchants/answer/6324351?hl=en)). Each variant normally has its own MPN ([Google](https://support.google.com/merchants/answer/6324482?hl=en)); without one, mark the product as custom ([Google](https://support.google.com/merchants/answer/13693394?hl=en)). Google's page on variants in Search wants a unique code for each ([Google](https://developers.google.com/search/docs/appearance/structured-data/product-variants)).
- Shopify's app sends either the product's title and description or the SEO ones ([Google](https://support.google.com/merchants/answer/13427434?hl=en)), and each field's source can be changed ([Shopify](https://help.shopify.com/en/manual/online-sales-channels/channel-mapping)). One merchant reports that the size and colour are added to the title ([forum, 2025](https://community.shopify.com/t/merchant-center-product-title-via-api/554615)). With them, the Bauhaus title would be about 82 characters, well inside 150.
- Since May 2026, single variants can be hidden from one channel ([Shopify](https://changelog.shopify.com/posts/product-variant-publishing)).

**What people search for.** Read on 19 Dec 2026. The Etsy column is eRank's estimate of monthly US searches **on Etsy**. The Google column is the figure eRank shows beside it, with no region or source given. Treat both as rough sizes.

| Phrase | Etsy (eRank estimate) | Google (as shown in eRank) |
|---|---|---|
| peel and stick wallpaper | 3,909 | 201,000 |
| removable wallpaper | 1,331 | 12,100 |
| wall mural | 1,313 | 22,200 |
| mural wallpaper | 1,011 | 12,100 |
| floral wallpaper | 1,560 | 18,100 |
| abstract wallpaper | 823 | 6,600 |
| geometric wallpaper | 800 | 3,600 |
| bauhaus wallpaper | under 20 | no data |
| gray / grey wallpaper | under 20 / 30 | 3,600 / 4,400 |

Google Trends agrees on murals: in the US over five years, "wall mural" averages 28 against 14 for "mural wallpaper" ([Trends](https://trends.google.com/trends/explore?geo=US&date=today%205-y&q=wall%20mural,mural%20wallpaper,wallpaper%20mural,wall%20murals)). Google's suggestions for "wall mural" include painting and stencils, so the gap among buyers is probably smaller. Style words alone also bring in phone wallpaper. "Gray" is in the rules because it's the US spelling, not for its numbers.

**Why "peel and stick" isn't in the title.** It's the biggest phrase, but it's one of four methods on every product, and none of the competitors selling several methods on one product puts the method in its page title (three others do). The meta description's ending carries it instead.

**Competitors (18 pages, 11 sellers).** Page titles have a median of 50 characters; 13 of 18 carry the brand, at or near the end, and none has a SKU in its address. Text about the design is mostly 33–110 words, shorter than yours. For example [Photowall](https://www.photowall.com/us/circles-mid-century-iii-wallpaper), [Hovia](https://hovia.com/products/blue-watercolor-peaceful-mountain-wallpaper-mural-m), [Anewall](https://anewall.com/products/blush-floral-mural) and [Milton & King](https://www.miltonandking.com/product/english-landscape-mural/). They're well known, not proven best sellers.

**URLs.** Google recommends readable words and hyphens ([Google](https://developers.google.com/search/docs/specialty/ecommerce/designing-a-url-structure-for-ecommerce-sites)) and calls keywords in them overrated ([Mueller, reported](https://www.seroundtable.com/google-keywords-in-urls-overrated-23525.html)). A redirect works only once the old address no longer loads ([Shopify](https://help.shopify.com/en/manual/online-store/menus-and-links/url-redirect)).

**Alt texts.** Google calls alt text the most important attribute for describing an image, gives no length, and warns against filling it with keywords ([Google](https://developers.google.com/search/docs/appearance/google-images)). Shopify recommends 125 characters or fewer ([Shopify](https://help.shopify.com/en/manual/products/product-media/add-alt-text)). Screen readers have no fixed limit ([University of Washington](https://doit.uw.edu/knowledge-base/how-long-can-an-alt-attribute-be)). For a guide or diagram, the alt text names it and the details go in the page ([W3C](https://www.w3.org/WAI/tutorials/images/complex/)). On your theme, an image without alt text shows the product title instead.

**Tags and category fields.** Shopify lists tags, type, vendor and collections among what AI channels consider ([Shopify](https://help.shopify.com/en/manual/shopify-catalog/optimizing-products)). Category fields can be storefront filters ([Shopify](https://help.shopify.com/en/manual/online-store/storefront-search/search-and-discovery-filters)). Of yours, only Color is a documented filter for AI shopping agents ([Shopify](https://shopify.dev/docs/agents/catalog/global-catalog-extension)). Wallpaper has ten such fields, Wall Murals five, without Color, Pattern, Theme, Application method or Sustainability ([Shopify's list, Aug 2026](https://github.com/Shopify/product-taxonomy/blob/v2026-08/data/categories/hg_home_garden.yml)). Both map to the same Google category, 2334 ([Shopify](https://raw.githubusercontent.com/Shopify/product-taxonomy/main/dist/en/integrations/all_mappings.json)). Shopify may fill some of these fields by itself from AI predictions ([Shopify](https://help.shopify.com/en/manual/products/details/product-category)).

## 8. What couldn't be verified

- **Whether any of this raises sales or rankings.** No study of wallpaper or home décor was found, and the app can't read your orders, so I can't say whether the new-style listings sell better.
- **What your Google & YouTube app really sends:** the fields, the size and method in the title, the guides, the samples. Shopify publishes no list. The quick checks answer it.
- **Whether hiding a variant from Google works.** Shopify has the feature; nobody confirms that the Google app follows it. Whether a copied product keeps the setting is also unknown.
- **The alt text now on `FunkyDesignsmaterials.jpg`.** The recent products use later copies of the file: some have an alt text, most don't.
- **Why murals moved from "Wall Mural" to "Mural Wallpaper"** in December. I took the newer wording as your preference.
- **EV170 and EV179–EV181 were edited on 19 Dec,** while the shop was being read. EV181's meta description went from 160 to 163 characters that day, so its figures may have changed again.
- **The original of the 2025 title study** couldn't be opened; its numbers come from a summary.
- **The old ListingGen rules** aren't in the repo or Drive. Only their effect on older listings was visible.
- **Whether AI-edited rooms need Google's label.** Google wants the hidden label kept in AI-generated images ([Google](https://support.google.com/merchants/answer/14743464?hl=en)), but doesn't say whether partly edited photos count. That's about the images, not these rules.
