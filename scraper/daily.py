"""The whole scraper day, in order (phase 4).

python -m scraper.daily [--date D] [--fake] [--skip-run] [--baseline | --preview] [--max-agent-jobs N] [--cost-alarm USD]

  1. run        every active shop's reader                      (scraper.run)
  2. discover   lead feeds -> links by shop, new shops           (scraper.discover; new shops are read at once)
                + misses: leads our readers did not find        (scraper.missed; their candidates join the raw file)
  3. check      Jev check on run deals + candidates              (scraper.check)
  4. escalate   browsing agent for what Jev could not settle     (scraper.escalate, every job)
  5. publish    the site's deals file, as a PREVIEW              (scraper.publish; never docs/data/deals.json)
                + the list Claude reads before go-live           (scraper.review)
  6. report     data/deals/daily-report-<date>.md, plain English

A stage that fails is written down in the report and the day goes on with the next one.
--fake   FakeJev and FakeAgent: every output gets a -FAKE name (report included); new shops are not saved.
--skip-run  reuse today's raw file instead of reading the shops again.
--baseline  first day only: every deal on sale is saved as already seen (no Jev, no agent, nothing
            published). From the next run only new or changed deals are checked.
--preview   test run: read the shops and list what a real run would pay for (new-deals-<date>.json);
            no Jev, no agent, nothing published, memory unchanged.
--claude-check  the day in two halves, for a machine without the Jev key: the shops, discover and misses are
            done, and Claude has answered the lists of scraper.judge. Goes on from the check.
--go-live-only  the last step, once Claude has read the chosen deals one by one: the first 100 with a yes go live.
--go-live   after a clean day, copy the site file to docs/data/deals.json, commit the day's files
            and push (GitHub Pages republishes). Refused when a step failed, when not on `main`, when a deal
            was not read by Claude yet (scraper.review), or when the deal count collapses (under half of what is live). The scheduled run uses it.
--notify    a Mac notification at the end: the alerts, or a one-line summary.

Rule: finding deals is never capped on purpose. The agent runs every job; the cost alarm only
warns in the report. Safety limits that stop a runaway loop are reported when hit.
"""
import argparse
import datetime
import json
import shutil
import subprocess
import time
import types

from scraper import best, check, discover, db, escalate, judge, missed, publish, review
from scraper import run as run_mod
from scraper import common
from scraper.common import ROOT

REPORTS = ROOT / "data" / "deals"
LIVE = ROOT / "docs" / "data" / "deals.json"
COST_ALARM_USD = 5.0     # the report warns when a day costs more than this; nothing is stopped
GOLIVE_MIN_SHARE = 0.5   # go-live refuses a site file with fewer deals than this share of what is live
GOLIVE_MIN_LIVE = 20     # ...but only once the live site has at least this many deals
STAGE_ORDER = ["run", "discover", "missed", "check", "escalate", "publish", "golive"]
STAGE_LABEL = {"run": "Read the shops", "discover": "Find leads and new shops", "missed": "Look for misses",
               "check": "Check the deals", "escalate": "Browsing agent", "publish": "Build the site file",
               "golive": "Put the deals on the site"}
REASON_LABEL = {
    "shop_blocked": "the shop blocks robots (cannot be checked automatically)",
    "not_a_product_page": "the link is a home, blog or collection page",
    "shop_not_read_today": "the shop was not read today",
    "reader_gap": "the shop was read but our reader missed it",
    "not_on_sale_anymore": "the page shows no discount",
    "page_unreadable": "the page could not be opened or has no price",
    "fetch_cap": "over today's page limit",
    "not_checked": "pages were not opened",
}


# ---------------------------------------------------------------- the stages

def _rc(rc, what):
    return {"status": "ok"} if rc in (0, None) else {"status": "error", "note": f"{what} stopped with code {rc}"}


DONE_BEFORE = {"status": "skipped", "note": "done in the first half of the day"}


def stage_run(ctx):
    if getattr(ctx, "claude_check", False):
        return dict(DONE_BEFORE)
    if ctx.skip_run:
        return {"status": "skipped", "note": "--skip-run: today's raw file is reused"}
    return _rc(run_mod.main(["--date", ctx.date]), "the shop run")


