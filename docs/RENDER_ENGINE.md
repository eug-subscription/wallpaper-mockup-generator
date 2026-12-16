# Render engine spec

How a room photo becomes a reusable template, and how a design is placed on it. Read with `reference/wall_mockup_demo.py`, which implements a working subset (one frontal wall, classical wall mask, metres).

Numbers marked *(start value)* are starting points to calibrate on the test set in Phase 1.

---

## 1. Principles
1. The design is only resized, warped, tiled, cropped and multiplied by a light map. No image model sees it; the chat model may see a downscaled copy (at most 1024 px on the long side) only to describe it.
2. All per-mockup work happens once, at preparation. Rendering is pure arithmetic (about 1 s on CPU).
3. Real-world units are inches. The wall plane has its origin at the top-left wall corner, x to the right, y down.
4. Lighting maths is done in linear light; files are sRGB.
5. Every stage reports issues. Low confidence leads to "Needs a fix", never to a silent guess.

## 2. Template contents (`/data/mockups/<id>/`)
| File | Content |
|---|---|
| `original.png` | The file from Drive, untouched |
| `plate.png` | The room image actually used (original, clean plate or upscaled) |
| `template.npz` | `alpha` (H×W uint8, soft wall mask × 255), `protect` (uint8: mirrors, windows, doors, frames, curtains), `B` (half-size H×W×3 float16, local wall colour, sRGB 0–255), `S` (half-size H×W×3 float16, linear light map). B and S are smooth, so half size loses nothing; they're restored to full size on load. This keeps a 4K template to a few MB |
| `meta.json` | `template_version` (6), plate size, `corners_px` (4×2: TL, TR, BR, BL of the wall plane), `wall_w_in`, `wall_h_in`, `px_per_in` (at wall centre), `px_per_in_max` (nearest point), `area_in` (wallpaper area on the wall plane: x0, y0, x1, y1), `plate_kind`, `state`, `confidence`, `issues[]`, `descriptor`, `metrics`; with several walls, `extra_planes` (the same plane fields each) and `origin_in` (where each plane sits on the unfolded wall), plus `plane_map` in the npz (which plane each pixel belongs to). Export crops aren't stored here: they're computed from `alpha` when a product's slot renders (§6) |
| `preview_checker.jpg` | Checkerboard (12 in squares) rendered on the wall, 1600 px, for the admin gate; `thumb.jpg` is the same at 640 px for the library grid |
| `preview_plate.jpg`, `preview_original.jpg`, `preview_mask.png` | 1600 px previews for the fixer and the detail page (the mask is alpha × 255) |
| `preview_pattern.jpg`, `preview_mural.jpg`, `render_*.jpg` | One review pattern and one review mural on the wall (the test set's designs in `/data/review_designs/`, taken in turn), 1600 px and full size, with their render QA in `metrics.review`: the admin judges real wallpaper before approving |

`record/` holds the mockup's model answers (descriptions, plate and key edits, SAM masks), replayed when it's prepared again (§3.8). The database row (HANDOVER §4.4) holds the state, which can differ from `meta.json`'s: an admin's exclusion stands when the mockup is prepared again. AI and SAM results are cached by content hash in `/data/cache/ai` and `/data/cache/sam3`, so re-preparing repeats no paid call whose input is unchanged. A 4K mockup takes about 34 MB (the PNG plate 20 MB, the template 9 MB).

## 3. Preparation pipeline (once per mockup)

### 3.1 Describe (vision model, via the AI provider interface; kie.ai by default)
One call returns the descriptor (HANDOVER §6.1) plus preparation hints:
- which wall is the target (largest visible wall, or the accent wall)
- whether that wall already has wallpaper, art, text or logos
- whether the wall is frontal or angled
- whether the wallpaper area is inside an arch, niche, panel or headboard frame
- estimates of the ceiling height and of the visible wall's real width, judged from furniture (for scale, 3.5)
- whether it's a room photo at all (product shots of wallpaper rolls are excluded)

It runs on Gemini 4 Hydrogen, with Gemini 3.6 Flash and Gemini 4 Neon as fallbacks (HANDOVER §2.2, 16 Dec 2026). The photo goes inline as base64, at most 1024 px on the long side. Prompt and schema: `engine/prep/describe.py`.

A second, small call (`SURFACES_PROMPT`) says where the wallpaper goes (owner, 8 Dec 2026): every surface that has wallpaper or a mural in the photo, on every wall, otherwise the target wall; inside a frame or above wainscoting, only there. A corner shot (`geometry` "corner": two walls of similar size meeting in the middle) with no wallpaper on either papers both walls, in the main description's words for the target (owner, 8 Dec 2026). It returns the surfaces in words (`paper_on`) and how many surfaces and walls that is. It's a separate call so the main descriptor stays cached. If it fails, the target wall is used; if the AI service is down, the whole preparation is tried again later (HANDOVER §2.2).

A third call, once the plate is written, describes the room for choosing the 10 (Phase 3, HANDOVER §6.1): the room around the wall, from the plate, so the old wallpaper's themes and colours don't count. It's kept in the descriptor as `room` and in the record, so preparing again replays it. If it fails, preparation carries on and the mockup is described when it's first chosen from. Prompt and schema: `engine/choose.py`.

### 3.2 Plate
One image-model call per mockup (Nano Banana 2.1 at 4K via the AI provider interface; kie.ai by default) does both jobs. The result is downloaded immediately (kie.ai deletes generated files after 14 days) and resized to the original's shape with a 4096 px long side.
- **Clean plate**, if the target wall has wallpaper, a mural, art, text or logos: the model repaints *only that wall* (with several surfaces to paper, all of them, as `paper_on` lists them) as plain matte paint in a light warm neutral, keeping everything else (prompt: `engine/prep/plate.py`).
- **Upscale only**, otherwise: the model reproduces the photo at 4K (HANDOVER §2.2), so every export crop (Etsy 4:3, 3:4 or square; Shopify square) needs no further enlargement.
- **Same shape:** the model sometimes returns a reframed 16:9 photo whatever the input's shape (348, 158 and 194 in Phase 2; squeezed back to the photo's shape, it ghosts and shifts everything). A reply whose aspect ratio differs by more than 1% is thrown away at once and asked again, up to 3 asks in all, before SAM sees it. If every reply is reframed: `plate_changed_room`. A reframed key reply is skipped the same way.
- **Verify** against the original at 384 px on the long side, where the model's invented fine texture disappears but an added, moved or removed object doesn't. Compared outside the target wall (dilated by 3%) for clean plates, everywhere for upscales. Pass: mean SSIM ≥ 0.85, worst 24 px tile ≥ 0.45, shift ≤ 2 px *(start values)*. On a fail, retry once, then mark `plate_changed_room` (needs a fix).
- **Wall between leaves** (`pipeline.check_gaps`, 15 Dec 2026: a trailing plant in front of dark wallpaper): SAM cuts a plant out of the wall as one blob, so the old wallpaper between its leaves counted as room. Cleaned, as asked, it failed the check, and restoring the original's colours brought it back as a dark smudge the key model then left bare. When both tries fail, each is now judged once more with those gaps as cleaned (`mask.wall_gaps`: within 3% of SAM's plant masks, outside its walls, under 12 ΔE from the wall colour around, darkness counted at 0.35). The leaves and the rest of the room must still match. If it passes, the gaps keep the plate's own colours and the key is asked afresh (`variant` 1), because one recorded on the smudged plate has nothing there; `metrics.plate_gaps` says so. A mockup whose first try or retry passes the plain check is handled exactly as before, so those already marked good don't change.
- **Restore colours:** the model shifts colours slightly (about 7 levels in tests). Outside the target wall, the plate keeps the model's fine detail but takes the original's low frequencies (below about two original pixels), so colours and shapes are the original's.
- Record `plate_kind` (`clean`, `upscaled` or `original`).
- Not done: a dedicated-upscaler comparison (HANDOVER §14 item 5). Nano Banana 2.1's 4K output kept the room aligned to under 1 px and passed verification, so a second upscaler wasn't needed for Phase 1.

