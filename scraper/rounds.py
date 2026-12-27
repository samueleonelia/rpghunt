"""Two rounds, two internet connections: the cloud machine reads every shop, the Mac reads what is left.

Some shops refuse one connection and answer the other (24 Dec 2026: itch.io refuses the cloud machine and
answers the Mac; most Shopify shops do the opposite). So:

  1. cloud:  python -m scraper.run --date D
  2. cloud:  python -m scraper.rounds left --date D             -> ids of the shops that could not be read in full
  3. Mac:    python -m scraper.run --date D --shop ID [--shop ID ...]
  4. cloud:  python -m scraper.rounds merge --date D RAW REPORT  (the two files the Mac wrote)

merge takes a shop from the Mac when the Mac read it in full, or got more deals than the cloud. A shop that
refuses both stays as it was. Shops whose robots.txt says no are never passed on to the Mac.
"""
import argparse
import collections
import json
import pathlib

from scraper import run


def left(rows):
    """Shop ids the first round did not read in full, robots.txt refusals excluded."""
    return [r["id"] for r in rows if r["status"] != "ok" and not any(e.startswith("robots: ") for e in r["errors"])]


def pick(first_rows, deals, rows):
    """-> {shop id: (deals, row)}: the second round's shops that are better than the first round's."""
    first = {r["id"]: r for r in first_rows}
    by_shop = collections.defaultdict(list)
    for d in deals:
        by_shop[d["shop_id"]].append(d)
    out = {}
    for row in rows:
        before = first.get(row["id"])
        if before and before["status"] == "ok":
            continue
        if row["status"] == "ok" or len(by_shop[row["id"]]) > (before["deals"] if before else 0):
            out[row["id"]] = (by_shop[row["id"]], dict(row, round=2))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m scraper.rounds")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("left", "merge"):
        p = sub.add_parser(name)
        p.add_argument("--date", required=True)
    p.add_argument("raw", type=pathlib.Path)
    p.add_argument("report", type=pathlib.Path)
    args = ap.parse_args(argv)

    path = run.REPORTS / f"scrape-report-{args.date}.json"
    if not path.exists():
        print(f"no first round for {args.date}: {path} is missing")
        return 1
    rows = json.loads(path.read_text())["shops"]
    if args.cmd == "left":
        print("\n".join(left(rows)))
        return 0
    report = json.loads(args.report.read_text())
    if report["date"] != args.date:
        print(f"the second round is from {report['date']}, not {args.date}: nothing merged")
        return 1
    better = pick(rows, json.loads(args.raw.read_text()), report["shops"])
    if better:
        run.save(better, args.date)
    print(f"taken from round two: {', '.join(sorted(better)) or 'nothing'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
