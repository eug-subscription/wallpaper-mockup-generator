# Shopify drafts: plan

Separate from the phases (owner, 18 Dec 2026). Goal: **Save** puts the Shopify images in Drive, as now, and also makes a **draft product** in the shop's Shopify store with everything filled in that can be, ready to check and publish in one click.

**Status (18 Dec 2026):** plan written, nothing built. Waiting for the owner's checklist, parts 1 and 2.

## What the owner decided (18 Dec 2026)
- **Save does both.** Drive first, as now, then the Shopify draft. No second button.
- **Fill everything that can be filled.** The owner will show the shop's current products to model the drafts on.
- **Same rule as Drive.** Nothing goes to Shopify before Save. The app never deletes or overwrites anything in Shopify; a later Save adds new images to the same draft.
- **The chat model writes the description and the alt texts.** The owner suggested Gemini Helium (see "Text model").

## What a draft gets
Final list at step 0, from the owner's examples.

| Field | From |
|---|---|
| Status | Draft |
| Title | The design name, in the shop's format (from the examples) |
| Description | The chat model |
| SEO title and meta description | The chat model |
| Images | The Shopify exports (2048 × 2048, as in Drive) in slot order, `11-how-to-measure` last |
| Alt texts | The chat model, one per image: the room and the design |
| Tags | Copied from the model product; the chat model's (themes, colours, style) only if they can't put the product in the wrong automated collection (step 0) |
| Variants, options, prices | Copied from the model product |
| SKUs | Each variant's from the product's SKU, in the shop's format (from the examples) |
| Product type, vendor, category, collections, theme template, shipping, weight, inventory settings, metafields (Google Shopping too) | Copied from the model product |
| Sales channels | The model product's (Online Store, …). A draft stays hidden until set to Active |
| URL handle | From the title (Shopify makes it) |

## How it works
On Save, after the Drive files. Drive is unchanged, and a Shopify failure never undoes it.
1. **Text.** One call to the chat model through `ask()` (HANDOVER §4.8), text only, from what the app already knows: name, kind, a pattern's repeat, the design's description (§6.2) and each room's (§6.1). It may not state facts it wasn't given (sizes, material, delivery). Cached like other AI answers, and shown on Costs.
2. **Draft.** The model product for the kind (mural or pattern) is copied as a draft without its images (`productDuplicate`), then its title, SKUs, text, tags and SEO are set.
3. **Images.** Uploaded from the server straight to Shopify (staged uploads), not linked from Drive, each with its alt text, in slot order.
4. **Channels.** Published to the model product's sales channels: a product made through the API is on none otherwise.
5. **Recorded.** The Shopify product's ID is kept on the product. The product page shows "Draft in Shopify" with a link to it in the Shopify admin.

- **If it fails half-way** (Shopify or the AI down): the product shows it's in Drive and why Shopify failed. **Save again** does only what's missing, and never makes a second draft.
- **Saving again later** (more slots approved): new images are added to the same draft in slot order, each with its alt text. Text and images already there are left alone.
- **Once the product isn't a draft** (made Active or archived in Shopify): the app doesn't touch it. Save still saves to Drive and says the new images weren't added to Shopify. (Default; owner to confirm.)
- **If the draft was deleted in Shopify:** the next Save makes a new one. (Default; owner to confirm.)