def stage_discover(ctx):
    if getattr(ctx, "claude_check", False):
        return dict(DONE_BEFORE)
    doc = discover.run(ctx.date, save_new_shops=not ctx.fake)
    note = (f"{doc['counts']['leads']} leads, {doc['counts']['new_shops_added']} new shops"
            + ("" if not ctx.fake else " (fake run: new shops not saved)"))
    added = [s["id"] for s in doc.get("_added_entries", [])]
    if added and not ctx.skip_run:        # a shop found today is read today
        run_mod.main(["--date", ctx.date] + [x for i in added for x in ("--shop", i)])
        note += f"; read {len(added)} new shop(s) at once"
    bad = [f["id"] for f in doc["feeds"] if f["status"] not in ("ok", "disabled")]
    if bad:
        note += f"; feeds that could not be read: {', '.join(bad)}"
    return {"status": "ok", "note": note}


def stage_missed(ctx):
    if getattr(ctx, "claude_check", False):
        return dict(DONE_BEFORE)
    doc = missed.run(ctx.date)
    c = doc["counts"]
    return {"status": "ok", "note": f"{c['misses']} misses, {c['candidates']} became candidate deals"}


def stage_check(ctx):
    if getattr(ctx, "claude_check", False):
        return _rc(judge.main(["check", "--date", ctx.date]), "Claude's check")
    if getattr(ctx, "baseline", False):
        return _rc(check.main(["--date", ctx.date, "--baseline"]), "the baseline")
    if getattr(ctx, "preview", False):
        return _rc(check.main(["--date", ctx.date, "--list-new"]), "the new-deals list")
    return _rc(check.main(["--date", ctx.date] + (["--fake"] if ctx.fake else [])), "the Jev check")


def stage_escalate(ctx):
    if getattr(ctx, "baseline", False):
        return {"status": "skipped", "note": "--baseline: no agent on the first day"}
    if getattr(ctx, "preview", False):
        return {"status": "skipped", "note": "--preview: test run, nothing paid"}
    args = ["--date", ctx.date] + (["--max-jobs", str(ctx.max_agent_jobs)] if ctx.max_agent_jobs is not None else []) \
        + (["--fake"] if ctx.fake else [])
    return _rc(escalate.main(args), "the browsing agent")


def stage_publish(ctx):
    if getattr(ctx, "preview", False):
        return {"status": "skipped", "note": "--preview: test run, nothing published"}
    publish.LAST_STATS.clear()
    res = _rc(publish.main(["--date", ctx.date] + (["--fake"] if ctx.fake else [])), "publish")
    st = publish.LAST_STATS
    if st:
        res.update({k: st[k] for k in ("no_picture", "sold_out", "wholesale", "passed_over", "refused_again")})
        res["note"] = (f"{st['published']} deals; {st['no_picture']} hidden, no picture; pages opened {st['fetched']}, from cache {st['cached']}"
                       + (f", {st['skipped_for_time']} left for the next run" if st["skipped_for_time"] else ""))
    return res


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=120)


def golive_refusal(ctx, results, site, live, branch):
    """-> why go-live must not happen today, or None."""
    if ctx.fake or getattr(ctx, "preview", False) or getattr(ctx, "baseline", False):
        return "not a real run (fake, preview or baseline)"
    failed = [n for n in STAGE_ORDER if n != "golive" and results.get(n, {}).get("status") == "error"]
    if failed:
        return "these steps failed: " + ", ".join(STAGE_LABEL[n] for n in failed)
    if branch != "main":
        return f"the project is on branch '{branch}', not main"
    new, old = len(site.get("deals", [])), min(len(live.get("deals", [])), best.BEST)
    if not new:
        return "the site file has no deals"
    if old >= GOLIVE_MIN_LIVE and new < GOLIVE_MIN_SHARE * old:
        return f"only {new} deals today against {old} live: looks like a broken run"
    return None


