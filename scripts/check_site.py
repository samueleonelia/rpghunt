#!/usr/bin/env python3
"""Is the live site up to date? For the morning alert: it looks at the site from outside, so it also notices a nightly
update that never started. Prints "OK: ..." (exit 0) or one "PROBLEM: ..." line per problem (exit 1), then one
"BLOCKED: ..." line per deal that a shop's block kept us from checking and that was not on the list the day before.

python3 scripts/check_site.py [--url https://...] [--today YYYY-MM-DD]      (--url and --today are for testing it)
"""
import argparse
import datetime
import json
import sys
import time
import urllib.error
import urllib.request
import zoneinfo

SITE = "https://samueleonelia.github.io/rpghunt/"
BLOCKED = "https://raw.githubusercontent.com/samueleonelia/rpghunt/main/data/deals/blocked-deals-{}.json"   # scraper/blocked.py
WANTED = 100                   # the site always shows exactly this many (scraper/best.py)


def problems(html, data, today):
    """html: the home page; data: deals.json as text; today: the date in Rome. -> list of problems, [] when all is well."""
    out = [] if "deals.js" in html else ["the home page is not the deals page"]
    try:
        day = json.loads(data)
        date, count = day["date"], len(day["deals"])
    except (ValueError, KeyError, TypeError):
        return out + ["the list of deals cannot be read"]
    if date != today:
        out.append(f"the site was not updated last night: its deals are from {date}")
    if count != WANTED:
        out.append(f"the site shows {count} deals instead of {WANTED}")
    return out


def news(today, yesterday):
    """Two days' lists of blocked deals -> one line for each deal that is new today."""
    told = {b["url"] for b in yesterday}
    return [f"BLOCKED: {b['title']} | {b['shop']} | saves ${b['saved_usd'] or 0:.2f} | {b['reason']} | {b['url']}"
            for b in today if b["url"] not in told]


def blocked_list(day):
    """-> the day's list, or None when that day has none."""
    try:
        return json.loads(get(BLOCKED.format(day)))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def get(url, tries=3):
    for n in range(tries):
        try:
            req = urllib.request.Request(url, headers={"Cache-Control": "no-cache"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except OSError as e:
            if n == tries - 1 or getattr(e, "code", None) == 404:
                raise
            time.sleep(10)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=SITE)
    ap.add_argument("--today", default=datetime.datetime.now(zoneinfo.ZoneInfo("Europe/Rome")).date().isoformat())
    args = ap.parse_args(argv)
    try:
        found = problems(get(args.url), get(args.url + "data/deals.json"), args.today)
    except OSError as e:
        found = [f"the site does not open ({e})"]
    lines = []
    if not found:                                        # after a missed night there is no list to read
        try:
            now = blocked_list(args.today)
            before = blocked_list(datetime.date.fromisoformat(args.today) - datetime.timedelta(days=1))
            if now is None:
                found = ["the list of deals we could not check is missing"]
            else:
                lines = news(now, before or [])
        except (OSError, ValueError) as e:
            found = [f"the list of deals we could not check cannot be read ({e})"]
    print("\n".join("PROBLEM: " + p for p in found) or f"OK: the site shows the deals of {args.today}")
    if lines:
        print("\n".join(lines))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
