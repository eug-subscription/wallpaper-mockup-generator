# Codebase review: Mockup Generator at 71f8648, 10 Dec 2026

Tests, lint and the golden test pass, and the non-negotiables hold in code. I found 16 real bugs, none in render maths; two of the worst I reproduced with the repo's own test fixtures. The review changed nothing in the repo; this report was saved afterwards at the owner's request.

Each finding is tagged Must fix or Should fix as you defined them, with an impact word so you can rank.

**Status, 11 Dec 2026:** the five most important (P1, J1, P2, J2, P3) are fixed, each with a test that fails on the old code and passes on the new: commits `a81c506` (J1), `e3add6a` (J2) and `da20713` (P1, P2, P3, HANDOVER), pushed in `5a05692`. Later the same day every other Must fix was fixed too (A1, W1, J3, W2, P6, P4, P5, W6, W5, W3, W4), plus P8, in `37a5744` to `31d585a`, after the four bugs an audit that day found in the first fixes (`c089d7b`). The API changes have tests; the web changes were checked in a browser on the local app, without Save. `make test` (194 passed), `make lint` and the web typecheck pass. On 12 Dec 2026 the four web bugs a second audit found in those fixes were fixed in `a3472e4`: a failed Swap preview picked again, Swap's message outliving Swap, the zoomed-in full-size spinner, and Remove keeping the 200 MB message; also the Costs page's "today". Each was seen in a browser on the old code and gone on the new. All pushed on 12 Dec 2026. The Should fix findings and the questions are still open, as is the audit's note on how long failed jobs are kept.

## Most important, in priority order

1. ~~**P1**: an image whose Etsy file uploaded but whose Shopify upload failed can never be finished. It shows as "Saved" and Save is refused.~~ **Done** (`da20713`).
2. ~~**J1**: a job whose process is killed (out of memory) leaves the product stuck in saving or picking, or a slot stuck rendering, with no way out in the app.~~ **Done** (`a81c506`).
3. ~~**P2**: Save renders from the room as it is now, not as it was approved. It never re-checks that the room is still Ready and approved, and one deleted room blocks the whole Save.~~ **Done** (`da20713`).
4. ~~**J2**: clean-up deletes files before its database transaction commits. One failing product leaves earlier ones with files gone but not marked cleared.~~ **Done** (`e3add6a`).
5. ~~**P3**: the Products page silently shows only the newest 200 products.~~ **Done** (`da20713`).

## Findings by area

### Products, review and Save

**P1 · Must fix (high) · half-saved image can't be completed · ✅ Done 11 Dec 2026 (`da20713`)** · [products.py:431-433](../../api/products.py#L431-L433), [products.py:819](../../api/products.py#L819)
- Done: `to_save` (approved, not both files in Drive) drives `start_save`, the Save job and, through a new API field, the web's count. The card says "Partly saved", with which file is missing. Test: `test_save_finishes_a_half_saved_image`. Checked in the browser on a faked UI-TEST product: "Save 1 to Drive" is enabled (Save not pressed).
- Code: `return any(e.get("drive_file_id") for e in (r.exports_json or {}).values())` and `if not any(r.decision == "approved" and not in_drive(r) for r in renders):`
- Wrong: "in Drive" means either file, and `start_save` only counts approved images not in Drive. The worker would handle a half-saved image, but the gate never lets it run.
- Scenario (reproduced): approve one image and Save; the Etsy upload succeeds and the Shopify upload fails. The product returns to review with "Save failed", Save again answers 409 "approve another image first", and changing the image answers 409 "saved to Drive". The Shopify file stays missing while the card says Saved.
- Fix: count an image as to-save until both files have a Drive id, in `start_save` and in the web's `toSave`.
- Visible: Save becomes available in that state.

