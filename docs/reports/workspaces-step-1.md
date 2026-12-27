# Workspaces, step 1: workspaces underneath (27 Dec 2026)

## Result
**Live since 27 Dec 2026, 20:06 (0155cf2).** The app was down for under a minute. You checked it signed in the same evening: the right version, 133 approved rooms, and "Drive checked just now: no changes". Plan: [WORKSPACES_PLAN.md](../WORKSPACES_PLAN.md).

- **Every record belongs to a workspace.** Funky is workspace 1, with today's numbers, so every link keeps working.
- **A workspace can't reach another's records.** The database layer hides them from every read, change and delete, whatever the code forgets to say. Lookups by number name the workspace as well.
- **The browser only sees a shop's own numbers,** counted from 1. That includes file names, error messages, and what the picking model is told (its reasons are shown).
- **Jobs run inside one workspace:** its library folder, its saved AI answers, its Drive, its Shopify store. Save used to take the newest connection in the app.
- **One shop's failure is told to that shop,** by its own numbers.

You'll see one difference: Settings › System lists a "Workspaces" folder.

## Numbers
| Check | Result |
|---|---|
| All Python tests, on SQLite | 536 of 536 (411 before) |
| Those that use a database, on Postgres 18 | 260 of 260 |
| API routes tested with two workspaces | 48 of 48 |
| Background jobs tested with two workspaces | 11 of 11 |
| The same tests with the database filter switched off | 26 of the 74 tried fail, so they do notice |
| Rehearsal on the live backup of 27 Dec 2026, 19:38 | passed (below) |

- A new route or job without a two-workspace test fails the suite.
- AI spend: none. Nothing reached Drive, Shopify, kie.ai or fal.ai.
- Type check and lint are clean.
- **Tried for real on this Mac, with made-up shops:** the web app, API, queue and worker together. Each shop's "slot 2" rendered as its own, and a failed job showed under the right shop's bell only.
- **The container's own start** on a data folder as the live one is laid out: healthy in 7 s, 2,001 saved answers brought over without using more disk.

## The rehearsal on your live database
Your backup was restored in a throwaway database on this Mac, and both versions of the app were asked for the same pages.

| Check | Result |
|---|---|
| The migration | 0.6 s |
| Records: 282 mockups, 88 products, 880 slots, 3,681 AI calls, 666 history lines, 64 errors | all as they were, under the same numbers |
| 1,258 pages' data, before and after | the same, but for the new image tag and the numbers of the 4 errors no shop caused |
| The way back | every record and column as before, and the old version answers the same |
| The migration once more | the same result |

It covers the database, not the files on the server. The files' step ran in the container on made-up files only. The backup has been deleted.

[A second review](workspaces-step-1-review-round2-2026-12-27.md) of the fixes found nothing more.

## Going live (done)
`MOCKUPS_FOLDER_ID` checked, a fresh backup at 19:46, pushed at 19:47. GitHub's gate passed at 20:04, its first run with the Postgres tests: about 17 minutes. Elestio switched at 20:06.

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

## The review (27 Dec 2026)
[The review](workspaces-step-1-review-2026-12-27.md) was checked point by point, each one reproduced first. No leak that can be reached today was found in it or while checking it. Fixed on the branch, each with a test that fails on the code before:

| Point | What was wrong | Now |
|---|---|---|
| R1 | The Swap preview job, given another shop's room, would have drawn it. The API never queues that (it refuses the room), so it couldn't happen through the app | The job checks the room is its own workspace's |
| R2 | The rehearsal called a good migration bad when a product wasn't saved yet, and stopped at a mockup being prepared. It didn't compare Settings › Shopify | Passes on a made-up database with all three |
| R3 | An error naming a folder kept its internal number | "a folder", or "a preview" |
| R4 | `session(True)` was taken for workspace 1. Only on SQLite: Postgres refuses it, and nothing calls it so | Refused |
| R5 | A member whose address was stored with capitals would have been refused | Capitals don't matter |
| R6 | The settings table's key came out as `settings_pkey1`. Harmless | Keeps its name |
| R7 | A saved answer that failed halfway through copying left a part file; an old path in RENDER_ENGINE.md | Removed; corrected |
| Older bug, live too | Two requests for the same missing small image could fail. In the library's thumbnails as well: 17 of 80 in a stress run | Each writes its own temporary file |

**Left as it is:** `audit_log`, `ai_calls` and `users` have no index by workspace. At today's size it makes no difference, as the review says.

## For step 2 (in a new chat, owner, 27 Dec 2026)
Sign-in for members, the first part of `/admin`, Settings per workspace, and Funky's names out of the code. What step 1 left for it:
- **Who's asking:** `api/workspaces.py` `caller` puts every `ADMIN_EMAILS` address in Funky's workspace, and already finds a member's own from `users`. The web app still lets in only `ADMIN_EMAILS` (`web/auth.ts`, `web/proxy.ts`).
- **A job without a workspace counts as Funky's** (`worker/jobs.py` `of_workspace`). That was for jobs queued before step 1: none are left once step 2 goes live, so it can be refused then.
- **Funky's measuring-guide templates are still changed in the code** (`engine/guide/`), and copied over its workspace's at each start until `/admin` takes them (step 3).
- **Funky's original files stay** (`/data/cache`, `/data/review_designs`) until step 2 is live. They can then go, with the start-up step that brings them (`bring_funkys_files`). Check first on the server that the saved answers in `workspaces/1/cache` are there: that they were linked rather than copied hasn't been looked at on the live server.
- **The bell shows a platform admin the errors no shop caused,** with negative numbers, until `/admin` has them (step 3).
- **The rehearsal script** (`scripts/rehearse_migration.py`) takes Elestio's backups as they are. It's written for migration 0009: change `BASE` and its checks for another.