### 3.3 Segment (SAM 3 via fal.ai)
- Runs on the plate, downscaled to 2048 px. Text prompts: `wall`, `floor`, `ceiling`; objects to protect: `mirror`, `window`, `door`, `picture frame`, `baseboard`, `curtain`; `plant` (§3.6); and `lamp` (§3.6, key-colour matte). That's 11 calls, about $0.055. SAM's wall mask sometimes takes in part of a white skirting board, so the skirting is asked for separately. Objects in front of the wall (furniture, plants, people) are already left out of SAM's wall mask.
- `wainscoting` is asked as well (an 11th call) when the vision model reports wallpaper above wainscoting; it's taken out of the target. SAM finds it reliably; where it finds none, its wall mask had already left the panelling out.
- Target = the largest `wall` instance (score ≥ 0.4) after removing protected objects (score ≥ 0.4). They're not enlarged: the matte (§3.6) finds the exact edge. SAM separates a moulded panel from the wall around it, and a mirror's reflection from the wall.
- SAM's wall mask leaves real windows, mirrors, doors and frames out: on the test set, none of the 36 had any of its area inside it. One with at least 25% of its area inside the target wall mask is a patch of sunlight or shadow shaped like a window (one on the test set, 47% inside), so it joins the wall.
- For arch, niche, panel or headboard walls, the core mask is the framed area only. Mouldings and frames stay outside it.
- fal.ai takes one text prompt per request, so this is one call per prompt.
- Verify the endpoint (`fal-ai/sam-3/image`), prompt format and limits against fal.ai's current docs before coding. Send the photo as a data URI with `sync_mode` on and the header `X-Fal-Store-IO: 0`, so neither the photo nor the masks are kept on fal's servers or public CDN.