## Text model
The owner suggested Gemini Helium. On 18 Dec 2026 it isn't on kie.ai as far as I can find: kie.ai lists Gemini 4 Hydrogen, Neon, Argon and Carbon, and one other reseller lists Helium as "coming soon". At step 2: if kie.ai has Helium, it's tried; if not, the text for three real products is written with Hydrogen (the vision model now) and Argon (kie.ai's flagship) side by side, and the owner picks. A new setting, `AI_COPY_MODEL`, is a list tried in order like `AI_VISION_MODEL`, so moving to Helium later is one line. About 1 cent a product with Hydrogen; the others measured at step 2.

The writing rules: the ListingGen rules from the owner's "Wallpaper Listings v2" Claude project, adapted for Shopify (Etsy's limits don't apply), and the owner's examples. When eRank's listing copy is built ([ERANK_PLAN.md](ERANK_PLAN.md)), the same step can take its keywords.

## Shopify connection
- **A custom app in Shopify's Dev Dashboard.** Since 1 Jan 2026 custom apps can't be made in the store admin. The app gets a 24-hour token from its client ID and secret by itself (client credentials grant) and asks again when it runs out: no sign-in screen, nothing to renew. This only works for a store in the same Shopify organisation as the app, so the store owner creates it from their own login, not a collaborator's.
- **Per workspace**, in Settings › Shopify: store address, client ID, client secret (encrypted with `APP_ENCRYPTION_KEY`, like the Drive token), the two model products' links, and **Check** (shows the shop's name and confirms the access). A workspace with no Shopify connection saves to Drive only, as today. Each new workspace makes its own app in its own Dev Dashboard (the same 15 minutes): Funky's app can't reach another organisation's store, as it should be ([WORKSPACES_PLAN.md](WORKSPACES_PLAN.md)). Built before workspaces, the connection is Funky's single row, like the Drive connection, and workspaces step 1 gives it a `workspace_id` with the rest.
- **A free development store for tests.** The Mac app connects to it, never to the real shop, for the same reason Save isn't pressed on localhost (local Drive is real).
- **Access:** `read_products`, `write_products`, `write_files` (image uploads), `read_publications`, `write_publications` (sales channels). One more later is a new app version and Release: 2 minutes.
- **`api/shopify.py`:** a thin client for the GraphQL Admin API, pinned to one API version (Shopify supports each for a year, so one bump a year), with retries, timeouts and request logging without tokens (CLAUDE.md).

## Your checklist

### 1. Set up in Shopify (about 15 min)
- [ ] Sign in to https://dev.shopify.com with the Funky Designs store owner's login (not a collaborator or staff login).
- [ ] Create an app named `Mockup Generator`.
- [ ] In the app's version, set the Admin API access scopes to `read_products,write_products,write_files,read_publications,write_publications`, then **Release**.
- [ ] Install the app on the Funky Designs store.
- [ ] Create a development store (free) in the Dev Dashboard, and install the app on it too.
- [ ] Send me both stores' `….myshopify.com` addresses.
- [ ] Keep the client ID and secret to yourself for now: you'll paste them into Settings › Shopify once step 1 is built. Not in chat or email.

### 2. Show me what you have (for step 0)
- [ ] Links to 2–3 typical products: at least one mural and one pattern.
- [ ] The same products as CSV: Products → tick them → **Export** → selected products → CSV.
- [ ] Do you use an app for sizes, prices or samples (size calculator, custom size, swatches)? Which one?
- [ ] Are any collections automatic by tag? (Decides whether the chat model may add tags.)
- [ ] Which products should be the models, one mural and one pattern? Or I'll suggest after reading them.
- [ ] The ListingGen rules from "Wallpaper Listings v2" (pasted into a Google Doc, link shared), and anything Shopify-specific: tone, length, what every description must mention.
- [ ] 2–3 descriptions you like (can be the products above).

### 3. Confirm my defaults (or change them)
- [ ] The app copies a model product, and prices stay in Shopify, where you edit them. (Final after step 0.)
- [ ] Once a product is Active or archived in Shopify, the app no longer adds to it.
- [ ] A draft deleted in Shopify: the next Save makes a new one.
- [ ] You check and edit the text on the draft in Shopify; the app has no text editor.
- [ ] Text model: Helium if kie.ai has it; otherwise you pick from three samples.

### 4. Once it's built
- [ ] Settings › Shopify on the live app: paste the client ID and secret and the two model products' links, then **Check**.
- [ ] Save one real product, open the draft in Shopify, and tell me what's wrong or missing.

## My checklist

