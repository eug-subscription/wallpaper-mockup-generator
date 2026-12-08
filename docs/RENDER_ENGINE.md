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
| `meta.json` | `template_version` (3), plate size, `corners_px` (4×2: TL, TR, BR, BL of the wall plane), `wall_w_in`, `wall_h_in`, `px_per_in` (at wall centre), `px_per_in_max` (nearest point), `area_in` (wallpaper area on the wall plane: x0, y0, x1, y1), `plate_kind`, `state`, `confidence`, `issues[]`, `descriptor`, `metrics`. To add in Phase 4: `safe_zone` for export crops |
| `preview_checker.jpg` | Checkerboard (12 in squares) rendered on the wall, for the admin gate |

## 3. Preparation pipeline (once per mockup)

### 3.1 Describe (vision model, via the AI provider interface; kie.ai by default)
One call returns the descriptor (HANDOVER §6.1) plus preparation hints:
- which wall is the target (largest visible wall, or the accent wall)
- whether that wall already has wallpaper, art, text or logos
- whether the wall is frontal or angled
- whether the wallpaper area is inside an arch, niche, panel or headboard frame
- estimates of the ceiling height and of the visible wall's real width, judged from furniture (for scale, 3.5)
- whether it's a room photo at all (product shots of wallpaper rolls are excluded)

It runs on Gemini 3.6 Flash, with 3.8 Flash as a fallback (3.8 is often paused on kie.ai). The photo goes inline as base64, at most 1024 px on the long side. Prompt and schema: `engine/prep/describe.py`.

### 3.2 Plate
One image-model call per mockup (Nano Banana 2.1 at 4K via the AI provider interface; kie.ai by default) does both jobs. The result is downloaded immediately (kie.ai deletes generated files after 14 days) and resized to the original's shape with a 4096 px long side.
- **Clean plate**, if the target wall has wallpaper, a mural, art, text or logos: the model repaints *only that wall* as plain matte paint in a light warm neutral, keeping everything else (prompt: `engine/prep/plate.py`).
- **Upscale only**, otherwise: the model reproduces the photo at 4K (HANDOVER §2.2), so every export crop (Etsy 4:3, 3:4 or square; Shopify square) needs no further enlargement.
- **Verify** against the original at 384 px on the long side, where the model's invented fine texture disappears but an added, moved or removed object doesn't. Compared outside the target wall (dilated by 3%) for clean plates, everywhere for upscales. Pass: mean SSIM ≥ 0.85, worst 24 px tile ≥ 0.45, shift ≤ 2 px *(start values)*. On a fail, retry once, then mark `plate_changed_room` (needs a fix).
- **Restore colours:** the model shifts colours slightly (about 7 levels in tests). Outside the target wall, the plate keeps the model's fine detail but takes the original's low frequencies (below about two original pixels), so colours and shapes are the original's.
- Record `plate_kind` (`clean`, `upscaled` or `original`).
- Not done: a dedicated-upscaler comparison (HANDOVER §14 item 5). Nano Banana 2.1's 4K output kept the room aligned to under 1 px and passed verification, so a second upscaler wasn't needed for Phase 1.

### 3.3 Segment (SAM 3 via fal.ai)
- Runs on the plate, downscaled to 2048 px. Text prompts: `wall`, `floor`, `ceiling`; objects to protect: `mirror`, `window`, `door`, `picture frame`, `baseboard`, `curtain`; and `plant` (§3.6). That's 10 calls, about $0.05. SAM's wall mask sometimes takes in part of a white skirting board, so the skirting is asked for separately. Objects in front of the wall (furniture, plants, people) are already left out of SAM's wall mask.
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
- Issues: `low_line_support`, `two_walls` (from the vision model; v1 picks the larger wall and needs a fix), `geometry_implausible`.

