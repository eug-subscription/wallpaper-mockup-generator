# Phase 2 report: The mockup library

**8 Dec 2026, late. Result: done.** You approved 22 of the 25 Ready mockups (checked on the server): 16 for murals, 6 for patterns. 19, 35 and 243 stay Ready but unapproved, so the app never picks them; you'll look at them again at the end. You gave the go-ahead for Phase 3 the same night.
- **The library app runs on Elestio** behind a password: https://mockup-generator-u48865.vm.elestio.app
- **On the server, identical to the Mac:** of the 45 we worked on, the 28 still in Drive are **22 approved**, 3 Ready but unapproved (19, 35, 243) and **3 Excluded** (9, 124, 158).
- **Your Drive change (8 Dec 2026, evening):** the library is now 192 photos in "For murals" (112) and "For patterns" (80). 17 of the 45 were deleted (15 Ready), 141 among them. At your request, the app now deletes mockups whose photo has left Drive, so they're gone from the live app too.
- **Your answers:** murals folder for murals only, patterns folder for patterns only; 7 Ready pattern mockups are enough for the Phase 3 test, the rest in Phase 5; no décor recolouring in v1; framed pictures kept only where you ask. You approve the Ready ones yourself.
- **Phase 3 works with the 22 approved:** 16 for murals, 6 for patterns (enough for now, your call).

## Numbers

| What | Result |
|---|---|
| The 20 (spread across the library, none from the test set) | 10 Ready, 5 Needs a fix, 5 Excluded. Local and server results are identical |
| Ready share on new mockups | 50%, against 26 of 30 (87%) on the Phase 1 test set. The extra flags are explained below |
| Preparation time | Fresh: 3 to 14 minutes per mockup (about 6 on average); kie.ai's queue is most of it. Replayed from the record (a fix, a re-run): about 30 s |
| Memory | A 4K preparation peaks at about 2.0 to 2.3 GB, and one 4K render plus QA at 1.9 to 2.0 GB (about 3 s). The server is 4 CPU / 8 GB, running 2 jobs at a time |
| Disk | About 71 MB per prepared mockup (photo, plate, template, previews, record). All 356 would take about 25 GB; 59 GB is free |
| Spent on AI calls | About $3.50: $3.30 for the 20, and about $0.20 on the server before I stopped it (Risks) |
| Tests, lint | 93 tests pass (27 new: library, fixes, record, brush, review renders); ruff and ESLint clean |

**The 5 needing a fix:**

| Mockup | Why | Likely fix |
|---|---|---|
| 253 (bathroom) | The AI mask left a sunlit patch of wall unpapered (`edge_leak`) | Brush wall in over the patch. Tested: it goes to Ready |
| 35 (bedroom), 175 (kitchen panels) | Old wall showing at an edge (`edge_leak`) | Look at the checkerboard, then brush wall in where it shows |
| 9 (living room, panel) | Ceiling and floor are out of frame, so the scale is an estimate (10 ft guessed); old wall shows between the branches of the sconce | **Wall colour only** brush over the whole sconce, then set the ceiling height. Tested: crisp branches, paper between them |
| 348 (window wall) | The clean plate changed the tall artwork beside the window (`plate_changed_room`) | The fixer can't repair a changed room: exclude it |

**The 5 excluded:**
- **124:** a product shot of a roll, not a room.
- **243:** the plate blurred the pictures inside the frames.
- **158:** paper got onto a painted ceiling, and the plate changed the room.
- **332:** the plate changed a small area of the room.
- **53:** the AI wall mask failed its check twice, and a surface is missing.

Three of the five, plus 348, are clean-plate failures. If any of those look fine to you, tell me, and I'll look at loosening that check, as we discussed for m12 in Phase 1.

