"""Run every active shop's reader and write the raw deals plus a run report.

python -m scraper.run [--date YYYY-MM-DD] [--shop ID ...] [--platform P ...]

Outputs (see agents/scraper-spec.md):
  data/deals/raw/<date>-scraper.json         all deals, deduped by norm_url
  data/deals/scrape-report-<date>.json       per shop: status, items read, deals, errors, seconds
A partial run (--shop / --platform) replaces only those shops' deals and report rows;
everything else already in the files is kept.

Shopify shops are read one after the other (they share one rate limit, see common.SHOPIFY); the other
platforms run next to them, MAX_WORKERS at a time. Shops that were refused or cut short get another try at the
end, after a rest. A shop cut short keeps the deals it gave, but is reported as an error, never as "ok".
"""
import argparse
import concurrent.futures
import datetime
import importlib
import json
import time

from scraper import alarm
from scraper.common import RAW, ROOT, SHOPIFY, FetchError, load_shops, norm_url, save_shops

REPORTS = ROOT / "data" / "deals"
MAX_WORKERS = 8
RETRY_WAITS = (300, 900)     # seconds of rest before each extra round for refused or cut-short shops
REFUSED_IN_A_ROW = 3         # Shopify refusing this many shops in a row refuses all: stop asking, retry later
# platform -> (module, function names to try, in order)
READERS = {
    "shopify": ("shopify", ("read_with_stats", "read")),
    "woocommerce": ("woocommerce", ("read_with_stats", "read")),
    "itch": ("itch", ("read_with_stats", "read")),
    "bundleofholding": ("bundles", ("read_bundleofholding",)),
    "humble": ("bundles", ("read_humble",)),
    "generic": ("generic", ("read_with_stats", "read")),
    "drivethrurpg": ("drivethrurpg", ("read_with_stats", "read")),
    "bigcommerce": ("bigcommerce", ("read_with_stats", "read")),
}


def load_reader(platform):
    """-> callable(shop) or None when there is no reader module/function yet."""
    spec = READERS.get(platform)
    if not spec:
        return None
    try:
        mod = importlib.import_module(f"scraper.readers.{spec[0]}")
    except ModuleNotFoundError as e:
        if e.name == f"scraper.readers.{spec[0]}":
            return None
        raise
    for fn in spec[1]:
        if hasattr(mod, fn):
            return getattr(mod, fn)
    return None


def run_shop(shop):
    """-> (deals, report row). Never raises."""
    row = {"id": shop["id"], "platform": shop["platform"], "status": "ok", "items_read": None,
           "deals": 0, "errors": [], "seconds": 0}
    start = time.monotonic()
    deals = []
    reader = load_reader(shop["platform"])
    if reader is None:
        row.update(status="error", errors=["no reader"])
    else:
        try:
            result = reader(shop)
            stats = {}
            if isinstance(result, tuple):
                result, stats = result
            deals = list(result)
            row["items_read"] = stats.pop("items_read", None)
            row.update(stats)
            if stats.get("incomplete"):
                row.update(status="error", errors=[stats["incomplete"]])
        except FetchError as e:
            row.update(status="blocked" if e.kind in ("blocked", "robots") else "error", errors=[str(e)])
        except Exception as e:  # a reader bug on one shop must not stop the run
            row.update(status="error", errors=[f"{type(e).__name__}: {e}"])
    row["deals"] = len(deals)
    row["seconds"] = round(time.monotonic() - start, 1)
    return deals, row


def _refused(row):
    return row["status"] == "blocked" and any("429" in e for e in row["errors"])


def _wants_retry(row):
    """Refused for going too fast, cut short, or a network hiccup. Not a real block (403, robots.txt, bot wall)."""
    return _refused(row) or row["status"] == "error" and bool(
        row.get("incomplete") or any(e.startswith("error: ") for e in row["errors"]))


def read_in_a_row(shops, done):
    """Read Shopify shops one after the other. Once REFUSED_IN_A_ROW were refused, the rest are not asked."""
    refused = 0
    for shop in shops:
        if refused >= REFUSED_IN_A_ROW:
            done(shop, [], {"id": shop["id"], "platform": shop["platform"], "status": "blocked", "items_read": None,
                            "deals": 0, "errors": ["not asked: Shopify answered HTTP 429 to the shops before it"],
                            "seconds": 0})
            continue
        deals, row = run_shop(shop)
        refused = refused + 1 if _refused(row) else 0
        done(shop, deals, row)


