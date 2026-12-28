# Workspaces, step 3: costs, errors and the rest of the admin page (28 Dec 2026)

## Result
**Live since 28 Dec 2026, 10:12** (`2e90109`). The gate took about 17 minutes and the deploy 3. Plan: [WORKSPACES_PLAN.md](../WORKSPACES_PLAN.md).

- **A workspace sees only its own spending and errors.** kie.ai's balance, disk space, the live version and the AI models are on `/admin` alone, left out by the API too, not only hidden.
- **`/admin` has four tabs:** Workspaces, Costs (every workspace side by side, and kie.ai's balance), Errors (everyone's in full, each with its workspace) and Server.
- **A monthly AI limit for each workspace.** Once it's used up, preparing rooms and picking them for new designs are refused, with the reason. Renders and Save go on.
- **Pause** keeps a workspace's members out and stops its work.
- **Whatever a limit or a pause stops goes back exactly as it was.** An approved room is still approved, and a batch of 30 makes one alert, not 30.
- **A render, a pick or a Save no longer waits for a library being prepared.** One of the server's two job slots is kept for them.
- **Measuring-guide templates are uploaded on `/admin`,** and checked first.

## What changes for Funky
- **Nothing is limited or paused** until you set it on `/admin`.
- **Settings has no System section,** and Costs no kie.ai balance. Both are on `/admin`.
- **The bell is in plain words,** without the technical details. Errors no shop caused, such as low disk space, no longer show there. A red dot on the workspace name at the top tells you, as platform admin, that there are new ones.
- **Preparing Funky's remaining photos takes about twice as long,** one at a time instead of two, as you chose on 25 Dec.
- **Funky's two measuring guides are the same.** They're no longer copied over from the code at each start, so one you upload stays.

## Numbers
| Check | Result |
|---|---|
| All Python tests, on SQLite | 716 of 716 (632 before step 3) |
| Those that use a database, on Postgres 18 | 431 of 431 |
| API routes with a two-workspace test | 75 of 75 |
| Type check, lint, production build | clean |

AI spend: none. Nothing reached your Drive, Shopify, kie.ai or fal.ai.

**Reviewed the same day** ([review](workspaces-step-3-review-2026-12-28.md)): four points, all fixed, each with a test. Checking them turned up a worse one: with a library folder no longer shared, the bell showed a link to Mozilla's docs. It now says the app can't read the folder. A [second round](workspaces-step-3-review-round2-2026-12-28.md) found nothing new.

**The plan's "done when", tried with the real queue and workers:**

| Done when | What happened |
|---|---|
| A render starts at once while a library is preparing | Another shop's full-size render took 0.9 s with three rooms being prepared. They ran one at a time |
| An approved room stopped by the limit is still approved | A batch of 8 photos and 1 approved room, with a limit set while the first was running: that one finished, 7 went back to Not prepared, and the room stayed approved. One alert |
| Each workspace sees only its own; `/admin` shows both | Walked in a real browser as you and as the other shop's member, 8 of their pages searched for anything of Funky's or the server's |
| Anyone else gets "not found" on `/admin` | All four pages |

The pause was tried the same way, and a phone with the dark theme. The worker was also run in the real server image: healthy, and when its short-job worker was killed, another took its place.

## Not tried
- **A real preparation.** Google, Shopify and the AI were stand-ins, and a room's preparation was a timed pause. The change to the real one is that its new files go in only once everything is done, and that's tested on the demo room.
- **No rehearsal on a live backup.** The database change is one empty column, tested there and back on Postgres.

## What I need from you
1. ~~Your OK to put it live~~: given, 28 Dec 2026.
2. ~~Is `WORKERS` still 2 on Elestio?~~ It is (you checked, 28 Dec 2026).
3. **Each workspace's monthly limit, or none,** set on `/admin`. Preparing a photo is about $0.15, so a 200-photo library is about $30.

## Going live
Make a backup on Elestio first (**Back up now**), as before. Then I push to `main`. The gate took about 18 minutes last time, and there are 84 more tests.

**The way back:** with no jobs queued, the database first (`alembic downgrade 0010`), then the last good version as a new commit.

## Decisions I made
All are in the plan under step 3. The ones you may want to change:
- **Prepare again and fixes on a prepared room aren't refused at the limit,** as they replay saved AI answers for free. If one turns out to need a paid answer, it stops there and the room stays as it was.
- **A pause also stops a Save that hasn't started.** The product goes back to review and says so. Renders already asked for are still made.
- **You can't start work in a paused workspace either.** You can look, but Prepare, New product, Sync and Save tell you to resume it first.

## Risks
- **A job already running when the limit is reached finishes,** so a workspace can go over by about one preparation ($0.15) and one pick.
- **Some errors on a room's or product's own page are still technical** (such as "AIError: …"). Only the bell is in plain words, as planned.

## After going live: disk space
39.6 of 80.3 GB were free on 28 Dec 2026, enough for Funky's remaining photos or a new shop's 200, not both. Each prepared room's edited photos were saved twice: in its own record, which it's prepared again from, and in the cache. **They're saved once** since 10:50 that day (`30705ed`), about 47 MB less a room, and the copies already in the cache go with **Clear cache** on `/admin` › Server (built, not live yet): a press, a question, and the page says how much came free. The cost: a photo that leaves the library and comes back is paid for again, about $0.15.

## Next: step 4
The first new workspace, about half a day of my time. Before it:
- **What's open in "Owner's to-do"** at the top of the plan: your own account as an Owner in Google Cloud, the support email, then taking the shop's account out.
- **The new shop's details:** its name, its members' Google addresses, its Etsy and Shopify names, and whether it wants measuring guides.
- **Disk space:** once this is live, tell me what `/admin` › Server says. A new library of 200 photos takes about 24 GB.
