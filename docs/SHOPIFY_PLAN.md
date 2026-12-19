# Shopify drafts: plan

Separate from the phases (owner, 18 Dec 2026). Goal: **Save** puts the Shopify images in Drive, as now, and also makes a **draft product** in the shop's Shopify store with everything filled in that can be, ready to check and publish in one click.

**Status (19 Dec 2026):** plan written and reviewed ([review](reports/shopify-plan-review-2026-12-19.md)). Claude checked the review against the code and Shopify's docs, and the reviewer agreed with the result: its confirmed points are folded in below. Three of its claims aren't in Shopify's docs (copying a product drops manual collections and stock levels; SKUs need `write_inventory`), its WebP warning was wrong (Shopify lists WebP for product images), and its `productSet` suggestion would remove images, so it's not used. The same day, the shop's old n8n flow for making products was read ([report](reports/shopify-n8n-flow-2026-12-19.md); the flow's export: [N8N_SHOPIFY_WORKFLOW.md](N8N_SHOPIFY_WORKFLOW.md)). It showed what a copied model product would carry over to every draft (colour, theme, short description, subtitle, design tags) and the shop's stock; both are folded in below. Nothing built. Waiting for the owner's checklist, parts 1 and 2.

## What the owner decided (18 Dec 2026)
- **Save does both.** Drive first, as now, then the Shopify draft. No second button.
- **Fill everything that can be filled.** The owner will show the shop's current products to model the drafts on.
- **Same rule as Drive.** Nothing goes to Shopify before Save. The app never deletes or overwrites anything in Shopify, except the model product's values on a draft it has just copied (its text, SKUs, design tags and design metafields, replaced or cleared; 19 Dec 2026); a later Save adds new images to the same draft.
- **The chat model writes the description and the alt texts.** The owner suggested Gemini Helium (see "Text model").
- **Store, SKUs and stock** (19 Dec 2026): the store is `ae2fac.myshopify.com`; every variant carries the product's SKU; stock is tracked, 999 a variant, as the old flow set it, since the wallpaper is printed on demand.

## What a draft gets
Final list at step 0, from the owner's examples.