### 3.5 Scale
- Default: floor-to-ceiling = `ceiling_ft` (8 ft = 96 in). `px_per_in` follows from the wall height in pixels at the wall centre.
- The vision model's ceiling estimate replaces 8 ft only when it differs by more than 15% *(start value)*: issue `ceiling_estimated`.
- Cross-check: the vision model's estimate of the visible wall width gives a second scale. If it disagrees with the ceiling-based one by more than 25%, raise `scale_uncertain`.
- If the ceiling or floor line is out of frame (common: photos crop the ceiling, furniture hides the floor), scale comes from the visible-width estimate, and the missing line is placed parallel to the other one: issues `ceiling_not_visible`, `floor_not_visible`. With no estimate, `scale_unknown` (needs a fix: the admin sets it).
- `wall_w_in` from the angled-wall width above; square pixels and a vertical wall assumed.

### 3.6 Wall matte, wall colour, light map
SAM's masks come from low-resolution logits: at 4K their outline is up to about 16 px off and wavy, and a plant is masked as one blob. The matte (`engine/prep/mask.py`) fixes that in three steps. Distances are shares of the plate's long side (px at 4K in brackets).
1. **Straight edges.** For each side of the wall (top, bottom, left, right), the strongest image edge is found in each column within 1% (41 px) of SAM's outline, averaged over 5 columns so texture cancels out. If at least 25% of the side's columns lie on one line (RANSAC, 2 px), SAM's outline is replaced by that line wherever it's within 1% of it, anti-aliased. Without a clear image edge, the line is fitted to SAM's outline instead. Verticals stay within 3° of vertical. Where a side mostly runs out of frame, SAM's gaps of up to 0.3% (12 px) along the border are filled. Rigid protected objects (windows, doors, frames, mirrors, skirting; not curtains) get the same treatment for their own sides, applied all along a side (within 4%), because those sides are straight even where SAM's outline dips far from them; but only on image edges, because SAM's outline of an arch's top looks flat. A line only applies between its first and last supporting columns, so a mirror's straight sides don't carry on up into its arch.
2. **Band matting.** Within 0.4% (16 px) of the remaining outline, each pixel is compared with the local wall colour (`wall_dist`: shadow-tolerant) and with the local colour across the edge; the nearer one wins, softly. Where the two colours are within 4–12 ΔE of each other (white trim on a cream wall), a straightened side decides, crisply, or else SAM's outline, barely smoothed (σ 2 px). Next to a curtain, SAM's outline always decides: SAM's curtain masks are tight, and a curtain's shaded folds match the wall's colour.
3. **Foliage.** Inside SAM's `plant` masks, and in the gap of up to 1.6% (64 px) between them and SAM's wall outline, within the wallpaper area: wall-coloured pixels are wall (6–12 ΔE, with darkness counted at 0.7 rather than 0.35, because leaves are much darker than the wall behind them, while shade on the wall is not).
- `B` = masked blur of the plate over the pixels that are wall for certain (σ 3 px at 2K, scaled with resolution), filled in from wider blurs where needed: what the bare wall looks like at each pixel.
- `S` = `lin(B) / mean_wall_colour_linear`, normalised so the 98th percentile of luminance on the wall is 1.0. Dividing by the mean wall colour removes the paint's tint and keeps the light's gradient and colour cast.

### 3.7 Confidence and issues
Start at 1 and subtract per issue *(start values, `engine/prep/pipeline.py`)*: `two_walls` and `plate_changed_room` 0.35, `scale_unknown` 0.3, `small_wall` (under 12% of the image) 0.2, `weak_wall_mask` (score under 0.5) and `scale_uncertain` 0.15, `ceiling_not_visible`, `floor_not_visible`, `low_line_support` (under 30%), `framed_area` and `plate_failed` 0.1, `ceiling_estimated` 0.05. Blocking issues (needs a fix whatever the score): `plate_changed_room`, `scale_unknown`, `geometry_implausible`. `not_a_room` and `no_wall` exclude.

States: ≥ 0.8 and no blocking issue → proposed **Ready** (the admin still clicks approve); 0.5–0.8 → **Needs a fix**; < 0.5 or unsupported geometry → **Excluded**.

