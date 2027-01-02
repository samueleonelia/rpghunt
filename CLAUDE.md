# TTRPG Hunt (folder: rpgArchive)

## What this is
A daily list of tabletop RPG deals (sales, bundles, discounted books, free
giveaways), collected and verified by AI agents, English first. Each deal links
straight to the shop and to the game's page in a catalog of RPGs behind it.
Product truth lives in `PRODUCT.md` (written by Impeccable init).

## Decisions
Words are defined in `CONTEXT.md`. The big decisions, with reasons and rejected options, are in `adr/` (not in `docs/`, which is the published site).
- 2026-12-29: **What counts as a deal** (user). Any discount the shop still offers, however long it has run and even if it was cheaper before, on any version, preorders included, at a price visible through our link (no codes or memberships). Shipping is not counted. Cards stay simple: no "Preorder" or "compared with buying separately" notes; bundles say what is included.
- 2026-12-29: **No limits per shop or on digital bundles; each product once, in the version that saves the most** (user). Replaces the limits in the 28 Dec entry below.
- 2026-12-29: **Accessories made for tabletop RPGs (screens, maps) may be listed; dice, clothing and novels may not** (user). Free products compete like any other deal, so the site no longer promises "free games".
- 2026-12-30: **The deals live in our own small database**, one SQLite file (`scraper/db.py`), not Supabase or Notion (user). The night run fills it and takes the site's `deals.json` from it. The file is not in git: it is in the state archive, with a copy next to it. Since 2027-01-02 the checks read prices and earlier answers from it too.
- 2026-12-31: **The database keeps 90 days** (user). Older data is deleted after each check (`db.clean`), except what belongs to products still on sale.
- 2026-12-30: **Every deal is read by Claude before it goes online, not after** (`scraper/review.py`, `agents/review-brief.md`). The 100 come with spares; a refused one is replaced, and one unread deal stops the publishing. The user wants a run right away after each fix, then three daily runs in a row without a wrong deal.
- 2026-12-29: **A shop that refuses the cloud may be read from the Mac, under our own robot name; no disguises, no solving human checks. When a block keeps us from checking a deal that would be in the 100, tell the user** (user). See `adr/0004`.
- 2026-12-29: **Always exactly 100 deals (as long as enough valid ones exist), and every one correct** (user). Just before publishing, each deal is read again at its shop (`scraper/recheck.py`): product, version, price, old price, stock, end date, printed or digital. What fails is replaced by the next in line; what cannot be read again (itch.io) is not shown. Refused deals are in `data/deals/second-check-<date>.json` and in the daily report.
- 2026-12-28: **The site shows only the 100 best deals** (user): ranked by money saved, each with a picture, a description and a page that opens, and only what people in the United States can buy and get delivered. All prices in US dollars for now. Rules in `scraper/best.py` (its first limits per shop and on bundles were dropped on 29 Dec); where shops deliver in `data/shops/us-delivery.json`. Finding deals stays unlimited: the 100 are picked from everything we read.
- 2026-12-28: **The top bar shows the deal that ends first, with the amount saved, never a percentage** (user). Only end dates the shop gives. Without any, it shows the biggest saving.
- 2026-12-27: **The top 9 is ranked by money saved, not by percentage** (user): `saved_usd` in `scraper/publish.py`. Other lists keep their order.
- 2026-12-27: sold-out and wholesale offers are left off the site (`not_for_sale` in `scraper/publish.py`); the daily report counts them.
- 2026-12-27: **Deals without a picture are not shown on the site** (user). `scraper/publish.py` leaves them out and counts them in the daily report; they come back once a picture is found.
- 2026-12-27: **The site is updated every night after the shops are read** (03:13 Rome, cloud machine; itch.io through the Mac job), with `scripts/cloud-day.sh`. This replaces the 2 Dec rule below; the old Mac run stays off (user).
- 2026-12-27: **Claude Sonnet checks the deals, not Jev** (`scraper/judge.py`, `agents/judge-brief.md`) (user).
- 2026-12-27: no email signup form for now (user).
- 2026-12-02: **The daily run starts only from the Claude Code scheduled task** "RPG Hunt: giro giornaliero" (`rpghunt-daily-run`, `launchctl kickstart`). The Mac launchd job has no timer of its own; pausing the task stops the run (user).
- 2026-10-27: **No set list of shops.** Every day the run looks for new sellers by itself (`scraper/discover.py`):
  English RPG news feeds and English Wikipedia's RPG publisher/designer categories (Wikidata's robots.txt blocks bots), listed in `data/shops/lead-feeds.json`.
  A new site is added when it is a web store selling English tabletop RPGs. Add sources there, not shops by hand.
