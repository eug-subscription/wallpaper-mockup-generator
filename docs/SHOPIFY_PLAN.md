# Shopify drafts: plan

Separate from the phases (owner, 18 Dec 2026). Goal: **Save** puts the Shopify images in Drive, as now, and also makes a **draft product** in the shop's Shopify store with everything filled in that can be, ready to check and publish in one click.

**Status (19 Dec 2026):** plan written and reviewed ([review](reports/shopify-plan-review-2026-12-19.md)). Claude checked the review against the code and Shopify's docs, and the reviewer agreed with the result: its confirmed points are folded in below. Three of its claims aren't in Shopify's docs (copying a product drops manual collections and stock levels; SKUs need `write_inventory`), its WebP warning was wrong (Shopify lists WebP for product images), and its `productSet` suggestion would remove images, so it's not used. The same day the shop's old n8n flow was read ([report](reports/shopify-n8n-flow-2026-12-19.md); the flow's export: [N8N_SHOPIFY_WORKFLOW.md](N8N_SHOPIFY_WORKFLOW.md)), the owner did part 1 (the app is installed on the live shop and the dev store, and both give a token), the live shop was read through the API ([report](reports/shopify-shop-read-2026-12-19.md)), and the owner answered its questions. **Step 0 is done:** the table below is its result. **Step 1 is built and tested (19 Dec 2026, [report](reports/shopify-step-1.md)), not pushed:** the connection, Settings › Shopify, and Save's Shopify step, run for real against the dev store. Every step 1 check has passed, colour and theme among them. **The listing rules are approved** (owner, 19 Dec 2026, [report](reports/shopify-listing-rules-2026-12-19.md)) and folded in below. **Step 2 is built and tested (19 Dec 2026, [report](reports/shopify-step-2.md)), not pushed:** the chat model writes the text by the listing rules, and the code checks it. Open: you pick the model from the samples, and the model products' last fixes (your checklist, "Before step 2"). Next: step 3, when the owner says go.

