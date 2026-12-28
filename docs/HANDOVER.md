# Mockup Generator: Handover

| | |
|---|---|
| **Owner** | Eugene (admin, product decisions, approvals) |
| **Developer & PM** | Claude, working as Claude Code in the owner's Antigravity IDE |
| **Status (9 Dec 2026)** | Phase 0 done ([report](reports/phase-0.md)). **Phase 1 done ([report](reports/phase-1.md)): 27 of 29 test rooms good on the owner's fourth review (93%; bar 80%), and both bad rooms flagged.** Test set: 26 Ready, 1 Needs a fix, 3 Excluded; 0 renders fail QA. **Phase 2 built and live ([report](reports/phase-2.md)):** the library app runs on Elestio behind a password; 20 mockups prepared on the server (10 Ready, 5 Needs a fix, 5 Excluded). Owner's review on the Good/Bad sheet (§2.2): round 1 13 of 20 good; **round 2 17 of 19 good** (9 and 158 excluded; 124 not a room). The owner added the test set's 25 to the library (§2.2). Round 3 and 4: 141's soft edges and curtain fixed (a per-mockup `sharp_edges` option, §2.2), then marked good. **The owner then cut the Drive library to 192 photos in two folders, "For murals" (112) and "For patterns" (80) (§2.2); 17 of the 45 were deleted.** Mockups gone from Drive are now deleted from the app. **Phase 2 done (8 Dec 2026): of the 28 left, identical on the server and the Mac, the owner approved 22 (16 for murals, 6 for patterns); 19, 35 and 243 stay Ready but unapproved, left for the end (§2.2); 3 Excluded (9, 124, 158).** **Phase 3 done ([report](reports/phase-3.md), 9 Dec 2026): the owner kept all 42 picks on 5 test designs in round 2 (10 of 10 on each mural design; bar 8 of 10), after round 1's 36 of 41 and its fixes (§2.2). Pushed and live (9 Dec 2026, 2be4c8d); the 22 approved mockups' room descriptions copied from the Mac's records (0 AI calls; identical to the Mac). ** **Phase 4 started 9 Dec 2026 with the owner's go-ahead, without Google sign-in (owner, §2.2): built, tested, and **live since 9 Dec 2026** (446a73b, with the owner's OK; migration 0002 ran; the library unchanged). A real product ran locally from upload to review (2 AI calls, under 1 cent of the $0.10 approved). Google setup done (9 Dec 2026, §11 step 12): Drive connected on the live app as the Funky Design account, output folder "Auto-Generated Designs + Mockups" picked. **Phase 4 done ([report](reports/phase-4.md), 9 Dec 2026):** the owner's first real product on the live app went from upload to Save (56 s to review, Save 1 min 32 s), and its 20 files are in Drive at the right sizes. Waiting on the owner's go-ahead for Phase 5.** **Phase 5 started 10 Dec 2026, without preparing the library (owner, §2.2):** Google sign-in for one account (§2.2, §9), **on and working live and locally since 10 Dec 2026** (§11 step 13). Errors shown in the app under a bell in the top bar (§2.2); the tab icon. **The ops guide is done (10 Dec 2026):** a web page with the screenshots built in, instead of `docs/OPS_GUIDE.md` (§2.2). **Clean-up built (10 Dec 2026):** a product's images and design file are cleared 30 days after it was last saved or changed (§2.2). **eRank in the app (14 Dec 2026):** a separate plan, not a phase ([ERANK_PLAN.md](ERANK_PLAN.md), §2.2); route not chosen yet. **Workspaces (18 Dec 2026):** other shops in the same app, each seeing only its own; a separate plan ([WORKSPACES_PLAN.md](WORKSPACES_PLAN.md), §2.2): **step 1 live since 27 Dec 2026** (0155cf2, [report](reports/workspaces-step-1.md)); step 2 next. **Shopify drafts (18 Dec 2026):** Save also makes a draft product in Shopify; a separate plan ([SHOPIFY_PLAN.md](SHOPIFY_PLAN.md), §2.2). **Step 1 built and tested on the dev store (19 Dec 2026, [report](reports/shopify-step-1.md)):** the connection, the draft and its images. **Step 2 built the same day ([report](reports/shopify-step-2.md)):** the chat model (Gemini 4 Hydrogen, the owner's pick) writes the text. **Step 3's dev-store run passed the same day ([report](reports/shopify-step-3.md)); all of it live since 19 Dec 2026 (61a8b58). The live shop is connected, and the owner's first real Save made a complete draft the same day.** |
| **Plan page** | https://claude.ai/artifact/BoTwmsD14pQZg4ZGsKJCXD (owner-only). Where it differs, this file wins. |

This file is the single source of truth: context, decisions, architecture, phases, setup steps, risks. Keep it updated as decisions change. Record new decisions in §2 with a date.

---

## 0. What's in this pack

| File | What it is | Put it at |
|---|---|---|
| `PLAN.md` | One-screen summary and reading order | repo root |
| `docs/HANDOVER.md` | This file: full context and plan | `docs/` |
| `CLAUDE.md` | Working rules for the coding agent | repo root |
| `docs/RENDER_ENGINE.md` | Technical spec for mockup preparation and rendering, with lessons from the demo | `docs/` |
| `docs/MANUAL_PROCESS.md` | Today's ChatGPT process and prompt, mapped rule by rule to app requirements | `docs/` |
| `docs/NANO_BANANA_3_TEST.md` | Plan to test Nano Banana 3 against 2.1 before Phase 5 (10 Dec 2026; not run yet) | `docs/` |
| `docs/ERANK_PLAN.md` | Plan for eRank keyword research and listing copy in the app, separate from the phases (14 Dec 2026) | `docs/` |
| `docs/WORKSPACES_PLAN.md` | Plan for other shops in the same app, each in its own workspace, separate from the phases (18 Dec 2026) | `docs/` |
| `docs/SHOPIFY_PLAN.md` | Plan for a Shopify draft product on Save, separate from the phases (18 Dec 2026) | `docs/` |
| `reference/wall_mockup_demo.py` | Working demo from Nov 2026 (one frontal wall, classical computer vision) | `reference/` |
| `reference/demo_mockup.png`, `demo_design.jpg`, `demo_result.jpg` | Demo inputs and output; the first golden test case | `reference/` |

**To start:** create the repo (setup step A2), copy this pack into it, open Claude Code in the repo and say:
*"Read CLAUDE.md and docs/HANDOVER.md, then do Phase 0."*

---

## 1. Context

### 1.1 The business
Funky Designs sells wallpaper designs (repeating patterns and murals) on **Etsy and Shopify**. Panels are at most **28 in wide**. Every product listing needs a set of room mockups showing the design on a wall.

### 1.2 How it's done today
Full detail and the exact prompt are in `docs/MANUAL_PROCESS.md`. In short:
- Someone opens ChatGPT (Funky Design Google account) and uploads the design. They pick mockups by eye from the Drive folder **"Mockups for Banana"**, upload them, and paste a long prompt. Then they review the results, download them and upload them to the product folder.
- It takes **5–10 minutes per product**. The team guide itself warns that batches of about 8 go wrong, and recommends one mockup at a time.
- **What goes wrong:** the AI redraws or reinterprets the design, gets the pattern repeat or mural scale wrong, and changes the room.

### 1.3 Goal
Upload one design and get **10 matching mockups in about 20 seconds**. Review them in the app, then save the approved ones to Drive, **sized for Etsy and Shopify**. Nobody opens Photoshop and nobody pastes prompts.

### 1.4 Success criteria
1. The design is pixel-exact in every mockup: never redrawn by generative AI.
2. Real-world scale is right: pattern repeat and mural size match the product.
3. The owner keeps at least 8 of the 10 picks without swapping.
4. A full product takes under 2 minutes of human time, mostly review.
5. Ops can run it alone after a 30-minute walkthrough.

### 1.5 Fixed IDs and links
| Thing | Value |
|---|---|
| Mockup library folder, "Mockups for Banana" (owned by the Funky Design account), with subfolders "For murals" and "For patterns" since 8 Dec 2026, and "Universal" (for both) since 16 Dec 2026 (§2.2) | `1FJRUwDHGhvdWez5-w_alauHxK2So2RIQ` |
| Output folder, "Auto-Generated Designs + Mockups" | `1mLa9uywfucy4FDdBKz27Et7X_DeHpXBX` |
| Test-set folder, "Mockup app – test set" | TBD: the owner creates it (setup A8) |
| Current team guide (ClickUp) | https://doc.clickup.com/9013001639/d/h/8ckezd7-133/2cfc6a45e4aba1e/8ckezd7-1953 |
| Etsy image guidance | https://help.etsy.com/hc/en-us/articles/115015663347 |

---

## 2. Decisions

### 2.1 Product decisions (owner, 7 Dec 2026)

| # | Topic | Decision | What it means for the build |
|---|---|---|---|
| 1 | Google account type | **Personal Gmail** (no Workspace) | No Shared Drives, and a service account can't own files in a normal My Drive. So the **service account only reads** the mockups. **Saving uses a one-off OAuth connection as the Funky Design account** with the `drive.file` scope, picking the output folder in Google Picker. The OAuth app uses the **External** audience and is **published to production**: non-sensitive scopes need no Google review, and production avoids the 7-day refresh-token expiry of Testing mode. See §9. |
| 2 | Where finished products go | Drive folder **"Auto-Generated Designs + Mockups"** | Inside it, one folder per product named `SKU – Design name`, with `Etsy/` and `Shopify/` subfolders. Files are numbered by slot: `01-living-room-wide.webp`, `03-bedroom-detail.webp`, and so on (owner, 10 Dec 2026: slot 4 is always `04-…`, with gaps where a slot isn't saved; was listing order). Each shop's measuring guide is `11-how-to-measure.webp` (owner, 17 Dec 2026, §2.2). |
| 3 | Image size and format | **For Etsy and Shopify** | Each approved image is exported twice in sRGB, as **WebP at quality 75** (owner, 10 Dec 2026, after uploading WebP to both shops; was JPG), with a switch back to JPG in Settings. **Etsy: mixed shapes, chosen per image (owner, 7 Dec 2026): 4:3 landscape 3000 × 2250, 3:4 portrait 2250 × 3000 or square 2250 × 2250; the first photo is always 4:3. Shopify: 2048 × 2048 (1:1).** See §8. |
| 4 | What makes a good set of 10 | Wide room, detail, with a person or pet, candid shot, room styles that suit the design (kids' design → kids' room; tropical → Miami-house wall, etc.) | Filled as **slots** in listing order, with one slot with a person and one with a pet (owner, 8 Dec 2026). See §6.3. |
| 5 | Default sizes | Max wallpaper width is **28 in**; a square pattern is **28 × 28 in** | The app works in **inches** (cm shown alongside). Pattern repeat defaults to 28 in wide, with height from the design's aspect. Mural height = wall height, or more when the artwork is too narrow to cover the wall's width at that height (8 Dec 2026, §2.2). Ceiling defaults to **8 ft**, cross-checked against furniture. Designs have no fixed print size (owner, 7 Dec 2026), so sizes are optional: these defaults apply unless the user sets a size. |
| 6 | Mockups the app can't prepare | Owner asked for best practice. **Recommendation approved by the owner, 7 Dec 2026.** | Quality gate at library entry with three states, **Ready / Needs a fix / Excluded**. Only Ready mockups are selectable. Every render gets an automatic QA check. **No AI-only rendering.** See §5.4. |
| 7 | Who uses it | **Owner first, then ops** | Two roles: **admin** (owner: library, Drive connection, settings, users) and **operator** (ops: upload, review, save). |

### 2.2 Build decisions (7 Dec 2026)
- **Python 3.15** (was 3.12): the owner asked for the latest stable release. Every engine and API dependency publishes 3.15 packages except scikit-image, so SSIM checks are written with OpenCV. Going back to 3.14 is a one-line change (`.python-version` and `Dockerfile`).
- **Node.js 26**, the current LTS, pinned in `.nvmrc`. The owner's machine keeps Node 24 as its default for other projects.
- **Names:** GitHub repo `eug-subscription/wallpaper-mockup-generator` (private); Google Cloud project ID `wallpaper-mock-ups-generator`.
- **Local Postgres is in `docker-compose.local.yml`, not `docker-compose.override.yml`.** Docker Compose loads an override file automatically, so a deploy running `docker compose up` would also start a local database. `make dev` loads the local file explicitly.
- **Published ports bind to `${BIND_IP:-127.0.0.1}`.** On Elestio, set `BIND_IP=172.17.0.1` (§4.2).
- **AI provider: kie.ai** (owner, 7 Dec 2026). All Gemini chat and vision calls and all Nano Banana image calls go through kie.ai (https://kie.ai) instead of a direct Gemini API key. SAM 3 wall segmentation stays with a separate service, because kie.ai has no segmentation model (fal.ai, see the next item). The Google Cloud project stays, but only for the Drive API, Google sign-in and the Picker API. All model calls go through one provider interface (§4.8), so going direct to Google again is a setting (`AI_PROVIDER=google`).
- **Etsy shapes** (owner, 7 Dec 2026): mix 4:3, 3:4 and square instead of 4:3 only (decision 3, §8). Each image takes the shape closest to its mockup; the first photo (slot 1) is always 4:3 landscape, as Etsy advises. On the current library this keeps a median 94% of each mockup, against 60% for 4:3 only.
- **Room photos are upscaled once to 4K at preparation**, so every export shape fits without further enlargement and the export sizes can change later as a setting. Nano Banana 2.1 at 4K costs $0.045 against $0.03 at 2K.
- **Server** (owner, 8 Dec 2026; was the Helsinki VM 65.109.227.153, but the account's only Helsinki service is the shop's n8n, `wallpapersmurals`, which stays as it is): a new Elestio CI/CD target created with the pipeline, dedicated to this app: Hetzner, **Nuremberg** (Germany; Falkenstein had no capacity), LARGE-4C-8G (4 vCPU / 8 GB / 80 GB; resized by the owner from MEDIUM-2C-4G on 8 Dec 2026), IPv4 188.245.216.20, address `mockup-generator-u48865.vm.elestio.app`. The kie.ai key is restricted to this IPv4 and the owner's Mac. **Memory** (measured 8 Dec 2026, from cache): preparing a 4096 × 4096 mockup plus its two renders peaks at 2.1–2.3 GB, so the 8 GB server runs two jobs at a time (`WORKERS=2` on Elestio), leaving room for a deploy's build.
- **Wall segmentation: fal.ai instead of Roboflow** (owner, 7 Dec 2026). SAM 3 runs on fal.ai (`fal-ai/sam-3/image`, $0.005 per request). fal.ai takes one text prompt per request, so a mockup needs 11 calls (8 Dec 2026): wall, floor, ceiling, six kinds of object to protect, plants and lamps; 12 when there's wainscoting (RENDER_ENGINE §3.3). About $0.055 per mockup. Key: `FAL_KEY`.
- **Vision model: Gemini 4 Hydrogen first, then Gemini 3.6 Flash, then Gemini 4 Neon** (owner, 16 Dec 2026: kie.ai was refusing 3.6 Flash at once with code 500, while Hydrogen answered some calls; about $0.002 more a call than 3.6 Flash). 3.8 Flash isn't used: it was paused on kie.ai when last tried (11 Dec). Until then 3.6 Flash came first with Hydrogen as fallback (owner, 11 Dec 2026; 3.8 Flash was the fallback from Phase 1, 7 Dec 2026). On kie.ai, 3.8 Flash answered code 503 "Antigravity KIE channel unavailable (channel_paused)" on 5 of 6 tries on 7 Dec: a pause on kie.ai's supply for that model, not our key or request. On 11 Dec 3.6 Flash answered code 500 "internal error" for hours, on its OpenAI and native routes alike, while 3.8 Flash was still paused, so every preparation and pick failed at its first call. Gemini 4 Hydrogen (`gemini-4-hydrogen`; kie.ai $0.60 / $3.00 per million tokens in / out, against 3.6 Flash's $0.225 / $1.125 offer until 31 Dec 2026) answered and kept to the JSON schemas. On the three preparation and choosing prompts for two approved rooms (71 and 38) it agreed with 3.6 Flash's recorded answers on what decides the key (the wall, the number of surfaces, a framed panel) and differed on judgement calls (shot type, candid, the ceiling estimate) about as often as 3.6 Flash differs from itself; about $0.003 a call, against about $0.001 for 3.6 Flash. Prepared mockups keep their recorded answers whichever model is listed (RENDER_ENGINE §3.8). Gemini 4 Neon (about $0.009 a call) and Argon also work on kie.ai; fal.ai can serve 3.6 Flash itself from Google's paid API at Google's price (about $0.004 a call), a fallback outside kie.ai if one is needed later. `AI_VISION_MODEL` lists models in order, so switching is a setting.
- **One image call per mockup** (Phase 1): Nano Banana 2.1 at 4K does the clean plate and the upscale together (about $0.045), then the original's colours are restored outside the target wall (RENDER_ENGINE §3.2).
- **Murals always cover the wallpaper area** (8 Dec 2026, after the owner's first review: murals were stretched at the wall's edges). By default a mural is the wall's height with width from the artwork; if that's narrower than the wall, it takes the wall's width instead and is cropped top or bottom. The design is never stretched; the crop shows the most artwork (RENDER_ENGINE §4.2).
- **Wall matte** (8 Dec 2026, same review: rough edges). SAM 3's outlines are coarse at 4K, so straight edges snap to the image's own edges, the rest is matted by colour in a band round SAM's outline, and wall between a plant's leaves is recovered by colour (RENDER_ENGINE §3.6). Template version 3.
- **Wall mask from an AI key colour** (owner, 8 Dec 2026, after the second review: 1 of 28 good, edges round objects in almost every room). Hand-tuned colour rules on SAM's coarse masks had stopped improving. Three sources were compared on 5 hard rooms (`scripts/out/compare/mask-sources.jpg`): BiRefNet matting on fal.ai (worst: it keys on whatever looks like the main object), SAM 3 on 1024 px crops (better, but fringes on thin parts; about $0.055 per mockup), and the owner's choice: **Nano Banana repaints the surfaces to be papered on the room plate in a flat key colour** (green or magenta, whichever the room lacks), changing nothing else. Code keys it into the alpha and moves the edge onto the plate's own edges with a small guided filter. It's verified like a plate (room outside unchanged; keyed area on SAM's walls), retried once with a stricter prompt, and otherwise the colour matte is used and the mockup needs a fix (`key_failed`). Room photos only; the design never goes near it. $0.045 and about 1 minute per mockup, once (about $16 for the 356-mockup library). SAM 3 stays for geometry and as the cross-check. RENDER_ENGINE §3.6. Template version 4.
- **Which surfaces get paper** (owner, 8 Dec 2026): every surface that has wallpaper or a mural in the original photo, on every wall, otherwise the target wall; inside a frame, panel or above wainscoting, only there. A small vision-model call lists the surfaces (`describe.SURFACES_PROMPT`); the clean plate and the key paint all of them. Several walls are supported: each wall gets its own plane, scale and homography, and patterns and murals are laid out on the walls "unfolded" side by side, so a pattern carries on round a corner and a mural spans both walls (RENDER_ENGINE §3.4, §4). v1 handles walls side by side, meeting at vertical corners.
- **Colour** (owner, 8 Dec 2026, from `scripts/out/compare/m13-colour-cast.jpg`): the light changes only brightness, not colour, so the design keeps its own colours; and a bright sun patch no longer darkens the rest of the wall (the wall's median brightness is lifted to at least 0.7, brighter patches roll off). Evenly lit rooms keep their brightness (RENDER_ENGINE §3.6).
- **Corner shots** (owner, 8 Dec 2026, from the third review, m17): a photo framed on a corner, two walls of similar size meeting in the middle, with no wallpaper on either, papers both walls: the target is the corner. With wallpaper in the photo, the rule above still holds (only where the paper is).
- **Trusting the key** (8 Dec 2026, after the third review: 21 of 29 good). The old wall left between leaves and flowers (m01, m02, m06, m11) wasn't the image model's fault: it had painted the gaps, but the key was trusted only within 3% of SAM's walls, SAM cuts a plant out as one blob, and the small gaps were dropped as specks. A panel SAM missed (m16) was cut off the same way. Now a keyed area is kept whole when it comes within 3% of SAM's walls or plants, small gaps inside plants are kept, and beyond that reach no key lands on SAM's ceiling or floor. The model also painted over the foot of a wall lamp's arm (m09) and a lantern's bracket (m22): SAM is asked for lamps (an 11th call, $0.005), and inside its lamp masks only key that looks like the wall is kept. A new blocking check, `surfaces_missing`, flags a mockup with fewer surfaces papered than the surfaces call listed. `framed_area` no longer lowers confidence (all three framed rooms it held back were good). Template version 5 (RENDER_ENGINE §3.6, §3.7, §5).
- **Mural size confirmed** (owner, 8 Dec 2026): a mural always covers the wallpaper area, scaled to the area's height, or its width when the artwork is too narrow, and cropped top or bottom; never stretched (§14 item 7).
- **Only 45 mockups until everything else is done** (owner, 8 Dec 2026; 20 until the owner added the test set the same day): 20 mockups, spread across the library and outside the test set, plus the Phase 1 test set's 25 (`scripts/testset_mockups.json`), which bring the person, pet, kids' and tropical rooms Phase 3 needs. They're prepared in Phase 2, and Phases 3 and 4 work with these alone. The test set's 25 are prepared from the test set's own model answers (written into each mockup's record on the Mac, where they match the test-set cache), so they cost nothing and come out as in the test set's last run (8 Dec 2026), which differs from what the owner marked in Phase 1's fourth round only by library round 1's haze and fuzzy-edge fixes, in small spots (at most 0.08% of the image, m22); those marks stand as their review. The other 311 were to be prepared in Phase 5, once everything else works (about $45); since the owner's Drive change the same evening, see the next item. The setting `auto_prepare` (prepare new Drive files on each sync) stays off until then; the library page's switch turns it on.
- **The Drive library cut to 192 photos, split by design kind** (owner, 8 Dec 2026, evening): the mockup folder now holds two subfolders, "For murals" (112 photos) and "For patterns" (80); the top level is empty. The owner deleted the rest, including 17 of the 45 (15 of them Ready and marked good: 53, 88, 98, 104, 106, 139, 141, 178, 213, 220, 261, 272, 279, 301, 315; and 48, 165). The folder ID is unchanged and the sync lists subfolders, so nothing broke, and a mockup's name now starts with its folder. The owner then asked for the deleted ones to go from the app altogether (see "The admin's gate in practice"). **28 of the 45 remain: 25 Ready (18 in "For murals", 7 in "For patterns") and 3 Excluded (9, 124, 158, all patterns).** 164 photos are unprepared (94 in "For murals", 70 in "For patterns"; about $24 to prepare at $0.145 each) and were Phase 5's job. **Confirmed by the owner the same night:** a photo in "For murals" is used only for mural designs, and one in "For patterns" only for pattern designs (Phase 3 picks from the design's own folder). The 7 Ready pattern mockups are enough for the Phase 3 test; the other 164 photos are prepared in Phase 5, as planned. The owner approves the Ready mockups in the app himself. No décor recolouring in v1 (§14 item 10). Wall art: framed pictures are kept only where the owner asks (141, 243); elsewhere the clean plate removes them, as now.
- **Phase 2 closed with 22 approved** (owner, 8 Dec 2026, late): the owner approved 22 of the 25 Ready (16 for murals, 6 for patterns) and left 19, 35 and 243 Ready but unapproved, to look at again at the end (Phase 5): "we have enough mockups for now". Unapproved mockups are never selected, so Phase 3 picks from the 22.
- **The admin's gate in practice** (Phase 2, 8 Dec 2026): a mockup is selectable only when it's Ready, approved and still in Drive. Preparing again or fixing by the admin's hand clears their earlier approval and exclusion; an automatic re-preparation (a changed Drive file, a template version bump) keeps an approval if the mockup is still Ready, and keeps an exclusion. A changed Drive file drops its old fix. A fix clears the issues it resolves (RENDER_ENGINE §3.8), so a fixed mockup can become Ready; the admin still approves it. A mockup whose photo is gone from Drive is deleted from the app at the next sync, with its files (owner, 8 Dec 2026; until then they were only marked); an empty listing deletes nothing, and a mockup still preparing waits for the following sync.
- **Choosing the 10, as built** (Phase 3, 9 Dec 2026; HANDOVER §6): each room is described once from its plate, so the old wallpaper's themes and colours don't count (a third call at preparation, kept in the descriptor and the record; mockups prepared earlier are described when first chosen from, about $0.001 each). A design is described from a copy at most 1024 px on the long side, which is all `POST /choose` accepts; one text-only call then rates every room in the design's folder against it. Code adds palette and light terms, fills the slots in listing order, keeps a room that's the only one with a person, a pet or a candid look for that slot, and lets one detail slot be a close-up crop of a wide pick. The model garbles enums and colour lists at times, so code maps its words (§6.1). The test sheet renders at the plate preview's size (1600 px), since a 4K render needs 2 GB and the owner's Mac was swapping.
- **Person, pet and candid slots only when the room suits; close-ups with some furniture** (owner, 9 Dec 2026, from the first Phase 3 sheet): in "For murals" there's one room each with a person, a pet and a candid look, and the model rated them poorly for some designs, so those slots are filled only when the room is rated at least 0.6 of 1, otherwise with the next best room. The same bar now applies to every slot: in round 2's first pass, the patterns folder's only wide room (rated 0.38, "too formal") became the kids' dog pattern's hero over a kids' room rated 0.77. The rating prompt now says people and pets in a photo are welcome, because the model had marked rooms down for them. A detail close-up cropped from a wide shot includes some furniture or floor at its lower edge, not only wallpaper (§6.3).
- **Murals with a main subject skip narrow walls** (9 Dec 2026, from the owner's round-1 marks: 36 of 41 picks kept; the rider mural's "head cut off" on walls showing 33% and 44% of the artwork, while every room kept showed at least 68%): the design description says whether a mural has a main subject that must stay whole (`focal`: a figure, an animal or a building that would look wrong cut in half; not leaves, flowers, landscapes or abstract art, which the model at first counted for the banana-leaf mural). Such a mural skips rooms whose wallpaper area would show less than 60% of the artwork, and gets no close-up crop. Abstract and all-over murals are unchanged (the owner kept their crops' rooms).
- **Until Google sign-in is switched on** (§11 step 13) the whole web app is behind HTTP basic auth (`WEB_PASSWORD`, any user name), and the first `ADMIN_EMAILS` address is recorded on approvals, exclusions, fixes and the audit log. The API accepts only the web app's server (`INTERNAL_API_TOKEN`).
- **No Google sign-in in Phase 4** (owner, 9 Dec 2026: "we do not need google sign in yet"). The app stays behind the password above, with no allowlist or roles; sign-in moves to later (Phase 5's setup C or after). Save to Drive stays in Phase 4 (owner's choice the same day), so the OAuth client and Picker key are still needed (§11 step 12), only for the Drive connection. Sign-in was built in Phase 5 (10 Dec 2026, below).
- **Phase 5 without preparing the library** (owner, 10 Dec 2026: "we won't do all automatically mockups. we will do it later one by one or all together, but by ops team"). The other photos in Drive (about 164, about $24) are prepared later by ops from the Library (Prepare, Approve, Exclude, the fixer), not by Claude in Phase 5; Auto-prepare stays off. The picking test on the full library and the Nano Banana 3 test ([NANO_BANANA_3_TEST.md](NANO_BANANA_3_TEST.md)) wait for that. Phase 5 keeps the rest: sign-in, error alerts, backups, cleanup, the ops guide.
- **Google sign-in, one account** (owner, 10 Dec 2026: "we need only one email"; it "do[es] everything"). Auth.js with Google (`web/auth.ts`); only the addresses in `ADMIN_EMAILS` get in, set to the shop's Gmail account, the one Drive is connected as. No roles, no Users screen and no `users` table in use: one account, and the list lives in `ADMIN_EMAILS`. Google must say it checked the address, and the list is checked on every request, so an address taken out of it loses access at once. Sign-in is on when `AUTH_SECRET` and the Google client are set; until then the password stays (so a deploy before the values are on the server changes nothing). The audit log records the signed-in address. Sessions last 30 days (Auth.js's default, renewed as the app is used). Google always shows its account chooser, so a refused account can switch; a refusal says the account has no access without naming the allowed one. The sign-in page is a card with one button: HeroUI Pro has no sign-in template or component (its React templates are Dashboard, Mail, Finance, Chat and CRM). Sign out is in the account menu at the right of the top bar.
- **Errors shown in the app, under a bell** (owner, 10 Dec 2026: "just show errors inside of the app, maybe small notification bell icon and modal"; not email or Telegram). A bell in the top bar, with a red count of the unread, opens a panel on the right (like the Costs page's Details): each error's title, when, how many times, its last line, Open (the product or mockup it's about) and Details (the traceback, for Claude); opening the panel marks the ones it shows read (every unread one, up to 200; 11 Dec 2026, before which it marked all of them), and says so when it can't load them. Sources (`api/alerts.py`, table `alerts`): failed background jobs (a `watch` job every minute reads RQ's failed-job registries, so it also sees a worker killed for memory or a job past its timeout; failures more than a day old when first seen are skipped; RQ runs no failure callback for a job whose process was killed, so `watch` runs it, once, and the product, slot or mockup shows as failed with the error instead of staying busy for good, 11 Dec 2026; one that raises is logged and doesn't stop the rest; when the database connection drops, `watch` looks again after 5 and 20 seconds and only then fails, and a database error's message says what happened, not SQLAlchemy's link to its docs, 27 Dec 2026, nor httpx's for one of Drive's, 28 Dec 2026), the API's own unhandled errors (one row per route and error type), the web app's server errors (`web/instrumentation.ts`, not the API's answers, which the API records itself), a product busy (picking, rendering, saving) for over 30 minutes (once), and under 5 GB free on disk (once a day). The same error again within an hour, while unread, counts up on its row; for a job that's the same job with the same arguments failing the same way, not the same job id (11 Dec 2026: a mockup that failed to prepare twice was told once, as its job id is fixed, and a sync failing every 15 minutes added a row each time). Kept 90 days. The count refreshes every minute while the tab is shown. Not covered: the whole server down, when there's nothing left to show it (Elestio's own monitoring restarts it). On phones the theme switch moved into the menu, so the bell and the account fit in the bar.
- **Tab icon** (owner, 10 Dec 2026): his glass wallpaper-roll picture, trimmed to the roll, 192 × 192 PNG with its transparency (`web/app/icon.png`, 40 KB from 6.9 MB; the 2048 px original went to the owner's Bin). Open without sign-in, so the sign-in page has it too.
- **The ops guide is a web page, not `docs/OPS_GUIDE.md`** (owner, 10 Dec 2026: "instead of md file could you create html artefact that i send to our ops"): one self-contained HTML page with its screenshots built in, published at https://claude.ai/artifact/G8ShS2FBjDCRmfhziW8Pua (owner-only until he shares it; he saves it as HTML to send to ops). It covers making a product (sign in, New product, review, the viewer, Swap, Move and Scale, Save, Products), the library, which ops now own (Sync, Prepare, Auto-prepare, checking a room on real wallpaper with a checklist, Approve and Exclude, the fixer, the Gaps tab), problems (the bell and a table of fixes), and a timed 30-minute walkthrough script for whoever trains the team. Screenshots come from the local app (a test copy), taken in Playwright without Save, Prepare, Approve or Exclude. When screens change, retake them and republish.
- **Clean-up after 30 days** (owner, 10 Dec 2026: "let's clean after 30 days"; no small pictures kept; the design file goes too; products never saved are cleared the same way). Every day at 03:30 UTC (`clean_up`, worker/cron.py) the app clears each product in review, saved or failed that was last saved or changed (the product, or any of its slots) more than 30 days ago (`api/cleanup.py`): it deletes `renders/<id>/` (the review images and Swap previews), `exports/<id>/` (the copies of the files uploaded to Drive) and the design file as uploaded, and sets `cleared_at`. It keeps the product's record, the design's preview (at most 1024 px) and thumbnail, and the Drive link; nothing in Drive is touched. A cleared product is read-only (the API refuses every change with "cleared"), and its page shows a notice and its slots as a list with each one's room and decision, plus Open in Drive when it was saved. A cleared product that was never saved shows as "Cleared" and leaves the In review tab. There's no rebuild: to make it again, start a new product with the design file. Settings › Exports › Clean-up says so. The space it frees is modest (about 10–15 MB a product on the local test products, more with real print files); the templates and the AI cache, which it keeps, take far more. Each product is cleared on its own (11 Dec 2026): it's marked cleared and committed, then its files go, so a run that stops part-way never leaves a product listing images that are gone (at worst, files left on disk). A product that can't be cleared is left for the next run, the others are cleared, and the run then fails, so it shows under the bell. **A product whose Shopify draft isn't finished is kept** (owner, 27 Dec 2026), as Save needs its images to finish it, and is told once under the bell; it goes once the draft is finished, or can't be (Shopify disconnected, or the product no longer a draft at a Save).
- **Products and review, as built** (Phase 4, 9 Dec 2026; §4.4, §4.5, §7):
  - **One table for designs and products:** a product holds its design (kept as uploaded in `designs/<id>/`, up to 200 MB, sent to the API as the raw request body; a turn chosen on New product is applied as it's read, below). The model only gets a copy at most 1024 px. The file is read as a browser shows it (`read_design`, 11 Dec 2026): a 16-bit PNG at 8 bits, transparency over white, and the file's EXIF orientation applied (flips and quarter turns, as the browser makes them); until then 16-bit PNGs rendered white or garbled, and a phone photo with an EXIF turn was rendered unturned while New product showed and measured it turned.
  - **No size for murals:** a mural always covers the wall (owner, 8 Dec 2026), so New product asks for a size only for patterns (the repeat width, default 28 in).
  - **Previews and exports are "views":** a box of the room at an output size, rendered from the design file (RENDER_ENGINE §4.7). The review grid shows 1600 px previews (about 1.5 s each in Docker on the owner's Mac). Save renders each crop again at its export size (about 1 s each), and a close-up is rendered at its own resolution, not cropped from a preview.
  - **A mural's placement is fixed on its first render** (offsets in inches on both axes), so every crop and export shows it exactly as reviewed. Move slides it only as far as its spare artwork allows: it always covers the wall.
  - **Swap** offers the next 5 rooms ranked for the slot (`alternatives` from the picker), still approved, not already used by another slot; the old room becomes a choice to swap back to. A close-up slot stays a close-up of the new room.
  - **Any re-render (swap, move, scale) sets the slot's decision back to pending.** Only a render that passed QA can be approved; a QA failure shows its reason, to swap or reject.
  - **The listing's first photo** is the first slot with a room that isn't rejected; its Etsy frame is always 4:3. Other slots start in the shape nearest their frame and can change.
  - **Crops** are boxes in shares of the photo: by default the largest box of the shape, placed to show the most wallpaper with the wallpaper's centroid in the middle 70% (§8), keeping the room's people and pets whole. They can be dragged, not resized: as the largest box of their shape, most move one way only (a square on a landscape photo, left and right).
  - **Save** is the only step that writes to Drive. It names each approved image by its slot number (`01-living-room-wide.webp`; slot 4 is `04-…`), creates `<SKU> – <name>` (or `… (2)` if the app already made one of that name), `Etsy/` and `Shopify/`, and uploads new files only. A retry after a failure skips what's already uploaded, and finishes an image with only one of its two files in Drive (shown "Partly saved"; it can't change, as one file is in Drive; until 11 Dec 2026 Save refused it for good). Save uses each room only as it was reviewed (11 Dec 2026, non-negotiable 4): a render records which preparation of its room it was made from, and before anything is uploaded Save sends an approved image back to review when its room was prepared again since (rendered again, to approve again, with its close-up and any crops moved by hand worked out again from the new mask), or fails it when its room is gone from the library or no longer approved (to swap or reject); then nothing is saved, and the product says why. That message goes at the next change in review (a decision, swap, move, scale or crop) or the next Save that works. A render of a room that is gone or no longer approved fails the same way. An image half in Drive is finished from its room as it is, if the room can still be used; if not, it can't be finished, so Save saves the rest and the product says which image it left (stays "Partly saved"), or refuses when nothing else is to save. After Save the images in Drive are fixed and the rest can still be reviewed and saved into the same folder (below).
  - **Audit log:** product, render, mockup and Drive actions, with who and when.
- **Resolution warning** (Phase 4, 9 Dec 2026; §7.2): calibrated on the 22 approved rooms, the nearest wall needs up to 38.5 px of design per inch at export size (median 19.7) and a close-up enlarged to 3000 px up to 92. So New product warned below **40 px per inch** (renders look soft) and noted below **90** (close-ups a little soft): no room ever enlarging the design. Superseded the same day by the typical-room rule below. A pattern's px per inch is its width over the repeat. **Worded in the file's own pixels** (owner, 9 Dec 2026; "px per inch" wasn't clear): "Renders will look soft: the design is 800 px wide, and this repeat needs at least 896 px."; the close-up note: "Close-ups will look a little soft (room shots are fine): the design is 1792 px high; 2600 px keeps them sharp."
- **Murals judged on a typical mural wall** (owner, 9 Dec 2026, after a 2688 × 1792 mural was warned "soft"). The rule had taken a mural as 96 in high and asked for the patterns' worst case, 40 px per inch, but a mural is stretched to cover each room's wallpaper area (47 to 352 in high on the 16 approved mural rooms), so what counts is the area's size in the photo. Measured at Etsy export size, that mural was enlarged 0.7–1.2× in its 9 room shots (1.25× or less in 14 of the 16 rooms, about 1.6× in 2) and 2.3× in its close-up. The owner chose to warn about a typical room: a mural is sized as if covering a typical area of **128 × 100 in**, warned "soft" below **17 px per inch** there (a 3:2 mural below 1700 px high: the median mural room's wide shot shows the wall at 16.5 px per inch) and noted below **26** (the median close-up shows 40 px per inch, so enlarged more than 1.5×; a 3:2 mural below 2600 px high). Rare rooms that enlarge more show up in review. **Patterns, the same rule** (owner, the same evening): on the 6 approved pattern rooms the median wide shot shows 32 px per inch and the median close-up 64, so a pattern warns below **32 px per inch** at its repeat and notes below **43** (a 28 in repeat: 896 and 1204 px wide). To check again when the other pattern photos are prepared (Phase 5): 6 rooms is a small sample.
- **Each render marked "Soft" when its exports stretch the design more than 1.5×** (owner, 10 Dec 2026, asked whether a render should show its resolution). Pixel sizes aren't shown: every export has a fixed size, already on the Etsy and Shopify frames in the viewer. What varies is how far a room stretches the design: export pixels per inch of wall at the wall's nearest point, over the design's own, the larger of Etsy and Shopify (`api/products.enlargement`; it follows crops, scale and swaps). Over 1.5× (the close-up rule above, applied to each render) the card and the viewer show a "Soft" chip: "The design is stretched 2.3× in this image, so it may look soft. Zoom to 100% to check." On the local products (10 Dec 2026) patterns are stretched at most 0.6×, murals 0.6–1.7× in room shots and up to 2.5× in close-ups, so it marks a few mural close-ups and the odd room shot (w34: only its close-up).
- **The SKU and name can be edited on the product page until Save** (owner, 10 Dec 2026; a name taken from a Midjourney file name, "semeykin httpss.mj.run… 78d658ec…", would have named the Drive folder). A pencil by the SKU opens a small dialog with both fields and the Drive folder name they make. They name only the folder (`SKU – Design name`; the files are named by slot), so they're fixed once Save has made it, including after a failed Save: the app never renames anything in Drive.
- **Etsy and Shopify frames are repositioned in the viewer** (owner, 10 Dec 2026: the crops dialog opened over the viewer, a modal in a modal, and the viewer's frame looked draggable but only panned the image; "is it really a crop?"). It isn't one you size, so the UI calls them frames: on Etsy or Shopify the frame is dragged in the viewer, along the way it can move, at any zoom, and saved where it's dropped (no re-render; the decision stays). On Etsy a 4:3 | 3:4 | Square choice floats just above the toolbar, so the toolbar doesn't shift; on the first photo it says "4:3 · always for first photo" in its place (owner, 10 Dec 2026: hidden, it looked missing). The card's frames button opens the viewer on Etsy; the crops dialog is gone. The viewer's other tools (swap, move, scale) open in a popover above their button, dark like the viewer, so the image stays in view and updates behind it; from a card they're still dialogs.
- **Saving more after Save** (owner, 10 Dec 2026: he saved one approved image and then couldn't approve or reject the others; was "a saved product can't be changed or saved again"). An image is fixed once it's in Drive (either of its files uploaded): it can't be rejected, swapped, moved, scaled or reframed. Its card shows a "Saved" chip where Approve and Reject were, with its file names and sizes on hover (no line of file details on the card, owner, the same day), and keeps two tools: its frames in the viewer, read-only, and full size. While Save runs the cards' controls stay where they are, disabled, so no card changes height (owner, the same day: the cards jumped as buttons disappeared). The product's other images can still be approved, rejected and adjusted, and Save runs again for the images approved since, into the same `SKU – name` folder. Files are numbered by slot (owner, the same day: "if I approved and saved photo in slot 4 it should be saved as 04"), so a slot's file keeps its number whichever slots are saved, and when: a later Save adds files beside the earlier ones, nothing in Drive is renamed, and Drive lists them in slot order, with gaps where a slot isn't saved. The SKU and name stay fixed once the folder exists. The save bar shows "1 saved, 2 to save", Open in Drive, Approve all and "Save 2 more".
- **Swap in the viewer** (owner, 10 Dec 2026: "imagine we have library of 200 mockups… now can see only thumbnail"; was a dialog of 5 thumbnails of the Drive photos, old wallpaper and all). Swap turns the full-screen viewer into a picker: a strip of candidate rooms above the toolbar (the current room first, then the best 5 for the slot; Show all lists every room no other slot uses, ranked, with room-type filters), and the big image shows the one looked at with this product's design on it, zoomable. Those previews are rendered by the worker (`try_room`, about 1–3 s each, CPU only, no AI), the best 5 as soon as Swap opens and the others when looked at, and kept as files; the slot doesn't change until "Use this room", which swaps and renders it as before. The strip shows the cleaned room (`thumb_plate.jpg`, made on first request) until a room's preview exists. A preview that can't be made shows "This room couldn't be shown" (also when its job raised early or was killed, through its failure callback), a refused request says why, and with no preview arriving for 3 minutes Swap stops waiting; picking the room asks again (11 Dec 2026: they used to spin for ever). ← → step through the rooms, Esc keeps the current one. The card's swap button opens the viewer in Swap; the swap dialog is gone.
- **Mockup library, reviewed** (owner, 10 Dec 2026: "all clear for users? any logical issues or wording?"). Each prepared mockup's card shows the room with its folder's review design on it (a mural for "For murals"; `thumb_mural.jpg` or `thumb_pattern.jpg`, 640 px, made on first request), so it's approved on real wallpaper; the checkerboard stays on the mockup's page. To review cards have Approve and Exclude (with an optional reason, in a popover). Switching Auto-prepare on asks first while photos aren't prepared yet, since the next Drive check prepares all of them, not only new ones ("163 photos… about $24"). "Prepare the next" takes the first photos shown, so the Murals/Patterns filter decides which, and its button says the cost. Sync with Drive waits for the check (up to 20 s) and says what it found under the title, which otherwise gives the approved rooms to choose from, by folder, and says Drive is checked every 15 minutes. Cards drop the confidence % (worked out from the issues alone) and the notes such as "Ceiling out of frame"; they show only what keeps a room out of use, in red, or else why it needs a fix or was excluded (the admin's reason, when excluded by hand), with the chips "Needs a fix", "Adjusted" (changed by hand; was "Fixed") and "Excluded by you" (was "By hand"). A preparing card shows a spinner and "Waiting for a free worker" or "Preparing · 4 min". Tabs: To review, Approved, Excluded and Not prepared always, then Preparing and Failed while they hold something, so the others don't move ("Needs a fix" is part of To review; "All prepared" is gone). A photo that isn't a room is titled by its file name (was "None"). On phones, Sync is an icon beside the switch.
- **Straight strokes and zoom in the fixer** (owner, 10 Dec 2026: "very difficult to make a straight line" along a wall's corner). A Freehand | Straight switch by the brush size: in Straight, a stroke runs straight from where it's pressed to where it's released (Shift does the same in Freehand), saved as a two-point stroke, which the engine already paints as a straight band (RENDER_ENGINE §3.8; the refine moves an edge only about 6 px at 4K, so it can't straighten a wobbly one). The photo zooms like the viewer's (wheel or pinch about the pointer, − + and Fit beside Hide mask, keys + − 0, up to 8×) and moves with Space held and a drag, two fingers, the middle button, or a drag in Corners; the stage fits the window so the wheel never has to scroll the page. Not chosen: an area painted by clicking its corners (a new stroke type in the engine) and strokes snapping to the corner lines.
- **Pages left open over a deploy keep working** (10 Dec 2026, after the owner's Approve on a mockup page opened before a rebuild showed "This page couldn't load"). Next.js hashes each Server Action's ID with a key it makes afresh for every build, so each deploy broke the buttons of every page already open ("Failed to find Server Action"). The web image is now built with a fixed key, `NEXT_SERVER_ACTIONS_ENCRYPTION_KEY` (a build secret like `HEROUI_AUTH_TOKEN`; in `.env` locally and on the Elestio pipeline): the IDs stay the same across builds, so a click on an old page still runs, and Next then reloads the page onto the new build (checked locally over two rebuilds). Without the variable each build makes its own key, as before, and the build still succeeds. An action renamed or removed still fails on a page opened before it.
- **Costs page** (owner, 10 Dec 2026: "how much we spent on kie, fal, google… count only this project", since the same accounts serve other projects). Neither provider can split spend by project: kie.ai's API only reports the whole account's balance, and fal.ai's per-key billing API needs an enterprise organisation. So the app records every paid call itself as it's made (`ai_calls`, `api/costs.py`), tagged with what it was for (preparing a mockup, a product's picks, other) and the mockup or product. kie.ai reports each call's credits (`credits_consumed` on chat answers, `creditsConsumed` on image tasks; checked against the balance), priced at $0.005 a credit; fal.ai reports none, so SAM 3 counts at its listed $0.005 per request. Failed and refused calls aren't charged by either, so they aren't recorded; an answer that arrives but can't be read is. The spend before recording began is estimated once, when the API starts after the migration: one row per cached AI answer (each was a paid call), dated by its file, chat at 0.2 credits, edited photos by their size (4K 9 credits, 2K 6), SAM masks at $0.005 (locally: 1,060 calls, $9.94). **Owner's choices:** KPIs + spend per day + breakdown; extras: unit costs, kie.ai's balance (whole account, labelled so), activity counts; past spend estimated from the cache. **Elestio left out** (owner: its numbers can't be shown correctly here). **Google costs nothing** here: Drive and the Picker are free, and the direct Gemini provider isn't built (§4.8). Unit costs are measured on recorded calls only, against the activity since recording began, so the estimate never skews them. Days and months are the shop's (Europe/London). The chart's two series are two greys in the monochrome theme (OKLab ΔE ≈ 31 apart, at least 3:1 against the surface, in both modes). Each instance counts its own calls: the server's page shows the server's spend, and test runs on the Mac (`make testset`) aren't recorded. **Then (owner, same day):** each service's name explains on hover what it's used for, and a **Details** drawer (owner's choice over a modal or a separate page) shows the period's spend by model and image size (calls × price each, estimated rows apart) and how it's counted.
- **Products page** (owner, 10 Dec 2026: "add thumbnails… make sure it is load not full size image… switcher from list to grid"). Each product shows its design at most 640 px (`designs/<id>/thumb.jpg`, made once from the 1024 px preview on first request, about 30 KB; `GET /products/{id}/thumb`), loaded only as it scrolls into view; never the file as uploaded. List | Grid, opening on the list, kept in a cookie (`products_view`) so the page renders the chosen view straight away; phones always get the grid, since the table doesn't fit. The list is sortable by product (SKU), approved and created (newest first by default); a click anywhere on a row opens the product. Each grid card has the design at 4:3, then the SKU, the name, the kind with the approved count, and the status chip with the date. Above both: status tabs with counts (All, In review and Saved always; In progress and Failed while they hold any), All / Murals / Patterns, and a search by SKU or name; the three are kept in the address, so Back from a product returns to them. The SKU and the name sit on two lines, the name on one line with the whole of it on hover (long Midjourney names had filled three); the Drive column, which repeated the folder name, is an icon that opens the folder (its name on hover). The owner left out live updates while a product works and a way to hide test products. Every product is listed (until 11 Dec 2026 the API sent only the newest 200, so older ones dropped out of the list, its search and the tab counts); search and filters run in the browser. The API lists 3,000 products in about 0.2 s (1 MB, measured on SQLite, 11 Dec 2026); the page draws them all, so past a few thousand, paging on the server comes next.
- **Settings page** (owner, 10 Dec 2026: "we can't change anything in defaults, library gaps section is not clear"). Grouped rows in glass panels (Pro ItemCard rows, as in macOS settings; owner's choice over label-left/card-right and the old cards): Google Drive, Defaults, Exports, Choosing the 10, System. **Only the pattern repeat can change** (owner's choice): the New product form starts at it and a pattern without a repeat uses it (`PUT /settings {pattern_repeat_in}`, 2–200 in, saved as it changes). The ceiling height and export sizes stay fixed and are shown as they are in the code (`DEFAULT_CEILING_IN`, `engine/exports.py`); the unused `ceiling_ft` setting is gone (the engine never read it; a room's own height is set in the fixer). Drive: the account with a Connected chip and Manage (Reconnect, Disconnect), the output folder as a link with Change; **Disconnect now asks first**. Also shown (owner's choice, all read-only, `GET /about`): the slot plan with its rules; the live version (the commit, read at start from the checkout's `.git`, mounted read-only into the api container, and since when it runs); the AI models from the environment; disk space (free, and what each `DATA_DIR` folder takes). **Library gaps moved to the Library**, as a **Gaps** tab (owner's choice): per folder, a table of what a set of 10 needs (different rooms, wide, detail, person, pet, candid, themed, kids' rooms), the approved rooms that have it (marked Short when under what a set needs), and in how many of the folder's latest 20 products those slots got the next best room or none; plus the folder's photos to review and not prepared, with buttons to show them. The tab's count is the number of short needs; the All / Murals / Patterns filter applies.
- **WebP exports** (owner, 10 Dec 2026: "webp with quality 75 will be enough"; he uploaded WebP to both Etsy and Shopify and both took it, though Etsy's help page still lists only JPG, PNG, GIF, SVG and HEIC). Drive files are WebP at quality 75 with the sRGB profile, by default; **Settings › Exports › Format** switches back to JPG (quality 88), for the files saved from then on (`export_format`). Measured on 3 renders and 4 saved exports: WebP 75 is about a third of a JPG at 88 (a 3000 × 2250 Etsy file 230–370 KB instead of 790–1,020 KB; Shopify 140–160 KB instead of 480–570 KB) at SSIM 0.93–0.97 against the source (JPG 88: 0.99); at 2× zoom the finest grain is a little softer. Etsy's 1 MB step-down stays (75, 70, 65, 60), though no file has come near it. A product saved again after a switch gets the new format beside the old files.
- **Turning the design on New product** (owner, 10 Dec 2026: "can we add ability to rotate image?"). Rotate left and Rotate right, beside Choose another, turn the design in quarter turns; the preview, the size, the resolution warning and a pattern's height follow the turn. The file is still kept exactly as uploaded: the turn is stored on the product (`rotation`, degrees clockwise) and applied wherever the design is read (`load_design`: the model's copy, the previews, the renders and Save), so `design_w` and `design_h` are the turned size. A quarter turn moves pixels without resampling them, so it stays within non-negotiable 1; other angles would resample and crop the design, so there are none. **The design name follows a newly chosen file** (owner, 10 Dec 2026: a second design kept the name "black-sand" typed for the first): a name typed for one file goes when another file is chosen or the file is removed; a name typed before any file is kept.
- **Export JPEG quality** (Phase 4, 9 Dec 2026; §8, §14 item 6): at quality 88, half of a mural's 3000 × 2250 Etsy exports were over Etsy's 1 MB guideline (median 1.0, largest 1.8 MB). Etsy files now take the highest of 88, 85, 82 and 80 that fits 1 MB (else 80); Shopify stays at 88. One setting each in `engine/exports.py`.
- **HeroUI Pro** (owner, 9 Dec 2026; one licence): `@heroui-pro/react` added alongside HeroUI v3 (OSS), with its styles in `globals.css`. The web image's install step downloads the licensed components with the **CI/CD token** (`HEROUI_AUTH_TOKEN`, in `.env` locally and on Elestio), passed as a Docker build secret, so it's never stored in the image; the install layer is cached while the lockfile is unchanged, so ordinary deploys don't count against HeroUI's daily download limit. The personal token stays with the owner (the CLI login, and the HeroUI MCP and skills in Claude Code). pnpm allows only the Pro packages' install scripts (`web/pnpm-workspace.yaml`).
- **Look: HeroUI Pro's glass theme, light and dark** (owner, 9 Dec 2026, before Phase 5; restyled screen by screen, New product first). Monochrome as the theme ships it (no brand colour), so designs and rooms carry the colour; the theme's soft gradient behind the page. A sticky glass top bar (not a sidebar) with the sections and a Light / Dark / System switch, kept in the browser (`web/lib/theme.ts`); a menu on phones. New product has the design beside the form on wide screens. The product page (owner, 9 Dec 2026): while it works, a halftone wave in each slot (after a reference the owner liked), over the bare room once picked, and each render hung over it in four drops as it lands; still under the OS's reduce-motion setting. Approve all and Save sit in a floating bar at the bottom; a card's tools (swap, scale or move, frames, full size) are icons with tooltips; the header shows the design at most 1024 px (`designs/<id>/preview.jpg`, written at selection from the chat model's copy, or on first request for older products). **Review, second pass** (owner, 9 Dec 2026, "a lot of info on top"): a compact header (the SKU as the title, the name on one line with the whole of it on hover, one line of kind and size (the number of rooms there were to choose from moved to the "Next best" chip's tip, where it explains the chip: owner, 10 Dec 2026), the resolution as a small chip with its sentence on hover; the AI's reading of the design in the design view; a slot no approved room fitted well is marked "Next best" (was "Gap"), with why on hover, naming the slot); the AI's reason for a room on hover over an info icon by the room's name, not on the card; and clicking a render opens a full-screen viewer instead of the crops: dark in either theme, zoom (wheel, pinch, double-click, + and −, Fit, 100%) and pan, the slots in turn (‹ › or the arrow keys), the room with the AI's reason behind an info icon, as on the cards (owner, 10 Dec 2026; was on one line), Approve and Reject (A, R), the card's tools (in popovers since 10 Dec 2026, below), and Whole | Etsy | Shopify (owner, 9 Dec 2026): it opens on the whole render, and the Etsy or Shopify crop shows as a frame, kept while stepping through the slots (dragged to reposition it, 10 Dec 2026, below). Zooming past the 1600 px preview loads the full-size render and swaps it in. A render the design is stretched in is marked "Soft" (above). On a touch screen these hints (the chips, the info icons, the resolution chip) open with a tap, in a popover, as there's no hover (10 Dec 2026). A photo narrower or wider than a card's 4:3 picture sits on the card's own background, so the card keeps its outline (owner, 10 Dec 2026; the grey bands had blended into the page). Pro's Navbar and DropZone need their peer packages `motion` and `react-resizable-panels`, now in `web/package.json`; icons are `@gravity-ui/icons`, the set HeroUI uses.
- **Jobs** (Phase 2): RQ queues `default` (Drive sync; renders from Phase 3) and `prepare`, so a library run never holds up a render; `WORKERS` jobs at a time (2 on the 8 GB server); a third queue, `ai`, with a worker of its own (19 Dec 2026), for the Shopify text and alt texts, as Save waits for the text and on a shared worker would wait for itself; since workspaces step 3 one of the `WORKERS`, when there are two or more, takes only `default` (`worker/pool.py`), so preparations run one at a time on the server and never hold up a render, a pick or Save; a `cron` service runs the Drive sync every 15 minutes with RQ's own scheduler. A preparation that dies is marked `failed` by RQ's failure callback (an error or a timeout), by the errors watch within a minute (killed out of memory, when RQ runs no callback; 11 Dec 2026), or by the next sync (a restart). A product's picks, renders and Save are put right the same way.
- **Approve on real wallpaper** (owner, 8 Dec 2026): every preparation also renders one of the test set's patterns and one of its murals on the mockup (`/data/workspaces/<id>/review_designs/`, filled by `scripts/review_designs.py`), as on the Phase 1 review page; the mockup's page shows them first, with a full-size view and their render QA.
- **"Wall colour only" brush** (owner, 8 Dec 2026, after mockup 9's tree-branch sconce showed old wall between its branches): a fixer brush that decides the mask by colour inside the stroke, so the wall between a fine object's parts gets paper and the object doesn't (RENDER_ENGINE §3.8).
- **Mockups are judged with marks and notes, not fixed by hand** (owner, 8 Dec 2026, after trying the "Wall colour only" brush on mockup 9's sconce on the server: haloes round the branches and round patches where strokes ended). As in Phase 1, the owner marks each prepared mockup Good or Bad with a note on a local review sheet (`make review-library`, the Phase 1 page fed from the local app), and Claude fixes the cause in the engine, or makes the fix and checks it, before the next round. The in-app fixer stays, but the owner isn't expected to use it. Approval in the app is still the gate.
- **Library review, round 1** (owner, 8 Dec 2026: 13 of the 20 good, 7 bad; three of the bad were Ready). Changes, template version 6 (RENDER_ENGINE §3.2, §3.6, §3.8, §5):
  - **Reframed replies:** the image model sometimes returns a 16:9 photo whatever the input's shape; it was squeezed back and ghosted the room (348, 158) or misled SAM (194). A reply in another shape is now thrown away and asked again (up to 3 asks).
  - **Haze:** the key sometimes comes back as a thin haze on plain wall, so half paper let the old wall show like smoke (71). Half paper on plain wall, away from objects and from the paper's edge, is made whole.
  - **Fuzzy edges:** round objects that differ clearly from the wall, the paper's edge is now read from colour, so fur and hair no longer keep a halo of old wall (71's bear).
  - **Dividers:** in panel rooms, the plain strips between panels no longer count as old wall at the edge (35 and 175 were flagged for them alone).
  - **The owner's judgement in a fix:** a fix can now say where the paper goes, in the owner's words (`surfaces`: 141, 194, 53), and list issues the owner has accepted on the renders (`accept`: 332, whose plate check was tripped by a glass top rightly reflecting the new wall). Claude sets these from the owner's notes.
  - **Fine branches** (9's candelabra) can't be told from the wall and its shadow by colour: three settings tried, each leaves either see-through branches or old wall in the shadow. Proposed for exclusion.
- **A mockup marked good stays as the owner saw it** (owner, 8 Dec 2026, after 141's soft edges): engine changes that would alter mockups already marked good aren't applied to them. 141's fix, keeping the key's own edge where the photo has none to snap to, would have sharpened edges on most of the 40 Ready mockups, so it's a per-mockup fix option (`sharp_edges`, RENDER_ENGINE §3.8), set on 141 only, and the template version stays 6. (Crisp edges became the default on 17 Dec 2026, for mockups prepared from then on.) If an engine change ever has to reach marked mockups, the changed ones go back on the review sheet first.
- **Each mockup keeps a record of its model answers** (8 Dec 2026, after the first server run): the shared AI and SAM caches key calls on exact image bytes, and OpenCV's resize differs slightly between the Mac (arm64) and the server (x86_64), so the server missed every cached call and started paying for new plates. Preparation now replays the mockup's own record (`mockups/<id>/record/`), keyed on what was asked and checked against a small fingerprint of the image. A fix or a re-run repeats no model call on any machine, and mockups prepared on the Mac move to the server with their records. RENDER_ENGINE §3.8. Since 28 Dec 2026 a room's edited photos are saved in its record alone, not in the shared cache too, where they took about 47 MB a room (owner, 28 Dec 2026, before a second shop's library). So a photo that leaves the library and comes back is paid for again.
- **Render memory** (measured 8 Dec 2026 on a 4096 × 4096 plate): one render plus QA peaks at 1.9–2.0 GB and takes about 3 s, so the 8 GB server renders two at a time (10 renders in about 15 s).
- **Plate check and New plate** (owner, 15 Dec 2026, after a live mockup was held back by "Plate changed the room" with nothing in the room changed). Three fixes: (1) old wallpaper between a plant's leaves no longer counts as a change to the room, and no longer comes back as a dark smudge (RENDER_ENGINE §3.2); only plates that failed the check are treated differently, so mockups marked good stay as they are and the template version stays 6. (2) The warning said to prepare again for a new plate, but that replays the saved one; a button on the mockup's page now asks for a new one, with its cost (§3.8 there): New plate at first, **Redo blank wall** since the same evening. (3) A wall that comes out taller than its ceiling is flagged (`wall_too_tall`, §3.5 there). Not changed: the 3% band round the walls keeps the image model's own tint, which can show as a faint band on a ceiling or a rim on a lamp.
- **Words any ops can follow, and a size check without numbers** (owner, 15 Dec 2026: "what is plate meaning?", "no idea what ceiling high and not sure if any one from ops would have", "clear for any ops"). (1) The app's screens no longer say plate, mask, scale, SAM or vision model: the **Plate** tab is **Blank wall** (not "empty room": the furniture is still there), Original is Original photo, "Plate changed the room" is "AI changed the room", "Blocks Ready" is "Must be fixed", and each issue says what's wrong in the picture, then what to press (`web/lib/issues.ts`). Code, docs and the API keep "plate". (2) **Size looks right:** a room held back only by an estimated size asks whether the wallpaper looks the right size next to the furniture; Yes makes it Ready to approve (RENDER_ENGINE §3.8). (3) A size that can't be true is put right from the paper itself instead of by dragging corners outside the photo (§3.5 there). (4) A button press whose answer gets lost (a deploy, a dropped connection) shows a message by the button; it used to replace the page with "This page couldn't load", though the press had usually worked (`web/lib/settle.ts`).
- **"Universal" folder, for murals and patterns** (owner, 16 Dec 2026: "could be used for both murals and patterns"). A third subfolder of the mockup folder. A mural design now picks from "For murals" and "Universal", a pattern from "For patterns" and "Universal" (choosing, Swap and the Gaps tab, where a universal room counts in both folders). Folder names match whatever the capitals. In the Library these rooms are labelled Universal and show under both the Murals and Patterns filters. Their card shows the pattern render, because a wrong wall size shows on a pattern's repeat but not on a mural, which is scaled to the wall. Photos should be **moved** there in Drive, not copied: a moved photo keeps its file ID, so its preparation and approval stay, while a copy is a new mockup (about $0.15 to prepare) and the same room could come up twice in one set. A moved room was approved on one kind of design only, so look at the other on its page. No change to the database, the engine or the templates.
- **Preparation waits out a short AI outage** (owner, 16 Dec 2026, after a live preparation failed when both vision models answered code 500 on kie.ai). When every vision model fails with a temporary error (network, HTTP 5xx, 429 or the same codes in kie.ai's body), the preparation is tried again after about 1, 5 and 15 minutes, and only then fails. Meanwhile the mockup stays Preparing and says when the next try is; the waiting job holds no worker. Any other error (a refused key, no credits, an unreadable answer) still fails at once. The page and the bell say "The AI service is temporarily unavailable"; what each model answered is in the alert's detail and the worker's log. An outage during the surfaces call now waits too, rather than paying for a plate on a guess. Picking rooms for a product shows the plain message but isn't retried by itself. An outage of hours, as on 11 Dec, still fails: that needs a fallback outside kie.ai. Also fixed: a mockup that failed and was then prepared successfully was told as failed again ("Stopped") under the bell, because RQ keeps the old entry in its failed list.
- **The AI copy's stretch is taken out** (owner, 17 Dec 2026, who saw that the blank wall of Kitchen_in_California.jpeg was a few pixels wider than the original). For photos of exactly 4:3, the image model's 4K copy came back 0.45% wider, up to 18 px at the right edge. That was the cause of the "shaken" furniture and the soft wall edges in the next item, and of wallpaper ending a little beside the wall's edge. The copy and the wall mask are now put back to the photo's exact shape, so the blank wall matches the original (RENDER_ENGINE §3.2). **Prepare again** puts an affected mockup right for one new wall mask, about $0.045, and then it's free again; corners and brush strokes drawn on the stretched picture stay where they were drawn, up to 0.45% off, so check them.
- **No more "shaken" furniture** (owner, 16 Dec 2026, on mockups 365 and 369). The image model's 4K copy can move furniture by a few pixels; putting the original photo's colours back in their old place then gave it a second, blurred outline. The original is now lined up with the copy first (RENDER_ENGINE §3.2). Nothing is prepared again by itself: **Prepare again** on an affected mockup puts it right from its saved AI answers, and an approved one then needs approving again. Since 17 Dec 2026 (owner, on the soft wall edge of Kitchen_in_California.jpeg) it also asks once for a new key-colour mask, about $0.045, because the saved one has the wallpaper's edge in the old place; after that it's free again. Plates that were in place don't change.
- **Brush strokes are final** (owner, 17 Dec 2026: "looks like it didn't apply", on Pet_in_Living_Room_in_New_York.jpeg, 383). A part brushed out in the fixer could come back partly papered, because a later step goes by colour. What's painted now stands (RENDER_ENGINE §3.8). Strokes saved before are kept with the mockup: **Prepare again** applies them this way, with no need to paint them again.
- **Crisp edges by default** (owner, 17 Dec 2026, after Sharpen edges put one room's furniture right but not the corner of the lampshade in Sofa_In_Livingroom_Coastal.jpeg). The paper's edge round firm things is drawn crisp, and fur, twigs, leaves and sheer curtains keep theirs (RENDER_ENGINE §3.6 step 4). It applies to every mockup prepared from now on, so also when an older one is prepared again or fixed; nothing is prepared again by itself, and approved mockups stay as they are until then. The button on the mockup's page is now a switch, hidden on approved mockups: **Soften edges** on a crisp one (a straight line can look wavy), **Sharpen edges** on a soft or older one. From 16 Dec until then, sharpening was the exception and soft the default.
- **Next and Previous on a mockup's page** (owner, 17 Dec 2026: "when need to approve 10 mock ups it is annoying", having to go back to the library for each). The page steps through the list it was opened from, the library's tab and folder filter, and says where you are ("To review: 3 of 12"); ← and → do the same, and it goes round from the last to the first. Opened from To review, **Approve** and **Exclude** move on to the next mockup by themselves; after the last one the page stays and says none are left. Each opens on Pattern or Mural, whichever was looked at last. The tab and filter are in the page's address (`?tab=review&kind=murals`), so a reload, the fixer and the Library link keep them; opened without them (from the bell), a mockup steps through its own tab. No change to the API.
- **Room looks right** (owner, 17 Dec 2026, on Pet_in_Living_Room_in_Texas.jpeg: "i think it is false alarm and i can't now approve"; "there is no wallpaper on original"). The check that the AI left the room alone can be tripped by fine texture. This room's wall was already plain, so the AI only made the sharper 4K copy, and there the whole picture is compared. On the owner's screenshots nothing was added, missing or moved; only the leaves outside the window and the rug's weave differed, so those are the likely cause (its stored figures weren't seen). Until now only Claude could accept such an issue, through the API. The mockup's page now asks "Is the room still the same?", and **Room looks right** settles it without preparing anything again; then it can be approved. Not offered when the app has no AI copy to compare, nor on a room excluded by hand. Redo blank wall drops the answer, as it was given on the old picture. The words now fit what the AI did: on a wall that was plain already they no longer speak of removing old wallpaper, and the issue is called "AI may have changed the room". The check and its limits are unchanged.
- **Corners outside the photo can be reached in the fixer** (owner, 17 Dec 2026: "can't reach top right corner in fixer", on a gabled bedroom wall whose top right corner the app had placed above the photo). The photo was fitted with a 24 px border and couldn't be zoomed out or moved past it, so a corner further out had no handle to drag. **Corners** now opens with all four in sight, zooms out to half size or further, and moves past the photo's edges; a corner can go up to half a photo outside (was 0.4), the limit for saving one. The brushes' view is as before.
- **"How to measure your wall" images** (owner, 17 Dec 2026: "add to each product one more image where we show how to measure", made by hand in Figma until then). Every new product gets one per shop, **Lotus Wallpapers** for Etsy (2250 × 2250) and **Funky Designs** for Shopify (2048 × 2048), with its own design on the four walls: standard, multiple, with a door and window, sloped. They're cards 11 on the product page, with nothing to approve, and the first Save adds them as `11-how-to-measure.webp`. Products whose Drive folder was made before this don't get them (owner: "only new products"). No AI and no cost: the design is laid under a fixed template per shop (RENDER_ENGINE §6). Murals cover each wall, centred, flat across the corners, as in the owner's Figma; patterns repeat at their real size on a wall 8 ft high, the app's default ceiling (the owner had no size in mind). The wording was corrected on the way: "Sloped", "2.5–5 cm" for 1–2 inches (was 3-6) and "baseboard" (was "edge board"). The headings are in Kumbh Sans, free for commercial use, instead of Heavitas, whose commercial licence is paid (owner).
- **eRank in the app** (owner, 14 Dec 2026; the shop has a paid eRank account): ops research keywords and tags, and get the listing copy, on the product page. A separate plan, not a phase (owner: "it should not be phase 6"): [ERANK_PLAN.md](ERANK_PLAN.md). We don't ask eRank for anything (owner). eRank has no API and bans scraping, but runs an official MCP server, `https://members.erank.com/mcp`; its load balancer refuses to register any app but the assistants eRank lists (403 on `POST /oauth/register`, 14 Dec 2026), so the app can't hold its own eRank connection, and we don't pose as Claude or ChatGPT to get round it. The routes left (research in Claude with the eRank plugin and the copy in the app, recommended; or Claude on the server as the go-between) are in the plan; the owner chooses.
- **Workspaces: other shops in the same app** (owner, 18 Dec 2026: "i want those two shop will be indepemdent and can't see each others designs and mockups"; "i prefer workspace"). A separate plan, not a phase: [WORKSPACES_PLAN.md](WORKSPACES_PLAN.md). Each shop is a workspace with its own members, library folder (picked from its own Drive), Drive connection, products, settings, costs and errors; Funky Designs is workspace 1, unchanged. A workspace never sees another's data and can't tell another exists: lookups stay inside it, another's records answer "not found", and numbers in addresses are counted per workspace. Only platform admins (`ADMIN_EMAILS`, from then the owner's own Google account, not the shop's) see every workspace, on `/admin`: costs and errors for all, and kie.ai's balance. Same server and the same kie.ai and fal.ai accounts. Not separate copies per shop: a third wouldn't fit the 8 GB server, and merging copies later is slow (both databases number from 1). One of the two job slots will be kept for short jobs (owner, 25 Dec 2026): preparations then run one at a time, about 20 hours for 200 photos, and never hold up renders, picks or Save. Each shop can have its own monthly AI spending cap, a different amount for each, changed at any time (owner, 25 Dec 2026). Nothing built yet.
- **Workspaces, step 2: sign-in, members and Settings** (built 27 Dec 2026, [report](reports/workspaces-step-2.md)). `ADMIN_EMAILS` now means **platform admin**: on `/admin` they make workspaces and add members, and open any workspace. A member signs in to their own alone. Each workspace sets its own library folder (picked, shared with the app's address, checked, and confirmed when it replaces one), shop names, review designs, and what its Shopify drafts claim; a shop that has set no claims has none on its drafts. A tab left open on another workspace is told to reload and changes nothing. Photos outside "For murals", "For patterns" and "Universal" are no longer taken in, as they could never be picked.
- **Workspaces, step 3: costs, errors and the rest of `/admin`** (live since 28 Dec 2026, [report](reports/workspaces-step-3.md)). A workspace sees only its own spending and errors, the errors in plain words. kie.ai's balance, disk space, the live version, the AI models and the errors no workspace caused are on `/admin` alone, with every workspace's costs side by side and errors in full. There, each workspace can have a monthly AI spending cap, be paused, and get its measuring-guide templates (Funky's no longer come from the code at each start). At the cap, or in a pause, a queued preparation puts its room back exactly as it was, with one alert for the batch (`api/limits.py`). One of the server's two job slots takes only short jobs (`worker/pool.py`; owner, 25 Dec 2026).
- **Shopify drafts on Save** (owner, 18 Dec 2026: "i want to save images for shopify to folder + straight to shopify as draft product"; "save do both"). Save keeps putting the files in Drive and then makes a draft product in the shop's Shopify store, filled in as far as possible: variants, prices and the rest copied from a model product per kind (19 Dec 2026: the latest of each, EV181 for murals and EV164 for patterns), and the text written by the chat model (the owner suggested Gemini Helium, not on kie.ai on 18 Dec 2026): title, description, SEO, short description, subtitle and alt texts, with colour, theme and tags picked only from the shop's own lists (19 Dec 2026: every relevant tag the shop has, also one no collection uses yet; never a new one). The images (19 Dec 2026): the first room, the design on its own (a mural's whole design, a pattern's one repeat, not tiled; always WebP, 2048 px on the long side; saved to Drive too, as `Shopify/00-design.webp`), the materials guide (one file in the shop's Files, attached, never uploaded again), the measuring guide, then the other rooms. On every product the app sets the same application methods (Peel & stick, Pre-pasted, Vinyl, Traditional and Requires paste), materials (Polyester, Vinyl, Paper) and sustainability (Responsibly sourced), from the values the shop has (owner, 19 Dec 2026); mural titles say Mural, pattern titles never say Pattern (19 Dec 2026). The text follows new listing rules, researched and approved on 19 Dec 2026 ([report](reports/shopify-listing-rules-2026-12-19.md); the old ListingGen rules are out of date): US English everywhere (owner: "it is us shop. must be US spelling everywhere"), no SKU in the URL (owner, the same day: "drop sku"), and the chat model sees the design's preview (at most 1024 px), as its stored description is too thin to write from. Same rule as Drive (owner): nothing goes to Shopify before Save, and the app never deletes or overwrites anything there, except the model product's values on a draft it has just copied (19 Dec 2026: the shop's old n8n flow showed colour, theme, short description, subtitle and tags are per design); a later Save adds new images to the same draft. A separate plan, not a phase: [SHOPIFY_PLAN.md](SHOPIFY_PLAN.md). On 19 Dec 2026 the app was set up in Shopify (the live shop and a dev store) and the live shop read through its API ([report](reports/shopify-shop-read-2026-12-19.md)). **Step 1 built the same day ([report](reports/shopify-step-1.md)):** Settings › Shopify (the app's client ID and secret, stored encrypted; the two model products; the materials guide; Check), and the Shopify step of Save (`api/shopify_draft.py`), run after Drive, each stage recorded in `shopify_json` so Save again finishes only what's missing and never makes a second draft. A product gets a draft when its Drive folder is made while Shopify is connected, as with the measuring guides: one saved before never gets one, so a product already in the shop isn't made twice (Claude's default, 19 Dec 2026). Every Save also adds the design on its own to Drive (`Shopify/00-design.webp`) until it's there, whenever the product was made. **Step 2 built the same day ([report](reports/shopify-step-2.md)):** the text (`api/shopify_text.py`), written by the models in `AI_COPY_MODEL` (Hydrogen: owner, 19 Dec 2026; then Neon if it fails) from the design's preview and what the app knows. Code puts right US spelling and small things, checks the listing rules, asks once more when a check fails, then cuts or drops what's still wrong and makes the draft anyway. The URL is made by the code, and a later Save's new rooms get their alt texts from a small call of their own. Helium isn't on kie.ai, and 3.8 Flash (owner, 19 Dec 2026: "it is good and cheap") and Argon refused every call that day, so the samples were Hydrogen, Carbon and Neon. On the dev store a copy keeps the model's category, template, metafields, stock, manual collections (so the draft is taken out of them) and sales channels (shown as unpublished while it's a draft, live on them once made Active). **Faster, cheaper and truer text** (owner, 19 Dec 2026, [plan](reports/shopify-improvements-2026-12-19.md), Step 1, [report](reports/shopify-improvements-step-1.md)): the text is written in the background as soon as the rooms are picked, on the chat model's `low` thinking (about half the cost; the owner compared them side by side), and kept in the app until Save. A room's alt text is one of the design's 4 or 5 short names plus the room's own ending ("behind a cream sofa in a living room"), written once per library room from its bare wall as the Shopify square shows it (`api/alt_tails.py`), because alt texts written from the whole photo's description named things the square cuts out. The chat model still never sees the design on a wall. A design uploaded and never saved now costs its text too, 0.4–1.5 cents.

### 2.3 Architecture decisions (Nov 2026)
- **Deterministic rendering.** Code places the design: warp, tile or crop, lit by the room's own light map. Generative AI never touches design pixels.
- **AI is used for:** choosing mockups (vision model); preparing room photos once per mockup (SAM 3 wall masks, removing wall art, plain-wall plates, upscaling, key-colour wall masks since 8 Dec 2026); and optionally generating empty rooms to fill library gaps. Every AI-prepared room is checked before it's used.
- **Hosting on Elestio:** one VM (CI/CD target) deployed from GitHub, plus managed PostgreSQL.
- **Google Cloud** is used only for Drive access, Google sign-in and the Picker API (since 7 Dec 2026, §2.2). Nothing is hosted there.
- **SAM 3 via fal.ai** for wall segmentation (Roboflow until 7 Dec 2026, §2.2). **kie.ai** for vision (a Gemini Flash chat model) and for room-photo edits (Nano Banana); it replaced the direct Gemini API on 7 Dec 2026 (§2.2).
- **Web:** Next.js + HeroUI v3, with HeroUI Pro since 9 Dec 2026 (the owner's stack). **API and engine:** Python, FastAPI and OpenCV.
- **Built** by Claude Code in the owner's Antigravity IDE, because the owner's machine can reach all the external services.

---

## 3. How it works

```
EVERY PRODUCT (about 20 s)
  Upload design ──► AI picks 10 ──► Render 10 (code) ──► Review in app ──► Save to Drive
  (pattern/mural,    (slots, style,   (exact pixels,       (approve, swap,    (Etsy + Shopify
   size in inches,    theme, colour)   true scale, room     nudge, crop)       versions)
   SKU, name)                          lighting)

ONCE PER MOCKUP (background, seconds)
  New file in "Mockups for Banana" ──► Auto-prepare ──► Quality gate ──► In library (Ready)
                                       (plate, SAM 3,    (Ready / Needs a
                                        geometry, scale,  fix / Excluded,
                                        light map,        checkerboard
                                        description)      preview)
```

**Principle:** AI decides *which* mockups to use and prepares *the room* once. Code places *the design*.

---

## 4. Architecture

### 4.1 Components

| Part | Job | Runs on |
|---|---|---|
| `web` | UI: sign-in, upload, review, history, admin (library, fixer, settings, users), Drive connection | Next.js + HeroUI container on the Elestio VM |
| `api` | REST API; owns the database; Drive I/O; orchestrates jobs | Python 3.15 FastAPI container, same VM |
| `worker` | Background jobs: mockup preparation, selection, renders, exports, Drive sync and save | Python RQ workers (one per CPU), same VM |
| `ai` | The Shopify text and the photos' alt-text endings, one job at a time (§4.6) | One Python RQ worker, same VM |
| `redis` | Job queue | Container, same VM |
| PostgreSQL | All records | Elestio managed service, daily backups |
| Files | Originals, plates, templates, renders, exports | VM disk volume `/data` (`DATA_DIR`) |
| Wall segmentation | SAM 3, text prompts ("wall", plus objects to protect) | fal.ai (`fal-ai/sam-3/image`), one text prompt per request |
| Vision model | Mockup and design descriptions, selection reasoning, clean-plate checks | kie.ai: a Gemini chat model with image input (default Gemini 4 Hydrogen, `gemini-4-hydrogen`, with Gemini 3.6 Flash, `gemini-3-6-flash`, and Gemini 4 Neon, `gemini-4-neon`, as fallbacks; §2.2), through the AI provider interface (§4.8) |
| Image model | Clean plates (remove wallpaper, art, text, logos from the target wall), optional upscaling, optional gap-filling rooms | kie.ai: Nano Banana 2.1 (`nano-banana-2-1`), or Nano Banana 2 (`nano-banana-2`) at 4K for upscaling, through the AI provider interface (§4.8). Nano Banana 2.1 also offers 4K at half the price; compare in Phase 1 |
| Google Cloud project | Drive API, OAuth clients (sign-in and Drive connection), Picker API key | No hosting |
| Code and deploys | Source, CI (the build gate), auto-deploy from `production` | Private GitHub repo → GitHub Actions → Elestio CI/CD pipeline |

### 4.2 Deployment on Elestio
- A **CI/CD target** is a dedicated VM. This app's is Hetzner, **Nuremberg (Germany)**, LARGE-4C-8G (resized from MEDIUM-2C-4G, 8 Dec 2026), IPv4 188.245.216.20, created with the pipeline on 8 Dec 2026 (§2.2). It can be resized later (Elestio supports 1 CPU/2 GB up to 48 CPU/256 GB).
- A **pipeline** links the GitHub repo to that VM. Each push to `main` builds and deploys. Environment variables are set on the pipeline.
- Elestio's reverse proxy targets **`172.17.0.1`** (the Docker bridge) on the host port of the Compose binding, so services bind to `172.17.0.1:PORT` (`BIND_IP`) rather than `0.0.0.0`, which also keeps them off the public IP. Proxy row: HTTPS 443 → HTTP 172.17.0.1:3000. (Elestio's docs say to leave the proxy's target IP at 172.17.0.1; they don't say "bind to" in so many words.) Custom domains get SSL automatically once the DNS A record points at the VM.
- PostgreSQL is a separate Elestio service in the same region, with daily backups.
- **Pipeline type: Full Stack → Docker Compose** (8 Dec 2026), branch `production` (was `main` until the build gate, 9 Dec 2026, below), root `/`. Elestio writes the pipeline's environment variables to `.env` in the project folder (`/opt/app/<pipeline-name>/`) and runs `docker-compose build`, then `docker-compose --env-file .env up -d --build`, so `env_file: .env` and `${BIND_IP}` both work. No install command or life-cycle scripts. Compose volumes should use relative paths (`./data:/data`) so they sit in the pipeline folder and are included in Elestio's backups. The api container also mounts the checkout's `./.git` read-only at `/git`, so `/admin` can show which commit is live (10 Dec 2026).
- **Build gate** (owner, 9 Dec 2026, after asking what happens when a deploy's build fails: Elestio stops the whole stack on each deploy, so a failed build could leave the app down). Every push to `main` runs `.github/workflows/gate.yml` on GitHub Actions: ruff and pytest, the tests that use a database again on Postgres (since workspaces step 1), and `docker compose build` as Elestio runs it (with `HEROUI_AUTH_TOKEN` from the repo's Actions secrets). When all pass it fast-forwards the `production` branch to that commit, and Elestio deploys `production`. A failed gate never reaches the server: the live app keeps the last good build. A newer push cancels an older run, so only the newest commit is promoted. Docs-only pushes (`docs/**`, `*.md`) don't run it. About 17 minutes from push to live since workspaces step 1 (the tests run twice), within the free 2,000 Actions minutes a month for a private repo. Check a run under the repo's **Actions** tab; `git ls-remote origin production` shows what's deployed.

### 4.3 Repo layout (proposed)
```
wallpaper-mockup-generator/
  PLAN.md  CLAUDE.md  README.md
  docs/            HANDOVER.md  RENDER_ENGINE.md  MANUAL_PROCESS.md  reports/phase-N.md  decisions.md
  reference/       wall_mockup_demo.py  demo_mockup.png  demo_design.jpg  demo_result.jpg
  api/             FastAPI app, SQLAlchemy models, Alembic migrations, Drive client, auth checks
  engine/          Python package: prep/ (plate, segment, geometry, scale, light, alpha, confidence,
                   describe), render/ (mural, pattern, light, composite), exports/, qa/,
                   ai/ (provider interface: kie, google; §4.8)
  worker/          RQ job definitions (import engine + api services)
  web/             Next.js app (App Router, TypeScript strict, HeroUI v3 + Pro, Auth.js)
  tests/           unit tests, golden tests, fixtures
  scripts/         testset runner, contact-sheet builder, one-off tools
  docker-compose.yml  docker-compose.local.yml (local: postgres)  .env.example  Makefile
  secrets/         (git-ignored) drive-sa.json
```
The API owns the database; the web app never talks to Postgres directly. The web app calls the API server-side with an internal service token and passes the signed-in user's email. The API checks the user's role.

### 4.4 Data model (as built through Phase 4, and workspaces step 3)
**Workspaces** (migration 0009, [WORKSPACES_PLAN.md](WORKSPACES_PLAN.md)): every table below but `workspaces` has a `workspace_id`, filled in and filtered by the session (`api/db.py`: `session(ws)`). Mockups, products, renders and alerts also have a `number`, counted per workspace from 1 and never used twice: it's the only one the browser sees. `id` is internal (folders on disk, jobs, links between tables). Funky is workspace 1, and its records from before have their id as their number.
```
workspaces       id, name, tag (random; in its image addresses, and what the web app knows it by), library_folder_id, library_folder_name,
                 new_folder_id, new_folder_name (picked to replace it, unused until checked and confirmed), etsy_shop_name, shopify_shop_name,
                 spending_cap_usd (a month, on AI; none: no limit), paused (api/limits.py), last_mockup, last_product, last_render, last_alert, created_at
users            id, workspace_id, email (unique), name, role [admin|operator], active, created_at      -- a workspace's members, the address in lower case; one taken out stays with active off. ADMIN_EMAILS aren't here unless they're members too
settings         workspace_id, key, value_json        -- pattern_repeat_in=28, auto_prepare, export_format, shopify_claims (what the shop says on every draft: api/shopify_claims.py; none until it's set) (ceiling_ft dropped 10 Dec 2026: never read)
mockups          id, number, drive_file_id (unique in a workspace), drive_md5, name, width, height, in_drive,
                 state [new|preparing|ready|needs_fix|excluded|failed], confidence, issues_json,
                 descriptor_json (incl. room, subjects, and shopify_crops: the default Shopify squares and their alt-text endings), metrics_json, template_dir, thumb_path,
                 plate_kind [original|clean|upscaled|generated], template_version, prepared_at, error,
                 stopped [budget|paused] (why the last preparation was stopped before it changed anything),
                 approved_by, approved_at, excluded_by, excluded_at, exclude_reason,
                 fix_json, fixed_by, fixed_at, created_at, updated_at
products         id, number, sku, name, kind [pattern|mural], repeat_in, design_file, design_w, design_h (as turned),
                 rotation [0|90|180|270, clockwise], design_json (descriptor), gaps_json, status [selecting|rendering|review|saving|saved|failed], error,
                 drive_json (folder_id, folder_name, etsy, shopify),
                 guides_json (the measuring guides, per platform: name, size, bytes, drive_file_id),
                 design_export_json (the design on its own, `Shopify/00-design.webp`: name, size, bytes, drive_file_id),
                 shopify_json (the Shopify draft: the text (its meta description without the shop's ending, added at Save), there before Save and without a store until then; store, product_id, handle, stages done, media by slot, placed,
                 lead, status, left_alone, error; SHOPIFY_PLAN.md), created_by, created_at, updated_at,
                 saved_by, saved_at, cleared_at (images and design file cleared, api/cleanup.py)
renders          id, number, product_id, slot, need, label, mockup_id, room_type, crop [detail], gap, reason, score,
                 alternatives_json, status [queued|rendering|done|failed|qa_failed|empty], version,
                 params_json (offset_x_in, offset_y_in, repeat_in, close_up, etsy_shape, crops, default_crops, shopify_alt_tail: the ending of a Shopify square that isn't the room's default),
                 placement_json, qa_json, error, decision [pending|approved|rejected],
                 exports_json (per platform: name, box, size, bytes, drive_file_id), updated_at
drive_connection (one a workspace) id, google_email, refresh_token_enc, output_folder_id, output_folder_name, connected_by, connected_at
shopify_connection (one a workspace) id, store, client_id, client_secret_enc, shop_name, models_json (per kind: id, title, handle, sku),
                 materials_json (id, name, url), check_json, checked_at, connected_by, connected_at   -- SHOPIFY_PLAN.md
audit_log        id, user_email, action, entity, entity_id, data_json, at
ai_calls         id, at, provider [kie|fal], kind [chat|image|segment], model, credits, cost_usd,
                 purpose [prepare|product|other|estimate], mockup_id, product_id, ref, estimated   -- Costs page (§2.2)
alerts           id, number, kind [job|api|web|stuck|disk|limit], key, title, message, detail, link, count, first_at, last_at,
                 seen_at          -- the bell in the top bar (§2.2); no workspace: on /admin alone (low disk, the web app's own errors)
```
The first cut's `designs` and `exports` tables were folded into `products` and `renders` (§2.2).

### 4.5 API sketch
Every call but `/health` and `POST /alerts` needs the signed-in address (`X-User-Email`), which decides the workspace: a member's own (`users`); for a platform admin (`ADMIN_EMAILS`) the one they have open (`X-Workspace`, its tag, from a cookie), else the one they're a member of. Anyone else is refused, and `X-Refused` says why: `no-access` or `paused` (403), `none-open` (409, a platform admin with no workspace open). **Whatever changes something also sends the workspace its page was opened in (`X-Tab`)**, and is refused (`other-open`, 409) when that's not the one open now; a page that refreshes itself asks first (`GET /me`). `{id}` and every id in a body or an answer is the record's **number** in that workspace; another workspace's record is "not found". Image addresses carry the workspace's tag (`?w=`): another's answers "not found" and isn't kept; none at all means Funky's, from before workspaces.
```
GET  /health
GET  /me                         who's signed in, whether a platform admin, their workspace {tag, name}; for a platform admin every workspace, and how many
                                 errors no workspace caused are unread
GET  /setup                      how far the workspace's setting up has got: drive, output, library, shopify, photos, approved, products
GET  /admin/workspaces           platform admins only ("not found" for anyone else): each workspace, its members, its setup, this month's spending, its cap, its guide templates
POST /admin/workspaces           {name}: a new one; PUT /admin/workspaces/{tag} {name} renames it
POST /admin/workspaces/{tag}/members  {email}; DELETE …/members/{email} takes one out, refused at their next request
PUT  /admin/workspaces/{tag}/cap {usd}: the most it may spend on AI in a month; null: no limit
PUT  /admin/workspaces/{tag}/pause  {paused}
PUT  /admin/workspaces/{tag}/guides/{etsy|shopify}   body: the measuring-guide template, checked (2500 px square, see-through walls); DELETE takes it out
GET  /admin/costs?period=        every workspace's spending side by side, the total, kie.ai's balance
GET  /admin/errors?of=&limit=    errors in full with their workspace: everyone's, one's (of = its tag) or the server's own (of = server; negative ids)
POST /admin/errors/seen          {ids}: mark those of the server's own read
GET  /admin/server               live commit, AI models, disk space, how clearing the cache goes
POST /admin/cache/clear          delete the cached edited photos that a room's record has too, in the background
POST /products?kind=&sku=&name=&filename=&repeat_in=&rotation=   body: the design file -> product; queues select + renders
GET  /products?q=                history
GET  /products/{id}              product, renders (with crops, swap choices, exports, soft mark), resolution warning and level, gaps, the Shopify draft (link, error, work left)
GET  /products/{id}/files/{name} a slot's preview or full-size view
GET  /products/{id}/design       the design at most 1024 px, for the product page's thumbnail (display only)
GET  /products/{id}/thumb        the design at most 640 px, for the Products list and grid (display only)
GET  /products/{id}/guide/{shop}  the shop's measuring guide (etsy or shopify) at 1200 px, made on first request
POST /choose                     {kind, image: base64, at most 1024 px} -> design descriptor + 10 picks   (Phase 3)
POST /renders/{id}/decision      {decision: approved|rejected|pending}
POST /renders/{id}/swap          {mockup_id}: one of the slot's choices
GET  /renders/{id}/choices       Swap's candidate rooms for the slot, best first: the best 5, or with ?all=true every one
POST /renders/{id}/try           {mockup_ids}: make candidates' previews with the design (the slot doesn't change)
POST /renders/{id}/adjust        {offset:[x,y]} | {repeat_in} | {etsy_shape} | {crop:{platform,x,y}}
POST /renders/{id}/full          the slot's frame at the plate's resolution ("Full size")
POST /products/{id}/approve-all
POST /products/{id}/rename       {sku, name}: until Save has made the Drive folder they name
POST /products/{id}/save         queues Save: exports, Drive folders, uploads (only now does anything reach Drive), then the Shopify draft; again for images approved since, or for Shopify work left. An approved image whose room changed in the library since goes back to review instead, and nothing is saved
POST /products/{id}/shopify/look  asks Shopify whether the finished draft is still there (a read), as the product page opens: {changed}
GET  /mockups?state=             admin library, with counts by state; a preparing mockup's job and start (Phase 2)
GET  /mockups/{id}               issues, descriptor, metrics, fix, corners, preview files
GET  /mockups/{id}/files/{name}  preview images (checkerboard, plate, original, mask, thumbs; grid thumbs made on request)
POST /mockups/{id}/approve       Ready only
POST /mockups/{id}/size-ok       the estimated size looks right on the renders: Ready, if nothing else is wrong
POST /mockups/{id}/room-ok       the AI copy shows the same room as the photo: that issue is accepted; Ready, if nothing else is wrong
POST /mockups/{id}/exclude       {reason}
POST /mockups/{id}/prepare       prepare (again), from its record; {new_plate: true} cleans the photo again (paid). What needs new AI answers, here and
                                 below, is refused (409) at the spending cap, as are POST /products, /products/{id}/retry and /choose; in a paused
                                 workspace these, the sync and Save are
POST /mockups/{id}/fix           {corners?:[[x,y]x4], ceiling_in?, strokes?:[{mode,r,points}], reset?}
                                 shares of the plate; corners and ceiling replace, strokes add; then re-prepare
POST /mockups/prepare            {ids} or {limit}: the next new mockups by name (the library sends the ids shown)
POST /mockups/sync               pull from the workspace's library folder now (also every 15 min); waits up to 20 s for what changed
GET  /library/gaps               per folder: what a set of 10 needs against the approved rooms, how often the latest
                                 products got the next best there, photos to review and not prepared  (Library › Gaps)
GET  /costs?period=              month | last_month | 30d | all: AI spend by provider, per day, by purpose and by model; unit costs, activity
GET  /alerts?limit=              the workspace's errors under the bell, in plain words, newest first, and the unread count (limit=0: the count alone)
POST /alerts/seen                {ids}: mark those read, when a member looks
POST /alerts                     a web server error {key, title, message, detail, link} (web/instrumentation.ts)
GET|PUT /settings                pattern_repeat_in, auto_prepare, export_format, etsy_shop_name, shopify_shop_name
GET  /library/folder             the library folder, one picked to replace it, and the address to share it with
POST /library/folder             {folder_id}: picked in Google Picker, checked with the workspace's own connection; waits, unused. DELETE forgets it
POST /library/check              read it with the service account: photos per subfolder, how many outside them, prepared mockups that would go;
                                 a workspace's first folder becomes its library here
POST /library/confirm            {folder_id, leaving}: it becomes the library; refused when more would go than the shop was told
GET  /review-designs             the designs rooms are shown with, by kind; POST /review-designs/{kind}?filename= (body: the file), GET and DELETE …/{kind}/{name}
GET  /about                      Settings' read-only facts: slot plan, export sizes, ceiling, clean-up
GET  /drive                      the connection: configured, connected, email, output folder
POST /drive/oauth                {code, redirect_uri}: the API swaps Google's code for a refresh token (stored encrypted)
POST /drive/token                a short-lived drive.file access token for Google Picker
POST /drive/folder               {folder_id}: the picked output folder, checked that files can be added to it
DELETE /drive                    forget the connection (nothing changes in Drive)
GET  /shopify                    Settings › Shopify: store, client ID, model products, materials guide, last Check (never the secret)
PUT  /shopify                    {store, client_id, client_secret?, mural_model, pattern_model, materials}: saved only when Check
                                 reaches the store and finds both models and the guide; an empty secret keeps the stored one
POST /shopify/check              check the stored connection again (reads only)
DELETE /shopify                  forget the connection (nothing changes in Shopify)
GET|PUT /shopify/claims          what the shop says on every draft: methods, materials, sustainability, meta description's ending, stock, tags,
                                 the measuring guide's alt text, spelling
GET  /shopify/lists              what the store has to choose from for them: its category fields' entries and its tags
```

### 4.6 Jobs
Every job is given its workspace (`workspace`) and carries the shop's own number of its mockup or product, for its error (api/queue.py); it opens the database, and uses the library folder, saved AI answers, Drive and Shopify connections, of that workspace alone (worker/jobs.py `of_workspace`). One without a workspace is refused.
The workers (`worker/pool.py`): `WORKERS` of them, one taking only `default` when there are two or more, the others `default` and `prepare`; `ai` has one of its own.
**The spending cap and a pause** (`api/limits.py`) are checked as a job starts. A preparation carries what queuing it overwrote (`was`) and whether it needs new AI answers (`paid`). A paid one stops at the cap before anything is thrown away. One that replays its record (a fix, Prepare again, an engine update) isn't checked for the cap but asks before each paid call (`allow` in the AI clients), and stops at the first it would need, before its new files go in. Either way the mockup goes back to `was`, with why in `stopped`, and the batch makes one alert. At the cap a sync leaves new photos as Not prepared, with one alert, and leaves alone the engine updates that stopped until there's budget. A pause also stops picks, the sync, thumbnails, background texts and a Save that hasn't started; renders and Swap previews already asked for are made.
`sync_all` (every 15 min) and `clean_up_all` (daily at 03:30 UTC) start one `sync_drive` or `clean_up` per workspace, so one shop's failure never stops another's and is told to that shop. `describe_rooms` is queued per workspace as the API starts.
`watch` (every minute; queue `default`), across the workspaces: new failed jobs, stuck products and low disk become alerts, each in its own workspace (§2.2, api/alerts.py). Tries again after 5 and 20 seconds when the database connection drops.
`clean_up` (from `clean_up_all`; queue `default`): products last saved or changed over 30 days ago lose their images and design file (§2.2, api/cleanup.py).
`thumbnails` (from a sync; queue `default`): the Drive photos not prepared yet, 10 at a time, each batch queuing the next, so a new library's never hold up a render.
`sync_drive` (from `sync_all`, or Sync with Drive; queue `default`) → `prepare(mockup_id)` (queue `prepare`) → admin gate. Sync records new, changed and removed files and queues new files (when `auto_prepare` is on), changed files that had been prepared, and templates of an older `template_version` (worker/jobs.py, api/library.py). With the AI service down, `prepare` goes back to wait and is tried again after 1, 5 and 15 minutes (§2.2).
`create_product` → `select_mockups(product_id)` → 10 × `render(render_id)` in parallel → `qa(render_id)` → status `review`. With Shopify connected, the pick also queues `write_text`.
`write_text(product_id)` (queue `ai`, job id `shopify-text-<id>`): the Shopify text, kept in `shopify_json` with no store set, so nothing reaches Shopify before Save. It reads the shop's lists and titles, and must differ from the shop's products and the app's other unsaved texts. Save checks that again before it makes the draft, and asks for another by name if one was taken. If the job is running, Save waits for it (10 minutes at most); if it hasn't started, failed or was killed, Save writes the text itself.
`describe_squares(product_id)` (queue `ai`): an alt-text ending for each Shopify square that has none, after `write_text` and when a Shopify frame is dragged. Save does what's still missing.
`describe_rooms` (queue `ai`, queued each time the API starts): the endings of approved rooms prepared before 19 Dec 2026; nothing to do once they're all there. A room prepared since gets them in `prepare`.
`save_product(product_id)` → `export(render_id)` for each approved render → Drive upload → the Shopify step (`api/shopify_draft.py`: take the text written by `write_text`, or write it (`api/shopify_text.py`), copy the model as a draft, set its values, upload and order the images), for a product whose Drive folder was made while Shopify was connected. A Shopify failure leaves the product saved, with what's left for Save again.
`try_room(render_id, mockup_id)` (queue `default`): a candidate room's 1600 px preview with the product's design for Swap, written once as `renders/<id>/try-<render>-<mockup>-<repeat>.jpg`.

### 4.7 Environment variables (`.env.example`)
In the real file, comments sit on their own lines: Docker Compose reads `KEY=  # note` as the value.
```
DATA_DIR=/data
DATABASE_URL=postgresql://...
REDIS_URL=redis://redis:6379/0
BIND_IP=127.0.0.1              # 172.17.0.1 on Elestio
WORKERS=1                      # jobs at a time: 1 by default, 2 on the 8 GB server (set on Elestio), one of them for short jobs only
APP_ENCRYPTION_KEY=            # encrypts the stored Drive refresh token
INTERNAL_API_TOKEN=            # web -> api
ADMIN_EMAILS=                  # the platform admins' Google accounts (comma-separated; §2.2): they open any workspace, and /admin. Members are added there. Needed locally as well: behind the password, calls are made as the first one
WEB_PASSWORD=                  # basic auth for the whole web app while sign-in is off (AUTH_SECRET empty)
AI_PROVIDER=kie                # kie | google (§4.8)
KIE_API_KEY=
AI_VISION_MODEL=gemini-4-hydrogen,gemini-3-6-flash,gemini-4-neon  # tried in order (§2.2)
AI_COPY_MODEL=gemini-4-hydrogen,gemini-4-neon  # writes the Shopify text and the photos' alt-text endings, tried in order; empty: AI_VISION_MODEL's (§2.2)
AI_IMAGE_MODEL=nano-banana-2-1
FAL_KEY=
GOOGLE_SA_JSON_B64=            # service-account key, base64 (prod); locally use secrets/drive-sa.json
GOOGLE_APPLICATION_CREDENTIALS=secrets/drive-sa.json
MOCKUPS_FOLDER_ID=1FJRUwDHGhvdWez5-w_alauHxK2So2RIQ  # read once, by migration 0009: the folder is the workspace's own from then on
TESTSET_FOLDER_ID=
OUTPUT_FOLDER_ID=1mLa9uywfucy4FDdBKz27Et7X_DeHpXBX
AUTH_URL=https://mockups.example.com
AUTH_SECRET=                   # openssl rand -base64 32; with the Google client it turns sign-in on
AUTH_GOOGLE_ID=
AUTH_GOOGLE_SECRET=
GOOGLE_PICKER_API_KEY=         # browser API key restricted to the Picker API and the app's domain
GOOGLE_CLOUD_PROJECT_NUMBER=   # Picker appId
HEROUI_AUTH_TOKEN=             # HeroUI Pro's CI/CD token: a build secret for the web image only
NEXT_SERVER_ACTIONS_ENCRYPTION_KEY=  # openssl rand -base64 32; a build secret, so pages open over a deploy keep working
```

### 4.8 AI provider interface
All vision- and image-model calls go through one interface in `engine/ai/`. No other module calls a model provider directly.
- `describe(image, schema) -> JSON`: mockup and design descriptors, preparation hints, clean-plate checks.
  A Shopify draft's text too, from the design's preview, with the models in `AI_COPY_MODEL` (`api/shopify_text.py`, SHOPIFY_PLAN.md).
- `ask(prompt, schema) -> JSON`: text only. Rating rooms against a design's descriptor (§6.4) is built on it in `engine/choose.py` (Phase 3; the first cut named it `rate`), and so are the alt texts of rooms added to a draft written before 19 Dec 2026's change.
- Both take an optional `reasoning_effort` (19 Dec 2026): `low` for the Shopify text and alt-text endings. Not given, nothing is sent and the cache key is as it was, so kie.ai's own setting (high) stands: room picking stays there, as `low` changed 1 or 2 of 9 rooms.
- `edit_image(image, instruction, size) -> image`: clean plates and upscaling. Room photos only, never the design.
- `generate_image(prompt, size) -> image`: gap-filling rooms (§6.5).

Every implementation retries with backoff, raises `AIUnavailable` when the fault is the provider's and temporary (`AIError` otherwise), sets timeouts, logs requests without secrets, and caches results by content hash. Each takes a `meter` that receives every paid call with its cost, which the app records for the Costs page (§2.2). `AI_PROVIDER` selects one:
- **`kie`** (default): kie.ai. Image models run as asynchronous tasks: create the task, then poll it with a deadline. A missing or expired result URL counts as a failure and is retried once. Results are downloaded at once into `DATA_DIR`, because kie.ai deletes them after 14 days. Chat models are synchronous; photos go inline as base64, so only image-model inputs are uploaded. Verified in Phase 1 (§14 item 13).
- **`google`**: the Gemini API directly. Not set up: it would need its own API key variable and the Generative Language API enabled in the Google Cloud project.

The image model never receives the design file. The chat model may receive a downscaled copy of the design (at most 1024 px on the long side), for description only.

---

## 5. Mockup preparation and rendering (summary)
The full spec is in `docs/RENDER_ENGINE.md`. Read it before Phase 1.

### 5.1 Template (per mockup, made once)
The template holds:
- the room **plate** (original, clean or upscaled)
- the **target wall**: four corners and a homography to wall inches
- **scale**: px per inch and ceiling height
- a **soft wall mask** (alpha), with objects in front excluded
- the **local wall colour B**
- the **light map S** (linear, paint tint removed)
- protected regions (mirrors, windows)
- crop safe zones
- confidence and issues
- the **descriptor** for selection

### 5.2 Render (per design and mockup, about 1 s on CPU)
- **Mural:** height = wall height and width from the artwork's aspect, unless a size is given. The horizontal offset is chosen to show the most artwork on visible, unblocked wall; the user can nudge it.
- **Pattern:** tiled at the true repeat in inches (default 28 in wide).
- The design is warped onto the wall plane, then lit: `DS = srgb(lin(D) × S)`.
- Composite: `out = I + α·(DS − B)`. This keeps the photo's grain, soft shadows and clean edges.
- Then the automatic QA check runs.

### 5.3 What the demo proved (Nov 2026)
On one real mockup (1856 × 2464, frontal wall with a bed, plant, nightstand and leaning mirror):
- The ceiling, skirting and floor lines were found automatically.
- Scale came out at 697 px per metre. That makes the nightstand about 50 cm and the mirror about 57 cm wide, consistent with a 2.5 m ceiling.
- The wall mask excluded the bed, plant (including the gaps between leaves), lamp and mirror reflection.
- The mural's light gradient matched the room: 0.4–0.6 near the ceiling and on the left, 1.0 in the centre.
- Rendering took about 1.2 s on CPU.
- It took several rounds of hand-tuned colour rules to get the wall mask right. That's why production uses SAM 3 for this step.

### 5.4 Quality gate (decision 6, approved 7 Dec 2026)
- **Ready:** high confidence; the admin approves with one click after a checkerboard preview. Only Ready mockups are selectable.
- **Needs a fix:** medium confidence. The admin page shows the issue, and a 30-second in-app fixer resolves it: drag the four wall corners, brush wall in or out, or set the ceiling height. No Photoshop. (Since 8 Dec 2026 the owner marks and notes instead, and Claude fixes: §2.2.)
- **Excluded:** low confidence or unsupported geometry (curved walls; walls one above the other rather than side by side). The reason is shown; the mockup is never picked.
- **Every render** gets automatic QA. A failure goes back to review with the reason, not to the user as a finished image.
- **No AI-only rendering** of the design, ever. A mockup that can't be prepared is fixed or excluded.
- Thresholds are calibrated on the test set in Phase 1.

---

## 6. Choosing the 10

### 6.1 Mockup descriptor (made once per mockup by the vision model; JSON)
The room descriptor (Phase 3, `engine/choose.py`), described from the **plate**, the room as the listing shows it, so the old wallpaper's themes and colours don't count. It's made at the end of preparation, kept in the mockup's descriptor as `room` and in its record (RENDER_ENGINE §3.1), and made on first use for mockups prepared before Phase 3.
```json
{
  "room_type": "bedroom|living|dining|kids|nursery|office|hall|bathroom|kitchen|other",
  "style": ["japandi","boho","coastal","tropical","scandi","mid-century","modern","traditional", "..."],
  "theme_tags": ["kids","tropical","beach","botanical","luxury","cosy","..."],
  "palette_hex": ["#c9cfc6","#b98a5a","..."],
  "light": "warm|neutral|cool",
  "shot_type": "wide|medium|detail",
  "candid": true,
  "people": 0, "pets": ["dog"],
  "summary": "cosy scandi living room, beige sofa, cat asleep on the rug"
}
```
The vision model doesn't always keep to the enums or the colour format (8 Dec 2026: "dining_room", "medium_shot", "natural daylight", several colours and stray text in one entry), so code maps its words onto them. The first-cut fields `fits` and `wall_type` aren't needed: the Drive folder says mural or pattern (§2.2), and the wall's share of the photo is in the template's metrics.

### 6.2 Design descriptor (per upload; JSON)
```json
{
  "kind": "pattern|mural",
  "subject": "abstract watercolour floral bouquet",
  "style": ["watercolour","abstract","botanical"],
  "theme_tags": ["floral","romantic"],
  "audience": "adult|kids|any",
  "palette_hex": ["#f4b8a4","#e0553f","#8fa79e"],
  "mood": ["soft","calm"],
  "focal": false
}
```
`focal` (murals only, Phase 3): the mural shows a figure, an animal or a building that would look wrong cut in half; false for leaves, flowers, landscapes, abstract and all-over art (§6.3).
The chat model gets a copy of the design at most 1024 px on the long side (CLAUDE.md non-negotiable 1); `POST /choose` refuses anything larger, so the full design never reaches selection. The kind comes from the user, not the model.

### 6.3 Slots (decision 4), in listing order
| Slot | What | Notes |
|---|---|---|
| 1 | Wide room, best overall match | Etsy hero: landscape crop must work well |
| 2 | Wide room, different room type | |
| 3–4 | Detail close-ups | Texture and scale; a detail crop of a wide shot can fill one |
| 5 | With a person | |
| 6 | With a pet | |
| 7 | Candid moment | |
| 8–10 | Rooms themed to the design | Kids' design → kids' room or nursery; tropical → Miami-style or coastal wall; and so on |

Constraints: no mockup twice; no more than 3 of one room type; picks come from the design's own folder ("For murals" or "For patterns") and from "Universal" (§2.2); only selectable mockups (Ready, approved, in Drive); kids' rooms only when the design's audience is kids or any. If no Ready mockup fits a slot, use the next best, mark the slot `gap` and record it in the library-gaps report.

As built (Phase 3): a slot takes a room only when it suits the design, rated at least 0.6 of 1 by the model; otherwise the next best room, marked `gap` (owner, 9 Dec 2026, for the person, pet and candid slots; the same day for every slot, after the folder's only wide room, rated 0.38, became a kids' design's hero). A room that is the only suitable one with a person, a pet or a candid look is kept for that slot rather than taken earlier (a gap never takes it either). Slot 1 prefers landscape and square photos (it's cropped 4:3 for Etsy, §8). When no detail shot is left, one detail slot is a close-up crop of the wide room in slot 1 or 2 (`crop: "detail"`; Phase 4 renders the crop): mostly wallpaper, with some furniture or floor at its lower edge (owner, 9 Dec 2026; `engine/exports.close_up_box`). A mural with a main subject (`focal`) skips walls that would show less than 60% of its artwork, and gets no close-up crop (9 Dec 2026, §2.2). A folder with fewer than 10 rooms leaves the last slots empty, marked `gap`.

### 6.4 Scoring
1. Hard filters: state Ready, `fits[kind]`, audience.
2. Score: style and theme match (the chat model rates every candidate 0–1 against the design descriptor in one text-only call, with a reason and whether the room is themed to the design), palette harmony (each design colour's nearest room colour, ΔE, 1 at a match falling to 0 at ΔE 50), and light suitability (a warm design in warm light, a cool one in cool light). Weights 0.7, 0.2 and 0.1 (Phase 3 starting values).
3. Fill the slots greedily in order, with diversity penalties (0.15 per earlier pick of the same room type).
4. Write a one-line reason per pick for the UI.
5. Cache descriptors; only the design-side calls run per product: one description and one rating, both cached by content.

### 6.5 Library gaps
`GET /library/gaps` lists, per folder, slots and themes with too few selectable mockups (e.g. "pets: 0", "tropical: 1"), from the rooms described so far ("Universal" rooms count in both folders; built in Phase 3; per-product gaps are recorded once products exist, Phase 4). Shown on the Library's **Gaps** tab (10 Dec 2026, §2.2), with how often the folder's latest 20 products got the next best room in each need's slots. Optional, Phase 3: generate empty rooms with Nano Banana (through the AI provider interface, §4.8) from a prompt (e.g. *"bright Miami living room, plain feature wall, dog on sofa, natural light, photo"*). They join the library through the same preparation and quality gate. The design is still placed by code, so fidelity is unaffected.

---

## 7. The app

### 7.1 Roles
- **Member** of a workspace: can do everything in it, and sees no other.
- **Platform admin** (`ADMIN_EMAILS`): makes workspaces, adds members, and opens any of them (`/admin`).

No roles inside a workspace (owner, 10 Dec 2026, §2.2; [WORKSPACES_PLAN.md](WORKSPACES_PLAN.md)). Behind the password, before sign-in is switched on, everyone is the first platform admin.

### 7.2 Screens
1. **Sign in** with Google, for a workspace's members and the platform admins. Every page sends a signed-out visitor here and back afterwards; Sign out is in the account menu at the right of the top bar. Someone whose access has ended, or whose workspace is paused, lands here at their next click, with why, **Use another account** and **Sign out** (workspaces step 2). The top bar has the workspace's name; a platform admin opens another from it.
2. **New product:** drop a design (shown large beside the form on wide screens); turn it in quarter turns if it's sideways (Rotate left, Rotate right); choose pattern or mural; the repeat width in inches for a pattern (default 28; a mural covers each wall); SKU; name. Shows a resolution warning when a typical room would enlarge the design, and a note when a close-up would enlarge it more than 1.5× (§2.2): a pattern below 32 and 43 px per inch at its repeat (a 28 in repeat: 896 and 1204 px wide); a mural below 17 and 26 on a typical 128 × 100 in mural wall (a 3:2 mural: 1700 and 2600 px high). Worded as the file's size in px against the size needed.
3. **Progress:** live status per slot (selecting → rendering → QA). While rooms are picked, 10 placeholder cards with a halftone wave; then each slot shows its bare room under the wave, and its render is hung over it in drops as it lands (§2.2). A status line with the time so far. If picking the rooms fails (the vision model unreachable), the error shows with **Try again**, which picks afresh (owner, 11 Dec 2026).
4. **Review grid:** the 10 renders in slot order, each with its slot label and room (the AI's reason on hover), "Soft" where its exports stretch the design more than 1.5× (§2.2), under a compact header with the design's thumbnail (§2.2) and a pencil to edit the SKU and name until Save makes the Drive folder. Clicking a render opens the full-screen viewer: zoom and pan (the full-size render once zoomed past the preview), the slots in turn, Approve and Reject, the tools below (in popovers), and Whole | Etsy | Shopify (the export's frame, dragged to reposition it; Etsy's shape beside it). Per image:
   - **Approve** or **Reject**
   - **Swap room** (in the viewer: a strip of candidate rooms, the current one first, then the best 5 for the slot and Show all with room-type filters; the one looked at shows big with the design on it, made in 1–3 s; Use this room or Keep current; the card's button opens the viewer like this)
   - **Move mural** (drag or arrows, in inches)
   - **Pattern scale** (exact repeat in inches, or ±10%)
   - **Frames** (in the viewer on Etsy or Shopify: drag the frame to reposition it; Etsy shape 4:3, 3:4 or square, except slot 1, which is always 4:3; the card's button opens the viewer on Etsy)
   - **Full size** at 100%. One that fails shows under the bell, its button says "Full size failed: try again", and the viewer zoomed in says "Full size failed" (11 Dec 2026: the button and the page's refresh used to wait for it for good, as they did after the slot changed; 12 Dec 2026: the viewer's spinner still did). A slot whose room was removed from the library can't be shown at full size.

   After the 10, the two "How to measure your wall" images, to look at only: the first Save adds them (§2.2).

   Per product: **Approve all** and **Save to Drive**; after Save, the images in Drive are fixed ("Saved") and Save runs again for the images approved since, into the same folder (§2.2). With Shopify connected, **Draft in Shopify** opens the product's draft in the Shopify admin (kept after the 30-day clean-up), and Save is offered as **Save to Shopify** when only the draft is left to finish, or **Make it again** when the draft was deleted in Shopify; what the draft's text still gets wrong by the listing rules is listed at the top of the page (27 Dec 2026; SHOPIFY_PLAN.md).
5. **Products (history):** every product with its design's thumbnail, as a list (sortable by SKU, approved and date) or a grid; status tabs, Murals / Patterns and a search by SKU or name; an icon opens each saved product's Drive folder (§2.2). A product cleared after 30 days (§2.2) stays listed; one never saved shows as "Cleared", outside In review.
6. **Admin, library:** mockups by state (To review, Approved, Excluded, Not prepared; Preparing and Failed while they hold any) and folder. Each card shows the room on its folder's review design and what keeps it out of use, with **Approve** and **Exclude** while it's to review. Auto-prepare (asks first when it would also prepare the photos already listed), Sync with Drive (says what changed), and Prepare the next N, with the cost (§2.2); on the Failed tab the same control prepares them again (11 Dec 2026, after kie.ai's outage failed a library run). A **Gaps** tab: what each folder's approved rooms can't supply for a set of 10 (§6.5). The mockup's page has the checkerboard, the issues, the descriptor and the same buttons. Previous and Next (← →) step through the list it was opened from, and Approve or Exclude moves on to the next one to review (§2.2).
7. **Admin, fixer:** drag the four wall corners; brush wall in or out, freehand or in straight lines; zoom and move the photo, in Corners also past its edges; set the ceiling height; re-prepare (§2.2).
8. **Settings**, each workspace's own: **Connect Drive** (OAuth + Picker; Disconnect asks first), **Library** (the folder: pick, share with the app's address, Check, and confirm when it replaces one), **Shops** (the names it sells under), **On every Shopify draft** (what it claims), **Review designs**, **Shopify** (the app's store, client ID and secret, the mural and pattern model products, the materials guide; Check, Edit, Disconnect; SHOPIFY_PLAN.md), defaults (the pattern repeat can change; the ceiling height is shown), export sizes and the format (WebP or JPG), the 30-day clean-up (§2.2), and the slot plan (§2.2). Members are added on `/admin`, which also has the live version, AI models and disk space (workspaces step 3). The library-gaps report is on the Library's Gaps tab.
9. **Costs:** what the app spent on AI in a period (This month, Last month, Last 30 days, All time): the total, kie.ai and fal.ai (kie.ai's balance is on `/admin`, workspaces step 3); spend per day by provider; what it went on (preparing mockups, products, the estimate before recording began); unit costs (per prepared mockup, per product, per saved image); activity (mockups prepared, products made, images saved); what each service is used for (on hover); a Details drawer with the spend by model and image size and how it's counted (§2.2).
10. **Errors** (the bell in the top bar, on every screen but sign-in): the unread count; a panel lists what went wrong, newest first, in plain words, with Open, and marks it read (§2.2). A platform admin's look leaves them unread for the members. The technical details, and the errors no workspace caused, are on `/admin` (workspaces step 3).
11. **Admin** (`/admin`, platform admins only; workspaces steps 2 and 3), four tabs:
   - **Workspaces:** a card for each, with its members (add, take out), how far its setting up has got, this month's AI spending and its limit (**Set a limit**), its measuring-guide templates (**Upload**), **Pause** and Resume, Rename, and **Open**, which shows it as its members see it. New workspace. A platform admin with none open lands here. What they do in a workspace shows there as "Admin".
   - **Costs:** every workspace's spending side by side in a period, the total, and kie.ai's balance.
   - **Errors:** everyone's in full, each labelled with its workspace, or one workspace's, or the server's own, with **Open**, which opens that workspace on the page it's about. A red dot on the workspace switch in the top bar says the server has new ones; showing them here marks them read.
   - **Server:** the live version, the AI models, the disk space, and **Clear cache** (owner, 28 Dec 2026): deletes the edited photos in the cache that a room's own record has byte for byte (`api/saved_twice.py`), as one job among the preparations, ahead of those waiting.

### 7.3 Statuses
Product: `selecting → rendering → review → saving → saved` (or `failed`); a saved product's images not yet in Drive can still change, and Save takes it `saved → saving → saved` again. Render: `queued → done | failed | qa_failed`; decision `pending | approved | rejected`. 30 days after its last Save or change a product is cleared (`cleared_at`, §2.2): read-only, whatever its status.
**Nothing is written to Drive before Save.** The app never deletes or overwrites anything in Drive.

---

## 8. Exports (decision 3)

| Platform | Size | Shape | Format |
|---|---|---|---|
| Etsy, landscape | 3000 × 2250 px | 4:3 | sRGB WebP (or JPG) |
| Etsy, portrait | 2250 × 3000 px | 3:4 | sRGB WebP (or JPG) |
| Etsy, square | 2250 × 2250 px | 1:1 | sRGB WebP (or JPG) |
| Shopify | 2048 × 2048 px | 1:1 | sRGB WebP (or JPG) |

**Etsy shape per image (owner, 7 Dec 2026):** the shape closest to the mockup (landscape → 4:3, portrait → 3:4, near-square → 1:1). Slot 1, the first photo, is always 4:3. The user can change the shape in review.

- **Why these sizes.** Etsy recommends at least 2000 px on both sides and sRGB. Its first photo should be landscape or square, and the same help page also says to avoid square thumbnail crops, so slot 1 is 4:3. "Your first listing photo also dictates the shape of the photos that follow"; Etsy recommends one shape for "a more cohesive browsing experience", but doesn't require it, so 3:4 and square photos appear smaller in a 4:3 listing frame. Etsy shows square, portrait and landscape thumbnails, so the subject needs to be centred with a border. Shopify's commonly recommended product-image size is 2048 × 2048 (maximum 4472 × 4472, 20 MB).
- **Crop selection:** maximise visible wallpaper and keep the wall's centroid inside a central safe zone (about the middle 70%) so Etsy's thumbnail crops don't cut it. **People and pets in the room stay whole** (owner, 9 Dec 2026: a square Shopify crop cut the cat; RENDER_ENGINE §6). The user can adjust each crop in review.
- **Portrait mockups (important):** the demo mockup is portrait, 1856 × 2464 (58:77), and the library may be mostly portrait. A 4:3 Etsy crop of it keeps only 1856 × 1392, about 56% of the height, and needs 1.6× enlargement to reach 3000 px. A square Shopify crop keeps 75% and needs 1.1×. Check the library's shapes in Phase 0. If most mockups are portrait, ask the owner whether to keep Etsy landscape (heavy crops), switch the Etsy shape, or add landscape mockups. Export specs live in settings, so this is a configuration change.
  - **Phase 0 result (7 Dec 2026):** 356 mockups; 227 portrait (64%), 82 landscape, 47 square; mostly about 2K. All 356 are smaller than 3000 × 2250: the 4:3 crop keeps a median 60% and needs a median 1.52× enlargement (219 need more than 1.5×). A square 2250 × 2250 Etsy export keeps 75%, needs 1.18× (34 need more than 1.5×), and matches Shopify's shape. Details in `docs/reports/phase-0.md`.
  - **Decision (7 Dec 2026): mixed shapes** (table above). Each mockup keeps a median 94% (worst 67%) and needs a median 1.24× enlargement (34 of 356 need more than 1.5×). With room photos upscaled to 4K at preparation, no crop needs further enlargement.
- **Resolution:** room plates are upscaled once at preparation to 4K (see `RENDER_ENGINE.md` §3.2), so every export shape fits and export sizes can change later as a setting. The design is always resampled from its original file, never upscaled from a render.
- **Encoding:** WebP at quality 75 (owner, 10 Dec 2026, §2.2), or JPG when Settings › Exports › Format says so; the sRGB ICC profile embedded, other metadata stripped. Etsy notes that files over 1 MB can fail to upload on slow connections: Etsy files take the highest quality that fits 1 MB (WebP 75, 70, 65, 60; JPG 88, 85, 82, 80, as built in Phase 4); Shopify files are WebP 75 or JPG 88.
- **Drive layout:** `Auto-Generated Designs + Mockups/<SKU> – <Design name>/Etsy/01-…webp` and `/Shopify/01-…webp` (`.jpg` when switched back). Numbers are the slot numbers (owner, 10 Dec 2026), with gaps where a slot isn't saved. `11-how-to-measure.webp` in each is the shop's measuring guide, square (2250 px for Etsy, 2048 for Shopify; 17 Dec 2026, §2.2). `Shopify/00-design.webp` is the design on its own, the Shopify draft's second image: a mural's whole design or a pattern's one repeat, resized only, 2048 px on the long side (never enlarged), always WebP (owner, 19 Dec 2026; SHOPIFY_PLAN.md).

---

## 9. Google integration (personal Gmail)

**Reading the mockups:** the service account `mockup-app@<project>.iam.gserviceaccount.com` is shared as **Viewer** on "Mockups for Banana" and on the test-set folder. Reading needs no storage quota. Sync lists the folder, compares md5 and modified time, and prepares new or changed files.

**Saving the outputs:** service accounts have no storage quota and can't own files in a normal My Drive, and personal accounts have no Shared Drives. So:
1. The admin clicks **Connect Drive** while signed in as the **Funky Design** account. This runs a separate OAuth consent with the **`drive.file`** scope and offline access.
2. The admin picks **"Auto-Generated Designs + Mockups"** in **Google Picker**. Picker needs a browser API key and the project number as appId.
3. The web app sends the refresh token, folder ID and account email to the API, which stores the token encrypted (`APP_ENCRYPTION_KEY`).
4. Saves create subfolders and files in that folder as the Funky Design account.

**As built (Phase 4):** Settings → **Connect Drive** goes to Google's consent screen (`openid email drive.file`, offline access, a state cookie). Google redirects to `AUTH_URL/api/drive/callback`; the web app hands the code to the API, which swaps it for the refresh token using `AUTH_GOOGLE_SECRET` and stores it encrypted with `APP_ENCRYPTION_KEY` (the secret and the token never reach the browser). **Pick the output folder** opens Google Picker with a short-lived access token from the API, `GOOGLE_PICKER_API_KEY` and `GOOGLE_CLOUD_PROJECT_NUMBER`; the API checks the folder lets this connection add files (`canAddChildren`). The writer (`api/drive_write.py`) can only create folders and upload files.

`drive.file` is a non-sensitive scope, and apps using only non-sensitive scopes don't need Google's verification. So the OAuth app can be **published to production**. That matters: **in Testing, refresh tokens for External apps expire after 7 days.**

**To confirm in Phase 4:** that a Picker-selected folder grants enough access under `drive.file` to create children. **Confirmed 9 Dec 2026:** the folder picked on the live app passes the check (`canAddChildren`), and the first real Save created its product folder, subfolders and 20 files there. The fallback isn't needed. **Fallback:** the app creates its own top-level folder "Auto-Generated Designs + Mockups (app)", which `drive.file` can always write to, and tells the owner.

**Sign-in (built 10 Dec 2026, §2.2):** Auth.js Google provider (openid, email, profile), and since workspaces step 2 the API's word on who has access (`GET /me`, asked as someone signs in; the API checks again on every request, so `web/proxy.ts` only looks for a session). The same Google Cloud project, audience (External, In production) and OAuth client serve both flows; sign-in comes back to `AUTH_URL/api/auth/callback/google`. A JWT session cookie, signed and encrypted with `AUTH_SECRET`; no database tables. The web app passes the signed-in address to the API as the acting user.

---

## 10. Phases

Each phase ends with `docs/reports/phase-N.md` (what's done, how to see it, test results, decisions needed, risks) and **stops for the owner's go-ahead**. Estimates are build time, not calendar time.

### Phase 0: Scaffold (½ day)
- Repo layout (§4.3); `.gitignore` (including `.env`, `secrets/`, `/data`); `.env.example`; Makefile (`dev`, `test`, `lint`, `testset`).
- `docker-compose.yml` with web, api, worker and redis, plus Postgres in `docker-compose.local.yml`; health checks.
- Python package skeletons (api, engine, worker); Next.js + HeroUI skeleton with a placeholder page.
- Port `reference/wall_mockup_demo.py` into `engine/` behind clean interfaces (prep, render), unchanged in behaviour. Add a golden test on the demo files.
- Drive read client using the service account; command `make list-mockups`.
- **Done when:** `make dev` runs everything locally, `make test` passes (the golden test renders the demo), and `make list-mockups` lists the Drive folder.

### Phase 1: The engine on real mockups (2–3 days)
- AI provider interface (`engine/ai/`, §4.8) with the kie.ai implementation, after checking the kie.ai items in §14.
- SAM 3 via fal.ai (one text prompt per request: wall, then each protected object); refine mask edges with the demo's colour-distance alpha in a narrow band.
- Geometry for angled walls (four-corner homography from wall-mask edges and lines); scale in inches with the ceiling default of 8 ft plus a furniture cross-check from the vision model.
- Clean-plate step: remove existing wallpaper, art, text and logos from the target wall with Nano Banana through the AI provider interface (kie.ai by default), then verify the rest of the room is unchanged.
- Upscaling for plates too small for the export crops.
- Pattern tiling at the true repeat in inches; mural placement; light map; compositing.
- Confidence score and issue list; automatic render QA.
- `make testset`: pull the test-set folder, prepare and render everything, and write an HTML contact sheet with a one-click good/bad review page plus JSON results.
- **Owner:** marks the results; compares them against the 5 ChatGPT benchmarks.
- **Done when:** at least 80% of the test mockups come out right with no manual fixes, and every failure is flagged by confidence or QA rather than slipping through.

### Phase 2: The mockup library (2 days)
- Database (Alembic migrations), Drive sync job, template storage in `/data`, admin library page, the three states, and the fixer (corners, brush, ceiling).
- First deploy to Elestio (pipeline, environment variables, `/data` volume, Postgres).
- **Owner:** setup B (Elestio, GitHub connection), then marks the 20 prepared mockups Good or Bad with notes, round by round, and approves the good ones in the app (§2.2). The test set's 25 join with their Phase 1 marks (§2.2).
- **Done when:** the 45 mockups (the 20 plus the test set's 25) are each Ready (approved) or Excluded, and the app runs on Elestio. The rest of the library waits for Phase 5 (owner, 8 Dec 2026). Since the owner's Drive change (§2.2), that's the 28 of them still in Drive: 25 Ready to approve, 3 Excluded. **Done 8 Dec 2026:** 22 approved; 19, 35 and 243 left Ready but unapproved for the end (§2.2).

### Phase 3: Choosing the 10 (1–2 days)
- Mockup descriptors (cached) and design analysis on upload; slot filling (§6.3); scoring; reasons; library-gaps report.
- Optional: gap-filling room generation feeding the normal preparation pipeline.
- **Owner:** confirms the slot plan; judges the picks for 5 designs.
- **Done when:** the owner keeps at least 8 of 10 picks without swapping. **Done 9 Dec 2026:** round 2 kept 10 of 10 on each of the three mural designs, and every room the two pattern designs got (42 of 42).
- Works on the prepared mockups until Phase 5: since Phase 2 closed (§2.2), 22 approved (16 for murals, 6 for patterns), picking from the design's own folder. The choice of 10 is narrower than on the full library, and a pattern listing can't have 10 different rooms yet (enough for the test, owner, 8 Dec 2026). The test is repeated on the full library in Phase 5.

### Phase 4: The app and review flow (3–4 days)
- ~~Google sign-in with the allowlist and two roles~~ (moved out by the owner, 9 Dec 2026, §2.2); New product, Progress, Review grid (all actions), History.
- Exports (§8); Drive connection (OAuth `drive.file` + Picker, §9); Save to Drive; audit log.
- **Owner:** runs real products through it and sends feedback.
- **Done when:** a complete product (upload → review → Save) works end to end without leaving the app, and the files appear correctly in Drive. **Done 9 Dec 2026:** the owner's first live product (TESY-1), 10 Etsy and 10 Shopify files in Drive.

### Phase 5: Launch (1 day)
Started 10 Dec 2026. Preparing the library moved to ops, later (owner, 10 Dec 2026, §2.2); it stays below as the record of what's left for them.
- **Done 10 Dec 2026: Google sign-in** for one account (§2.2, §9), on live and locally (§11 step 13).
- *Ops, later, not in Phase 5:* **prepare the rest of the library** (164 photos since the owner's Drive change: 94 for murals, 70 for patterns; about $24, 2 at a time on the server), one by one or all together (Auto-prepare is their choice), then repeat the Phase 3 selection test on the full library. **Owner:** looks again at 19, 35 and 243 (§2.2).
- **Done 10 Dec 2026: error alerts,** shown in the app under a bell (owner's choice, §2.2), and the tab icon.
- **Done 10 Dec 2026: clean-up:** 30 days after a product was last saved or changed, its review images, export copies and design file are cleared; templates kept (owner, §2.2).
- Production settings, custom domain and a tested database-backup restore.
- **Done 10 Dec 2026: the ops guide**, replacing the ClickUp doc, with a 30-minute walkthrough script: a web page instead of `docs/OPS_GUIDE.md` (owner, §2.2), https://claude.ai/artifact/G8ShS2FBjDCRmfhziW8Pua.
- **Owner:** setup C (domain, sign-in); runs 10 real products through both the app and the old process, and compares.
- **Done when:** the team stops using the ChatGPT process.

---

## 11. Owner setup checklist

Everything here needs the owner's identity, payment details or the Funky Design account. **Keys never go into chat or git.**

**Status (7 Dec 2026):** A1–A8 done (A5 is the kie.ai key, A6 the fal.ai key). B9–B10 done (8 Dec 2026): target and pipeline in Nuremberg (§4.2), live at https://mockup-generator-u48865.vm.elestio.app ("API connected"); PostgreSQL `mockup-generator-db` (Hetzner Nuremberg, host `mockup-generator-db-u48865.vm.elestio.app`, port 25432, firewall: 25432 only from 188.245.216.20) with `DATABASE_URL` set on the pipeline; kie.ai and fal.ai keys allow 188.245.216.20 (fal.ai added 8 Dec 2026, after SAM calls from the server were refused); the owner's SSH key is on the VM; termination protection on both services.

### A. Before Phase 1 (about 2 hours)
1. **Confirm decision 6** (§2.1): reply OK or ask for changes.
2. **Repo and computer (20 min)**
   - Install the current LTS of Node.js, Python 3.12+ and Docker Desktop.
   - On GitHub, create a **private** repo `wallpaper-mockup-generator`, clone it and open it in Antigravity.
   - Copy this pack into it (paths as in §0).
   - Start Claude Code: *"Read CLAUDE.md and docs/HANDOVER.md, then do Phase 0."* Phase 0 sets up `.gitignore` first.
3. **Google Cloud project (15 min)**
   - console.cloud.google.com → New project `mockup-generator` (created as `wallpaper-mock-ups-generator`).
   - **Billing** → link a billing account. **Budgets & alerts** → $30 a month, alerts at 50%, 90% and 100%.
   - **APIs & Services → Library** → enable the **Google Drive API** and **Google Picker API**.
4. **Service account (10 min)**
   - **IAM & Admin → Service accounts → Create** `mockup-app` (no roles) → Done.
   - Copy its email.
   - **Keys → Add key → JSON**. Save the file as `secrets/drive-sa.json` in the repo (it's git-ignored).
5. **kie.ai key (5 min):** sign up at kie.ai → top up credits (a small top-up covers Phase 1; see §12) → **API keys** (kie.ai/api-key) → create a key → add `KIE_API_KEY=…` to `.env`. Never paste it into chat or commit it.
6. **fal.ai key (10 min):** sign up at fal.ai → **Billing** → add credits (a few dollars covers Phase 1) → **Keys** (fal.ai/dashboard/keys) → **Create key** with the **API** scope. If offered, limit it to the model `fal-ai/sam-3/image` and set an expiry (e.g. 90 days). Paste it into `.env` after `FAL_KEY=`. Never paste it into chat or commit it.
7. **Drive sharing (10 min), as Funky Design:** share "Mockups for Banana" with the service-account email as **Viewer**, with "Notify people" unticked. *Nothing to do for the output folder now; it's connected in Phase 4.*
8. **Test set (30 min):**
   - Create the Drive folder "Mockup app – test set", share it with the service account (Viewer), and put its ID in `.env` as `TESTSET_FOLDER_ID` (the part of the folder's web address after `/folders/`).
   - Inside it, make three subfolders: **Patterns**, **Murals** and **Benchmarks**.
   - **Mockups:** 25 chosen from "Mockups for Banana" (15 typical, 10 hard: angled wall, corner, arch, panelling or headboard frame, existing wallpaper, strong shadows, text on the wall, a non-room photo; with a person, pets, a candid shot, kids' and tropical rooms). They're listed by Drive file ID in `scripts/testset_mockups.json`; nothing is copied, because the service account only reads. The benchmark photos also serve as rooms: the clean-plate step removes their wallpaper first.
   - Add **6 designs**: 3 to Patterns and 3 to Murals, including one kids' and one tropical. No sizes needed: patterns are shown at a 28 in repeat and murals at full wall height (decision 5).
   - Add to Benchmarks, for 5 of the mockups, the ChatGPT result you'd accept today, named after the mockup it was made from.

### B. Before Phase 2 (about 30 min)
9. **Elestio:**
   - Sign in at elest.io and add a payment method.
   - **CI/CD target:** created with the pipeline (Hetzner, Nuremberg, 188.245.216.20; §4.2). Then add that IPv4 to the kie.ai key's allowed IPs, and allow only that IP on the Postgres firewall.
   - **Services → PostgreSQL**, smallest plan, same provider and region.
   - Add the connection string to `.env` as `DATABASE_URL`. Don't paste it into chat.
10. **GitHub → Elestio (with Claude):** **CI/CD → GitHub** → authorise → pick `wallpaper-mockup-generator` → pick the target. Paste the environment variables (Claude supplies the exact list, including `GOOGLE_SA_JSON_B64`) → **Create CI/CD pipeline**.

### C. Before launch (about 30 min)
11. **Address:** pick a subdomain (e.g. `mockups.<domain>`). Add a DNS **A record** pointing to the VM's IPv4, then add the custom domain on the Elestio pipeline; SSL is automatic.
12. **The Drive connection** (needed in Phase 4; Google sign-in adds one redirect URI, step 13). **Done 9 Dec 2026.**
    - In the Google Cloud console → **Google Auth Platform → Branding**: app name *Mockup Generator*, a support email, the shop's home page and privacy policy links, its domain under authorised domains, and a developer contact email. **Publish app** stays greyed out until all of these are filled. No logo: a logo makes Google review the app first.
    - **Audience:** External, then **Publish app** (In production). In Testing, only listed test users can connect, and the connection expires after 7 days.
    - **APIs & Services → Library:** enable the **Google Picker API** (and the Google Drive API).
    - **Clients → Create client → Web application**, with the redirect URIs `https://mockup-generator-u48865.vm.elestio.app/api/drive/callback` and `http://localhost:3000/api/drive/callback` (later also the custom domain's, and `…/api/auth/callback/google` for sign-in) → put the ID and secret in `AUTH_GOOGLE_ID` and `AUTH_GOOGLE_SECRET`.
    - **Credentials → Create credentials → API key**, restricted to the websites `https://mockup-generator-u48865.vm.elestio.app/*` and `http://localhost:3000/*` and to the **Google Picker API** → `GOOGLE_PICKER_API_KEY`. Put the project number in `GOOGLE_CLOUD_PROJECT_NUMBER`.
    - On Elestio also set `AUTH_URL=https://mockup-generator-u48865.vm.elestio.app` and `APP_ENCRYPTION_KEY` (generate with `openssl rand -base64 32 | tr '+/' '-_'`). Locally `AUTH_URL=http://localhost:3000`.
    - Then, in the app: **Settings → Connect Drive** as the Funky Design account (tick the Google Drive box on Google's consent screen; Google shows each permission as its own checkbox) → **Pick the output folder** → "Auto-Generated Designs + Mockups".
13. **Sign-in** (Phase 5, one account, §2.2). **Done 10 Dec 2026**, live and locally; the owner signed in on both.
    - Google Cloud console → **Google Auth Platform → Clients** → the web client → **Authorised redirect URIs** → add `https://mockup-generator-u48865.vm.elestio.app/api/auth/callback/google` and `http://localhost:3000/api/auth/callback/google` → **Save** (later also the custom domain's).
    - On the Elestio pipeline's environment: `ADMIN_EMAILS` = the shop's Gmail account (the one Drive is connected as), then `AUTH_SECRET` (generate with `openssl rand -base64 32`). Sign-in switches on with the next restart; `WEB_PASSWORD` can stay, since it's used only while sign-in is off. Locally the same two in `.env` turn it on for `make dev`.

---

## 12. Costs (rough, small-shop volume)
| Item | When | Estimate |
|---|---|---|
| Elestio VM, Hetzner Nuremberg, 4 CPU / 8 GB (LARGE-4C-8G) | Monthly | more than the 4 GB plan's ≈ $20 ($0.027/h); see Elestio billing (resized 8 Dec 2026) |
| Elestio PostgreSQL, Hetzner Nuremberg, MEDIUM-2C-4G | Monthly | ≈ $20 ($0.027/h, 8 Dec 2026) |
| Selection (Gemini 3.8 Flash via kie.ai) + storage | Per product | about 1–2 cents |
| The Shopify text via kie.ai (Gemini 4 Hydrogen, `low` thinking) | Per product, also if never saved | 0.4 to 1.5 cents (measured 19 Dec 2026; 0.5 to 3.4 before) |
| A room's two alt-text endings | Once per mockup | ≈ $0.003 (23 rooms, 19 Dec 2026) |
| Rendering | Per product | ≈ $0 (runs on the VM) |
| SAM 3 via fal.ai (11 prompts at $0.005) + descriptor | Once per mockup | ≈ $0.06 |
| Clean plate via kie.ai, 2K | Once per affected mockup | ≈ $0.03 (Nano Banana 2.1) or $0.06 (Nano Banana 2) |
| Upscaling to 4K via kie.ai | Once per mockup that needs it (most of the library, §8) | ≈ $0.045 (Nano Banana 2.1) or $0.09 (Nano Banana 2) |
| Key-colour wall mask via kie.ai, 4K (§2.2) | Once per mockup; a second call only when the first fails its check | ≈ $0.045 (Nano Banana 2.1) |
| AI-generated gap-filling room via kie.ai, 2K | Once per room | ≈ $0.03–0.06 |
| Preparing the current library once (356 mockups: upscaling, clean plates where needed, key-colour masks, SAM 3) | Once | ≈ $45–70 |
| Claude Code | During the build | owner's existing plan |

What the app actually spends on kie.ai and fal.ai is on the Costs page (§7.2 screen 9), counted call by call since 10 Dec 2026. kie.ai prices are estimates from kie.ai/pricing on 7 Dec 2026 (1 credit ≈ $0.005; failed tasks aren't charged), and kie.ai can change them. Per image at 1K / 2K / 4K: Nano Banana 2 $0.04 / $0.06 / $0.09; Nano Banana 2.1 $0.02 / $0.03 / $0.045. Gemini 3.8 Flash: $0.225 / $1.125 per million input / output tokens, a 50% offer until 31 Dec 2026.

---

## 13. Risks and mitigations
| Risk | Mitigation |
|---|---|
| Some mockups won't prepare automatically (corners, arches, several walls) | Confidence score and the three states; the in-app fixer; Excluded with a reason. Multi-wall support comes later. |
| Scale is off for unusual rooms | 8 ft default plus a furniture cross-check; ceiling override per mockup. |
| Design file too small for the size | Resolution warning at upload. |
| Drive folder access under `drive.file` | Picker-selected folder; fallback to an app-created folder (§9). |
| Drive connection expiring weekly | Publish the OAuth app to production (non-sensitive scopes, no review needed). |
| Library has nothing for a slot | Next best plus the gaps report; add mockups or generate rooms (Phase 3). |
| Mockups too small, or portrait, for the export sizes | Upscale the plate once at preparation; the design is always placed at full resolution. |
| Clean-plate AI changes the room | Verify that SSIM outside the target wall stays above a threshold; otherwise Needs a fix. |
| Deep shadows or reflections confuse masks | SAM 3 semantics plus the demo's safeguards (shadow-tolerant distance, protection for reflections and frames). |
| Single VM goes down | Elestio monitors and restarts it; Postgres has daily backups; files can be regenerated from Drive. The bell (§2.2) can't show this one: nothing is left running to show it. |
| The 2 CPU / 4 GB server is tight for 4K templates (a 4K render can need about 0.5–1 GB) | Two RQ workers; templates stored as float16 and memory-mapped; measured 8 Dec 2026 (about 2.3 GB per 4K job) and resized to 4 CPU / 8 GB the same day. |
| AI picks feel repetitive across products | Slot plan, diversity penalties, swap; tune in Phase 3. |
| Room photos and a downscaled copy of each design pass through a third-party reseller (kie.ai, and Google behind it). Image-model inputs (room photos only) are uploaded to kie.ai's file host and reachable by URL for 24 hours; chat inputs go inline; task records are kept for 2 months; kie.ai's docs don't say whether inputs are used for training | The image model only ever gets room photos. The chat model gets the design at most 1024 px on the long side, for description only. `AI_PROVIDER=google` is the fallback. |
| Room photos also go to fal.ai for wall segmentation. By default fal keeps request inputs and outputs for 90 days, and files on its CDN are public to anyone with the link | Send each photo as a data URI (no upload), ask for masks inline (`sync_mode`), and send `X-Fal-Store-IO: 0` so the request isn't stored. Verify in Phase 1 (§14 item 2). |
| kie.ai deletes generated files after 14 days | Download every result as soon as its task succeeds and store it under `DATA_DIR`. A missing or expired result URL counts as a failure and is retried once. |
| Shopify retires the pinned API version (each is supported for a year) | `api/shopify.py` pins one (`2026-10`, chosen 19 Dec 2026): bump it once a year, after a run against the dev store (SHOPIFY_PLAN.md). |
| Model IDs, availability and prices depend on kie.ai's catalogue (for example, `gemini-3-7-flash` now redirects to 3.8 Flash, and 3.8 Flash's listed price is a 50% offer until 31 Dec 2026) | Model IDs live in settings (`AI_VISION_MODEL`, `AI_IMAGE_MODEL`). One provider interface with a direct-Google implementation. Clean plates and upscales are verified before use, whichever model made them. |

---

## 14. Open items to confirm during the build
1. ~~Decision 6: owner OK (§2.1).~~ Approved 7 Dec 2026.
2. ~~fal.ai SAM 3 details~~ **Verified in Phase 1 (7 Dec 2026):** `fal-ai/sam-3/image`, one text `prompt` per request; the photo as a JPEG data URI; with `sync_mode` the masks come back inline as black-and-white PNGs at the input size, best first with scores; an absent object returns no masks; `X-Fal-Store-IO: 0` accepted; about 2 s per call, $0.005 each. Masks are good: SAM separates a moulded panel from the wall around it, a mirror's reflection from the wall, and leaves out furniture, plants and people in front.
3. ~~Elestio pipeline type for a multi-service repo (Phase 2).~~ Decided 8 Dec 2026: Docker Compose (§4.2).
4. `drive.file` + Picker: creating files inside the picked existing folder (Phase 4). Built: the API checks `canAddChildren` on the picked folder; to confirm with the owner's real connection.
5. Upscaler choice: **Phase 1 uses Nano Banana 2.1 at 4K** ($0.045). It kept rooms aligned to under 1 px but shifts colours slightly and invents fine texture, so the original's colours are restored afterwards (RENDER_ENGINE §3.2). A dedicated upscaler wasn't compared; revisit only if the owner sees texture artefacts. **Nano Banana 3** (released 8 Dec 2026, the same price at 4K on kie.ai) is to be tested against 2.1 before Phase 5 prepares the rest of the library: [NANO_BANANA_3_TEST.md](NANO_BANANA_3_TEST.md) (owner, 10 Dec 2026: later).
6. ~~Export JPG quality versus file size (Phase 4).~~ Measured 9 Dec 2026: Etsy files step down from 88 to at most 80 to fit 1 MB (§2.2).
7. ~~Mural default size when the user gives none~~ **Confirmed by the owner, 8 Dec 2026:** wall height × the artwork's aspect, or wall width when that's too narrow to cover the wall, cropped top or bottom; never stretched (§2.2).
8. ~~**Etsy shape versus portrait mockups** (§8).~~ Decided 7 Dec 2026: mixed 4:3, 3:4 and square, first photo 4:3; room photos upscaled to 4K.
9. ~~"With human/pet" slot~~ **Confirmed by the owner, 8 Dec 2026:** two slots, one with a person and one with a pet (§6.3).
10. ~~**Décor recolouring**~~ **Confirmed by the owner, 8 Dec 2026:** not in v1 (§15).
11. **Costs are estimates.** SAM 3 on fal.ai is $0.005 per request (fal's model page, 7 Dec 2026). Elestio prices are not checked against its pricing page. kie.ai prices were read from kie.ai/pricing on 7 Dec 2026.
12. **Starting thresholds** in `docs/RENDER_ENGINE.md` (SSIM, confidence bands, scale tolerance) are untested starting values.
13. ~~kie.ai details~~ **Verified in Phase 1 (7 Dec 2026)** with real calls:
    - Chat: `https://api.kie.ai/<model>-openai/v1/chat/completions`, synchronous, OpenAI format. Photos as base64 data URIs work (no upload needed), and a strict JSON-schema `response_format` is honoured. `gemini-3-6-flash` works; `gemini-3-8-flash` mostly returns code 503 "channel_paused" (§2.2); `gemini-3-5-flash` is retired (code 410). `gemini-4-hydrogen`, `gemini-4-neon`, `gemini-4-argon` and `gemini-4-carbon` work, with JSON schemas (11 Dec 2026, while 3.6 Flash answered code 500; on 19 Dec Argon answered "Invalid model name", 3.8 Flash code 503 and 3.6 Flash code 500, and `gemini-4-helium` isn't offered); `gemini-3-1-pro` isn't offered on this route (code 422).
    - Image: `nano-banana-2-1` with `image_input: [url]`, `resolution: 4K`, `aspect_ratio: auto` keeps the input's shape (1344×896 became 5056×3372; 1968×2464 became 3680×4608). 35–60 s per task; 9 credits ($0.045) at 4K, 6 ($0.03) at 2K.
    - Uploads: `https://kieai.redpandaai.co/api/file-base64-upload` works (the other documented host wasn't needed); files are served from `tempfile.redpandaai.co`.
    - Tasks: `createTask` then poll `recordInfo` (waiting, queuing, generating, success, fail); `resultJson` is a JSON string with `resultUrls`, served from `tempfile.aiquickdraw.com` and downloaded at once.
    - Errors come back as HTTP 200 with the code in the body; the client retries 429, 455 and 5xx codes and falls back to the next vision model.
    - Not tested: rate limits (Phase 1 used at most 3 rooms at a time) and refunds for failed tasks (none failed). Use of inputs for training: still not stated.
14. ~~Murals and patterns folders~~ **Confirmed by the owner, 8 Dec 2026:** "For murals" for murals only, "For patterns" for patterns only (§2.2). Since 16 Dec 2026 "Universal" serves both.
15. ~~More pattern mockups now?~~ **Owner, 8 Dec 2026:** the 7 Ready are enough for the Phase 3 test; the rest are prepared in Phase 5.
16. ~~Wall art~~ **Owner, 8 Dec 2026:** keep framed pictures only where he asks; elsewhere the clean plate removes them.
17. ~~Approving the 25 Ready~~ **Owner, 8 Dec 2026:** he approves them in the app himself. He approved 22 and left 19, 35 and 243 for the end (§2.2).

---

## 15. Later (not in v1)
- **Matching décor:** AI recolours cushions and bedding to suit the design, then the exact wallpaper is pasted back on top so the design can't drift (the manual prompt allows décor recolouring).
- ~~**Listing copy in the same app:** Etsy title, description, 11 alt texts and 13 tags, using the existing ListingGen rules from the owner's "Wallpaper Listings v2" Claude project.~~ Planned separately, with eRank: [ERANK_PLAN.md](ERANK_PLAN.md) (owner, 14 Dec 2026, §2.2).
- Walls one above the other, or seen through an opening (v1 handles walls side by side, meeting at vertical corners, §2.2).
- Video pans and zoom variants; automatic detail crops as extra images.
- ~~Direct publishing to Etsy and Shopify via their APIs.~~ Shopify: a draft product on Save, planned separately: [SHOPIFY_PLAN.md](SHOPIFY_PLAN.md) (owner, 18 Dec 2026, §2.2). Publishing to Etsy stays here.

---

## 16. References
- Etsy image requirements: https://help.etsy.com/hc/en-us/articles/115015663347
- Google OAuth refresh-token expiry (Testing mode): https://developers.google.com/identity/protocols/oauth2
- Drive API scopes (`drive.file` is non-sensitive): https://developers.google.com/workspace/drive/api/guides/api-specific-auth
- OAuth verification (not required for non-sensitive scopes only): https://support.google.com/cloud/answer/13463073
- Google Picker: https://developers.google.com/workspace/drive/picker/guides/overview
- kie.ai API docs: https://docs.kie.ai (pricing: https://kie.ai/pricing)
- fal.ai SAM 3: https://fal.ai/models/fal-ai/sam-3/image (API: https://fal.ai/models/fal-ai/sam-3/image/api); fal docs: https://fal.ai/docs
- Gemini image models (Nano Banana), for `AI_PROVIDER=google`: https://ai.google.dev/gemini-api/docs/image-generation
- SAM 3 paper: https://arxiv.org/abs/2511.16719
- Elestio CI/CD docs: https://docs.elest.io/books/cicd-pipelines
