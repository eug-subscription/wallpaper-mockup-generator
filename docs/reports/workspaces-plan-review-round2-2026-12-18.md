# Plan review (round 2): Workspaces (`WORKSPACES_PLAN.md`) at c1d27bb, 18 Dec 2026

Second-round review of [WORKSPACES_PLAN.md](../WORKSPACES_PLAN.md) after round 1's findings ([workspaces-plan-review-2026-12-18.md](workspaces-plan-review-2026-12-18.md)) were folded in at `c1d27bb`. Almost everything from round 1 is cleanly resolved; this pass checks the new design choices and sequencing, finding three real bugs, one edge-case gap around Pause, and two small operational improvements.

## Summary

1. **R2-1 · Must fix · Step 2 vs Step 3 sequencing contradiction (`/admin` needed in Step 2, built in Step 3)**
2. **R2-2 · Must fix · Infinite redirect loop on `/signin` when a member is removed or paused**
3. **R2-3 · Must fix · Stale-tab image fetch can poison the browser's `immutable` cache for another workspace**
4. **R2-4 · Should fix · Paused workspace edge cases (admin access + already-queued prepare jobs)**
5. **R2-5 · Should fix · Operational/UX polish (quietly stopping queued batches at cap, Check warning for misplaced photos)**

---

## Findings

**R2-1 · Must fix · Step 2 vs Step 3 sequencing contradiction** · [WORKSPACES_PLAN.md:20-22](../WORKSPACES_PLAN.md#L20-L22), [L45](../WORKSPACES_PLAN.md#L45), [L152-171](../WORKSPACES_PLAN.md#L152-L171)
- **Problem:** *Owner's to-do* (L20–L22) and *Who signs in with what* (L45) tell the owner to open `/admin` **at Step 2** to add Funky's account to Funky's members before removing it from `ADMIN_EMAILS`. Step 2's top-bar switcher (L155) and "Done when" (*"a test workspace goes from empty, through Settings…"*, L166) also assume workspaces can be created and members added in Step 2. Yet `/admin` isn't built until **Step 3** (L170).
- **Fix:** Move the Workspaces & Members part of `/admin` into Step 2, leaving Costs, Errors, Server, Pause, and spending cap on `/admin` for Step 3—or move the `ADMIN_EMAILS` cutover to Step 3.

**R2-2 · Must fix · Infinite redirect loop on `/signin` for removed or paused members** · [WORKSPACES_PLAN.md:153](../WORKSPACES_PLAN.md#L153), [web/proxy.ts:38-39](../../web/proxy.ts#L38-L39)
- **Problem:** Checking membership at `signIn` and on every API call (without calling the API inside `web/proxy.ts`) avoids extra round-trips. However, `web/proxy.ts:38-39` currently redirects any user with an Auth.js session away from `/signin` back to `/`. If a member is removed or their workspace is paused while they still hold a valid 30-day Auth.js cookie, the flow loops: `API 401/403 → redirect /signin → proxy.ts sees session cookie → redirect / → API 401/403`.
- **Fix:** Do not auto-redirect away from `/signin` in `proxy.ts` based on the cookie alone. Let the `/signin` page check access with the API once (or honour a `?reason=revoked|paused` parameter and show a clear message with Sign out / Switch account).

**R2-3 · Must fix · Stale-tab image fetches can poison the workspace image cache** · [WORKSPACES_PLAN.md:65](../WORKSPACES_PLAN.md#L65), [L90](../WORKSPACES_PLAN.md#L90), [drive-section.tsx:146](../../web/app/settings/drive-section.tsx#L146), [api/products/route.ts](../../web/app/api/products/route.ts)
- **Problem:** Appending a random per-workspace tag (`?w=<tag>`) to image URLs prevents normal cache collisions, **but only if the server validates the tag**. If an admin opens Funky in tab 1 (`?w=tag1`), switches to Workspace 2 in tab 2, and tab 1 then lazy-loads a thumbnail or opens full-size (`/files/5/...&w=tag1`), an image route that ignores `w` will serve Workspace 2's image under Funky's URL with `Cache-Control: private, max-age=31536000, immutable`—poisoning Funky's cache entry in that browser for a year.
- **Fix:** Validate `w` against the resolved workspace's tag in the image proxy/API; if missing or mismatched, return `404` or `409` with `Cache-Control: no-store`.
- **Related:** Make sure the stale-tab workspace check (L90) also covers `POST /api/products` (New product upload) and `GET /api/drive/connect` (currently a plain `<a href>`, `drive-section.tsx:146`), not only Server Actions.

**R2-4 · Should fix · Paused workspace edge cases** · [WORKSPACES_PLAN.md:61](../WORKSPACES_PLAN.md#L61), [L89](../WORKSPACES_PLAN.md#L89)
- Line 61 says the API *"refuses an address with none, or whose workspace is paused."* Clarify that Pause blocks **members** (and background sync/prepare), while a platform admin can still open a paused workspace to inspect it.
- Check `paused` at the start of queued `prepare` (and `select_product`) jobs too—otherwise pausing a workspace mid-batch lets already-queued preparations keep running for hours.

**R2-5 · Should fix · Operational/UX polish** · [WORKSPACES_PLAN.md:83](../WORKSPACES_PLAN.md#L83), [L104](../WORKSPACES_PLAN.md#L104), [api/choose.py:77-83](../../api/choose.py#L77-L83)
- **Queued batch hitting the spending cap (or Pause):** When a queued `prepare` job hits the cap (or `paused`) as it starts, return cleanly without raising an RQ exception (updating the mockup state/error and recording one deduplicated alert)—otherwise 30 queued jobs landing in `FailedJobRegistry` create 30 failed-job alerts under the bell.
- **Library Check warning for misplaced photos:** `api/choose.py:77-83` only picks rooms inside `For murals/`, `For patterns/`, and `Universal/`. Having **Check** warn when photos sit outside those subfolders stops a new shop from paying to prepare rooms that can never be picked.