### Step 0: the fields (½ day, after your part 2)
- [ ] Read your examples and write the field table: each field, where it comes from (model product, the app, the chat model) and an example value. You confirm it.
- [ ] Title and SKU formats from your examples; copy the model product, or set fields from settings if copying doesn't fit (an options app, say).

### Step 1: connection and draft (1½ days)
- [ ] `api/shopify.py`: GraphQL client, token, retries, logging without secrets.
- [ ] Migration: the Shopify connection (like the Drive one); `shopify_json` on the product (product ID, images sent, status), like `drive_json`.
- [ ] Settings › Shopify: store, ID, secret, model products, Check.
- [ ] Save: the Shopify step after Drive; Save again finishes only what's missing; never a second draft.
- [ ] Product page: "Draft in Shopify" with a link, or the error.
- [ ] Tests against a fake Shopify: first Save, Save again after a failure, a later Save with new slots, an Active product left alone, a deleted draft.
- [ ] CLAUDE.md non-negotiable 3 extended to Shopify; HANDOVER §2.2, §4.4–§4.7 and §8 updated.

### Step 2: the text (1 day)
- [ ] The prompt from your rules; a schema with Shopify's limits (SEO title, meta description, alt text); no facts it wasn't given.
- [ ] Helium checked on kie.ai; samples for three products; you pick the model; `AI_COPY_MODEL` in `.env.example`.
- [ ] Tests: the limits, the facts in the prompt, and a failed AI call leaving Drive saved for Save again to finish.

### Step 3: dev store, then live (½ day)
- [ ] The Mac app against the dev store: three products saved, the drafts checked in Shopify.
- [ ] Pushed and live; your first real Save (your part 4); a short report.

About 3½ days in all, after your parts 1 and 2.

## Risks
| Risk | Mitigation |
|---|---|
| Sizes or prices live in an options app, not in Shopify's variants, so copying the product may not bring them | Known at step 0 from your answer; the app sets what it can, and the report says what's left by hand |
| A copied model product brings something of its own (a metafield with its repeat size, say) | The step 0 table lists every field and who fills it; anything design-specific is set for the new product |
| The chat model's tags put a product in the wrong automated collection | Its tags only if your collections allow it (part 2) |
| The text says something wrong | It gets only facts the app knows and is told not to add others; it's a draft, checked before Active |
| kie.ai's chat models fail (as 3.6 Flash did on 11 Dec) | Models tried in order; Drive is saved anyway, and Save again finishes Shopify |
| Shopify retires the pinned API version | One bump a year, noted in HANDOVER |

## Not in this plan
- Publishing to Etsy (still HANDOVER §15).
- Editing the text in the app; eRank keywords ([ERANK_PLAN.md](ERANK_PLAN.md), which can feed the text later).
- Changing a product that's live in Shopify.

## Done when
- Save on a new product puts the files in Drive and a draft in Shopify: images in slot order with alt texts, description, SEO, tags, variants and prices, on the shop's sales channels, hidden until set to Active.
- A failure leaves Drive saved, says why, and Save again finishes it without a second draft.
- The app never deletes or overwrites anything in Shopify.

## References
- Dev Dashboard apps: https://shopify.dev/docs/apps/build/dev-dashboard/create-apps-using-dev-dashboard
- Access tokens (client credentials grant, 24 hours): https://shopify.dev/docs/apps/build/authentication-authorization/access-tokens
- Single-store custom apps since 1 Jan 2026 (community): https://community.shopify.dev/t/is-it-still-possible-to-create-a-custom-app-for-a-single-store-admin-storefront-access-without-partner-dashboard-cli/28387
- `productDuplicate`: https://shopify.dev/docs/api/admin-graphql/latest/mutations/productDuplicate
- `stagedUploadsCreate`: https://shopify.dev/docs/api/admin-graphql/latest/mutations/stageduploadscreate
- Products made through the API are on no sales channel until published (community): https://community.shopify.dev/t/graphql-api-productcreate-does-not-publish-product-to-channel/11052
