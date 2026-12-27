# Code review: Workspaces, step 1 (`WORKSPACES_PLAN.md`) at `78c8ab9`, 27 Dec 2026

Review of Step 1 (`9740d36..78c8ab9` on local branch `workspaces-step-1`: commits `00b87b8`, `07f8fd4`, `391cea5`, `78c8ab9`) against [WORKSPACES_PLAN.md](../WORKSPACES_PLAN.md), the step 1 report ([workspaces-step-1.md](workspaces-step-1.md)), [CLAUDE.md](../../CLAUDE.md), and the codebase.

**Verdict:** Solid, well-tested foundation. The DB isolation layer (`api/db.py`), per-workspace atomic numbering, image tag cache-busting, container startup ordering, and 2-workspace test harness (`48/48` routes and `11/11` jobs) are all well designed and hold up under edge-case probing. **No cross-workspace HTTP leaks and no migration data-loss bugs were found.**

Fix **R1** (defense-in-depth workspace check in `try_room`) and **R2** (rehearsal script false positive on unsaved products) before running the live-backup rehearsal and pushing. R3–R7 are small hardening/polish items.

## Verification run at `78c8ab9`

- `.venv/bin/pytest tests/test_workspaces.py tests/test_migration.py -q`: **113 passed**
- `.venv/bin/ruff check .`: **clean**
- `.venv/bin/ruff format --check .`: **clean** (138 files)
- `web`: `tsc --noEmit` and `eslint .`: **clean**
- SQLAlchemy filter edge cases probed directly against `api/db.py`: `select(exists(...))` rejected as non-ORM (fails closed); `select(...).subquery()`, scalar subqueries, `choose.recent_gaps`'s correlated `.exists()`, bulk `update()`, bulk `delete()`, `Alert.workspace_id.is_(None)`, and cross-workspace `db.merge()` are all isolated or blocked.
- Postgres 18 tests and live-backup rehearsal were not run in this review (no Docker/Postgres in this environment; Postgres runs in the new `test-postgres` GitHub Actions job and on the Mac during rehearsal).

---

## Plan alignment & documented deviations

