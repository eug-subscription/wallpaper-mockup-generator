# Workspaces, step 2: sign-in, members and Settings (27 Dec 2026)

## Result
**Live since 27 Dec 2026, 22:52** (`d364ace`). The gate took about 18 minutes, its tests on Postgres included, and the deploy under 3, with the site down for about half a minute. Plan: [WORKSPACES_PLAN.md](../WORKSPACES_PLAN.md).

- **`/admin`:** you make a workspace, add its members' Google addresses, and open any workspace. For anyone else the page doesn't exist.
- **A member** signs in to their own workspace and sees no other. Take someone out and their next click lands on the sign-in page, which says why.
- **A tab left open on another workspace changes nothing.** It says "This tab shows another workspace: reload it", and never turns into the other shop's page. Connect Drive is covered too.
- **Settings are each shop's own:** library folder, shop names, review designs, and what its Shopify drafts claim. A shop that has claimed nothing has none of Funky's claims on its drafts.
- **No shop's name is left in the web app,** checked in the built files as well.

## What changes for Funky
- The workspace's name in the top bar, and new sections in Settings.
- **The sign-in switch, right after it goes live** (below). Until you've done it, ops land on the Workspaces page and press **Open** on Funky Designs.
- Tabs left open during the deploy ask to be reloaded.
- If the library folder has photos outside "For murals", "For patterns" and "Universal", those not prepared yet leave the "Not prepared" list at the first sync. They could never be picked. Prepared rooms stay.
- Shopify drafts are the same. The methods, materials, stock, tags and search ending are now Funky's own setting, and what the AI is asked came out identical, word for word, on the test lists. One exception: a store tag that names a material or a bargain ("Vinyl", "On sale") is no longer offered to the AI. None of the tags listed in our reading of the shop on 19 Dec is one, apart from those it was never offered.

## Numbers
| Check | Result |
|---|---|
| All Python tests, on SQLite | 632 of 632 (536 before) |
| Those that use a database, on Postgres 18 | 349 of 349, before the review's two new ones |
| API routes with a two-workspace test | 67 of 67 |
| Routes that change something in a workspace, asked from a tab on another | 36 of 36 refused, nothing changed |
| Type check, lint, production build | clean |

AI spend: none. Nothing reached your Drive, Shopify, kie.ai or fal.ai.

**Tried in a real browser, on this Mac:** a made-up shop went from an empty workspace, through Settings, to approved rooms and a product in review. Nothing of Funky's was in any page or data it was sent. Also tried: the switch below, stale tabs, a member taken out, a paused workspace, changing the library folder, dark theme and a phone.

**Reviewed the same day** ([review](workspaces-step-2-review-2026-12-27.md)): six points, all fixed, and each one on a screen tried in the browser. The main one: a claim your store has no entry for left the model product's own on the draft. It's now left out.

## Not tried
- **Google, Shopify and the AI were stand-ins** in that run. The new parts that talk to the real Google are picking a library folder, and Check reading it. They follow Google's documentation, and Funky's own library doesn't depend on them.
- **No rehearsal on a live backup this time.** The database change is small: three empty columns and one setting for Funky. It was tested there and back on Postgres.

You can try both parts once it's live: **Settings › Library › Check** on Funky only reads the folder and changes nothing.

## What I need from you
1. ~~Your OK to put it live~~: given, 27 Dec 2026.
2. **The switch** (done, 27 Dec 2026):
   - Sign in as yourself and open `/admin`. Under Funky Designs › Members, type the shop's account and press **Add**.
   - On Elestio, set `ADMIN_EMAILS` to your own address only, and restart.

## Going live
Push to `main`; the gate took about 17 minutes last time. I've raised its limit from 20 to 30 minutes per job, as there are about 90 more tests.

**The way back:** the database first (`alembic downgrade 0009`), then the last good version as a new commit. Put the shop's account back in `ADMIN_EMAILS` before that, as the version before knows no members.

## Decisions I made
Each is in the plan under step 2. The ones you may want to change:
- **What a shop hasn't claimed comes off its drafts,** even where its own model product has it. That's the strict reading of "claims nothing".
- **Spelling is US or UK** for each shop. Until it's set, texts are in US English.
- **You looking at a shop's bell leaves its errors unread** for its members. Planned for step 3, done now because you can open other workspaces from this step.

## Risks
- **Members still see server-wide figures** in Settings › System and Costs: disk space, the live version, kie.ai's balance. They move to `/admin` in step 3, so no new shop should join before it, as planned.
- **An address belongs to one workspace at a time.** Moved to another shop, what they did in the first shows as "Admin".

## Next: step 3
Costs, errors and the server's figures on `/admin`, Pause and the spending cap, and one job slot kept for short jobs. About a day in the plan. Funky's original files on the server (`/data/cache`, `/data/review_designs`) can go once this step is live and the copies are checked there.
