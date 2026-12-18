# Plan review: Workspaces (`WORKSPACES_PLAN.md`) at d6d6f46, 18 Dec 2026

> **Checked against the code by Claude, 18 Dec 2026** (owner's request: "double check that some points is not made ups or false or assumptions"). Every point was looked up in the code, and W4 was tested (SQLAlchemy 2.1.10, SQLite). The confirmed points are folded into [WORKSPACES_PLAN.md](../WORKSPACES_PLAN.md). The reviewer agreed with each correction below.
>
> **Wrong or overstated:**
> - **W2, "unauthenticated disk read":** the route sits behind `INTERNAL_API_TOKEN` like every other. The real bug is that it never checks which workspace owns the product, and the internal ids in file names.
> - **W4, `db.get()`:** in a fresh session it's filtered: another workspace's record by internal id came back empty in the test. It skips the filter only for a record already loaded in the same session. The bulk `update()`/`delete()` half is right: with the usual `is_select` recipe, one update changed both workspaces' rows; adding `is_update` and `is_delete` stopped it.
> - **W5:** the plan never said "MAX(number) + 1"; allocation was unspecified. Counters on the workspace are still the right choice (mockups are deleted when gone from Drive, alerts pruned at 90 days), but it's a design detail, not a high-severity bug.
> - **Cross-plan note:** `SHOPIFY_PLAN.md` doesn't name migration 0008, and its line 51 already gives its connection a `workspace_id` at workspaces step 1. Only the workspaces plan hard-coded 0008; the number is dropped.
> - **L2, `auth()` in `web/instrumentation.ts`:** not tested. The rest holds: it sends no `X-User-Email` today, and the plan sends web page errors to `/admin` only.
>
> **Confirmed in the code:** W1, W2's file names and missing lookup, W3, W4's updates and deletes, W6, L1–L7 and section 3. One correction goes the other way: the plan's "renders wait at most about a minute" was wrong, as the review says (`api/queue.py:18`: a slow kie.ai queue can take 10+ minutes per image task).

Review of [WORKSPACES_PLAN.md](../WORKSPACES_PLAN.md) against the codebase at `d6d6f46`. Overall the architecture is sound and pragmatic (single Postgres, `drive.file` + service account for library reads, incremental four-step rollout). Cross-checking the plan against the code found six high-priority bugs/isolation/deploy traps, seven logical edge cases to settle before building, and a set of minor omissions and wording nits.

## Most important, in priority order

1. **W1 · Must fix (high) · Browser cache collision leaks Workspace 1's images into Workspace 2**
2. **W2 · Must fix (high) · Preview/Swap filenames leak internal IDs, and `product_file` skips the database**
3. **W3 · Must fix (high) · Step 1 live deploy will lock Funky out unless `ADMIN_EMAILS` is wired into the API in Step 1**
4. **W4 · Must fix (high) · SQLAlchemy's automatic filter misses bulk `update()`/`delete()` and `db.get()`**
5. **W5 · Must fix (high) · Per-workspace `number` must use atomic counters, not `MAX(number) + 1`**
6. **W6 · Must fix (high) · Step 1 file migration needs an idempotent startup step, and `estimate_past` will break**

---

## 1. Must fix before building

**W1 · Browser cache collision with `immutable` + per-workspace numbering** · [files/route.ts:12](../../web/app/files/[id]/[name]/route.ts#L12), [product-files/route.ts:19](../../web/app/product-files/[id]/[name]/route.ts#L19), [types.ts:71-73](../../web/lib/types.ts#L71-L73), [types.ts:205-207](../../web/lib/types.ts#L205-L207)
- **Problem:** Image proxy routes return `Cache-Control: private, max-age=31536000, immutable`. With every workspace numbering records from 1, URLs such as `/product-files/1/design.jpg`, `/product-files/1/1-v1.jpg`, `/product-files/1/guide-etsy.jpg`, and `/files/1/thumb_original.jpg?v=0` are identical across workspaces.
- **Impact:** When a platform admin switches from Funky to another workspace—or two accounts share a browser—the browser serves Workspace 1's cached images inside Workspace 2 without contacting the server.
- **Fix:** Give each workspace a random opaque tag (e.g. an 8-char hex `asset_key`, not sequential `workspace_id`) and append it to `fileUrl` and `previewUrl`, plus send `Clear-Site-Data: "cache"` on sign-out and admin workspace switches.

**W2 · Internal ID leaks in preview/Swap filenames, and unauthenticated disk read in `product_file`** · [api/main.py:505-510](../../api/main.py#L505-L510), [api/products.py:453](../../api/products.py#L453), [api/products.py:665](../../api/products.py#L665), [api/products.py:928-929](../../api/products.py#L928-L929)
- **Problem:**
  1. `GET /products/{product_id}/files/{name}` currently takes no `db: Db` dependency and reads straight from `DATA_DIR/renders/{product_id}/{name}`.
  2. Preview, full-size, and Swap try filenames embed internal `render.id` and `mockup.id` (`<render_id>-v<version>.jpg`, `try-<render_id>-<mockup_id>-r28.jpg`) and return those filenames directly to the browser, violating "no answer contains an internal number" ([WORKSPACES_PLAN.md:65](../WORKSPACES_PLAN.md#L65)).
- **Fix:** Look up the product by workspace `number` in `product_file` to resolve its internal `id` on disk. Use per-workspace `number`s in filenames (or translate external numbers ↔ internal filenames at the API boundary). For Funky (workspace 1), `number == id`, so existing files stay valid.

**W3 · Step 1 live deploy locks Funky out unless `ADMIN_EMAILS` reaches the API in Step 1** · [docker-compose.yml:33](../../docker-compose.yml#L33), [api/settings.py](../../api/settings.py), [WORKSPACES_PLAN.md:20-22](../WORKSPACES_PLAN.md#L20-L22), [WORKSPACES_PLAN.md:119](../WORKSPACES_PLAN.md#L119)
- **Problem:** On Elestio today, `users` is empty and `ADMIN_EMAILS` is only wired to `web` (`api/settings.py` does not read it). Step 1 makes the API refuse any address without a workspace, while the `ADMIN_EMAILS` / member switch isn't until Step 2.
- **Fix:** Add `admin_emails: str = ""` to `api/settings.py` in Step 1 (`api` already loads `.env` via `env_file`), and let platform admins default to workspace 1 in Step 1 until Step 2 introduces `/admin` and the workspace switcher.

**W4 · SQLAlchemy automatic filter traps (`update`, `delete`, `db.get`)** · [api/alerts.py:207](../../api/alerts.py#L207), [api/alerts.py:243](../../api/alerts.py#L243), [worker/jobs.py:40](../../worker/jobs.py#L40)
- **Problem:** SQLAlchemy's `with_loader_criteria` only filters ORM `SELECT` statements. Bulk Core `update(...)` and `delete(...)` (e.g. `mark_seen`, `mark_preparing`, alert pruning) bypass it, and `db.get(Model, pk)` hits the identity map by internal `id`.
- **Fix:** In the `do_orm_execute` listener, also intercept `is_update` and `is_delete` (filtering by `workspace_id` or raising if unscoped without explicit opt-out), and stop using `db.get()` on tenant models inside API routes (always query by `number`).

**W5 · Per-workspace `number` races and ID reuse under `MAX(number) + 1`** · [api/library.py:112](../../api/library.py#L112), [api/alerts.py:207](../../api/alerts.py#L207), [WORKSPACES_PLAN.md:117](../WORKSPACES_PLAN.md#L117)
- **Problem:** Deleted Drive photos are hard-deleted from `mockups`, and alerts older than 90 days are pruned. Computing `MAX(number) + 1` races on concurrent inserts and reuses deleted numbers (breaking bookmarks and cached URLs).
- **Fix:** Store monotonic counters on `workspaces` (`next_mockup_number`, `next_product_number`, `next_render_number`, `next_alert_number`) and increment atomically (`UPDATE ... RETURNING`).

**W6 · Live file migration on Step 1 deploy & `estimate_past` breakage** · [Dockerfile:27](../../Dockerfile#L27), [api/costs.py:88-93](../../api/costs.py#L88-L93), [api/models.py:48](../../api/models.py#L48)
- **Problem:**
  1. Step 1 moves Funky's `cache/`, `review_designs/`, and measuring guides into `DATA_DIR/workspaces/1/`. Alembic only migrates Postgres, and pushes to `main` auto-deploy to Elestio.
  2. `Dockerfile:27` runs `python -m api.costs estimate` on every API boot, which calls `db.get(Setting, ESTIMATED_KEY)` and scans `DATA_DIR/cache/`. Once `settings` has a composite primary key `(workspace_id, key)` and `cache/` moves, `estimate_past` breaks.
- **Fix:** Run an idempotent startup file-migration script in `Dockerfile` right after `alembic upgrade head` (before `uvicorn` starts serving `/health`, so `worker` waits for it), and scope `estimate_past` to workspace 1 with the new `Setting` key.

---

## 2. Logical issues & edge cases to settle

**L1 · Admin workspace context: multi-tab hazard, default landing, bell side effect, OAuth state** · [web/app/page.tsx:5](../../web/app/page.tsx#L5), [alerts-bell.tsx:60-62](../../web/app/alerts-bell.tsx#L60-L62), [drive/callback/route.ts:16](../../web/app/api/drive/callback/route.ts#L16)
- The plan doesn't specify how the admin's opened workspace is stored. If stored in a cookie, opening Workspace A in tab 1 and Workspace B in tab 2 causes tab 1's polling or mutations (e.g. "Exclude mockup #5") to silently hit Workspace B—especially risky when both workspaces number from 1.
- `/` currently redirects straight to `/products/new`; for a platform admin with no workspace open yet, it should redirect to `/admin`.
- Opening the bell marks alerts read (`POST /api/alerts`). An admin inspecting Funky's workspace shouldn't silently clear the unread badge for Funky's ops team.
- Bind `workspace_id` into the `drive_oauth_state` cookie so switching workspaces mid-OAuth cannot attach a Drive connection to the wrong workspace.

**L2 · Alerts: internal IDs in links/titles, tracebacks, `web/instrumentation.ts`, dedup scope** · [api/alerts.py:55-60](../../api/alerts.py#L55-L60), [api/alerts.py:95-102](../../api/alerts.py#L95-L102), [web/instrumentation.ts:11-22](../../web/instrumentation.ts#L11-L22)
- `describe_job` builds titles and links from RQ `job.args[0]` (internal `mockup.id` / `product.id`), which would leak internal IDs and create broken links for Workspace 2. Store `workspace_id` and the external `number` in `job.meta` when enqueuing so `watch` still attributes alerts even if the mockup/product was deleted.
- Deduplication (`WHERE Alert.key = :key`) is currently global—scope it by `workspace_id` (including `once=True`) so two shops hitting the same route error don't merge into one workspace's row.
- **Privacy:** Alerts expose raw Python/JS tracebacks (`detail`) under the bell. For external shops, keep `detail` on `/admin` only and show shops the plain-English title, message, and link.
- `web/instrumentation.ts` (`onRequestError`) sends no `X-User-Email` today and cannot reliably call `auth()`. Either send web render errors to `/admin` only (simpler and avoids leaking stack traces) or design how `onRequestError` resolves the workspace.

**L3 · Spending cap gaps & conflict with `SHOPIFY_PLAN.md`** · [WORKSPACES_PLAN.md:74](../WORKSPACES_PLAN.md#L74), [SHOPIFY_PLAN.md:33](../SHOPIFY_PLAN.md#L33), [api/main.py:303](../../api/main.py#L303), [api/main.py:382](../../api/main.py#L382)
- **Batch overshoot:** A shop with \$5 left queueing 200 preparations (`POST /mockups/prepare` or `auto_prepare`) passes a queue-time check and spends \$30. Enforce the cap **both** before queueing **and** at the start of each worker job (`prepare`, `select_product`), noting that `WORKERS=2` can still overshoot by 1–2 in-flight jobs (~\$0.15–\$0.30).
- **Don't block free fixes:** `POST /mockups/{id}/fix` without `new_plate` or `surfaces` changes replays `record/` at \$0 cost; allow it even when at cap.
- **Other paid paths:** Enforce on `POST /choose`, `POST /products/{id}/retry`, and `auto_prepare` in Drive sync (skip auto-prepare quietly when over cap rather than queueing jobs that fail and spam the bell).
- **Conflict with [SHOPIFY_PLAN.md](../SHOPIFY_PLAN.md):** `WORKSPACES_PLAN.md` says *"Renders and Save cost nothing and carry on"*, while `SHOPIFY_PLAN.md` adds a paid chat-model call on Save (~1¢/product). Decide which takes precedence (e.g. Drive Save still runs; Shopify copy either skips when over cap or is exempt).

**L4 · Per-workspace Drive sync and thumbnails** · [api/main.py:345-349](../../api/main.py#L345-L349), [api/queue.py:78-83](../../api/queue.py#L78-L83), [worker/jobs.py:43-63](../../worker/jobs.py#L43-L63)
- `POST /mockups/sync` must sync **only** the requesting workspace (`sync_drive(workspace_id)`), never all workspaces.
- The 15-minute cron should enqueue one job per active workspace (or isolate each in `try/except`), so one shop unsharing its folder never blocks other shops from syncing and logs its alert under that shop's workspace.
- Change global `job_id="thumbnails"` to `f"thumbnails-{workspace_id}"` so a large upload in one workspace doesn't block thumbnails for another.

**L5 · Library folder Picker check vs Funky, and changing an existing library folder** · [api/drive_write.py:140-143](../../api/drive_write.py#L140-L143), [api/library.py:108-113](../../api/library.py#L108-L113), [WORKSPACES_PLAN.md:64](../WORKSPACES_PLAN.md#L64)
- Funky's `MOCKUPS_FOLDER_ID` was never picked in Google Picker, so Funky's `drive.file` token cannot read it via `DriveWriter.folder()`. Keep **setting/changing** the library folder checked via `DriveWriter.folder()` (checking `mimeType == folder`, *not* `canAddChildren`, in case a shop's library folder is shared read-only with them), while **Check** uses the service account (`DriveReader`).
- `sync_listing` deletes every mockup absent from the new listing. Changing an already-configured library folder will wipe every prepared mockup and paid template; add a confirmation dialog showing how many prepared mockups will be deleted.

**L6 · Web auth performance (`web/proxy.ts`) and Step 2 member transition** · [web/proxy.ts:33-46](../../web/proxy.ts#L33-L46), [web/auth.ts:11-23](../../web/auth.ts#L11-L23), [WORKSPACES_PLAN.md:22](../WORKSPACES_PLAN.md#L22), [WORKSPACES_PLAN.md:126](../WORKSPACES_PLAN.md#L126)
- `web/proxy.ts` runs on every request including every image (`/files/...`, `/product-files/...`). Making an HTTP auth check to the API inside `proxy.ts` on every request doubles API traffic (~40 API calls per 20-card grid).
- Instead, check membership in Auth.js's `signIn` callback at login, and let the **API** enforce membership on every API request (returning 401/403 when removed, which `web` handles by redirecting to `/signin`). Access is still revoked immediately with zero extra round-trips.
- Ensure `/admin`'s "Add member" endpoint allows adding an email that is currently in `ADMIN_EMAILS`, because Step 2's cutover adds Funky's email to Funky's members *before* removing it from `ADMIN_EMAILS`.

**L7 · Measuring guides cache & Review design uploads** · [engine/guide/\_\_init\_\_.py:24-30](../../engine/guide/__init__.py#L24-L30), [api/products.py:287-290](../../api/products.py#L287-L290), [api/library.py:194](../../api/library.py#L194)
- `engine/guide.template()` uses global `@lru_cache` reading from the package folder. When moving templates to `DATA_DIR/workspaces/<id>/guides/`, key the cache by `(workspace_id, platform)` (or mtime, so adding templates doesn't require a restart), and make `has_guides(p)` check that the workspace actually has template files on disk (otherwise `save_product` raises `FileNotFoundError`).
- `_review_renders` only runs during `prepare_one` and reads designs with raw `decode()`, not `read_design()`. On upload in Settings, validate/normalise with `read_design()` (16-bit PNG, alpha, EXIF orientation), and decide whether uploading review designs re-renders existing prepared previews (CPU-only, free) or only affects future preparations.

---

## 3. Missed leaks, schema details & minor nits

- **Strip server-wide data at the API layer, not just the UI:**
  - `GET /about` ([api/about.py:67-90](../../api/about.py#L67-L90)) currently returns server-wide `disk` usage and folder sizes. Move `version`, `ai`, and `disk` to `/admin/server` so non-admins never receive them.
  - Strip `balance` from `GET /costs` for non-admins on the API side as well as in the UI.
- **Extra hardcoded strings missed in Step 2:**
  - [web/app/costs/costs-view.tsx:94](../../web/app/costs/costs-view.tsx#L94): *"Other projects on the same accounts aren't counted."* → neutralise for workspaces.
  - [web/app/settings/drive-section.tsx:102](../../web/app/settings/drive-section.tsx#L102): Picker title `"Pick “Auto-Generated Designs + Mockups”"`.
  - [web/app/settings/drive-section.tsx:141](../../web/app/settings/drive-section.tsx#L141) and [web/app/settings/page.tsx:26](../../web/app/settings/page.tsx#L26): user-facing error messages mention `"(HANDOVER §11, step 12)"`.
- **Schema constraints for Migration 0008:**
  - Convert `settings` primary key from `key` to `(workspace_id, key)`.
  - Add `UNIQUE(workspace_id)` on `drive_connection`.
  - Make `workspace_id: int` required (non-optional) in `api.costs.meter()` so no code path can record an unattributed `AICall`.
- **Pausing a workspace:** Consider an `active` boolean on `workspaces` (toggled on `/admin`). Removing all members blocks sign-in, but without `active=False` the 15-minute sync cron (with `auto_prepare` on) keeps syncing and spending AI credits in the background.
- **Google branding & public routes:**
  - Support email appears both as a required item in *Owner's to-do* (L13) and inside the optional neutral-branding block (L105). Note that changing only the support email still leaves Funky's domain visible in the Home Page and Privacy Policy links on Google's consent screen.
  - Public home and `/privacy` pages (L104) must be whitelisted in [web/proxy.ts:56](../../web/proxy.ts#L56) so Google's crawler gets HTTP 200 without a `/signin` redirect. Updating to a custom domain also requires updating `AUTH_URL` on Elestio alongside the OAuth redirect URIs and Picker key.
- **Queue wait-time estimate (L155):** *"wait at most about a minute"* is optimistic—4K preparations take ~2–3 minutes normally and up to 10+ minutes when kie.ai is slow (`PREPARE_TIMEOUT = 45 min`). With `WORKERS=2`, renders/Save can wait a few minutes when both workers are mid-prep.
- **Cross-plan note with [SHOPIFY_PLAN.md](../SHOPIFY_PLAN.md):** Both plans were written on 18 Dec and assume they own migration `0008`; whichever lands second bumps the revision number and includes `shopify_connection.workspace_id`.
