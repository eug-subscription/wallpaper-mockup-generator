# Code review (round 2): Workspaces, step 1 at `47e526c`, 27 Dec 2026

Follow-up review of `78c8ab9..47e526c` (`3bcf19d` code/tests, `47e526c` docs) verifying every fix for [round 1](workspaces-step-1-review-2026-12-27.md) (R1–R7 + the pre-existing temp-file race).

**Verdict:** Clean. Every round 1 finding and the pre-existing temp-file race are fixed cleanly, minimally, and with targeted regression tests. No new bugs or regressions found. Step 1 is ready for the live-backup rehearsal on Elestio's dump (after confirming `MOCKUPS_FOLDER_ID` is set on the Elestio pipeline).

---

## Verification run at `47e526c`

- `.venv/bin/ruff check .`: **clean**
- `.venv/bin/ruff format --check .`: **clean** (139 files)
- `.venv/bin/pytest tests/test_migration.py tests/test_workspaces.py -q`: **124 passed** (113 before + 11 new)
- `.venv/bin/pytest tests/test_library.py -k test_images_asked_for_at_once_are_each_made_whole -q`: **1 passed**
- `.venv/bin/pytest --collect-only -q`: **536 tests collected** (524 before + 12 new)

---

## Fix-by-fix audit

| Item | Code | Verification |
|---|---|---|
| **R1** (`try_room` workspace check) | [api/products.py:752](../../api/products.py#L752) | Checks `r is None or db.get(Mockup, mockup_id) is None` inside `session(ws)` before touching disk. Covered by `test_a_swap_preview_never_shows_the_others_room` (own render + Funky's mockup returns `"gone"` and writes no file; own mockup returns `"done"`). |
| **R2** (rehearsal script) | [scripts/rehearse_migration.py:33-48](../../scripts/rehearse_migration.py#L33-L48), [L233](../../scripts/rehearse_migration.py#L233) | Calls `bring_funkys_files(folder / "data")` after `alembic upgrade head`, adds `"/shopify"` to `PAGES`, and stubs `queue.job_status = lambda job_id: None` in `ASK` (verified compatible with both `9740d36` and `HEAD`, where `preparing()` only queries `job_started_at`/`prepare_retry_at` when status is `"started"`/`"scheduled"`). Covered by `test_the_rehearsal_asks_for_every_page`. |
| **R3** (`without_folders` sanitization) | [api/storage.py:81-91](../../api/storage.py#L81-L91) | Anchored with `(?<![\w.-])` and non-greedy path segment matching; replaces bare numeric folders with `"a folder"` and files under `renders/` (whose names embed internal render/mockup IDs) with `"a preview"`. Covered by 9 parametrized cases in `test_an_error_names_no_folder`. |
| **R4** (`session(True)`) | [api/db.py:60](../../api/db.py#L60) | Uses `type(ws) is not int`, rejecting `bool`. Covered in `test_a_session_refuses_what_gets_past_its_filter`. |
| **R5** (case-insensitive member email) | [api/workspaces.py:50](../../api/workspaces.py#L50), [WORKSPACES_PLAN.md:195](../WORKSPACES_PLAN.md#L195) | Uses `func.lower(User.email) == email` and adds lowercase normalization on write to Step 2 of the plan. Covered in `test_an_address_without_a_workspace_is_refused`. |
| **R6** (`settings_pkey` on Postgres) | [0009_workspaces.py:40-44](../../api/migrations/versions/0009_workspaces.py#L40-L44), [L117](../../api/migrations/versions/0009_workspaces.py#L117), [L135](../../api/migrations/versions/0009_workspaces.py#L135) | `_set_aside()` renames `settings_pkey` to `{name}_pkey` on Postgres on both `upgrade()` and `downgrade()`, so the new `settings` table keeps `settings_pkey`. Verified by `test_funkys_records_become_workspace_1s`. Unindexed `workspace_id` on `audit_log`/`ai_calls`/`users` intentionally left as-is for current scale. |
| **R7** (`_same_file` cleanup & doc path) | [api/workspaces.py:77-85](../../api/workspaces.py#L77-L85), [RENDER_ENGINE.md:27](../RENDER_ENGINE.md#L27) | Unlinks `tmp` in `except BaseException:` on partial copy/replace failure (covered in `test_funkys_files_are_copied_where_they_cant_be_linked`); `RENDER_ENGINE.md` updated to `/data/workspaces/<id>/cache/{ai,sam3}`. |
| **Pre-existing temp-file race** | [api/storage.py:75-78](../../api/storage.py#L75-L78), [api/products.py:324](../../api/products.py#L324), [api/library.py:177](../../api/library.py#L177) | `scratch(path)` prefixes `.{secrets.token_hex(4)}-` (preserving `.jpg` for `cv2.imwrite`). Covered by 4-thread stress test `test_images_asked_for_at_once_are_each_made_whole`. |