def stage_golive(ctx, results=None, folder=REPORTS, live_path=None, db_path=None):
    if not getattr(ctx, "go_live", False):
        return {"status": "skipped", "note": "not asked (--go-live)"}
    live_path = live_path or LIVE
    site_path = folder / f"site-preview-{ctx.date}.json"
    try:
        site, out = review.settle(ctx.date, folder)
    except review.ReviewError as e:
        return {"status": "refused", "note": str(e)}
    branch = _git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    why = golive_refusal(ctx, results or {}, site, _read(live_path), branch)
    if why:
        return {"status": "refused", "note": why}
    trouble = ""
    try:                                                 # the site's file comes out of our database
        saved = db.go_live(ctx.date, site, _read(folder / f"second-check-{ctx.date}.json", []), out, db_path)
        if saved != site:
            trouble = "; the database gave back another list, so the checked one was used"
    except Exception as e:                               # a broken database must not keep the site from being updated
        trouble = f"; NOT saved in the database: {type(e).__name__}: {e}"[:200]
    site_path.write_text(json.dumps(saved if not trouble else site, ensure_ascii=False, indent=1))
    shutil.copyfile(site_path, live_path)
    for_mac = review.narrow(ctx.date, site["deals"], folder)
    print(f"for the Mac to check: {for_mac} deals (data/deals/mac-request-{ctx.date}.json)")
    return {"status": "ok", "read_out": out,
            "note": f"{len(site['deals'])} deals copied to the site file, each one read first; {len(out)} refused and replaced{trouble}"}


def commit_and_push(date):
    """Commit the live deals and the day's tracked files, then push. -> (ok, note)."""
    _git("add", "-A", "--", "docs/data/deals.json", "data/deals", "data/shops")
    if not _git("diff", "--cached", "--quiet").returncode:
        return True, "nothing new to commit"
    c = _git("commit", "-m", f"Daily run {date}: deals and reports\n\nCommitted by scraper.daily --go-live.")
    if c.returncode:
        return False, "commit failed: " + (c.stderr or c.stdout).strip()[:200]
    p = _git("push", "origin", "main")
    if p.returncode:
        return False, "push failed: " + (p.stderr or p.stdout).strip()[:200]
    return True, "committed and pushed; GitHub Pages republishes in about a minute"


def alerts(ctx, results, folder=REPORTS, blocked_path=None):
    """-> lines that need the owner's attention today (empty list = nothing)."""
    date, sfx = ctx.date, "-FAKE" if ctx.fake else ""
    out = []
    failed = [n for n in STAGE_ORDER if results.get(n, {}).get("status") == "error"]
    if failed:
        out.append("Steps failed: " + ", ".join(STAGE_LABEL[n] for n in failed) + ".")
    gl = results.get("golive", {})
    if gl.get("status") in ("refused", "error"):
        out.append(f"Deals NOT put on the site: {gl.get('note')}.")
    scrape = _read(folder / f"scrape-report-{date}.json")
    broken = [r["id"] for r in scrape.get("shops", []) if r.get("break_alarm") == date]
    if broken:
        out.append("Shops that look broken (deals collapsed): " + ", ".join(broken) + ".")
    limits = [r["id"] for r in scrape.get("shops", []) if r.get("stopped_early")]
    if _read(folder / f"leads-{date}.json").get("safety_limit_hit"):
        limits.append("finding new shops")
    if limits:
        out.append("Shops that hit a safety limit (may be missing deals): " + ", ".join(limits) + ".")
    sites = _read(blocked_path or common.BLOCKED_SITES)
    kept_out = _read(folder / f"blocked-deals-{date}{sfx}.json", [])
    if kept_out:
        out.append("Deals we could not check because the shop refused our robot: " + ", ".join(f"{b['title']} ({b['shop']})" for b in kept_out) + ".")
    new_blocks = [h for h, r in sites.items() if r.get("first_seen") == date]
    if new_blocks:
        out.append("New sites blocking us: " + ", ".join(new_blocks) + ".")
    chk, esc = _read(folder / f"check-report-{date}{sfx}.json"), _read(folder / f"escalation-{date}{sfx}.json")
    cost = (chk.get("jev", {}).get("estimated_cost_usd") or 0) + sum(
        (j.get("agent_run") or {}).get("cost_usd") or 0 for j in esc.get("jobs", []))
    alarm = getattr(ctx, "cost_alarm", COST_ALARM_USD)
    if not ctx.fake and cost > alarm:
        out.append(f"Cost alarm: about ${cost:.2f} today (alarm at ${alarm:.2f}).")
    return out


