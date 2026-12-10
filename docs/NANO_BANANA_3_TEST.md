# Nano Banana 3 vs 2.1: test plan

**Status:** planned, not run (owner, 10 Dec 2026: "create a doc that explains what we need to test and we will come back later"). Run it before Phase 5 prepares the rest of the library (164 photos), so they're made with the better model.

## The question
Google released Nano Banana 3 on 8 Dec 2026. Should new room photos be prepared with it instead of Nano Banana 2.1, which the app uses today for every image call (`AI_IMAGE_MODEL=nano-banana-2-1`)?

## What we know (kie.ai's pages, 10 Dec 2026)
- **Price:** the same as 2.1 up to 4K: 1K 4 credits ($0.02), 2K 6 ($0.03), 4K 9 ($0.045); 8K 18 ($0.09). Failed tasks aren't charged.
- **API:** the same task call (`createTask`, then poll), model `nano-banana-3`, with `prompt`, `image_input` (URLs), `aspect_ratio` (`auto` keeps the input's shape) and `resolution` (1K–8K). New: `background` (`auto`, `transparent`, `opaque`).
- **No output format option:** results are "usually a JPEG" (a PNG only with a transparent background). 2.1 returns the PNG we ask for.
- **No claim that it leaves the rest of the photo untouched** or pixel-aligned. Its pages stress keeping objects, layout, light and exact colours consistent.
- **2.1 isn't deprecated:** still live and listed on kie.ai.
- Sources: [kie.ai Nano Banana 3](https://kie.ai/nano-banana-3), [API docs](https://docs.kie.ai/market/google/nano-banana-3), [pricing](https://kie.ai/pricing).

## Where the app uses the image model
Room photos only, never a design (CLAUDE.md non-negotiable 1). Two 4K calls per mockup (`engine/prep/pipeline.py`):
1. **Clean plate and upscale** in one call (`ask_plate`): removes the old wallpaper, art and text from the surfaces to be papered. A reply in another shape is thrown away and asked again, up to 3 times. The plate check then compares the room outside the wall with the original (`plate_ssim`, `plate_worst_tile`, `plate_shift`).
2. **Key-colour wall mask** (`_key`): the surfaces to be papered painted one flat colour, used only as a mask, with one retry. Checked the same way (`key_ssim`, `key_worst_tile`, `key_shift`), plus how much of the key lands on SAM's walls.

## What could go wrong with 3
1. **JPEG output.** JPEG blurs colour at sharp edges (chroma subsampling), and the wall mask is read from the edge of the key colour. Biggest risk: soft or fringed edges round furniture, plants and frames.
2. **The room moves or changes.** The engine needs the plate and the key aligned with the original to under 1 px (2.1 did that in Phase 1).
3. **Invented details.** 2.1 sometimes adds texture or features (m12's plate got a chair rail and panelling). 3 may be better or worse.
4. **Colour shift** outside the wall (2.1 shifts slightly; the original's colours are put back afterwards, RENDER_ENGINE §3.2).
5. **Wrong shape.** 2.1 sometimes answers 16:9 whatever the input; each such reply costs a retry.
6. **New-model hiccups:** refusals, timeouts or "channel paused" errors in its first weeks.

## Rooms
11 from the Phase 1 test set (`scripts/testset_mockups.json`): those that were hard for 2.1, including its two failures.

| Room | Why |
|---|---|
| m01, m02, m06, m11 | wall showing between leaves and flowers |
| m16 | a panel SAM missed |
| m09, m22 | a sconce's arm and a lantern's bracket painted over |
| m17 | a corner: two walls to paper |
| m12 | 2.1's plate invented panelling (Excluded) |
| m20 | 2.1's key mask failed its check (Excluded) |
| b-EM321 | a strip of paper on the next wall (Needs a fix) |

## What to measure, and the bar
For each room and each model:

| Measure | From | Bar for 3 |
|---|---|---|
| Plate check passes | `plate_ssim`, `plate_worst_tile`, `plate_shift` | at least as many passes as 2.1 |
| Key check passes | `key_ssim`, `key_shift`, `key_on_walls` | at least as many passes as 2.1 |
| Alignment | `plate_shift`, `key_shift` | under 1 px |
| Wall edges, invented details | the owner's Good/Bad marks on the contact sheet | at least as many Good as 2.1 |
| Wrong-shape replies, failures, retries | `run.log` | no more than 2.1 |
| Seconds per task, credits per task | `run.log`, the Costs page | similar; 9 credits at 4K |
| Design fidelity | QA (SSIM ≥ 0.95) | unchanged (the design never goes to the model) |

## Before running: code changes
1. **Output format:** `edit_image` sends `output_format: "png"` (`engine/ai/kie.py`). Check 3 ignores it rather than refusing the task; if it refuses, send it only for 2.1. The result's file type has to be read from the download (`decode` already reads JPEG and PNG).
2. **Side by side:** `make testset` writes to `scripts/out/testset/`. Add a way to write each model's run to its own folder (for example `OUT=scripts/out/testset-nb3`), and a contact sheet that puts the two models' plate, key and render for a room next to each other, with Good/Bad marks for each.
3. **Run with the model as a setting:** `AI_IMAGE_MODEL=nano-banana-3 make testset ARGS="m01 m02 …"`. The AI cache is keyed by model, so the runs don't mix. 2.1's answers for these rooms are already cached, so its side costs nothing.

## Cost and time
About $1.50 of kie.ai and fal.ai credit: 11 rooms × 2 image calls × $0.045 ≈ $1.00, plus SAM 3 on each new plate (11 calls × $0.005 per room ≈ $0.60), plus a few retries. About 30 minutes to run (35–60 s per image task), then the owner's review on the sheet. Ask the owner before spending.

## Deciding
- **Switch** if 3 matches or beats 2.1 on the owner's marks and on both checks, with no rise in failures. Then:
  - set `AI_IMAGE_MODEL=nano-banana-3` locally and on Elestio for new photos;
  - **pin the model per mockup:** record the image model in each mockup's metrics and use it again when that mockup is re-prepared after a fix. Mockups the owner approved stay on 2.1, so they don't change (owner's rule, HANDOVER §2.2: a mockup marked good stays as the owner saw it);
  - record the decision in HANDOVER §2.2 and §14 item 5.
- **Stay on 2.1** otherwise; retest when kie.ai lists a newer model or 2.1 is retired.

## Not in this test
8K output (4K plates already cover every export size), transparent backgrounds, and kie.ai's separate layer-splitting model (`nano-banana-3-layer-decomposition`). The layer model could one day give wall masks directly; that would be a separate experiment.
