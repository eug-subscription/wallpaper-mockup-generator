# Phase 3 report: Choosing the 10

**9 Dec 2026. Result: built, and run on 5 test designs on the Mac. Waiting for your Keep/Swap marks.** For each design, the app now picks up to 10 approved rooms from the design's own folder, in listing order, with a one-line reason per pick. Nothing is live yet: it's committed on the Mac, not pushed.

## Numbers

| Design | Folder (approved rooms) | Slots filled | Gaps (next best, or empty) |
|---|---|---|---|
| EM321 tropical leaves mural | For murals (16) | 10 (9 rooms + a close-up) | 1: slot 4 |
| EM324 alcohol-ink mural | For murals (16) | 10 (9 rooms + a close-up) | 4: slots 4, 8–10 |
| Product497 horse and rider mural | For murals (16) | 10 (9 rooms + a close-up) | 2: slots 4, 10 |
| EM319 botanical pattern | For patterns (6) | 5 | slot 6 is the only real fit; 5 slots empty |
| EM323 kids' dogs pattern | For patterns (6) | 6 | slots 3 and 6 are real fits; 4 slots empty |

| What | Result |
|---|---|
| Spent on AI calls | About $0.05, under the $0.10 you approved: 22 room descriptions, 5 design descriptions, and 11 to 14 rating calls while I fixed two clean-up bugs. Estimated from token counts; kie.ai doesn't report chat costs per call |
| Per product, from now on | 2 calls (describe the design, rate the rooms), well under 1 cent |
| Per new mockup | 1 extra call at preparation (the room description), about $0.001 |
| Tests, lint | 110 tests pass (11 new); ruff and ESLint clean |

**The library-gaps report** (`GET /library/gaps`):
- **For murals** is short of **detail shots: 0** (a set needs 2). It has 8 wide rooms, but **only one room each with a person (195), a pet (26) and a candid look (38)**, so those three appear in every mural listing.
- **For patterns:** 6 rooms, so a set of 10 can't be filled. It has 1 wide room, 1 detail shot and 0 with a person. Phase 5 prepares the other 70 patterns.

## How to see it
- **The sheet:** http://127.0.0.1:8767/contact-sheet.html is serving now on the Mac. Each design shows its 10 picks in listing order: slot, room, reason, and a **gap** chip where no approved room fits that slot. Mark each pick **Keep** or **Swap**, with a note on what you'd rather have. Marks save to `scripts/out/choose/marks.json`.
- To serve it again later: `uv run python -m scripts.review choose 8767`. To pick and render again (free from cache, about 10 minutes): `make choose-review`, which needs `make dev`.
- The renders on the sheet are at preview size (1600 px), because your Mac was short of memory. A 4K render took 90 s against about 3 s on the server. Placement and scale are the same as at full size.

## What was built
- **A room description per mockup,** taken from its plate (the room as the listing shows it, old wallpaper removed). It gives room type, styles, themes, colours, light, wide/medium/detail, people, pets and candid. It's made once and kept, and new preparations make it automatically. The descriptions stored in Phase 2 described the old wallpaper, so I didn't use them.
- **The design description,** from a copy at most 1024 px on the long side; the API refuses anything larger. The full design never reaches the AI.
- **Rating:** one text-only call rates every room in the folder 0–1 against the design, with a reason and whether the room is themed to it. Code adds colour match and light match (weights 0.7, 0.2 and 0.1).
- **Slot filling** (HANDOVER §6.3) follows the order wide, wide (another room type), 2 detail, person, pet, candid, then 3 themed.
  - At most 3 rooms of one type, and no room twice.
  - Kids' rooms only for designs for kids or for anyone.
  - Slot 1 prefers landscape photos, since Etsy crops it to 4:3.
  - A room that's the only one with a person, a pet or a candid look is kept for that slot.
  - With no detail shot left, slot 3 is a close-up crop of slot 1's wall.
- **API:** `POST /choose` (design copy and kind, returns the picks) and `GET /library/gaps`. Phase 4's New product flow will call the same code.
- **Clean-up of the model's answers:** it ignores the lists of allowed words at times ("dining_room", "medium_shot") and garbles colour lists ("#082c35乱18858a乱43ccbf"), so code maps its words. The first run lost most colours this way. It's fixed and covered by tests.