## How to see it
- **Live:** https://mockup-generator-u48865.vm.elestio.app. Any user name, with the `WEB_PASSWORD` from the pipeline. **To review** lists the Ready mockups waiting for approval and the ones needing a fix; **Not prepared** shows all 356 Drive photos as thumbnails.
- **A mockup's page** opens on **Pattern**, then Mural, Checkerboard, Plate and Original. The pattern and mural come from the test set's designs, taken in turn, as on the Phase 1 review page. "Open at full size" shows the 4K render, and the side panel shows each render's QA result.
- **Locally:** `make dev` → http://localhost:3000 (the same 20, plus m01 from the test run).
- **Approving and fixing** (HANDOVER §5.4):
  - **Approve** a good Ready mockup. Only Ready, approved mockups are ever used.
  - **Open fixer** on a bad one:
    - brush wall in or out;
    - **Wall colour only**: paint over a lamp, plant or other fine object, with some wall around it, and the wall between its parts gets paper while the object doesn't;
    - drag the four corners to the wall's ceiling and floor;
    - set the ceiling height.

    Then **Save and re-prepare**. It takes about 30 s, costs nothing, and you approve the new checkerboard.
  - **Exclude**, with a reason, for anything not worth fixing. I read the reasons.

## What was built
- **Database:** SQLAlchemy 2 and Alembic, with users, settings and mockups (HANDOVER §4.4). Migrations run when the API starts.
- **Drive sync job:** runs every 15 minutes on RQ's own scheduler. It records new, changed and removed files, queues what needs preparing (new files only when `auto_prepare` is on), and makes a thumbnail of every Drive photo.
- **Preparation jobs:**
  - each writes the template and previews to `/data/mockups/<id>/`;
  - a job that dies (out of memory, a restart) is marked Failed;
  - a separate `prepare` queue keeps the library from holding up renders.
- **The fixer** (RENDER_ENGINE §3.8): corners, brush in and out, a "wall colour only" brush for fine objects, and ceiling height. A fix is stored and replayed whenever the mockup is prepared, and it clears the issues it resolves, so a fixed mockup can become Ready; you still approve it.
- **Review renders:** every preparation also renders a test-set pattern and mural on the mockup, with render QA, so you approve on real wallpaper (your request). The designs are in `/data/review_designs/`, filled by `scripts/review_designs.py`.
- **Each mockup keeps a record of its model answers**, so a fix or a re-run repeats no model call and changes only what it should. That's also how the 20 moved from your Mac to the server identically.
- **Library page** (HeroUI): tabs by state, approve, exclude, prepare (one, or the next N), sync now, and the auto-prepare switch. There's a detail page with checkerboard, plate and original views, issues in plain English, and facts in inches and cm.
- **Deploy:** the Docker Compose pipeline, `./data` on the VM, the managed Postgres, and the web app behind HTTP basic auth (`WEB_PASSWORD`) until Google sign-in (Phase 4). The API accepts only the web app's server.
- **Decisions recorded** in HANDOVER §2.2: only 20 mockups until Phase 5; the admin's gate in practice; basic auth until sign-in; jobs and queues; render memory; the per-mockup record; review renders; the "wall colour only" brush.

## Deploy notes
- **The first deploy failed:** the start-up script kept `HOME=/root`, which broke SSL connections to Postgres. Fixed by the other session in a38df05.
- **The server is now 4 CPU / 8 GB with `WORKERS=2`** (the other session, with you).
- **The fal.ai key now allows the server's IP.** It was blocked at first.

## What I need from you
1. **Mark the 20 Good or Bad, with a note on the bad ones** (changed 8 Dec 2026, see below). I fix what you mark bad and come back with the next round. When every one is good and approved, or excluded, Phase 2 is done.
2. **Go-ahead for Phase 3**, after the review.
3. **One question Phase 3 needs answered (HANDOVER §14):**
   - ~~Item 9~~: two slots, one with a person and one with a pet (your answer, 8 Dec 2026).
   - **Item 10:** do you accept that décor recolouring isn't in v1?

## Change after your first look (8 Dec 2026)
Your "Wall colour only" brush on mockup 9's sconce, on the server, left haloes round the branches and round patches where strokes ended. You found the Phase 1 way better: you mark Good or Bad with a note, and I fix (HANDOVER §2.2). So:
- **Review sheet:** `make review-library` (with `make dev` running) serves the Phase 1 page for the 20 on http://127.0.0.1:8766/contact-sheet.html. It reads the local app, whose 20 match the server's. Marks go to `scripts/out/library/marks.json`.
- **Your brush fix on mockup 9** stays stored on the server and is replayed on every preparation. I'll reset it when the next round goes to the server.

