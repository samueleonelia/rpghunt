#!/usr/bin/env python3
"""Fill an empty database (scraper/db.py) with what we kept before it existed: price history, check reports, the lists
that were on the site (from git), and the daily reads that are still around. Run it from the project folder.

python scripts/db_backfill.py OUT.sqlite [READS_DIR]      READS_DIR: folders named merged-<date> with <date>-scraper.json
"""
import collections
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scraper import db                    # noqa: E402


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def main(out, reads=None):
    con = db.connect(out)
    days = collections.defaultdict(dict)                          # day -> {url: deal}
    for f in sorted((ROOT / "data" / "prices").glob("*.json")):
        for url, rows in json.loads(f.read_text()).items():
            for day, now, was in rows:
                days[day][url] = {"url": url, "shop_id": f.stem, "price_now": now, "price_was": was}
    reports = {p.stem[-10:]: json.loads(p.read_text()).get("deals", []) for p in (ROOT / "data" / "deals").glob("check-report-2*-*-??.json")}
    names = {}
    for day in sorted(reports):
        names.update({d["url"]: d for d in reports[day]})
    for day in sorted(set(days) | set(reports)):
        full = {}
        if reads:
            for p in sorted(pathlib.Path(reads).glob(f"merged-{day}*/{day}-scraper.json")):
                full = {d["url"]: d for d in json.loads(p.read_text())}          # the last read of the day
        deals = [{**{k: names.get(u, {}).get(k) for k in ("title", "shop")}, **d, **full.get(u, {})} for u, d in days[day].items()]
        with con:
            if deals:
                db.save_deals(con, day, deals)
            db.save_verdicts(con, day, [(db.key_of(d["url"]), d["decision"], d.get("reasons"), (d.get("check") or {}).get("rpg_p"))
                                        for d in reports.get(day, []) if d.get("decision")])
    for commit in reversed(git("log", "--format=%h", "--", "docs/data/deals.json").split()):      # the last one of a day stays
        try:
            doc = json.loads(git("show", f"{commit}:docs/data/deals.json"))
        except (ValueError, subprocess.CalledProcessError):
            continue
        if isinstance(doc, dict) and doc.get("date") and all("price_now" in d for d in doc["deals"]):
            with con:
                db.save_shown(con, doc["date"], doc["deals"], cards=len(doc["deals"]) <= 100)
    con.execute("VACUUM")
    for t in ("days", "deals", "prices", "verdicts", "shown"):
        print(t, con.execute(f"SELECT count(*) FROM {t}").fetchone()[0])
    con.close()


if __name__ == "__main__":
    main(*sys.argv[1:])
