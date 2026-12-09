# Phase 4 report: the app and review flow

**9 Dec 2026. Result: built and tested locally; not done yet.** A product goes from upload to picks, renders, review and Save. Every review action works in the browser. Save is tested against a stand-in for Drive. **One step is left:** a real Save to your Drive, which needs your Google setup (below). Google sign-in is out of this phase, as you asked; the app stays behind its password. **Live since 9 Dec 2026** (446a73b, with your OK): the database change ran and the library is unchanged (22 approved).

## Numbers

| What | Result |
|---|---|
| Two test products on the local app, from the Phase 3 test designs | **Same picks as your round 2** (EM321 mural: 10 slots; EM319 pattern: 6). All 16 renders pass QA (design fidelity 0.991–0.997) |
| Preview render (1600 px, Docker on your Mac) | About 1.5 s per slot, 10 slots in about 10 s with 2 workers |
| Export render (3000 × 2250 from the 4K plate) | About 1 s each, so 10 images (20 files) in about 20 s before upload |
| Export file size, mural, 20 files at quality 88 | Median 1.0 MB, largest 1.8 MB: half over Etsy's 1 MB guideline. Etsy files now step down to quality 80 at most to fit 1 MB; Shopify stays at 88 |
| Resolution warning, calibrated on the 22 approved rooms | Below 40 px per inch, renders look soft (the nearest wall needs up to 38.5 at export size); below 90, close-ups are a little soft |
| AI spend | **2 calls, under 1 cent** of the $0.10 you approved. The first two test products replayed the Phase 3 answers from the cache, for free |
| A real product, locally, through the browser (EM323 kids' dogs pattern) | Upload 0.3 s; picks 26 s (2 AI calls); in review after 32 s. The same 6 rooms as your round 2, with the same lead room (#71); slots 2 and 5 swapped places (the AI's fresh description differs slightly). All 6 pass QA |
| Tests, lint | 129 tests pass (13 new); ruff, ESLint and the TypeScript check are clean |

## How to see it
- `make dev`, then http://localhost:3000. It opens on **New product**; the top bar has Products, Library and Settings.
- **The two test products:** http://localhost:3000/products/1 (EM321, tropical leaves mural) and http://localhost:3000/products/2 (EM319, botanical pattern). On product 1, I moved slot 2's mural 6 in to the right, swapped slot 4 to room #194, moved slot 2's Shopify crop and approved all 10.
- **Don't press "Pick rooms and render" on New product yet:** a new design means 2 fresh AI calls, well under 1 cent (see "What I need from you").

## What was built
- **New product:** drop the design (kept exactly as uploaded, up to 200 MB). Choose pattern or mural; for a pattern, the repeat width in inches with cm alongside (a mural covers each wall). Add SKU and name; the resolution warning shows before you submit.
- **Progress:** "Picking rooms" while the design is described and the 10 are picked, then each slot shows a spinner until its render arrives.
- **Review grid,** in listing order, with slot, room, reason and a **gap** chip:
  - **Approve or Reject.** Only a render that passed QA can be approved; a QA failure says why.
  - **Swap:** the next 5 rooms for the slot, with photos. The old room becomes a choice to swap back to.
  - **Move** (murals): arrows in steps of 1, 6 or 24 in. The mural always covers the wall, so it slides only as far as its spare artwork allows.
  - **Scale** (patterns): the exact repeat in inches, or ±10%.
  - **Crops:** Etsy and Shopify side by side; drag a box to move it. Etsy's shape is 4:3, 3:4 or square, except the listing's first photo, which is always 4:3.
  - **Full size:** the image at the room photo's own resolution.
  - **Approve all** and **Save N to Drive.**
- **The close-up slot** is rendered at its own resolution, not cropped from a preview, so it's sharper than on the Phase 3 sheet (same framing).
- **Save:** each approved image is rendered again at Etsy and Shopify size, from the design file. Files are numbered in listing order (`01-living-room-wide.jpg`) in `<SKU> – <name>/Etsy/` and `/Shopify/`. The app only ever creates new files. A failed Save can be retried and skips what's already uploaded. A saved product is locked.
- **Products** (history) with a link to each Drive folder. **Settings:** Connect Drive, pick the output folder (Google Picker), the defaults, and the library-gaps report.
- **Audit log:** who did what and when, for products, slots, mockups and Drive.

## Decisions I took (recorded in HANDOVER §2.2)
- Designs and products are one table; murals take no size (they always cover the wall, your decision of 8 Dec).
- A mural's placement is fixed on its first render, so every crop and export matches what you reviewed.
- Any re-render (swap, move, scale) sets that slot back to pending.
- The listing's first photo is the first slot that isn't rejected; if you reject slot 1, slot 2 becomes the 4:3 one.
- Etsy JPEGs step down from quality 88 to at most 80 to stay under 1 MB.

## What I need from you
1. ~~**Google setup**~~ (HANDOVER §11, step 12): done 9 Dec 2026, locally and on Elestio, the same values in both (checked by hash, not printed). On the way: the app had to be published (Branding needs the shop's home page and privacy policy first), and Google's consent screen shows Drive as a checkbox to tick. The check also found a bug, now fixed: Connect Drive was answered once at build time, when the Google values were empty, so it always said "not configured"; it now reads them on each request.
2. ~~OK to push~~, ~~OK to check the server's upload limit~~, ~~OK to spend up to $0.10~~: all given 9 Dec 2026. Pushed and live; Elestio's proxy allows uploads up to 5 GB (`client_max_body_size 5120M`), so large designs are fine; nothing changed on the server.
3. ~~Connect Drive and pick the folder~~: done 9 Dec 2026 on the live app, as the Funky Design account; the folder passes the app's check that it can add files. **Now: run one real product on the live app through to Save.**

## Risks
- **Saving to your Drive isn't proven yet** (the picked folder passes the app's check; the first upload proves it). Google's `drive.file` access should let the app add files to the folder you pick in Picker, and the app checks this when you pick. The fallback is a folder the app creates itself (HANDOVER §9).
- **Elestio's proxy refuses Next.js server-action form posts** (a security rule it adds). The app's actions don't use them, and the upload is a plain form post, but future form-based actions must avoid them.
- **No sign-in:** anyone with the password can do everything, and the audit log records your admin email for every action.
- **Patterns can't swap yet:** "For patterns" has only 6 approved rooms, all used in every set. Phase 5's library fixes this.
- **The test designs are low resolution** (EM321: 17 px per inch, so the warning shows). Real print files should be well above 40.

## Next
After items 1 and 3: one real product from upload to Save on the server, checked in Drive. Then you run real products and send feedback, and I write the final Phase 4 report.
