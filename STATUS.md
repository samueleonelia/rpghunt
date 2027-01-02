# STATUS: TTRPG Hunt (rpgArchive)

_Updated: 2027-01-02_

<!-- Rewrite this file in place. Never append. History belongs in DEVLOG.md. Keep under 60 lines. -->

**What this is:** A daily list of tabletop RPG deals, collected and verified by AI agents, English products only for now.

**Right now:** Live site shows the 100 best deals (28 Dec read), picked by `scraper/best.py`. Nightly updates at 03:13 Rome (cloud machine, itch.io through the Mac job). The old Mac run "RPG Hunt: giro giornaliero" stays off.

## Feature areas
| Area | State | Note |
|---|---|---|
| Live site | ✅ working | the 100 best deals, for US buyers, in US dollars |
| Finding new sellers | ✅ working | 15 news feeds + Wikipedia RPG publishers/designers; 71 shops |
| Shop readers | ✅ working | 27 Dec: 70 of 70 shops, Shopify read one at a time from the cloud machine |
| itch.io (indie authors) | ✅ working | refuses the cloud machine; read each night by the Mac job (`scripts/mac-round2.sh`). About 1,000 deals have no picture, so they are not shown |
| English-only rule | ✅ working | non-English titles dropped; non-English shops not added |
| New-sale rule, Claude check, memory | ✅ working | only new or changed deals are checked, by Sonnet agents (`agents/judge-brief.md`) |
| Browsing agent | ⏸ no new jobs | unclear deals stay off the site; answers it already gave are reused |
| The 100 | ✅ working | biggest savings only: no limit per shop or for bundles, each product once in the version that saves the most; accessories made for RPGs count, dice do not |
| Blocked deals | ✅ working | deals for the 100 that a shop's block kept us from checking: `data/deals/blocked-deals-<date>.json`, told to the owner in the morning check |
| Check from the Mac | ✅ working | a deal whose page refuses the cloud is opened on the Mac and the 100 are picked again (`scraper/mac.py`, `cloud-day.sh again`) |
| Second reading | ✅ working | each of the 100 is read again at its shop just before publishing (`scraper/recheck.py`); the next in line replaces what fails |
| Reading before go-live | ✅ working | Claude reads each chosen deal before the list goes online (`scraper/review.py`); 25 spares stand ready |
| Database | ✅ working | every deal, price period, answer and list of the last 90 days in one SQLite file (`scraper/db.py`); the checks read it, the site file is written from it |
| Go-live guard | ✅ working | refuses a failed run or fewer than 50 deals |
| Daily schedule | ✅ working | nightly at 03:13 Rome from the cloud machine (`scripts/cloud-day.sh`), itch.io from the Mac |
| Sites that block us | ✅ working | `data/shops/blocked-sites.json`, never bypassed |
| Deal alerts form | ⏸ removed for now | bring it back by reverting the commit "Remove the email signup form"; the Kit form still needs one real test signup |
| Amazon deals | ❌ broken | needs Amazon API (Associates account) |
| Custom domain | 🚧 building | none bought; the site is called TTRPG Hunt since 27 Dec, so rpghunt.com no longer matches |

## Next up
1. Watch the first nightly updates; on 31 Dec decide whether to keep the Mac job
2. Daily report: say "Everything ran" only when it did, and split real spending (Jev) from estimated subscription use (agent)
3. Make the run wait for the internet at start (29 Oct: no network, no retry)

## Known issues
- CoolStuffInc shows a human check (HTTP 202); it used to be counted as "read fine, 0 deals", now as blocked.
- Cost alarm often over $5 (agent): the dollars are estimated use of the Max subscription, Jev is the only separate API.
- "Needs your check" around 100 to 250 items a day; the same questions come back.
- 5 shops read nothing daily (Demiplane, Fanatical, Massif Press, Roll20, Monkey's Paw).

## Blocked on you
- Turn the daily run back on (resume the scheduled task) when you want it
- Choose and buy a domain for TTRPG Hunt; Amazon Associates and DriveThruRPG affiliate accounts
