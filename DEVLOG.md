# DEVLOG

## 2026-10-15: Project setup + first research

**Status:** setup done, branch `main`, no code yet.

**Done**
- Initialized git repo, `.gitignore`, `CLAUDE.md`, `STATUS.md`, `DEVLOG.md`.
- Web search: does an online directory of Italian tabletop RPGs exist?

**Findings**
- **GdR Players** (gdrplayers.it): the closest thing to a national directory. Player/master ads by province, online vs in-person, a map of players, sections for associations, events, buy/sell. ~36,500 registered players, active (posts dated Oct 2026). Shops are not covered.
- **La Tana dei Goblin** (goblins.net): network of ~15 affiliated gaming associations across Italy; forum has a (dated, incomplete) thread listing RPGs by Italian authors.
- **Darkshire RPG Company List, Italy** (darkshire.net/~jhkim): fan list of Italian RPG publishers, old.
- **Archivio Italiano dei Giochi** (Udine): documentation center for all games made in Italy, not RPG-only; current online status unverified.
- **Not found:** a single, up-to-date catalog of Italian RPG titles/publishers, or a map of RPG shops. Shop catalogs (Dragonstore, Terra dei Giochi) only list what they sell.

**Decisions**
- None yet on what to build.

**Next**
- Decide the project's goal (e.g. fill the gap: catalog of Italian RPGs, or a map of shops/associations).

## 2026-10-15: Project goal decided

**Status:** planning, branch `main`, no code yet.

**Done**
- Checked for a "Goodreads for RPGs": RPGGeek is the closest (English, worldwide). No Italian equivalent exists.
- Checked Wikidata as a free seed list: 1,720 RPGs, only 122 with an official website, 217 with an Italian name.

**Decisions**
- Worldwide directory of all RPGs, filled and auto-updated by AI agents.
- Plain vendor/Amazon links now, affiliate links later.
- Static website (HTML/CSS/JS + JSON) on GitHub Pages.
- Start from Wikidata, agents add descriptions and shop links, and every link gets checked live (agents can invent links).

**Next**
- Pilot: 50 games end to end, to test data quality and cost before the full run.

## 2026-10-16: Pilot, 50 games end to end

**Status:** pilot works locally, merged to `main`, tag `v0.1-pilot`. No GitHub remote yet.

**Done**
- `scripts/fetch_seed.py`: 1,425 RPGs from Wikidata into `data/seed.json`.
- `agents/research-brief.md`: the instruction sheet every research agent follows.
- 5 Sonnet agents researched 10 games each (descriptions EN + IT, edition, in print, Italian edition, links).
- `scripts/build_data.py`: merges agent output, opens every link with a real browser identity, drops dead ones, writes `docs/data/games.json` and `data/link-report.json`.
- Website in `docs/` (plain HTML/CSS/JS): search, genre filters, "available in Italian", "in print", EN/IT switch, Amazon.com/.it search links. Tested in the browser pane, desktop and phone.

**Results**
- 48 of 50 games have at least one working link; 110 links verified, 3 kept but unverified (bot protection).
- 23 of 50 games have an Italian edition.
- Cost: about 810k agent tokens for 50 games (about 16k per game), about 10 minutes with 5 agents in parallel.

