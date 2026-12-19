# Code review: Shopify & Save improvements, step 1 at `24c365f`, 19 Dec 2026

Review of Step 1 (`a378004..24c365f`: `8ffd3ef`, `ac1972b`, `4c7ffae`, `24c365f`) against the plan ([shopify-improvements-2026-12-19.md](shopify-improvements-2026-12-19.md), §1.1–1.3 and §4), the step report ([shopify-improvements-step-1.md](shopify-improvements-step-1.md)), [CLAUDE.md](../../CLAUDE.md), the codebase, and the generated approval page (`scripts/out/shopify-improvements-step-1/index.html`).

**Verdict:** Architecture, non-negotiables, RQ 3.0.1 integration, and the generated texts/alt texts are solid. Six concrete, reproduced issues (three Medium, three Low) should be fixed before pushing — R1, R2, and R3 are small fixes with direct production failure modes. No secrets, no data-loss bugs on Drive/Shopify, and no `web/` changes.

---

## Verification run at `24c365f`

- `uv run pytest`: **379 passed** (1 deprecation warning from FastAPI/Starlette `TestClient`).
- `uv run ruff check .`: **clean**.
- `uv run ruff format --check .`: **clean** (126 files).
- `web/`: 0 files changed in `a378004..24c365f` (`pnpm` not permitted inside sandbox; `web/` untouched).
- **RQ 3.0.1 runtime checks (`api/queue.py`):**
  - Verified `rq.utils.str_to_date(utcformat(now()))` returns timezone-aware UTC (`datetime.timezone.utc`), so `datetime.now(UTC) - job.last_heartbeat > LOST_AFTER` (`api/queue.py:174`) does not raise `TypeError`.
  - Verified `Worker.maintain_heartbeats()` updates `job.heartbeat(...)` periodically and `Job.prepare_for_execution` initializes `last_heartbeat`.
  - Verified `Queue.remove(job_id)` calls Redis `LREM` and returns an integer (`> 0` when removed).
- **Non-negotiables checked:**
  - **Non-negotiable 1:** `CopyWriter` receives `resize_long_side(design, 1024)` (`api/products.py:1076`); `alt_tails.describe_square()` reads only `preview_plate.jpg` (bare wall, never the design on a wall).
  - **Non-negotiable 3:** Background `write_text` only reads Shopify (`ShopTags`, `ShopEntries`, `ShopTexts`) and stores `text` in `Product.shopify_json` without `"store"` (`api/shopify_draft.py:307-321`); `save_product` merges `"store"` under `with_for_update=True` at Drive-folder creation (`api/products.py:1214-1217`).
  - **Non-negotiable 5:** No secrets or tokens in `a378004..24c365f`; `.env.example` contains names/comments only.
- **Crop math parity:** Verified `alt_tails.default_squares()` (`api/alt_tails.py:45-54`) uses `view_size(..., WHOLE, PREVIEW_SIDE)`, `whole_alpha`, `close_up_box`, and `default_crop` identically to `products.preview()` (`api/products.py:397-416`).

---

## Verified issues

