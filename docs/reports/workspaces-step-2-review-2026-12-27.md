# Code review: Workspaces, step 2 (`WORKSPACES_PLAN.md`) at `54c096d`, 27 Dec 2026

Review of Step 2 (`4d181fd..54c096d` on branch `workspaces-step-2`) against [WORKSPACES_PLAN.md](../WORKSPACES_PLAN.md), the step 2 report ([workspaces-step-2.md](workspaces-step-2.md)), and [CLAUDE.md](../../CLAUDE.md).

## Verification run at `54c096d`

- `.venv/bin/pytest tests/test_workspaces.py tests/test_workspace_settings.py tests/test_web_pages.py tests/test_migration.py`: **218 passed**
- `.venv/bin/ruff check .` and `.venv/bin/ruff format --check .`: **clean** (149 files)

## Outcome (27 Dec 2026)

Every point was checked against the code, and all six are fixed. Where the fix or the finding differs:

- **R1:** the old behaviour was the one [SHOPIFY_PLAN.md](../SHOPIFY_PLAN.md) described ("the model's stay"), from before step 2. Its line is changed too.
- **R2:** Swap also says why when its rooms can't be loaded for any other reason.
- **R3:** the bell's own look every minute still leaves the page alone; only opening it goes to the sign-in page.
- **R5.1:** a tag chosen in both lists is hidden from the second, not removed, so unticking it in the first brings it back. Save already kept it in the first alone.
- **R6:** the repeated alert was real. The `TypeError` stopped nothing: `watch` catches and logs it for each job. A failure without a workspace now counts as told if it was told as Funky's, so step 2 needn't wait 24 hours. The fallback to Funky isn't back, as it would put a job that lost its workspace under Funky's bell.

---

## Verified issues

