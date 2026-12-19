# Plan review: Shopify drafts (`SHOPIFY_PLAN.md`) at 3e5e3ee, 19 Dec 2026

Review of [SHOPIFY_PLAN.md](../SHOPIFY_PLAN.md) against the codebase at `3e5e3ee`, the other plans ([WORKSPACES_PLAN.md](../WORKSPACES_PLAN.md), [ERANK_PLAN.md](../ERANK_PLAN.md)), and Shopify's current GraphQL Admin API / Dev Dashboard behaviour.

Overall the plan is current and well-scoped—the 1 Jan 2026 Dev Dashboard / client-credentials auth change, 24-hour tokens, single-org custom app model, and `APP_ENCRYPTION_KEY` reuse are all accurate. Cross-checking against the code and Shopify's API turned up four must-fix design/API gaps, a practical localhost testing trap, and several smaller edge cases.

## Most important, in priority order

1. **S1 · Must fix (high) · "Save again" after a Shopify failure is blocked by `start_save`, `save_product`, and `review-view.tsx`**
2. **S2 · Must fix (high) · `productDuplicate` does not copy manual collections (and needs careful retry state)**
3. **S3 · Must fix (medium) · Adding images on a later Save appends to the end—slot order requires `productReorderMedia`; `productCreateMedia` is deprecated**
4. **S4 · Must fix (medium) · Scope/format checks before part 1: `inventoryItem.sku` (`write_inventory`) and `image/webp` staged uploads**
5. **S5 · Should fix (medium) · Step 3 localhost test contradicts "no Save on localhost (local Drive is real)"**

---

## 1. Must fix before building

