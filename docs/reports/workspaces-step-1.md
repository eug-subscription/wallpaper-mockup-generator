# Workspaces, step 1: workspaces underneath (27 Dec 2026)

## Result
**Built and tested, not live.** It's on the branch `workspaces-step-1`, not pushed. The plan wants it rehearsed on a copy of the live database first, and for that I need a backup from you (below). Plan: [WORKSPACES_PLAN.md](../WORKSPACES_PLAN.md).

- **Every record belongs to a workspace.** Funky is workspace 1, with today's numbers, so every link keeps working.
- **A workspace can't reach another's records.** The database layer hides them from every read, change and delete, whatever the code forgets to say. Lookups by number name the workspace as well.
- **The browser only sees a shop's own numbers,** counted from 1. That includes file names, error messages, and what the picking model is told (its reasons are shown).
- **Jobs run inside one workspace:** its library folder, its saved AI answers, its Drive, its Shopify store. Save used to take the newest connection in the app.
- **One shop's failure is told to that shop,** by its own numbers.

You'll see one difference: Settings › System lists a "Workspaces" folder.

## Numbers
| Check | Result |
|---|---|
| All Python tests, on SQLite | 524 of 524 (411 before) |
| Those that use a database, on Postgres 18 | 258 of 258 |
| API routes tested with two workspaces | 48 of 48 |
| Background jobs tested with two workspaces | 11 of 11 |
| The same tests with the database filter switched off | 26 of the 74 tried fail, so they do notice |
| Rehearsal script on a made-up database | passed: 13 pages answer the same before and after, and the way back restores every record |

- A new route or job without a two-workspace test fails the suite.
- AI spend: none. Nothing reached Drive, Shopify, kie.ai or fal.ai.
- Type check and lint are clean.
- **Tried for real on this Mac, with made-up shops:** the web app, API, queue and worker together. Each shop's "slot 2" rendered as its own, and a failed job showed under the right shop's bell only.
- **The container's own start** on a data folder as the live one is laid out: healthy in 7 s, 2,001 saved answers brought over without using more disk.

## What I need from you
**A backup of the live database.** Elestio dashboard → `mockup-generator-db` → **Backups** → **Manual local backups** → **Back up now**, then **Download**. Leave the file in Downloads and tell me its name.

I restore it on this Mac in a throwaway database, run the migration, compare every record and page with today's version, run the way back, and compare again. Then I delete it.

## Going live, once the rehearsal passes
1. You press **Back up now** once more.
2. With your OK, I push when nothing is preparing, rendering or saving. The gate runs, and Elestio deploys.
3. I check the live app: links, library, products, costs, a sync.

**The way back:** the downgrade on the live database first, then the last good version as a new commit. Jobs still queued by the new version would fail in the old one, so the queue should be empty then too.

## Risks
- **`ADMIN_EMAILS` must be on the pipeline.** The API now reads it and refuses any other address. You ticked this off on 27 Dec 2026. If it were missing, every page would fail with "ADMIN_EMAILS is not set".
- **A page left open during the deploy** keeps working: old image addresses are still served, as Funky's.
- **The gate takes more GitHub Actions time,** as the database tests now run twice. I'd expect about 10 more minutes a push, of the 2,000 free a month.

## Where it differs from the plan
Listed under step 1 in the [plan](../WORKSPACES_PLAN.md). The two that matter:
- **Funky's saved AI answers are linked, not copied:** one file under two names, so it takes no time or disk. The originals stay, as planned.
- **The daily clean-up starts one job per workspace,** so a product that can't be cleared is its own shop's error.

On this Mac, `ADMIN_EMAILS` in `.env` now has your address, as the plan says: the local app refuses every call without one.

## Found on the way, not changed
**Two images asked for at once can fail** when a product's small preview is missing: both write the same temporary file. The live version has this too. It hardly shows, as picking the rooms makes that preview first. A one-line fix, if you want it.

## Next: step 2, about 2 days
Sign-in for members, the first part of `/admin`, Settings per workspace, and Funky's names out of the code. I'll wait for your go-ahead.