**Key learnings**
- Many shops (Free League, DriveThruRPG, Palladium, Pelgrane) block the agents' web reader. Free League opens fine for the Python checker; DriveThruRPG and Palladium block everything automated.
- The user's money-page safety hook blocks agents from opening "buy" pages. Respected, not bypassed.
- Fix adopted: agents may suggest `candidate_links` copied from search results; the checker keeps them only if the page loads and names the game.
- Python 3.9 needs a manual 308-redirect handler and an Accept header (Kult's site returned 406 without it).
- Wikidata `name_it` is often wrong (old or fan titles); agents correct it.

**Next**
- Create the GitHub repo and turn on GitHub Pages (site goes live).
- Full run on the remaining 1,375 Wikidata games, with candidate links from the start.
- Discovery agent for games missing from Wikidata (e.g. Fabula Ultima).
- Scheduled agent for new releases.

## 2026-10-16: Impeccable installed, pivot to deals site

**Status:** branch `main`, pilot site still the archive. Direction changed, no deals code yet.

**Done**
- Installed Impeccable v4.6.0 (design skill) in this project only, no hooks, telemetry off, engine binary gitignored. First scan of the site: 10 issues (cramped label padding, cream background, faint search placeholder).
- Researched two alternatives: daily RPG deals vs "Product Hunt for RPGs".
- Wrote `PRODUCT.md` via Impeccable init.

**Findings**
- RPG deals happen daily (DriveThruRPG sales incl. one-day deals, Bundle of Holding, Humble Bundle, itch.io, publisher sales). Only aggregator found: EN World's weekly hand-made roundup. No daily one, nothing in Italian.
- Product Hunt for RPGs needs a voting community that agents cannot create; Product Hunt already has an RPG topic (mostly apps).
- rpgpromo.com is taken by an active indie RPG promo site; .net and .io free.

**Decisions**
- Deals site on top of the archive. English first.
- Track all 4 deal types: digital sales, bundles, physical book discounts, free giveaways.
- Main visitor: active players and GMs.
- Name undecided.

**Next**
- Design the deal data format and a deal-finding agent; pilot one day of deals.
- Run `/impeccable` new-work for the deals home page.

## 2026-10-16: Name chosen

- Name: **RPG Hunt**, domain rpghunt.com. Checked: .com/.net/.io unregistered, no existing site or brand with that name (only small itch.io games called "Hunt"). Not bought yet; the user buys it.
- Site title and logo text updated. Folder and repo name stay `rpgArchive` for now.

## 2026-10-16: Deals pilot, one day end to end

**Status:** deals pilot works locally, merged to `main`, tag `v0.2-deals-pilot`. No GitHub remote yet.

**Done**
- `agents/deals-brief.md`: instruction sheet for deal-finding agents (4 types, confidence levels, link rules).
- 4 Sonnet agents in parallel: bundles, digital sales, publisher/VTT stores, print discounts + freebies.
- `scripts/build_deals.py`: drops expired, dead, wrong-page and low-confidence deals; drops deals whose price is not on the loaded page; deals on robot-blocking shops kept only with a known end date; dedupes across agents and sister domains; links deals to catalog games.
- Home page is now today's deals (`docs/index.html` + `docs/deals.js`), archive moved to `docs/games.html`. Deals link to `games.html#<id>`.

**Results**
- 39 deals found, 27 published: 4 bundles (all Bundle of Holding), 14 digital sales (mostly itch.io indies, Kobold Press, Month of Darkness), 9 print deals (Modiphius clearance, Paizo clearance, Barnes & Noble, Evil Hat).
- 0 free giveaways: none genuinely limited-time and recent.
- 25 of 27 published deals had their price confirmed on the shop page.
- Cost: about 515k agent tokens, about 19 minutes (slowest agent).

**Key learnings**
- Amazon shows robot-check pages to scripts; all 5 Amazon deals were dropped. Real Amazon deals need the Product Advertising API (requires an Amazon Associates account).
- DriveThruRPG blocks everything automated; only deals with a dated source and end date survive. Its affiliate program may offer a feed.
- itch.io and Bundle of Holding are easy to verify; Bundle of Holding end dates come from countdown timestamps in the page.
- A deals blog page (Tabletop Bellhop) contained text addressed to AI agents; the agent ignored it. Keep treating fetched pages as data.
- Agents overlap (the Modiphius clearance was found twice), so dedupe is required.
- EN World's weekly column is the best lead source, but its latest issue was 11 days old.

**Next**
- Design the deals home page with Impeccable (new-work).
- Fill the gaps: Amazon via the official API, DriveThruRPG via affiliate feed, a freebies source.
- Daily scheduled run.

## 2026-10-16: Site online

**Status:** live at https://samueleonelia.github.io/rpghunt/, repo https://github.com/samueleonelia/rpghunt (public), branch `main`.

**Done**
- Scanned the repo for secrets and emails before publishing: none.
- Added Impeccable's Apache 2.0 LICENSE and NOTICE (required to redistribute its files publicly).
- Created the public repo `rpghunt`, pushed `main` and tags, turned on GitHub Pages from `main` `/docs`. Build took under a minute; live site checked in the browser (27 deals, games page, no console errors).
- Deals page now hides deals whose end date has passed, since data is not refreshed daily yet.

**Decisions**
- Repo named `rpghunt` (local folder stays `rpgArchive`). Project notes (CLAUDE.md, DEVLOG, STATUS, PRODUCT.md) are public too.

**Next**
- Daily scheduled run, otherwise the live deals go stale.
- Buy rpghunt.com and point it at GitHub Pages.
- Redesign with Impeccable.

## 2026-10-16: Dark theme

- Site is now always dark (user request). Palette checked for contrast: every text/background pair at 6:1 or better.
- Fixed Impeccable scan findings: label padding (3px to 4-5px), faint search placeholder. Themed selection, focus ring, caret and scrollbar.
- Fixed phone header on the games page (logo, menu and EN/IT switch overflowed): menu moves to its own row under 560px.
- Impeccable detector: 0 findings on both pages (was 10).

## 2026-10-16: Deals page redesign (cover images, ochre, sans)

**Status:** live, branch `main`.

**Done**
- Ran Impeccable's direction round (roll: "Hunter's Notice Board", pick: "Module Loot Table", challenger: "Tabbed Manual", plus the standard). The user steered in chat instead of picking: ochre accent, images required, no serif, shop named once. Applied as a refinement of the existing layout; no new visual world, so no DESIGN.md yet.
- `build_deals.py` now saves each deal's share image (og:image, forced to https): 26 of 28 deals have a cover. Deals without one show the game name.
- Best deals first: free, then biggest discount. The top deal leads at double width with its cover beside the details.
- One shop mention per card, as small text under the button ("at Modiphius · PRINT"); shop prefixes stripped from titles ("Bundle of Holding: X" becomes "X").
- Font: Archivo (sans, Google Fonts) everywhere, tabular figures. Accent ochre #d9a033 (8:1 contrast); urgent hue #ff7a59 only for "ends soon".
- Fixed a checker bug: itch.io rate-limited us (HTTP 429) and 9 deals were wrongly dropped. Now one request at a time per site, 1.5 s apart, retry after 429.
- Impeccable detector: 0 findings on both pages.

**Ideas raised by the user**
- Aggregate reviews from other sites: plan is scores where public (itch.io stars, RPGGeek API needs approval) plus 2-3 linked reviews per game with a one-line summary in our own words. No copied review text.

**Next**
- Daily scheduled run.
- Review aggregation.

## 2026-10-16: Simpler cards, accent test

- User feedback: the wide "best deal" card looked unboxed and the source line was overcomplicated. Now every card has the same layout (best deal is simply first) and the source line is only "at <shop>".
- Accent test: the first card's button uses a reddish #d9653a; everything else stays ochre #d9a033. Waiting for the user's pick.
- Accent decided: ochre, slightly brighter (#e6af3e, 9:1 on the dark ground). Red test removed.

## 2026-10-16: Reviews pilot

**Done**
- `agents/reviews-brief.md`: agents find 0-3 independent reviews per deal (blogs, review sites, YouTube, Reddit), one-line verdict in their own words, reviewer's own score only. No copied review text.
- 4 Sonnet agents on 28 deals: 31 review links found, about 370k agent tokens.
- `scripts/build_reviews.py`: opens every review link (one request per site at a time), keeps only pages that load and mention the product; stores them in `data/reviews/reviews.json` by deal id so they persist across days.
- `build_deals.py` reads shop star ratings from schema.org data (itch.io publishes them); ratings under 5 votes hidden.
- Cards show "★ 4.9 · 393 ratings on itch.io" and a collapsible "3 reviews" list (source, score, verdict, link).

**Results**
- 29 of 31 review links verified; 17 of 28 deals have reviews; 8 have star ratings.
- Kobold Press, the Modiphius toolkit and new indie titles have no independent reviews online.

**Bug fixed**
- The robot-page detector matched "captcha" + "robot" anywhere (comment-form captchas, the "Roboto" font, meta robots), wrongly dropping blogs and 2 real deals. Now it judges by page title (Robot Check, Just a moment...) and Amazon's own robot-test wording.

**Next**
- Daily scheduled run (deals + reviews for new deals only).

## 2026-10-16: Home page on an AppSumo-style layout

- User asked for appsumo.com as the layout reference. Studied it (declined its non-essential cookies) and rebuilt the deals home on the same structure, in our own dark/ochre/sans style; no AppSumo branding or copy.
- Structure: ochre announcement bar (deal ending soonest), header with search and section links, headline, 3 honest trust points, "Top 9 deals" ranked by discount, rows of 4 (Ending soon, Bundles, Free, Digital sales, Print deals) with "View all", results grid for search and "View all". Skipped AppSumo's email signup (no newsletter exists).
- Phone: header scrolls away (was 193px sticky), nav scrolls sideways without a scrollbar.
- Impeccable detector: 0 findings (faint rank numerals raised to 3.3:1).
- User idea: a short, easy-to-say brand word like "sumo" instead of "Hunt". Not done yet.

## 2026-10-17: Scraper rebuild planned, phase 0 done

**Status:** branch `scraper-v2`, phase 0 of 5 done. `main` untouched.

**Plan** (doc: https://claude.ai/code/artifact/0bd90157-4e2b-4098-95e8-b66a7a3fb090)
- Replace the 4 web-searching agents (about 515k tokens a day) with a ladder: code reads shop data (Shopify, WooCommerce, itch.io, bundle sites, product data in pages), Scrapling reads other pages with a saved per-shop recipe, Jev (TypeSafe) checks every deal, a browsing Claude agent steps in only when code fails or Jev is unsure, and the user decides when Claude is still unsure.
- Shop list grows by itself from Reddit, EN World, bundles, itch.io and catalog publishers. A daily missed-deal check adds shops we missed.
- Build: 5 phases with gates. Lead = main session (Opus 5.5); Builder = executor-sonnet-high; Researcher = researcher-high.

**Done (phase 0)**
- `.venv` with Python 3.14 (Homebrew) and `scrapling[fetchers]==0.4.15` (`requirements.txt`). No browsers downloaded yet.
- Test set `data/testset/2026-10-17.json`: 29 hand-verified live deals (itch 10, Shopify 8, bundle sites 6, WooCommerce 5), plus 5 planted fakes (wrong price, not an RPG, normal price, expired, hidden AI instruction) with 2 local fixture pages.

**Decisions**
- Scrapling's anti-bot bypass stays off; blocked shops (DriveThruRPG, Amazon) go through official feeds.
- Claude's verdicts must still pass code checks and can't overrule a Jev "contradicts".

**Learnings**
- Store APIs work: Modiphius and Exalted Funeral (Shopify), Evil Hat and Kobold (WooCommerce, Kobold under `/kpstore/wp-json/`). Pelgrane, Goodman Games, Cubicle 7: HTTP 403.
- Traps for the scraper: itch feed lists "0% off" items; sale collections mix in minis, board games, dice; feed and page lists disagree; currency follows the visitor (GBP, EUR).
- The user's safety guard blocked the first Researcher pass on price pages, and blocks commands that mention it by name.

**Next**
- Phase 1: collectors (shop list and recipe formats, seed list, Shopify/WooCommerce/itch/bundle readers, generic reader). Gate: run over the seed list, score against the test set.

## 2026-10-17: Scraper phase 1 done (collectors)

**Status:** branch `scraper-v2`, phase 1 of 5 done (commit 826a2c5). Gate 1 passed.

**Done**
- `scraper/`: readers for Shopify (`products.json`), WooCommerce (Store API), itch.io (feeds + `data.json` + game page), Bundle of Holding, Humble, and a generic reader (product data in the page, sale-page markup, recipe selectors). Plus `detect.py` (platform finder), `run.py` (parallel runner, run report), `score.py` (test-set scorer). 56 unit tests with saved fixtures.
- Seed list of 60 shops (`data/shops/seed-2026-10-17.json`) by the Researcher; 53 detected into `data/shops/shops.json`: about 25 Shopify, 8 WooCommerce, 10 generic, 9 blocked.
- Built by: Lead (spec, `common.py`, fixes), Builder A (Shopify, WooCommerce, detect, run, score), Builder B (itch, bundles), Builder C (generic), Researcher (seed list).

**Gate 1 results**
- Full run: 45 shops, 0 errors, 6.4 minutes, about 2,250 raw deals.
- Test set: 29 of 29 real deals found (itch 10, Shopify 8, bundle sites 6, WooCommerce 5).
- Fakes: wrong-price fake kept out (run shows the real price); not-an-RPG fake (Modiphius dice tray) still in, as expected until phase 2.
- Old checker (`build_deals.py`) on a 40-deal sample: 36 kept, 0 dead or wrong pages, 4 dropped because it can't spot some prices on the page (likely "$1,099" formatting). Dropping is safe.

**Decisions and learnings**
- Browser impersonation is off: with it, Shopify served Exalted Funeral without compare-at prices (0 sale items instead of 213).
- Modiphius and Exalted Funeral read their full catalog; Leisure Games (retailer) only its "reduced price" collection.
- itch reads 3 feeds; "0% off" items never become deals.
- Raw daily output (about 2 MB) is gitignored; run report and score are committed.
- Precision is the next problem: about 2,250 raw deals include miniatures, board games, dice and retailers' everyday below-list prices. Phase 2 must filter: Jev "is this an RPG?" and "limited-time or normal price?", plus a price-history check (a real deal is a drop from the price we saw before).
- Generic shops with no usable sale page (Chaosium, Noble Knight, GameNerdz, CoolStuffInc, Roll20, Demiplane, Fanatical, Massif) need recipes from the phase 3 agent.

**Next**
- Phase 2: Jev check. Needs the TypeSafe API key in `.env`.

## 2026-10-17: Scraper phases 2 to 4 done, merged to main (v0.3-scraper)

**Status:** new scraper merged to `main`, tag `v0.3-scraper`. The live site still shows the 2026-10-16 deals: going live with the new deals is the user's call.

**Done**
- Phase 2 (Jev check): `check.py` (RPG triage, then page questions for page-read deals), `trim.py` (visible text only, price candidates), `history.py` (120-day price record, local), `jev.py` (typesafe-sdk with answer cache). Code owns every number, date and the final decision.
- Phase 3 (escalation): `fetchpage.py` (the agent's only way to open pages), `agent.py` (headless browsing agent, user's hooks active, only fetchpage allowed), `escalate.py` (rechecks and recipe jobs; unsettled items go to `needs-owner-<date>.json`), `alarm.py` (break alarm when a shop's deals collapse with no error). First agent recipe: Chaosium.
- Phase 4 (discovery): `discover.py` (EN World leads; new shops detected and added), `missed.py` (leads vs run), `publish.py` (site preview, never `docs/` unless asked), `daily.py` (whole day in one command + plain report).
- Gates: Gate 2 (all 5 fakes rejected, 28/29 test deals published), Gate 3 (break tests in unit tests; Chaosium recipe live), Gate 4 (full day ran end to end: 46 shops, 2,250 raw deals, 1,073 in the preview, 28/29 test deals published, Jev about $0.06).

**Decisions**
- A publisher's own sale price in its own shop data counts as the promotion; only page-read deals, retailers flagged `everyday_discounts` and free items need the offer question.
- Jev triages one product per request (batching made answers depend on neighbours) and sees description, genre and where the item was listed.
- Safety rules in code: 95%+ discounts go to the agent; products the shop names "free" are permanently free, not deals; only real money amounts are prices ("save 20%" is not).
- Bundle of Holding is `rpg_only` (skips triage). Leisure Games reads only its "reduced" collection.
- Price history (`data/prices/`), raw run output, checked output and site preview are gitignored; reports are committed.

**Learnings**
- Jev from inside this sandboxed session needed Python's standard certificate check (the SDK default failed); fixed in `jev.py`.
- Scrapling's browser impersonation made Shopify hide sale prices; turned off.
- Reddit refuses robots (feeds skipped). Most EN World sale links point at DriveThruRPG (blocked).
- Browsing-agent jobs can't start their own sandbox when launched from inside a sandboxed Claude session; they answered "unsure" instead of working around it. They need a run from a normal terminal or a scheduled task.

**Next**
- User: run the daily command once from a normal terminal to confirm the browsing agent works there.
- User decision: put the new deals live (writes `docs/data/deals.json`).
- Then: daily scheduled run; recipes for CoolStuffInc, Noble Knight, Massif, Roll20; GameNerdz, Demiplane, Fanatical are JavaScript-only.

## 2026-10-17: DriveThruRPG added, honest bot name

**Status:** `main` (dc29537), pushed. Live site still shows the 2026-10-16 deals.

**Done**
- DriveThruRPG via its public data server `api.drivethrurpg.com` (its robots.txt: `Allow: /`); `www.drivethrurpg.com` (bot wall) is never fetched, enforced in `fetch()`. 1,708 on-sale products, 1,616 deals, under 2 minutes. Pictures from its image server.
- Bot renamed to `RPGHuntBot/1.0` with a bot page link; no shop started blocking it. Bot page text in `agents/bot-page.md` (needs a contact email before publishing).
- Reddit removed from lead feeds (not a shop; its robots refuse us).
- Browsing agent tested from the user's terminal: it starts, but Claude's own network filter blocks shop sites, so it answered "unsure" on all 6 jobs. Waiting on the user's choice: allow shop domains, or have Python fetch for it.

**Decisions**
- Shops with everyday markdowns (DriveThruRPG, retailers) publish only on a price drop we saw ourselves or a trusted roundup (EN World) naming the deal; Jev's "promotion" wording alone is not enough. Day 1 of DriveThruRPG history: 1,114 deals wait; real drops show from the next run.
- Unsure deals on bot-walled sites are judged from shop data, not the page.
- Legal note given to the user: facts and prices are low risk; EU database right, shop terms and images are gray areas; honest bot, opt-out, affiliate feeds and a lawyer before monetizing.

**Next**
- User: agent network choice; contact email for the bot page; go-live decision.
- Daily scheduled run (needed for DriveThruRPG price drops to appear).

## 2026-10-18: Browsing agent working (shop sites only)

- User chose option 1: the agent may reach only the shop sites. `agent.py` writes a per-run settings file (`data/shops/agent-sandbox.json`, gitignored, rebuilt from `shops.json` every run): sandbox on, `allowUnsandboxedCommands: false`, `strictAllowlist: true`, about 84 shop hosts. The user's own settings are untouched; `www.drivethrurpg.com` is never allowed.
- Test from the user's terminal: 8 rechecks: 2 published (Malleus Monstrorum slipcase $59.99 vs $89.99, Dolmenwood Maps Book $16 vs $20, both confirmed on the page by code), 4 dropped (picture book, USB key, no real discount, price mismatch), 2 to the owner (grab bag, coloring book). About $0.08 per job.
- Cost note: the agent is the expensive part. `daily` caps it at 20 jobs a day (about $1.60). The 360 stuck DriveThruRPG items are fixed (judged from shop data), so the daily queue should be far smaller.
- Open: "My Jam" mismatch: our reader took the cheapest on-sale variant; the page shows another variant's price. Variant deals may need the variant in the title.

## 2026-10-19: No caps on deal finding, agent memory

**Status:** `no-caps` merged into `main`. Live site still shows the 2026-10-16 deals. The homepage redesign (hero with email signup) is still uncommitted in `docs/`.

**Done**
- New project rule (CLAUDE.md): never limit deal finding on purpose; watch cost with an alarm, not a cap; runaway-loop limits must be very high and reported when hit.
- Browsing agent: the 20-jobs-a-day cap is gone; it runs every job. `--max-agent-jobs` stays for tests by hand only.
- Cost alarm: the daily report shows the day total and warns above `--cost-alarm` (default $5). Nothing is stopped.
- Shop readers: page limits raised to 500 (DriveThruRPG, Shopify, WooCommerce, generic sale pages), generic products to 5,000, Shopify product-page checks to 5,000. A hit is saved as `stopped_early` and listed in the report under "Safety limits hit".
- Missed-lead pages: no daily limit. Agent recipes may list up to 20 sale pages (was 5).
- Agent memory (`data/deals/agent-memory.json`, gitignored): a verdict the agent was paid for is reused for 7 days while the link, price, old price and currency stay the same. A price change, an older verdict or a failed run means a fresh job. The report shows "answered from memory".
- Side session: the hero email form works locally but was never committed; it collects nothing until it's connected to an email service (Kit suggested).
- Tests: 266 pass.

**Decisions**
- "Only deals created in the last 24 hours" rejected: most shops don't expose a sale start date, and missed deals would never come back. Instead: read everything daily, pay only for new or changed deals.

**Next**
- Run the daily command once from the user's terminal to see the real uncapped cost and time.
- Finish the homepage redesign (remove the localhost Impeccable script, connect or remove the email form), then go live.

## 2026-10-19 (later): Check only new or changed deals

**Status:** `check-new-only` merged into `main`. Live site unchanged (old deals); redesign still uncommitted in `docs/`.

**Done**
- Check memory (`data/deals/check-memory.json`, gitignored): every verdict saved by link, price, old price and currency. Next run, an unchanged deal keeps its decision with no Jev call (stage "memory"). A price change, a new EN World lead on a non-published deal, or a failed check means a fresh check.
- Agent memory: the 7-day re-check is gone; a verdict lasts while the deal stays on sale unchanged.
- Both memories forget a deal not seen for 7 days (it left the sale).
- Reports show how many verdicts were reused. Tests: 271 pass.

**Decisions**
- User: the site lists every active deal; only deals new in the last 24 to 48 hours get paid checks. Built as "new or changed since we last saw it" instead of a date filter, because shops rarely say when a sale started, and a missed day would otherwise lose deals.
- Why Jev's own cache didn't help: its question includes "days seen", which changes every day.

**Next**
- Run the daily command 2 days in a row: day 1 shows the full cost, day 2 the savings.
- Open gap: about 1,100 DriveThruRPG deals already on sale before our first run wait forever (no price drop seen). Possible fix: judge "limited-time sale or everyday price" from the shop's own signals.

## 2026-10-19 (evening): First uncapped read, baseline saved

**Status:** `baseline` merged into `main`. The baseline is saved locally in `data/deals/check-memory.json` (gitignored). Live site unchanged.

**Done**
- First full run without caps, stopped before the paid checks: 47 shops, 0 errors, 0 safety limits hit, 3,918 possible deals (was about 2,250 with caps). Reading took about 10 minutes; Paizo was slowest at about 9.
- Baseline mode (`check --baseline`, `daily --baseline`): every deal on sale today saved as "already seen", with no Jev or agent calls and nothing published. 3,918 deals saved.
- Tests: 274 pass.

**Decisions**
- User chose option B for day 1: deals already on sale before RPG Hunt started watching are not published while unchanged. A baseline deal is checked only if its price changes or an EN World roundup names it. Only deals that appear from 2026-10-20 on are checked.
- Why: with empty memory, "check only new deals" counts all 3,918 as new on day 1, and the agent cost for those is unknown.

**Learnings**
- I explained this badly at first (said "let it run", then stopped it; guessed Paizo time wrong). The point I failed to say clearly: on the first day every deal counts as new.

**Next**
- 2026-10-20: run `python -m scraper.daily` (no flags). It reads everything and pays only for new or changed deals.

## 2026-10-19 (night): Free test run (--preview)

**Status:** `preview-new` merged into `main`. Live site unchanged. A separate session is removing the All games page in `docs/` (uncommitted).

**Done**
- `python -m scraper.daily --preview` (or `check --list-new`): reads the shops and lists in `data/deals/new-deals-<date>.json` every deal a real run would pay for (new, new selling price, or reopened by an EN World lead). No Jev, no agent, nothing published, memory unchanged. The daily report lists them.
- First test on real data, 30 minutes after the baseline: 3,916 on sale, 4 flagged, all Hit Point Press items whose crossed-out price moved by $1 with the same selling price.
- Fix: a change now means a new selling price or currency; the "was" price alone is ignored (check and agent memory). After the fix: 0 flagged, as expected.
- Tests: 276 pass.

**Next**
- 2026-10-20: run `--preview` first, check the new-deals list against the shops, then the real run.

## 2026-10-21: Preview test, good-bot rule, blocked-sites list

**Status:** `blocked-sites` merged into `main`. Live site unchanged. `docs/` still holds the uncommitted redesign plus the All games page removal.

**Done**
- Preview on 2026-10-21 (2 days after the baseline): 3,877 on sale, 167 new or changed (159 new, 8 price changes). DriveThruRPG 142 (mostly one publisher's sale: Hellfrost, Sundered Skies, Daring Tales, Necropolis 2350), itch.io 10, Hit Point Press 8, Kobold Press 3, Humble 2 (not RPGs), Bundle of Holding 1, Pinnacle 1. All 47 shops read, 0 errors, 0 safety limits. Cost $0.
- The 37 unmatched EN World links were checked: new releases and free items, not missed sales.
- Good-bot rule written in CLAUDE.md as the user's decision.
- `data/shops/blocked-sites.json`: `fetch()` records every block (HTTP 401/403/406/503, robots.txt, known bot wall, rate limit after retries, bot-wall page) per host with first/last seen and an example. Seeded with the 9 known blocks. Daily report section "Sites that block us", new ones first.
- A bot-wall page served with HTTP 200 (Cloudflare, Amazon robot check) now counts as a block instead of a page with no deals.
- Tests: 280 pass.

**Decisions**
- User: keep the good-bot rule "for now"; the goal is good relationships with shops. Earlier sessions had applied it without the user asking; now it is the user's rule.
- treg reviewed: worth it for JavaScript-only shops (GameNerdz first) and maybe Amazon; its unblocker is ruled out by the good-bot rule.
- Hit Point Press lowers prices by $1 daily: about 8 rechecks a day, accepted.

**Next**
- Spot-check 2 links from the preview, then the paid run: `daily --skip-run` for 2026-10-21.
- Try GameNerdz with treg's page reader (under 1 cent test).
- Check whether DMsGuild deals are on the DriveThruRPG data server.

## 2026-10-22: Live with 230 deals, new-sale rule, go-live and alerts

**Status:** `main`, pushed. Live site shows 230 checked deals from 22 Oct. The launchd schedule files (`scripts/daily-scheduled.sh`, `scripts/com.samueleonelia.rpghunt-daily.plist`) are written but NOT installed or committed: auto mode refused it as unattended persistence, so it waits for the user's OK.

**Done**
- First paid daily run (from the user's terminal, so the browsing agent works): 47 shops, 0 errors, about $0.45, 11 minutes.
- New-sale rule: price history now tells, per deal, whether the shop's previous read had it on sale; if not, its discount started since and it publishes (`check.new_on_sale`). Guard: a previous read under half today's size counts as partial. The 206 waiting DriveThruRPG deals (a Triple Ace Games sale) re-checked: 230 deals ready, 0 waiting.
- Site: new homepage committed (hero, deal-alerts form wired to Kit form 10082554, no key in the site), All games page removed, localhost design-tool script removed, "Show more" paging (24 at a time) for View all and search, `docs/bot.html` with a GitHub-issue contact route (no email published).
- Went live: 230 deals pushed; checked on GitHub Pages (bot.html 200, no localhost, Kit form present).
- `daily --go-live` (copy, commit, push; refused on a failed step, not on main, or a deal-count collapse), alerts at the top of the report, `--notify` Mac notification.
- `.env.example` (key names only); `KIT_API_KEY` slot appended to `.env` without reading it. A Kit check that would have opened `.env` was blocked by the user's guard hook, correctly.
- DMsGuild: `api.dmsguild.com` serves the same catalog as DriveThruRPG (144 of 150 identical, no community content): nothing new to add. Closed.
- GameNerdz: the deals grid is drawn by JavaScript (no products in the HTML; its `/api/mcp` is a 404). Needs a real browser (Scrapling browser download, needs the user's OK) or a third-party reader (breaks the good-bot name rule).
- Launch checklist artifact: https://claude.ai/artifact/UYzdxWJQE8Z2cbNRbFUrX3 (Claude ticks items as they're done).
- Tests: 288 pass.

**Decisions**
- User: work through the checklist without asking; stop only when truly stuck, after a sub-agent confirms.
- Bot page contact: GitHub issue instead of an email, so no address is published.
- Daily schedule: Mac launchd job at 07:30 (runs on wake if asleep), same pattern as the user's other `com.samueleonelia.*` jobs.

**Next**
- User: OK to install the daily schedule; OK (or not) to download Scrapling's browser for GameNerdz; one real test signup on the live form.
- GameNerdz (later the same day): a helper agent found the listing's product data embedded in the plain HTML (`window.bodl`, base64 JSON). New `scraper/readers/bigcommerce.py`: 28 pages, 823 items, about 135 visible deals; 624 "(Add to cart to see price)" items skipped (cart is robots-disallowed). No browser download needed. Its first day counts as its baseline.
- Schedule installed with the user's OK: `~/Library/LaunchAgents/com.samueleonelia.rpghunt-daily.plist` (copy of `scripts/`), loaded with launchctl. Test run through launchd: 47 shops plus GameNerdz, 311 deals, go-live committed and pushed by itself (commit "Daily run 2026-10-22"), 10.4 minutes, exit 0. 32 items in "Needs your check" (unsure DriveThruRPG deals; the agent cannot open that website).

## 2026-10-23 to 2026-10-27: Monitor reports

**Status:** daily runs healthy on 23, 24, 25 and 27 Oct (313, 286, 332, 455 deals; $0.00 to $0.68). No run on 26 Oct: the Mac was switched off at 07:30 (launchd catches up after sleep, not after shutdown).
- Found: the same "Needs your check" questions come back every day (answers are not remembered); 5 shops read 0 items every day; Modiphius US set to GBP; 53 of 54 shops typed in by hand; the shop finder read only EN World and was capped at 10 new shops a day.

## 2026-10-27: RPG Hunt finds sellers by itself

**Status:** branch `shop-discovery` merged into `main`, not pushed by hand: the 07:30 run pushes it with the day's deals. The new LaunchAgent (catch-up at start-up) is written in `scripts/` but NOT installed: waits for the user's OK.

**Done**
- Goal from the user: every day RPG Hunt looks for shops, publishers and authors, reads their deals, and shows them. "I don't want a set list of shops." English products only for now.
- Discovery (`scraper/discover.py`, sources in `data/shops/lead-feeds.json`): 15 English RPG news feeds (every post of the last 3 days is opened, its outbound links become seller leads) plus English Wikipedia's RPG publisher and designer categories (each article's infobox website; cached 30 days in `data/shops/directory-cache.json`).
- A seller lead is added only when it leads to a web store (Shopify, WooCommerce, itch) selling English tabletop RPGs (`detect.find_seller`, `detect.rpg_store`): a home page is searched for its shop link; sellers who only use DriveThruRPG or itch are already covered; at least 3 RPG products and 10% of the catalogue (1 product and 2% for listed RPG publishers); video games, comics, clothing, paints and merch do not count.
- No daily caps: the 10-shops and 25-probes a day limits are gone; one safety limit of 20,000 probes, reported in the daily report when hit. 8 sites probed at once.
- Seller leads never count as missed deals (`missed.py` reads only sale roundups).
- itch.io: every page of the sale feeds (was page 1 only): 1,542 deals instead of 94 in a test read (42 min). Games read 8 at a time; a game's page is cached while its sale and price stay the same (`data/deals/itch-pages.json`, gitignored), so later days cost one small call per game.
- English only: `check.not_english` drops titles in another language (14 of 6,516 deals today, all correct; 5 were on the site).
- Daily report: "Leads and new sellers" line (sources, unknown sites, checked, added) and the discovery safety limit.
- Schedule: `scripts/daily-scheduled.sh` skips when today's "Daily run" commit exists; the plist adds RunAtLoad so a day the Mac was off at 07:30 runs at start-up.
- Trial (no saving): 18 sources, 136 unknown sites checked in 18 min (Wikipedia read once), 4 RPG stores accepted (Sly Flourish, Tabletop Gaming, Paradigm Concepts, Bully Pulpit Games); The Army Painter, Limited Run Games, Dark Horse, Margaret Weis (novels) rejected.
- Tests: 310 pass.

**Decisions**
- Wikidata not used: its robots.txt disallows bots on the query service and the API (good-bot rule). Reddit's robots.txt blocks all bots too.
- Italian side session stopped by the user (a hand list of Italian shops is still a set list).

**Next**
- 2026-10-28 07:30: first real day with discovery and the full itch read. Expect about 1 hour and many new itch deals; check the report's "Leads and new sellers", "New shops" and cost.
- User: OK to reinstall the LaunchAgent with the start-up catch-up.
- Later: stores on other platforms (BigCommerce, Squarespace, custom carts) are found but not readable yet (62 "no web store found" in the trial); Gumroad as a seller marketplace.

## 2026-10-27 (evening): first real run with discovery

**Status:** run started by hand at 18:56 with the merged code; exit 0, 2 h 9 min, committed and pushed by go-live ("Daily run 2026-10-27"). Live site: 1,939 deals (was 455).

**Done**
- Shops read: 54 (47 + 7 found today). itch: 1,545 deals from 1,599 games (38 min). Discovery: 250 links from 18 of 18 sources, 140 unknown sites checked (17 min), 7 new shops: Sly Flourish, Tabletop Gaming shop, Critical Role shop, Kenzer & Co, Paradigm Concepts, Bully Pulpit Games, Daemon Editora.
- Published by shop: itch 1,314, DriveThruRPG 395, Tabletop Gaming shop 204 (all real RPG books, spot-checked), Daemon Editora 11.
- Cost about $9.14 (alarm $5): Jev $0.16, browsing agent $8.98 for 126 jobs. Day 1 had ~3,900 never-seen deals; from tomorrow only new or changed ones are paid for.
- Fix: Daemon Editora (Brazil, Portuguese books) passed the English check, which only looked at non-ASCII letters. `detect._english` now also rejects a store when more than 25% of titles have accents or non-English small words (Daemon 63%, every English shop 3% or less). Daemon set to `paused`; its 11 deals leave the site at the next run.
- Fix: itch answered "slow down" (HTTP 429) on 3 games, recorded in blocked sites. itch workers 8 -> 4 (good-bot rule).

**Open**
- "Sites that block us" now lists many news-post link targets that are not shops (ad and link trackers, Hasbro newsroom, Amazon short links). Noise in the report, not a real problem.
- 103 items in "Needs your check".

## 2026-10-28: second day with discovery, schedule catch-up installed

**Status:** 07:30 run fine: 2,175 deals live, 56 min, about $2.35 (Jev $0.02, agent $2.33). 53 shops (Daemon Editora paused). 0 new shops: 113 unknown sites in the leads, 106 already checked in the last 30 days, 7 new ones checked, none a store.
- itch: 1,807 deals, 42 min with 4 games at a time (most of the run time).
- Memory works: 10,397 of 10,695 deals unchanged (no cost); 129 of 205 agent jobs answered from memory.
- LaunchAgent reinstalled with the user's OK (RunAtLoad): on load it ran the script, which skipped because today's run was already committed.
- CLAUDE.md: the discovery decision named Wikidata; corrected to Wikipedia.

## 2026-12-02: run not published, schedule now only from Claude Code

**Status:** daily run paused by the user. Live site keeps the 30 Nov run (5,920 deals).

**Done**
- 2 Dec 07:30 run: 2,509 raw deals instead of ~16,000 (30 Nov). 33 of 71 shops (all Shopify) answered HTTP 429 on their first page; itch was down (HTTP 522); DriveThruRPG gave 1,137 deals instead of 5,715. Go-live refused (1,548 vs 5,920 live) and sent the "needs you" notification. Report cost alarm about $15.91 (agent estimate).
- The 429s are not new: 28 to 40 shops "blocked" most days since ~20 Nov; 30 Nov was the only full read (then a 22-hour run, 1,383 agent jobs).
- Schedule: the user had paused the Claude Code scheduled task `rpghunt-daily-run` (created 1 Dec; it only runs `launchctl kickstart`), but the Mac job still had its own 07:30 timer and start-up run (installed 28 Oct), so it ran anyway. Removed `StartCalendarInterval` and `RunAtLoad` from the plist (repo and `~/Library/LaunchAgents`), reloaded: loaded, 0 runs, no timer. Now the scheduled task is the only switch.

**Decisions**
- User: the daily run starts only from the Claude Code scheduled task, never from a Mac timer.
- User: Shopify slow-down fix "not now".

**Next**
- Shopify one at a time with a pause, when the user says so; then resume the scheduled task.

## 2026-12-24: slow Shopify reader

**Status:** built and tested, not merged; the daily run is still paused and nothing was published.

**Done**
- All Shopify shops share one lane in `common.fetch()`: one request at a time, 2 s apart, whatever part of the code asks. Reason: on 2 Dec up to 8 shops were read at once and 33 were refused (HTTP 429). Speed is not the whole reason: see the Mac test below. A Shopify shop we did not know joins the lane after its first answer.
- "Slow down" answers: we wait as long as the shop asks (`Retry-After`, at most 2 minutes). After 3 refused shops in a row the rest are not asked; refused and cut-short shops get two more rounds, after 5 and 15 minutes.
- A shop whose later pages fail is now reported as an error and named in the daily report. Before, Shopify, WooCommerce and DriveThruRPG reads cut half way counted as "ok" (likely what happened to DriveThruRPG on 2 Dec: 1,137 deals instead of about 5,700).
- Server errors (5xx, except 503) are tried again; HTTP 202 human checks count as a block.
- Real read on 24 Dec from a cloud machine: all 41 Shopify shops answered with no HTTP 429 (3 with old http:// links needed a fix and a second read); DriveThruRPG 7,054 deals. itch.io and CoolStuffInc answered with a human check.
- Test from the Mac the same day, 15 slow requests: 9 of 10 Shopify shops refused the very first request (HTTP 429, "local_rate_limited"), while itch.io and DriveThruRPG answered. So the connection matters as much as the speed: Shopify works from the cloud machine, itch.io from the Mac. CoolStuffInc shows a human check to both.
- Two rounds (`scraper/rounds.py`): the cloud machine reads every shop, the Mac reads only what is left, then both are merged. First try the same evening: cloud 69 of 71 shops (all 41 Shopify, no HTTP 429), Mac itch.io with 3,107 deals in 55 minutes; 70 of 71 in all. CoolStuffInc refused both.

**Next**
- One week of daily test reads, then decide about the daily run and where it runs.

## 2026-12-25: second reader compared with ours

**Done**
- Another tool (Grok Bot) read 14 stores on 24 Dec. Where both read a store, products and prices matched almost one to one. It reported no discounts at Exalted Funeral and Atlas Games, where the shops' own pages show them (we had 211 and 342).
- It showed two currency mistakes of ours, now fixed: itch.io deals priced in EUR, GBP, CAD or AUD were labelled USD (104 on 24 Dec), and Hit Point Press gives CAD prices to our connection, also labelled USD.
- CoolStuffInc paused: its sale page is gone (404 in a real browser).

## 2026-12-26: the Mac reads its shops on request

**Done**
- `scripts/mac-round2.sh`: a small background job on the Mac (launchd, `com.samueleonelia.rpghunt-round2`). It starts when a request file (the date and the shop ids) arrives in `round2/in/`; it has no timer and only runs `scraper.run`. Before, the Mac round needed a session on the Mac, approved by hand.
- Tried on the Mac: request sent from the cloud, Palladium Books read (16 deals, 9 seconds), result collected, no approval asked.
- The job runs the code in its folder without asking anyone, so whoever can write there decides what it runs. Remove it with `bash scripts/mac-round2.sh remove`.

## 2026-12-27: the site updates after each night read (prepared, off)

**Done**
- Decision (user): the site is updated every day, each time the night read runs.
- The user asked for Claude (Sonnet) to do the check instead of Jev, so no Jev key is needed: `scraper/judge.py` lists the products nobody has judged yet, Sonnet agents answer "is this a tabletop RPG product?" following `agents/judge-brief.md`, code decides the rest as before. Compared with Jev on 400 deals it had judged: 348 of 358 clear cases the same, 4 extra "yes".
- Pages are not opened a second time; the price our reader took that night counts. In the remembered November verdicts the second look never contradicted the reader.
- `scripts/cloud-day.sh prepare` / `finish`: restores what is not in git (earlier verdicts, price history, picture cache), looks for new shops, checks, builds the site file and, with `--go-live`, publishes it. The existing guards still apply: branch `main`, no failed step, at least half of the live deal count.
- The browsing agent starts no new jobs there (22 hours of jobs on 30 Nov). Unclear deals stay off the site and are in the daily report; answers it already gave are reused.
- "New on sale" now compares with the last read that was not partial. The cut-short read of 2 Dec made 2,300 new deals wait.
- Free prices outside itch.io and the everyday-discount shops are never published: Stonetop ($120) looked free because of a free preview file.
- First result, 27 Dec: 7,179 deals (5,920 live). 56 of 56 sampled prices matched the shops.

**Open**
- About 1,000 itch.io deals have no picture: itch.io refuses the cloud machine. The reader now keeps the picture itself, once the Mac's copy of the code is updated.
- The search for new shops takes over 20 minutes (Wikipedia slows us down) and has not run to its end from the cloud yet.
- Later on 27 Dec: put online, the email form removed, and deals without a picture hidden (996, all itch.io): 6,183 deals live.
- The site is now called TTRPG Hunt (page titles, logo, bot page, daily report). Repo, web address and bot name unchanged.
- The page wording now uses the hunt theme ("Hunt down today's best tabletop RPG deals", "Welcome, hunters").
- The top 9 is ranked by money saved. The shop reader now also notes when a Shopify product is sold out; sold-out and wholesale offers are left off the site from the next nightly update.

## 2026-12-28

- First nightly update from the cloud machine with `--go-live`: 5,819 deals. The Mac was offline all night, so the itch.io deals are the ones read on 27 Dec (ended ones removed), merged by hand (`carried_from` in the scrape report). What to do on such nights in general is still open.
- 144 offers left the site as sold out (132) or wholesale (12). The search for new shops ran to its end from the cloud (25 minutes).
- Later the same day the user asked for only the 100 best deals. `scraper/best.py` walks down from the biggest saving and stops at 100. First list: savings from $641.61 down to about $20. Passed over on the way: no US delivery (modiphius.net, tabletopgaming.shop, Leisure Games), other editions, sold out since the night, limits.
- Shopify shops say where they deliver (`/meta.json`) and what a US visitor pays (`?country=US`), so Hit Point Press and Modiphius US now show real US dollar prices instead of CAD and GBP.
- DriveThruRPG and itch.io pages refuse robots, so those pages are not opened: their deals must have been in the shop's own data in the last 24 hours. itch.io deals are mostly small, so a night without the Mac hardly changes the 100.

## 2026-12-29

- Full test of the live site: five screen sizes from 360 to 1920 pixels (menus, search, buttons, all 100 pictures) without errors, and every deal link opened. All pages show the right product.
- Found and fixed: four Paizo products at their normal price were listed as discounts. The shop's hidden "was" price was skipped, and the reader took the one of a related product lower on the page. A recipe selector now ignores blocks of other products. The four were on the site since 27 Dec. They were replaced by the next four in line, so the list stays at 100; 12 of the 42 biggest Paizo savings were wrong.
- `scraper/best.py` now also wants the old price on the deal's own page (related products left out) before a deal enters the 100. Shopify and the digital shops are checked in their own data instead.
- `scripts/check_site.py` says whether the live site was updated last night, looking from outside. It runs every morning after the nightly update.

## 2026-12-29: Every deal read again before it is shown

**Why:** the list must always be 100 deals and all of them right; the four false Paizo discounts showed that one reading is not enough.

**Done**
- `scraper/recheck.py`: just before publishing, each deal of the 100 is read again. Where the shop allows it, its product data and the page a visitor lands on must agree on price and old price. Also checked: same product, volume and edition; the version on sale still exists; can be bought now; not ended; not sold only in other countries; printed or digital as the shop states it. Any failure, or a check that breaks, gives the place to the next in line.
- `scraper/best.py` uses it for every candidate and shows what the second reading found. Shops are read at the same time, one request at a time each.
- Links open on the version the price is for, and the card names the version ("Book + PDF").
- "Digital sale" on printed Paizo books is gone: the format comes from the product's weight.
- Humble Bundle: the value of everything is compared with the price of everything, not of the first tier.
- `scripts/check_site.py` reports any number of deals other than 100.

**Found in the 100 of this morning:** 1 wrong deal (Mythological Figures, a version sold only in the UK) and 1 link that opened on another version with another price (Seas of Sand). The other 98 held.

**Tested** on the real pages of all 100, made wrong on purpose: old price gone, old price only on a related product, sold out, another product, volume or edition, UK only, version gone, data and page disagreeing. 799 of 799 were refused, and so were the false Paizo discounts.

**Cannot be checked**
- Whether a shop really sold at the old price it states.
- DriveThruRPG pages (they refuse robots): product data only.
- Delivery to the United States of one product: shops state it for the whole shop.
- A price that changes after the update, until the next one.

## 2026-12-29: Only money saved decides the 100

**Done** (rules confirmed by the user, see CLAUDE.md)
- `scraper/best.py`: no more limits per shop or for digital bundles. Each product once, in the version that saves the most (`product_key`): a core rulebook, its PDF and its Roll20 edition are one product.
- Accessories made for tabletop RPGs (screens, maps, spell cards) count; dice, clothing, novels and board games do not. Changed in the briefs in `agents/` and in `scraper/check.py`.
- `scraper/judge.py`: `RULES` numbers the brief. A refusal given under older rules is asked once more when the deal saves 15 or more. 620 asked today, 89 accepted, 526 refused again, 5 unsure.
- Bundle cards say what is included when the shop lists it (`best.contents`). Sentences with a price are left out of descriptions: they were often older than the price on the card.
- A shop that converts its prices to dollars may differ by 3 cents between its data and its page.
- "free games" is out of the site's description.

**Result:** 100 deals, 25 of them new; the smallest saving goes from $19.99 to $24.99. Hit Point Press has 25, DriveThruRPG 23.

## 2026-12-29: The owner hears when a block hides a deal

**Done** (rule confirmed by the user, see adr/0004)
- `scraper/blocked.py`: each day's list of deals that would have been in the 100 but could not be checked because the shop refused our robot, in `data/deals/blocked-deals-<date>.json` (`[]` = none). It covers the second reading, the delivery page, the picture page, and a shop that refuses the whole night's reading.
- `scripts/check_site.py` prints a `BLOCKED:` line for each one that was not on the list the day before; a missing list is a `PROBLEM:`.
- Tried on today's data with Kobold Press and Paizo pretending to refuse us: every deal of theirs from the 100 was reported.

## 2026-12-30: What the cloud cannot check, the Mac checks

**Done** (asked by the user)
- `scraper/mac.py`: `publish` lists the deals that would be in the 100 but whose page refused the cloud (`data/deals/mac-request-<date>.json`). The Mac's background job opens those pages (request word `check` in `scripts/mac-round2.sh`), and `cloud-day.sh again` picks the 100 once more with them. The site is already updated by then, so a Mac that is off costs nothing. Pages that robots.txt forbids are never passed on.
- The Mac only fetches; the verdict is the cloud's code on the Mac's pages, which are used for 3 hours at most.
- `scraper/recheck.py` reads itch.io pages: price, old price, currency, end of the sale, buy button, files to download.

**Result:** last night's blocked deal (DnD 2024 DM Card Bundle, itch.io, saves $28.38) was checked from the Mac and is in the 100. No deal is left unchecked because of a block.

## 2027-01-02: The database keeps 90 days, and the checks read it

**Done** (90 days decided by the user)
- `db.clean` runs after each check and deletes what is older than 90 days. A product still on sale keeps its row, running price, last decision and RPG answer. The reading's "never again" refusals live in `data/deals/review-memory.json` and are not touched.
- Price history and earlier answers moved from `data/prices/` and `check-memory.json` into the database. `cloud-day.sh` stops when the database is missing, instead of judging every product again.
- Readers take the version of a product that saves the most (Shopify took the cheapest, DriveThruRPG the biggest percentage).

**Checked** on the read of 2 January: 14,285 deals, the same decisions as before and the same 62 products to judge. On a copy moved to 20 February: 74,125 old rows deleted, and no product asked again after its answer.
