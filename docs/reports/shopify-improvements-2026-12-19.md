# Shopify & Save: speed, alt-text accuracy and cost improvements (19 Dec 2026)

Follow-up plan after completing [SHOPIFY_PLAN.md](../SHOPIFY_PLAN.md) (step 3 live, [report](shopify-step-3.md)). Final build-ready version after two code/data reviews, local export benchmarks, and live log checks. **Tested before building (19 Dec 2026, evening):** the prices, times and alt texts below are the tested ones, and the owner chose `"low"` thinking for the listing text after seeing it side by side with today's setting. **Step 1 is built (19 Dec 2026, [report](shopify-improvements-step-1.md)), approved and pushed (20 Dec 2026).**

## 1. Summary

One 10-room product, from design upload to finished Shopify draft (assuming background text finishes during review):

| Metric | Now | After Steps 1–2 | With optional Step 3 (Shopify) |
|---|---|---|---|
| **Save wait (files pre-made during review)** | 2 min 23 s – 4 min 9 s (+ hangs) | **~45 s** (~15 s Drive + ~29 s Shopify) | **~30–35 s** (~15 s Drive + ~15–18 s Shopify) |
| **Save wait ("Approve all → Save" straight away)** | 2 min 23 s – 4 min 9 s (+ hangs) | **~80–150 s** (~35 s exports + ~15 s Drive + ~29 s Shopify + up to ~70 s more when the text isn't ready) | **~65–135 s** |
| **AI cost per product** | 1.1 – 5.0¢ | **1.1 – 3.1¢** (0.6–1.6¢ room picking + 0.5–1.5¢ text) | **1.1 – 3.1¢** |
| **Alt texts naming cut-out items** | 6 of 34 | **1 of 40** in the test, from a product with an older crop; the older-crop rule in §1.2 is there to make it 0 | Same |
| **Non-negotiable 1** | Kept (chat model sees design only) | **Kept** (bare-wall room crops only; never design on wall) | Kept |
| **Non-negotiable 3** | Kept (nothing written before Save) | **Kept** (all pre-Save work stays local) | Kept |

### Where the numbers come from
- **Baseline:** rooms, exports (45 s) and Drive (47 s) from the first live product (9 Dec 2026); text cost (0.5–3.4¢) and Shopify draft (29 s) from step 2/3 runs (19 Dec 2026).
- **Local WebP benchmark (19 Dec 2026):** `method=4` vs `method=6` timed on 2 local products (16 images, 32 files): **1.9× faster** encoding, **~5% larger** files, Etsy WebPs **333–907 KB** (all under 1 MB). Scaling that saving to the live 45 s gives an estimated **~35 s** for exports (without changing `.npz` loading).
- **From logs (19 Dec 2026):** 8 of 14 kie.ai answers took 75–175 s; `productDuplicate` took <3 s; shop lists read took <2 s; 0 of 6 logged texts needed a retry; `measured_repeat_ratio` took 0.01 s of 12 s.
- **First trial (19 Dec 2026):** 3 products once each, without the shop's existing titles to avoid. Replaced by the test below.
- **Test before building (19 Dec 2026, 79 kie.ai calls, 44¢, none failed; not on the app's Costs page):**
  - **Text on `"low"`:** 18 texts for 11 designs, with the live shop's lists and 557 titles. All 18 passed the app's checks first time. **0.5–1.5¢, average 1.1¢**, against 2.3–2.6¢ for 3 of the same designs at today's setting.
  - **Time:** 43–138 s on `"low"`, median 69 s; 88–102 s at today's setting. `"low"` makes the text cheaper, not reliably faster: most of the wait is kie.ai's own. 10 of the 18 took longer than the ~66 s that "Approve all → Save" leaves them (16 s previews + 35 s exports + 15 s Drive).
  - **Room picking:** 0.6–1.6¢ for 3 designs on Hydrogen, the live model since 16 Dec 2026. The earlier 0.4–1.6¢ was measured on 3.6 Flash. It grows with the number of approved rooms (17 for murals here).
  - **Room endings:** 40 crops of 27 rooms, 0.1–0.44¢ each, average **0.27¢**. None names anything outside its crop, and every person and pet is named.
  - **Joined alt texts:** 84 checked by the app's rules, all passed (longest 115 of 125 characters). 40 were compared by eye with the finished Shopify squares: 39 right.
  - **WebP:** 24 real exports, `method=4` **1.8× faster**, **4.6% larger**, largest Etsy file 906 KB, image quality no worse (PSNR up 0.03–0.37 dB).
  - **Samples, on this Mac only:** `scripts/out/shopify-plan-test/index.html` (5 designs) and `compare.html` (today's setting against `"low"`). Open them in a browser.
  - **Tested prompt wording, on this Mac only:** `scripts/out/shopify-plan-test/tested-prompts/`: `text2.py` (listing text, `design_alt`, `alt_names`) and `tails.py` (room endings). Start from these words; the scripts themselves are for reference.
- **Not tested:** 4× Drive uploads (needs real writes to Drive), and the background jobs and Step 3 (need the code first).
- **Local DB check (19 Dec 2026):** 147 rendered room images across local test products used only **25 distinct room crops**, and only **4** (<3%) were dragged by hand.

---

## 2. Rollout plan (in order)

### Step 1: Lower thinking effort, bare-wall room crop descriptions, and background text

Tackles the biggest wait (22 s – 3 min), the biggest cost (0.5–3.4¢), and alt-text accuracy together.

#### 1.1 `"low"` thinking for listing text
- **Why:** `engine/ai/kie.py` never sets a reasoning level, and kie.ai defaults `gemini-4-hydrogen` to `"high"` — accounting for an estimated ~80% of the worst-case 3.4¢ text cost. On `"low"`, 18 test texts cost 0.5–1.5¢ (average 1.1¢) and all passed the app's checks first time. They read a little plainer, with titles as good.
- **Change:**
  - Add optional `reasoning_effort: str | None = None` to `AIProvider.describe()` / `ask()` (`engine/ai/base.py`) and `KieProvider._chat()` (`engine/ai/kie.py`).
  - **Cache key preservation:** Append `reasoning_effort` to `content_hash(...)` **only when it is set** (`reasoning_effort is not None`), so every existing cached AI answer stays a cache hit.
  - Pass `reasoning_effort="low"` from `api/shopify_text.py`.
- **Keep timeout at 180 s:** 8 of 14 real kie.ai answers took 75–175 s, so lowering the timeout would abort good responses.
- **Keep existing `_ask_twice()` retry logic:** 0 of 6 logged texts and 0 of 18 test texts needed a retry for the app's own checks. A retry adds about 0.4¢.
- **Two prompt fixes from the test (`api/shopify_text.py`):**
  - Send `for children` only when it's true. `"for children": false` led to "designed for adult spaces" and "any grown-up space"; without it, neither came back in 8 texts.
  - Never call the artwork's shine a finish: "a subtle, luminous finish" came up again, as on LW555, and can be read as the material's. Add it to `RULES` and `_BANNED` ("luminous", "glossy", "metallic" or "shimmering" before "finish"). Not tested yet.
- **Room picking stays at today's thinking:** see section 3.
- **Gate before deploy:** `"low"` itself is approved (owner, 19 Dec 2026, from the side-by-side samples). Show 3 texts from the finished code, with their joined alt texts, before going live, as the prompt changes slightly from the one tested.

#### 1.2 Bare-wall Shopify crop descriptions, stored once per library room
- **Why:** `api/shopify_draft.py` (`facts_of`) currently passes `room["summary"]` (written from the whole uncropped room photo). Both `default_crop(tpl.alpha, SHOPIFY, WHOLE, keep)` and `close_up_box(tpl.alpha)` depend **only on the room mockup**, never on the design or `lead` (`api/products.py`).
- **Change:**
  - Describe each library room's bare-wall (`preview_plate.jpg`) default Shopify square crop **once**, and store a ready-to-use alt-text tail on `Mockup.descriptor_json` (replayed from `record/` when the crop box hasn't changed, invalidated if `box` changes after re-preparation):
    ```json
    "shopify_crops": {
      "default": { "box": [x, y, w, h], "alt_tail": "behind a curved cream sofa in a living room with wall sconces" },
      "detail":  { "box": [x, y, w, h], "alt_tail": "above white wainscoting beside a brass sconce in a hallway" }
    }
    ```
  - **No cold rooms landing on Save:**
    - Generate `shopify_crops` inside `_describe_room()` in `api/library.py:281` whenever a new or re-prepared room is prepared (right after `room` and `subjects`).
    - Run a one-off backfill over all currently approved rooms **before going live** (about 0.5¢ a room for both crops: ~12¢ for the 23 approved here; each new room costs the same once), so Save never stalls running up to 10 crop-description calls. Keep lazy generation only as a safety fallback if a room somehow lacks it.
  - Prompt rules for the tail: US English, concise (~50–75 chars), describes only what is visible inside the square crop, never mentions the wallpaper or the wall's color, always names a person or an animal, no trailing full stop, no `"image of"` / `"photo of"` / `"mockup"`. Give the prompt the room type the app already has, as a close-up may not show which room it is. Use `"low"` thinking.
  - **Code-assembled alt texts (`api/shopify_text.py`):**
    - Remove `{rooms}` and per-slot room `alts` from the main listing-copy prompt. Ask instead for `design_alt` (for `00-design.webp`) plus **4–5 short varied design phrases** (`alt_names`, 4–8 words, e.g. `"Green and gold banana leaf mural"`). On a pattern each says "wallpaper" and never "mural": in the first run 3 of 3 patterns got a "mural" name, and none of 5 did once the prompt said so. Check it in `problems()` too.
    - Code stitches `f"{name} {tail}"` across slots (cycling phrases so neighbouring slots vary), enforces US spelling and uniqueness, and trims to 125 chars with `cut()`.
    - **Backwards compatibility for existing drafts (e.g. LW555):** Products that already have a draft in `shopify_json["text"]` have no `alt_names`. When adding a room to such a product on a later Save, keep the existing small `CopyWriter.alts()` call as a fallback (passing the new bare-wall crop tail). Tested on the LW555 design: 2 good alt texts, 0.3¢.
    - **Joined phrasing, tested:** 84 joined alt texts on 10 products read naturally and passed every check. Two close-up endings are awkward (rooms 26 and 195, "above white diagonal molding"), but no product has used those close-ups. Look through the endings after the backfill.
  - **A crop that isn't the room's stored one:** use the stored tail only when the render's own Shopify box (`crops_of(r, ...)["shopify"]`) matches the stored `box`. Otherwise describe that crop by itself: one bare-wall call on `preview_plate.jpg` cropped to the render's box (cached by `(mockup_id, box)` hash) on the `ai` queue, stored on `Render.params_json["shopify_alt_tail"]` with its box. Two cases:
    - **Dragged by hand (<3% of renders):** enqueue it when ops drags the crop (`api/products.py` `adjust()`).
    - **Older default crops:** a product keeps the default crop it was rendered with, and the room's can change later. Room 202's did once its dog was found, so 2 of the 19 local products would get "with a dog" on a picture that cuts the dog out (the 1 wrong text in the test). Enqueue it with the product's background text, or at Save if it's missing.

#### 1.3 Write listing text in the background right after rooms are picked
- **Why:** Once alt texts are decoupled from the chosen rooms (§1.2), listing text can run immediately after `select_product` while the 16 s previews render and throughout review. Starting later (e.g. on first approval) would often leave Save waiting given kie.ai's 43–175 s response times. Even so, "Approve all → Save" straight away will often wait for the text: up to ~70 s in the test.
- **Dedicated `ai` RQ worker (`docker-compose.yml`, `api/queue.py`, `worker/jobs.py`, `api/alerts.py`):**
  - Run background AI text and custom-crop-tail jobs on a separate `ai` RQ queue (~50 MB idle, ~120 MB per running job as app imports load OpenCV — fine on the 8 GB VM).
  - This is **required, not just an optimisation**: on a 1-worker setup (such as the Mac), Save running on `default` would deadlock waiting for a text job queued on `default` that cannot start until Save finishes.
  - **Alerts (`api/alerts.py:30`):** Add `"ai"` (and `"export"` in Step 2) to `QUEUES = ("default", "prepare", "ai", "export")` so failures on the new queues show under the bell.
- **Duplicate title prevention across concurrent unsaved products:**
  - Because text is written before Save, two designs uploaded close together aren't in Shopify yet when their texts are generated.
  - Include titles, SEO titles and meta descriptions from the app's own **unsaved** products (`Product.shopify_json["text"]` where no Shopify draft exists yet) in `taken` during background generation, **and** re-check uniqueness against the shop (and other drafts) at Save time (running a retry/fix if a collision occurred in the meantime).
- **Local-only storage + bug preventions (`api/products.py`, `api/shopify_draft.py`):**
  - Store pre-generated text in `Product.shopify_json["text"]` **without** setting `"store"`, so nothing touches Shopify before Save and pre-Shopify products are unaffected (Non-negotiable 3).
  - **Merge, don't overwrite at `api/products.py:1185`:** Replace `p.shopify_json = {"store": shop.store}` with `p.shopify_json = {**(p.shopify_json or {}), "store": shop.store}` so first Save never wipes pre-generated text.
  - **Never wait forever on Save:** Enqueue with a deterministic `job_id` (e.g. `shopify-text-{product_id}`). When Save reaches `Step.run()`:
    - If the job is currently **`started`**, wait for it (bounded by its job timeout) and reload `p.shopify_json` from Postgres.
    - If the job is **`queued`** (never started — e.g. the `ai` worker is down), cancel/delete the queued job so it won't run twice, and write the text inline in Save.
    - If the job **`failed`** or doesn't exist, write the text inline in Save.
  - **Trade-off:** A design uploaded and never saved still costs **0.5–1.5¢** for its background text.

---

### Step 2: Pre-export on approval, 4× Drive uploads, and faster WebP

Cuts Save from ~1 min 30 s+ of local/Drive work to **~15 s** when files are pre-made (or **~50 s** on "Approve all → Save", before any wait for the text).

#### 2.1 Faster WebP encoding (`engine/exports.py`)
- Change `encode_webp()` from `method=6` to `method=4` (Pillow default).
- Timed twice locally (32 files, then 24 in the test): **1.8–1.9× faster**, **~5% larger**, no loss of quality, largest Etsy WebP **907 KB** (all under 1 MB). That cuts the estimated live export time from 45 s to **~35 s**.

#### 2.2 Pre-export files on approval — both single approve and Approve all (`api/products.py`, `api/queue.py`, `worker/jobs.py`, `docker-compose.yml`, `api/alerts.py`)
- Queue local export (`export_render(render_id, version)`) on a lower-priority `export` queue (`rq worker-pool ... default export prepare`, and add `"export"` to `QUEUES` in `api/alerts.py:30`) so pre-exports never delay previews or Swap tries.
- Hook **both** `decide(..., "approved")` **and** `approve_all()` in `api/products.py` so clicking "Approve all" queues exports too.
- In `save_product`, when checking whether an export can be skipped (`done.get("name") == name and done.get("version") == version and done.get("box") == crops[platform]`), also check `(out / folder / name).is_file()`.
- **Full race protection (both DB record and file on disk):**
  - Moving a crop in `api/products.py:820-838` updates `r.params_json["crops"]` **without** bumping `r.version`. Without locking both record and file, a late `export_render` could finish after a crop move or after Save started, overwriting the file on disk with an old crop or overwriting `drive_file_id` with `None`.
  - Fix: `export_render` renders to a temporary file (`.tmp-...`), then opens a transaction that **locks the `Product` row** (`SELECT ... FOR UPDATE`), and **inside that lock**:
    1. Re-checks `p.status != "saving"`, `r.version == version`, `r.decision == "approved"`, `r.exports_json.get(platform, {}).get("drive_file_id")` is unset, **and** that the rendered crop `box` still matches `crops_of(r, ...)[platform]`.
    2. If anything changed, deletes the temp file and returns without touching disk or DB.
    3. Otherwise atomically moves the temp file into place (`os.replace(tmp, path)`) **inside the same lock**, updates `r.exports_json[platform]`, and commits.
  - `start_save` sets `p.status = "saving"` under the same `Product` row lock, so once Save starts no in-flight pre-export can modify any export file or `exports_json`.

#### 2.3 Parallel Drive uploads — 4 at a time (`api/drive_write.py`, `api/products.py`)
- Add a `threading.Lock` around OAuth token refresh in `DriveWriter.access_token()` and set `httpx.Limits(max_connections=8)`.
- **Keep the atomic QA gate before Drive (do NOT upload while still exporting):** Run all exports and design fidelity checks first so a failure on image 7 never leaves images 1–6 locked in Drive. Once all exports pass, create the Drive folders and upload files **4 at a time** (`ThreadPoolExecutor(4)`), committing each `drive_file_id` on the main thread as uploads finish.
- Expected Drive upload time: **47 s → ~15 s**.

---

### Step 3 (optional): Faster Shopify calls — only if Save still feels slow

After Steps 1–2, Save takes ~45 s (files pre-made) or ~80–150 s ("Approve all → Save"), of which ~29 s is Shopify. Only build this if that still feels slow:
- Batch `stagedUploadsCreate` (1 call instead of 12) and run HTTP uploads to staged GCS targets 4–6 at a time in parallel, keeping the existing safe per-image `productUpdate(media: [...])` + `pending_media` attach logic.
- Merge duplicate draft reads (`DRAFT_TEXT`, `DRAFT_METAFIELDS`, `DRAFT_COLLECTIONS`, `STOCK_LEVELS` with variant IDs) and fold `collectionsToLeave` into `set_text`'s `productUpdate`.
- Add a token-refresh lock in `Shopify.token()` (`api/shopify.py`).
- Expected Shopify step time: **~29 s → ~15–18 s** (bringing Save to **~30–35 s** with pre-made files, or **~65–135 s** on "Approve all → Save").

---

## 3. What we deliberately left out

| Idea | Why left out |
|---|---|
| **Lowering AI timeout to 75 s** | 8 of 14 logged kie.ai answers took 75–175 s; 75 s would abort good calls. Keep 180 s. |
| **`"low"` thinking for room picking** | It would cut that cost by about 40% (0.5¢ a product), but it changed 1 or 2 of the 9 rooms picked for each of the 2 murals tested. |
| **Uploading to Drive while still exporting** | Would leave earlier images permanently in Drive if a later image failed the design fidelity check. |
| **Caching shop lists in Redis** | Reading shop lists takes <2 s; not worth the extra state and invalidation logic. |
| **Custom field-scoped retry system** | 0 of 6 logged texts needed a retry. |
| **Skipping pattern-repeat check on export** | Measured at 0.01 s out of 12 s; not worth complicating `qa.py`. |
| **Overlapping staged uploads with `productDuplicate`** | `productDuplicate` takes <3 s; not worth the complexity. |
| **Batching `productUpdate(media: [...])`** | Makes partial-failure deduplication harder than per-image `pending_media`. |
| **Library UI field for editing room crop tails** | Wait until we've inspected the generated room descriptions first; add only if edits are actually needed. |
| **Switching chat/vision to direct Google Gemini API** | kie.ai is ~60% cheaper (~2.5× less than Google direct) for the same tier. Revisit only if kie.ai reliability becomes unacceptable. |

---

## 4. Verification checklist before shipping

### Step 1
- [x] Backfill bare-wall Shopify crop descriptions across all currently approved rooms and inspect the generated tails (19 Dec 2026, this Mac's 23; the live app does its own as it starts, [report](shopify-improvements-step-1.md)).
- [x] `"low"` thinking, bare-wall crop tails and code-joined alt texts tried on 11 designs before building (19 Dec 2026); owner approved `"low"`.
- [x] Run the finished code on **3 real products** locally, at least one a pattern (19 Dec 2026; owner's OK 20 Dec 2026); owner signs off on the listing copy and every joined room alt text before deploy.
- [x] Unit tests covering:
  - existing AI cache keys unchanged when `reasoning_effort` is `None`,
  - `p.shopify_json` merge at `api/products.py:1185` preserves pre-generated text,
  - duplicate title check includes unsaved local products and re-checks at Save,
  - Save waits for a `started` text job, cancels & runs inline if `queued` (worker down) or `failed`,
  - adding a room to an existing draft without `alt_names` (like LW555) falls back cleanly to `CopyWriter.alts()`,
  - a render whose Shopify box differs from the room's stored one (older default or dragged) gets its own description, never the stored tail,
  - a pattern's `alt_names` never say "mural", and the new "finish" phrases are refused,
  - `"ai"` queue failures surface in `api/alerts.py`.

### Step 2
- [ ] Unit tests covering:
  - both `decide(..., "approved")` and `approve_all()` enqueue pre-exports,
  - late `export_render` cannot overwrite either `Render.exports_json[platform]` or the file on disk after a crop move, version bump, or `p.status == "saving"`,
  - failed fidelity check on a later image leaves 0 files uploaded to Drive,
  - 4× concurrent Drive uploads refresh OAuth token safely under lock and record every `drive_file_id`,
  - `"export"` queue failures surface in `api/alerts.py`.
- [ ] Time a real Save on the dev store (both gradual approval and "Approve all → Save") and check Etsy WebP sizes stay under 1 MB.