| Field | From |
|---|---|
| Status | Draft |
| Title | The design name, in the shop's format (from the examples; the old flow's titles could end in "- Peel & Stick") |
| Description | The chat model |
| SEO title and meta description | The chat model |
| Short description and subtitle | The theme's metafields `custom.product_short_description` and `descriptors.subtitle`, made in code as the old flow made them: the description's first paragraph as plain text (at most 600 characters), and the title without a trailing "- Peel & Stick" (at most 150). Checked against the live products at step 0 (the old sheet also had a Short Description column the flow never used) |
| Images | The Shopify exports (2048 × 2048, as in Drive) in slot order, `11-how-to-measure` last when the product has one (not one whose Drive folder was made before 17 Dec 2026, nor a workspace's before its guide templates are drawn) |
| Alt texts | The chat model, one per image: the room and the design, by the old flow's rules (step 2) |
| Colour and theme | Shopify's category metafields `shopify.color-pattern` and `shopify.theme`, and a pattern attribute if the live products have one (step 0). The chat model picks from the shop's own entries, which the app reads from Shopify; it never creates one. One the design matches none of is cleared from the draft, so the model's doesn't stay |
| Tags | The model product's shop-wide tags. Its design tags (step 0 tells them apart) are replaced by the chat model's (themes, colours, style), kept to tags that can't put the product in the wrong automated collection (step 0) |
| Variants, options, prices | Copied from the model product: Wallpaper application method (4) × Size (2 samples and 15 mural sizes, or 14 pattern sizes), so 68 or 64 variants (the old flow) |
| SKUs | The product's SKU on every variant (owner, 19 Dec 2026) |
| Stock | Tracked, 999 a variant (owner, 19 Dec 2026), at the model product's location. Always set after the copy, as Shopify doesn't document whether copying keeps it. Whether a variant sells when out of stock is copied (seen in the CSV at step 0) |
| Product type, vendor, category, theme template, shipping, weight, inventory settings, other metafields (Google Shopping too) | Copied from the model product (the old flow set Mural or Pattern, `ImagineWallpaper`, Home & Garden > Decor > Wallpaper, `new_product_page`). Application method and sustainability are the same on every product, so copied. Metafields with Shopify's "unique values" option aren't copied (Shopify's docs): the app sets any that matter |
| Collections | The model product's. Shopify's docs don't say whether copying a product keeps its manual collections: checked on the dev store at step 1, and added with `collectionAddProducts` if not |
| Sales channels | The model product's (Online Store, …; the old flow used every channel but Point of Sale). A draft stays hidden until set to Active |
| URL handle | From the title, given to the copy: a title changed later keeps the old handle (Shopify's docs) |

## How it works
On Save, after the Drive files. Drive is unchanged, and a Shopify failure never undoes it.
1. **Text.** One call to the chat model through `ask()` (HANDOVER §4.8), text only, from what the app already knows: name, kind, a pattern's repeat, the design's description (§6.2) and each room's (§6.1), and the shop's colour and theme entries, read from Shopify, to pick from. It may not state facts it wasn't given (sizes, material, delivery). Cached like other AI answers, and shown on Costs.
2. **Draft.** The model product for the kind (mural or pattern) is copied without its images (`productDuplicate`, run asynchronously and polled, as Shopify advises for products with many variants), as a draft (`newStatus: DRAFT`: without it the copy takes the model's status, Active) and with the final title (`newTitle`), which names the URL handle. Then its SKUs, text, tags, SEO, short description and subtitle, colour and theme are set (`metafieldsSet`; one the design matches none of is removed with `metafieldsDelete`), and its stock: 999 a variant at the model's location, whose ID comes from the model's stock levels (`inventorySetQuantities`; each variant first stocked at that location with `inventoryActivate` if the copy isn't). Until they are, the draft still carries the model's text, SKUs, tags and metafields, which is why each stage is recorded (5).
3. **Images.** Uploaded from the server straight to Shopify (staged uploads: every parameter Shopify returns is sent, and its `resourceUrl` is the source), not linked from Drive, and attached with `productUpdate`, which only adds, each with its alt text, in slot order. Never `productSet`: it replaces the product's whole list of files and removes any not included (Shopify's docs).
4. **Channels.** Published to the model product's sales channels, read from the model (`resourcePublicationsV2`): a product made through the API is on none otherwise.
5. **Recorded, stage by stage,** in `shopify_json` on the product: the Shopify product's ID, then each stage as it's done (text and SKUs set, metafields, stock, collections, channels, each image's media ID by slot). A retry does exactly the stages not done. The product page shows "Draft in Shopify" with a link to it in the Shopify admin, also after the 30-day clean-up, beside "Open in Drive".

- **If it fails half-way** (Shopify or the AI down): the product shows it's in Drive and why Shopify failed. **Save again** does only what's missing, and never makes a second draft. Today Save is refused, and its button disabled or hidden, once nothing is left for Drive (`start_save`, `save_product`, the product page), so unfinished Shopify work has to count as something to save. The saved-images count on Costs stays Drive files only.
- **Saving again later** (more slots approved): new images are added to the same draft, with alt texts from a small call for the new slots only (title, description and SEO untouched). Each is then moved to just after the image of the nearest earlier slot still on the draft, or to the front if there's none (`productReorderMedia`, which moves only the images named). Positions are worked out from the draft's images as Shopify has them then, as some may have been removed or reordered by hand; anything reordered by hand stays put, and an image removed by hand isn't added again (default; owner to confirm). Text and images already there are left alone.
- **Once the product isn't a draft** (made Active or archived in Shopify): the app doesn't touch it. Save still saves to Drive and says the new images weren't added to Shopify. (Default; owner to confirm.)
- **If the draft was deleted in Shopify:** the next Save finds it gone and makes a new one, with every image already saved (`11-how-to-measure` too, if the product has one) as well as the new ones, and the text kept from the first. (Default; owner to confirm.)

## Text model
The owner suggested Gemini Helium. On 18 Dec 2026 it isn't on kie.ai as far as I can find: kie.ai lists Gemini 4 Hydrogen, Neon, Argon and Carbon, and one other reseller lists Helium as "coming soon". At step 2: if kie.ai has Helium, it's tried; if not, the text for three real products is written with Hydrogen (the vision model now) and Argon (kie.ai's flagship) side by side, and the owner picks. A new setting, `AI_COPY_MODEL`, is a list tried in order like `AI_VISION_MODEL`, so moving to Helium later is one line. Left empty, it uses `AI_VISION_MODEL`'s list, so a deploy without it still works; it's shown with the vision models in Settings (`api/about.py`). About 1 cent a product with Hydrogen; the others measured at step 2. The cost is recorded as the product's, like its picks. With a workspace's spending cap reached, Save still runs, text included ([WORKSPACES_PLAN.md](WORKSPACES_PLAN.md)).

The writing rules: the ListingGen rules from the owner's "Wallpaper Listings v2" Claude project, adapted for Shopify (Etsy's limits don't apply), the owner's examples, and the sheet the old n8n flow read ("Shopify Products Automation"), with the prompt of the step that wrote its text if it still exists. Alt texts follow the old flow's rules (step 2). When eRank's listing copy is built ([ERANK_PLAN.md](ERANK_PLAN.md)), the same step can take its keywords.

## Shopify connection
- **A custom app in Shopify's Dev Dashboard.** Since 1 Jan 2026 custom apps can't be made in the store admin. The app gets a 24-hour token from its client ID and secret by itself (client credentials grant) and asks again when it runs out: no sign-in screen, nothing to renew. This only works for a store in the same Shopify organisation as the app, so the store owner creates it from their own login, not a collaborator's.
- **Per workspace**, in Settings › Shopify: store address, client ID, client secret (encrypted with `APP_ENCRYPTION_KEY`, like the Drive token), the two model products' links, and **Check** (shows the shop's name, and confirms the access and that both model products can be read). If a model product is deleted later, Save says so plainly and points to Settings › Shopify. A workspace with no Shopify connection saves to Drive only, as today. Each new workspace makes its own app in its own Dev Dashboard (the same 15 minutes): Funky's app can't reach another organisation's store, as it should be ([WORKSPACES_PLAN.md](WORKSPACES_PLAN.md)). Built before workspaces, the connection is Funky's single row (`ae2fac.myshopify.com`), like the Drive connection, and workspaces step 1 gives it a `workspace_id` with the rest.
- **A free development store for tests,** made in the same Dev Dashboard (so in the same organisation, which the token needs), with the model products imported from part 2's CSV. The Mac app connects to it, never to the real shop. Save is still never pressed on the Mac: Drive comes first, and local Drive is real. The Shopify step is run on its own there, on products marked saved in the local database.
- **Access:** `read_products`, `write_products`, `write_files`, `read_inventory`, `write_inventory` (the stock), `read_metaobjects` (the shop's colour and theme entries), `read_publications`, `write_publications` (sales channels). Shopify's docs name only `write_products` for setting SKUs and attaching images, and none for uploads: `write_files` is there so the build can't stall on it. `read_locations` isn't needed: the location's ID comes from the model product's stock levels, which `read_inventory` covers (Shopify's docs), and the app never looks a location up by name. One more later is a new app version and Release: 2 minutes.
- **`api/shopify.py`:** a thin client for the GraphQL Admin API, pinned to one current API version (Shopify supports each for a year, so one bump a year; from 2026-07 the stock call needs an idempotency key, Shopify's docs), with retries, timeouts and request logging without tokens (CLAUDE.md).

## Your checklist

### 1. Set up in Shopify (about 15 min)
- [ ] Sign in to https://dev.shopify.com with the Funky Designs store owner's login (not a collaborator or staff login).
- [ ] Create an app named `Mockup Generator`.
- [ ] In the app's version, set the Admin API access scopes to `read_products,write_products,write_files,read_inventory,write_inventory,read_metaobjects,read_publications,write_publications`, then **Release**.
- [ ] Install the app on the Funky Designs store (`ae2fac.myshopify.com`).
- [ ] Create a development store (free) in the same Dev Dashboard, and install the app on it too.
- [ ] Send me the development store's `….myshopify.com` address.
- [ ] Keep the client ID and secret to yourself for now: you'll paste them into Settings › Shopify once step 1 is built. Not in chat or email.

### 2. Show me what you have (for step 0)
- [ ] Links to 2–3 typical products: at least one mural and one pattern.
- [ ] The same products as CSV: Products → tick them → **Export** → selected products → CSV.
- [ ] Import that CSV into the development store (its admin: Products → **Import**), so the model products are there for tests.
- [ ] Do you use an app for custom sizes? Which one? (Sizes, materials and samples are Shopify variants: the old flow made them so.)
- [ ] Are any collections automatic by tag? (Decides whether the chat model may add tags.)
- [ ] Which products should be the models, one mural and one pattern? Or I'll suggest after reading them.
- [ ] The ListingGen rules from "Wallpaper Listings v2" (pasted into a Google Doc, link shared), and anything Shopify-specific: tone, length, what every description must mention.
- [ ] 2–3 descriptions you like (can be the products above).
- [ ] The "Shopify Products Automation" sheet the old n8n flow read, shared with me (view only) or exported as CSV, and the prompt of the step that wrote its text, if it still exists.
- [ ] Optional: in Shopify, set the mural model product's category to Wall Murals (Home & Garden > Decor > Wallpaper > Wall Murals), if its category picker offers it; mural drafts copy it.

### 3. Confirm my defaults (or change them)
- [ ] The app copies a model product, and prices stay in Shopify, where you edit them. (Final after step 0.)
- [ ] Once a product is Active or archived in Shopify, the app no longer adds to it.
- [ ] A draft deleted in Shopify: the next Save makes a new one, with all the product's saved images.
- [ ] An image you remove from the draft by hand isn't added back by a later Save.
- [ ] You check and edit the text on the draft in Shopify; the app has no text editor.
- [ ] Text model: Helium if kie.ai has it; otherwise you pick from three samples.

### 4. Once it's built
- [ ] Settings › Shopify on the live app: paste the client ID and secret and the two model products' links, then **Check**.
- [ ] Save one real product, open the draft in Shopify, and tell me what's wrong or missing.

## My checklist

### Step 0: the fields (½ day, after your part 2)
- [ ] Read your examples and write the field table: each field, where it comes from (model product, the app, the chat model) and an example value. You confirm it.
- [ ] Title and SKU formats from your examples; copy the model product, or set fields from settings if copying doesn't fit (an options app, say).
- [ ] From the examples and the CSV: the model's tags split into shop-wide and design tags; colour, theme and any pattern attribute; how the short description and subtitle are made; whether variants sell when out of stock; images beyond the rooms and the measuring guide (a samples photo, variant images), which a copy without images doesn't bring; whether titles must be unique (the old flow's text step avoided titles already in the shop).

### Step 1: connection and draft (2½ days)
- [ ] `api/shopify.py`: GraphQL client, token, retries, logging without secrets.
- [ ] Migration: the Shopify connection (like the Drive one); `shopify_json` on the product (product ID and each stage done: text, SKUs, metafields, stock, collections, channels, each image's media ID by slot), like `drive_json`.
- [ ] Settings › Shopify: store, ID, secret, model products, Check (model products readable).
- [ ] Save: the Shopify step after Drive, each stage recorded; unfinished Shopify work counts as something to save (`start_save`, `save_product`, the product page's button); Save again finishes only what's missing; never a second draft.
- [ ] The copy run asynchronously and polled, as a draft with the final title. On the dev store: whether the handle follows the title; whether the copy keeps the category, metafields, manual collections (else `collectionAddProducts`) and stock; whether its variants are stocked at the model's location (else `inventoryActivate`); whether setting SKUs needs the inventory access; whether a draft can be published to channels.
- [ ] Colour and theme: the shop's entries read, set with `metafieldsSet`, cleared with `metafieldsDelete` when none fits; short description and subtitle set; stock set to 999 with `inventorySetQuantities` at the model's location (by ID), with the idempotency key; variants read in pages, not assumed under 100.
- [ ] Images attached with `productUpdate` only, never `productSet`, with every upload parameter sent and `resourceUrl` as the source; later ones moved into slot order with `productReorderMedia`; no `11-how-to-measure` when the product has none.
- [ ] Product page: "Draft in Shopify" with a link, or the error; the link kept on cleared products.
- [ ] Tests against a fake Shopify: first Save (the copy made as a draft, never Active), Save again after a failure, a stop right after the copy (the model's text, SKUs, tags, colour, theme, short description and subtitle replaced on retry, and a design matching no theme leaving none), stock 999 at the model's location, again after a retry, a later Save with new slots (one before every saved slot, and with an image removed or moved by hand), a product without a measuring guide, a deleted model product, an Active product left alone, a deleted draft (made again with every saved image).
- [ ] CLAUDE.md non-negotiable 3 extended to Shopify; HANDOVER §2.2, §4.4–§4.7 and §8 updated.

### Step 2: the text (1 day)
- [ ] The prompt from your rules; a schema with Shopify's limits (SEO title, meta description); colour and theme only from the shop's entries; no facts it wasn't given. A second, alt-text-only call for a later Save's new slots.
- [ ] Alt texts by the old flow's rules, trimmed in code too: at most 125 characters, one line, no trailing punctuation, hashtags or branding, each different from the product's others, saying what's visible (subject, style, colours, room), keywords worked in naturally.
- [ ] Helium checked on kie.ai; samples for three products; you pick the model; `AI_COPY_MODEL` in `.env.example` (empty: the vision models) and shown in Settings.
- [ ] Tests: the limits, colour and theme only from the shop's list, the facts in the prompt, and a failed AI call leaving Drive saved for Save again to finish.

### Step 3: dev store, then live (½ day)
- [ ] The Mac app against the dev store: the Shopify step run on its own for three products marked saved in the local database (Save isn't pressed on the Mac: local Drive is real); the drafts checked in Shopify.
- [ ] Pushed and live; your first real Save (your part 4); a short report.

About 4½ days in all, after your parts 1 and 2.

## Risks
| Risk | Mitigation |
|---|---|
| Sizes or prices live in an options app, not in Shopify's variants, so copying the product may not bring them | The old flow made them variants; a custom-size app is asked about in part 2. The app sets what it can, and the report says what's left by hand |
| A copied model product brings something of its own | Known from the old n8n flow: colour, theme, short description, subtitle and design tags; the app sets or clears each. The step 0 table lists every other field and who fills it |
| Shopify's docs don't say all that copying a product keeps (manual collections, category, stock) | Checked on the dev store at step 1; the app sets what isn't kept, and the stock always |
| The chat model's tags put a product in the wrong automated collection | Its tags only if your collections allow it (part 2) |
| The text, colour or theme is wrong | It gets only facts the app knows and is told not to add others; colour and theme only from the shop's entries; it's a draft, checked before Active |
| kie.ai's chat models fail (as 3.6 Flash did on 11 Dec) | Models tried in order; Drive is saved anyway, and Save again finishes Shopify |
| Shopify retires the pinned API version | One bump a year, noted in HANDOVER |

## Not in this plan
- Publishing to Etsy (still HANDOVER §15).
- Editing the text in the app; eRank keywords ([ERANK_PLAN.md](ERANK_PLAN.md), which can feed the text later).
- Changing a product that's live in Shopify.

## Done when
- Save on a new product puts the files in Drive and a draft in Shopify: images in slot order with alt texts, description, SEO, short description and subtitle, colour and theme, tags, variants and prices, stock, on the shop's sales channels, hidden until set to Active.
- A failure leaves Drive saved, says why, and Save again finishes it without a second draft.
- The app never deletes or overwrites anything in Shopify, except the model product's values on a draft it has just copied.

## References
- Dev Dashboard apps: https://shopify.dev/docs/apps/build/dev-dashboard/create-apps-using-dev-dashboard
- Access tokens (client credentials grant, 24 hours): https://shopify.dev/docs/apps/build/authentication-authorization/access-tokens
- Single-store custom apps since 1 Jan 2026 (community): https://community.shopify.dev/t/is-it-still-possible-to-create-a-custom-app-for-a-single-store-admin-storefront-access-without-partner-dashboard-cli/28387
- `productDuplicate` (`newStatus`, `newTitle`): https://shopify.dev/docs/api/admin-graphql/latest/mutations/productDuplicate
- `productUpdate` (a new title keeps the handle): https://shopify.dev/docs/api/admin-graphql/latest/mutations/productUpdate
- `stagedUploadsCreate`: https://shopify.dev/docs/api/admin-graphql/latest/mutations/stageduploadscreate
- `productReorderMedia`: https://shopify.dev/docs/api/admin-graphql/latest/mutations/productReorderMedia
- Product media (WebP supported; `productSet` replaces a product's files): https://shopify.dev/docs/apps/build/online-store/product-media
- Products made through the API are on no sales channel until published (community): https://community.shopify.dev/t/graphql-api-productcreate-does-not-publish-product-to-channel/11052
- `metaobjects` (needs `read_metaobjects`): https://shopify.dev/docs/api/admin-graphql/latest/queries/metaobjects
- Category metafields: https://help.shopify.com/en/manual/custom-data/metafields/category-metafields
- `inventorySetQuantities` (`changeFromQuantity` from 2026-04; idempotency key required from 2026-07): https://shopify.dev/docs/api/admin-graphql/latest/mutations/inventorySetQuantities
- `Location` (`read_inventory` is enough): https://shopify.dev/docs/api/admin-graphql/latest/objects/Location
- Shopify's product taxonomy (`hg-3-68` is Home & Garden > Decor > Wallpaper): https://github.com/Shopify/product-taxonomy
- The old n8n flow: its export, [N8N_SHOPIFY_WORKFLOW.md](N8N_SHOPIFY_WORKFLOW.md), and [the report on it](reports/shopify-n8n-flow-2026-12-19.md)