## What I need from you
1. **Mark the sheet** (link above). The phase is done when you keep at least 8 of 10 picks on the mural designs. Pattern listings can't reach 10 rooms until Phase 5, so judge those on the rooms they do get.
2. **Two slot-plan questions.** Your marks may answer them:
   - **Person, pet and candid slots:** in "For murals" there's one room each (195, 26, 38), so every mural listing gets the same three, even where the AI rates them a poor match ("Cosy Scandi living room with pets does not suit luxury abstract art."). Keep them always, or fill them only when the room suits the design and otherwise use the next best room?
   - **Close-ups:** neither folder has real detail shots of the murals, so slot 3 is a crop of the middle of slot 1's wall (wallpaper only). Is that what you want, or should the crop include some furniture at the edge?
3. **OK to push** when you're happy. The deploy adds the picker and the gaps report to the server, and preparation starts describing rooms. Nothing changes for your 22 approved mockups.
4. **OK to copy the 22 room descriptions to the server** (two small files per mockup, free). Otherwise the server describes them itself on first use, for about $0.02.

## Round 1 of your review (9 Dec 2026)
**You kept 36 of 41 picks.** On the murals that was 9, 9 and 7 of 10, so two of the three designs pass the 8-of-10 bar. You kept every room the two pattern designs got.

| Design | Kept | Swapped, with your note |
|---|---|---|
| EM321 tropical leaves | 9 of 10 | 3, the close-up: "i can see only design. no mockup" |
| EM324 alcohol ink | 9 of 10 | 3, the close-up: "doesn't look good with only two lamps" |
| Product497 horse and rider | 7 of 10 | 3, the close-up, and 4 (#348): "head cut of"; 5 (#195): "mural image is rotated unnaturally and horse head cut of" |
| EM319 botanical pattern | 5 of 5 | none |
| EM323 kids' dogs pattern | 6 of 6 | none |

**Changes after round 1:**
- **Close-ups include some furniture** (your answer): a crop is mostly wallpaper with some of the room at its lower edge, such as the headboard and pillows, the sofa, the wainscoting, or the skirting and floor.
- **Person, pet and candid slots only when the room suits the design** (your answer): the model must rate it at least 0.6 of 1; otherwise the slot gets the next best room. The rating prompt now says people and pets are welcome, because the model had marked rooms down just for having them.
- **Murals with a main subject skip narrow walls:**
  - **The cause:** the rider's head was cut on the two walls that show least of a wide mural, 348 (44% of the artwork) and 195 (33%). Every room you kept shows at least 68%.
  - **The rule:** the design description now says whether a mural has a main subject (a person, an animal, a building). Such a mural skips walls showing less than 60% of it, and gets no close-up crop.
  - **Unchanged:** abstract and all-over murals, whose crops you kept.
- **A bug fix:** the AI's rating had overwritten the combined score, so the colour and light match never counted. Some picks move because of it.
- Your round-1 marks are saved in `scripts/out/choose/marks-round1.json`, and the round-1 picks in `results-round1.json`.

## Decisions I took (recorded in HANDOVER §2.2 and §6)
- I used new room descriptions from the plate rather than the Phase 2 ones (above).
- `rate` in the AI provider became a general text-only `ask` call; the rating prompt lives with the picking code.
- Gaps are reported per folder. Gaps per product are recorded once products exist (Phase 4).
- I didn't build gap-filling AI rooms (optional in the plan). The gaps report shows where they'd help: murals need detail shots, patterns need almost everything, but Phase 5's 164 photos come first.

## Risks
- **The test is narrow.** With 16 mural rooms, the three mural listings share 5 of their 9 rooms (268, 175, 195, 26, 38). Phase 5 repeats the test on the full library.
- **The weights and the 0.15 same-room-type penalty are starting values,** untested against your judgement until you mark the sheet.
- **The model's descriptions vary.** For example, it now calls 71 (gingham bedding, teddy bear) a kids' room, so adult designs don't get it. Your swap notes will show where it's wrong; the fix is the prompt, or a per-mockup override.
- **Only one detail shot is in the library** (in "For patterns"). Until Phase 5, slot 3 is a crop and slot 4 is the next best room.

## Next phase: Phase 4, the app and review flow (3–4 days, HANDOVER §10)
Google sign-in with the allowlist and two roles; New product (upload the design, kind, size, SKU) → picks → 10 renders → review grid (approve or reject, swap with the next 5 for the slot, move the mural, pattern scale, crops) → Save to Drive in Etsy and Shopify sizes, with the Drive connection (OAuth `drive.file` and Picker). Done when a product goes from upload to Save without leaving the app and the files appear correctly in Drive.