def read_shops(todo):
    """Read every shop, then try again the ones that were refused or cut short. -> {shop id: (deals, row)}"""
    results = {}

    def done(shop, deals, row):
        before = results.get(shop["id"])
        if before and row["status"] != "ok" and len(before[0]) > len(deals):
            deals, row = before                      # a worse second try never replaces the first
        results[shop["id"]] = (deals, row)
        print(f"  {shop['id']}: {row['status']}, {row['deals']} deals, "
              f"{row['items_read'] if row['items_read'] is not None else '?'} items, {row['seconds']}s"
              + (f", {row['errors'][0]}" if row["errors"] else ""), flush=True)

    def one_round(shops):
        shopify = [s for s in shops if s["platform"] == SHOPIFY]
        others = [s for s in shops if s["platform"] != SHOPIFY]
        with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            jobs = [pool.submit(lambda s=s: done(s, *run_shop(s))) for s in others]
            read_in_a_row(shopify, done)
            for job in jobs:
                job.result()

    one_round(todo)
    for wait in RETRY_WAITS:
        again = [s for s in todo if _wants_retry(results[s["id"]][1])]
        if not again:
            break
        print(f"{len(again)} shop(s) refused or cut short; trying again in {wait // 60} minutes", flush=True)
        time.sleep(wait)
        one_round(again)
    return results


def _read_json(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def save(results, date):
    """Write the raw deals and the report for these shops ({shop id: (deals, row)}); other shops' rows stay."""
    ran = set(results)
    RAW.mkdir(parents=True, exist_ok=True)
    raw_path = RAW / f"{date}-scraper.json"
    report_path = REPORTS / f"scrape-report-{date}.json"

    # keep what earlier partial runs wrote for shops not in this run
    kept_deals = [d for d in _read_json(raw_path, []) if d.get("shop_id") not in ran]
    kept_rows = [r for r in _read_json(report_path, {}).get("shops", []) if r["id"] not in ran]

    all_deals, seen = [], set()
    for d in kept_deals + [d for sid in sorted(ran) for d in results[sid][0]]:
        key = norm_url(d["url"])
        if key not in seen:
            seen.add(key)
            all_deals.append(d)
    new_rows = [results[sid][1] for sid in ran]
    flagged = alarm.apply(new_rows, date)      # break alarm: deals gone with no error
    rows = sorted(kept_rows + new_rows, key=lambda r: r["id"])
    report = {
        "date": date,
        "shops": rows,
        "totals": {
            "shops": len(rows),
            "ok": sum(r["status"] == "ok" for r in rows),
            "blocked": sum(r["status"] == "blocked" for r in rows),
            "error": sum(r["status"] == "error" for r in rows),
            "deals_raw": sum(r["deals"] for r in rows),
            "deals_unique": len(all_deals),
            "break_alarms": sum(1 for r in rows if r.get("break_alarm")),
        },
    }
    raw_path.write_text(json.dumps(all_deals, ensure_ascii=False, indent=1) + "\n")
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n")

    # shops that returned data: recipe works today. Failed ones: reset. Reload so we
    # never overwrite edits another process made to shops.json during the run.
    fresh = load_shops()
    for s in fresh:
        if s["id"] in ran:
            _, row = results[s["id"]]
            got = row["status"] == "ok" and (row["deals"] or row["items_read"])
            s["recipe_confirmed"] = date if got else None
    save_shops(fresh)

    t = report["totals"]
    for sid in flagged:
        r = next(r for r in rows if r["id"] == sid)
        print(f"  BREAK ALARM {sid}: {r['deals']} deals, recent average {r['alarm_average']}")
    print(f"{len(ran)} shops run: {t['ok']} ok, {t['blocked']} blocked, {t['error']} error; "
          f"{len(all_deals)} deals in {raw_path.relative_to(ROOT)}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m scraper.run")
    ap.add_argument("--date", default=datetime.date.today().isoformat())
    ap.add_argument("--shop", action="append", default=[], help="shop id (repeatable)")
    ap.add_argument("--platform", action="append", default=[], help="platform (repeatable)")
    args = ap.parse_args(argv)

    shops = load_shops()
    todo = [s for s in shops if s.get("status") == "active"
            and (not args.shop or s["id"] in args.shop)
            and (not args.platform or s["platform"] in args.platform)]
    if not todo:
        print("no active shops match")
        return 1

    save(read_shops(todo), args.date)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