### R1 · Medium · `alt_tail()` discards `unfixed` and stores/caches broken endings when both tries fail validation
**Where:** [api/shopify_text.py:770-794](../../api/shopify_text.py#L770-L794), [api/alt_tails.py:68-70](../../api/alt_tails.py#L68-L70)

`alt_tail()` reads only `"alt_tail"` from `CopyWriter._ask_twice(...)` and ignores `"unfixed"`:

```python
tail = CopyWriter._ask_twice("a room photo", question, answer, check)["alt_tail"]
return cut(tail, ALT_TAIL_MAX) or plain_tail(room_type)
```

`cut()` only enforces length; it does not fix banned words, bare-wall descriptions, or a missing opening preposition (`behind|above|beside|around|in`). When both tries fail `check()` (or the second try raises `AIError`), `alt_tail()` returns the broken ending and `describe_square()` writes it into both `record/` and `Mockup.descriptor_json["shopify_crops"]`, affecting every future product using that room.

**Reproduced:**
```python
st.alt_tail(
    BadAI(
        {"alt_tail": "in a bathroom with subtle wall texture"}, {"alt_tail": "in a bathroom with subtle wall texture"}
    ),
    img,
    "bathroom",
)
# -> 'in a bathroom with subtle wall texture'

st.alt_tail(
    BadAI(
        {"alt_tail": "behind a sofa with wallpaper in a living room"},
        {"alt_tail": "behind a sofa with wallpaper in a living room"},
    ),
    img,
    "living",
)
# -> 'behind a sofa with wallpaper in a living room'

st.alt_tail(
    BadAI({"alt_tail": "a cream sofa in a living room"}, {"alt_tail": "a cream sofa in a living room"}), img, "living"
)
# -> 'a cream sofa in a living room'  (joins as "<name> a cream sofa in a living room")

st.alt_tail(
    BadAI({"alt_tail": "photo of a sofa in a living room"}, {"alt_tail": "photo of a sofa in a living room"}),
    img,
    "living",
)
# -> 'photo of a sofa in a living room'
```

**Fix:** Inspect `got["unfixed"]` (excluding length-only failures, which `cut()` resolves). If any non-length check still fails after the second try, fall back to `plain_tail(room_type)` (and avoid caching a fallback in `record/`).

---

### R2 · Medium · Missing or unreadable `preview_plate.jpg` raises uncaught `AttributeError` in `describe_square()`
**Where:** [api/alt_tails.py:59-60](../../api/alt_tails.py#L59-L60), [api/alt_tails.py:148](../../api/alt_tails.py#L148), [api/alt_tails.py:172](../../api/alt_tails.py#L172), [api/library.py:300](../../api/library.py#L300), [api/shopify_draft.py:372](../../api/shopify_draft.py#L372)

`describe_square()` calls `cv2.imread(...)` and immediately reads `plate.shape[:2]`:

```python
plate = cv2.imread(str(directory / "preview_plate.jpg"), cv2.IMREAD_COLOR)
h, w = plate.shape[:2]
```

`cv2.imread` returns `None` (not `OSError`) when the file is missing or unreadable, raising `AttributeError: 'NoneType' object has no attribute 'shape'` (reproduced). Every caller expects only `(AIError, OSError, ValueError)` or `(ShopifyError, AIError, OSError)`:
- `alt_tails.backfill()` (`api/alt_tails.py:172`): aborts the whole backfill instead of adding the room to `failed` and continuing.
- `library._describe_room()` (`api/library.py:300`): fails `prepare_one()` instead of logging and proceeding without `shopify_crops`.
- `alt_tails.tails()` (`api/alt_tails.py:148`): guards `stale` only with `(mockup_dir(data_dir, i) / "template.npz").is_file()` (not `preview_plate.jpg`), so `shopify_draft.run()` (`api/shopify_draft.py:372`) fails to catch `AttributeError` and crashes `save_product` after Drive upload.

**Fix:** In `describe_square()`, raise `FileNotFoundError(directory / "preview_plate.jpg")` (or `OSError`) when `plate is None`; also check `preview_plate.jpg` alongside `template.npz` in `tails()` line 148.

---

### R3 · Medium · `Step.record()` overwrites `shopify_json` wholesale and can wipe background-written `text` on an early Shopify error
**Where:** [api/shopify_draft.py:339](../../api/shopify_draft.py#L339), [api/shopify_draft.py:370-376](../../api/shopify_draft.py#L370-L376), [api/shopify_draft.py:403-411](../../api/shopify_draft.py#L403-L411)

`shopify_draft.run()` loads `sj = dict(p.shopify_json or {})` at line 339 before `Step.write_text()` calls `queue.settle_text()`. If the `ai` worker is still writing `text` when `run()` begins, `self.sj` has no `"text"` key. If `client_for(conn)` (line 370) or an early `ShopifyError` raises before `Step.write_text()` reloads `"text"`, `except` calls `step.record(error=why[:500])`, which overwrites the entire JSON column with `dict(self.sj)` without locking or merging.

**Reproduced:** When background `write_text` commits `shopify_json["text"]` between `run()` loading `sj` and `client_for(conn)` raising `ShopifyError("token endpoint 503")`, the DB row ends up as:

```python
{"store": "s.myshopify.com", "error": "token endpoint 503"}
```

The already-paid background `text` is erased and has to be written again on the next Save.

**Fix:** In `Step.record()`, lock the `Product` row (`with_for_update=True`) and merge `changes` into the latest `row.shopify_json` (or preserve `row.shopify_json["text"]` whenever `"text"` is absent from both `self.sj` and `changes`).

---

### R4 · Low–Medium · Save-time duplicate-title re-check can replay cached answers and keep the colliding title
**Where:** [api/shopify_draft.py:517-520](../../api/shopify_draft.py#L517-L520), [api/shopify_text.py:808-817](../../api/shopify_text.py#L808-L817), [engine/ai/kie.py:139-144](../../engine/ai/kie.py#L139-L144)

`prompt(facts, offer)` does not include `taken`. Collision resolution relies on `_ask_twice` catching `norm(value) in taken[key]` after try 1 and sending that failure in try 2.

- When background `write_text` passed on try 1, a later collision at Save hits cache on try 1 and makes a fresh try 2 with the collision note (works).
- When background `write_text` failed another check on try 1 (e.g. `subtitle` length) and passed on try 2 with a different title `T2`, and `T2` is later taken before Save: `repeated(text, taken)` is `True`, `writer.text(facts, lists, taken)` runs, try 1 hits cache (`T1`, not in `taken`) and fails only the original check, and try 2 builds the identical `question + AGAIN` prompt and hits cache (`T2`, still colliding). Zero new API calls are made and `T2` is kept.

**Reproduced** with `KieProvider(..., cache_dir=...)`:
```text
BG title: Second Title Mural Wallpaper in Blue and Red unfixed: [] API calls: 2
repeated at Save: True
Save retry title: Second Title Mural Wallpaper in Blue and Red still colliding: True API calls: 2
```

(The existing test `test_a_title_taken_since_is_put_right_at_save` uses an uncached fake AI and only exercises the 1-try path.)

**Fix:** When `Step.write_text()` retries because `repeated(text, taken)` is `True`, pass the colliding field(s) directly into the prompt (or retry from the stored `text` with `AGAIN`), rather than re-running `writer.text()` from scratch against the same cache keys.

---

### R5 · Low · `enqueue_rooms()` has no `job_id` / `LIVE` deduplication
**Where:** [api/queue.py:185-188](../../api/queue.py#L185-L188), [Dockerfile:28](../../Dockerfile#L28)

`Dockerfile:28` runs `python -m api.queue rooms` on every API container startup. Unlike `enqueue_thumbnails()` (`job_id="thumbnails"`, `LIVE` guard) and `enqueue_text()` (`job_id=f"shopify-text-{product_id}"`, `LIVE` guard), `enqueue_rooms()` queues an anonymous job unconditionally:

```python
def enqueue_rooms() -> None:
    Queue("ai", connection=redis()).enqueue("worker.jobs.describe_rooms", job_timeout=2 * 3600)
```

If the API restarts during the 10–15 minute post-deploy backfill, or restarts while one room is failing, duplicate `describe_rooms` jobs queue up on the single-worker `ai` queue behind/ahead of product texts and repeat failure alerts.

**Fix:** Add a fixed `job_id="describe-rooms"` and `if job_status("describe-rooms") in LIVE: return`, matching `enqueue_thumbnails()`.

---

### R6 · Low · `describe_square()` replays `record/` entries without re-checking rules, and concurrent `record/` / AI cache writes are non-atomic
**Where:** [api/alt_tails.py:63-70](../../api/alt_tails.py#L63-L70), [api/alt_tails.py:84](../../api/alt_tails.py#L84), [api/alt_tails.py:149-153](../../api/alt_tails.py#L149-L153), [api/alt_tails.py:176-177](../../api/alt_tails.py#L176-L177), [engine/prep/record.py:57-60](../../engine/prep/record.py#L57-L60), [engine/ai/kie.py:133-136](../../engine/ai/kie.py#L133-L136)

Two small cache/record gaps:
1. **Stale rule replay:** `describe_square()` keys `record/` on `content_hash("alt_tail", TAIL_PROMPT, str(room_type), str([round(v, 3) for v in box]))` and returns the stored string without running `alt_tail`'s checks. Commit `24c365f` added `_BARE_WALL` without changing `TAIL_PROMPT`; reproduced that a previously recorded `"in a bathroom with subtle wall texture"` is replayed verbatim from `record/` with zero AI calls.
2. **Non-atomic concurrent writes:** `alt_tails.py` runs up to 8 worker threads (`AT_ONCE`) sharing one `KieProvider`, and during the post-deploy backfill window `backfill()` (on `ai`) and `tails()` during Save (on `default`) can describe the same room concurrently. Both `Record.put()` and `KieProvider._cache_put()` use direct `.write_bytes()` rather than write-temp + `os.replace()`; a concurrent reader hitting a half-written `.json` raises an uncaught `json.JSONDecodeError`.

**Fix:** Validate replayed tails against `alt_tail`'s checks (re-asking on failure) or include a check version in the `record/` key; make `Record.put()` and `KieProvider._cache_put()` atomic via temp file + `os.replace()`.

---

## Plan §4 checklist audit

| §4 item | Status |
|---|---|
| Existing AI cache keys unchanged when `reasoning_effort` is `None` | Covered (`test_reasoning_effort_is_sent_and_keeps_old_answers_cached`) |
| `p.shopify_json` merge preserves pre-generated text | Covered (`test_the_first_save_keeps_a_text_written_meanwhile`); see **R3** for `Step.record()` |
| Duplicate title check includes unsaved local products and re-checks at Save | Covered (`test_two_unsaved_products_get_different_titles`, `test_a_title_taken_since_is_put_right_at_save`); see **R4** for cached 2-try collision |
| Save waits for `started` text job, cancels & runs inline if `queued` or `failed` | Covered (`tests/test_queue.py`, `test_save_waits_for_the_background_text`) |
| Existing draft without `alt_names` falls back to `CopyWriter.alts()` | Covered (`test_a_text_without_names_gets_its_new_alts_from_a_small_call`, `test_alt_texts_for_a_text_without_names`) |
| Render with non-matching Shopify box gets its own description | Covered (`test_a_square_of_its_own_gets_its_own_ending`) |
| Pattern `alt_names` never say "mural", and `"finish"` phrases refused | Covered (`test_a_patterns_names_never_say_mural`, `test_banned_words`) |
| `"ai"` queue failures surface in `api/alerts.py` | Covered (`test_failures_on_the_ai_queue_are_told`) |
| 3 real local products (≥ 1 pattern) for owner sign-off | Generated in `scripts/out/shopify-improvements-step-1/index.html`; waiting on owner sign-off |

---

## Approval page check (`scripts/out/shopify-improvements-step-1/index.html`)

Programmatically validated all 3 product texts, all 22 joined room alt texts, and all 46 stored room endings against `api/shopify_text.py`, and visually inspected key room squares:

- **Rule checks:** 0 violations across all 3 products, all 22 room alt texts (longest **117 / 125** chars), and all 46 stored room endings (**51–73 / 80** chars). US spelling clean throughout; no `"finish"` phrases; no `"adult spaces"`; pattern `alt_names` never say `"mural"`; `Office` tag omitted on the children's design (`Cute dogs`) and present on the two non-children's designs.
- **Confirmed items needing owner call (from the step-1 note):**
  1. **Room 71** (Botanical green slot 04, Cute dogs slot 01): verified in the image — only the top edge of a brown teddy bear's ears appears at the bottom margin of the square, while the stored tail reads `"behind a wood headboard, gingham pillow, and teddy bear in a kids' room"`.
  2. **Botanical green slot 02:** `alt_names[1]` is `"White line-art banana leaves green wallpaper"` — awkward phrasing.
- **Spot-checked crops against images:**
  - **Room 202 (older crop on Botanical green slot 06 vs current default):** older square cuts out the dog and its custom ending omits it (`"around an arched doorway in a hallway with sage green cabinets"`); current default square shows the dog and names `"a small dog"`.
  - **Room 297 (moved crop on Tropical leaves slot 02):** matches picture (`"beside white cabinets in a kitchen with wood beams and a chevron floor"`).
  - **Room 38 close-up:** pure bare wall with soft lighting gradient; rewritten tail is `"in a bathroom with soft warm lighting and gentle shadows"`.
- **Unmeasured before deploy (as noted in step-1 report):** end-to-end Save wall-clock timing against real Drive + Shopify is still untested; all Save tests use fake Drive and fake Shopify.
