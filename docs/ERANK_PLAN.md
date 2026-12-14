# eRank in the app: plan

Separate from the phases (owner, 14 Dec 2026). Goal: ops research keywords and tags, and get the Etsy listing copy, on the product page, without switching tools. The shop has a paid eRank account. We don't ask eRank for anything (owner, 14 Dec 2026).

**Status (14 Dec 2026):** route not chosen yet (below). Nothing built. The owner's eRank plugin works in Claude, in a chat and in a new Claude Code window, where it comes through his Claude account as a claude.ai connector (checked 14 Dec 2026): the **Basic plan**, 100 keyword searches and 200 shop searches a day (reset at midnight US Eastern, 5 am UK), 20 keywords per bulk request, 25 saved lists. A product needs about 3–5 keyword lookups (one bulk batch of up to 20, plus related keywords), so Basic is enough.

## What eRank offers
- **No public API.** Its terms ban scraping: "Use automated systems, bots or software to extract data from the Sites" (§5). Accounts are "for single use only" (§4).
- **An official MCP server**, `https://members.erank.com/mcp`, free on every plan. eRank sets it up for Claude and ChatGPT as a plugin, and says it works in "other AI assistants" given the URL. Tools that matter here:
  - `get_keyword_stats`, `list_related_keywords`: searches, clicks, CTR, competition, difficulty, trend.
  - `get_bulk_keyword_stats`: up to 20 keywords a request.
  - `list_keyword_top_listings`: the top 100 Etsy results for a keyword.
  - `get_listing_tag_analysis`: grades a listing's tags.
  - `get_account_limits`: the plan and what's left today (uses no allowance).
- **Allowance:** the plan's daily keyword lookups; each distinct keyword, or bulk batch of up to 20, counts once a day.
- The figures are eRank's estimates; Etsy publishes no search volumes.

## Why the app can't connect on its own
The MCP server uses standard MCP sign-in (discovery metadata read 14 Dec 2026): dynamic client registration at `/oauth/register`, PKCE S256, a public client, refresh tokens, scope `mcp:use`. But **registering any app other than the assistants eRank lists is refused**: `POST /oauth/register` gets a plain 403 from eRank's AWS load balancer (`awselb/2.0`), from the Mac, with curl and with httpx, tried three times on 14 Dec 2026, also after the owner connected the eRank plugin in Claude. The discovery metadata and `/mcp` answer normally, so it's a deliberate rule in front of the sign-in. The owner's plugin connection belongs to Claude: Anthropic holds its token, and the app can't use it.

So the app can't hold its own eRank connection unless eRank registers it, which the owner has ruled out. We don't pose as Claude or ChatGPT to get round it.

## Routes

| | How | Gives | Cost and risk |
|---|---|---|---|
| **A. Research in Claude, copy in the app** | Ops research in Claude with the eRank plugin, using a prompt the app writes from the design's description, then paste the chosen tags and keywords into the app. The app writes the copy and saves it to Drive. | Copy in the app; eRank's data stays in Claude, one copy-paste per product. | 2–3 days. No grey areas. |
| **B. Claude on the server as the go-between** | The app runs Claude (the Agent SDK, headless) on the server, signed in to the owner's Claude account, which has the eRank plugin; it asks Claude to run the eRank tools and return the figures. | The keyword table in the app, as wished. | ½–1 day to see whether it works at all (Claude Code on the Mac gets the plugin, 14 Dec 2026; a headless Claude on the server, signed in that way, is unverified), then 4–5 days. Anthropic's Agent SDK docs ask apps to use an API key, not a Claude subscription's sign-in, unless Anthropic has approved it, and the plugin only comes with the sign-in, so it puts the owner's Claude account at risk; each lookup takes 10–30 s and counts against the Claude plan; a second model provider outside `engine/ai` (CLAUDE.md). Not recommended. |
| ~~C. eRank registers the app~~ | A client ID from eRank for the app's two return addresses. | The keyword table in the app, cleanly. | Ruled out by the owner (14 Dec 2026). |

**Recommended: A.**

## Build (route A)
1. **Listing panel on the product page.** A "Research in Claude" prompt, filled in from the design's description (themes, subject, style, colours, wallpaper or mural) and asking for 13 tags and the main keywords with eRank's figures, with a copy button. A box for what ops bring back: up to 13 tags, each checked for Etsy's 20 characters, and the main keywords.
2. **Listing copy.** The chat model, through the AI provider interface (HANDOVER §4.8), writes the Etsy title (at most 140 characters), description and 11 alt texts from the tags, keywords and design's description, with the ListingGen rules from the owner's "Wallpaper Listings v2" Claude project. All of it editable.
3. **Save** writes the copy to Drive with the images, as `listing.txt` in the product's folder; nothing before Save.
4. Tests (length limits, the prompt, the file on Save), HANDOVER updated, a short report.

## Needed from the owner
- The route.
- The ListingGen rules: the "Wallpaper Listings v2" project's instructions and files (they aren't in Drive).

## Done when
The owner runs 5 real products and keeps the tags and copy for at least 4 with light edits.

## References
- eRank AI Connector (server URL, setup): https://erank.com/ai-connector
- eRank MCP tools and allowances: https://help.erank.com/hc/erank-tools-you-can-use-with-the-mcp/
- eRank terms: https://erank.com/legal/terms-of-service