**P2 · Must fix (medium) · exports aren't tied to the room that was reviewed · ✅ Done 11 Dec 2026 (`da20713`)** · [products.py:6-7](../../api/products.py#L6-L7), [products.py:866-880](../../api/products.py#L866-L880), [library.py:223-228](../../api/library.py#L223-L228)
- Done: each render stores `room_prepared_at` in `params_json` (no migration). If a room was prepared again, Save sends that image back to review and renders it again. If the room is gone or no longer approved, the slot fails, so it can be swapped or rejected. In both cases nothing is saved, and the product's error says why. The Save job checks again before exporting. A render from a room that is gone or no longer approved fails, where before it rendered, or with a NULL room left the slot queued. Limits: renders made before the fix have no stamp, so for them only a gone or unapproved room is caught. An image already half in Drive can't go back to review, so it's finished from its room as it is now, if that room is still usable. Test: `test_save_checks_the_rooms`.
- Code: docstring "only Ready, approved mockups are ever rendered (non-negotiable 4)"; Save does `directory = mockup_dir(data_dir, mockup_id)` then reads `plate.png` and the template as they are now.
- Wrong: `selectable` is checked only when picking and swapping ([products.py:529](../../api/products.py#L529)). A render row stores nothing about which preparation it was made from.
- Scenario A: a product is reviewed with room 141. The room is then fixed, re-prepared or excluded. Save exports from the new mask, or from an excluded room, with no re-review; the decision stays approved.
- Scenario B (from reading, not run): the room's photo is deleted from Drive, so sync deletes the mockup and the slot's `mockup_id` becomes NULL ([models.py:135](../../api/models.py#L135)). The slot still shows as approved; Save fails for the whole product with a missing `mockups/None/meta.json` until that slot is swapped.
- Fix: stamp each render with the mockup's `prepared_at`. At Save and re-render, refuse or reset slots whose room changed, is no longer selectable, or is gone.
- Visible: yes; affected slots would go back to pending or show "room changed".

**P3 · Must fix (medium, from product 201) · Products list capped at 200 · ✅ Done 11 Dec 2026 (`da20713`)** · [products.py:785-789](../../api/products.py#L785-L789), [page.tsx:37](../../web/app/products/page.tsx#L37)
- Done: no cap, and the slot counts read only status and decision, not whole render rows. The API lists 3,000 products in about 0.2 s (1 MB JSON, measured on SQLite). The page still draws every product, so past a few thousand, server-side paging is next. Test: `test_products_list_has_every_product`.
- Code: `def list_products(db, q="", limit: int = 200)`, with `q` applied after the cut; the page calls `api("/products")` and filters in the browser.
- Scenario: the 201st product makes the oldest vanish from the list, search and tab counts. Its Drive link is reachable only by typing the URL. HANDOVER §7.2 says cleared products stay listed.
- Fix: paginate, or search and filter on the server.
- Visible: older products reappear.

**P4 · Must fix (medium, only for such files) · 16-bit PNG designs are mis-rendered · ✅ Done 11 Dec 2026 (`6907384`)** · [products.py:167](../../api/products.py#L167), [products.py:199-206](../../api/products.py#L199-L206), [color.py:8](../../engine/color.py#L8)
- Done: One reader, `read_design`, for upload and every render: 16-bit to 8 bits, grey to colour, transparency over white. Test: `test_a_design_is_read_as_the_browser_shows_it`.
- Code: `cv2.imread(..., cv2.IMREAD_UNCHANGED)`, then `a = img[..., 3:].astype(np.float32) / 255` and `x = img_u8.astype(np.float32) / 255.0`.
- Wrong: the upload accepts 16-bit PNGs, but every later step assumes 8 bits.
- Scenario (run on synthetic files): a 16-bit RGB design comes out 99.6% pure white after lighting, and so does its 1024 px copy for the model. A 16-bit RGBA design becomes garbage 8-bit values. I did not run a full render.
- Fix: convert to 8 bits in `load_design`, or refuse at upload with a clear message.
- Visible: only for 16-bit files, which are broken today.

**P5 · Must fix (low) · JPEGs with EXIF rotation are placed unrotated · ✅ Done 11 Dec 2026 (`6907384`)** · [products.py:167](../../api/products.py#L167), [products.py:199](../../api/products.py#L199), [new-product-form.tsx:71](../../web/app/products/new/new-product-form.tsx#L71)
- Done: `read_design` applies the EXIF orientation, read from the header only; all eight checked against Pillow's own turning. A phone photo stored 400 × 200 with orientation 6 is now 200 × 400 on the server too.
- Wrong: `IMREAD_UNCHANGED` ignores EXIF orientation, while the browser preview and `naturalWidth` apply it.
- Scenario (run): an orientation-6 JPEG reads as 400 × 200 on the server and 200 × 400 in the browser. The form's size and warning are for the turned image; renders use the unturned one.
- Fix: apply EXIF orientation in `load_design` and `create_product`.
- Visible: only for such files.

**P6 · Must fix (medium) · full size can get stuck for good · ✅ Done 11 Dec 2026 (`d352a8e`)** · [review-view.tsx:72](../../web/app/products/[id]/review-view.tsx#L72), [review-view.tsx:38](../../web/app/products/[id]/review-view.tsx#L38), [viewer.tsx:316](../../web/app/products/[id]/viewer.tsx#L316), [products.py:376-383](../../api/products.py#L376-L383)
- Done: The page waits by slot and version; a failed full-size render fails its job (shown under the bell) and its failure callback, also run for a killed job, marks it `full_failed`, so the button says "Full size failed: try again". A slot whose room is gone is refused. Test: `test_a_full_size_view_that_fails_is_told`; Full size checked in the browser.
- Code: `setWaitingFull((w) => [...w, id])` is the only write, keyed by id rather than version. On the server a failed full render stores nothing and returns "failed" as a normal result.
- Scenario: ask for Full size on slot 3, then move, scale or swap it. The new version has no full image and the id is still listed. The card's button spins for ever, the viewer never asks again, and the page refreshes every 2 s while open. The same happens when the full-size job fails, and no alert is raised.
- Fix: track id and version, drop the entry when the image arrives or the version changes, and record a failed full render.
- Visible: removes the stuck spinner.

**P7 · Should fix · changing Etsy export sizes would break saved products' pages** · [products.py:729-731](../../api/products.py#L729-L731)
- Code: `shape = next(k for k, v in ETSY_SHAPES.items() if (v.width, v.height) == size)`
- Blocks: changing export sizes (HANDOVER §8 says they can change later). Every product saved before the change would raise `StopIteration` and answer 500.
- Fix: store the shape name in `exports_json`. Visible: no.

**P8 · Should fix · the model's reason is stored untruncated · ✅ Done 11 Dec 2026 (`31d585a`)** · [products.py:259](../../api/products.py#L259), [models.py:139](../../api/models.py#L139)
- Done: Cut to 1000. Test: `test_a_long_reason_from_the_model_is_cut`.
- Code: `reason=k["reason"] or ""` into `String(1000)`.
- Scenario: a garbled long reason makes Postgres refuse the insert, and the product fails at picking. SQLite tests can't see this.
- Fix: cut to 1000, as errors are cut to 2000. Visible: no.

### Jobs, queue, alerts, clean-up

**J1 · Must fix (high) · killed jobs leave stuck states · ✅ Done 11 Dec 2026 (`a81c506`)** · [jobs.py:106-107](../../worker/jobs.py#L106-L107), [jobs.py:145-146](../../worker/jobs.py#L145-L146), [products.py:426-427](../../api/products.py#L426-L427), [products.py:814-818](../../api/products.py#L814-L818)
- Done: when the watch records a new failed job whose result is RQ's "Work-horse terminated unexpectedly" (or "stuck in intermediate queue"), it runs that job's failure callback once, after the alerts are committed. A job that raised already had its callback run, so the watch leaves it alone and can't undo a newer attempt. The callback docstrings now say this. Prepare's fixed job id still hides a repeat failure from the watch (J3), but the sync's `reap_stale` covers that case. Test: `test_killed_jobs_are_put_right`.
- Code: `"""RQ failure callback, also run when the worker is killed (out of memory) or the job times out."""`
- Wrong: in the installed rq 3.0.1, a work horse killed on its own goes through `handle_job_failure`, which runs no callback. Callbacks run only for raised exceptions (including timeouts) and for jobs abandoned by a dead worker.
- Scenario: a render or Save is killed by the kernel for memory. The slot stays "rendering", which blocks Save, or the product stays "saving", where every action is refused. The bell says "try again" but there is nothing to try. Only mockup preparation has a reaper (`reap_stale`).
- Fix: when `watch` sees a failed job, apply the same state repair as the callbacks.
- Visible: stuck items would show as failed, with their error.

**J2 · Must fix (high effect, rare trigger) · clean-up isn't atomic per product · ✅ Done 11 Dec 2026 (`e3add6a`)** · [cleanup.py:45-52](../../api/cleanup.py#L45-L52), [cleanup.py:57-69](../../api/cleanup.py#L57-L69), [jobs.py:67-70](../../worker/jobs.py#L67-L70)
- Done: each product is marked cleared and committed, then its files are deleted. A product that fails is rolled back and skipped, the rest are cleared, and the run then raises, naming it, so it shows under the bell. A run killed between the commit and the deletion leaves files on disk, not a broken page. The cron timeout (Q4) is unchanged. Test: `test_clean_up_one_product_at_a_time`.
- Code: `shutil.rmtree(t, ignore_errors=True)` … `p.cleared_at = now()`, all inside one session for the whole run.
- Scenario (reproduced): products A and B are due. B's design file and previews are missing, so `design_thumb` raises "the design file is missing". A's files are already deleted, but the rollback leaves A's `cleared_at` empty. A's page lists 10 previews that all answer 404. This repeats daily, so products after B are never cleared.
- The same happens on a timeout (cron jobs get RQ's 180 s default) or a kill mid-run.
- Fix: commit per product and catch per-product errors.
- Visible: no.

**J3 · Must fix (medium) · the bell misses repeat failures and floods on recurring ones · ✅ Done 11 Dec 2026 (`1439f37`)** · [alerts.py:116-117](../../api/alerts.py#L116-L117), [alerts.py:124](../../api/alerts.py#L124), [queue.py:26-27](../../api/queue.py#L26-L27)
- Done: Job alerts are keyed by job, arguments and the error's last line, and dated by when the job failed; a failure is told once an alert with its key was recorded at or after it. The old `job:<id>` keys are still read, so nothing is told twice on deploy. Opening the panel marks read only the rows it shows. Tests: `test_a_job_that_fails_again_is_told_again`, `test_a_recurring_failure_counts_up_on_one_row`, `test_failures_told_before_the_new_keys_arent_told_again`, `test_only_the_alerts_shown_are_marked_read`.
- Code: `known = set(... Alert.key.in_([f"job:{i}" for i in ids]))` with fixed job ids such as `f"prepare-{mockup_id}"` and `"thumbnails"`.
- Scenario A: mockup 12 fails to prepare, is prepared again and fails again. The second failure is "known" and never shown, for 90 days.
- Scenario B: a broken Drive key fails the sync every 15 minutes. Each failure has a new job id, so it adds a new row instead of counting up: 96 a day.
- Also: opening the panel loads 50 rows but marks all unread as read ([alerts.py:196-197](../../api/alerts.py#L196-L197)).
- Fix: key job alerts on function, arguments and end time, and count up by function and error.
- Visible: bell counts change.

**J4 · Should fix · two queues don't protect renders from library runs** · [docker-compose.yml:74](../../docker-compose.yml#L74), [queue.py:1-2](../../api/queue.py#L1-L2), [HANDOVER.md:143](../../docs/HANDOVER.md#L143)
- Code: `rq worker-pool ... --num-workers "${WORKERS:-1}" default prepare`, against the claim "so a long library run never holds up a render".
- Scenario: with `WORKERS=2`, ops press Prepare for 20 photos. Both workers hold a preparation (minutes each, 45 min timeout). A new product waits in picking until one finishes, and so does `watch`.
- Fix: a worker that serves only `default` (memory allowing), or correct the claim.
- Visible: faster products during library runs.

### API and data

**A1 · Must fix (medium, frequency unknown) · writes are committed after the response is sent · ✅ Done 11 Dec 2026 (`37a5744`)** · [main.py:79-81](../../api/main.py#L79-L81), [db.py:36-38](../../api/db.py#L36-L38)
- Done: `Depends(get_db, scope="function")`. Test: `test_a_change_is_committed_before_the_answer` (a failed commit answered 200; now 500).
- Code: `with session() as s: yield s`, with the commit on exit.
- Wrong: in the installed FastAPI 0.165.2 the response is sent inside the dependency's scope, so the commit runs after the client has its 200. Swap, adjust, Save and create commit explicitly; decisions, approve-all, rename, mockup approve/exclude/fix, settings and the Drive routes don't.
- Scenario: press Approve. The server action then refreshes the page, and that read can land before the commit, showing the old state. A failed commit is never reported to the user.
- Fix: commit before returning, or give `get_db` function scope.
- Visible: no.

**A2 · Should fix · blocking work in the one async route** · [main.py:409-441](../../api/main.py#L409-L441)
- `create_product` is `async def`, and reads, decodes and writes a design of up to 200 MB on the event loop. Every other API request, including `/health`, stalls for those seconds.
- Fix: make it a sync route or use a thread. Visible: no.

**A3 · Should fix · two patterns for "queue a job"** · [main.py:226-234](../../api/main.py#L226-L234) against [main.py:497-498](../../api/main.py#L497-L498)
- Prepare, fix and prepare-many queue before the commit; swap, adjust and Save commit first.
- It's safe today only because a job takes about a second to import its code. Preloading modules in the worker would let a job read the old fix.
- Fix: always commit, then queue.

**A4 · Should fix · dead code** (each searched repo-wide)
- [models.py:11-14](../../api/models.py#L11-L14): `MOCKUP_STATES`, `PRODUCT_STATES`, `RENDER_STATES`, `DECISIONS` appear only in comments. Statuses are bare strings in api, worker and web.
- `Mockup.thumb_path` ([library.py:304](../../api/library.py#L304)) and `Mockup.excluded_at` ([main.py:220](../../api/main.py#L220)) are written and never read.
- [costs.py:32](../../api/costs.py#L32) `PERIODS`; the `User` model; `restored` in [library.py:90-92](../../api/library.py#L90-L92), since `in_drive` is never set False.
- [exports.py:59](../../engine/exports.py#L59) `specs_for` is used only by its test; [segment.py:150](../../engine/prep/segment.py#L150) `save_masks` has no caller.
- [.env.example:42](../../.env.example#L42) `OUTPUT_FOLDER_ID` is read nowhere.
- Migration 0001 seeds a `ceiling_ft` row that nothing reads.

**A5 · Should fix · duplicated definitions in the backend**
- The settings lookup exists twice: [library.py:40](../../api/library.py#L40) `get_setting` and [products.py:101](../../api/products.py#L101) `setting`.
- `DESIGN_SUFFIXES`: [storage.py:47](../../api/storage.py#L47) and [products.py:53](../../api/products.py#L53).
- `THUMB_SIDE = 640`: [storage.py:31](../../api/storage.py#L31) and [products.py:81](../../api/products.py#L81).
- The 1024 px cap: [choose.py:30](../../api/choose.py#L30) and [kie.py:33](../../engine/ai/kie.py#L33).
- The 28 in default: [models.py:18](../../api/models.py#L18), [pattern.py:13](../../engine/render/pattern.py#L13) and two web fallbacks.

Migrations: none. The chain is linear with one head (0006). On SQLite it upgrades, matches `api/models.py` with types compared, and downgrades to base.

### Library and engine

**E1 · Should fix · resize flag passed in the wrong position** · [exports.py:88](../../engine/exports.py#L88), [exports.py:231](../../engine/exports.py#L231)
- Code: `cv2.resize(alpha.astype(np.float32), (...), cv2.INTER_AREA)`
- Wrong: the third positional argument is `dst`, so the default linear interpolation is used. Confirmed: the result equals the linear one and differs from area.
- Effect: default crops and close-up boxes are computed from an aliased mask. On a synthetic mask the boxes came out the same either way.
- Fix: `interpolation=cv2.INTER_AREA`.
- Visible: possibly; a crop or close-up box could shift slightly in some rooms, so check marked rooms first.

**E2 · Should fix · cache files are written in place and a bad one is never recovered** · [kie.py:131-134](../../engine/ai/kie.py#L131-L134), [kie.py:182-183](../../engine/ai/kie.py#L182-L183), [segment.py:71-73](../../engine/prep/segment.py#L71-L73)
- Scenario: a kill or full disk mid-write leaves a truncated file. Later reads raise (`decode` raised on a half PNG in my run) rather than re-ask, so that mockup fails to prepare every time until someone deletes the file.
- Fix: write to a temp name then rename, and treat an unreadable entry as a miss.

**E3 · Should fix · Costs hard-codes the image model** · [costs.py:75-76](../../api/costs.py#L75-L76)
- `IMAGE_MODEL = "nano-banana-2-1"` with its credit table. Switching to Nano Banana 3 (the planned test) leaves the Details drawer with no sizes for the new model.

Render maths, light map, QA thresholds, key and plate checks: none. They match RENDER_ENGINE.

### Web app

**W1 · Must fix (low-medium) · emptied number fields give NaN · ✅ Done 11 Dec 2026 (`003bc19`)** · [new-product-form.tsx:237](../../web/app/products/new/new-product-form.tsx#L237), [slot-tools.tsx:235](../../web/app/products/[id]/slot-tools.tsx#L235), [fixer.tsx:394](../../web/app/library/[id]/fix/fixer.tsx#L394), [library-view.tsx:220](../../web/app/library/library-view.tsx#L220)
- Done: `numberOr` in `web/lib/units.ts`, in the four fields. Checked in the browser: an emptied repeat goes back to 28 in, an emptied ceiling to 96 in, with Save still disabled.
- Code: `onChange={(v) => setRepeat(v ?? defaultRepeat)}`. The field sends NaN, not null, when emptied (read in react-stately 3.52.0), so `??` never applies.
- Scenario: the screens show "NaN in (NaN cm)" and "about $NaN". In the fixer, clearing the ceiling enables Save with nothing changed; the API then re-prepares the mockup and clears its approval.
- Fix: one helper that maps NaN to the fallback, as [settings-view.tsx:196](../../web/app/settings/settings-view.tsx#L196) already does.
- Visible: the NaN texts go.

**W2 · Must fix (low) · the bell says "No errors" when it couldn't load · ✅ Done 11 Dec 2026 (`1439f37`)** · [alerts-bell.tsx:56](../../web/app/alerts-bell.tsx#L56)
- Done: It says "Couldn't load the errors".
- Code: `if (!list) return setItems([]);`
- Fix: a "couldn't load" state. Visible: on failure only.

**W3 · Must fix (low) · Swap previews spin for ever on failure · ✅ Done 11 Dec 2026 (`c7b4421`)** · [viewer.tsx:181](../../web/app/products/[id]/viewer.tsx#L181), [viewer.tsx:222](../../web/app/products/[id]/viewer.tsx#L222)
- Done: A preview job that raised early or was killed is marked failed by a failure callback (`on_try_failure`, also run by the watch); a refused request says why; after 3 minutes with no preview, Swap stops waiting. Test: `test_a_swap_preview_whose_job_dies_is_marked_failed`; Swap checked in the browser.
- Code: `void tryRooms(r.id, ids);`, then a 1.5 s poll while any preview is awaited.
- Scenario: the request is refused or the job dies. Nothing is shown and the polling never ends.
- Fix: use the result and stop after a limit.

**W4 · Must fix (low) · upload errors show a parser message · ✅ Done 11 Dec 2026 (`9116010`)** · [new-product-form.tsx:116-118](../../web/app/products/new/new-product-form.tsx#L116-L118), [route.ts:7](../../web/app/api/products/route.ts#L7), [next.config.ts:9](../../web/next.config.ts#L9)
- Done: The form refuses a file over 200 MB as it's chosen, the route answers a cut-short body with a message, answers are read safely (401: reload and sign in), and the proxy limit is 201 MB. Checked in the browser with a 201 MB file.
- Scenario: a file over 200 MB uploads in full, the proxy cuts the body, `formData()` throws, and the form shows a JSON parse error. The API's own "over 200 MB" message can't be reached. The same happens for a 401 after the session ends.
- Fix: check `file.size` first and parse answers defensively.

**W5 · Must fix (low) · room images cached for a year without a version · ✅ Done 11 Dec 2026 (`c9b24af`)** · [slot-media.tsx:61](../../web/app/products/[id]/slot-media.tsx#L61), [viewer.tsx:176](../../web/app/products/[id]/viewer.tsx#L176), [viewer.tsx:590](../../web/app/products/[id]/viewer.tsx#L590), [route.ts:12](../../web/app/files/[id]/[name]/route.ts#L12)
- Done: The API sends `room_prepared_at` on a slot and `prepared_at` on a Swap choice; the page uses `fileUrl`. Test: `test_room_images_carry_their_version`; in the browser every room image asked for has `?v=`.
- These three URLs skip the `?v=prepared_at` the Library uses, yet are served `immutable`. After a room is re-prepared, product pages keep the old plate.
- Fix: use `fileUrl`.

**W6 · Must fix (low, from 28 Mar 2027) · times are formatted in two time zones · ✅ Done 11 Dec 2026 (`e7d0c5c`)** · [product-display.ts:64-72](../../web/lib/product-display.ts#L64-L72), [products-view.tsx:270](../../web/app/products/products-view.tsx#L270), [detail-view.tsx:237](../../web/app/library/[id]/detail-view.tsx#L237)
- Done: `TIME_ZONE = "Europe/London"` in `web/lib/display.ts`, in all four places (with the audit's `review-view.tsx` one); no hydration warnings in the browser.
- `toLocaleString("en-GB", …)` has no `timeZone`. These client components render first on the server (UTC), then in the browser.
- The two agree in winter. Under BST the server HTML is an hour behind and React reports a hydration mismatch.
- Fix: pass `timeZone: "Europe/London"`.

**W7 · Should fix · sign-in is enforced in one place only** · [proxy.ts:56](../../web/proxy.ts#L56), [api.ts:20-23](../../web/lib/api.ts#L20-L23)
- No action or route checks the session; with none, calls still go out with the internal token.
- Not exploitable today; I read Next 16.5.1's action forwarding and image fetch, and both pass back through the proxy.
- Blocks: importing any server action into the layout or bell, or editing the matcher, would open it silently. `pickerToken()` returns a Drive access token.
- Fix: refuse in `headers()` when sign-in is on and the address isn't allowed.

**W8 · Should fix · no timeout on web-to-API calls** · [api.ts:34](../../web/lib/api.ts#L34). A stuck API leaves pages on the spinner, and one stuck server action holds the tab's others.

**W9 · Should fix · API values hard-coded in the UI** (all equal today)
- Export sizes at [viewer.tsx:46](../../web/app/products/[id]/viewer.tsx#L46); `SLOTS = 10` at [review-view.tsx:27](../../web/app/products/[id]/review-view.tsx#L27); the "30 days" and "90 days" texts.
- Repeat range 2 to 200, ceiling 60 to 300, name limits 64 and 300, `PREP_COST = 0.15` (HANDOVER says $0.145).
- The resolution thresholds and both sentences, in [units.ts:9-30](../../web/lib/units.ts#L9-L30) and [products.py:64-129](../../api/products.py#L64-L129).
- Several are already served by `GET /about`.

**W10 · Should fix · product rules re-derived in the UI** · [review-view.tsx:43-61](../../web/app/products/[id]/review-view.tsx#L43-L61)
- `editable`, `renamable`, `saveBlocker` and the busy sets copy `EDITABLE`, `rename` and `start_save`.
- Blocks: fixing P1, or adding any status, needs the same edit in four web files. Fix: the API sends `can_edit`, `can_save` and a reason. *(11 Dec 2026: the P1 fix added `to_save` per render, so the web no longer works out what Save will upload; the rest stands.)*

**W11 · Should fix · duplication inside web**
- The action runner exists four times, the server-action wrapper three times, and "The API isn't reachable." six times.
- Zoom and pan are written twice (viewer and fixer).
- Room labels have drifted: "Living" in the Library ([display.ts:17](../../web/lib/display.ts#L17)), "Living room" on products ([product-display.ts:44](../../web/lib/product-display.ts#L44)). Unifying them changes what the user sees.

Contracts: none. Every route the web calls exists; field names, nullability and all status and enum values match on both sides.

### Tests

All Should fix.
- **T1**: the only code that writes to Drive is never run by a test. `DriveWriter`, `exchange_code`, `decrypt` and the five `/drive` routes are always replaced ([drive_write.py:89-176](../../api/drive_write.py#L89-L176)). Flipping `safe_to_retry` on upload would pass every test.
- **T2**: every preparation test passes `ai=None`, so the plate-changed and key-failed decisions in [pipeline.py:396-426](../../engine/prep/pipeline.py#L396-L426) are untested. Dropping the verify step would pass the gate. Done for the plate check 15 Dec 2026: `tests/test_plate_check.py` prepares with a stand-in image model. The `key_failed` path is still untested.
- **T3**: the homography test can't fail ([test_engine_units.py:33-40](../../tests/test_engine_units.py#L33-L40)). It checks P·P⁻¹·P against P; mirrored and wrongly scaled matrices passed in a mutation run.
- **T4**: the sRGB check passes for any profile over 300 bytes ([test_view_exports.py:169](../../tests/test_view_exports.py#L169)).
- **T5**: job names are strings and every `enqueue_*` is stubbed. `worker/cron.py`, the four failure callbacks and the sync's `rmtree` have no test, and the cron service has no health check. A renamed job would pass the gate and fail live.
- **T6**: no tests for the P1, P2 and J2 cases, and none in `web/`. *(11 Dec 2026: tests added for P1, P2, P3, J1 and J2, and for the API side of the later fixes; `web/` still has none, so its fixes were checked in a browser.)*

No skips or xfails, no network use, no order dependence.

### Scripts, build and ops

All Should fix.
- [testset.py:120](../../scripts/testset.py#L120): the download sits outside the `try` whose comment says one bad room must not stop the run. 12 of the 25 test-set photos are gone from Drive, so a run without the local cache dies with no results.
- [choose_review.py:73-101](../../scripts/choose_review.py#L73-L101) duplicates `load_view` the Phase 3 way.
- [contact_sheet.py:261](../../scripts/contact_sheet.py#L261) labels admin-set corners as "AI estimate".
- [pyproject.toml](../../pyproject.toml): `pydantic` and tz data are used but arrive only through other packages.

Gate, Makefile, Dockerfiles, compose wiring, version pins and lockfiles: none.

### Docs and comments

All Should fix.
- [CLAUDE.md:35](../../CLAUDE.md#L35) says there are two AI implementations. Only `kie` exists; `google` raises `NotImplementedError` ([__init__.py:26-27](../../engine/ai/__init__.py#L26-L27)). HANDOVER §13 lists it as a fallback.
- [CLAUDE.md:42](../../CLAUDE.md#L42): the sheet is at `scripts/out/testset/contact-sheet.html`.
- HANDOVER: [line 330](../../docs/HANDOVER.md#L330) gives the wrong `AI_VISION_MODEL`; [298](../../docs/HANDOVER.md#L298) omits `export_format`; [233](../../docs/HANDOVER.md#L233) says the API checks roles; [686](../../docs/HANDOVER.md#L686) says templates are memory-mapped; [312-313](../../docs/HANDOVER.md#L312-L313) names jobs that don't exist; [456](../../docs/HANDOVER.md#L456) keeps `fits[kind]`.
- RENDER_ENGINE: [line 58](../../docs/RENDER_ENGINE.md#L58) says "an 11th call" for the 12th; [146](../../docs/RENDER_ENGINE.md#L146) still says exports are JPG. [PLAN.md:16](../../PLAN.md#L16) says the same.
- [docker-compose.yml:73](../../docker-compose.yml#L73) and [.env.example:11](../../.env.example#L11) still describe the 4 GB server.
- [alembic.ini:8](../../api/alembic.ini#L8) has a file template no migration follows.

### Project rules

| Rule | Verdict |
|---|---|
| Nothing reaches Drive before Save; nothing deleted, moved or overwritten | Holds. The writer has only create-folder and upload, called only from the Save job. |
| Service account read-only | Holds (`drive.readonly`). |
| Design only resized, warped, tiled, cropped, lit | Holds. Transparency is flattened over white; quarter turns only. P4 and P5 are decode bugs, not AI. |
| Image model never gets the design; chat model at most 1024 px | Holds, enforced twice. |
| Every AI-edited room verified | Holds in code, untested (T2). |
| Only Ready mockups selected; no AI-only rendering | Holds at pick and swap. Re-render and Save didn't re-check it (P2); since 11 Dec 2026 both do. |
| Model calls only through `engine/ai/` | Holds; `google` isn't built. |
| Retries, timeouts, logging without secrets, content-hash cache | Holds. |
| web never touches the database; token server-side | Holds. |
| Inches internally, cm alongside in the UI | Holds, except three inch-only spots: "The default panel is 28 in", the 1/6/24 in move steps, and "(in)" field labels. Changing them is visible. |
| sRGB, float32, linear light, `template_version` | Holds. |
| Deletions stay inside `DATA_DIR`, own folders | Holds. Clean-up builds the design path from a database string rather than the id ([cleanup.py:46](../../api/cleanup.py#L46)); safe as written. |
| Refresh token encrypted; no secrets logged or committed | Holds. No secret in 124 commits of history. |
| `.env.example` names only, comments on own lines | Comments hold. It also carries non-secret defaults and two Drive folder ids, as HANDOVER does. |
| Models match migrations | Holds. |

## Questions

1. **"Remove my fixes"** ([detail-view.tsx:160-168](../../web/app/library/[id]/detail-view.tsx#L160-L168), [main.py:265](../../api/main.py#L265)) drops the whole fix, including `accept`, `surfaces` and `sharp_edges` (set for 141, 194, 53 and 332), which the UI can't show or set again. Is that intended? They survive only in the audit log.
2. **Two Saves at once.** `start_save` takes no row lock, so two simultaneous requests could both run and duplicate the folder and files. Next queues one tab's actions, so it needs two tabs. A test with two concurrent requests would settle it.
3. **Retry after a lost upload answer.** If Drive created the file but the answer was lost, Save again uploads a second file of the same name. Checking the folder for the name first would settle it.
4. **Cron timeouts.** Scheduled jobs use RQ's 180 s default; the manual sync sets 15 minutes. Worker log timings would show whether any run comes close.
5. **kie.ai `createTask`** is retried on network errors. Can that create two paid tasks with one recorded? kie's task list would tell.
6. **Does Elestio's proxy accept a 200 MB body?** Uploading a file near the limit on live would tell.
7. **A server action after the session ends:** there is no `app/error.tsx`, so it probably lands on Next's generic error page. Sign out in a second tab and press Approve to check.
8. **Tests read the real `.env`**, and only one test blanks the kie key. No test makes a real call today.
9. **Product page cost as the library grows:** each view loads every alternative room for each of 10 slots. Fine at 22 rooms; time it at 192.

## Test, lint and golden-test results

| Check | Result |
|---|---|
| `make test` | Pass. 174 passed in 162 s; web typecheck clean. One warning: Starlette's test client deprecates `httpx` in favour of `httpx2`. |
| `make lint` | Pass. ruff check, ruff format (89 files) and eslint clean. |
| Golden test | Pass, 7 of 7. It asserts ceiling 175 ± 5 px, floor 1918 ± 5 px, 18.2 ± 0.2 px/in, state Ready, and QA including fidelity ≥ 0.95 for mural and pattern. |

P1 and J2 were reproduced with a throwaway pytest file built on the repo's own fixtures. It was kept outside the repo and isn't saved; the scenarios above give the steps. *(11 Dec 2026: both cases are now tests in the repo.)*

## Coverage

The repo fitted in one pass. I delegated two areas to parallel reviewers and checked every finding of theirs that appears above against the code.

- **Read in full by me:** `api/`, `worker/`, `engine/`, all migrations, compose files, Dockerfiles, `.env.example`, the gate, `pyproject.toml`, CLAUDE.md, HANDOVER, RENDER_ENGINE, MANUAL_PROCESS, and the web's auth, proxy, API client, types, actions, route handlers and page loaders.
- **Read in full by the reviewers:** every other file under `web/`, all 15 test files, all 8 scripts, `reference/wall_mockup_demo.py`, README, PLAN, NANO_BANANA_3_TEST and the phase reports (0 to 3 with long lines cut).
- **Targeted only:** `uv.lock`, `web/pnpm-lock.yaml`, binary fixtures and images.
- **Not reviewed:** the git-ignored `scripts/out/tools/*.py`, `data/`, `.env`, `secrets/`.
- **Not run:** Docker, the database, Drive, fal.ai, any AI provider, or a browser. Anything visual is from code only.
