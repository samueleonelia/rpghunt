# STATUS: RPG Hunt (rpgArchive)

_Updated: 2026-12-24_

<!-- Rewrite this file in place. Never append. History belongs in DEVLOG.md. Keep under 60 lines. -->

**What this is:** A daily list of tabletop RPG deals, collected and verified by AI agents, English products only for now.

**Right now:** Daily run PAUSED by the user (Claude Code scheduled task "RPG Hunt: giro giornaliero" is off; the Mac job has no timer of its own any more). Live site shows the 30 Nov run: 5,920 deals, getting older every day. The 2 Dec run was not published: half the shops were missing.

## Feature areas
| Area | State | Note |
|---|---|---|
| Live site | ⚠️ stale | 5,920 deals from 30 Nov; ended sales stay up until the next published run |
| Finding new sellers | ✅ working | 15 news feeds + Wikipedia RPG publishers/designers; 71 shops |
| Shop readers | ✅ working | 27 Dec: 70 of 70 shops, Shopify read one at a time from the cloud machine |
| itch.io (indie authors) | ✅ working | refuses the cloud machine; read each night by the Mac job (`scripts/mac-round2.sh`). About 1,000 deals have no picture |
| English-only rule | ✅ working | non-English titles dropped; non-English shops not added |
| New-sale rule, Claude check, memory | ✅ working | only new or changed deals are checked, by Sonnet agents (`agents/judge-brief.md`) |
| Browsing agent | ⏸ no new jobs | unclear deals stay off the site; answers it already gave are reused |
| Go-live guard | ✅ working | refuses a site file far smaller than the live one (2 Dec: 1,548 vs 5,920) |
| Daily schedule | 🚧 starts 28 Dec | nightly at 03:13 Rome from the cloud machine (`scripts/cloud-day.sh`), itch.io from the Mac |
| Sites that block us | ✅ working | `data/shops/blocked-sites.json`, never bypassed |
| Deal alerts form | ⏸ removed for now | bring it back by reverting the commit "Remove the email signup form"; the Kit form still needs one real test signup |
| Amazon deals | ❌ broken | needs Amazon API (Associates account) |
| Custom domain | 🚧 building | rpghunt.com not bought |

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
- Buy rpghunt.com; Amazon Associates and DriveThruRPG affiliate accounts
