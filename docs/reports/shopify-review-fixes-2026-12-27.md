# Shopify drafts: the plan's review, and five fixes (27 Dec 2026)

A review of [SHOPIFY_PLAN.md](../SHOPIFY_PLAN.md) against the code. Every point it tested was run again on the app's own code, with Drive and Shopify faked, and all of them happened as described. The owner approved the fixes the same day. Pushed the same day, at his word.

## What was fixed

| Problem | Now |
|---|---|
| **A draft deleted in Shopify couldn't be made again** when every image was saved: Save was refused with "approve another image first" | The product page asks Shopify whether the draft is still there, as it opens and when you come back to its tab. If it was deleted, it says so and offers **Make it again**: the same text, every saved image, nothing new in Drive |
| **The 30-day clean-up stranded unfinished drafts:** it deleted the images Save needed to finish them | Such a product is kept, with one message under the bell. It's cleared once its draft is finished, or can't be (Shopify disconnected, or the product no longer a draft) |
| **Text that failed its checks twice went on the draft without a word** | The product page lists what's still wrong, such as "Title: 28 characters, it must have 35 to 60", until the product is Active. Only what's really on the draft: a tag that was dropped or a text that was cut to fit isn't listed |
| **A model product's materials, sizes or delivery text could vanish from drafts,** if someone edited it into ordinary paragraphs, which each draft replaces | Save makes no draft and says why. It also catches the first block alone being lost, which the review missed. **Check** shows which paragraphs are replaced, and accepts a change made on purpose |
| **Costs counted 10 saved images as 11:** the measuring guides and the design on its own were counted too | Only images count, for past Saves as well. The cost per image goes up a little, as it was too low |

## What wasn't, and why
- **Images Shopify fails to process:** Shopify's docs say to wait until a file is ready, and the app doesn't. No case is known, and waiting makes Save slower, so it goes with the faster Save ([improvements, Step 2](shopify-improvements-2026-12-19.md)).
- **Another shop's drafts would carry Funky's claims:** nothing to fix while Funky is the only shop. It's in [WORKSPACES_PLAN.md](../WORKSPACES_PLAN.md) now, step 2: each shop sets its own, and none are made until it does.
- **Another shop's name on 42 live products' materials guide** (read on 19 Dec 2026): still the owner's decision (SHOPIFY_PLAN.md, "Before step 2").

The review's outdated lines in the plan, and a wrong comment in the code about sales channels, are corrected.

## Decisions I made
- **The app only asks about finished drafts,** and only reads. With Shopify not answering, the page stays as it was.
- **A deleted draft doesn't hold up the clean-up:** it may have been deleted on purpose.
- **When Save stops over a model's text:** only if there's no fixed text left, or it now starts further down behind more ordinary paragraphs. Rewording it, or taking a block out, doesn't stop anything.
- **Past Saves on Costs** recorded only how many files they uploaded, so a product's first Save leaves out its two guides. If that first Save had failed half-way and was pressed again, its count can be one too low.

## Tests
- All 411 pass, 18 of them new, and lint and the type check are clean.
- The new screens were checked in a browser, on a computer's and a phone's width, with a throwaway app: a draft deleted in Shopify was noticed on coming back to the tab, and **Make it again** made one new draft. Nothing reached the real Drive or Shopify.

## After it goes live
Press **Check** once in Settings › Shopify, to see which paragraphs of each model are replaced and where the kept text starts. Nothing else to do: no database change, and no new settings.
