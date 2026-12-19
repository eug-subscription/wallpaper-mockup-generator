# Shopify: what the live shop does (19 Dec 2026)

Step 0's reading for [SHOPIFY_PLAN.md](../SHOPIFY_PLAN.md), through the Admin API with the app's credentials (`secrets/shopify.env`), reads only, on the live shop `ae2fac` (Funky Designs, USD, myfunkydesigns.com). Read: the three products the owner linked, the 7 newest murals and the 7 newest patterns, all 45 collections, the shop's colour, theme, application-method and sustainability entries, the product metafield definitions and the sales channels. The proposed field table and three questions for the owner are at the end.

## Result
- **Since late November every new product is made the same way:** SKU `EV…`, a plain title, colour and theme set, alt texts, and a short description and subtitle of their own. The two older products linked aren't: Green Mountains (2023) and Dark Fern (2024) have Etsy-style titles and no colour or theme, Green Mountains carries Loox reviews (4, 5.0), and both are in Bestsellers. A copy of either could bring those to a new product. **So the models should be new-style products:** Bauhaus (EV181) for murals, and a recent pattern such as Blue and Gold Floral Mosaic (EV164).
- **The tags decide the collections.** 43 of the 45 collections fill themselves: 41 by tag, Murals by type Mural, Wallpapers by type Pattern. Only Bestsellers (500 products) and Custom Wallpaper Orders (1) are manual. So the chat model picks tags from the collections' own tags.
- **Three things the plan assumed differently:** the short description and subtitle are written, not made in code from the description and title; the URL handle is keywords plus the SKU, not the title; and the size guide is the 4th image, followed by a materials guide that the app doesn't make.

## The products read
| | Green Mountains | Dark Fern | Bauhaus |
|---|---|---|---|
| SKU, made | W&M056, Sep 2023 | LW073, Apr 2024 | EV181, 17 Dec 2026 |
| Type, variants | Mural, 68 | Pattern, 64 | Mural, 68 |
| Title | "Green Mountains Wall Mural \| Watercolor Pine Tree Mural \| …" | "Dark Fern Botanical Pattern Wallpaper, Floral Leaves from …" | "Bauhaus Mural Wallpaper in Blue, Red and Yellow" |
| Handle | the old title | the old title | `bauhaus-blue-red-yellow-geometric-mural-wallpaper-ev181` |
| Colour, theme | none | none | 6 colours (one of them, Geometric, is a pattern), 3 themes |
| Application method (metafield) | none | none | Peel & stick, Pre-pasted (2 of the 4) |
| Short description | the SEO description | the SEO description | its own, 179 characters |
| Subtitle | "Green Mountains Watercolor Mural" | "Dark Fern Botanical Pattern Wallpaper" | "Blue Bauhaus geometry with a bold red circle and yellow accents" |
| Alt texts | 9 of 9 (marketing lines) | 0 of 9 | 9 of 10 (none on the size guide) |
| Other metafields | Loox reviews (4, 5.0) | Google category 2334 | none |
| Manual collections | Bestsellers | Bestsellers | none |

The 7 newest murals (EV157 on) and 7 newest patterns (EV159 on) all have colour set and the size and materials guides at positions 4 and 5. All but EV157 and EV158 (17 Nov) have alt texts.

## What the recent products share
- **Variants:** Wallpaper application method (Peel & stick, Pre-pasted, Vinyl, Traditional) × Size. Murals: 15 sizes and 2 samples (68 variants); patterns: 14 lengths at 28" wide and 2 samples (64). Green Mountains and Bauhaus have the same price on all 68.
- **Every variant:** the product's SKU, stock tracked, 999 at one location (`gid://shopify/Location/85061828948`, "USA" in the admin), not sold when out of stock, taxable, weight 0, no HS code or country of origin, package "Sample box".
- **Product:** vendor Funky Designs, type Mural or Pattern, theme template `new_product_page`, category Home & Garden > Decor > Wallpaper, on all 7 sales channels (Online Store, Shop, Inbox, Google & YouTube, Facebook & Instagram, Pinterest, TikTok).
- **Tags on every one of them:** Wallpaper, New, Peel and Stick, Pre-pasted, Bedroom, Livingroom, and Mural on murals. Most also have Bathroom and Office.
- **Description (Bauhaus):** four paragraphs on the design and the rooms it suits, with keywords in bold ("abstract wallpaper", "mural wallpaper", "modern wallpaper", "blue wallpaper"), then fixed blocks: Peel and stick, Pre-pasted, Vinyl, Traditional, Dimensions (the sizes as a list), Delivery, Package contents. The older products' blocks differ a little (no Vinyl or Traditional; pre-pasted "Matter surface" where Bauhaus says "Semi-glossy").
- **SEO:** title "Bauhaus Mural Wallpaper | Blue, Red & Yellow Geometry" (53 characters), meta description 160.
- **Images (Bauhaus):** the design on its own first (`1-Product181-…`), two rooms, the size guide (`FunkyDesignssize_12….jpg`), a materials guide (`FunkyDesignsmaterials_1….jpg`: the design on the four materials), then more rooms and a close-up. Both guides are made for each product with its own design. Room files are named like `m1-Product181-Bauhaus-Blue-Red-Yellow-Geometric-Abstract-Peel-and-Stick-Wallpaper.webp`.

