# Code review (round 2): Shopify & Save improvements, step 1 at `5ed611c`, 19 Dec 2026

Follow-up review of `24c365f..5ed611c` (`9ceb6c5` code/tests, `5ed611c` docs) verifying the fixes for [round 1](shopify-improvements-step-1-review-2026-12-19.md) (R1–R4 + damaged room files).

**Verdict:** Clean. All four fixes and the damaged-room-file handling are sound, minimal, and covered by targeted tests. No new bugs or regressions found. Code is ready to push once the owner signs off on (or requests edits to) the approval page items.

---

## Verification run at `5ed611c`

- `uv run ruff check .`: **clean**.
- `uv run ruff format --check .`: **clean** (127 files).
- `uv run pytest tests/test_shopify_text.py tests/test_alt_tails.py tests/test_queue.py tests/test_ai_clients.py tests/test_alerts.py -q`: **136 passed**.
- `uv run pytest tests/test_shopify.py -q`: **39 passed** (175/175 Step 1 tests passed).
- `uv run pytest --collect-only -q`: **387 tests collected** (379 before + 8 new).

---

## Fix-by-fix audit

| Item | Code | Verification |
|---|---|---|
| **R1** (bad ending kept) | [api/shopify_text.py:799-800](../../api/shopify_text.py#L799-L800) | Trims with `cut(..., ALT_TAIL_MAX)`, then re-runs `check({"alt_tail": tail})`; any remaining violation returns `plain_tail(room_type)`, while length-only failures survive once cut. Covered by `test_a_rooms_ending_wrong_twice_is_never_kept` (4 bad tails + try-2 `AIError` + long-only tail). *(Note: `describe_square()` still stores the `plain_tail()` fallback in `record/`, which is valid and safe.)* |
| **R2 + damaged room files** | [api/alt_tails.py:37](../../api/alt_tails.py#L37), [L46](../../api/alt_tails.py#L46), [L123-166](../../api/alt_tails.py#L123-L166), [L182-186](../../api/alt_tails.py#L182-L186), [api/library.py:300](../../api/library.py#L300) | Replaces `cv2.imread` with `decode(...read_bytes())`; catches `UNREADABLE = (OSError, ValueError, KeyError, EOFError, BadZipFile, zlib.error)` across `backfill()`, `library._describe_room()`, `_describe_if_readable()`, and `_describe_render()`. A damaged `template.npz` still falls through to `_describe_render()` (using `preview_plate.jpg` if intact); a damaged/missing `preview_plate.jpg` returns `plain_tail(r.room_type)` without persisting it and without blocking Save. Covered by `test_a_damaged_room_never_stops_the_backfill`, `test_a_new_rooms_damaged_picture_doesnt_fail_its_preparation`, and `test_a_damaged_room_never_blocks_a_draft`. |
| **R3** (early error wipes `text`) | [api/shopify_draft.py:411-414](../../api/shopify_draft.py#L411-L414) | `Step.record()` locks `Product` with `with_for_update=True` and preserves `p.shopify_json["text"]` whenever `"text"` is not in `self.sj`. Covered by `test_shopify_failing_early_keeps_a_text_written_meanwhile`. |
| **R4** (cached 2-try collision) | [api/shopify_text.py:510-514](../../api/shopify_text.py#L510-L514), [L707-710](../../api/shopify_text.py#L707-L710), [L815-825](../../api/shopify_text.py#L815-L825), [api/shopify_draft.py:521-523](../../api/shopify_draft.py#L521-L523) | `repeated()` returns the colliding strings and `CopyWriter.text(..., instead_of=clash)` appends `TAKEN` to the prompt, giving `KieProvider` a new cache key and telling the model which text(s) to replace. Covered by `test_a_title_taken_since_is_asked_for_afresh` against real `KieProvider` disk cache. |
| **R5, R6** | Unchanged as agreed | Documented in [shopify-improvements-step-1.md](shopify-improvements-step-1.md#L40-L49). |

---

## Remaining notes

- **R4 real-model timing (`197 s`):** `KieProvider`'s per-request HTTP timeout is `180 s` (`engine/ai/kie.py:60`), so a `197 s` total reflects either a timeout retry or two `_ask_twice` calls; both `TEXT_TIMEOUT` (`600 s`) and `save_product`'s job timeout (`3600 s`) cover it.
- **Still awaiting owner decision (not code blockers):** Room 71's teddy bear ears and Botanical green's `"White line-art banana leaves green wallpaper"` on `scripts/out/shopify-improvements-step-1/index.html`.