### 3.8 Manual fix inputs (admin fixer)
- Four corners dragged by the admin replace 3.4.
- Brush strokes add to or remove from the core mask before 3.6.
- Ceiling height replaces the default in 3.5.
Re-run from the affected stage and store `fixed_by` and `fixed_at`.

## 4. Render (per design and mockup)

Inputs: template, design file, kind, size in inches, optional overrides (`offset_in`, `repeat_in`).

1. **Design in wall inches.** Pre-scale the design so one design pixel is about one output pixel at the wall's nearest point (downscale with area interpolation; never upscale beyond the source).
2. **Mural.** Height = the wallpaper area's height (ceiling to skirting, or the framed area) and width from the design's aspect, unless a size is given. If that's narrower than the area, the mural takes the area's width instead and is cropped top or bottom, so it always covers the whole area, like a made-to-measure mural. Choose the offset along the axis with spare artwork that maximises visible salient artwork: warp a saliency map at ¼ resolution for 80 candidate offsets and score `Σ saliency × (alpha − 0.5 × protect)`, so artwork behind a mirror, window or door counts against an offset. Reflection fills only the area's outermost fringe; the design is never stretched.
3. **Pattern.** Tile at `repeat_in` wide (default 28), height from the tile's aspect. One design file is one repeat: it spans the panel width and repeats down the wall and across into the neighbouring panels. Tiles start at the wallpaper area's top-left corner and repeat endlessly, so the pattern covers the wall wherever it goes. (Each pixel's coordinates are folded into one tile before `remap`; OpenCV's wrap border alone, with cubic interpolation, turns black a few repeats out.) Later: half-drop repeats.
4. **Warp** with `P · scale/offset matrix`, bicubic. For strong minification (far end of an angled wall), supersample 2× and downscale to avoid moiré.
5. **Light:** `DS = srgb(lin(D) × S)`.
6. **Composite:** `out = I + alpha × (DS − B)`. This replaces the wall's contribution and keeps photo grain, contact shadows and soft edges.
7. **Preview and full:** write a 1600 px preview for the grid and keep the full-resolution render for exports.

## 5. Render QA (automatic)
Implemented in `engine/qa.py`, at 1600 px.
- **Design fidelity:** recover the lit design from the render by undoing the composite (`out − I + B`) and dividing out `S`, then compare with the placed design layer on pixels where `alpha > 0.95` and the light isn't near black: SSIM ≥ 0.95 *(start value)*. Comparing in image space with the placed layer is equivalent to inverse-warping and comparing with the source, and catches clipping and lighting extremes.
- **Coverage:** at least 15% of the image is wallpaper *(start value; lower for some slots is fine, record it)*.
- **Scale sanity:** the pattern's vertical repeat, measured by autocorrelation down a strip of the rendered design layer at the area's centre, matches `repeat_h_in` × the local pixels per inch within 2%. Skipped when the pattern has no clear vertical repeat there (vertical stripes, for example).
- **Clipping:** under 2% of wall pixels blown out or crushed where the design itself isn't *(start value)*.
A failure sets `qa_failed` with the reason; the UI shows it in review rather than as a finished image.

## 6. Exports
See HANDOVER §8. The Etsy shape follows the mockup (landscape 4:3, portrait 3:4, near-square 1:1; slot 1 always 4:3). Crops are computed from `safe_zone`; the design layer is re-rendered at export resolution from the original design file, not enlarged from the preview.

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

## 8. Performance
Demo: preparation about 2 s and render about 1.2 s for 1856 × 2464 on one CPU core (classical mask). Ten renders run in parallel on RQ workers. Keep templates memory-mapped or cached in the worker to avoid reloading per render.

Phase 1, owner's Mac, 4K plates, with every model call cached: preparation 4–9 s per room (the matte is most of it; 2–4 s before the matte of §3.6), render 2–3 s per design. The 30-room test set prepares and renders in about 150 s, 3 rooms at a time. With fresh calls, the image task adds 35–60 s and SAM about 2 s a prompt, 4 at a time.
