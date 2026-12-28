# CLAUDE.md: Mockup Generator

Internal web app for the Funky Designs wallpaper shop. Upload a wallpaper design, AI picks 10 matching room mockups, code places the design on each wall pixel-exact and at true scale, the user reviews, and approved images are saved to Google Drive as Etsy and Shopify versions.

**Read before doing anything:**
1. `docs/HANDOVER.md`: context, decisions, architecture, phases, setup. It's the source of truth.
2. `docs/RENDER_ENGINE.md`: before touching anything in `engine/`.
3. `docs/MANUAL_PROCESS.md`: why the rules below exist.

---

## Working agreement
- **Work phase by phase** (HANDOVER §10). At the end of a phase, write `docs/reports/phase-N.md` and **stop**. Wait for the owner's go-ahead before starting the next phase, even if it looks obvious.
- Report format: result first, then numbers (pass rates, timings, costs), then how to see it (commands, links to contact sheets), what I need from you, risks, and the next phase's plan. Short and direct.
- Within a phase, keep a task list, make small commits with clear messages, and keep `main` green. Every push to `main` runs the build gate (`.github/workflows/gate.yml`, 9 Dec 2026): when the Python tests pass and the Docker images build, it moves `production`, which Elestio deploys. Docs-only pushes don't deploy. A failed gate leaves the live app on the last good build; still only merge passing work.
- Only ask the owner for genuine product decisions or things only they can do (HANDOVER §11, §14). Otherwise pick the sensible default, write it down in the report, and carry on.
- When a decision changes, update HANDOVER §2 (with the date) and any affected section in the same commit.
- The owner is Eugene. He prefers British English, concise answers, no fluff, and copy-paste-ready instructions.

## Non-negotiables
1. **Never let generative AI touch design pixels.** The design may only be resized, warped, tiled, cropped and multiplied by the light map. The image model never receives the design file. The chat model may receive a downscaled copy of the design (at most 1024 px on the long side), for description only.
2. Generative AI is allowed **only on room photos**: clean plates (removing existing wallpaper, art, text or logos from the surfaces to be papered), upscaling, key-colour wall masks (the surfaces to be papered painted a flat key colour, used only as a mask; owner, 8 Dec 2026), and gap-filling rooms. Later, décor recolouring is allowed, with the exact wallpaper pasted back. Every AI-edited room is verified (the room outside the wall must be unchanged) before use.
3. **Nothing is written to Drive or Shopify until the user clicks Save.** Never delete, move or overwrite anything in Drive. The service account is read-only. In Shopify the app only makes draft products and adds to its own drafts: it never deletes or overwrites anything there, except the model product's values on a draft it has just copied, and leaves a draft alone once it's Active or archived (SHOPIFY_PLAN.md). From a Mac, only reads go to the live shop; anything that writes goes to the dev store.
4. Only mockups in state **Ready** can be selected. Never use AI-only rendering as a fallback.
5. **Secrets:** never commit `.env`, `secrets/` or tokens; never log secrets or tokens; `.env.example` lists names only. Store the Drive refresh token encrypted.
6. Real-world sizes are in **inches** internally (float). The UI shows inches, with cm alongside.
7. **A workspace never sees, changes, or learns of another's data** (WORKSPACES_PLAN.md). So:
   - Open the database with `session(ws)` (`api/db.py`), whose filter hides every other workspace's records. Raw SQL (`text()`) and queries on bare tables (`__table__`) get past the filter: never in `api/` or `worker/`, outside `api/db.py` and the migrations. Only the sign-in lookup, the launchers, the errors watch and the platform admin's own work across workspaces, by name (`every_workspace`).
   - Give the browser a record's `number`, never its internal `id`, in file names and messages too. Look records up by number (`by_number`); another workspace's is "not found", never "forbidden".
   - Whatever a page changes goes to the API with the workspace that page was opened in (`X-Tab`; in `web/`, `act()` with `useTab()`), which the API checks: a tab left open on another never acts on this one. Wrap each page's data in `<InWorkspace>`.
   - A shop's claims are its own (`api/shopify_claims.py`): never a default, nor another shop's name, on its screens or its drafts.
   - Give every job its workspace and the shop's own number (`api/queue.py`), and run it inside that workspace (`of_workspace`, `worker/jobs.py`).
   - What's shared stays on `/admin`: kie.ai's balance, disk space, the live version, the AI models, tracebacks and errors no workspace caused. The API leaves them out of a workspace's answers, whoever looks; an error under its bell is in plain words (`plain`, `api/alerts.py`).
   - Whatever makes a paid call respects the spending cap and a pause (`api/limits.py`): checked as it's asked for and as its job starts, and what was queued goes back to exactly what it was. Save always goes through at the cap (owner, 18 Dec 2026).
   - **Every API route and every background job has a two-workspace test** (`tests/test_workspaces.py`: a line in `ROUTES` or `JOBS`; one without fails the suite).