Every Step 1 requirement in [WORKSPACES_PLAN.md](../WORKSPACES_PLAN.md) is implemented:
- Migration `0009` creates `workspaces`, seeds Funky as workspace 1 with `MOCKUPS_FOLDER_ID`, backfills `workspace_id` and `number = id` on all owned/numbered tables, sets atomic counters from `max(id)` and Postgres sequence state, moves server alerts (`web`, `disk`, `job:watch(`) to `workspace_id = NULL`, keeps only the newest `drive_connection` / `shopify_connection`, scopes `mockups.drive_file_id` uniqueness per workspace, and implements a guarded `downgrade()`.
- `api/main.py` enforces `ADMIN_EMAILS` / `users` membership on every route (except `/health` and `POST /alerts`), resolves records by `number` (`by_number`), checks workspace image tags (`?w=`) with `Cache-Control: no-store` on misses (allowing untagged legacy URLs for Funky only), and leaves `web/app/files` and `web/app/product-files` aligned.
- All 11 workspace background jobs use `@of_workspace` (defaulting legacy pre-deploy jobs to `FUNKY = 1`), carry `meta` with per-workspace numbers, use per-workspace AI/SAM caches and metering, and use per-workspace Drive and Shopify connections.
- `Dockerfile` runs `alembic upgrade head && python -m api.workspaces files` before `uvicorn` reports healthy, so `worker`, `ai`, `cron`, and `web` wait for both DB and file migration.
- All five documented deviations from the plan (per-workspace `clean_up_all`, `every_workspace("sign-in")`, hard-linking Funky's cache files with copy fallback, untagged image URLs served for Funky only, and enforcing no raw SQL / bare tables in `do_orm_execute`) are clean improvements over the original plan text.

---

## Verified findings

### R1 · Medium · `products.try_room()` never verifies that `mockup_id` belongs to workspace `ws`
**Where:** [api/products.py:738-756](../../api/products.py#L738-L756), [tests/test_workspaces.py:776-787](../../tests/test_workspaces.py#L776-L787)

Inside `with session(ws) as db:`, `try_room` loads `Render` and `Product` through the workspace-filtered session, then passes `mockup_id` straight to `mockup_dir(data_dir, mockup_id)` without ever checking `db.get(Mockup, mockup_id)`:

```python
with session(ws) as db:
    r = db.get(Render, render_id)
    if r is None:
        return "gone"
    p = db.get(Product, r.product_id)
    ...
out = preview(mockup_dir(data_dir, mockup_id), design, kind, crop, slot, params)
```

**Reproduced:** Calling `products.try_room(ws=2, render_id=<ws2 render>, mockup_id=<ws1 mockup>, data_dir=...)` returns `"done"` and renders Workspace 1's room photo from disk into Workspace 2's product render directory (`renders/<ws2_pid>/try-<rid>-<ws1_mid>-m.jpg`).

- In normal HTTP flow `request_tries()` validates `mockup_id` against `swap_choices()` before queueing, so this isn't directly exploitable through today's routes, but it violates the worker defense-in-depth guarantee that `test_a_job_given_the_others_record_does_nothing` exists to prove (every other job — `render_slot`, `save_product`, `prepare` — loads the `Mockup` in `session(ws)` first).
- Within a single workspace, if a candidate mockup was removed from Drive between queueing and running, `try_room` also fails with an exception + `.failed` marker instead of returning `"gone"`.
- **Why tests missed it:** `test_a_job_given_the_others_record_does_nothing` passes `(FUNKY_render_id, FUNKY_mockup_id)` together, so `db.get(Render, render_id)` returns `None` before `mockup_id` is reached.

**Fix:** Check `if r is None or db.get(Mockup, mockup_id) is None: return "gone"` inside `with session(ws) as db:`, and add a test case in `tests/test_workspaces.py` calling `jobs.try_room(own_render_id, funky_mockup_id, workspace=OTHER)`.

---

### R2 · Medium · `scripts/rehearse_migration.py` fails with a false positive if the live database has any unsaved product (and omits `/shopify`)
**Where:** [scripts/rehearse_migration.py:33](../../scripts/rehearse_migration.py#L33), [L153-L166](../../scripts/rehearse_migration.py#L153-L166), [L219-L246](../../scripts/rehearse_migration.py#L219-L246); [api/products.py:992-998](../../api/products.py#L992-L998)

`answers()` runs both the before-commit (`9740d36`) and the after-commit (`workspaces-step-1`) against an empty `DATA_DIR` (`folder / "data"`), and `rehearse_migration.py` never runs `workspaces.bring_funkys_files(folder / "data")` after `alembic upgrade head`.

- Before Step 1 (`9740d36`), `product_view()` returns `"guides": {"etsy": False, "shopify": False}` for any non-cleared product without a Drive folder (`has_guides(p)` is `True`).
- After Step 1, `guides_shown(p)` checks `guide_template(data_dir, p.workspace_id, k)`, which looks for `workspaces/1/guides/{etsy,shopify}.png`. With an empty `DATA_DIR`, those files do not exist, so `guides_shown(p)` returns `None`.
- **Reproduced:** On an unsaved product in workspace 1, `products.guides_shown(p)` returns `None` before `bring_funkys_files(data_dir)` and `{'etsy': False, 'shopify': False}` after. Because `rehearse_migration.py` only whitelists `*.tag` and `/alerts*.id`, any unsaved product in the live backup will trigger `BAD ... pages answer the same: /products/N.guides` and `NOT passed: don't deploy`.
- **Two smaller rehearsal notes:**
  1. `PAGES` ([rehearse_migration.py:33](../../scripts/rehearse_migration.py#L33)) omits `"/shopify"`, even though `shopify_connection` is migrated and deduplicated by `0009`.
  2. If the backup happens to contain a mockup in `state == "preparing"`, `GET /mockups` calls `queue.job_status()` against the unreachable `REDIS_URL=redis://127.0.0.1:1/0` and raises 500. Make sure nothing is preparing when taking the backup (already planned for the deploy).

**Fix:** Call `workspaces.bring_funkys_files(folder / "data")` right after `alembic(db.url, "upgrade", "head")` (mirroring the container's `CMD`), and add `"/shopify"` to `PAGES`.

---

### R3 · Low · `storage.without_folders()` exposes directory internal IDs when there is no trailing slash, and its greedy `\S*/` can over-strip adjacent text
**Where:** [api/storage.py:74-76](../../api/storage.py#L74-L76)

```python
return re.sub(rf"{re.escape(str(data_dir))}/\S*/", "", text) if text else text
```

**Reproduced:**
```python
storage.without_folders(Path("/data"), "PermissionError: /data/renders/700011")
# -> 'PermissionError: 700011'   (internal id stays in the message)

storage.without_folders(Path("/data"), "/data/mockups/700001/plate.png(https://x.com/a/b)")
# -> 'b)'                        (greedy \S*/ swallows the filename and adjacent URL)
```

When an OS error names a directory without a trailing slash (e.g. `mkdir` / `rmtree` / `PermissionError` on `/data/renders/<id>` or `/data/exports/<id>`), the regex matches `/data/renders/` and leaves the internal ID `700011` intact.

**Fix:** Stop the match at whitespace/quotes/parens rather than greedy `\S*`, and also strip bare `<data_dir>/(mockups|designs|renders|exports|workspaces)/\d+` directory paths that have no trailing slash.

---

### R4 · Low · `api/db.py:session(ws)` accepts `bool` (`session(True)` silently opens Funky's workspace `1`)
**Where:** [api/db.py:58-62](../../api/db.py#L58-L62)

In Python, `bool` subclasses `int`, so `isinstance(True, int)` is `True` and `True == FUNKY`.

**Reproduced:** `with dbmod.session(True): pass` succeeds without raising `TypeError`.

**Fix:** `if isinstance(ws, bool) or not isinstance(ws, int): raise TypeError(...)`.

---

### R5 · Low · `api/workspaces.py:caller()` matches `User.email` case-sensitively
**Where:** [api/workspaces.py:42-50](../../api/workspaces.py#L42-L50)

`caller()` lowercases the incoming header (`email = email.strip().lower()`), and `admin_emails()` lowercases `ADMIN_EMAILS`, but the `users` lookup compares `User.email == email`. On Postgres (`VARCHAR` `=` is case-sensitive), any member row inserted with mixed case fails to match and receives 403.

**Reproduced:** With `User(workspace_id=2, email="Alice@Shop.com")`, `workspaces.caller("alice@shop.com")` returns `None`.

**Fix:** Compare `func.lower(User.email) == email` (and normalize emails to lowercase on write in Step 2).

---

### R6 · Low · Migration `0009` leaves Postgres's `settings` primary key auto-renamed to `settings_pkey1`
**Where:** [api/migrations/versions/0009_workspaces.py:110-117](../../api/migrations/versions/0009_workspaces.py#L110-L117), [L128-L131](../../api/migrations/versions/0009_workspaces.py#L128-L131)

In Postgres, `op.rename_table("settings", "settings_before")` keeps the existing primary key constraint/index named `settings_pkey` on `settings_before`. Creating the new `settings` table before dropping `settings_before` causes Postgres to auto-name the new PK `settings_pkey1`, which stays after `settings_before` is dropped. It is harmless (`alembic check` passes and downgrade works), just non-standard constraint naming.

Also worth noting for later steps: `audit_log` and `ai_calls` have no index on `workspace_id` (all other owned tables have a unique constraint or PK with `workspace_id` as the leading column). Fine at current row counts; easy to add if multi-workspace volume grows.

---

### R7 · Very low · Minor cleanup and doc nits
1. **[api/workspaces.py:71-81](../../api/workspaces.py#L71-L81) (`_same_file`):** If `shutil.copy2(src, tmp)` fails partway (e.g. unreadable file or full disk after creating `tmp`), `tmp` (`.<name>.<pid>`) is not unlinked before the exception propagates and `bring_funkys_files` logs and continues. Unlink `tmp` in an `except BaseException:` block.
2. **[docs/RENDER_ENGINE.md:27](../../docs/RENDER_ENGINE.md#L27):** Line 25 was updated to `/data/workspaces/<id>/review_designs/`, while line 27 still says `/data/cache/ai` and `/data/cache/sam3` instead of `/data/workspaces/<id>/cache/ai` and `/data/workspaces/<id>/cache/sam3`.

---

## Pre-existing issue flagged in the agent's note

Confirmed: [api/products.py:314-317](../../api/products.py#L314-L317) (`_write_preview`) uses a fixed temp filename `f".{path.name}"`, so two concurrent requests for a missing `preview.jpg` / `thumb.jpg` / `guide-*.jpg` race on `tmp.replace(path)`. The exact same pattern exists in [api/library.py:171-179](../../api/library.py#L171-L179) (`lazy_thumb`, `tmp = directory / f".{name}"`). Both can be fixed in one line each using a per-call temp name (e.g. `f".{path.name}.{os.getpid()}.{threading.get_ident()}"` or `secrets.token_hex(4)`).

---

## Before rehearsing and going live

1. Fix **R1** and **R2** (and optionally R3–R5 + the temp-file race) on `workspaces-step-1`.
2. Double-check on Elestio that both `ADMIN_EMAILS` (already ticked off) and `MOCKUPS_FOLDER_ID` are set in the service environment loaded by `api`.
3. Take the Elestio manual backup while nothing is preparing, rendering, or saving, and run `scripts/rehearse_migration.py` against it.
4. Take one fresh backup right before pushing to `main` (quiet deploy: empty queue, nothing preparing/rendering/saving).
