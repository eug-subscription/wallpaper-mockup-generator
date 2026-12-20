# Shopify & Save improvements, step 1 (19 Dec 2026)

Plan: [shopify-improvements-2026-12-19.md](shopify-improvements-2026-12-19.md), 1.1 to 1.3.

## Result
**Step 1 is built and tested. You approved the texts as they are, and it was pushed on 20 Dec 2026.**

- **The listing text is written in the background** as soon as the rooms are picked, on `low` thinking. It stays in the app until Save, so nothing reaches Shopify earlier than before.
- **Alt texts say what's in the picture.** Each is one of the design's 4 or 5 short names plus the room's own ending. The ending is written once per room, from its bare wall cut to the Shopify square.
- **A picture framed differently gets its own ending:** a frame moved by hand, or one set before the room's default changed.
- **Save never waits for good.** It uses the finished text, waits for one being written, or writes it itself if the job never started, failed or was killed. Just before making the draft it checks again that no other product has taken the title or SEO text.
- **Children's designs and shine:** "for children" is sent only when true, and "luminous", "glossy", "metallic" or "shimmering" before "finish" is refused.

## Numbers
Three local products, with the live shop's lists and titles (read only):

| Product | Text | Time | Rooms |
|---|---|---|---|
| Tropical leaves, gold mural | 0.4 cents | 52 s | 10, one frame moved by hand |
| Botanical green, pattern | 0.5 cents | 53 s | 6, one with an older frame |
| Cute dogs, children's pattern | 0.4 cents | 56 s | 6, one with an older frame |

- **All three passed every check first time.** No "finish", and no "adult spaces".
- **I compared all 22 alt texts with their pictures.** None names anything outside its picture, and the one person is named. The longest is 117 of 125 characters.
- **The backfill:** 23 approved rooms, 46 endings, 4 min 27 s, 7.6 cents. I read every ending: one was wrong ("subtle wall texture", room 38's close-up), so the code now refuses words about the bare wall, and that one is redone.
- **On the real queue and `ai` worker:** a "Save" waited 48 s for a running text and then used it; a text still queued was taken off at once; a moved frame had its own ending in 18 s.
- **The `ai` worker's memory:** 45 MB idle, under 300 MB at its busiest.
- **Tests:** 387 pass (337 before). Lint and type check are clean.

## How to see it
- The page to approve: `scripts/out/shopify-improvements-step-1/index.html` (this Mac only): the three texts, every room's alt text under its finished picture, and all 46 stored endings.
- Tests: `make test`.

## What I needed from you
1. ~~Your OK on the three texts and the alt texts, or what to change.~~ Approved as they are, 20 Dec 2026, with these two pointed out:
   - **Room 71's teddy bear:** only its ears show at the bottom of the picture, and the alt text names it.
   - **A clumsy name:** "White line-art banana leaves green wallpaper" (Botanical green, room 02).
2. ~~Then your go-ahead to push, which puts it live.~~ Given, 20 Dec 2026.

## When it goes live
- A new worker starts, `ai`. It's needed: on one shared worker, Save would wait for a text that can't start until Save ends.
- The live rooms get their endings by themselves as the app starts, about a third of a cent a room and five rooms a minute. Until that's done, a Save writes what it's missing, so it's slower. Best not to save for the first 10 to 15 minutes.
- Products already in review have no background text. Their first Save writes it, as today.

## Decisions I made
- The endings are written by the listing-text models (`AI_COPY_MODEL`: Hydrogen, then Neon), as tested, not by the vision models.
- One background job at a time, so two designs uploaded together can't get the same title. If several are uploaded at once, the last ones' texts may not be ready at Save, which then writes them itself.
- An ending is checked like the rest of the text (length, banned words, no "wallpaper", the right first word) and asked for once more if it fails. If it fails again, the room alone is named: "in a bathroom".

## Risks
- **Save's wait itself isn't timed yet:** that needs a real Save, and Save on this Mac writes to your real Drive. The parts were checked one by one, and the whole of Save in tests with Drive and Shopify faked.
- A design uploaded and never saved now costs its text too, 0.4 to 1.5 cents.
- Preparing a new room takes up to about a minute longer, as its two endings are written then.

## After the review (19 Dec 2026)
The [review](shopify-improvements-step-1-review-2026-12-19.md) found six points. Four are fixed, each with a test that fails on the code before:
- **R1, the one that mattered:** an ending that broke a rule twice was kept, and would have been used on every product in that room. Now the room alone is named.
- **R2:** a missing or damaged room picture stopped the whole backfill. Now that room is skipped and shows under the bell. The same damage could also stop Save's Shopify step each time it was pressed; now that alt text names the room alone.
- **R3:** an early Shopify error could wipe a text the background had just written. It would have come back free from the cache, but it's kept now.
- **R4:** a text that had needed two tries, and whose title another product then took, kept that title at Save. Now the model is told which title is gone, so it's a new question.

Two are left as they are:
- **R5, one backfill job at a time:** the proposed guard would stop the backfill. After a restart the interrupted job still says "started" (checked on the local app), so the new one would be skipped until the next restart. An extra job finds nothing to do and ends.
- **R6, old endings against new rules, and file writes:** all 46 endings pass today's rules, and the live app has none yet. A half-written room record is ignored already; a half-written AI answer needs two jobs on the same entry at the same instant.

The [second round](shopify-improvements-step-1-review-round2-2026-12-19.md) checked the fixes and found nothing new.

## Next: Step 2, after your OK
Files made ready as you approve, four Drive uploads at a time, and faster WebP.