## Stack and conventions
- `engine/`, `api/`, `worker/`: Python 3.15, FastAPI, OpenCV, NumPy, SQLAlchemy 2 + Alembic, RQ, httpx, pydantic v2. Use ruff for linting and formatting, and pytest.
- `web/`: Next.js App Router, TypeScript strict, HeroUI v3 with HeroUI Pro (`@heroui-pro/react`), Auth.js (Google). Server-side calls to the API with `INTERNAL_API_TOKEN`; **no direct database access from web**. Use pnpm.
- `docker-compose.yml`: web, api, worker, redis (plus Postgres in `docker-compose.local.yml`, loaded explicitly by `make dev`). On Elestio, Postgres is the managed service, and services bind to `172.17.0.1:PORT` per Elestio's docs.
- Files live under `DATA_DIR` (`/data`): `mockups/<id>/`, `designs/<id>/`, `renders/<id>/`, `exports/<id>/` (internal ids), and per workspace `workspaces/<id>/` (saved AI answers, review designs, measuring-guide templates).
- Images are stored in sRGB. Process in float32; do lighting maths in **linear light**. Use float16 for large template arrays on disk.
- Store templates as `template.npz` + `meta.json`, with a `template_version` so old ones can be re-prepared after engine changes.
- **AI provider:** all vision- and image-model calls go through one provider interface in `engine/ai/` with two implementations: `kie` (kie.ai, the default) and `google` (the Gemini API directly), selected by `AI_PROVIDER`. No other module may call a model provider directly. See HANDOVER §4.8.
- External calls (fal.ai for SAM 3, the AI provider, Drive) go through thin client modules with retries, timeouts and request logging (no secrets). Cache vision-model results by content hash.

## Testing
- **Unit tests:** geometry (homography round-trip under 1 px), tiling (repeat length in px = inches × px_per_in), light-map normalisation, compositing formula, export crop sizes.
- **Golden test:** `reference/demo_mockup.png` + `reference/demo_design.jpg` must prepare and render without errors. With SAM 3 the mask will differ from the demo, so compare structure, not pixels: ceiling and floor lines within ±5 px of the demo (y = 175 and y = 1918, so the wall is 1743 px tall), design fidelity check passes. The demo's 697 px/m assumed a 2.5 m ceiling; with the 8 ft default the same wall gives about 18.2 px/in.
- **Design fidelity check:** inverse-warp the wall region of a render, divide out the light map, and compare it with the source design region (SSIM ≥ 0.95 on unoccluded pixels). Run it on every render as part of QA.
- **Postgres:** tests that use a database run on SQLite here, and in the build gate on Postgres too. To run those on Postgres on the Mac, start one and set `TEST_DATABASE_URL` (its database's name must start with `test`: every test empties it), then `uv run pytest -m database`.
- **Test-set harness (`make testset`):** pulls the Drive test set, prepares and renders everything, and writes `scripts/out/contact-sheet.html` (with good/bad buttons that save to JSON) plus `results.json`.

## Commands
Keep these current.
```
make setup          # uv sync + pnpm install; creates .env from .env.example
make dev            # build and start web, api, worker, redis, local postgres; waits until healthy
make down           # stop (volumes kept); make logs to follow logs
make test           # pytest (golden + unit) + web typecheck
make lint           # ruff check, ruff format --check, eslint (make format fixes Python)
make testset        # prepare + render the Drive test set (real AI calls, cached); ARGS="m03 m11" for some rooms
make review         # contact sheet with Good/Bad marks on http://127.0.0.1:8765 (saves marks.json)
make review-library # the same for the prepared library mockups (needs make dev) on http://127.0.0.1:8766
make choose-review  # the 10 picks for the 5 test designs, rendered, Keep/Swap marks on http://127.0.0.1:8767 (needs make dev)
make list-mockups   # Drive library listing + export-shape check
make demo           # prepare the demo offline (stored SAM masks) and render it into scripts/out/
```
`make` puts the Node version from `.nvmrc` on PATH when it's installed through nvm. Keep comments in `.env.example` on their own lines: Docker Compose reads `KEY=  # note` as the value.

## Definition of done (every task)
Tests pass, lint is clean, docs are updated where behaviour changed (HANDOVER or RENDER_ENGINE), no secrets in the diff, and it's noted in the phase report.
