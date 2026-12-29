#!/usr/bin/env python3
"""Is the live site up to date? For the morning alert: it looks at the site from outside, so it also notices a nightly
update that never started. Prints "OK: ..." (exit 0) or one "PROBLEM: ..." line per problem (exit 1).

python3 scripts/check_site.py [--url https://...] [--today YYYY-MM-DD]      (--url and --today are for testing it)
"""
import argparse
import datetime
import json
import sys
import time
import urllib.request
import zoneinfo

SITE = "https://samueleonelia.github.io/rpghunt/"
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


def get(url, tries=3):
    for n in range(tries):
        try:
            req = urllib.request.Request(url, headers={"Cache-Control": "no-cache"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except OSError:
            if n == tries - 1:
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
    print("\n".join("PROBLEM: " + p for p in found) or f"OK: the site shows the deals of {args.today}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