## Round 1 of your review (8 Dec 2026)
**13 of 20 good, 7 bad; three of the bad were Ready.** What I changed (HANDOVER §2.2, template version 6):

| Mockup | Your note | Cause | Now |
|---|---|---|---|
| 348 | "All squeezed" | The image model returned a reframed 16:9 photo, squeezed back to fit | Reframed replies are thrown away and asked again. Room looks right; still flagged (one spot on the plate check, a second wall listed) |
| 71 | Halo round the bear, "smoke" | The key came back as a thin haze; the fur edge was blurred | Haze filled; fuzzy edges read from colour. Ready |
| 141 | Cover the whole wall, keep the flowers, mirror and frame | The vision model chose the decal area only | Your words as the surfaces in a fix. Ready |
| 194 | Only the front wall | Wall detection ran on a squeezed plate; the key painted the side wall | Fixed shape check plus your words. Needs a fix only for its scale estimate |
| 253 | Old wall in the sun patch | The key left the sunlit wall unpainted | My brush fix. Ready |
| 9 | Old wall between the sconce's branches | Fine silver branches and their shadow can't be told from the wall by colour (three settings tried) | Please exclude |
| 243 | Edges | The key failed; the plate blurred inside the frames | Waiting for your answer on the frames |

Good, but held back by checks: **35, 175** (the strips between panels counted as old wall; fixed: Ready); **53** (the vision model took the painted wardrobe doors for the wallpaper; your words: Ready); **332** (the plate check tripped on the glass top's reflection of the old mural; accepted in a fix: Ready); **158** (a new plate is the right shape but leaves bits of the old mural: still Excluded); **124** (rightly excluded).

Checked on the Phase 1 test set after every change: 26 Ready, 1 Needs a fix, 3 Excluded, as in round 4; no render fails QA. A first version of the haze fill let b-EM321 slip to Ready; fixed before going on.

**Round 2:** 14 Ready, 2 Needs a fix (9, 194), 4 Excluded (124, 158, 243, 348). New AI calls about $0.40.

## Round 2 of your review (8 Dec 2026)
**17 of 19 good** (124, not a room, unmarked). Bad: **9** ("still same problem": old wall between the sconce's branches) and **158** ("completely mess"); both to be excluded. Good with a note: **141** ("a bit of original wall between the table and the bed"). Marked good though held back by checks: **243**, **348** (to accept in a fix) and **194** (to confirm its ceiling height, 120 in). Still to do: those fixes, 141's note, and the same on the server; then you approve.

## Round 2's fixes and the test set (8 Dec 2026, local)
**Locally, all 45 are settled: 40 Ready, 5 Excluded. No AI calls were needed, apart from a $0.10 trial (below).**
- **194, 243, 348:** your Good is recorded in their fixes: 194's ceiling is 120 in; 243 and 348 accept the checks you overruled. All three are Ready and look as they did in round 2.
- **141 (old wall between the table and the bed):** the old wall was in two narrow gaps between the daybed's end bars, under the table's side. The AI key had painted both gaps, but the code drops keyed patches more than 3% of the image from where SAM found wall, and these were 4–6% away. I traced the key's own two patches with a brush fix, and the gaps now take paper right up to the bars. Ready. It's on the review sheet alone, for you to check.
- **9 and 158:** excluded, with your notes as the reason.
- **The test set's 25 are in the library (your decision, 8 Dec 2026).** They bring the person, pet, kids' and tropical rooms. They were prepared from the test set's own AI answers, so they cost nothing. They match the test set's last run (today, the one on the 8765 sheet) pixel for pixel. Against what you marked in round 4, 12 of the 23 Ready differ in small spots, at most 0.08% of the image: the haze and fuzzy-edge fixes from library round 1 (m22's white haze patches now papered; slightly cleaner edges round m11's leaves and m06's lampshade). Your round 4 marks stand:
  - 22 are Ready.
  - m12 (person on the bed) is Ready too: you marked it good, so its plate check is accepted, as for 332.
  - m20 (headboard frame, marked bad) is excluded with your note.
  - m25 (a roll, not a room) is excluded.
- **The $0.10 trial:** the first test-set room I prepared in the app asked for fresh wall masks and a fresh key. The app runs in Docker, which resizes images slightly differently from the Mac, so the test-set cache missed. I stopped there and wrote each room's answers into its record on the Mac, where the cache matches exactly. A dummy key meant a miss would fail rather than cost money; there were none.
- **Phase 5 is now 311 mockups**, about $45 (HANDOVER §2.2, §10).

## 141 again (8 Dec 2026, local)
**Your note:** "all good now except a bit of flowers too blurry/soft edges and a bit edges on right curtain".
- **Cause:** the daisies and the curtain are white on a white wall. The guided filter that snaps the mask's edge onto the photo finds no edge there, so it only blurs the key's edge, about 20 px wide. A later step also half-restores a few petals the key had painted over, which looked like ghosting. RENDER_ENGINE listed this blur as open since Phase 1 (b-EM321).
- **Fix:** where the photo has no edge to follow, keep the key's own edge. On 141 the curtain edge is now crisp and the daisies are much sharper; a few petals keep a slight soft rim from the key itself. Ready, from its record (no AI calls). It's on the review sheet alone.
- **Only on 141 (your rule: a mockup marked good stays as you saw it):** replayed on the 40 Ready, the same rule sharpened most blurred low-contrast edges (35's archway, 31's teddy bear, skirting and trim in 98, 139, 194, 195) but also showed the key's slight wobble along a straight edge in m11. So it's a per-mockup fix option (`sharp_edges`), set on 141 only; every other mockup is untouched (template version still 6), and the server reproduces them from the same records.
- **Your second look:** "much better with flowers", but a small part of the right curtain's edge still wasn't good: the key had bitten up to 20 px into the curtain over about 110 px, a third of the way down, leaving a speck. Two brush strokes along the curtain's own edge (paper on the wall side, none on the curtain side) straightened it; the rest of that edge follows the curtain from rod to bed. Ready, no AI calls. Back on the sheet.
- 99 tests pass (2 new); lint clean.

## Server, and your Drive change (8 Dec 2026, late)
**The server now matches the Mac exactly, with 0 AI calls.**
- Steps, with your OK:
  1. Copied the 45 mockups' saved AI answers to the server (2.1 GB; all 1,346 files checked).
  2. Pushed main (8 commits); Elestio rebuilt. The start-up sync re-prepared your 20 that are still in Drive from their records.
  3. Prepared the 13 test-set photos still in Drive. Re-applied the fixes (19, 194, 243, 253, 332, 348; 9's old brush removed) and excluded 9 and 158 with your notes.
  4. Compared server and Mac for the 28: the same state, issues and wall masks (largest difference 0.0006% of the papered pixels).
- **Your Drive change:** the folder ID is the same and the sync already looks inside subfolders, so nothing broke. The 17 deleted mockups are marked "not in Drive": the app keeps them, never selects them, and no longer updates them. That's why 141's page on the live site still shows its morning version; our fixes for it are on the Mac only.
- **Where the 28 are:**
  - "For murals", 18 Ready: 19, 25, 26, 31, 38, 67, 175, 194, 195, 211, 243, 253, 268, 277, 283, 297, 308, 348.
  - "For patterns", 7 Ready: 35, 71, 107, 202, 231, 289, 332; 3 Excluded: 9, 124, 158.
  - Unprepared: 94 in "For murals", 70 in "For patterns" (164; about $24 in all).

**Your answers (8 Dec 2026, recorded in HANDOVER §2.2 and §14):** you approve the 25 yourself; "For murals" for murals only and "For patterns" for patterns only; 7 Ready pattern mockups are enough for the Phase 3 test, the rest are prepared in Phase 5; no décor recolouring in v1; framed pictures kept only where you ask.

**Removed from the app: everything no longer in Drive (your request).** The Drive sync now deletes a mockup whose photo has left the folder, with its files (photo, plate, template, previews, saved AI answers). Two safeguards: an empty listing (the folder unshared by mistake) deletes nothing, and a mockup still preparing waits for the next sync. If a deleted photo comes back, it's a new mockup and is prepared afresh (paid). On the server that removed 167 mockups, the 17 we'd prepared among them.

**What I need from you:**
1. **Approve the 25 Ready** in the app (To review).
2. **The go-ahead for Phase 3.**

## Library pages restyled (8 Dec 2026, your request)
Following the HeroUI design-taste rules and the HeroUI v3 docs from the Pro MCP:
- **Library:** cards titled by room type ("Hallway #194") instead of the hashed file name, with a Mural/Pattern badge on the photo, the photo filling the card, and one quiet Approve button. State tabs show counts and hide empty ones, and a Murals/Patterns filter matches your Drive folders. "Prepare the next N" sits on the Not prepared tab, with its cost.
- **Mockup page:** breadcrumbs, room title, state and folder chips; the view tabs beside "Open at full size"; actions, issues, review designs and facts in their own cards.
- **Only the free HeroUI components are used.** The Pro package needs a HeroUI Pro login on the Mac and a build token on Elestio (`HEROUI_AUTH_TOKEN`); worth it later, for the Phase 4 app shell (sidebar, empty states).

## Risks
- **Only 50% of new mockups came out Ready.** Clean-plate failures are the biggest cause (4 of the 20). Your review will show whether the plate check is too strict.
- **After a brush fix, the edge checks are cleared**, so they won't flag anything you missed. Check the checkerboard before approving.
- **Shared caches don't carry across machines:** resizes differ slightly between the Mac and the server. The per-mockup record solves this for every prepared mockup. The 2.4 GB cache I copied to the server is no use there and can be deleted. The test set's 25 now have records too, so they move to the server at no cost.
- **The Phase 3 selection test has only 22 approved mockups** (16 for murals, 6 for patterns), so a pattern listing can't have 10 different rooms yet; enough for the test (your call). The test is repeated on the full library in Phase 5.
- **Renders take about 2 GB each at 4K.** On 8 GB that's 2 to 3 at a time in Phase 4, so 10 renders take about 10 to 15 s. That's fine, but it rules out more parallelism without a leaner render.
- **kie.ai queues** made fresh preparations take 3 to 14 minutes each. Preparing the 336 in Phase 5 will take about a day, 2 at a time.
- **`edge_sliver`'s threshold** still rests on one bad room.
- **Soft edges on white-on-white objects** stay on the mockups already marked good, as you saw them. For the 311 in Phase 5, sharp edges could be the default, since nothing there is marked yet; to decide then.
- **Wall seen through furniture** (141's gaps between bed bars, under a table): the key paints it, but the code drops it when it's far from where SAM found wall. One case among 45, fixed by a brush. If Phase 5 shows more, the rule can keep keyed patches that furniture encloses.
- **Sunlit walls:** the key model often leaves a sun patch unpainted (253). It's flagged, and fixed by hand for now; the 336 will have more.
- **A record can outlive its plate:** when a reframed plate is now rejected, the stored key made on it can still be replayed if the two plates look alike at thumbnail size (107: checked by eye, edges clean).
- **Two Claude sessions share this working tree.** The other one did the Elestio setup and the deploy fix; each keeps to its own area, and HANDOVER is re-read before every edit.

## Phase 3 plan: Choosing the 10 (1–2 days, HANDOVER §6, §10)
1. **Mockup descriptors** (cached) for the prepared mockups, and a design analysis on upload: kind, style, colours and themes, with the design downscaled to 1024 px for the vision model only.
2. **Slot filling in listing order** (§6.3), from the design's own folder ("For murals" or "For patterns"): wide room, detail, with a person or pet, candid shot, and rooms that suit the design. Scoring (§6.4): fit, diversity penalties, and a reason for each pick.
3. **Library-gaps report:** slots or themes the Ready mockups can't fill well, per folder.
4. **A small test harness:** 5 designs, each with its 10 picks and reasons on one page, for you to judge.

**Done when** you keep at least 8 of 10 picks without swapping. On 22 approved mockups (6 for patterns), that's a weaker test, repeated in Phase 5.