### 3.4 Geometry
Implemented in `engine/prep/geometry.py`. Assumes verticals stay vertical (no camera tilt or roll), as in architectural photography.
- **Ceiling line:** in each column of the target's span, where the ceiling mask meets the walls' top edge, across a gap of up to 6% of the image height (crown moulding). **Floor line:** likewise where the floor mask meets the bottom edge of the walls or their skirting, however tall. Both fitted with RANSAC (tolerance 0.6% of height), so columns hidden by furniture, lamps or a mirror's arch drop out.
- **Vertical edges:** the target's left and right extent (image borders when it runs out of frame).
- **Angled walls:** the two lines converge, so the wall's height in pixels changes along it. Its real width follows from depth ∝ 1/height and an assumed focal length (0.8 × the long side, about 28 mm full-frame).
- The wallpaper area (`area_in`) is the target mask mapped onto the wall plane (0.1–99.9 percentiles): for a moulded panel, a headboard surround or above wainscoting it's that framed part; the skirting stays outside it. The plane grows to hold the area when the wall reaches beyond it by more than 1%, for example above the 8 ft assumed when the ceiling is out of frame.
- Homography `P`: wall inches → image pixels, from `(0,0),(w,0),(w,h),(0,h)` to `corners_px`.
- **Several walls** (since 8 Dec 2026): when the surfaces call reports more than one wall (SAM sometimes splits one wall in two), the keyed area is split into planes by SAM's wall instances (each pixel to the instance it lies on, or the nearest; pieces under 10% of the area or 2% of the image join a neighbour; walls overlapping across the image are one plane). The largest is the main wall, with the vision model's width estimate. Each other wall gets its own lines; where its ceiling or floor line is out of frame, the line is drawn through the corner it shares with the main wall so that its two lines meet on the horizon (taken as the image's middle row: a level camera), and its scale comes from the shared ceiling height. Planes meet at vertical lines between them (`plane_map`). On the unfolded wall, planes sit left to right, each starting where the one before ends, with their ceilings level.
- Issues: `low_line_support`, `two_walls` (from the vision model; v1 picks the larger wall and needs a fix), `geometry_implausible`.

### 3.5 Scale
- Default: floor-to-ceiling = `DEFAULT_CEILING_IN` (8 ft = 96 in, `engine/prep/geometry.py`; shown on Settings, not editable). `px_per_in` follows from the wall height in pixels at the wall centre.
- The vision model's ceiling estimate replaces 8 ft only when it differs by more than 15% *(start value)*: issue `ceiling_estimated`.
- Cross-check: the vision model's estimate of the visible wall width gives a second scale. If it disagrees with the ceiling-based one by more than 25%, raise `scale_uncertain`.
- If the ceiling or floor line is out of frame (common: photos crop the ceiling, furniture hides the floor), scale comes from the visible-width estimate, and the missing line is placed parallel to the other one: issues `ceiling_not_visible`, `floor_not_visible`. With no estimate, `scale_unknown` (needs a fix: the admin sets it).
- **Taller than its ceiling** (15 Dec 2026; mockup 351: 159 in of wall under an 8 ft ceiling, its designs drawn at about two thirds of their size). When more than 1.25 × the ceiling height shows at an estimated scale, the estimate is wrong, and the paper itself says by how much: the hidden floor (or ceiling) line is drawn as close to the visible one as the paper allows, the two meeting on the horizon (the image's middle row, as for a second wall, §3.4), with the ceiling height between them (`geometry._holding`). Measured by hand on 351, that comes within 6% along the whole wall. With neither line visible, the paper's own height becomes the ceiling height. `metrics.scale_raised` holds how far over it was. It's a lower bound: wall hidden below the paper would make designs larger still. Where the lines would meet within the wall it can't be done, and `wall_too_tall` is raised, which with the hidden line's own issue keeps the mockup out of Ready: fixed by the corners, or by the true ceiling height when the room really is that tall.
- `wall_w_in` from the angled-wall width above; square pixels and a vertical wall assumed.

### 3.6 Wall matte, wall colour, light map
**Key-colour matte (default, owner's choice 8 Dec 2026; `engine/prep/key.py`).** The image model gets the room plate and repaints the surfaces to paper (`paper_on`) in a flat chroma-key colour, changing nothing else: green, or magenta when the room has more saturated green. The prompt names what must stay unpainted (furniture, lamps, cords, plants, people, toys, curtains and rods, frames, mirrors and reflections, windows, doors, sockets, skirting, mouldings, panelling, stairs and handrails) and asks for the wall between and behind them (gaps under furniture, between leaves, inside lamp rings). Then:
1. **Keyness:** green `G − max(R, B)`, magenta `min(R, B) − G`, as a share of the local key colour's keyness (the model's flat colour drifts and is duller in places), ramped 0.2–0.8 into alpha. A keyed area is kept whole when it comes within 3% of SAM's walls or plants, and dropped otherwise: the model paints the wall between the leaves, deep inside SAM's plant blob, and a panel SAM missed next to one it found (round 3: m01, m02, m06, m11, m16). Beyond that reach no key lands on SAM's ceiling or floor. Islands under 0.02% of the image are dropped (a stray dot on the ceiling), except inside plants, where the gaps between leaves are that small.
2. **Check** (`key.check`): the room outside the keyed area unchanged (the plate check of §3.2: SSIM ≥ 0.85, worst tile ≥ 0.45, shift ≤ 2 px at 384 px), at least 97% of the keyed area on SAM's walls, and at least 3% of the image keyed. On a fail it's asked once more with a stricter prompt; then the colour matte below is used and the mockup gets `key_failed` (needs a fix). On the 5 hard rooms tried, the first key of m22 painted part of the stairs and was rejected; with the stricter wording it passed.
3. **Lamps:** the model sometimes paints over part of a lamp, such as the foot of a sconce's arm or a lantern's bracket (m09, m22). Inside SAM's `lamp` masks, keyed pixels are kept only as far as the plate there looks like the wall (6–12 ΔE from the wall colour carried in from the keyed area around, darkness counted at 0.7). The share removed is recorded (`key_overpaint`).
4. **Refine:** a colour guided filter (radius 0.15% of the long side, 6 px at 4K) moves the alpha's edge onto the plate's own edges, along the edge only. Where the plate has no edge there (white flowers or a white curtain on a white wall, a wall meeting a ceiling of almost the same colour), the filter can only blur the key's edge, about 20 px wide. With the fix's **sharp edges** option (§3.8) the key's own edge is kept there instead, in proportion as the plate is flat: colour variance in the filter's window under 0.016 (0–1, summed over channels). Off by default, so mockups the owner has already marked good stay exactly as he saw them (owner, 8 Dec 2026). Phase 2: mockup 141's daisies and curtain.
5. **Haze** (Phase 2, round 1: mockup 71's "smoke"): the model sometimes paints the key as a thin haze, where removed frames were or round a sun patch, and half paper lets the old wall show through. On wall that is wall for certain (SAM's papered walls, shrunk by its error, away from objects), half-papered pixels with no edge in the photo within 0.3% of the long side become paper. A plain patch with a hole in it (alpha under 0.1 somewhere: no key at all, as on 253's sunlit wall) is left for `edge_leak` to flag, and so is the paper's own edge (within 1% of bare wall: b-EM321's low-contrast corner, judged by `edge_sliver`). The share filled is `haze_filled`.
6. **Edge unmixing** (round 1: the white halo round 71's bear): the guided filter blurs a fuzzy edge (fur, hair, fringes), leaving a rim of old wall. Within 0.5% of the long side either side of the paper's edge, each pixel's share of wall is read from its colour: where it lies between the object's colour (carried in from the object's own pixels) and the wall's (B), in Lab with lightness counted at 0.35 so a shadow on the wall reads as wall. This takes over in proportion to the contrast between wall and object (12–24): where they're alike (silver on beige, white on cream) the guided alpha stands. The share changed is `edge_unmixed`. The admin's "wall colour only" strokes still have the last word.

**Colour matte (fallback, and the golden test).** SAM's masks come from low-resolution logits: at 4K their outline is up to about 16 px off and wavy, and a plant is masked as one blob. The colour matte (`engine/prep/mask.py`) fixes that in three steps. Distances are shares of the plate's long side (px at 4K in brackets).
1. **Straight edges.** For each side of the wall (top, bottom, left, right), the strongest image edge is found in each column within 1% (41 px) of SAM's outline, averaged over 5 columns so texture cancels out. If at least 25% of the side's columns lie on one line (RANSAC, 2 px), SAM's outline is replaced by that line wherever it's within 1% of it, anti-aliased. Without a clear image edge, the line is fitted to SAM's outline instead. Verticals stay within 3° of vertical. Where a side mostly runs out of frame, SAM's gaps of up to 0.3% (12 px) along the border are filled. Rigid protected objects (windows, doors, frames, mirrors, skirting; not curtains) get the same treatment for their own sides, applied all along a side (within 4%), because those sides are straight even where SAM's outline dips far from them; but only on image edges, because SAM's outline of an arch's top looks flat. A line only applies between its first and last supporting columns, so a mirror's straight sides don't carry on up into its arch.
2. **Band matting.** Within 0.4% (16 px) of the remaining outline, each pixel is compared with the local wall colour (`wall_dist`: shadow-tolerant) and with the local colour across the edge; the nearer one wins, softly. Where the two colours are within 4–12 ΔE of each other (white trim on a cream wall), a straightened side decides, crisply, or else SAM's outline, barely smoothed (σ 2 px). Next to a curtain, SAM's outline always decides: SAM's curtain masks are tight, and a curtain's shaded folds match the wall's colour.
3. **Foliage.** Inside SAM's `plant` masks, and in the gap of up to 1.6% (64 px) between them and SAM's wall outline, within the wallpaper area: wall-coloured pixels are wall (6–12 ΔE, with darkness counted at 0.7 rather than 0.35, because leaves are much darker than the wall behind them, while shade on the wall is not).
- `B` = masked blur of the plate over the pixels that are wall for certain (σ 3 px at 2K, scaled with resolution), filled in from wider blurs where needed: what the bare wall looks like at each pixel.
- `S` = the luminance of `lin(B) / mean_wall_colour_linear`, the same in every channel: the light changes only brightness, not colour (owner, 8 Dec 2026; with the light's colour cast kept, m13's grey mural turned blue). Normalised so the 98th percentile on the wall is 1.0, unless that leaves the wall's median below 0.7 (a bright sun patch on a dark wall): then the median is 0.7 and brightness above 1.0 rolls off smoothly towards 1.2. Evenly lit walls are unchanged.

### 3.7 Confidence and issues
Start at 1 and subtract per issue *(start values, `engine/prep/pipeline.py`)*: `two_walls`, `plate_changed_room`, `key_failed` and `surfaces_missing` 0.35, `scale_unknown`, `edge_leak` and `edge_sliver` 0.3, `small_wall` (under 12% of the image) 0.2, `weak_wall_mask` (score under 0.5), `scale_uncertain` and `wall_too_tall` (§3.5) 0.15, `ceiling_not_visible`, `floor_not_visible`, `low_line_support` (under 30%) and `plate_failed` 0.1, `ceiling_estimated` 0.05. `framed_area` is recorded but costs nothing (since round 3: the key matte handles frames, and all three framed rooms it held back were good). Blocking issues (needs a fix whatever the score): `plate_changed_room`, `scale_unknown`, `geometry_implausible`, `key_failed`, `edge_leak`, `edge_sliver`, `surfaces_missing`. `not_a_room` and `no_wall` exclude.

States: ≥ 0.8 and no blocking issue → proposed **Ready** (the admin still clicks approve); 0.5–0.8 → **Needs a fix**; < 0.5 or unsupported geometry → **Excluded**.

### 3.8 Manual fix inputs (admin fixer)
Implemented in `engine/prep/fix.py` (Phase 2, 8 Dec 2026). A fix is stored as JSON on the mockup (`fix_json`, with `fixed_by` and `fixed_at`) and replayed every time the mockup is prepared, so it survives re-preparation. Coordinates are shares of the plate's width and height, so a fix applies at any plate size.
- **Corners:** four corners dragged by the admin (TL, TR, BR, BL: where the wall meets the ceiling and the floor, possibly outside the photo) replace the main wall's detected lines in 3.4 (`geometry.from_corners`). Its height is the ceiling height; its width comes from the same angled-wall maths. Other walls keep their own geometry, drawn from the corner they share with the main wall. The fixer starts from the detected corners (`metrics.wall_corners`).
- **Brush strokes** (`add` or `remove`, a radius and a polyline, painted in order) change the wall mask before it's refined: the key-colour alpha before the planes are split and the guided filter snaps the edge onto the plate (3.6 step 4), or the colour matte's core before band matting.
- **"Wall colour only" strokes** (`wall`, owner, 8 Dec 2026, after mockup 9's tree-branch sconce): inside the stroke, the finished alpha is decided by colour alone, after the refine (`mask.colour_brush`): pixels that look like the wall, judged against the wall colour carried in from the paper around, get paper; the rest get none. Ramp 6–12 ΔE, darkness counted at 0.35, so the object's own shadow on the wall gets paper (lit darker by the light map) while its metal, wood or leaves don't. For fine objects the key model doesn't paint between and the guided filter turns into a soft halo round: lamps, plants, chair legs.
- **Ceiling height** replaces both the 8 ft default and the vision model's estimate in 3.5, for every wall.
- **Surfaces** (owner, 8 Dec 2026): where the paper goes in the owner's words, with the number of surfaces and walls, replacing the surfaces call's answer (3.1). Used when the vision model chose the wrong surfaces (141: only the decal area; 194: a narrow side wall too; 53: painted wardrobe doors). The key-colour call is asked again; the clean plate too only when it covers several surfaces.
- **Sharp edges** (`sharp_edges`, 8 Dec 2026, after 141's daisies and curtain): where the plate shows no edge for the guided filter to follow, the key's own edge is kept instead of a 20 px blur (3.6 step 4). On the 40 Ready mockups it would sharpen most blurred low-contrast edges (archways, trim, skirting, a teddy bear) but also show the key's slight wobble along a straight edge (m11), so it's per mockup, not the default.
- **Accept** (owner, 8 Dec 2026): issues the owner has judged fine on the renders (`fix.ACCEPTABLE`: `plate_changed_room`, `key_failed`, `surfaces_missing`, `edge_leak`, `edge_sliver`), such as a plate check tripped by a glass top whose reflection rightly changed with the wallpaper (332). Never what the photo is (`not_a_room`, `no_wall`).
- **Size looks right** (owner, 15 Dec 2026: "no idea" how high a photo's ceiling is, "and not sure if any one from ops would"). When an estimated size is all that keeps a mockup from Ready (`fix.SIZE_NOTES`: `ceiling_estimated`, `ceiling_not_visible`, `floor_not_visible`, `low_line_support`, `scale_uncertain`), its page asks whether the wallpaper looks the right size next to the furniture. Yes (`POST /mockups/{id}/size-ok`) accepts those notes and scores the mockup again, without preparing it: nothing in the picture changes. The admin still approves. Not offered with any blocking issue or `wall_too_tall`.
- **Re-run:** the whole preparation runs again with the fix, replaying the mockup's own record of model answers (`engine/prep/record.py`, in `record/`), so it costs nothing, takes about 30 s, and only the stages after the fix produce anything new. The record is keyed on what was asked (prompt, instruction, size, attempt), not on the image's bytes, and an answer is reused only for essentially the same input image (a 64 px greyscale fingerprint within 3 levels on average). That's needed because OpenCV's resize differs slightly between arm64 and x86_64: the shared content-hash caches missed every call when a mockup prepared on the Mac was prepared again on the server (8 Dec 2026), and a missed AI step can come back different.
- **New plate** (15 Dec 2026): because a re-run replays the record, Prepare again can never change the plate. The mockup page's **Redo blank wall** button (New plate until the evening of 15 Dec) can (`POST /mockups/{id}/prepare` with `new_plate`; about $0.15): the record forgets the plates, the keys painted on them and their SAM masks, keeps the descriptions of the photo, and numbers the next plates past those already asked for (`record/first_plate.txt`), so the shared cache can't answer with an old one. Corners and strokes are replayed; accepted issues are dropped, since they were judged on the old plate's renders.
- **Issues a fix resolves.** A fix stands for the admin's judgement on what it changed, so it clears the issues of that kind (`fix.CLEARS`): brush strokes clear `key_failed`, `edge_leak`, `edge_sliver`, `surfaces_missing` and `weak_wall_mask`; corners clear `geometry_implausible`, `low_line_support`, `ceiling_not_visible`, `floor_not_visible`, `scale_unknown` and `scale_uncertain`; a ceiling height clears `ceiling_estimated` and `scale_uncertain`. Implausible corners raise `geometry_implausible` again. The fixer's tools can't resolve `plate_changed_room`, `two_walls`, `not_a_room` or `no_wall`: those stay, so the mockup stays out of Ready, unless the owner accepts one of the first two kinds of issue on the renders (Accept above). The resolved issues are kept in `metrics.issues_cleared`. Confidence and state are then scored as usual (3.7), and the admin still approves.

## 4. Render (per design and mockup)

Inputs: template, design file, kind, size in inches, optional overrides (`offset_in` and `offset_y_in` for a mural, in inches from the wallpaper area's top-left; `repeat_in` for a pattern).

1. **Design in wall inches.** Pre-scale the design so one design pixel is about one output pixel at the wall's nearest point (downscale with area interpolation; never upscale beyond the source).
2. **Mural.** Height = the wallpaper area's height (ceiling to skirting, or the framed area) and width from the design's aspect, unless a size is given. If that's narrower than the area, the mural takes the area's width instead and is cropped top or bottom, so it always covers the whole area, like a made-to-measure mural. Choose the offset along the axis with spare artwork that maximises visible salient artwork: warp a saliency map at ¼ resolution for 80 candidate offsets and score `Σ saliency × (alpha − 0.5 × protect)`, so artwork behind a mirror, window or door counts against an offset. Reflection fills only the area's outermost fringe; the design is never stretched.
0. **Several walls.** Patterns and murals are placed on the unfolded wall (§3.4), then each plane warps its part with its own homography: the pattern carries on round a corner, and a mural spans the walls as one piece.
3. **Pattern.** Tile at `repeat_in` wide (default 28), height from the tile's aspect. One design file is one repeat: it spans the panel width and repeats down the wall and across into the neighbouring panels. Tiles start at the wallpaper area's top-left corner and repeat endlessly, so the pattern covers the wall wherever it goes. (Each pixel's coordinates are folded into one tile before `remap`; OpenCV's wrap border alone, with cubic interpolation, turns black a few repeats out.) Later: half-drop repeats.
4. **Warp** with `P · scale/offset matrix`, bicubic. For strong minification (far end of an angled wall), supersample 2× and downscale to avoid moiré.
5. **Light:** `DS = srgb(lin(D) × S)`.
6. **Composite:** `out = I + alpha × (DS − B)`. This replaces the wall's contribution and keeps photo grain, contact shadows and soft edges.
7. **Views** (Phase 4, `engine/render/view.py`): a render of any box of the plate at any output size. The template's arrays are cropped and resized at their stored resolution (so a view needs far less memory than the 4K template), the corners and pixels per inch scaled to match, and the design resampled from its own file for that view: never an enlarged render. The review grid's preview is the whole plate at 1600 px; Full size is the slot's frame at the plate's resolution; each export is its crop box at the export's size. A mural's automatic placement (2) is judged on the pixels in view, so it's fixed on the first preview and passed as `offset_in`/`offset_y_in` to every later view, which then shows it exactly as reviewed.

## 5. Render QA (automatic)
Implemented in `engine/qa.py`, at 1600 px.
- **Design fidelity:** recover the lit design from the render by undoing the composite (`out − I + B`) and dividing out `S`, then compare with the placed design layer on pixels where `alpha > 0.95` and the light isn't near black: SSIM ≥ 0.95 *(start value)*. Comparing in image space with the placed layer is equivalent to inverse-warping and comparing with the source, and catches clipping and lighting extremes.
- **Coverage:** at least 15% of the image is wallpaper *(start value; lower for some slots is fine, record it)*.
- **Scale sanity:** the pattern's vertical repeat, measured by autocorrelation down a strip of the rendered design layer at the area's centre, matches `repeat_h_in` × the local pixels per inch within 2%. Skipped when the pattern has no clear vertical repeat there (vertical stripes, for example).
- **Clipping:** under 2% of wall pixels blown out or crushed where the design itself isn't *(start value)*. Pixels in a sun patch (light map above 1.0, §3.6) don't count: there the paper may blow out, as it would in a photo.

**Edge leak** (at preparation, `mask.edge_leak`; blocking issue `edge_leak`): old wall that would still show. Unpapered pixels (alpha < 0.1) inside what SAM is sure is wall (its masks of the walls being papered, shrunk by 0.5% of the long side, away from ceiling, floor, protected objects, plants and wainscoting), within 6 ΔE of the local wall colour, in patches that touch the paper (within 1%), at least 0.01% of the image and at most 3% (bigger is a whole wall left plain on purpose). Over 0.05% of the image: needs a fix *(start values)*. In panel, arch, niche and headboard frames, patches narrower than 8 in are the mouldings and stiles between panels, left plain on purpose, and don't count (round 1 of the library review: 35 and 175 were flagged for them alone).
**Edge sliver** (at preparation, `mask.edge_sliver`; blocking issue `edge_sliver` since round 4): a thin line along the paper's edge that doesn't belong to the wall next to it, such as a strip of the next wall papered at the frame's edge, or old wall left between the paper and an object. Measured as the share of the paper's edge with wall-coloured pixels just outside it (4 px at 4K) and something that isn't wall just beyond (10 px). Over 0.15 needs a fix: the one bad room in round 4 scored 0.21 (b-EM321, a strip of the next wall), every good room 0.094 or less *(calibrated on one bad room; recheck as the library grows)*.

**Surfaces** (at preparation; blocking issue `surfaces_missing`): every surface the surfaces call listed has paper. Papered surfaces are counted as runs of image columns with paper in them (a column counts when 2% of its height is paper; a run is at least 1% of the width: panels side by side), or as wall planes, whichever is more; fewer than the surfaces listed, or fewer planes than walls listed, needs a fix (round 3: m16's third panel, m17's second wall).

A failure sets `qa_failed` with the reason; the UI shows it in review rather than as a finished image.

## 6. Exports
See HANDOVER §8. The Etsy shape follows the slot's frame (landscape 4:3, portrait 3:4, near-square 1:1); the listing's first photo is always 4:3. As built (Phase 4, `engine/exports.py`):
- **Default crop:** the largest box of the export's shape inside the frame (the photo, or a close-up), placed to show the most wallpaper while the wallpaper's centroid stays in the crop's middle 70%; centred on the centroid when no placement keeps it there. **People and pets stay whole** (owner, 9 Dec 2026, after a Shopify crop cut a cat): a room whose descriptor has people or pets gets their boxes once from SAM 3 on the plate (`person`, and each pet kind the vision model saw: $0.005 a prompt, kept in `descriptor_json["subjects"]` and the mockup's record). Every default crop must contain them with 2% of the photo around them; the centroid's zone gives way when both can't hold, and a subject is let go only when it's bigger than the crop. Boxes are shares of the photo, so they apply at any resolution; a dragged box keeps its size and the export's shape (`fit_box`).
- **Close-up** (a detail slot cropped from a wide room): `close_up_box` frames mostly wallpaper with some furniture or floor at its lower edge; it's rendered as a view of that box, so at export size the design is resampled from its file rather than enlarged.
- **Export:** each crop box is rendered as a view at the export's exact size from `plate.png` and the design file, checked for design fidelity (§5), and written as an sRGB JPG with the ICC profile and no other metadata. Etsy files take the highest quality of 88, 85, 82, 80 that fits 1 MB; Shopify files are quality 88. About 1 s per export.

## 7. Lessons from the demo
What went wrong on the first real mockup, and the fix that worked. SAM 3 should remove most of these, but the checks are worth keeping as tests.

| Problem | Fix |
|---|---|
| Ceiling detection hit the top of a mirror arch in two column bands | Fit the line on bands near the median only |
| "Floor" was found at the bedding, which has the wall's hue | Use only wall-coloured pixels connected to the strip under the ceiling; take the lowest row that at least 4% of columns agree on |
| Soft shadow edges split the wall mask | Close small gaps only where colour still matches the local wall (shadow-tolerant distance) |
| Wall visible between plant leaves was missed | Add small wall-coloured pockets close to the wall |
| That rule also grabbed a pillow edge and a dark gap beside the mattress | Bound the brightness difference on both sides (not brighter than the wall, not much darker) |
| Mirror reflection of the wall was treated as wall | Protect large wall-coloured regions that are not connected to the wall, with their whole outline plus a margin |
| A colour reference blurred with a small radius was zero far from the wall | Use a wide-radius wall colour estimate for far-away comparisons |
| Deep contact shadow next to the bed post stayed as original wall | Not solved with colour rules; expected to be solved by SAM 3's object masks |
| The main flower of the mural landed behind the mirror | Add the protected-object penalty to mural placement (§4.2), plus the manual nudge |
| The speckle near petal edges looked like a mask bug | It was the design's own dry-brush texture, reproduced 1:1; check the source before "fixing" |

Phase 1 test set, first review (owner, 8 Dec 2026): most rooms bad, for edges and stretching. Causes and fixes:

| Problem | Fix |
|---|---|
| Mural stretched into streaks at the wall's sides or top | Edge replication filled wall the mural didn't reach. Murals now cover the area (§4.2), and the wall plane grows to hold a wall taller than assumed (§3.4) |
| Band of old wall round mirrors, windows and curtains | Protected objects were enlarged by 0.4% as a safety margin. Not any more; the matte finds the edge (§3.6) |
| Wavy line along the ceiling, cornice, skirting and window tops | SAM's outline is coarse. Straight edges snap to the image edge (§3.6, step 1) |
| Plain wall left round and between a plant's leaves | SAM masks a plant as a blob. `plant` prompt plus colour inside it (§3.6, step 3) |
| Pattern over the wainscoting | The vision model's "wainscot_above" wasn't acted on. `wainscoting` prompt (§3.3) |
| A hole where sunlight fell on the wall | SAM's `window` prompt found the light's window shape. Dropped when it lies on SAM's wall (§3.3) |
| Wallpaper showing through a beige curtain's edge | Its shaded folds match the wall's colour. SAM's curtain outline decides next to curtains (§3.6, step 2) |
| Broken band of wallpaper over the skirting | SAM's wall mask took in part of a white skirting, which colour can't separate from a light wall. `baseboard` prompt (§3.3) |

Second review (owner, 8 Dec 2026): 1 of 28 good. The colour matte's rules on SAM's coarse masks had stopped improving. Causes and fixes:

| Problem | Fix |
|---|---|
| Old wall left round lamps, lamp rings, beds, pillows, hair, toys, chairs, sofas, plants, glass, handrails, sockets | Key-colour matte (§3.6): the image model marks the wall itself, including gaps and lamp rings; edges refined onto the plate |
| Too much papered over (bed top, flowers, wooden trim) | The same: the key follows the objects, not SAM's ±16 px outline |
| Stray dot of paper on the ceiling | Keyed islands under 0.02% of the image are dropped |
| Only one wall papered where the original had wallpaper on several (m04, m12, m16, m18) | Surfaces call plus several planes (§3.1, §3.4) |
| Grey mural turned blue (m13) | Neutral light map; dark walls with a sun patch lifted (§3.6) |

Third review (owner, 8 Dec 2026): 21 of 29 good; 6 of the 8 bad rooms passed QA. Causes and fixes:

| Problem | Fix |
|---|---|
| Old wall between leaves and flowers (m01, m02, m06, m11) | The model had painted the gaps; the key was cut 3% from SAM's walls, inside SAM's plant blob, and small gaps were dropped as specks. Keyed areas anchored to walls or plants are kept whole, specks inside plants kept (§3.6 step 1) |
| Third panel bare (m16) | SAM's walls missed it, so the same cut dropped it. Kept whole now (§3.6 step 1) |
| Second wall bare in a corner shot (m17) | The surfaces rule fell back to one target wall. A corner shot without wallpaper papers both walls (§3.1) |
| Paper over the foot of a sconce's arm (m09), a lantern's bracket (m22) | The model painted over them. `lamp` prompt; only wall-coloured key inside lamps (§3.6 step 3) |
| Room with a missing surface marked Ready | `surfaces_missing` check (§5) |
| Three good framed rooms held back as Needs a fix (m08, m21, m22) | `framed_area` costs no confidence (§3.7) |
| A good room excluded for `plate_changed_room` (m12) | Not a false alarm: the clean plate invented a chair rail and wainscot panelling under the paper, on both walls. The check stays as it is |

Fourth review (owner, 8 Dec 2026): 27 of 29 good (93%). Both bad rooms flagged once `edge_sliver` became blocking:

| Problem | Fix |
|---|---|
| A strip of wallpaper on the next wall at the frame's edge, marked Ready (b-EM321) | `edge_sliver` blocking over 0.15 (§5) |
| Paper edges blurred where wall and ceiling are almost the same colour (b-EM321) | On a low-contrast edge the guided filter turns into a blur about 20 px wide. Phase 2 (8 Dec 2026, after the same blur on 141's daisies and curtain): the fix's sharp edges option keeps the key's own edge where the plate is flat (§3.6 step 4, §3.8). Per mockup, because mockups already marked good must stay as the owner saw them. Out-of-focus objects (m12's headboard, m02's salt lamp) keep enough contrast for the filter, so the option leaves them alone |
| Old wall round lamp holders, paper on pillow flowers (m20) | Still Excluded: the key failed its check twice and the colour matte isn't good enough |

## 8. Performance
Demo: preparation about 2 s and render about 1.2 s for 1856 × 2464 on one CPU core (classical mask). Ten renders run in parallel on RQ workers. Keep templates memory-mapped or cached in the worker to avoid reloading per render.

Phase 1, owner's Mac, 4K plates, with every model call cached: preparation 17.5 s per room (median, 3 rooms at a time; the key matte and its checks are most of it), render 2 s per design (median). The 30-room test set prepares and renders in about 270 s, 3 rooms at a time. With fresh calls, the image task adds 35–60 s and SAM about 2 s a prompt, 4 at a time.
