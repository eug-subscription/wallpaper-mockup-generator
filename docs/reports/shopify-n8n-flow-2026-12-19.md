# The old n8n Shopify flow: what the plan takes from it (19 Dec 2026)

Read against [SHOPIFY_PLAN.md](../SHOPIFY_PLAN.md) at `86f9e42`, with Shopify's docs checked where it matters. The flow itself is kept as a reference: [N8N_SHOPIFY_WORKFLOW.md](../N8N_SHOPIFY_WORKFLOW.md) is its n8n export (47 nodes, JSON). Its credentials appear by name only, with no tokens. Another agent reviewed the flow the same day. Its points were checked against Shopify's docs and merged in here ("Checked and corrected" lists what didn't hold), and its file was deleted. **All of it is folded into the plan (19 Dec 2026).**

## Answer
**Yes, five things, plus a few smaller ones.** A shop product carries more per-design data than the plan expected:
- **colour and theme** (category metafields)
- a **short description and subtitle** (theme metafields)
- **per-design tags**
- **stock** (tracked, 999 on hand)

The plan copied all of these from the model product. Every new draft would have carried the model's colour, theme, short description, subtitle and tags, and could have shown "Sold out" once made Active. The fifth thing is the flow's **alt-text rules**. The flow also answered several checklist questions (store address, variants, SKU format). The rest of it is either something the plan already does better or something it rightly avoids.

## What the flow did
Reads rows from the "Shopify Products Automation" sheet (Is Ready? = Yes, not yet Published), then for each product:
1. Builds the product in code:
   - options **Wallpaper application method** (Pre-pasted, Peel & stick, Vinyl, Traditional) × **Size** (2 samples + 15 mural sizes, or 2 samples + 14 pattern sizes, all 28" wide), so 68 variants for a mural and 64 for a pattern
   - prices from tables written into the code
   - vendor `ImagineWallpaper`, template `new_product_page`, status Draft
   - tags and SEO from the sheet
   - **the product's SKU on every variant**
2. `productSet` with the handle as identifier: creates the product, or overwrites the one that already has that handle.
3. Sets the category: `hg-3-68`, Home & Garden > Decor > Wallpaper (Shopify's taxonomy list).
4. **Category metafields**, as references to the shop's metaobject entries:
   - `shopify.color-pattern` and `shopify.theme`, from the sheet's Colour and Theme columns
   - `shopify.wallpaper-application-method`
   - `shopify.sustainability` (default "Responsibly sourced")

   Labels are matched loosely (grey/gray, multicolour/multicolor, peel and stick/peel & stick), and a diagnostic step lists the ones the shop doesn't have.
5. **Theme metafields:**
   - `custom.product_short_description`: the description's first paragraph as plain text, at most 600 characters. The sheet's own Short Description column was read but never used.
   - `descriptors.subtitle`: the title without a trailing "- Peel & Stick", at most 150 characters.
6. **Stock:** tracking on for every variant, then **999 on hand** at the location named "shop location".
7. **Images:**
   - finds the SKU's folder in Drive's `Products_Lotus_Etsy` (the Etsy images, e.g. `10_EM299_…`, `Sample_EM278_…`)
   - uploads each to Shopify (staged upload, with the storage service's form fields written into the flow, and the file's address read from the reply)
   - writes an alt text per image with OpenAI's vision model
   - attaches them (`productCreateMedia`)
8. Sets the product **Active**, marks the sheet row Published, and publishes to **every sales channel except Point of Sale**.

## Taken into the plan
1. **Colour and theme are per design and can't be copied.** In the plan they fell under "metafields, copied from the model product", so every draft would have got the model's.
   - Shopify says category metafields make products "more discoverable by visitors on your site, on marketplaces, and on search engines". Its help pages disagree on whether they can be storefront filters: the Search & Discovery filters page lists them as filter sources, while the category metafields page says "Attributes aren't supported in … Search and Discovery". A wrong value may well show in the shop's filters.
   - **Now:** the chat model picks colour and theme from the shop's own entries. The app reads the list from Shopify, and the schema allows only those labels; new entries are never created. Values are set with `metafieldsSet`. The design descriptor already has palette, theme tags, style and subject (HANDOVER §6.2).
   - **No match:** if the design matches none of the entries, the copied value is removed with `metafieldsDelete` (second review). Otherwise the model's would stay. That's why the "never deletes or overwrites" rule now excepts the model's values on a draft the app has just copied.
   - Application method and sustainability are the same on every product, so they're copied.
   - Reading the entries needs `read_metaobjects` (Shopify's docs), now in the access list.
   - The sheet had a `shopify_pattern` column the flow never used. Step 0 checks whether live products have a pattern attribute too.
2. **Short description and subtitle are per product.** A copy would show the model's. **Now:** made in code the old way, with no extra AI call: the description's first paragraph (plain text, at most 600 characters) and the title without "- Peel & Stick" (at most 150).
   - Step 0 checks against live products:
     - whether the short description really is the first paragraph (the unused Short Description column suggests it may once have been written separately)
     - the title format: the "- Peel & Stick" ending (second review)
   - The `new_product_page` template probably shows both fields.
3. **Tags were per design.** The sheet's "Shopify tags" came from a generator (`draft_tags`). If the model's tags are partly about its design ("floral", "green"), copying them puts the draft in the model's automated collections. **Now:** step 0 splits the model's tags into shop-wide ones (copied) and design ones (replaced by the chat model's, kept to tags the shop's collection rules allow).
4. **Stock: tracked, 999 a variant** (owner, 19 Dec 2026: printed on demand). Shopify doesn't document whether copying a product copies stock. If not, the draft has 0 and could show **Sold out** once Active. **Now:** the app always sets 999 after the copy, as follows.
   - **Location:** the ID comes from the model product's stock levels. Shopify's Location page accepts `read_inventory`, so `read_locations` isn't needed, and the app never looks a location up by name as the flow did.
   - **Stocking first:** the copy's variants may first need stocking at that location (`inventoryActivate`, second review). The docs don't say, so it's a dev-store check at step 1.
   - **The call:** `inventorySetQuantities`; the flow's `inventorySetOnHandQuantities` is deprecated. From API 2026-04 each line needs `changeFromQuantity`. The idempotency key is optional from 2026-01 and required from 2026-07 (Shopify's page, also on its 2026-04 version).
   - **Selling when out of stock:** whether variants do is read from the CSV at step 0 (second review), not asked.
5. **Alt-text rules,** in step 2's prompt and schema, and trimmed in code too (second review):
   - at most 125 characters (Shopify allows 512; 125 is a common guideline)
   - one line, no trailing punctuation, no hashtags or branding
   - each different from the product's other images
   - says what's visible (subject, style, colours, room)
   - keywords worked in naturally
6. **The copy itself** (found checking the same calls):
   - `productDuplicate` takes the model's status unless `newStatus` is given (Shopify's docs), and the model is Active, so the copy passes `newStatus: DRAFT`.
   - Changing a title later leaves the handle as it was (Shopify's `productUpdate` docs), so the final title goes in the copy's `newTitle`. Shopify's example shows the handle made from it; checked on the dev store.
7. **Smaller points, mostly from the second review:**
   - **Uploads:** every parameter Shopify returns for a staged upload is sent, and its `resourceUrl` is the source. The flow wrote the form fields in by hand and took the file's address from the upload's reply.
   - **Variants:** read in pages, not assumed under 100 (68 today).
   - **Channels:** read from the model product (`resourcePublicationsV2`; `Publication.name`, which the flow matched on, is deprecated). Step 1 checks that a draft can be published to them.
   - **Images a copy without images doesn't bring:** a samples photo (the `Sample_EM278_…` files) or variant images. Checked on live products at step 0.
   - **Unique titles:** the sheet's `existingTitles` column suggests the old text step avoided titles already in the shop. Step 0 asks whether that still matters.

## Answers it gave (shorter checklist)
| Checklist item | From the flow | Now |
|---|---|---|
| Store address (part 1) | `ae2fac.myshopify.com` (the flow's "MyFunkyDesigns" connection) | Confirmed by the owner; only the dev store's address is asked for |
| Options app (part 2) | Sizes, materials and both samples are native Shopify variants | Only a custom-size app is asked about |
| SKU format | The product's SKU (e.g. `EM299`) on every variant | Confirmed by the owner |
| Vendor, template, category, type, channels | `ImagineWallpaper`, `new_product_page`, Wallpaper, Mural/Pattern, all channels but Point of Sale | On the model product, so the copy brings them. Whether the category survives the copy is checked at step 1. Optional (part 2): set the mural model's category to Wall Murals (`hg-3-68-1`, in Shopify's latest taxonomy list) so mural drafts get it |
| Prices | Tables in the flow's code | Stay on the model product. The tables are only a check at step 0 (if they differ, the tables are out of date) |

## Left behind
- **`productSet` with the handle as identifier.** It overwrites a product that already has the handle, and replaces its files. The plan rules out `productSet`.
- **Prices written into code.** They drift from the shop. The plan copies them from the model product.
- **Images from the Etsy Drive folder, in Drive's listing order.** The plan uploads the Shopify exports in slot order.
- **The flow's upload handling.** It wrote the form fields in by hand and took the file's address from the upload's reply. Shopify says to use the staged target's `resourceUrl`.
- **Setting products Active straight away, and writing back to the sheet.** You decided on drafts; the app records its stages in `shopify_json`.
- **A vision call per image for alt texts.** The app already knows each room (§6.1) and the design (§6.2), so one text call does them all.
- **Dated calls:**
  - `productCreateMedia` and `inventorySetOnHandQuantities` (both deprecated)
  - `Publication.name` (deprecated)
  - API version 2025-07 (out of Shopify's support window)

## Checked and corrected
Both reviews were checked against Shopify's pages (19 Dec 2026). What didn't hold:
- **`read_locations`.** The first draft of this report suggested adding it. The second review said reading a location's name needs it. Shopify's Location page lists `read_locations`, `read_inventory` or `read_markets_home`, with no exception for single fields. The app uses only the location's ID, from the model's stock levels, so it's left out.
- **The idempotency key "required from 2026-04"** (second review). Shopify's pages, including the 2026-04 one, say optional from 2026-01 and required from 2026-07. No difference to the plan: the build pins a current version and sends the key.
- **Guesses in the second review, dropped:**
  - "commonly 0 on duplicated variants" (not documented)
  - "often needed so Google/Meta show In stock" (no source; the 999 is because wallpaper is printed on demand)
  - "125 is the accessibility/SEO standard" (a common guideline)
  - "handles locked to protect SEO" (the behaviour is in Shopify's docs, the reason isn't)
- **Confirmed from the second review:**
  - `hg-3-68` is Home & Garden > Decor > Wallpaper
  - `Publication.name` is deprecated
  - Product has `resourcePublicationsV2`
  - `metafieldsDelete` deletes by owner, namespace and key
  - `inventoryActivate` stocks an item at a location

## Still open
- **The sheet.** "Shopify Products Automation" belongs to the wallpapers.murals Google account and isn't reachable from the one connected here.
  - Its rows are the examples step 0 and step 2 need: Title, Description, SEO title and description, tags, Colour, Theme, Short Description, Alt tags.
  - Its other columns (`suggested_keywords`, `draft_title`, `draft_tags`, `draft_description`, `existingTitles`, `imageBase64`) show an earlier step that wrote the text from the design. That step's prompt belongs with the ListingGen rules.
  - Now in part 2 of the plan's checklist.

## Owner's answers (19 Dec 2026)
- Store: `ae2fac.myshopify.com`, confirmed.
- SKU: the product's SKU on every variant, confirmed.
- Stock: tracked, 999 on hand per variant, as before (wallpaper is printed on demand).
