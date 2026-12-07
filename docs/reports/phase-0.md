# Phase 0 report: Scaffold

**7 Dec 2026. Result: done.** All three "done when" checks pass:
- `make dev` starts web, api, worker, Redis and Postgres, all healthy, in under a minute.
- `make test` passes 20 tests, including the golden test, which renders the demo.
- `make list-mockups` lists all 356 mockups in "Mockups for Banana" through the service account.

One finding needs your decision: the mockup library's shape and size versus the Etsy export (below).

## Numbers

| What | Result |
|---|---|
| Golden test, geometry | Ceiling y = 175.2 and floor y = 1918, the same as the demo; 18.16 px/in with the 8 ft ceiling |
| Golden test, render | Mural 144 × 96 in at −27 in offset (demo: 3.75 × 2.5 m at −0.70 m, the same placement). Output matches `demo_result.jpg` to a mean of 0.27 levels out of 255 at JPEG 95; the original demo script on this machine gives 0.25 |
| Speed on your Mac | Prepare 2.1 s, render 0.3–0.4 s per mockup (demo: about 2 s and 1.2 s) |
| Tests | 20 passed: golden 4, engine units 7, Drive reader 3, export crops 3, API 1, `.env.example` 2 |
| Lint | ruff and ESLint clean |
| Mockup library | 356 images (354 PNG, 2 JPEG), 2.3 GB, no subfolders, 2 exact duplicates. 227 portrait (64%), 82 landscape, 47 square. Most are about 2K: 2048×2048, 1792×2688, 1904×2544, 2048×1536 |

## Decision needed: Etsy image shape (open item 8)

Every mockup in the library is smaller than the planned Etsy export of 3000 × 2250, and most are portrait.

| Etsy export | Share of each mockup kept (median) | Enlargement (median / worst) | Mockups needing more than 1.5× |
|---|---|---|---|
| **4:3 landscape, 3000 × 2250** (current plan) | 60% (portrait: 56%) | 1.52× / 5.75× | 219 of 356 |
| **Square, 2250 × 2250** | 75% (portrait: 75%) | 1.18× / 4.31× | 34 of 356 |
| Square, 3000 × 3000 | 75% | 1.58× / 5.75× | 266 of 356 |

**My recommendation: square 2250 × 2250 for Etsy.**
- It keeps a quarter more of each room and needs far less enlargement.
- It meets Etsy's guidance: at least 2000 px per side, with a landscape or square first photo, used throughout the listing.
- It's the same shape as the Shopify export (2048 × 2048), so review needs one crop per image instead of two.

The export sizes live in settings, so changing them later is a configuration change. It matters now because Phase 1 sets the upscaling target from them.

Reply "square 2250" to accept, or keep 4:3. The second option also works: almost every mockup then goes through upscaling, which Phase 1 builds anyway.

## How to see it

```sh
make setup          # once: Python and web packages
make dev            # http://localhost:3000 shows "Mockup Generator" and "API connected"
make test           # 20 tests
make list-mockups   # the library with per-image crop and enlargement figures
make demo           # writes scripts/out/demo_mural.jpg and demo_pattern.jpg
make down
```

## What was built
- `engine/`: the demo split into `prep/` (geometry, mask, light) and `render/` (mural, pattern, composite), with unchanged behaviour, inches and the 8 ft default. Templates are saved as `template.npz` (float16) + `meta.json` with `template_version` (RENDER_ENGINE §2). `engine/exports.py` holds the export specs and crop maths.
- `api/`: FastAPI with `/health`; `settings.py` reads the environment; `drive.py` is the read-only Drive client. It requests the `drive.readonly` scope, so it can't write, and it retries, times out and logs without secrets.
- `worker/`: RQ worker on the `default` queue. The job definitions arrive in Phase 1 and 2.
- `web/`: Next.js 16 (App Router, TypeScript strict), Tailwind 4 and HeroUI v3. A placeholder page checks the API server-side.
- Docker: one Python 3.15 image for api and worker, one Node 26 image for web. `docker-compose.yml` runs the services for both local and Elestio; `docker-compose.local.yml` adds Postgres and the key file locally.
- Decisions recorded in HANDOVER §2.2: Python 3.15, Node 26, the repo and project names, the local compose file, and `BIND_IP`.

## Defaults I chose (no action needed)
- Local Postgres lives in `docker-compose.local.yml`, not `docker-compose.override.yml`. Compose loads an override file automatically, which would start a local database on Elestio.
- Ports publish on `BIND_IP` (127.0.0.1 locally, 172.17.0.1 on Elestio). Only web (3000) and api (8000) are published.
- Comments in `.env.example` sit on their own lines. Docker Compose reads `KEY=  # note` as the value "# note": during testing, every blank secret inside the containers held its comment text. A test now guards against this.
- `make` uses Node 26 from nvm even if the terminal is on Node 24.

## What I need from you
1. **Etsy shape:** square 2250 or 4:3 (above).
2. **Setup before Phase 1** (HANDOVER §11): A5 Gemini key, A6 Roboflow key (both into `.env`), and A8 the test set with its folder ID in `.env`.
3. **Go-ahead for Phase 1.**

## Risks
- **Upscaling now matters for most mockups.** Even with square 2250, 34 mockups need more than 1.5×. Phase 1 compares Nano Banana's 4K output with a dedicated upscaler and rejects any that change the room.
- **Python 3.15 is two months old.** Everything needed has 3.15 packages except scikit-image, which we don't need (SSIM will use OpenCV). Going back to 3.14 is a one-line change.
- **Library mix:** the demo handles one frontal wall. A sample of the 356 will show how many have angled walls or corners; the Phase 1 test set should include them, as A8 asks.
- Minor: Starlette warns that its test client will move from `httpx` to `httpx2`, and Next's ESLint plugins haven't declared ESLint 10 support yet. Neither affects anything now.

## Phase 1 plan (2–3 days, HANDOVER §10)
1. Check Roboflow's SAM 3 endpoint, prompt format, limits and pricing, then build the wall and protected-object masks, keeping the demo's soft-edge alpha.
2. Angled-wall geometry (four-corner homography), and scale from the 8 ft default cross-checked against furniture.
3. Clean plates with Nano Banana, verified so the room outside the wall is unchanged; upscaling to the export target.
4. Confidence score and issue list; automatic render QA, including the design-fidelity SSIM check.
5. `make testset`: prepare and render the test set into an HTML contact sheet with good/bad buttons, for you to mark.
