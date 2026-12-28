# Code review (round 2): Workspaces, step 3 at `2e90109`, 28 Dec 2026

Follow-up review of `047defe..2e90109` on branch `workspaces-step-3`, verifying every fix for [round 1](workspaces-step-3-review-2026-12-28.md) (R1–R4) and re-checking the full Step 3 diff (`0d6ee84..2e90109`).

**Verdict:** Clean. All four round 1 issues (plus the multi-line `httpx` / Drive traceback issue found while fixing R3) are fixed cleanly, minimally, and with targeted regression tests. No new verified bugs or regressions found.

---

## Verification run at `2e90109`

- `.venv/bin/ruff check .`: **clean**
- `.venv/bin/ruff format --check .`: **clean** (156 files)
- `.venv/bin/pytest tests/test_workspace_limits.py tests/test_workspaces.py tests/test_alerts.py tests/test_web_pages.py tests/test_migration.py tests/test_costs.py tests/test_alt_tails.py tests/test_workspace_settings.py -q`: **345 passed** (326 before + 19 new)
- `.venv/bin/pytest tests/test_library.py -q`: **55 passed**
- `.venv/bin/pytest --collect-only -q`: **716 tests collected** (431 marked `database`)

---

## Fix-by-fix audit

| Item | Code | Verification |
|---|---|---|
| **R1** (`describe_rooms` / `alt_tails.backfill` gating) | [worker/jobs.py:335-336](../../worker/jobs.py#L335-L336), [api/alt_tails.py:188-209](../../api/alt_tails.py#L188-L209) | Passes `allow=limits.gate(ws)` to `copy_provider`; `backfill()` catches `limits.Stopped`, skips remaining rooms once stopped, preserves already-saved rooms, and returns `done` cleanly without raising a failure alert. Covered by `test_alt_texts_stop_between_rooms` (both `budget` and `paused`). |
| **R2** (saved guide preview after template removal) | [api/products.py:262-290](../../api/products.py#L262-L290), [api/products.py:974-981](../../api/products.py#L974-L981) | When a template is removed, `guide_preview()` falls back to `_saved_guide()`, resizing the exported file sent to Drive (`exports/<id>/<Platform>/<name>`) into `guide-<platform>-saved.jpg` — works even if the preview was never opened before template removal. `guides_shown()` drops guides with `drive_file_id=None` once their template is removed so no stale "Added when you save" card remains. Covered by `test_a_guide_in_drive_is_still_shown_without_its_template` and `test_a_guide_that_never_reached_drive_goes_with_its_template`. |
| **R3** (`alerts.plain()` & multi-line tracebacks) | [api/alerts.py:53-68](../../api/alerts.py#L53-L68), [api/alerts.py:159-177](../../api/alerts.py#L159-L177), [api/alerts.py:328-356](../../api/alerts.py#L328-L356) | `error_line()` extracts the first non-indented line after the last `Traceback (most recent call last):`, fixing multi-line `httpx` (Drive 403/404) and `SQLAlchemy` errors where the last line is a docs URL. `RAISED` matches optional `: <msg>` and lowercase/underscore exception names (`cv2.error`, `zlib.error`, `_ArrayMemoryError`); `WORDED` requires non-empty `said`; `AIUnavailable` always maps to `UNAVAILABLE` under the bell; `ABANDONED` maps to `STOPPED`; unknown formats fall back to `UNSURE`. Verified on live `OperationalError`, `IntegrityError`, and all 26 parametrized cases in `test_the_bell_says_it_in_plain_words` + `test_the_admin_sees_the_line_that_names_the_error`. |
| **R4** (`alerts.tell()` ordering & timestamp when read) | [api/alerts.py:361-394](../../api/alerts.py#L361-L394) | `NEWS_AT` / `news_at()` freezes display timestamp and sort order at `seen_at` once `seen_at < last_at` (while `last_at` still tracks the ongoing 15-minute sync for `REPEAT_WINDOW`, preventing duplicate hourly unread alerts). Both `GET /alerts` and `GET /admin/errors` stay ordered with newer errors above already-read ongoing notices. Covered by `test_a_notice_thats_been_read_stays_where_it_was`. |
