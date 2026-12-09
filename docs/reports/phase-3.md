# Phase 3 report: Choosing the 10

**9 Dec 2026. Result: done. You kept all 42 picks in round 2: 10 of 10 on each of the three mural designs (the bar is 8 of 10), and every room the two pattern designs got.** For each design, the app picks up to 10 approved rooms from the design's own folder, in listing order, with a one-line reason per pick. **Live since 9 Dec 2026** (2be4c8d, with your OK). The 22 approved mockups' room descriptions were copied from the Mac's records, with no AI calls, and match the Mac exactly; the gaps report is the same on both.

## Numbers

| Round | Murals: kept of 10 | Patterns | All |
|---|---|---|---|
| Round 1 | 9, 9, 7 | 5 of 5, 6 of 6 | 36 of 41 |
| **Round 2** | **10, 10, 10** | **6 of 6, 6 of 6** | **42 of 42** |

Round 2's picks, and where no approved room fitted the slot well (`gap`: the next best room instead):

| Design | Folder (approved rooms) | Slots filled | Slots marked gap |
|---|---|---|---|
| EM321 tropical leaves mural | For murals (16) | 10 (9 rooms + a close-up) | 3: slots 4, 6, 10 |
| EM324 alcohol-ink mural | For murals (16) | 10 (9 rooms + a close-up) | 6: slots 4, 6–10 |
| Product497 horse and rider mural | For murals (16; 12 wide enough for it) | 10 rooms, no close-up | 7: slots 3–6, 8–10 |
| EM319 botanical pattern | For patterns (6) | 6 | all but slot 6; slots 7–10 empty |
| EM323 kids' dogs pattern | For patterns (6) | 6 | all; slots 7–10 empty |

| What | Result |
|---|---|
| Spent on AI calls | About $0.08 at most, under the $0.10 you approved: 22 room descriptions, design descriptions and rating calls over two rounds and three fixes. Estimated from token counts; kie.ai doesn't report chat costs per call |
| Per product, from now on | 2 calls (describe the design, rate the rooms), well under 1 cent |
| Per new mockup | 1 extra call at preparation (the room description), about $0.001 |
| Tests, lint | 116 tests pass (17 new); ruff and ESLint clean |

**The library-gaps report** (`GET /library/gaps`):
- **For murals** has 8 wide rooms but **no detail shots** (a set needs 2), and **only one room each with a person (195), a pet (26) and a candid look (38)**. Most "gap" slots above come from this.
- **For patterns:** 6 rooms, so a set of 10 can't be filled. It has 1 wide room, 1 detail shot and 0 with a person. Phase 5 prepares the other 70 patterns.

## How to see it
- **The sheet:** `uv run python -m scripts.review choose 8767`, then http://127.0.0.1:8767/contact-sheet.html. It shows each design's picks in listing order: slot, room, reason, and a **gap** chip where no approved room fits that slot. Your marks are saved in `scripts/out/choose/marks-round1.json` and `marks-round2.json`, with the picks they judged in `results-round1.json` and `results-round2.json`.
- **To pick and render again:** `make choose-review`, which needs `make dev`. It's free from cache and takes about 10 minutes.
- **The renders on the sheet are at preview size (1600 px),** because your Mac was short of memory: a 4K render took 90 s against about 3 s on the server. Placement and scale are the same as at full size.

## What was built
- **A room description per mockup,** taken from its plate (the room as the listing shows it, old wallpaper removed). It gives room type, styles, themes, colours, light, wide/medium/detail, people, pets and candid. It's made once and kept, and new preparations make it automatically. The descriptions stored in Phase 2 described the old wallpaper, so I didn't use them.
- **The design description,** from a copy at most 1024 px on the long side; the API refuses anything larger. The full design never reaches the AI.
- **Rating:** one text-only call rates every room in the folder 0–1 against the design, with a reason and whether the room is themed to it. Code adds colour match and light match (weights 0.7, 0.2 and 0.1).
- **Slot filling** (HANDOVER §6.3) follows the order wide, wide (another room type), 2 detail, person, pet, candid, then 3 themed.
  - At most 3 rooms of one type, and no room twice.
  - Kids' rooms only for designs for kids or for anyone.
  - Slot 1 prefers landscape photos, since Etsy crops it to 4:3.
  - A room fills a slot only when the AI rates it at least 0.6 of 1 for the design; otherwise the slot gets the next best room, marked gap (round 1, below).
  - A room that's the only suitable one with a person, a pet or a candid look is kept for that slot.
  - With no detail shot left, slot 3 is a close-up crop of slot 1's wall, with some furniture or floor at its lower edge.
  - A mural with a main subject (a figure, an animal, a building) skips walls that would show less than 60% of it, and gets no close-up.
