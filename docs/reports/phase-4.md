# Phase 4 report: the app and review flow

**9 Dec 2026. Result: done.** Your first real product on the live app went from upload to Save without leaving the app, and the files are in Drive: one folder `TESY-1 – Tropical_leaves` in "Auto-Generated Designs + Mockups", with 10 Etsy files (3000 × 2250 and 2250 × 3000) and 10 Shopify files (2048 × 2048), checked in Drive itself. Every review action works in the browser. Google sign-in is out of this phase, as you asked; the app stays behind its password. Live since 9 Dec 2026 (446a73b; the Connect Drive fix 0c58ecf).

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
| **Your first live product** (TESY-1, tropical leaves mural, 2500 × 1212 px) | Upload to review in **56 s**: picks in 40 s (2 AI calls, under 1 cent), the 10 renders 16 s later. You approved all 10 |
| **Save to Drive, live** | **1 min 32 s** for 10 images: about 45 s to render the 20 export files, about 47 s to upload them (about 2 s a file). 3 folders and 20 files created, every Drive call answered 200 |
| Etsy file size on the live product | 6 of 10 over 1 MB (largest 1.22 MB) even at quality 80, the lowest the app goes; Shopify files up to 1.17 MB |
| Gaps on the live product | 5 of 10 slots (close-up, person, three themed rooms): the library has no room that suits this design well enough for them |
| Tests, lint | 132 tests pass (16 new); ruff, ESLint and the TypeScript check are clean |

## How to see it
- `make dev`, then http://localhost:3000. It opens on **New product**; the top bar has Products, Library and Settings.
- **The two test products:** http://localhost:3000/products/1 (EM321, tropical leaves mural) and http://localhost:3000/products/2 (EM319, botanical pattern). On product 1, I moved slot 2's mural 6 in to the right, swapped slot 4 to room #194, moved slot 2's Shopify crop and approved all 10.
- **The live product:** https://mockup-generator-u48865.vm.elestio.app/products/1, with a link to its Drive folder. Products lists every product.

## What was built
- **New product:** drop the design (kept exactly as uploaded, up to 200 MB). Choose pattern or mural; for a pattern, the repeat width in inches with cm alongside (a mural covers each wall). Add SKU and name; the resolution warning shows before you submit.
- **Progress:** "Picking rooms" while the design is described and the 10 are picked, then each slot shows a spinner until its render arrives.
- **Review grid,** in listing order, with slot, room, reason and a **gap** chip:
  - **Gap:** the library had no room that suits the design well enough for this slot (rated under 0.6 of 1), so it took the next best; the reason says what's off. Settings lists the gaps across products.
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
3. ~~Connect Drive and pick the folder~~, ~~one real product through to Save~~: done 9 Dec 2026.
4. ~~Your first feedback: the square Shopify crop cut the cat in slot 6~~: fixed and live 9 Dec 2026. Default crops now keep people and pets whole. The app finds them once per room with SAM 3: 3 of the 22 approved rooms have any (#26 the cat, #202 a dog, #195 a person), $0.005 each, found the next time a product is picked. TESY-1 stays as saved (the app never overwrites in Drive); you can drag any crop in review before Save.
5. ~~HeroUI Pro~~: added 9 Dec 2026 (your CI/CD token in `.env` and on Elestio, the same value in both). The web build downloads Pro with it as a build secret; the token isn't in the built image (checked). Pro is installed and its styles load; no page uses a Pro component yet, and the app looks the same.
6. **Feedback** from a few more real products: what's missing or slow. Use real print files: TESY-1 is 13 px per inch, so its renders are soft (40+ is needed).
7. **Etsy file size:** 1 MB is Etsy's recommended size. If Etsy refuses or warns about the 1.0–1.2 MB files, tell me and I'll let the quality go lower.
8. **Your go-ahead for Phase 5.** It includes about $24 of AI calls to prepare the rest of the library, which I'll ask about separately before spending.

## Risks
- **Many gaps until the library grows:** 5 of 10 on the live product. Phase 5 prepares the other 164 photos, which should fill most of them.
- **Elestio's proxy refuses Next.js server-action form posts** (a security rule it adds). The app's actions don't use them, and the upload is a plain form post, but future form-based actions must avoid them.
- **No sign-in:** anyone with the password can do everything, and the audit log records your admin email for every action.
- **Patterns can't swap yet:** "For patterns" has only 6 approved rooms, all used in every set. Phase 5's library fixes this.
- **The test designs are low resolution** (EM321: 17 px per inch, so the warning shows). Real print files should be well above 40.

## Build gate (added 9 Dec 2026, your choice)
Elestio stops the whole app on each deploy, so a failed build could have left it down. Now every push to `main` runs the tests and builds the images on GitHub first (`.github/workflows/gate.yml`); only when they pass does the `production` branch move, and Elestio deploys `production`. A failed build shows as a red run under the repo's **Actions** tab, and the live app keeps the last good version. Your part: `HEROUI_AUTH_TOKEN` as a GitHub Actions secret, and Elestio's pipeline switched from `main` to `production`.

## Next: Phase 5, launch (HANDOVER §10), after your go-ahead
- **Prepare the rest of the library:** 164 photos (94 for murals, 70 for patterns), about $24, 2 at a time on the server; turn automatic preparation on; repeat the Phase 3 picking test on the full library. You go through the new mockups once, and look again at 19, 35 and 243.
- **Production:** error alerts, a tested database-backup restore, and cleanup of old renders and exports 30 days after Save (templates kept).
- **`docs/OPS_GUIDE.md`:** a one-page guide for ops, replacing the ClickUp doc, plus a 30-minute walkthrough script.
- **Your setup C:** custom domain, Google sign-in and the users. Then you run 10 real products through both the app and the old process and compare.
- **Done when:** the team stops using the ChatGPT process.