## The shop's lists
- **Colour (24):** Beige, Orange, Gray, Brown, Pink, White, Blue, Multicolor, Bronze, Silver, Clear, Black, Gold, Floral, Green, Rose gold, Yellow, Navy, Purple, Animal, Camouflage, Red, Geometric, Striped.
- **Theme (31):** Art, Other, Modern, Nature, Romantic, Space, Retro/Vintage, Sci-fi, Science, Ethnic, Fantasy, Floral, Sea/Ocean, Architecture, Landscape, Travel, Animals, Cartoons, Spirituality, Princesses, City, Beach, Anime, Botanical, Exotic, Coastal, Marine Life, Tropical, Realistic, Movies & TV, Cars.
- **Application method (4):** Peel & stick, Pre-pasted, Vinyl, Traditional. **Sustainability (1):** Responsibly sourced, on none of the three.
- **Collection tags (42):** Watercolor, Abstract, Floral, Botanical, forest, Nursery, Alcohol ink, Animals, Architecture, Art, Astronomy & Space, Bathroom, Bedroom, Beige, Black, Blue, Pink, Brown, Coastal, Colorful, Dark, Geometric, Gold, Gray, Green, Japanese, Landscapes, Livingroom, Moroccan, Mountains, Office, Orange, Ornament, Striped, Surfaces, Tropical, Vintage, White, Yellow, California, Florida, Colorado. There's no Red collection, so Bauhaus's "Red" tag reaches none.

## Notes
- Shopify lists Bauhaus in Wallpapers, whose rule is type Pattern, though it's a Mural. Worth a look in the admin; nothing the app changes.
- A location's name needs `read_locations`, which the app doesn't have. The app uses the location's ID only, as planned.

## Proposed field table (for the owner to confirm)
| Field | From |
|---|---|
| Status | Draft |
| Title | The chat model, in the new style: "Bauhaus Mural Wallpaper in Blue, Red and Yellow", "Desert Dunes and Turquoise Sea Wall Mural", "Blue and Gold Floral Mosaic Wallpaper" |
| URL handle | The app: the chat model's keywords and the SKU, e.g. `bauhaus-blue-red-yellow-geometric-mural-wallpaper-ev181` |
| Description | The chat model's paragraphs (keywords in bold), then the model product's fixed blocks, copied as they are |
| SEO title, meta description | The chat model (about 55 and 160 characters) |
| Short description, subtitle | The chat model (about 180 characters; one line) |
| Colour, theme | The chat model, from the shop's lists |
| Application method | Question 3 |
| Tags | The model's shop-wide tags (Wallpaper, New, Peel and Stick, Pre-pasted, Mural on murals), and the chat model's from the collection tags (colours, rooms, themes), plus a few keyword tags ("abstract wallpaper") |
| Images | The saved images in slot order, each with the chat model's alt text; the measuring guide's place is question 2 |
| Variants, prices, type, vendor, template, category, sales channels | Copied from the model product |
| SKU, stock | The product's SKU on every variant; 999 at the model's location |
| Collections | Follow from the tags and the type; never Bestsellers |
| Reviews | Never: any Loox or review metafields a model carries are cleared |

## Questions for the owner
1. **Models:** Bauhaus (EV181) for murals and Blue and Gold Floral Mosaic (EV164) for patterns?
2. **Guides:** the app's measuring guide as the 4th image, as on the shop, rather than last? And the materials guide: added by hand as now, or should the app make it too, from a template like the measuring guide (separate work)?
3. **Application method:** Bauhaus lists 2 of the 4, the recent patterns none. All four on every product, or as the model has it?

## Owner's answers (19 Dec 2026)
- **Guides:** the materials guide is the 3rd image and the measuring guide the 4th. The materials guide is always the same file: the app attaches it from the shop's Files and never uploads it again. The Files library holds 23 copies, all the same picture (1881 × 1881, identical bytes); the first is `FunkyDesignsmaterials.jpg`, 5 Nov 2026.
- **Application method:** all four on every product.
- **Titles:** murals and patterns are named differently: mural titles say Mural, pattern titles end in Wallpaper and never say Pattern.
- **Models:** the latest of each kind, Bauhaus (EV181) and Blue and Gold Floral Mosaic (EV164). Only their sizes, prices and settings carry over; the tags and metafields are set with care, as some products carry stray tags and the SKU in the URL may not be needed.
- **The design on its own** (asked after this report was written: every recent product has one, 1st or 2nd; the app's slots are rooms only): always the 2nd image, made from the design file, resized only: always WebP, 2048 px on the long side, never enlarged (not the file as uploaded, as the app takes designs up to 200 MB and Shopify's API images up to 20 MB and 20 MP). Saved to Drive too, as `Shopify/00-design.webp`. The whole design for a mural (Bauhaus: 2048 × 1146), one repeat for a pattern, not tiled (owner: like EV164's 10th image, `Design-Product164-…`, 2048 × 2048, not the tiled square EV164 shows 2nd today). So the order is slot 1's room, the design, the materials guide, the measuring guide, then the other slots.
- **Tags:** every relevant tag the shop already has, also one no collection uses yet (Red, for a collection of red designs later); never a new one. That replaces "collection tags only" above. The shop has 60 tags (a scan of all 556 products gives the same list as Shopify's `productTags`); three are status tags the chat model never picks: New (copied from the model as a shop-wide tag), Sale and Bestseller. The keyword tags seen on Bauhaus earlier the same day ("abstract wallpaper", "blue wallpaper", …) had been removed by the time of the scan.
- **Writing rules:** the old ListingGen rules are out of date. New ones are researched separately (Shopify, e-commerce, Google Shopping) before the text is built; they also settle the SKU in the URL and Shopify's other suggested category fields (finish, material, removal type).

The field table in [SHOPIFY_PLAN.md](../SHOPIFY_PLAN.md) now carries all of this.