## What the owner decided
- **Save does both** (18 Dec 2026). Drive first, as now, then the Shopify draft. No second button.
- **Fill everything that can be filled** (18 Dec 2026), modelled on the shop's current products, which the owner showed on 19 Dec 2026.
- **Same rule as Drive** (18 Dec 2026). Nothing goes to Shopify before Save. The app never deletes or overwrites anything in Shopify, except the model product's values on a draft it has just copied (its text, SKUs, tags, design metafields and manual collections, replaced or cleared; 19 Dec 2026); a later Save adds new images to the same draft.
- **The chat model writes the text** (18 Dec 2026: the description and the alt texts; 19 Dec 2026: the title, SEO, short description and subtitle too, and it picks the colour, theme and tags from the shop's own lists). The owner suggested Gemini Helium (see "Text model").
- **Store, SKUs and stock** (19 Dec 2026): the store is `ae2fac.myshopify.com`; every variant carries the product's SKU; stock is tracked, 999 a variant, as the old flow set it, since the wallpaper is printed on demand.
- **Models: the latest product of each kind** (19 Dec 2026): Bauhaus Mural Wallpaper in Blue, Red and Yellow (EV181) for murals, Blue and Gold Floral Mosaic Wallpaper (EV164) for patterns. Only their sizes, prices and settings carry over. Everything about the design is set with care: some live products carry stray tags.
- **Images** (19 Dec 2026): the first room, the design on its own (a mural's whole design, a pattern's one repeat, not tiled; always WebP, 2048 px on the long side; saved to Drive too), the materials guide, the measuring guide, then the other rooms. The materials guide is the same picture on every product: one file in the shop's Files, attached, never uploaded again.
- **Tags** (19 Dec 2026): every relevant tag the shop already has, also one no collection uses yet (Red, for a collection of red designs later). Never a new tag.
- **Application method and titles** (19 Dec 2026): all four methods on every product. Mural titles say Mural; pattern titles end in Wallpaper and never say Pattern.
- **Listing rules** (19 Dec 2026): the old ListingGen rules are out of date. New ones were researched (Shopify, e-commerce, Google Shopping) and approved the same day: [listing rules](reports/shopify-listing-rules-2026-12-19.md), section 2. US English everywhere in the shop's text (owner: "it is us shop. must be US spelling everywhere").

## What a draft gets
From the live shop, read through the API on 19 Dec 2026 ([shop report](reports/shopify-shop-read-2026-12-19.md)), and the owner's answers.

| Field | From |
|---|---|
| Status | Draft |
| Title | The chat model, in the shop's style: "Bauhaus Mural Wallpaper in Blue, Red and Yellow", "Desert Dunes and Turquoise Sea Wall Mural", "Blue and Gold Floral Mosaic Wallpaper". Mural titles say Mural; pattern titles end in Wallpaper and never say Pattern (owner) |
| Description | The chat model's paragraphs about the design and the rooms it suits (Bauhaus: four, keywords in bold), then the model product's fixed blocks (materials, sizes, delivery, package contents), copied as they are |
| SEO title and meta description | The chat model, by the [listing rules](reports/shopify-listing-rules-2026-12-19.md): at most 60 and 160 characters; the code adds the meta description's fixed ending, naming the four application methods |
| Short description and subtitle | The chat model (Bauhaus: 179 characters, and one line), into the theme's metafields `custom.product_short_description` and `descriptors.subtitle` (at most 600 and 70 characters: the shop's definitions, 19 Dec 2026). Not made in code from the description and title, as the old flow did: the live products have their own |
| Images | Slot 1's room, then the design on its own, the materials guide, `11-how-to-measure`, then the other slots in order (owner). The rooms are the Shopify exports (2048 × 2048, as in Drive). The design on its own is made from the design file, turned as chosen on New product and resized only, no AI (non-negotiable 1): always WebP, at the exports' quality, and 2048 px on the long side, like the other Shopify images and as Shopify recommends, never enlarged (owner). A mural's whole design (Bauhaus: 2048 × 1146), a pattern's one repeat, not tiled (as EV164's `Design-Product164-…`, 2048 × 2048, not the tiled image EV164 shows 2nd today). Not the file as uploaded: the app takes designs up to 200 MB, and Shopify's API takes images up to 20 MB and 20 MP. Saved to Drive too, at the same Save, in the product's `Shopify/` folder as `00-design.webp` (owner, 19 Dec 2026; the name is a default) The materials guide is a file already in the shop's Files (`FunkyDesignsmaterials.jpg`, 5 Nov 2026; its 22 later copies are the same picture), attached, never uploaded again. No measuring guide when the product has none (one whose Drive folder was made before 17 Dec 2026, or a workspace's before its guide templates are drawn): the rest move up |
| Alt texts | The chat model for the rooms and the design, by the [listing rules](reports/shopify-listing-rules-2026-12-19.md); a fixed text for the measuring guide. The materials guide keeps its own |
| Colour and theme | Shopify's category metafields `shopify.color-pattern` and `shopify.theme`. The chat model picks from the shop's own entries (24 colours, 31 themes on 19 Dec 2026), which the app reads from Shopify; it never creates one. One to three of each, no pattern entries as colours (listing rules). One the design matches none of is cleared from the draft, so the model's doesn't stay |
| Application method | The category metafield `shopify.wallpaper-application-method`, set to all four (Peel & stick, Pre-pasted, Vinyl, Traditional) on every product (owner) |
| Tags | The shop-wide tags, copied from the model: Wallpaper, New, Peel and Stick, Pre-pasted, and Mural on murals. The rest are the chat model's, chosen only from the tags the shop already has (60 on 19 Dec 2026, read from Shopify at each Save): every relevant one, also one no collection uses yet (owner). Never a new tag, and never the status tags Sale or Bestseller. The code adds Bedroom and Livingroom always, Office except on children's designs, and every chosen colour the shop has as a tag (listing rules). The model's own design tags are removed |
| Variants, options, prices | Copied from the model: Wallpaper application method (4) × Size. Murals: 15 sizes and 2 samples (68 variants); patterns: 14 lengths at 28" wide and 2 samples (64) |
| SKUs | The product's SKU on every variant (owner) |
| Stock | Tracked, 999 a variant (owner), at the model's location (one: "USA"). Always set after the copy, as Shopify doesn't document whether copying keeps it (the dev store's copy kept it, 19 Dec 2026). Not sold when out of stock, copied (as on every product read) |
| Product type, vendor, category, theme template, shipping, weight, other metafields | Copied from the model (on every product read: Mural or Pattern, Funky Designs, Home & Garden > Decor > Wallpaper, `new_product_page`, weight 0, package "Sample box"). Material and Sustainability are copied (Responsibly sourced: owner, 19 Dec 2026, the supplier can back it); finish, removal type, pattern match and washability stay empty (listing rules). Review metafields (Loox's, `reviews.*`) never: cleared if the model has any. Metafields with Shopify's "unique values" option aren't copied (Shopify's docs): the app sets any that matter |
| Collections | They follow from the tags and the type: 43 of the shop's 45 collections are automatic (41 by tag, Murals and Wallpapers by type). The two manual ones, Bestsellers and Custom Wallpaper Orders, never: the copy keeps the model's manual collections (dev store, 19 Dec 2026), so the app takes the draft out of them |
| Sales channels | The model's: all 7 on 19 Dec 2026 (Online Store, Shop, Inbox, Google & YouTube, Facebook & Instagram, Pinterest, TikTok). A copy keeps them (dev store, 19 Dec 2026): Shopify shows them as unpublished while it's a draft, and it's live on all of them once made Active. The app publishes to them anyway, as a safeguard. A draft stays hidden until set to Active |
| URL handle | Made by the code from the title's keywords and the SKU, at most 60 characters (`blue-gold-floral-mosaic-wallpaper-ev164`; listing rules), and set with `productUpdate`, as the copy's own follows its title (dev store, 19 Dec 2026). If another product already has it, Shopify refuses it, and the draft keeps Shopify's own. Never changed afterwards |

## How it works
On Save, after the Drive files, which gain one: the design on its own, `Shopify/00-design.webp` (owner, 19 Dec 2026). A Shopify failure never undoes Drive.
1. **Text.** One call to the chat model through the AI interface (HANDOVER §4.8), with the design's preview (at most 1024 px, for description only: CLAUDE.md non-negotiable 1; the stored description alone is too thin, listing rules) and what the app already knows: name, kind, the design's description (§6.2) and each room's (§6.1), and the shop's colour and theme entries and tags, read from Shopify, to pick from. It returns the title, the description's paragraphs, the SEO title and description, the short description, the subtitle, the colours, themes and tags, and an alt text per image. Code checks the answer against the listing rules and asks once more when a check fails; what still fails is cut or dropped (`api/shopify_text.py`). It may not state facts it wasn't given (sizes, material, delivery): those are in the model's fixed blocks. (A pattern's repeat isn't given to it: the text never has measurements.) Cached like other AI answers, and shown on Costs.
2. **Draft.** The model product for the kind (mural or pattern) is copied without its images (`productDuplicate`, run asynchronously and polled, as Shopify advises for products with many variants), as a draft (`newStatus: DRAFT`: without it the copy takes the model's status, Active) and with the final title (`newTitle`), which names the URL handle. Then its SKUs, description (the chat model's paragraphs before the model's fixed blocks), tags, SEO, short description and subtitle, colour, theme and application method are set (`metafieldsSet`; one the design matches none of, and any review metafield, is removed with `metafieldsDelete`), it's taken out of any manual collection it kept, and its stock is set: 999 a variant at the model's location, whose ID comes from the model's stock levels (`inventorySetQuantities`; each variant first stocked at that location with `inventoryActivate` if the copy isn't). Until they are, the draft still carries the model's text, SKUs, tags and metafields, which is why each stage is recorded (5).
3. **Images.** The rooms, the design on its own and the measuring guide are uploaded from the server straight to Shopify (staged uploads: every parameter Shopify returns is sent, and its `resourceUrl` is the source), not linked from Drive, and attached with `productUpdate`, which only adds, each with its alt text. The materials guide is attached from the shop's Files without uploading it again (`fileUpdate`'s `referencesToAdd`). Then they're put in order (the table above) with `productReorderMedia`. Never `productSet`: it replaces the product's whole list of files and removes any not included (Shopify's docs).
4. **Channels.** Published to the model product's sales channels, read from the model (`resourcePublicationsV2`). A product made through the API is on none otherwise; a copy keeps the model's (dev store, 19 Dec 2026), so this is a safeguard.
5. **Recorded, stage by stage,** in `shopify_json` on the product: the Shopify product's ID, then each stage as it's done (text and SKUs set, metafields, stock, collections, channels, each image's media ID by slot, the design's and the guides'). A retry does exactly the stages not done. The product page shows "Draft in Shopify" with a link to it in the Shopify admin, also after the 30-day clean-up, beside "Open in Drive".

- **If it fails half-way** (Shopify or the AI down): the product shows it's in Drive and why Shopify failed. **Save again** does only what's missing, and never makes a second draft. Today Save is refused, and its button disabled or hidden, once nothing is left for Drive (`start_save`, `save_product`, the product page), so unfinished Shopify work has to count as something to save. The saved-images count on Costs stays Drive files only.
- **Saving again later** (more slots approved): new images are added to the same draft, with alt texts from a small call for the new slots only (title, description and SEO untouched). Each is then moved to just after the image of the nearest earlier slot still on the draft, or to the front if there's none (`productReorderMedia`, which moves only the images named). Positions are worked out from the draft's images as Shopify has them then, as some may have been removed or reordered by hand; anything reordered by hand stays put, and an image removed by hand isn't added again (owner, 19 Dec 2026). Text and images already there are left alone.
- **Once the product isn't a draft** (made Active or archived in Shopify): the app doesn't touch it. Save still saves to Drive and says the new images weren't added to Shopify. (Owner, 19 Dec 2026.)
- **If the draft was deleted in Shopify:** the next Save finds it gone and makes a new one, with every image already saved, the design on its own and the guides as well as the new ones, and the text kept from the first. (Owner, 19 Dec 2026.)

## Text model
The owner suggested Gemini Helium, then Gemini 3.8 Flash (19 Dec 2026: "it is good and cheap"). On 19 Dec 2026 kie.ai doesn't have Helium ("The model is not supported"), and 3.8 Flash and Argon (its flagship) are listed but refuse every call, so the text for three real products was written with Hydrogen (the vision model now), Carbon and Neon side by side ([samples](reports/shopify-step-2-samples.md)), and the owner picks. Whichever it is must accept images, as it sees the design's preview (listing rules). A new setting, `AI_COPY_MODEL`, is a list tried in order like `AI_VISION_MODEL`, so moving to Helium later is one line. Left empty, it uses `AI_VISION_MODEL`'s list, so a deploy without it still works; it's shown with the vision models in Settings (`api/about.py`). Measured at step 2 (19 Dec 2026): 0.6 to 2.6 cents a product with Hydrogen, about 1 cent with Carbon, 2 to 11 cents with Neon. The cost is recorded as the product's, like its picks. With a workspace's spending cap reached, Save still runs, text included ([WORKSPACES_PLAN.md](WORKSPACES_PLAN.md)).

The writing rules: the [listing rules](reports/shopify-listing-rules-2026-12-19.md), section 2 (approved by the owner, 19 Dec 2026), replace the old ListingGen rules, which are out of date. They're checked against the shop's recent products, and settle the URL, the text lengths, unique titles and the category metafields. The sheet the old n8n flow read ("Shopify Products Automation") and the step that wrote its text are gone (owner, 19 Dec 2026). When eRank's listing copy is built ([ERANK_PLAN.md](ERANK_PLAN.md)), the same step can take its keywords.

## Shopify connection
- **A custom app in Shopify's Dev Dashboard.** Since 1 Jan 2026 custom apps can't be made in the store admin. The app gets a 24-hour token from its client ID and secret by itself (client credentials grant) and asks again when it runs out: no sign-in screen, nothing to renew. This only works for a store in the same Shopify organisation as the app, so the store owner creates it from their own login, not a collaborator's. Made by hand (**Create app manually**), not with Shopify CLI, which scaffolds a Node app with its own sign-in that this app doesn't need. Confirmed on 19 Dec 2026: the live shop and the dev store are both in the app's organisation (Funky Designs), and both give a token. The client secret was rotated the same day, after it was pasted into a chat, and is to be rotated once more (your checklist, part 0).
- **Per workspace**, in Settings › Shopify: store address, client ID, client secret (encrypted with `APP_ENCRYPTION_KEY`, like the Drive token), the two model products' links, the materials guide (a file in the shop's Files), and **Check** (shows the shop's name, and confirms the access and that both model products and the materials guide can be read). If a model product is deleted later, Save says so plainly and points to Settings › Shopify. A workspace with no Shopify connection saves to Drive only, as today. Each new workspace makes its own app in its own Dev Dashboard (the same 15 minutes): Funky's app can't reach another organisation's store, as it should be ([WORKSPACES_PLAN.md](WORKSPACES_PLAN.md)). Built before workspaces, the connection is Funky's single row (`ae2fac.myshopify.com`), like the Drive connection, and workspaces step 1 gives it a `workspace_id` with the rest.
- **A free development store for tests,** `myfunkydesigns-dev.myshopify.com`, in the same organisation (which the token needs), with the model products and the materials guide copied to it through the API at step 1 (read from the live shop, made in the dev store), with the colour and theme entries they use (which may need `write_metaobjects`: a new app version, decided at step 1). The Mac app connects to it, never to the real shop. Save is still never pressed on the Mac: Drive comes first, and local Drive is real. The Shopify step is run on its own there, on products marked saved in the local database.
- **On a Mac** (reading the shop, dev-store tests), the client ID and secret are in `secrets/shopify.env` (`SHOPIFY_CLIENT_ID`, `SHOPIFY_CLIENT_SECRET`), git-ignored like the Drive key, never in the repo or chat. Set up on both of the owner's Macs on 19 Dec 2026. On another machine, copy the file across or make it again (the Dev Dashboard shows both under the app's **Settings**); run in Terminal from the repo:

  ```sh
  mkdir -p secrets && read "ID?Client ID: " && read -s "SECRET?Client secret: " && echo && (umask 077; printf 'SHOPIFY_CLIENT_ID=%s\nSHOPIFY_CLIENT_SECRET=%s\n' "$ID" "$SECRET" > secrets/shopify.env) && unset ID SECRET && echo saved
  ```

  From a Mac, only reads are sent to the live shop (`ae2fac`); anything that writes goes to the dev store.
- **Access:** `read_products`, `write_products`, `write_files`, `read_inventory`, `write_inventory` (the stock), `read_metaobjects` (the shop's colour and theme entries), `read_publications`, `write_publications` (sales channels). Shopify's docs name only `write_products` for setting SKUs and attaching images, and none for uploads: `write_files` is there so the build can't stall on it, and covers reading the shop's Files (it found the materials guide). The shop's tags (`productTags`) come with `read_products`. `read_locations` isn't needed: the location's ID comes from the model product's stock levels, which `read_inventory` covers (Shopify's docs), and the app never looks a location up by name (a location's name does need `read_locations`, 19 Dec 2026). One more later is a new app version and Release: 2 minutes. The token's `scope` lists a write scope without its read scope (write includes read): on 19 Dec 2026 both stores gave `write_products,write_files,write_inventory,read_metaobjects,write_publications`, so Check must accept that.
- **`api/shopify.py`:** a thin client for the GraphQL Admin API, pinned to one current API version (2026-10 when read on 19 Dec 2026; Shopify supports each for a year, so one bump a year; from 2026-07 the stock call needs an idempotency key, Shopify's docs), with retries, timeouts and request logging without tokens (CLAUDE.md). The token request sends `Accept: application/json`: without it, Shopify sends its errors (`shop_not_permitted`, `app_not_installed`, `application_cannot_be_found`) as an HTML page.

## Your checklist

### 0. For step 1's last check (open, 19 Dec 2026)
- [ ] Rotate the app's client secret again (Dev Dashboard, the app's **Settings**): a development log printed it into a Claude session on 19 Dec 2026. Then save the new one in `secrets/shopify.env` on both Macs (the command under Shopify connection) and in Settings › Shopify on localhost:3000.
- [x] The dev store's colour, theme and application-method values (done 19 Dec 2026: a few of each, enough for the check; setting and removing them both work). It had none, and the app can only read them, so colour and theme (and taking the model's off a draft) can't be tried there yet. In the dev store's admin (https://admin.shopify.com/store/myfunkydesigns-dev/products), open **Bauhaus Mural Wallpaper in Blue, Red and Yellow**, and under **Category metafields** add what the live one has: **Color** Beige, Blue, Black, Yellow, Red and Geometric; **Theme** Art, Modern and Retro/Vintage; **Wallpaper application method** all four; then **Save**. Then **Blue and Gold Floral Mosaic Wallpaper**: Color Blue, Gold and White; Theme Botanical, Floral and Art. About 5 minutes. (The other way, giving the app `write_metaobjects`, would give the live app that access too.)

### 1. Set up in Shopify (done, 19 Dec 2026)
- [x] Sign in to https://dev.shopify.com with the Funky Designs store owner's login (not a collaborator or staff login).
- [x] Create the app by hand: **Create app** → **Create app manually** (not Shopify CLI), named `Mockup Generator`.
- [x] Its version `v1`: App URL `https://shopify.dev/apps/default-app-home` (Shopify's default for an app not embedded in the admin), **Embed app in Shopify admin** unticked, no redirect URLs, legacy install flow off, no privacy or terms URLs, webhooks API version 2026-10 (unused), scopes `read_products,write_products,write_files,read_inventory,write_inventory,read_metaobjects,read_publications,write_publications`, then **Release**.
- [x] Install it on Funky Designs (`ae2fac.myshopify.com`): the app's **Installs** card → **Test app** → choose the store.
- [x] The development store already existed, `myfunkydesigns-dev.myshopify.com`, in the same organisation; the app is installed on it too.
- [x] Token check: both stores give a token with every scope.

Keep the client secret to yourself until Settings › Shopify is built: not in chat or email. The client ID isn't secret.

### 2. Show me what you have (for step 0; done, 19 Dec 2026)
- [x] Links to 2–3 typical products: [Green Mountains](https://myfunkydesigns.com/products/green-mountains-wall-mural-watercolor-pine-tree-mural-misty-forest-wallpaper-peel-and-stick-nature-wall-decal-pvc-free-mural) (mural), [Dark Fern](https://myfunkydesigns.com/products/dark-fern-botanical-pattern-wallpaper-floral-leaves-from-wild-forest-decal-peel-and-stick-removable-greenery-decor-pvc-free-black-and-green) (pattern), and Bauhaus Mural Wallpaper in Blue, Red and Yellow (mural, SKU `EV181`, screenshots).
- [x] Save the app's client ID and secret in `secrets/shopify.env` (Shopify connection), on both Macs, so the products, collections and the shop's lists are read through the API. No CSV is needed, and the old flow's sheet is gone (owner).
- [x] The models: the latest of each kind, EV181 for murals and EV164 for patterns (owner).
- [x] ~~The ListingGen rules and descriptions you like~~: replaced by new listing rules, researched separately before step 2 (Text model).
- [x] No app for custom sizes: sizes are Shopify variants on every product read, and custom sizes are asked for by message (owner, 19 Dec 2026).
- [x] ~~Optional: set the mural model product's category to Wall Murals~~: dropped. That category has no Color, Theme or Application method field (listing rules).

### 3. Confirm my defaults (confirmed, 19 Dec 2026)
- [x] The app copies a model product, and prices stay in Shopify, where you edit them (owner, 19 Dec 2026: the latest of each kind).
- [x] Once a product is Active or archived in Shopify, the app no longer adds to it.
- [x] A draft deleted in Shopify: the next Save makes a new one, with all the product's saved images.
- [x] An image you remove from the draft by hand isn't added back by a later Save.
- [x] You check and edit the text on the draft in Shopify; the app has no text editor.
- [x] The design on its own is saved to Drive too, as `Shopify/00-design.webp` (owner, 19 Dec 2026).
- [ ] Text model: pick from the three [samples](reports/shopify-step-2-samples.md) (Helium isn't on kie.ai; 3.8 Flash and Argon weren't answering on 19 Dec 2026).

### Before step 2: the two model products, in the live shop
Every draft copies these (details in the [listing rules](reports/shopify-listing-rules-2026-12-19.md), section 5).
- [x] EV164, description: paste in EV181's "Peel and Stick Vinyl" and "Traditional Wallpaper" blocks. (Seen done on the live shop, 19 Dec 2026; the other three were still open then.)
- [ ] Both, Category metafields: Material = Polyester, Vinyl, Paper. EV181: clear Removal type. EV164: Sustainability = Responsibly sourced.
- [ ] Both, in the Google & YouTube app: tick "This is a custom product".
- [ ] Content › Files, the materials guide: set its alt text (the wording is in the report).

### 4. Once it's built
- [ ] Settings › Shopify on the live app: paste the client ID and secret, the two model products' links and the materials guide's, then **Check**.
- [ ] Save one real product, open the draft in Shopify, and tell me what's wrong or missing.

## My checklist

### Step 0: the fields (done, 19 Dec 2026)
- [x] Read your examples and write the field table: each field, where it comes from (model product, the app, the chat model) and an example value ([shop report](reports/shopify-shop-read-2026-12-19.md); the table above, after your answers).
- [x] Title and SKU formats from your examples; copying the model product fits (no options app seen).
- [x] Read through the API: the collections and their rules, the shop's tags, colours and themes, the model's tags split into shop-wide and design tags, how the short description and subtitle are made (written), whether variants sell when out of stock (no), and the images beyond the rooms (the design on its own and the materials guide). Whether titles must be unique, as the old flow's text step had it, goes to the listing rules.

### Step 1: connection and draft (3 days; built 19 Dec 2026, [report](reports/shopify-step-1.md))
- [x] `api/shopify.py`: GraphQL client, token, retries, logging without secrets.
- [x] The two model products and the materials guide copied to the dev store through the API (`scripts/shopify_dev_store.py`; only reads on the live shop), with a manual collection, Bestsellers, to check the copy against. **Not** the colour and theme entries: making them needs `write_metaobjects` (your checklist, part 0).
- [x] Migration: the Shopify connection (like the Drive one); `shopify_json` on the product (product ID and each stage done: text, SKUs, metafields, stock, collections, channels, each image's media ID by slot, the design's and the guides'), like `drive_json`.
- [x] Settings › Shopify: store, ID, secret, model products, materials guide, Check (model products and the guide readable).
- [x] Save: the Shopify step after Drive, each stage recorded; unfinished Shopify work counts as something to save (`start_save`, `save_product`, the product page's button); Save again finishes only what's missing; never a second draft.
- [x] The copy run asynchronously and polled, as a draft with the final title. On the dev store (answers in the report): whether the handle follows the title; whether the copy keeps the category, metafields, manual collections (the draft is taken out of any) and stock; whether its variants are stocked at the model's location (else `inventoryActivate`); whether setting SKUs needs the inventory access; whether a draft can be published to channels.
- [x] Colour, theme and tags from the shop's lists, read at each Save (setting and removing colour and theme checked on the dev store, 19 Dec 2026); colour and theme set with `metafieldsSet`, cleared with `metafieldsDelete` when none fits; application method set to all four; review metafields cleared; the description's paragraphs put before the model's fixed blocks; short description and subtitle set; stock set to 999 with `inventorySetQuantities` at the model's location (by ID), with the idempotency key; variants read in pages, not assumed under 100.
- [x] The design on its own: the design file turned as chosen on New product, resized to 2048 px on the long side (never enlarged), always WebP at the exports' quality, no AI; a mural's whole design, a pattern's one repeat, not tiled. Written to Drive with the product's first Save after this is built, as `Shopify/00-design.webp` (never overwritten, like every Drive file), and uploaded to Shopify from the same file.
- [x] Images attached with `productUpdate` only, never `productSet`, with every upload parameter sent and `resourceUrl` as the source; the materials guide attached from the shop's Files without uploading it again (`fileUpdate`'s `referencesToAdd`, checked on the dev store); all put in order with `productReorderMedia`: slot 1, the design, materials, measuring guide, the other slots; no measuring guide when the product has none; later ones moved into slot order.
- [x] Product page: "Draft in Shopify" with a link, or the error; the link kept on cleared products.
- [x] Tests against a fake Shopify: first Save (the copy made as a draft, never Active), Save again after a failure, a stop right after the copy (the model's text, SKUs, tags, colour, theme, short description and subtitle replaced on retry, and a design matching no theme leaving none), stock 999 at the model's location, again after a retry, the image order, a later Save with new slots (one before every saved slot, and with an image removed or moved by hand), a product without a measuring guide, a deleted model product, an Active product left alone, a deleted draft (made again with every saved image, the design and the guides).
- [x] CLAUDE.md non-negotiable 3 extended to Shopify; HANDOVER §2.2, §4.4–§4.7 and §8 updated.

### Before step 2, separately: the listing rules (½ day)
- [x] Research what works for Shopify listings, e-commerce SEO and Google Shopping (titles, descriptions, SEO fields, alt texts, tags, URLs, the category metafields Shopify suggests), checked against the shop's recent products, written up as short rules for you to approve ([report](reports/shopify-listing-rules-2026-12-19.md); approved 19 Dec 2026). Step 2's prompt is built from them.

### Step 2: the text (1 day; built 19 Dec 2026, [report](reports/shopify-step-2.md))
- [x] The prompt from the listing rules, with the design's preview; a schema with their limits; their checks in code, with one more try when one fails; step 1's code adjusted as they list; the handle made and set; the shop's titles and SEO texts read to keep them unique; colour, theme and tags only from the shop's lists (never Sale or Bestseller); no facts it wasn't given. A second, alt-text-only call for a later Save's new slots.
- [x] Alt texts by the listing rules, trimmed in code too: at most 125 characters, one line, no full stop or "…" at the end, no shop name, each different from the product's others; the measuring guide's is fixed.
- [x] US spelling checked in code on everything sent to Shopify.
- [x] Helium checked on kie.ai (not there); samples for three products; `AI_COPY_MODEL` in `.env.example` (empty: the vision models) and shown in Settings. **You pick the model** (your checklist, part 3).
- [x] Tests: the limits, colour, theme and tags only from the shop's lists, the facts in the prompt, and a failed AI call leaving Drive saved for Save again to finish.

### Step 3: dev store, then live (½ day)
- [ ] The Mac app against the dev store: the Shopify step run on its own for three products marked saved in the local database (Save isn't pressed on the Mac: local Drive is real); the drafts checked in Shopify.
- [ ] Pushed and live; your first real Save (your part 4); a short report.

About 5 days in all.

## Risks
| Risk | Mitigation |
|---|---|
| Sizes or prices live in an options app, not in Shopify's variants, so copying the product may not bring them | None seen: every product read has its sizes and prices as variants (the owner confirmed there's no options app) |
| A copied model product brings something of its own | Known from the live shop: text, tags, colour, theme, short description, subtitle, review metafields (Loox) and manual collections (Bestsellers). The app replaces or clears each, and the models are recent products without reviews or manual collections |
| Shopify's docs don't say all that copying a product keeps (manual collections, category, stock) | Checked on the dev store at step 1; the app sets what isn't kept, and the stock always |
| The chat model's tags put a product in the wrong collection | Tags only from the shop's own list, never Sale or Bestseller; it's a draft, checked before Active |
| The text, colour or theme is wrong | It gets only facts the app knows and is told not to add others; colour and theme only from the shop's entries; it's a draft, checked before Active |
| kie.ai's chat models fail (as 3.6 Flash did on 11 Dec) | Models tried in order; Drive is saved anyway, and Save again finishes Shopify |
| Shopify retires the pinned API version | One bump a year, noted in HANDOVER |

## Not in this plan
- Publishing to Etsy (still HANDOVER §15).
- Editing the text in the app; eRank keywords ([ERANK_PLAN.md](ERANK_PLAN.md), which can feed the text later).
- Changing a product that's live in Shopify.

## Done when
- Save on a new product puts the files in Drive (the design on its own among them) and a draft in Shopify: the images in order (the first room, the design, the materials and measuring guides, the other rooms) with alt texts, title, description, SEO, short description and subtitle, colour, theme and application method, tags from the shop's list, variants and prices, stock, on the shop's sales channels, hidden until set to Active.
- A failure leaves Drive saved, says why, and Save again finishes it without a second draft.
- The app never deletes or overwrites anything in Shopify, except the model product's values on a draft it has just copied.

## References
- Dev Dashboard apps: https://shopify.dev/docs/apps/build/dev-dashboard/create-apps-using-dev-dashboard
- Access tokens (client credentials grant, 24 hours): https://shopify.dev/docs/apps/build/authentication-authorization/access-tokens
- Client credentials grant (same organisation, errors): https://shopify.dev/docs/apps/build/authentication-authorization/client-credentials-grant
- Single-store custom apps since 1 Jan 2026 (community): https://community.shopify.dev/t/is-it-still-possible-to-create-a-custom-app-for-a-single-store-admin-storefront-access-without-partner-dashboard-cli/28387
- `productDuplicate` (`newStatus`, `newTitle`): https://shopify.dev/docs/api/admin-graphql/latest/mutations/productDuplicate
- `productUpdate` (a new title keeps the handle): https://shopify.dev/docs/api/admin-graphql/latest/mutations/productUpdate
- `stagedUploadsCreate`: https://shopify.dev/docs/api/admin-graphql/latest/mutations/stageduploadscreate
- `fileUpdate` (`referencesToAdd`, attaching a file already in Files): https://shopify.dev/docs/api/admin-graphql/latest/mutations/fileUpdate
- `productReorderMedia`: https://shopify.dev/docs/api/admin-graphql/latest/mutations/productReorderMedia
- `productTags` (the shop's tags): https://shopify.dev/docs/api/admin-graphql/latest/queries/productTags
- Product media (WebP supported; images at most 20 MB and 4472 × 4472 px through the API; `productSet` replaces a product's files): https://shopify.dev/docs/apps/build/online-store/product-media
- Products made through the API are on no sales channel until published (community): https://community.shopify.dev/t/graphql-api-productcreate-does-not-publish-product-to-channel/11052
- `metaobjects` (needs `read_metaobjects`): https://shopify.dev/docs/api/admin-graphql/latest/queries/metaobjects
- Category metafields: https://help.shopify.com/en/manual/custom-data/metafields/category-metafields
- `inventorySetQuantities` (`changeFromQuantity` from 2026-04; idempotency key required from 2026-07): https://shopify.dev/docs/api/admin-graphql/latest/mutations/inventorySetQuantities
- `Location` (`read_inventory` is enough for its ID): https://shopify.dev/docs/api/admin-graphql/latest/objects/Location
- Shopify's product taxonomy (`hg-3-68` is Home & Garden > Decor > Wallpaper): https://github.com/Shopify/product-taxonomy
- The old n8n flow: its export, [N8N_SHOPIFY_WORKFLOW.md](N8N_SHOPIFY_WORKFLOW.md), and [the report on it](reports/shopify-n8n-flow-2026-12-19.md)
- The live shop as read on 19 Dec 2026: [shopify-shop-read-2026-12-19.md](reports/shopify-shop-read-2026-12-19.md)
