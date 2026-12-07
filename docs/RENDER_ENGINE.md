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
| `template.npz` | `alpha` (H×W float16, soft wall mask), `core` (uint8 hard mask), `B` (H×W×3 float16, local wall colour, sRGB 0–255), `S` (H×W×3 float16, linear light map), `protect` (uint8: mirrors, windows, frames) |
| `meta.json` | `template_version`, image size, `corners_px` (4×2: TL, TR, BR, BL of the wall plane), `wall_w_in`, `wall_h_in`, `px_per_in` (at wall centre), `ceiling_ft`, `plate_kind`, `confidence`, `issues[]`, `safe_zone` (wall centroid and bounding box for export crops), `descriptor` |
| `preview_checker.jpg` | Checkerboard (12 in squares) rendered on the wall, for the admin gate |

## 3. Preparation pipeline (once per mockup)

### 3.1 Describe (vision model, via the AI provider interface; kie.ai by default)
One call returns the descriptor (HANDOVER §6.1) plus preparation hints:
- which wall is the target (largest visible wall, or the accent wall)
- whether that wall already has wallpaper, art, text or logos
- whether the wall is frontal or angled
- whether the wallpaper area is inside an arch, niche, panel or headboard frame
- visible reference objects with typical sizes (door about 80 in tall, bed heights, sofa seat height)

### 3.2 Plate
- **Clean plate**, if the target wall has wallpaper, art, posters, text or logos: ask the image model (Nano Banana, via the AI provider interface; kie.ai by default) to repaint *only that wall* as plain matte paint in a neutral light colour, keeping everything else. Download the result immediately (kie.ai deletes generated files after 14 days), then verify: SSIM between original and plate outside a rough wall mask ≥ 0.92 *(start value)*; otherwise retry once, then mark `needs_fix` with the issue `plate_changed_room`.
- **Upscale**, if the plate is too small for the export crops (HANDOVER §8): upscale the plate once to 4K (HANDOVER §2.2), so every export crop (Etsy 4:3, 3:4 or square; Shopify square) needs no further enlargement. Test Nano Banana 4K output (via the AI provider interface; kie.ai by default, downloaded immediately) against a dedicated upscaler; reject results that alter content (same SSIM check on a downscaled copy).
- Record `plate_kind`.

### 3.3 Segment (SAM 3 via fal.ai)
- Text prompts: `wall` (choose the instance matching the target wall from 3.1), plus objects to protect: `mirror`, `window`, `picture frame`, `door`, `curtain`, and foreground objects if useful.
- Core mask = target wall instance minus protected instances.
- For arch, niche, panel or headboard walls, the core mask is the framed area only. Mouldings and frames stay outside it.
- fal.ai takes one text prompt per request, so this is one call per prompt (about six per mockup).
- Verify the endpoint (`fal-ai/sam-3/image`), prompt format and limits against fal.ai's current docs before coding. Send the photo as a data URI with `sync_mode` on and the header `X-Fal-Store-IO: 0`, so neither the photo nor the masks are kept on fal's servers or public CDN.

### 3.4 Geometry
- **Frontal wall** (demo case): ceiling and floor lines are horizontal; the wall plane spans the image width. See `detect_lines`.
- **Angled wall:** fit lines to the wall mask's top and bottom boundaries (ceiling and skirting/floor edges) and its vertical edges (wall corners, or image borders if the wall runs out of frame). Intersect them to get four corners. Where the wall runs out of frame, extend along the vanishing direction.
- Use skirting-board top as the bottom of the wallpaper area and the floor line for scale.
- Homography `P`: wall inches → image pixels, from `(0,0),(w,0),(w,h),(0,h)` to `corners_px`.
- Issues: `low_line_support`, `corner_out_of_frame`, `two_walls` (v1: exclude or pick the larger wall).

