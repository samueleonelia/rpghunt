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
| Shop readers | ⚠️ in test | Shopify shops now read one at a time; from a cloud machine all 41 answered on 24 Dec, from the Mac 9 of 10 refused. One week of daily test reads next |
| itch.io (indie authors) | ⚠️ partial | worked from the Mac until 30 Nov; from a cloud machine it answers with a human check (24 Dec) |
| English-only rule | ✅ working | non-English titles dropped; non-English shops not added |
| New-sale rule, Jev check, memory | ✅ working | only new or changed deals are checked |
| Browsing agent | ⚠️ slow | 30 Nov run: 1,383 jobs, 22 hours in all |
| Go-live guard | ✅ working | refuses a site file far smaller than the live one (2 Dec: 1,548 vs 5,920) |
| Daily schedule | ⏸ paused | only the Claude Code scheduled task starts the Mac job (`launchctl kickstart`) |
| Sites that block us | ✅ working | `data/shops/blocked-sites.json`, never bypassed |
| Deal alerts form | 🚧 building | Kit form; needs one real test signup |
| Amazon deals | ❌ broken | needs Amazon API (Associates account) |
| Custom domain | 🚧 building | rpghunt.com not bought |

## Next up
1. One week of daily test reads with the slow Shopify reader, nothing published; then decide about the daily run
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
