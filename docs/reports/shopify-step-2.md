# Shopify drafts, step 2: the text (19 Dec 2026)

## Result
**Step 2 is built and works on the dev store. Nothing is pushed. You picked Hydrogen to write the text.** Plan: [SHOPIFY_PLAN.md](../SHOPIFY_PLAN.md).

- **Save now writes the whole listing** by the [approved rules](shopify-listing-rules-2026-12-19.md): title, SEO title, meta description, short description, subtitle, the four paragraphs, colors, themes, tags and an alt text per image. The model sees the design (at most 1024 px).
- **Code checks every answer:** lengths, banned words, US spelling, Mural or Wallpaper in the title, bold phrases, picks only from the shop's lists, and that no other product has the same title or SEO text. If a check fails, the model is asked once more. What still fails is cut or dropped, and the draft is made anyway.
- **Code writes the rest:** the URL, the meta description's ending, the measuring guide's alt text, and the room, office and color tags.
- **The same on every draft,** whatever the model product has (your call, 19 Dec 2026): methods Peel & stick, Pre-pasted, Vinyl, Traditional and Requires paste; materials Polyester, Vinyl and Paper; Responsibly sourced. The app can only use values your shop already has.
- **No SKU in the URL** (your call, 19 Dec 2026): `blue-gold-floral-mosaic-wallpaper`.
- **A later Save** writes alt texts for its new rooms only. The rest of the text stays as it is.
- **If the AI is down,** the files are in Drive all the same, and Save again finishes the draft.

## The model
The three [samples](shopify-step-2-samples.md) are side by side. All three models passed the checks and read much the same, so cost and reliability decide.

| On 19 Dec 2026 | Cost of one text | Time | Answered |
|---|---|---|---|
| **Hydrogen** | 0.6 to 2.6 cents | 1 to 2½ min | 10 of 10 |
| Carbon | 1.1 to 1.3 cents | ½ to 1 min | 2 of 6 |
| Neon | 1.6 to 10.5 cents | 1 to 2 min | 5 of 6 |
| 3.8 Flash, Argon, 3.6 Flash | | | Never |

- **Hydrogen writes the text** (your pick, 19 Dec 2026). It's the app's default now, so neither your Mac nor the live app needs a setting. Neon is tried only if Hydrogen fails.
- **3.8 Flash** (your suggestion) is still off on kie.ai: "temporarily unavailable" on every try, and "Server exception" on its other address. To use it once it's back, set `AI_COPY_MODEL=gemini-3-8-flash,gemini-4-hydrogen`. Not before: while it's off, every Save would wait for it to fail first.
- **Helium** isn't on kie.ai ("The model is not supported").

## Numbers
- 337 Python tests pass, 66 of them new. Type check and lint are clean.
- Two products went through the whole step on the dev store with real text, at the same time: 1 min 47 s and 3 min 7 s. A later Save with one more room took 1½ to 2 minutes. Nearly all of it is waiting for the model.
- The banned words and spellings were tried on your 60 newest live products: they caught only real breaks ("Peel and Stick", "Etsy", "Premium", "grey").

## After the review (19 Dec 2026)
The [review](shopify-step-2-review-2026-12-19.md) found seven small points, all real. Six are fixed, each with a test:
- **R3, the one that mattered:** a gold design always says its gold is printed. Before, the same said of another texture ("the watercolor texture is part of the printed artwork") counted for the gold too.
- **R1:** "sombrero" stays as it is.
- **R2:** "funky" is allowed as an ordinary word. "Funky Designs" isn't, nor "FunkyDesigns" in one word.
- **R4:** a year in quotes ("1970") isn't taken for inches.
- **R5:** alt texts never end in "…".
- **R7:** the working name gets US spelling when it stands in for a missing title.

Not changed: **R6**, a crash if `save_product` is called with Shopify but no AI. Its only caller always passes both.

## What I need from you
1. ~~Pick the model.~~ Hydrogen, 19 Dec 2026.
2. **Finish the model products in the live shop** (the plan's checklist, "Before step 2"). EV164's description is done. Still open:
   - EV181, Category metafields: add Polyester to Material and Requires paste to the application method, so the app can use them on every draft. Clear Removal type.
   - The materials guide has no alt text.
   - "This is a custom product" in Google & YouTube, on both: not visible through the API, so please check it.
3. ~~Rotate the app's client secret.~~ Done, 19 Dec 2026, and the old ones revoked. The new one works in this Mac's file and in Settings on localhost. The other Mac's `secrets/shopify.env` needs it too.

## Defaults I chose
- **A URL another product already has:** Shopify refuses it, which would have stopped the draft for good. The draft keeps the URL Shopify made from the title instead.
- **A phrase in bold twice, or a fifth one:** made plain by code. Hydrogen did this on all three designs, and each would have cost a second call.
- **The model isn't given a pattern's repeat,** as the rules keep every measurement out of the text.
- **US spelling also covers the model product's fixed blocks** on the draft. They have no British spellings today.

## Risks
- **Small untruths still get through.** One sample says each dog wears a hat or scarf; a couple don't. All three models tagged the ink design Landscapes, which puts it in that collection. Read each draft before making it Active.
- **kie.ai was unreliable today.** With the models in a list, the next is tried when one fails.
- **Save takes 1 to 3 minutes longer** than before step 1.

## How to see it
- The two drafts, with real text: [Magnolia](https://admin.shopify.com/store/myfunkydesigns-dev/products/9255049822398) and [Dogs](https://admin.shopify.com/store/myfunkydesigns-dev/products/9255058047166). They were made before the URL and field changes; [this one](https://admin.shopify.com/store/myfunkydesigns-dev/products/9255123386558) has both. The dev store has only a few colors, themes, methods and materials, so those fields are thin there, and "Beige" in both titles comes from that.
- http://localhost:3000/settings, under System: **Writing the Shopify text**.
- A bare test draft, "Handle Check", is also on the dev store. Delete all four whenever you like.

## Next
Step 3 (½ day), when you say go: three products through the Mac app to the dev store, then push, then your first real Save.