def notify(title, text):
    """A Mac notification; silently nothing elsewhere."""
    esc = lambda s: s.replace("\\", "\\\\").replace('"', '\\"')
    try:
        subprocess.run(["osascript", "-e", f'display notification "{esc(text[:230])}" with title "{esc(title)}"'],
                       capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        pass


DEFAULT_STAGES = {"run": stage_run, "discover": stage_discover, "missed": stage_missed, "check": stage_check,
                  "escalate": stage_escalate, "publish": stage_publish, "golive": stage_golive}


# ---------------------------------------------------------------- the report

def _read(path, default=None):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {} if default is None else default


def _money(x):
    return f"${x:.2f}" if x is not None else "unknown"


def _price(d):
    cur = d.get("currency") or ""
    was = f", was {d['price_was']}" if d.get("price_was") else ""
    pct = f", {d['discount_pct']}% off" if d.get("discount_pct") else ""
    return f"{d['price_now']} {cur}{was}{pct}".replace("  ", " ").strip()


def blocked_section(date, path=None):
    """-> report lines: sites that blocked us today (new ones first), and the size of the whole list."""
    sites = _read(path or common.BLOCKED_SITES)
    today = {h: r for h, r in sites.items() if r.get("last_seen") == date}
    L = ["", "## Sites that block us", ""]
    if not today:
        L.append("None today.")
    for h, r in sorted(today.items(), key=lambda kv: (kv[1]["first_seen"] != date, kv[0])):
        why = "; ".join(k for k, v in r["reasons"].items() if v == date)
        L.append(f"- {'**NEW** ' if r['first_seen'] == date else ''}**{h}**: {why}. Example: {r.get('example_url')}")
    L.append(f"\nAll sites that ever blocked us: {len(sites)} (`data/shops/blocked-sites.json`). "
             "We never get around a block (good-bot rule).")
    return L


def build_report(ctx, results, folder=REPORTS):
    """-> the daily report as Markdown text. Reads the day's output files from `folder`."""
    date, sfx = ctx.date, "-FAKE" if ctx.fake else ""
    scrape = _read(folder / f"scrape-report-{date}.json")
    leads = _read(folder / f"leads-{date}.json")
    miss = _read(folder / f"missed-{date}.json")
    chk = _read(folder / f"check-report-{date}{sfx}.json")
    esc = _read(folder / f"escalation-{date}{sfx}.json")
    owner = _read(folder / f"needs-owner-{date}{sfx}.json", [])
    site = _read(folder / f"site-preview-{date}{sfx}.json")
    st, cc = scrape.get("totals", {}), chk.get("counts", {})
    is_baseline = chk.get("mode") == "baseline"
    deals = site.get("deals", [])
    by_type = {}
    for d in deals:
        by_type[d["type"]] = by_type.get(d["type"], 0) + 1
    types_txt = ", ".join(f"{n} {t}" for t, n in sorted(by_type.items(), key=lambda kv: -kv[1])) or "none"
    jobs = esc.get("jobs", [])
    runs = [j["agent_run"] for j in jobs if j.get("agent_run")]
    agent_cost = sum(r.get("cost_usd") or 0 for r in runs)
    jev = chk.get("jev", {})
    day_cost = (jev.get("estimated_cost_usd") or 0) + agent_cost
    alarm_usd = getattr(ctx, "cost_alarm", COST_ALARM_USD)
    stopped = [r for r in scrape.get("shops", []) if r.get("stopped_early")]
    L = []

    L.append(f"# TTRPG Hunt daily report, {date}")
    al = alerts(ctx, results, folder)
    if al:
        L += ["", "## Alerts", ""] + [f"- **{a}**" for a in al]
    if getattr(ctx, "preview", False):
        new = _read(folder / f"new-deals-{date}.json", [])
        blocked = blocked_section(date)
        by_shop, by_why = {}, {}
        for r in new:
            by_shop[r["shop"]] = by_shop.get(r["shop"], 0) + 1
            by_why[r["why"]] = by_why.get(r["why"], 0) + 1
        L += ["", f"**TEST RUN (--preview): nothing was paid or published.** {len(new)} deal(s) are new or changed "
                  f"since the last check and would be checked by a real run "
                  f"({', '.join(f'{n} {w}' for w, n in by_why.items()) or 'none'}).", ""]
        L += [f"- {s}: {n}" for s, n in sorted(by_shop.items(), key=lambda kv: -kv[1])]
        L += ["", "Full list: `data/deals/new-deals-" + date + ".json`. First 30:", ""]
        for r in new[:30]:
            was = f" (was {r['before']['price_now']})" if r.get("before") else ""
            L.append(f"- [{r['title']}]({r['url']}) at {r['shop']}: {r['price_now']} {r.get('currency') or ''}{was}, {r['why']}")
        return "\n".join(L + blocked) + "\n"
    if is_baseline:
        L += ["", f"**Baseline day: {cc.get('baseline', 0)} deals on sale today were saved as already seen, with no paid "
                  f"checks and nothing published. From the next run, only new or changed deals are checked.**"]
    if ctx.fake:
        L += ["", "**This is a TEST run with fake checkers (a keyword stand-in for Jev, a stand-in for the agent). "
                  "The numbers show that the pipes work, not how good the answers are. Do not publish anything from it.**"]
    failed = [n for n in STAGE_ORDER if results.get(n, {}).get("status") == "error"]
    L += ["", "## The short version", "",
          f"- {len(deals)} deals would go on the site ({types_txt}).",
          f"- {cc.get('needs_agent', 0)} deals were left for the browsing agent; it handled "
          f"{len([j for j in jobs if j['job'] == 'recheck'])} of them today.",
          f"- {len(owner)} item(s) need your check.",
          f"- {len(scrape.get('shops', []))} shops read; {len(miss.get('misses', []))} sale links in the lead posts "
          f"were not found by our readers.",
          ("- Everything ran." if not failed else "- These steps failed: " + ", ".join(STAGE_LABEL[n] for n in failed) + ".")]
    not_read = [r["id"] for r in scrape.get("shops", []) if r.get("status") in ("blocked", "error")]
    if not_read:
        L.append(f"- **{len(not_read)} shop(s) could not be read in full today: {', '.join(not_read)}.**")
    if stopped:
        L.append(f"- **{len(stopped)} shop(s) hit a safety limit and may be missing deals** (see below).")
    if not ctx.fake and day_cost > alarm_usd:
        L.append(f"- **Cost alarm: today cost about {_money(day_cost)}, over the {_money(alarm_usd)} alarm.** "
                 f"Nothing was stopped; check the Cost section.")

    L += ["", "## Numbers by step", ""]
    L.append(f"1. **Shops:** {st.get('shops', 0)} shops, {st.get('ok', 0)} read fine, {st.get('blocked', 0)} blocked us, "
             f"{st.get('error', 0)} had errors. They gave {st.get('deals_unique', 0)} possible deals.")
    lc = leads.get("counts", {})
    feeds = leads.get("feeds", [])
    L.append(f"2. **Leads and new sellers:** {lc.get('leads', 0)} links from {len([f for f in feeds if f['status'] == 'ok'])} of "
             f"{len(feeds)} sources ({lc.get('known_shop', 0)} on shops we read, {lc.get('blocked_shop', 0)} on shops that block robots, "
             f"{lc.get('new_shop', 0)} on unknown sites). {lc.get('new_sites', 0)} unknown sites, {lc.get('sites_probed', 0)} checked today "
             f"(the rest were checked in the last 30 days), {lc.get('new_shops_added', 0)} new shops added.")
    mc = miss.get("counts", {})
    L.append(f"3. **Misses:** {mc.get('misses', 0)} leads were not in today's run; {mc.get('candidates', 0)} turned into candidate deals.")
    checker = "Claude" if chk.get("mode") == "claude" else "Jev"
    L.append(f"4. **{checker} check:** {cc.get('deals_in', 0)} deals in, {cc.get('reused_from_memory', 0)} unchanged since an earlier run "
             f"(verdict reused, no cost), {cc.get('dropped_by_code', 0)} dropped by plain rules "
             f"(not a discount, ended), {cc.get('rpg_dropped_stage_a', 0)} dropped as not RPG, {cc.get('published', 0)} passed, "
             f"{cc.get('needs_agent', 0)} sent to the agent, {cc.get('wait', 0)} waiting for price history.")
    ec = esc.get("counts", {})
    L.append(f"5. **Browsing agent:** {ec.get('jobs_found', 0)} jobs found, {ec.get('run_now', 0)} run now, "
             f"{ec.get('reused_from_memory', 0)} answered from memory (same link and price, no cost), "
             f"{ec.get('published_by_agent', 0)} deals it published.")
    L.append(f"6. **Site file:** {len(deals)} deals "
             f"({(results.get('publish') or {}).get('no_picture', 0)} more hidden because they have no picture, "
             f"{(results.get('publish') or {}).get('sold_out', 0)} left out as sold out, "
             f"{(results.get('publish') or {}).get('wholesale', 0)} as wholesale; {sum(1 for d in deals if d.get('game_id'))} linked to the game list).")
    over = (results.get("publish") or {}).get("passed_over") or {}
    if over:
        L.append("   Passed over while picking the best: " + "; ".join(f"{k}: {n}" for k, n in over.items()) + ".")
    refused = (results.get("publish") or {}).get("refused_again") or []
    if refused:
        L.append(f"   Refused when read again at the shop just before publishing ({len(refused)}): "
                 + "; ".join(f"[{d['title']}]({d['url']}) ({d['reason']})" for d in refused) + ".")

    read_out = (results.get("golive") or {}).get("read_out") or []
    if read_out:
        L.append(f"   Refused by the reading one by one, before going online ({len(read_out)}): "
                 + "; ".join(f"[{d['title']}]({d['url']}) ({d['why']})" for d in read_out) + ".")

    L += ["", "## Published by type", ""]
    L.append(", ".join(f"{t}: {n}" for t, n in sorted(by_type.items(), key=lambda kv: -kv[1])) or "Nothing published.")

    L += ["", "## Top 10 deals", ""]
    if deals:
        for i, d in enumerate(deals[:10], 1):
            L.append(f"{i}. [{d['title']}]({d['url']}) at {d['shop']}: {_price(d)}")
    else:
        L.append("None.")

    L += ["", "## New shops", ""]
    new = leads.get("new_shops", [])
    if new:
        for s in new:
            L.append(f"- **{s['name']}** ({s['platform']}, {s['status']}){', needs a recipe' if s.get('needs_recipe') else ''}: "
                     f"{s['store_url']}" + (f" (found via {s['added_via'].split()[1]})" if len(s.get("added_via", "").split()) > 1 else ""))
    else:
        L.append("None today.")

    L += ["", "## Shops that look broken", ""]
    alarms = [r for r in scrape.get("shops", []) if r.get("break_alarm") == date]
    if alarms:
        for r in alarms:
            L.append(f"- **{r['id']}**: {r['deals']} deals today, usually about {r.get('alarm_average')}. Its reader may have stopped working.")
    else:
        L.append("None.")

    L += blocked_section(date)

    L += ["", "## Safety limits hit", ""]
    if stopped or leads.get("safety_limit_hit"):
        for r in stopped:
            L.append(f"- **{r['id']}**: {r['stopped_early']}.")
        if leads.get("safety_limit_hit"):
            L.append(f"- **Finding new shops**: stopped at {leads['safety_limit_hit']}; the other sites wait for tomorrow.")
    else:
        L.append("None. Every shop was read to the end.")

    L += ["", "## Misses", ""]
    ms = miss.get("misses", [])
    if ms:
        reasons = miss.get("counts", {}).get("by_reason", {})
        L.append("Why we missed them: " + "; ".join(f"{n} x {REASON_LABEL.get(r, r)}" for r, n in sorted(reasons.items(), key=lambda kv: -kv[1])) + ".")
        L.append("")
        order = {"reader_gap": 0, "shop_not_read_today": 1, "not_on_sale_anymore": 2, "page_unreadable": 3,
                 "not_a_product_page": 4, "shop_blocked": 5}
        for m in sorted(ms, key=lambda m: order.get(m["reason"], 9))[:5]:
            L.append(f"- {m.get('title') or m['url']} at {m['shop']}: {REASON_LABEL.get(m['reason'], m['reason'])}"
                     + (" (now a candidate deal)" if m.get("candidate") else "") + f". {m['url']}")
    else:
        L.append("None.")

    L += ["", "## Needs your check", ""]
    waiting = cc.get("needs_agent", 0) - len([j for j in jobs if j["job"] == "recheck"])
    if owner:
        for o in owner:
            L.append(f"- **{o['title']}** ({o['shop']}): {o['url']}")
            L.append(f"  Question: {o['question']}")
    else:
        L.append("Nothing.")
    if waiting > 0 and ctx.max_agent_jobs is not None:
        L.append(f"\n{waiting} more deal(s) are waiting for the browsing agent (job limit was {ctx.max_agent_jobs}, set by hand).")

    L += ["", "## Time per step", ""]
    total = 0.0
    for n in STAGE_ORDER:
        r = results.get(n)
        if not r:
            continue
        total += r["seconds"]
        L.append(f"- {STAGE_LABEL[n]}: {r['seconds']} s ({r['status']}){': ' + r['note'] if r.get('note') else ''}")
    L.append(f"- **Total: {round(total, 1)} s ({round(total / 60, 1)} min)**")

    L += ["", "## Cost", ""]
    if jev:
        L.append(f"- Jev{' (FAKE, no real money)' if ctx.fake else ''}: {jev.get('requests', 0)} requests, "
                 f"{jev.get('input_tokens', 0)} tokens in, {jev.get('output_tokens', 0)} tokens out, "
                 f"{jev.get('cache_hits', 0)} answers reused from cache, about {_money(jev.get('estimated_cost_usd'))}.")
    else:
        L.append("- Jev: not run.")
    L.append(f"- Browsing agent{' (FAKE)' if ctx.fake else ''}: {len(runs)} job(s), {_money(agent_cost) if runs else '$0.00'}.")
    L.append(f"- **Day total: about {_money(day_cost)}** (alarm at {_money(alarm_usd)}).")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- the day

def run_day(ctx, stages=None, folder=REPORTS, clock=time.monotonic):
    """Run the stages in order, write the report. -> (results, report_path)."""
    stages = {**DEFAULT_STAGES, **(stages or {})}
    results = {}
    for name in STAGE_ORDER:
        print(f"\n== {STAGE_LABEL[name]} ==")
        start = clock()
        try:
            res = dict((stages[name](ctx, results) if name == "golive" and stages[name] is stage_golive
                        else stages[name](ctx)) or {})
        except (Exception, SystemExit) as e:          # one broken step must not stop the day
            res = {"status": "error", "note": f"{type(e).__name__}: {e}"[:300]}
        res.setdefault("status", "ok")
        res["seconds"] = round(clock() - start, 1)
        results[name] = res
        print(f"-- {name}: {res['status']} in {res['seconds']} s" + (f" ({res['note']})" if res.get("note") else ""))
    return results, save_day(ctx, results, [], folder)


def day_file(ctx, folder):
    return folder / f"day-{ctx.date}{'-FAKE' if ctx.fake else ''}.json"


def save_day(ctx, results, notes, folder):
    """Write the report, and what a later step of the same day needs to know. -> the report's path."""
    folder.mkdir(parents=True, exist_ok=True)
    day_file(ctx, folder).write_text(json.dumps({"results": results, "notes": notes}, ensure_ascii=False, indent=1) + "\n")
    path = folder / f"daily-report-{ctx.date}{'-FAKE' if ctx.fake else ''}.md"
    path.write_text(build_report(ctx, results, folder) + "".join(notes))
    return path


def golive_only(ctx, folder=REPORTS, live_path=None, db_path=None):
    """The last step, after Claude's reading. Refused when a step of the day failed or never ran. -> (results, report_path)."""
    ctx.go_live = True
    day = _read(day_file(ctx, folder))
    results, notes = day.get("results") or {}, day.get("notes") or []
    if results.get("publish", {}).get("status") != "ok":
        res = {"status": "refused", "note": "the list was not built today"}
    else:
        try:
            res = stage_golive(ctx, results, folder, live_path, db_path)
        except Exception as e:
            res = {"status": "error", "note": f"{type(e).__name__}: {e}"[:300]}
    results["golive"] = {**res, "seconds": 0}
    print(f"-- golive: {res['status']} ({res.get('note')})")
    return results, save_day(ctx, results, notes, folder)


def publish_again(ctx, stages=None, folder=REPORTS):
    """Pick the deals again, after the day's run. Going live is a step of its own (golive_only). -> (results, report_path)."""
    day = _read(day_file(ctx, folder))
    results, notes = day.get("results") or {}, day.get("notes") or []
    start = time.monotonic()
    try:
        res = dict({**DEFAULT_STAGES, **(stages or {})}["publish"](ctx) or {})
    except (Exception, SystemExit) as e:
        res = {"status": "error", "note": f"{type(e).__name__}: {e}"[:300]}
    res.setdefault("status", "ok")
    res["seconds"] = round(time.monotonic() - start, 1)
    results["publish"] = res
    results["golive"] = {"status": "skipped", "note": "the new list waits for the reading one by one", "seconds": 0}
    print(f"-- publish: {res['status']}" + (f" ({res['note']})" if res.get("note") else ""))
    notes.append(f"\n## Built again\n\n- {res.get('note') or res['status']}.\n")
    return results, save_day(ctx, results, notes, folder)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m scraper.daily")
    ap.add_argument("--date", default=datetime.date.today().isoformat())
    ap.add_argument("--fake", action="store_true", help="fake Jev and fake agent; every output gets a -FAKE name")
    ap.add_argument("--skip-run", action="store_true", help="reuse today's raw file instead of reading the shops")
    ap.add_argument("--baseline", action="store_true",
                    help="first day only: save every deal as already seen; no Jev, no agent, nothing published")
    ap.add_argument("--preview", action="store_true",
                    help="test run: read the shops and list the new deals; no Jev, no agent, nothing published")
    ap.add_argument("--claude-check", action="store_true",
                    help="second half of the day: go on from the check, with Claude's answers instead of Jev")
    ap.add_argument("--publish-only", action="store_true",
                    help="build the site again, after the day's run: used when the Mac has checked deals the cloud could not open")
    ap.add_argument("--go-live-only", action="store_true",
                    help="put the day's deals online, once each of them has been read (scraper.review); then commit and push")
    ap.add_argument("--go-live", action="store_true",
                    help="after a clean day: copy the deals to the live site file, commit and push")
    ap.add_argument("--notify", action="store_true", help="Mac notification at the end (alerts or a summary)")
    ap.add_argument("--max-agent-jobs", type=int, default=None,
                    help="for tests by hand only: most browsing-agent jobs (default: every job; 0 = none)")
    ap.add_argument("--cost-alarm", type=float, default=COST_ALARM_USD,
                    help=f"warn in the report when the day costs more than this many dollars (default {COST_ALARM_USD}); nothing is stopped")
    args = ap.parse_args(argv)
    ctx = types.SimpleNamespace(date=args.date, fake=args.fake, skip_run=args.skip_run, baseline=args.baseline,
                                preview=args.preview, go_live=args.go_live, claude_check=args.claude_check,
                                max_agent_jobs=args.max_agent_jobs, cost_alarm=args.cost_alarm)
    if args.go_live_only:
        results, path = golive_only(ctx)
    elif args.publish_only:
        results, path = publish_again(ctx)
    else:
        results, path = run_day(ctx)
    total = round(sum(r["seconds"] for r in results.values()), 1)
    print(f"\nreport: {path.relative_to(ROOT)} (total {total} s)")
    pushed = None
    if results.get("golive", {}).get("status") == "ok":
        ok, note = commit_and_push(ctx.date)
        pushed = (ok, note)
        print(f"go-live: {note}")
        if not ok:
            with path.open("a") as fh:
                fh.write(f"\n## Alerts (after the report)\n\n- **Deals copied but not published: {note}**\n")
    if args.notify:
        al = alerts(ctx, results)
        if pushed and not pushed[0]:
            al.append(f"Not published: {pushed[1]}")
        live = len(_read(LIVE).get("deals", [])) if pushed and pushed[0] else None
        summary = f"{live} deals live" if live is not None else "run finished, site not updated"
        notify("TTRPG Hunt: needs you" if al else "TTRPG Hunt", " ".join(al) if al else f"Daily run done: {summary}.")
    return 0 if all(r["status"] != "error" for r in results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