### 3.5 Scale
- Default: floor-to-ceiling = `ceiling_ft` (8 ft = 96 in). `px_per_in` follows from the wall height in pixels at the wall centre.
- Cross-check with reference objects from 3.1. If they disagree by more than 15% *(start value)*, adopt the object-based scale when two or more objects agree, and raise `scale_uncertain` otherwise.
- If the ceiling or floor is not visible (detail shots), scale comes from reference objects only; with none, raise `scale_unknown` (needs a fix: the admin sets it).
- Aspect of the wall plane: `wall_w_in` from the homography with the known height, assuming square pixels and a vertical wall.

### 3.6 Soft mask, wall colour, light map
These carry over from the demo (`wall_mask`, `prepare`):
- `B` = masked blur of the plate over the core mask (σ about 3 px at 2K; scale with resolution): what the bare wall looks like at each pixel.
- `alpha` = 1 inside the eroded core. In a narrow band around the core it falls off with the shadow-tolerant colour distance to `B` (`wall_dist`: darker pixels are forgiven, brighter or differently coloured ones aren't). This gives clean edges around leaves, hair and fabric.
- `S` = `lin(B) / mean_wall_colour_linear`, normalised so the 98th percentile of luminance on the wall is 1.0. Dividing by the mean wall colour removes the paint's tint and keeps the light's gradient and colour cast.

### 3.7 Confidence and issues
Score 0–1 from *(start values)*:
- wall mask area share and compactness
- line support for each of the four wall edges
- agreement between scale estimates
- plate verification result
- checkerboard sanity: warped squares stay within the mask and their size varies smoothly

States: ≥ 0.8 and no blocking issue → proposed **Ready** (the admin still clicks approve); 0.5–0.8 → **Needs a fix**; < 0.5 or unsupported geometry → **Excluded**.

### 3.8 Manual fix inputs (admin fixer)
- Four corners dragged by the admin replace 3.4.
- Brush strokes add to or remove from the core mask before 3.6.
- Ceiling height replaces the default in 3.5.
Re-run from the affected stage and store `fixed_by` and `fixed_at`.

## 4. Render (per design and mockup)

Inputs: template, design file, kind, size in inches, optional overrides (`offset_in`, `repeat_in`).

1. **Design in wall inches.** Pre-scale the design so one design pixel is about one output pixel at the wall's nearest point (downscale with area interpolation; never upscale beyond the source).
2. **Mural.** Height = wall height and width from the design's aspect, unless a size is given. Choose the horizontal offset that maximises visible salient artwork: warp a saliency map at ¼ resolution for about 80 candidate offsets and score `Σ saliency × alpha` (demo: `render`). To add: a penalty when the most salient region falls behind a protected object, and a vertical offset when the mural is taller than the wall. Outside the mural's extent, replicate the edge (flag it if the mural is narrower than the visible wall).
3. **Pattern.** Tile at `repeat_in` wide (default 28), height from the tile's aspect. Tiles start at the wall's top-left corner. Later: half-drop repeats.
4. **Warp** with `P · scale/offset matrix`, bicubic. For strong minification (far end of an angled wall), supersample 2× and downscale to avoid moiré.
5. **Light:** `DS = srgb(lin(D) × S)`.
6. **Composite:** `out = I + alpha × (DS − B)`. This replaces the wall's contribution and keeps photo grain, contact shadows and soft edges.
7. **Preview and full:** write a 1600 px preview for the grid and keep the full-resolution render for exports.

## 5. Render QA (automatic)
- **Design fidelity:** inverse-warp the wall region, divide by `S`, and compare with the placed design on pixels where `alpha > 0.95`: SSIM ≥ 0.95 *(start value)*.
- **Coverage:** at least 15% of the image is wallpaper *(start value; lower for some slots is fine, record it)*.
- **Scale sanity:** pattern repeat in pixels matches `repeat_in × px_per_in` within 2%.
- **Clipping:** no large blown-out or crushed areas introduced on the wall.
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

## 8. Performance
Demo: preparation about 2 s and render about 1.2 s for 1856 × 2464 on one CPU core (classical mask). Ten renders run in parallel on RQ workers. Keep templates memory-mapped or cached in the worker to avoid reloading per render.