### R1 · Missing Shopify metaobject entries keep the model product's metafield instead of leaving it out
**Where:** [api/shopify_draft.py:742-746](../../api/shopify_draft.py#L742-L746)

```python
for name, spec in ON_EVERY_PRODUCT.items():
    labels = getattr(self.claims, name)
    ids = refs(labels, lists[name])
    if ids or not labels:  # with none of those set in the shop, the copy keeps the model's
        value(spec, ids)
```

If a shop configures `methods`, `materials`, or `sustainability` in Settings › On every Shopify draft, and none of the configured labels match entries currently in Shopify (`ids == ""`), `if ids or not labels:` evaluates to `False`. `value(spec, "")` is skipped, so the copied draft silently keeps the model product's metafields (e.g. a sustainability or material claim the shop did not make). This contradicts both [claims-section.tsx:227](../../web/app/settings/claims-section.tsx#L227) ("one that's set but not in the store (any more) is kept, and marked: drafts leave it out") and Step 2's requirement that a shop's drafts never carry unclaimed model values.

**Fix:** Call `value(spec, refs(getattr(self.claims, name), lists[name]))` unconditionally, matching `COLOUR` and `THEME` on lines 740–741.

---

### R2 · Swap's `slotChoices` discards `stale` and `to` refusals
**Where:** [web/app/products/actions.ts:20-24](../../web/app/products/actions.ts#L20-L24), [web/app/products/[id]/viewer.tsx:223-255](../../web/app/products/%5Bid%5D/viewer.tsx#L223-L255)

`slotChoices()` calls `act<SlotChoices>(path, { method: "GET", tab, refreshes: false })` and reduces any failure to `null` (`return r.ok ? r.data : null`). `viewer.tsx` invokes `slotChoices()` without `settle()`.

- If a removed member (or a member of a paused workspace) clicks **Swap** or **Show all**, `GET /renders/{number}/choices` returns `403` (`X-Refused: no-access` / `paused`), `slotChoices` returns `null`, and the user is not sent to `/signin` — Swap silently shows only "Current" with no error.
- If a platform admin clicks **Swap** or **Show all** in a stale tab, `409` (`X-Refused: other-open`) is dropped and `markStale()` is never called — no reload banner appears.

**Fix:** Return `act<SlotChoices>(...)` from `slotChoices()` and pass it through `settle()` in `viewer.tsx`.

---

### R3 · Direct client `fetch` routes drop `/signin` redirects when a member is removed or paused
**Where:**
- [web/app/api/products/route.ts:30-39](../../web/app/api/products/route.ts#L30-L39) + [web/app/products/new/new-product-form.tsx:131-135](../../web/app/products/new/new-product-form.tsx#L131-L135)
- [web/app/api/review-designs/route.ts:17-18](../../web/app/api/review-designs/route.ts#L17-L18) + [web/app/settings/review-designs-section.tsx:18-24](../../web/app/settings/review-designs-section.tsx#L18-L24)
- [web/app/api/alerts/route.ts:7-11](../../web/app/api/alerts/route.ts#L7-L11) + [web/app/alerts-bell.tsx:15-23](../../web/app/alerts-bell.tsx#L15-L23)

Server Actions (`act` + `settle`) redirect removed/paused members via `to: wayOut(refusalOf(res))`, but these three client `fetch` paths omit `wayOut`:

- Submitting **New product** or adding a **Review design** after removal/pause stays on the page with raw `"this account has no access"` / `"this workspace is paused"` instead of landing on `/signin?error=removed` or `/signin?error=paused`. (In `web/app/api/products/route.ts:30`, `apiRaw` also lacks a `.catch()` for unreachable API errors, unlike `review-designs/route.ts:14`.)
- Clicking the **Errors bell** after removal/pause opens the drawer with `"Couldn't load errors"` instead of redirecting to `/signin`.

**Fix:** Return `to: wayOut(refusalOf(res)) ?? undefined` from `/api/products`, `/api/review-designs`, and `/api/alerts`, and navigate on `to` in the callers (forwarding `to` into `settle()` in `review-designs-section.tsx`, and redirecting on user-initiated `openChange` in `alerts-bell.tsx`).

---

### R4 · Early return in `/library/[id]/fix` bypasses `<InWorkspace>`
**Where:** [web/app/library/[id]/fix/page.tsx:23-30](../../web/app/library/%5Bid%5D/fix/page.tsx#L23-L30)

```tsx
if (!m.files.includes("preview_plate.jpg") || !m.files.includes("preview_mask.png")) {
  return <p className="m-12 text-muted">This mockup has no template to fix yet. Prepare it first.</p>;
}
```

This early return sits outside `<InWorkspace>` (missed by `tests/test_web_pages.py` because `<InWorkspace` appears in the second return). Navigating client-side from a stale tab to `/library/<id>/fix` where the newly open workspace's mockup `<id>` has no template yet renders that state without triggering `InTab` / `markStale()`.

**Fix:** Wrap both branches in `<InWorkspace>`.

---

### R5 · Two UI/validation bugs in Settings › On every Shopify draft
**Where:** [web/app/settings/claims-section.tsx:150-171](../../web/app/settings/claims-section.tsx#L150-L171), [L239-L265](../../web/app/settings/claims-section.tsx#L239-L265); [api/shopify_claims.py:85-88](../../api/shopify_claims.py#L85-L88)

1. **False "Not in the store" badge on overlapping tags:** `tags_not_kids` passes `store.tags.filter((t) => !v.tags.includes(t))` as `options` to `Choose`, which badges every item in `value` absent from `options` as `"Not in the store"`. If a tag is already in `tags_not_kids` (such as Funky's `"Office"`) and the user also selects it in `tags`, it stays in `v.tags_not_kids` and is falsely badged `"Not in the store"`. **Fix:** Strip newly selected `tags` from `v.tags_not_kids` when `tags` changes.
2. **49-character `meta_ending` without trailing `.` or `!` passes the UI counter and fails API validation:** `api/shopify_claims.py:86-88` appends `"."` before checking `len(ending) > 49`, while `claims-section.tsx` sets `maxLength={49}` and shows `49 of 49 characters`, causing Save to fail with `"can have 49 characters, this has 50"`. **Fix:** Account for the auto-added full stop in the UI counter/limit (or enforce it consistently).

---

### R6 · Deploying within 24 hours of Step 1 misattributes pre-Step-1 failed jobs in Redis
**Where:** [api/alerts.py:37](../../api/alerts.py#L37), [L168-L170](../../api/alerts.py#L168-L170), [worker/jobs.py:139-145](../../worker/jobs.py#L139-L145)

`alerts.failed_jobs()` scans Redis's `FailedJobRegistry` for the last 24 hours (`JOBS_SINCE`), and Step 2 removes the `FUNKY` fallback from `workspace_of_job()` (`(kwargs or {}).get("workspace")` returns `None`). Step 1 went live at 20:06 on 27 Dec 2026; if Step 2 deploys within 24 hours of that and Redis still holds any failed job from before Step 1 (no `workspace` kwarg):

- `told` contains `(1, key)` (recorded under Step 1), not `(None, key)`, so `watch` re-records it as a duplicate server alert (`workspace_id=None`).
- If it was a `NO_CALLBACK` (killed) job, `watch` passes `ws=None` to `ON_FAILURE[name]` → `session(None)` → `TypeError`.

**Fix:** Guard `ws is not None` before appending to `uncalled`, and either deploy after 24 hours from Step 1's rollout or keep the `FUNKY` fallback in `workspace_of_job()` for this release.