- 2026-10-27: **English products only, for now** (user). Non-English titles are dropped by a plain rule (`check.not_english`).
- 2026-10-16: pivot from pure archive to deals site, archive kept as the catalog behind the deals. English first, Italian later.
- 2026-12-27: **the name is TTRPG Hunt** (user), replacing RPG Hunt. Repo, web address and the bot name `RPGHuntBot` stay as they are.
- 2026-10-16: (old name) RPG Hunt, domain rpghunt.com (free when checked, not bought yet). "rpgpromo" rejected: rpgpromo.com is an active indie RPG promo site.
- 2026-10-15: catalog scope is every RPG worldwide; agents fill it and auto-update on a schedule.
- Links: plain links now, Amazon affiliate later (needs an Amazon Associates account).
- First version: plain HTML/CSS/JS site reading a JSON file, hosted on GitHub Pages.
- Seed list: Wikidata (free, CC0 license), ~1,720 RPGs. Do not copy RPGGeek's database (their terms forbid it).

## Stack
Static HTML/CSS/JS in `docs/` reading `docs/data/*.json`; Python 3.9 stdlib scripts in `scripts/`; agent instructions in `agents/`. Preview: `.claude/launch.json` ("site", port 8420).

## Python environment
Venv at `.venv` (Python 3.14, Homebrew, gitignored). Install with
`.venv/bin/pip install -r requirements.txt` (Scrapling 0.4.15, `[fetchers]` extra).
Scrapling's browser fetchers are not installed yet (`scrapling install` not run; needs OK first).

## Design tool
Impeccable v4.6.0 (impeccable.style) is installed in this project only:
`.claude/skills/impeccable` + `.claude/agents/impeccable-*`. Use `/impeccable <command>`
(e.g. `audit`, `critique`, `polish`) on the site in `docs/`. Hooks are OFF (installed
with `--no-hooks`); turn on with `/impeccable hooks on`. Telemetry turned off.
Its 16 MB engine binary is gitignored; the launcher re-downloads it if missing.
Update with `npx impeccable update`.

## Online
- Live site: https://samueleonelia.github.io/rpghunt/ (GitHub Pages, `main` branch, `/docs` folder; every push to `main` republishes it)
- Repo: https://github.com/samueleonelia/rpghunt (public). Domain rpghunt.com not bought yet.

## Files
- `DEVLOG.md`: history of what was done, session by session
- `STATUS.md`: current state, rewritten in place

## Rules
- **The deal list must be as complete as possible.** We may not find every deal, but never limit
  deal finding on purpose (no job caps, page caps or daily quotas to save money or time). Cost is
  watched with an alarm in the daily report (`--cost-alarm`, default $5), never with a cap.
  A safety limit that only stops a runaway loop is allowed, set very high, and must be reported
  in the daily report when hit ("Safety limits hit"). Decided 2026-10-19.
- **Daily run: read everything, check only what's new.** The site lists every deal still on sale.
  Every shop is read in full each day, but only new or changed deals (new link, or new price) get
  paid checks (Jev, agent); an unchanged deal keeps its earlier verdict for as long as it stays on
  sale. Do not filter by "sale started in the last 24 hours": shops rarely say when a sale started.
  Decided 2026-10-19.
- **Good bot: never bypass a block.** The goal is a good relationship with the shops (future
  partners and affiliate programs). The scraper names itself (`RPGHuntBot`), obeys `robots.txt`,
  and never gets around a bot wall (no fake browser identity, no unblocker services, no proxies to
  hide). Reading from the Mac a shop that refuses the cloud machine is allowed (29 Dec 2026, `adr/0004`).
  Reading a JavaScript page with a real browser is fine; that is not a block. Every site
  that blocks us is recorded in `data/shops/blocked-sites.json` and listed in the daily report.
  Decided by the user 2026-10-21 ("for now"; revisit case by case if a big shop blocks us).

## Remember
