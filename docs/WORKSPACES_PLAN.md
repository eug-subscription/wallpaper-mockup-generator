# Workspaces: plan

Separate from the phases (owner, 18 Dec 2026). Goal: other shops sign in to the same app and make their own mockup library and products, on the same server and the same kie.ai and fal.ai accounts, without seeing anything of each other.

**Status (18 Dec 2026):** plan written and reviewed twice ([round 1](reports/workspaces-plan-review-2026-12-18.md), [round 2](reports/workspaces-plan-review-round2-2026-12-18.md)). Claude checked both against the code. Round 1's confirmed points are folded in below, and the ones that were wrong are noted in that review. All of round 2's points were confirmed and are folded in. **25 Dec 2026:** a third review, checked the same way on the code of 20 Dec (Shopify drafts live); its valid points are folded in too. **27 Dec 2026: step 1 is live since 20:06 (0155cf2; [report](reports/workspaces-step-1.md)), after a rehearsal on a live backup.** **Step 2 is live since 22:52 the same day (d364ace; [report](reports/workspaces-step-2.md)), and the owner's sign-in switch is done.** **Step 3 is live since 28 Dec 2026, 10:12 (2e90109; [report](reports/workspaces-step-3.md)).**

## Owner's to-do
Tick each one off here when it's done. Claude reminds the owner of what's open at the start of each step.

