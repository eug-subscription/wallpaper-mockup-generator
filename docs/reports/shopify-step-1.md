# Shopify drafts, step 1: connection and draft (19 Dec 2026)

## Result
**Step 1 is done: built, and every check passed on the dev store. Nothing is pushed.** Plan: [SHOPIFY_PLAN.md](../SHOPIFY_PLAN.md).

- **Settings › Shopify:** the store, the app's client ID and secret (stored encrypted, never shown again), the two model products, the materials guide, and **Check**.
- **Save**, after Drive, copies the model product for the kind as a draft, replaces the model's own values, and adds the images in your order: first room, the design, materials guide, measuring guide, other rooms.
- **Save again** finishes only what's missing. If Shopify fails, the files are in Drive all the same and the page says what's left.
- **The design on its own** goes to Drive as `Shopify/00-design.webp`.
- **The text is a stand-in until step 2:** a title made from the product's name, and nothing else. The model's paragraphs, SEO, short description, subtitle, colour and theme are cleared.

## Numbers
- 272 Python tests pass, 24 of them new, run against a fake shop. Type check and lint are clean.
- The real step ran 6 times on the dev store. A draft with 3 rooms took 20 s, so Save takes about that much longer, more with 10 rooms.
- No AI calls, no cost.

## What the dev store answered
| Question | Answer |
|---|---|
| Does the URL follow the copy's title? | Yes |
| Category, theme template, type, vendor, prices? | Kept |
| Manual collections? | Kept, so the app takes the draft out of them (it left Bestsellers) |
| Stock? | Kept (999, tracked). The app sets it anyway |
| Sales channels? | Kept. Shopify shows them as unpublished while it's a draft, and the product is live on all of them once Active |
| Uploading, ordering, attaching the materials guide from Files? | All work, with WebP |
| Do SKUs need the inventory access? | Not tested: the app has it anyway |
| Setting colour, theme and application method, and removing the model's? | Both work (checked once the owner had added entries to the dev store). A copy carries the model's, and the app replaces or removes them |
| Two Saves at once? | Shopify copies a model for one draft at a time and refuses the second meanwhile. The app now waits its turn; two real Saves together both finished |

## What I need from you
1. **Replace the app's client secret.** My browser check printed it into this Claude session through a Next.js development log. It isn't in git or in the app's own logs, and that logging is now off. In the Dev Dashboard, open the app's **Settings** and rotate the secret. Then run the command in the plan (Shopify connection) on both Macs, and enter the new secret in Settings › Shopify on localhost:3000. The live app isn't connected yet, so nothing there breaks.
2. ~~Add colour and theme values to the dev store.~~ Done, 19 Dec 2026.
3. ~~Push now, or wait for step 3?~~ Wait (owner, 19 Dec 2026: "do not push anything yet"). Pushing adds `00-design.webp` to every Save on the live app, and Settings › Shopify would be there before the text is ready.

## Defaults I chose
- **Only new products get a draft:** those whose Drive folder is made while Shopify is connected, as with the measuring guides. A product saved earlier may already be in the shop, and would be made twice.
- **A connection is saved only when Check passes.** Models can be given as a link or a SKU, the guide as a link or a file name.
- **A draft made Active before the app finished it** is left as it is, and the page says to check it by hand.

## Reviewed (19 Dec 2026)
A second review found five things, all of them right. Four are fixed:
- **A later Save whose reordering failed** left the new image at the end of the draft and said there was nothing left to save. Save now finishes it.
- **Settings › Shopify's Check row** said the models were fine when one had failed.
- **A colour or theme gone from the shop** since the text was written would have been set to an empty list instead of removed. The same went for tags, which would have been made anew: now dropped.
- **Why Shopify failed** disappeared from the page after any change in review. It now stays until Save finishes the draft.

The fifth, that colour, theme and application method had never been tried on a real store, is now checked. That run also showed two things, both fixed: two Saves at once (above), and that the app set every application method in the shop, so an extra entry such as Other would have gone on every draft. It now sets your four by name.

## Risks
- The app takes everything after the model description's opening paragraphs as the fixed text. If a model's fixed text ever starts with an ordinary paragraph, that paragraph is lost from drafts. Check shows where the fixed text starts, so it's easy to spot.
- If Shopify's answer to an image upload is lost, the next Save looks for the image before adding it again. If someone adds an image by hand in between, one could appear twice on the draft.

## How to see it
- http://localhost:3000/settings, connected to the dev store. A new product saved on localhost now also makes a draft there, never in the real shop.
- A finished draft: https://admin.shopify.com/store/myfunkydesigns-dev/products/9254734463166 (plain coloured test images).
- Nine test drafts are left on the dev store: Test Copy, Control Copy, Step Check, Step Timing, Step Recheck, Clear Check, Colour Check, Both At Once and Raw Copy Check. Delete them whenever you like.
- `uv run python -m scripts.shopify_dev_store` copies the models again if the dev store is ever reset.

## Next
The [listing rules](shopify-listing-rules-2026-12-19.md) are approved (owner, 19 Dec 2026). Next: the owner's fixes to the two model products (the plan's checklist, "Before step 2"), then step 2, the text (1 day), when the owner says go.
