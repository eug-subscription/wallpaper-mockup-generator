# PLAN.md: start here

This repo builds the **Mockup Generator** for the Funky Designs wallpaper shop: upload a design, AI picks 10 matching room mockups, code places the design on each wall pixel-exact and at true scale, the user reviews in the app, and approved images are saved to Google Drive as Etsy and Shopify versions.

## Read in this order
1. `CLAUDE.md`: working rules and non-negotiables.
2. `docs/HANDOVER.md`: the full plan and the source of truth (context, decisions, architecture, data model, phases, owner setup, risks, open items).
3. `docs/RENDER_ENGINE.md`: before touching `engine/`.
4. `docs/MANUAL_PROCESS.md`: the current ChatGPT process and what each of its rules requires of the app.
5. `reference/`: the working demo script and its input and output images (first golden test).

## The plan in one screen
- **Never** let generative AI touch design pixels. Code warps, tiles, crops and lights the design. AI only picks mockups and prepares room photos.
- **Nothing reaches Drive until the user clicks Save.** The service account only reads; saving uses a one-off OAuth connection as the Funky Design account (`drive.file` + Google Picker).
- **Stack:** Next.js + HeroUI (web), Python FastAPI + OpenCV (API and engine), RQ + Redis (jobs), PostgreSQL. Hosted on one Elestio VM deployed from GitHub. SAM 3 via fal.ai for wall masks; kie.ai for vision (Gemini Flash) and room-photo edits (Nano Banana).
- **Exports:** Etsy in mixed shapes (4:3 3000 × 2250, 3:4 2250 × 3000 or square 2250 × 2250; the first photo always 4:3) and Shopify 2048 × 2048, sRGB JPG. Room photos are upscaled to 4K once. Sizes in inches; pattern repeat defaults to 28 in; ceiling defaults to 8 ft.
- **Set of 10, in listing order:** 2 wide, 2 detail, 1 with a person, 1 with a pet, 1 candid, 3 rooms themed to the design.
- **Library states:** Ready / Needs a fix / Excluded. Only Ready mockups are selectable.

## Phases (stop for the owner's go-ahead after each)
| Phase | What | Done when |
|---|---|---|
| 0 | Scaffold: repo, Docker, demo ported into `engine/` with a golden test, Drive reader, library shape check | `make dev`, `make test` and `make list-mockups` all work |
| 1 | Engine on the real test set: SAM 3, angled walls, clean plates, upscaling, tiling, confidence, QA, contact sheet | ≥ 80% right with no manual fixes; every failure flagged |
| 2 | Library: database, Drive sync, admin page, fixer, first Elestio deploy | Every mockup is Ready or Excluded; app runs on Elestio |
| 3 | Choosing the 10: descriptors, slots, scoring, gaps report | Owner keeps ≥ 8 of 10 |
| 4 | App: sign-in, upload, review grid, exports, Drive connection, Save | A product works end to end |
| 5 | Launch: domain, alerts, backup restore test, ops guide | Team stops using the ChatGPT process |

Details for every phase are in `docs/HANDOVER.md` §10. Open questions for the owner are in §14.

## First instruction
"Read CLAUDE.md and docs/HANDOVER.md, then do Phase 0."

Progress is tracked on the plan page (owner-only): https://claude.ai/artifact/BoTwmsD14pQZg4ZGsKJCXD
