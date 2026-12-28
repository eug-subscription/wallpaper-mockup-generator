# Code review: Workspaces, step 3 (`WORKSPACES_PLAN.md`) at `047defe`, 28 Dec 2026

Review of Step 3 (`0d6ee84..047defe` on branch `workspaces-step-3`) against [WORKSPACES_PLAN.md](../WORKSPACES_PLAN.md), the step 3 report ([workspaces-step-3.md](workspaces-step-3.md)), and [CLAUDE.md](../../CLAUDE.md).

## Verification run at `047defe`

- `.venv/bin/pytest tests/test_workspace_limits.py tests/test_workspaces.py tests/test_alerts.py tests/test_web_pages.py`: **238 passed**
- `.venv/bin/pytest tests/test_migration.py tests/test_costs.py tests/test_alt_tails.py tests/test_workspace_settings.py`: **88 passed**
- `.venv/bin/ruff check .` and `.venv/bin/ruff format --check .`: **clean** (155 files)

## Outcome (28 Dec 2026)

Every point was reproduced on `047defe`, and all four are fixed, each with a test that fails on the old code. Where the fix or the finding differs:

- **R1:** real, but small: about a third of a cent a room, and only for approved rooms with no alt texts yet (new rooms get theirs as they're prepared). Fixed as proposed.
- **R2:** the picture now comes from the file Save sent to Drive, so it shows even if the page was never opened before the template went. The proposed fix kept one wrong card: a guide exported but never uploaded said "Added when you save", and no Save would have. That card now goes with the template.
- **R3:** wider than described. A timeout here carries a message, so the main example is unlikely, but these did show raw: numpy out of memory, OpenCV and zlib errors, a job abandoned after a restart, and **Drive's own errors**. For a library folder that's no longer shared, the bell showed a link to Mozilla's docs, as httpx's errors have two lines and only the last was read. The test had missed it with a made-up error of one line. The line that names the error is now read, and whatever isn't known is said to be unexpected.
- **R4:** real, but cosmetic. The proposed fix would have made it worse: with `last_at` left alone, the hour in `tell` runs out and a new, unread alert is added every hour. The notice is still kept up to date; once read, it's listed and dated by when it was read.

---

## Verified issues

### R1 · `describe_rooms` (`alt_tails.backfill`) does not gate paid calls against the spending cap or pause mid-run
**Where:** [worker/jobs.py:328-334](../../worker/jobs.py#L328-L334), [api/alt_tails.py:181-200](../../api/alt_tails.py#L181-L200)

```python
@of_workspace
def describe_rooms(ws: int) -> int:
    if limits.blocked(ws):
        return 0
    return alt_tails.backfill(ws, get_settings().data_dir, partial(copy_provider, ws, meter(ws, "prepare")))
```

`describe_rooms` checks `limits.blocked(ws)` once before calling `alt_tails.backfill`, and passes `copy_provider` with `allow=None` (unlike `_prepare`, which passes `allow=limits.gate(ws)`). `alt_tails.backfill` then runs up to two paid chat calls per approved room across all undescribed rooms in the workspace (`job_timeout=2 * 3600`).

- If the workspace has any budget left when `describe_rooms` starts (e.g. a small cap), or if an admin sets a cap or pauses the workspace while the job is running, `backfill` never re-checks `limits` and keeps making paid calls for every remaining room.

**Fix:** Pass `allow=limits.gate(ws)` to `copy_provider` in `describe_rooms`, and catch `limits.Stopped` in `alt_tails.backfill` (stopping further rooms cleanly while keeping those already saved, without failing the job).

---

### R2 · Removing a measuring-guide template breaks the guide image on already-saved products
**Where:** [api/products.py:262-275](../../api/products.py#L262-L275), [api/products.py:958-965](../../api/products.py#L958-L965), [web/app/products/[id]/review-view.tsx:218-228](../../web/app/products/%5Bid%5D/review-view.tsx#L218-L228)

```python
# api/products.py:963
has = [k for k in GUIDE_SPECS if k in p.guides_json or guide_template(data_dir, p.workspace_id, k)]

# api/products.py:267-271
template = guide_template(data_dir, p.workspace_id, platform)
if template is None:
    raise LookupError("this shop has no measuring guide")
path = render_dir(data_dir, product_id) / f"guide-{platform}.jpg"
```

After a platform admin removes a workspace's guide template via `DELETE /admin/workspaces/{tag}/guides/{platform}` (`api/admin.py:130-139`), any previously saved product that uploaded that guide still has `platform` in `p.guides_json`. `guides_shown(p)` therefore keeps `{platform: True}` and `review-view.tsx` renders `<GuideCard>` pointing at `/product-files/{id}/guide-{platform}.jpg` → `GET /products/{number}/guide/{platform}`. Because `guide_preview()` checks `template is None` before checking `path.is_file()`, it raises `LookupError` (HTTP `404`) even when `renders/<id>/guide-{platform}.jpg` already exists on disk — and when that preview was never generated before removal, `guides_shown()` still renders a card whose image URL always 404s.

**Fix:** In `guide_preview()`, check `path = render_dir(data_dir, product_id) / f"guide-{platform}.jpg"` before requiring `template`, returning `path` if `template is None and path.is_file()`. In `guides_shown()`, include `k in p.guides_json` only when either `guide_template(...)` or `render_dir(data_dir, p.id) / f"guide-{k}.jpg"` exists.

---

### R3 · `alerts.plain()` exposes raw Python exception class names under the workspace bell when an exception has no message
**Where:** [api/alerts.py:54](../../api/alerts.py#L54), [api/alerts.py:328-343](../../api/alerts.py#L328-L343)

```python
RAISED = re.compile(r"^(?:[A-Za-z_]\w*\.)*([A-Z]\w*): (.*)$", re.S)  # "httpx.ReadTimeout: timed out"
...
raised = RAISED.match(message)
if raised is None:  # in plain words already (job_message)
    return a.title, message
```

Python formats exceptions whose `str(exc)` is empty without a `": "` suffix (for example `httpx.ReadTimeout`, `httpx.ConnectTimeout`, `TimeoutError`, `MemoryError`, `AssertionError`). Because `RAISED` requires `": "`, `RAISED.match(message)` returns `None` and `plain()` returns the raw exception class name (`"httpx.ReadTimeout"`, `"TimeoutError"`, `"MemoryError"`, `"AssertionError"`) directly under the shop's bell instead of `NO_ANSWER` or `UNSURE`.

**Fix:** Make the message part optional in `RAISED`: `r"^(?:[A-Za-z_]\w*\.)*([A-Z]\w*)(?:: (.*))?$"`, use `said = raised[2] or ""`, and require `said` to be non-empty before returning it for `name in WORDED` (`if name in WORDED and said:`). Plain-English `job_message()` strings contain spaces and `"Stopped"` is handled before `RAISED`, so none match this pattern.

---

### R4 · `alerts.tell()` repeatedly bumps an already-read `budget:new` alert to the top of `/alerts` and `/admin/errors` every 15 minutes
**Where:** [api/alerts.py:133-141](../../api/alerts.py#L133-L141), [api/limits.py:88-94](../../api/limits.py#L88-L94), [worker/jobs.py:118-119](../../worker/jobs.py#L118-L119), [worker/cron.py:10](../../worker/cron.py#L10)

```python
# api/alerts.py:136-138
if a is not None and (a.seen_at is None or _utc(a.last_at) > now() - REPEAT_WINDOW):
    a.title, a.message, a.link, a.last_at = title[:300], message[:1000], link, now()
```

When a workspace has `auto_prepare=True` and is at its spending cap with at least one photo waiting in `new`, `worker/cron.py` runs `sync_all` → `sync_drive` every 15 minutes, calling `limits.tell_new_photos()` → `alerts.tell()`. Because 15 minutes is shorter than `REPEAT_WINDOW` (1 hour), `_utc(a.last_at) > now() - REPEAT_WINDOW` remains permanently `True` even after the alert has been marked read (`a.seen_at is not None`) and even when `title` and `message` have not changed, overwriting `a.last_at = now()` on every sync for the rest of the month.

Because both `alerts.listing()` and `admin.errors()` order by `Alert.last_at.desc()`, this already-read, unchanged notice is pushed back to the top of the workspace's bell and `/admin/errors` every 15 minutes, ahead of newer workspace and server errors, with a continually refreshed timestamp.

**Fix:** Do not update `a.last_at` when `a.seen_at is not None` and the alert's `title`/`message` are unchanged (or have `tell_new_photos()` suppress repeating an already-seen notice with the same text instead of relying on sliding `last_at` within `REPEAT_WINDOW`).