**S1 · "Save again" after a Shopify failure is blocked today** · [SHOPIFY_PLAN.md:39](../SHOPIFY_PLAN.md#L39), [api/products.py:1011-1013](../../api/products.py#L1011-L1013), [api/products.py:1094](../../api/products.py#L1094), [review-view.tsx:66-70](../../web/app/products/[id]/review-view.tsx#L66-L70), [review-view.tsx:220-230](../../web/app/products/[id]/review-view.tsx#L220-L230)
- **Problem:** When Drive succeeds and the Shopify step fails (or AI copy fails), every approved render already has both Drive IDs (`to_save(r)` is `False`). Today:
  - `start_save` checks `if not todo:` and refuses with 409 `"approve another image first"`.
  - `save_product` returns `"failed"` if `work` (renders needing Drive upload) is empty.
  - `review-view.tsx` disables Save when `toSave === 0`—and hides the Save button altogether once `status === "saved"` and `toApprove === 0`.
  - Also, `save_product` skips re-exporting renders that already have `drive_file_id` (`api/products.py:1117`), so a Shopify retry must read from `exports/<id>/Shopify/` (and re-export if a local file is missing while not cleared).
- **Fix:** Treat pending Shopify work (connected store + draft not created or missing approved Shopify images/guide, while not live/archived) as its own "to save" condition across `start_save`, `save_product`, `product_view`, and `review-view.tsx`. Keep the product's status/banner clear that Drive succeeded and Shopify needs retrying, and don't double-count `images_saved` in `AuditLog` (`api/costs.py:237`) when a retry uploads 0 Drive files.

**S2 · `productDuplicate` does not copy manual collections, and partial failure after duplication leaves model data** · [SHOPIFY_PLAN.md:27](../SHOPIFY_PLAN.md#L27), [L34](../SHOPIFY_PLAN.md#L34), [L95](../SHOPIFY_PLAN.md#L95)
- **Shopify API behaviour:**
  - `productDuplicate` **does not copy manual (custom) collection memberships**. Automated collections pick up the draft via rules (tags/type/vendor), but any manual collections on the model product must be queried (`collections` where `ruleSet` is null) and added explicitly via `collectionAddProducts` / `collectionAddProductsV2` (uses `write_products`).
  - `productDuplicate` skips metafields with unique-values enabled, and while it copies `inventoryItem.tracked`, stock quantities at locations are not copied (starts at 0 if tracked—check in Step 0 whether Funky tracks inventory on made-to-order wallpaper).
  - `productDuplicate` defaults to `synchronous: true`, which Shopify warns can time out on products with many variants across locations; use `synchronous: false` + poll `productDuplicateOperation` if the model products have many variants.
- **Retry trap:** Right after `productDuplicate` returns, the new draft still carries the **model product's** SKUs, description, tags, and SEO. If the worker crashes before updating them, checking only `shopify_product_id` on retry would skip updating the fields and leave the model's SKUs/copy on the draft.
- **Fix:** Record per-stage progress in `shopify_json` (e.g. `product_id`, `meta_updated`, `collections_added`, `published`, `media_by_slot`, `copy`), so a retry finishes every incomplete stage idempotently.

**S3 · Later-Save image ordering needs `productReorderMedia`; avoid deprecated `productCreateMedia`** · [SHOPIFY_PLAN.md:22](../SHOPIFY_PLAN.md#L22), [L35](../SHOPIFY_PLAN.md#L35), [L40](../SHOPIFY_PLAN.md#L40)
- **Problem:** If Save #1 uploads slots 1, 3, 5, and `11-how-to-measure`, and a later Save approves slot 2, attaching new media appends slot 2 at the end (after slot 5 and after `11-how-to-measure`), not in slot order.
- **API deprecation:** `productCreateMedia` is deprecated in Shopify's GraphQL Admin API; use `productUpdate(media: ...)` (or `productSet`) to attach staged media.
- **Fix:** Store each uploaded image's Shopify `MediaImage` ID by slot in `shopify_json` and call `productReorderMedia` after attaching new images to keep slot order with `11-how-to-measure` last—or explicitly note that later-saved images are appended if you don't want to disturb manual reordering in Shopify.

**S4 · Verify `write_inventory` for variant SKUs and `image/webp` for `stagedUploadsCreate` early** · [SHOPIFY_PLAN.md:26](../SHOPIFY_PLAN.md#L26), [L53](../SHOPIFY_PLAN.md#L53), [L61](../SHOPIFY_PLAN.md#L61), [api/models.py:22](../../api/models.py#L22)
- **Variant SKUs:** In modern Shopify GraphQL Admin API versions, updating variant SKUs via `productVariantsBulkUpdate` writes `inventoryItem.sku`, which can require `write_inventory` (and `read_inventory`) depending on API version and fields touched. Verify on the dev store in Step 1—or include `write_inventory` if needed—so you know before rolling out the live app version.
- **WebP uploads:** The app exports `webp` by default (`api/models.py:22`). `stagedUploadsCreate` can be picky about `image/webp` with `resource: "IMAGE"` vs `resource: "FILE"`; test WebP specifically on the dev store in Step 1 (and note whether JPG fallback or `resource: "FILE"` is needed).

---

## 2. Should fix & edge cases

**S5 · Step 3 localhost testing vs real local Drive** · [SHOPIFY_PLAN.md:8](../SHOPIFY_PLAN.md#L8), [L52](../SHOPIFY_PLAN.md#L52), [L108](../SHOPIFY_PLAN.md#L108)
- Line 52 notes *"Save isn't pressed on localhost (local Drive is real)"*, yet Step 3 (L108) says *"The Mac app against the dev store: three products saved, the drafts checked in Shopify."*
- Because Save always runs Drive first, pressing Save locally in Step 3 will upload three test products into real Funky Drive unless local Drive is temporarily pointed at a throwaway test folder (or Step 3 tests the Shopify step via a dedicated script/flag without touching Drive). Call this out explicitly in Step 3.

**S6 · Products without measuring guides** · [SHOPIFY_PLAN.md:22](../SHOPIFY_PLAN.md#L22), [WORKSPACES_PLAN.md:113](../WORKSPACES_PLAN.md#L113), [api/products.py:287-290](../../api/products.py#L287-L290)
- New workspaces start with no measuring-guide templates (`has_guides(p)` is `False`), and older products saved before guides existed also have none. Ensure both the Shopify image upload and the AI alt-text prompt omit `11-how-to-measure` when `has_guides(p)` is `False`.

**S7 · Checklist part 1 & dev store setup** · [SHOPIFY_PLAN.md:59-64](../SHOPIFY_PLAN.md#L59-L64)
- Confirm the dev store is created inside the **same Dev Dashboard organisation** as Funky Designs (client credentials grant only works for stores in the same organisation as the app).
- A fresh dev store starts with no products, so Step 3 will need the two model products imported into it first (e.g. from the CSV exported in part 2).
- Verify on the dev store in Step 1 that `publishablePublish` on a `DRAFT` product pre-assigns the channels cleanly without errors on third-party channels (and note that `Publication.name` is deprecated on newer API versions in favour of `catalog { title }`).

**S8 · Cleared products & `AI_COPY_MODEL` plumbing** · [review-view.tsx:282-300](../../web/app/products/[id]/review-view.tsx#L282-L300), [api/costs.py:34](../../api/costs.py#L34), [engine/ai/\_\_init\_\_.py:12-25](../../engine/ai/__init__.py#L12-L25)
- Keep the **"Draft in Shopify"** link visible on 30-day cleared products alongside "Open in Drive" (and keep retries refused once cleared).
- Default `AI_COPY_MODEL` to empty (falling back to `AI_VISION_MODEL`) so deploys don't break if it isn't set yet, record its spend under `purpose="product"` (fits existing `PURPOSES` and `per_product` on Costs without UI changes), and show `AI_COPY_MODEL` in `api/about.py` (Settings / `/admin`).
- Verify both model product IDs exist and are readable in Settings › Shopify **Check** (and give a plain error on Save if a model product was deleted).

---

## 3. Outdated info check

- **Shopify Dev Dashboard & client credentials grant (L50):** Accurate and up to date—legacy store-admin custom apps were retired on 1 Jan 2026; Dev Dashboard apps use `POST /admin/oauth/access_token` with `grant_type=client_credentials` and 24-hour tokens for stores in the same organisation.
- **Cross-plan alignment:** Consistent with `WORKSPACES_PLAN.md` (which already records at L32 that Save, including Shopify draft copy, runs even when a workspace hits its spending cap—worth cross-referencing in `SHOPIFY_PLAN.md` as well) and `ERANK_PLAN.md`.
- **AI models & repo references:** `AI_PROVIDER`, `ask()`, `APP_ENCRYPTION_KEY`, `drive_json`, and the kie.ai Gemini 4 model list all match the current codebase.