**Before step 1 goes live (Claude says when, with the exact clicks):**
- [x] (Done 27 Dec 2026: the rehearsal passed on it, and it's deleted.) **Give Claude a backup of the live database** from Elestio (`mockup-generator-db`). It's restored on your Mac to prove the backups work and to rehearse step 1 on real data, then deleted. It never goes into the repo.
  - Elestio dashboard → `mockup-generator-db` → **Backups** → **Manual local backups** → **Back up now**, then **Download**. Leave the file in Downloads and tell Claude its name.
  - Made when Claude asks, not earlier, so it matches the live data. **Back up now** once more right before step 1 goes live, as the way back.

**Any time before the first new shop signs in (step 4):**
- [ ] **Add your own Google account as a second Owner of the Google Cloud project** (about 2 minutes). Signed in as the shop's account, in the Google Cloud console: IAM & Admin → IAM → **Grant access** → your account → role **Owner** → Save. Google emails your account an invitation: you're an Owner only once you've accepted it.
  - Why: ops sign in as the shop's account every day, and an Owner can change or delete the sign-in setup. Once other shops use the app, a mistake there would lock out every shop, not only Funky.
- [ ] **Change the support email shown on Google's sign-in screen.** It's the shop's address now, so another shop's people could see it. Signed in as yourself: Google Auth Platform → **Branding** → **User support email** → your own address, or a free Google Group made for it (such as "mockups support") → Save.
  - Google offers only the signed-in Owner's own address or a Google Group that Owner manages, hence signing in as yourself first.
  - Before saving, check the page doesn't say the change needs Google's review. It shouldn't: no logo, only non-sensitive scopes.

**After you've checked you can do everything in Google Cloud as yourself:**
- [ ] **Take the shop's account out of the project, before a second shop joins:** IAM & Admin → IAM → the shop's account → the bin. Changing its role to **Viewer** (the pencil) closes the same risks, if you'd rather keep it there.
  - Why: besides the sign-in setup, an Owner can make a key for the robot account, which reads every shop's library folder. The shop's account would then not be limited to Funky, whatever the app does.
  - Nothing in the app needs it there. The project, its keys and the robot account stay as they are, so signing in, Drive and Save carry on.
  - Check **Billing** first: if a billing account is linked, it's probably the shop's account's, and removing that account from the project doesn't unlink it.

**Any time, needed by step 2:**
- [x] (Done by the owner, 27 Dec 2026.) **On Elestio, set `ADMIN_EMAILS` to the shop's account and your own** (the one you chose on 25 Dec 2026), comma-separated, the shop's first. Until step 2 both see the same: everything, as the shop's account does today.

**At step 2, straight after it goes live (Claude says when):**
- [x] (Done by the owner, 27 Dec 2026: the shop's account opens Funky Designs, has no workspace menu, and `/admin` isn't there for it.) **On `/admin`, add the shop's account to Funky's members**, then take it out of `ADMIN_EMAILS` on Elestio.
  - Sign in as yourself, open the app's address with `/admin` at the end, type the shop's account under Funky Designs › Members, and press **Add**. From then on the shop's account opens Funky by itself. Until then ops land on the Workspaces page, and press **Open** on Funky Designs.
  - Then on Elestio, `ADMIN_EMAILS` = your own address only, and restart. From then on the shop's account sees Funky's workspace and nothing else.

**Before step 4, optional but recommended:**
- [ ] **A domain not tied to Funky, and neutral Google branding** (Google, below). The support email alone isn't enough: Google's screens also link to the shop's home page and privacy policy.

## What the owner decided (18 Dec 2026)
- **Workspaces in one app**, not a separate copy per shop: a third copy wouldn't fit the 8 GB server, and merging copies later is slow and risky (both databases number their records from 1).
- **A workspace never sees another's designs, mockups or anything else, and can't tell another exists.** Only the platform admin (the owner) sees every workspace.
- **Each workspace sees its own spending and errors**: those its own actions caused. One admin page shows them for all workspaces.
- **Each workspace picks its own library folder from its own Google Drive.** A new workspace has none until it picks one.
- **With a workspace's spending cap reached, Save still runs**, including the Shopify draft's text ([SHOPIFY_PLAN.md](SHOPIFY_PLAN.md), about 1 cent a product). The cap is there to stop big spends, like preparing a library.
- **One of the server's two job slots is kept for short jobs** (owner, 25 Dec 2026): renders, picks, Save and the Drive sync. Preparations run one at a time, so a new library takes twice as long but never holds up anyone's renders or Save.
- Same server, for now.

## Words
- **Workspace:** one business using the app. Funky Designs is workspace 1. A workspace can sell under several shop names: Funky's are Lotus Wallpapers on Etsy and Funky Designs on Shopify.
- **Member:** a Google account that signs in to one workspace. Members can do everything in it, as today.
- **Platform admin:** the Google accounts in `ADMIN_EMAILS`. They see the admin page and can open any workspace. Until now `ADMIN_EMAILS` meant "who may sign in"; from step 2 it means "platform admin".

## Who signs in with what
- **Platform admin:** the owner's own Google account, not the shop's. Ops use the shop's account, and as admins they'd see every workspace and the kie.ai balance.
- **Funky's members:** the shop's Google account, the one Drive is connected as, as today.
- **A new workspace's members:** the Google accounts its owner gives us. A personal Gmail is fine; no Google Workspace is needed.
- **Until step 2:** the API reads `ADMIN_EMAILS` from step 1, and those addresses work in Funky's workspace as today, so step 1 locks no one out.
- **The switch, at step 2:** `ADMIN_EMAILS` holds the shop's account and the owner's own. On the admin page the owner adds the shop's account to Funky's members (allowed while it's still in `ADMIN_EMAILS`), then takes it out of `ADMIN_EMAILS`. No one is locked out in between.

## What each workspace has, and what's shared

| Each workspace's own | Shared, never shown to a workspace |
|---|---|
| Products and their design files | The server and the code |
| Library: folder, photos, preparations, approvals, fixes | The kie.ai and fal.ai accounts, and kie.ai's balance |
| Drive connection and output folder | The Google Cloud project (sign-in, Picker) |
| Shopify connection, if it has one: store, model products, materials guide, and what every draft says ("Shopify claims", step 2) | |
| Settings: pattern repeat, export format, auto-prepare | The robot account that reads library folders (the service account) |
| Shop names and "How to measure your wall" images | Disk space and the live version |
| Review designs, the pattern and mural each library card shows its room with | |
| Costs, errors under the bell, history log, members | |
| Saved AI answers (the cache) | |

## How the separation holds
1. **Every request names its workspace.** The web app sends the signed-in address, as now. The API finds that address's workspace (for an admin, the one they opened) and refuses an address with none. A paused workspace's members are refused too, while an admin can still open it to look.
2. **Every lookup and list stays inside the workspace.** Another workspace's record answers "not found", never "forbidden", so a shop can't even learn it exists. Files too: a product's images are found through the product, never read from disk by the number in the address alone.
3. **An automatic filter in the database layer, on reads, updates and deletes.** A query on a workspace's tables that doesn't name the workspace finds or changes nothing, so a missed check fails closed. Tested on 18 Dec 2026: SQLAlchemy's usual recipe filters only reads, and one bulk update then changed both workspaces' rows; covering updates and deletes stopped it. Fetching another workspace's record by its internal number came back empty, unless that record was already loaded earlier in the same database session. So a session never serves two workspaces, and API routes look records up by number, not by internal id. Run again on 25 Dec 2026 with the app's own queries (lists, counts, totals, bulk changes): nothing leaked. Only raw SQL and queries on bare tables get past it; the app has neither, and CLAUDE.md keeps it so from step 1.
   - **Only these opt out**, each by name: the admin page, the launchers that start one job per workspace, the errors watch and the daily clean-up. Clear cache, on `/admin` › Server, works on every workspace's files, but reads and changes no records (28 Dec 2026).
   - **Every other background job runs inside its one workspace**, its failure callback included (the errors watch runs that callback for a killed job, in the job's workspace).
4. **Each workspace numbers its own records.** Every number the browser sees (products, mockups, slots, errors) is counted per workspace from 1, so numbers never jump because someone else was busy. Each comes from a counter on the workspace, so a number is never used twice, even after a mockup leaves Drive or an old alert is pruned. The file names the browser sees use these numbers too, Swap's previews included. Funky's numbers and file names are today's, so every existing link keeps working. Internal numbers (folders on disk, jobs) never leave the server.
5. **Images are cached per workspace.** The browser keeps images for a year by their address, and two workspaces each have a product 1. Every image address carries a random tag of its workspace (not its number), so switching workspaces in one browser never shows another's cached image. The server checks the tag: an address whose tag isn't the open workspace's answers "not found", and the browser is told not to keep that answer. Otherwise a tab left open on another workspace could fetch the newly open workspace's image under its own address, and the browser would keep it there for a year.
6. **Each workspace keeps its own saved AI answers.** If two shops uploaded the same file, the second would otherwise get a free, instant answer and could guess someone had used it.
7. **A library folder only from the workspace's own picker.** The app checks the folder with the workspace's own Drive connection, which only sees folders that workspace's Google account picked, so a typed-in folder ID of someone else's is refused. It checks that it's a folder, not that files can be added: a library folder may be shared with the shop read-only.
8. **Server-wide figures stay out of a workspace's answers.** kie.ai's balance, disk space and the live version are left out by the API, not only hidden on the screens.
9. **Two workspaces in the tests.** For every API route: the other workspace's numbers answer "not found", lists leave its records out, and no answer contains an internal number. For every background job too: run for one workspace, it leaves the other's records and files alone. Picks never take the other's rooms, and Save never uses the other's Drive or Shopify store. A route or job without this test doesn't go in (a rule in CLAUDE.md from step 1).
   - In the test data, a record's number always differs from its internal one. Funky's are the same on the live app, so a leaked internal number wouldn't show there.
10. **A check in the browser** as a test second workspace, before each step goes live.

The limit: the separation is in the code, not in separate databases, so it's as strong as points 2–9. That's how most online services do it.

## Spending and errors
- **A workspace's Costs page** shows only its own calls: preparing its photos, picking rooms for its designs. Totals, cost per product and activity, as now, without the kie.ai balance.
- **A workspace's bell** shows the errors its actions caused: a photo that failed to prepare, a failed pick, render or Save, its library folder unreadable at a sync, and any API error during one of its members' requests.
  - In plain words, with a link to its product or mockup. The full technical detail (the traceback) is on `/admin` only.
  - Each job carries its workspace and that workspace's numbers, so an error names the shop's own product or mockup, even one deleted since.
  - The same error is counted per workspace, never merged with another workspace's.
- **Errors no workspace caused** go to the admin page only: low disk, a scheduled job failing for everyone, an error before sign-in, and errors in the web app's own pages (they arrive without the signed-in address).
- **An admin looking at a workspace's bell** doesn't mark its errors read for its members.
- **Spending cap** (owner, 25 Dec 2026): an optional monthly limit in dollars, a different amount for each workspace, set on the admin page and changed there at any time. Empty means no limit. When it's reached:
  - **Refused**, with "This month's AI budget is used up: ask your admin": preparations (Prepare, Prepare the next, the Failed tab's prepare again, Redo blank wall, a fix that changes where the paper goes) and picks (New product, Try again). Checked when asked and again as each job starts, so a batch stops at the limit; only the jobs already running go over (one preparation, about $0.15, and a pick).
  - **Jobs already queued** that find the limit reached as they start stop cleanly, not as failed jobs. The mockup goes back to exactly what it was before it was queued (its state, approval, exclusion and fix), with the reason: a new photo to "Not prepared", an approved room to Ready and approved. The check comes before anything is thrown away, such as Redo blank wall's old plate. Queuing overwrites the state today, so the job has to carry the old one. There's one alert for the batch, not one per photo (a failed job's alert is keyed by its arguments, so 30 refused preparations would otherwise make 30 alerts).
  - **Auto-prepare** skips new photos quietly, with one alert rather than one per photo.
  - **Engine updates** (the sync prepares every prepared room again when the engine's version goes up) aren't checked as they start: they replay the saved AI answers for free. If one needs a new paid answer, such as after a changed prompt, it stops at that call: the room stays as it was, and the sync leaves it alone until there's budget again.
  - **Still allowed:** fixes that reuse the saved AI answers (free), renders, Swap previews, and Save, with the Shopify draft (owner, 18 Dec 2026).

## Admin page (`/admin`)
For platform admins only; for anyone else it answers "not found".
- **Workspaces:** each with how far its setup has got (Drive, folders, photos, approved rooms, products) and this month's spending. Create, rename, add or remove members, set or change its own cap.
- **Pause:** its members can't sign in, and its library isn't synced or prepared. Jobs already queued check it as they start and stop cleanly, engine updates included, and each room goes back to what it was, as at the spending cap. An admin can still open a paused workspace.
- **Open** shows a workspace as its members see it, with a bar saying which workspace is open. Each page remembers the workspace it was opened in, so an action from a tab left open on another workspace is refused with "This tab shows another workspace: reload it", never applied to the wrong one. That covers every action: buttons, New product's upload, and Connect Drive (a plain link today). It also covers pages that refresh themselves (the Library, a mockup, a product, the bell): the tab keeps the workspace it was opened in and sends it with each refresh, and on a mismatch it stops refreshing and shows the same message, so it never turns into the other shop's page.
- **Costs:** every workspace's spending side by side, the total, and kie.ai's balance.
- **Errors:** every workspace's, each labelled with its workspace and with the full detail, and the server's own.
- **Server:** live version, AI models, disk space (moved from Settings › System), and Clear cache.
- **What an admin does in a workspace shows there as "Admin"**, never as their address (owner, 25 Dec 2026): on approvals, fixes, exclusions, products, and who connected Drive or Shopify. The API leaves the address out, for records made before step 2 too. The history log keeps it.
- An admin with no workspace open lands here, rather than on New product.

## Setting up a new workspace
**Platform admin**, on `/admin`: create the workspace (its name) and add its members' Google addresses. Optionally set a spending cap.

**Its member**, in Settings:
1. **Connect Google Drive** as their Google account.
2. **Pick the output folder**, where saved products go.
3. **Pick the library folder.** Inside it: "For murals", "For patterns" and, if wanted, "Universal".
4. **Share the library folder with the app's robot address as Viewer.** The page shows the address with a Copy button. Picking alone doesn't let the app read the photos inside (Google's `drive.file` access gives the folder, not what's in it), and the wider access would need a paid Google security review.
5. **Check.** Using the robot account, the app says what it found ("112 photos in For murals, 80 in For patterns") and starts the first sync. Rooms are only ever picked from those three subfolders, so Check warns about photos anywhere else ("14 photos outside the subfolders won't be used"), and those aren't offered for preparation: they'd cost money and never be picked.
6. **Shop names** for Etsy and Shopify.
7. **Connect Shopify, optional:** its own store, through its own app in Shopify's Dev Dashboard (about 15 minutes, [SHOPIFY_PLAN.md](SHOPIFY_PLAN.md)). Without it, Save puts the files in Drive and makes no draft, as the app does today with no store connected. Connected later, new products get drafts, and those already in Drive don't. With it, the shop's claims: its methods, materials, sustainability, stock and tags (step 2).
8. **Review designs:** one pattern and one mural, read like an uploaded design (its turn, 16-bit and transparent files). The library cards show each room with them; until then, with the checkerboard. Set them before preparing: a change later applies to rooms prepared from then on.
9. **Prepare** photos in the Library, about $0.15 each on the shared accounts.

Nothing for them to do in Google Cloud. Nothing is written to their Drive until they press Save, as now.

**Changing the library folder later:** every prepared mockup whose photo isn't in the new folder is deleted at the next sync, as when a photo leaves Drive, and preparing it again would cost again. So the app says how many prepared mockups would go and asks first. It can only count them once the robot account can read the new folder, so the order is:
1. **Pick** the new folder. The old one stays the library, and the 15-minute sync carries on with it.
2. **Share** the new folder with the robot address.
3. **Check** reads it: "112 photos; 31 of your 80 prepared mockups aren't in it and would be deleted."
4. **Confirm.** Only now does the library switch. Until then nothing is deleted, and Cancel forgets the new folder.

**Measuring guides:** off for a new workspace until Claude draws its two templates with its shop names (`scripts/guide_template.py`, on the Mac, about 30 minutes, no cost). It reuses the owner's background from Figma. The two files get to the server by an upload on the workspace's `/admin` page, which checks them (square, 2500 px, see-through walls). Today they ship inside the code.

## Google
- **Shops:** nothing to set up in Google Cloud.
- **Owner, once (step 4, optional but recommended):** Google's sign-in and Connect Drive screens show the Cloud project's branding. The name, "Mockup Generator", is neutral, but the support email, home page and privacy policy links are the shop's, so a new shop's people would see Funky there. The support email is in "Owner's to-do"; neutral links need:
  - a domain of the owner's not tied to Funky (Google asks for links on domains you own), which also becomes the app's address (setup C, item 11);
  - a home page and a short privacy page that the app serves itself, open without signing in so Google can read them (Claude drafts them).

  Then: the new domain's redirect addresses on the OAuth client, the domain on the Picker key, and `AUTH_URL` on Elestio. Check before saving that the change doesn't send the app to Google's review: it shouldn't, with no logo and only non-sensitive scopes.
- **The robot account needs nothing.** Its address shows the project's ID, wallpaper-mock-ups-generator, not Funky.
- **The project stays where it is**, owned by the shop's Google account (owner, 18 Dec 2026, asked). Its owner isn't shown to anyone, and a new project would mean a new OAuth client, Picker key and robot account: Funky's Drive connected again and its library folder shared again. Three small changes instead: the owner's own account as an Owner, a support email that isn't the shop's, and then the shop's account taken out (Owner's to-do, at the top).

## Build, step by step
Each step goes live on its own. Funky sees no change until step 2, and then only the sign-in switch above and its workspace's name in the top bar.

### Step 1: workspaces underneath (about 2½ days)
**Live since 27 Dec 2026** ([report](reports/workspaces-step-1.md); [review](reports/workspaces-step-1-review-2026-12-27.md), every valid point fixed). Where it differs from the text below:
- The daily clean-up starts one job per workspace too, rather than working across them, so a product that can't be cleared is its own shop's error. Finding the signed-in address's workspace works across them, which the list above left out.
- Funky's saved answers are linked rather than copied (one file under two names): no time and no disk, where copying gigabytes could have kept the API from starting in time. The originals stay, as planned.
- The errors no workspace caused have no workspace from this step. Until `/admin` has them (step 3) a platform admin still sees them under the bell, so Funky's bell is as it was. A member sees neither those nor the tracebacks.
- An image address without a tag, from before this step, is Funky's: it still works there and nowhere else.
- A session refuses raw SQL and bare tables, rather than leaving that to CLAUDE.md alone.

- **Migration**, at the next free number (Shopify's took 0008).
  - A `workspaces` table: name, library folder, shop names, spending cap, paused, a random tag (for image addresses), and a number counter for each kind of record. Funky is workspace 1, with its settings, Drive connection and library folder (copied once from `MOCKUPS_FOLDER_ID`).
  - `workspace_id` on mockups, products, renders, settings, the Drive and Shopify connections, users (members), the history log, AI calls and alerts. Empty on an alert means the admin's.
  - Settings are kept per workspace and name; one Drive connection and at most one Shopify connection per workspace.
  - A per-workspace `number` on mockups, products, renders and alerts; Funky's are today's ids.
  - A Drive file is unique within a workspace (until now, within the app).
- **API.**
  - Reads `ADMIN_EMAILS` from this step: until step 2 those addresses work in Funky's workspace and any other is refused, as today.
  - **Local tools:** `scripts/choose_review.py` and `scripts/library_review.py` send no address today, and the local app has none to send (`ADMIN_EMAILS` is empty in the local `.env`), so this step would refuse them all. The scripts send the first `ADMIN_EMAILS` address, and the local `.env` gets one.
  - The workspace from the signed-in address; every lookup by number within it; the automatic filter on reads, updates and deletes.
  - Numbers, and file names made from them, in every answer. A product's files are found through the product. Image addresses carry the workspace's tag, and the server checks it.
- **Worker.**
  - Every job is given its workspace and opens the database inside it, the `ai` queue's too (Shopify text, alt texts). Only the launchers, the errors watch and the clean-up opt out (above). Save uses its own workspace's Drive and Shopify connections, not the newest row as today.
  - The alt texts of approved rooms (one job for the whole app at each start today): one job per workspace.
  - A job queued before the deploy, without a workspace, counts as Funky's.
  - One Drive sync job per workspace with a library folder, so one shop's unreadable folder never stops another's sync, and its error goes to that shop. **Sync with Drive** syncs only the shop's own.
  - Thumbnails of photos not prepared yet: one job per workspace (one job for the whole app today).
  - Jobs carry their workspace and numbers, for their errors. AI calls are recorded with their workspace; recording one without it isn't possible.
- **Files.**
  - Per-workspace things go under `workspaces/<id>/`: saved AI answers, review designs, measuring-guide templates.
  - Funky's are copied there, not moved, by a start-up step that runs after the database migration and before the API reports ready (the worker waits for that). It's safe to run twice. No AI call is repeated. The originals stay until step 2 is live, so the old version still finds its files.
  - The one-off estimate of spending before recording began (run at every start, done once) is tied to Funky's workspace and stays done.
  - Measuring guides are looked up per workspace, and a workspace without templates gets none rather than a failed Save.
  - The mockup, design, render and export folders stay as they are.
- **Before it goes live, a way back.** This step changes nearly every table and goes live by itself once the gate passes, and the gate never goes backwards.
  - **Rehearsal:** a live backup restored on the Mac into the same Postgres version as the live one, the migration run on it, records and links compared, then the downgrade and the migration again. Only the database: no worker or cron runs on it, as local Drive is real. This is also the restore test still open in HANDOVER's Phase 5.
  - **Postgres in the build gate:** the migrations and the tests run on Postgres as well as SQLite (only SQLite today).
  - **A quiet deploy:** pushed when nothing is preparing, rendering or saving, as each deploy stops the running jobs.
  - **To go back:** the downgrade on the live database first, then the last good version as a new commit. The other way round, the old version doesn't start, as it doesn't know the new migration.
- **Rules and docs.** CLAUDE.md gets a non-negotiable: a workspace never sees, or learns of, another's data, and every route and background job has a two-workspace test. HANDOVER §4.4–§4.7 updated.
- **Done when:** the rehearsal has passed, every test passes on SQLite and Postgres, the two-workspace tests included, and the live app is unchanged for Funky: same links, library, products and costs.

### Step 2: sign-in, members and Settings (about 2 days)
**Live since 27 Dec 2026** ([report](reports/workspaces-step-2.md); [review](reports/workspaces-step-2-review-2026-12-27.md), every point fixed). Where it differs from the text below, or adds to it:
- **A platform admin who is also a member** has their own workspace open by default, so the shop's account goes on as before between the two halves of the switch.
- **"Admin" instead of an address** (Admin page, below) is in this step, as platform admins open other workspaces from now on: anyone who was never a member of the workspace shows as "Admin". So is leaving a workspace's errors unread when a platform admin looks at its bell.
- **Photos outside the subfolders aren't taken in** by the sync at all, rather than listed and not offered. One not prepared yet leaves the list when it's moved out; a prepared one stays.
- **The first library folder** becomes the library as soon as Check reads it: there's nothing to lose, so nothing to confirm. The output folder can't be the library folder, nor the other way round.
- **What a shop hasn't claimed is taken off** its drafts: the model product's own methods, materials and sustainability too, rather than kept from the copy. Claims are read at Save, so a text written before one was changed doesn't carry the old one.
- **Spelling is US or UK**, for the whole draft; until it's set, the text is in US English and the model product's own words stay as they are.
- **Review designs are added and removed**, several of a kind if wanted: Funky has five, taken in turn.
- **A job without a workspace is refused**, as step 1's report proposed.

- **Sign-in:** platform admins and members (kept by the API; the web app still never touches the database). Membership is checked at sign-in and by the API on every request, so an address that's removed gets the sign-in page at its next click, as now. The web app doesn't ask the API again for every image.
- **The sign-in page when access is refused:** the app sends a refused address to the sign-in page with the reason ("You no longer have access", "This workspace is paused"), and the page always opens, with Sign out and Use another account. Today the web app sends anyone it counts as signed in away from the sign-in page. Once it only sees the session cookie (valid 30 days), a removed member would bounce between the sign-in page and the app for good.
- **A member's address is kept in lower case** as it's added, so one account can't be added twice with different capitals (the sign-in lookup already ignores them).
- **`/admin`, first part:** Workspaces and Members. Create and rename a workspace, add and remove members (an address still in `ADMIN_EMAILS` included, for the switch), and open a workspace. Needed now for the switch in "Owner's to-do" and for this step's test workspace.
- **Stale tabs:** every action checks the workspace its page was opened in, New product's upload and Connect Drive included, and so does every page that refreshes itself (above).
- **Connect Drive** remembers which workspace started it, so switching workspace half-way can't attach Drive to the wrong one.
- **Top bar:** the workspace's name. For admins: which workspace is open, and a switch.
- **Settings:**
  - Google Drive and Shopify per workspace, as now.
  - Library: pick the folder, the robot address with Copy, and Check, with its warning about photos outside the subfolders; changing the folder goes pick, share, check, confirm, and only then switches (above).
  - Shop names.
  - **Shopify claims** (review, 27 Dec 2026): what the code puts on every draft today is Funky's, so each shop with Shopify sets its own, and Funky's stay as they are:
    - the application methods, materials and sustainability ("Responsibly sourced") in the category fields, and the meta description's ending that names the methods;
    - the stock per variant (999, as Funky prints on demand);
    - the tags on every draft (Peel and Stick, Pre-pasted, New, Bedroom, Livingroom, Office), and the measuring guide's alt text;
    - the shop's own names, which its text never says (only "Funky Designs" and "Etsy" are refused today), and US spelling.

    Until a shop has set them, its drafts claim nothing: those fields and the ending are left out, and the stock stays the model product's. A supplier's claim on the wrong shop's products is a false one, so it's never a default.
  - Review designs: upload a pattern and a mural.
- **Funky's names out of the code:**
  - the review screen's shop labels come from the shop names;
  - neutral wording for the Drive hint, the Picker's title ("Pick 'Auto-Generated Designs + Mockups'"), the page description, the Costs page's "Other projects on the same accounts aren't counted", and two error messages that point to "HANDOVER §11";
  - measuring guides come from the workspace's own templates, and there are none without them.
- **A workspace with no library folder yet:** Library and New product say what to set up first.
- **Done when:** a test workspace goes from empty, through Settings, to an approved room and a product in review, locally (no Save on localhost: local Drive is real), and sees nothing of Funky's.

### Step 3: costs, errors and the rest of the admin page (about 1 day)
**Live since 28 Dec 2026** ([report](reports/workspaces-step-3.md); [review](reports/workspaces-step-3-review-2026-12-28.md), every point fixed; [round 2](reports/workspaces-step-3-review-round2-2026-12-28.md), nothing new). Where it differs from the text below, or adds to it:
- **Prepare again on a prepared room, and the fixes, count as free**, as an engine update does: none is refused at the cap, and each stops at the first paid call it would need. Only a fix that changes where the paper goes is refused when it's asked for.
- **What a pause stops:** the sync, preparations, picks, background texts, and a Save that hasn't started (the product goes back to review, and says so). Renders and Swap previews already asked for are still made, as they're free and go nowhere. A platform admin looking at a paused workspace can't start any of these either, but New product, Prepare and Save say why.
- **A pick stopped by the cap or a pause** shows as failed on its product, with the reason and Try again, and has an alert of its own.
- **Alt texts written in the background** for older rooms wait when the cap is reached, as no one is waiting for them. Save writes what's missing.
- **A room is described before its new files go in**, so that one stopped at that point really is as it was.
- **A red dot on the workspace switch** says there are new errors that no workspace caused, as the bell no longer shows them (low disk space, for one).
- **Error messages under the bell are in plain words**, worked out from the error, and one the app doesn't know is only said to be unexpected; an API error names the part of the app and links to its product or mockup.
- **Funky's measuring-guide templates are its own now:** the start no longer copies them over from the code, so one uploaded on `/admin` stays. With a template removed, products already saved still show the guide that's in Drive.
- **The number of workers is still `WORKERS`** on Elestio (2): one of them takes only short jobs. Nothing to change there.

- Costs and the bell per workspace. kie.ai's balance, disk space, the live version, the AI models and errors no workspace caused move to `/admin`, and out of the API's answers to workspaces.
- `/admin`, the rest: Costs, Errors, Server; Pause and the spending cap on each workspace, with queued jobs that stop cleanly, rooms that go back to what they were, and one alert per batch. The upload of a workspace's measuring-guide templates.
- **One slot for short jobs** (owner, 25 Dec 2026): one of the two workers takes only the `default` queue, the other takes both. The grid thumbnails of a new library, one long job in `default` today, go in small batches, so they don't hold that slot.
- **Done when:** an approved room whose preparation is stopped by the cap or by Pause is still approved; a render starts at once while a library is preparing; each workspace sees only its own spending and errors; `/admin` shows both, labelled; anyone else gets "not found" there.

### Step 4: the first new workspace (owner and its members; about ½ day of Claude's time)
- **Owner:** everything in "Owner's to-do" ticked off, then the new workspace and its members created on `/admin`.
- **Its members:** Settings, steps 1–9 above.
- **Claude:** draws its measuring-guide templates, for the owner to upload on `/admin`; watches its first sync, preparations and errors.
- **Optional, owner:** the neutral Google branding and domain (above).

About 5–6 days of build in all (4–5 before the first two reviews' points). Not estimated again since the third, which adds most to step 1.

## Risks
| Risk | Mitigation |
|---|---|
| A missed check shows one workspace another's data | The layers above: lookups inside the workspace, the automatic filter, per-workspace numbers and image tags, two-workspace tests on every route, a browser check per step |
| Step 1 goes wrong on the live app | Rehearsed on a restored live backup, Postgres in the gate, files copied rather than moved, a tested downgrade (step 1) |
| New workspaces spend on the owner's kie.ai and fal.ai accounts (a 200-photo library is about $30) | Costs per workspace on `/admin`; the spending cap, checked as each job starts |
| A new library takes a long time to prepare: about 20 hours for 200 photos, one at a time. That's from Phase 2's average of 6 minutes a photo (one batch of 20, 3 to 14 minutes each, mostly kie.ai's queue) | One slot is kept for short jobs, so renders, picks and Save don't wait for it (owner, 25 Dec 2026); Funky's own remaining photos take twice as long too. Not a third slot: a preparation or a full-size render takes about 2 GB, so three at once would need about 7 of the server's 8 GB |
| Changing a library folder deletes the prepared mockups not in the new one | The app says how many and asks first |
| Disk fills faster with more libraries. A prepared photo takes about 71 MB (Phase 2), and its AI answers are kept a second time in the cache, about 47 MB more (worked out from Phase 2's sizes, not measured on the server): about 24 GB per 200 photos. Funky's 164 photos still to prepare would take about 19 GB. **Measured 28 Dec 2026:** 39.6 of 80.3 GB free; mockups 15.7 GB, cache 10.0 GB. So there's room for Funky's remaining photos or a new library of 200, not both | Checked on `/admin` › Server, 28 Dec 2026. **Live since 28 Dec 2026, 10:50 (owner; 30705ed):** a room's edited photos are saved in its own record alone, so a new room takes about 71 MB. The copies already in the cache are cleared with **Clear cache** on `/admin` › Server (built 28 Dec 2026), only those a room's record has byte for byte. Funky's are one file under two names (`/data/cache` and `workspaces/1/cache`), so both go. The low-disk alert (5 GB free) on `/admin` |
| Another shop's drafts carry Funky's claims (methods, "Responsibly sourced", 999 in stock) | Each shop sets its own, and none are made until it does (step 2) |
| Google's screens show Funky's support email and links to a new shop | The support email in "Owner's to-do"; neutral links with a domain (Google, above) before the first new workspace signs in |

## Needed from the owner
1. ~~Your own Google account for `ADMIN_EMAILS`~~: chosen, 25 Dec 2026. Setting it on Elestio is in "Owner's to-do".
2. **The spending cap's amounts:** how much a month for each workspace, or none, set on `/admin` once step 3 is live. Save goes through either way (owner, 18 Dec 2026).
3. **The first new workspace:** its name, its members' Google addresses, its Etsy and Shopify shop names, and whether it wants the measuring guides. If it uses Shopify: how its wallpaper goes up, what it's made of, what its supplier can back on sustainability, and its stock per variant. Selling on only one of Etsy and Shopify isn't in this plan; it's a small addition if they need it.
4. **A domain not tied to Funky,** if the Google screens should be neutral before the new shop signs in (recommended).

The things to do in Google Cloud and on Elestio are in "Owner's to-do", at the top.

## Not in this plan
- Sign-up by shops themselves; billing shops; roles inside a workspace.
- One Google account in several workspaces (admins can open any).
- Sharing rooms between workspaces.

## Done when
- Funky works as before, every existing link included.
- A test workspace, set up from scratch through Settings, sees none of Funky's products, rooms, costs or errors, and nothing that shows Funky exists; and the reverse.
- The owner sets up the first real new workspace, and its first products are saved to its own Drive.

## References
- Drive scopes (`drive.file` is non-sensitive; `drive.readonly` is restricted and needs a security assessment): https://developers.google.com/workspace/drive/api/guides/api-specific-auth
- Picking a folder under `drive.file` gives the folder, not its files (community reports, not stated by Google): https://groups.google.com/g/google-apps-script-community/c/_W-NKbttfbo
- Plan review and Claude's check of it: [reports/workspaces-plan-review-2026-12-18.md](reports/workspaces-plan-review-2026-12-18.md); round 2, every point confirmed: [reports/workspaces-plan-review-round2-2026-12-18.md](reports/workspaces-plan-review-round2-2026-12-18.md)
