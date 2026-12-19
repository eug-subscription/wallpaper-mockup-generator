# Shopify drafts, step 3: dev store, then live (19 Dec 2026)

## Result
**The dev-store run passed, and the Shopify step is on the live app since 19 Dec 2026 (61a8b58). Your first real Save made a complete draft in the live shop the same day.** Plan: [SHOPIFY_PLAN.md](../SHOPIFY_PLAN.md).

- **The app's real Save ran, with only Drive faked,** so the exports, guides, text and draft were tested together and nothing reached your Drive.
- **Read back from Shopify, all three are right:** draft, SKU on every variant, the model's variants and prices, 999 in stock, sales channels, image order, an alt text on every image but the materials guide (its file has none yet), fixed text blocks, and a URL without the SKU.
- **Shopify failing partway:** I cut it off at the third image. The files stayed saved, the product said why, and Save again finished the same draft in 14 s.
- **One flaw found:** 4 of the 24 room alt texts name something that isn't in the picture. See "Your decision".

## The first real draft (19 Dec 2026)
[Abstract Alcohol Ink Mural Wallpaper in Teal and Gold](https://admin.shopify.com/store/myfunkydesigns/products/16146539905364), LW555, read back from the live shop:
- **Right:** draft, 68 variants and prices as EV181's, SKU on all, 999 in stock, 7 channels, 13 images in order, the fixed blocks, all the category fields, every text inside its limits, 15 automatic collections and no manual one.
- **Wrong:** 2 of the 10 room alt texts name what the crop cut out (potted plants, an armchair), and neither mentions the dog in the picture. With the dev store's, that's 6 of 34.
- **Doubtful:** the tag Mid-century (the only other active product with it is the Bauhaus model), and "a luminous finish" in the description, which could be read as the material's finish.

## Numbers
| Product | Save | Time | Text |
|---|---|---|---|
| [Tropical leaves](https://admin.shopify.com/store/myfunkydesigns-dev/products/9255296336062), mural | 10 rooms | 4 min 9 s | 3.4 cents |
| [Cute dogs](https://admin.shopify.com/store/myfunkydesigns-dev/products/9255297876158), children's pattern | 6 rooms, cut off, then Save again | 4 min 43 s, then 14 s | 0.5 cents |
| ["balck sand"](https://admin.shopify.com/store/myfunkydesigns-dev/products/9255292600510), rotated mural | 4 rooms, then 4 more | 2 min 6 s, then 44 s | 0.8 cents |

- All three ran at the same time. Most of it is waiting for the chat model, which timed out once on the dogs and answered on the second try. Shopify's part took 20 to 30 s for a new draft.
- "balck sand" became "Abstract Mountain Mural Wallpaper in Blue and Black": the typo in the working name didn't get through.
- 337 Python tests pass. Type check and lint are clean.

## Your decision: alt texts that match the picture
The chat model writes them from the description of the whole room photo, but Shopify's square crop cuts things out: a dog on the floor, a rug, a desk and armchair, a dresser. A fifth text names a teddy bear that only just shows.

**I recommend letting the chat model see the finished room pictures,** small, all in one image of at most 1024 px. I'd expect about a cent and up to a minute more per Save. It needs your OK, because the rules only let it see the design itself, and these pictures show the design on the wall. Until then, check the alt texts on each draft.

**The design's own picture is never cropped** (you asked, 19 Dec 2026). It's the whole uploaded file, only resized to 2048 px on the long side: checked on all three drafts against the files. The crop above is of the room photos.

## What I need from you
1. ~~EV181's Category metafields.~~ Done, 19 Dec 2026: Polyester and Requires paste are in the shop, and every draft now gets them. Removal type stays Removable (your call, the same day). **Add Removable to EV164 too,** so pattern drafts have it.
2. **The materials guide's alt text** (Content › Files, `FunkyDesignsmaterials.jpg`, the one from 5 Nov 2026), still empty: `Wallpaper material guide: peel and stick polyester, peel and stick vinyl, pre-pasted paper and traditional paper`
3. ~~"This is a custom product" in Google & YouTube.~~ Dropped, 19 Dec 2026: Shopify's help pages no longer mention it, and none of your 556 products has it.
4. **On the live app, Settings › Shopify.** These values passed the app's Check on the live shop from this Mac:
   - Store: `ae2fac.myshopify.com`
   - Client ID and secret: the two in `secrets/shopify.env`
   - Mural model product: `https://admin.shopify.com/store/ae2fac/products/16137690874196`
   - Pattern model product: `https://admin.shopify.com/store/ae2fac/products/16010200416596`
   - Materials guide: `FunkyDesignsmaterials.jpg`
5. **Save one new product,** open its draft in Shopify, and tell me what's wrong or missing. It has to be new: a product already in Drive never gets a draft.

## Risks
- **Colour, theme and tags are only lightly tested.** The dev store has 2 colours and 2 themes; the live shop has 24 and 31. Your first real draft is the first full test, so look at those fields closely.
- **Save takes 2 to 5 minutes** with Shopify connected. The live server runs two jobs at a time, so two Saves together hold up other products' images until one finishes.
- **Every Save now also adds `00-design.webp` to Drive,** even before Shopify is connected.

## Clean-up
- The three local products are back exactly as they were (compared with a copy taken before the run), and the test's files and log entries are gone.
- The three drafts are still on the dev store, for you to look at. Delete them whenever you like.