- **API:** `POST /choose` (design copy and kind, returns the picks) and `GET /library/gaps`. Phase 4's New product flow will call the same code.
- **Clean-up of the model's answers:** it ignores the lists of allowed words at times ("dining_room", "medium_shot") and garbles colour lists ("#082c35乱18858a乱43ccbf"), so code maps its words. The first run lost most colours this way. It's fixed and covered by tests.

## What I need from you
1. ~~OK to push~~ and ~~OK to copy the room descriptions~~: done, 9 Dec 2026.
2. **The go-ahead for Phase 4** (below). It will need Google sign-in set up (HANDOVER §11, step 12): an OAuth client, a Picker API key and the Drive connection.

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

**Two more fixes before round 2,** both found in a quick pass that picked rooms without rendering:
- **The AI counted the banana-leaf mural as having a main subject,** which would have cost it its close-up and some rooms. The instruction now limits a main subject to figures, animals and buildings, not leaves, flowers, landscapes or abstract art.
- **The 0.6 bar now applies to every slot,** not only person, pet and candid. The patterns folder's only wide room (rated 0.38, "too formal") had become the kids' dog pattern's hero, ahead of a kids' room rated 0.77.

## Round 2 of your review (9 Dec 2026)
**You kept all 42 picks**, with no swaps:
- The new close-ups, with the sofa and sconces under the mural, were kept on both abstract murals.
- The horse and rider mural kept all 10, now without the walls that cut its head.
- The kids' dog pattern kept its new hero, the kids' room #71.

## Decisions I took (recorded in HANDOVER §2.2 and §6)
- I used new room descriptions from the plate rather than the Phase 2 ones (above).
- `rate` in the AI provider became a general text-only `ask` call; the rating prompt lives with the picking code.
- Gaps are reported per folder. Gaps per product are recorded once products exist (Phase 4).
- I didn't build gap-filling AI rooms (optional in the plan). The gaps report shows where they'd help: murals need detail shots, patterns need almost everything, but Phase 5's 164 photos come first.

## Risks
- **The test is narrow.** With 16 mural rooms, the three mural listings share most of their rooms (268, 175, 253, 211 and 283 are in all three). Phase 5 repeats the test on the full library.
- **The weights, the 0.6 bar, the 60% mural share and the 0.15 same-room-type penalty are starting values.** They passed your two rounds on 5 designs and 22 rooms, not yet on the full library.
- **The model's descriptions vary.** For example, it now calls 71 (gingham bedding, teddy bear) a kids' room, so designs for adults only don't get it. If that's wrong, the fix is the prompt, or a per-mockup override.
- **Many slots are "gap"** (up to 7 of 10 on the horse mural): the next best room, which you kept, rather than one that fits the slot. Phase 5's 164 photos should fill most of them.
- **Only one detail shot is in the library** (in "For patterns"). Until Phase 5, slot 3 is a crop and slot 4 is the next best room.

## Next phase: Phase 4, the app and review flow (3–4 days, HANDOVER §10)
Google sign-in with the allowlist and two roles; New product (upload the design, kind, size, SKU) → picks → 10 renders → review grid (approve or reject, swap with the next 5 for the slot, move the mural, pattern scale, crops) → Save to Drive in Etsy and Shopify sizes, with the Drive connection (OAuth `drive.file` and Picker). Done when a product goes from upload to Save without leaving the app and the files appear correctly in Drive.
