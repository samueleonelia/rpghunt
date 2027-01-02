"""Our own small database: one SQLite file with every deal we ever read (user, 30 Dec 2026: "Vai con il mini database").

data/ttrpg-hunt.sqlite, not in git; it travels in the state archive (scripts/cloud-day.sh) and a copy stands next to it.

  days      the days read, and how many deals each had
  deals     one row per product link: title, shop, when first and last seen
  prices    one row per price and period: from_day..to_day at price_now, was price_was
  verdicts  what the check decided, one row each time the decision changed
  shown     the deals on the site, per day and place in the list; card is the whole card as JSON
            (none before 28 Dec 2026, when the site listed thousands; those lists are in git)
  refused   what was kept out of the 100 at the last moment, and why
  memory    the last answer for each product link (is it an RPG, does it go on the site): a product is not judged twice

KEEP_DAYS (user, 31 Dec 2026): what is older than 90 days is deleted after each check, except what belongs to a product
still on sale. The "never again" refusals of the reading are not here: data/deals/review-memory.json.

The check itself saves the day's deals and prices (scraper.history) and its answers.
python -m scraper.db day --date D     after the check: the day's decisions, then the clean-up
go-live writes `shown` and `refused` (scraper.daily) and takes the site's file from there.
Running a step twice for the same day replaces that day.
"""
import argparse
import datetime
import json
import re
import sqlite3

from scraper.common import ROOT, norm_url

PATH = ROOT / "data" / "ttrpg-hunt.sqlite"
REPORTS = ROOT / "data" / "deals"
KEEP_DAYS = 90
SCHEMA = """
CREATE TABLE IF NOT EXISTS days (day TEXT PRIMARY KEY, deals INTEGER);
CREATE TABLE IF NOT EXISTS deals (key TEXT PRIMARY KEY, url TEXT NOT NULL, title TEXT, shop TEXT, shop_id TEXT, type TEXT,
    currency TEXT, image TEXT, description TEXT, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS prices (key TEXT NOT NULL, from_day TEXT NOT NULL, to_day TEXT NOT NULL, price_now REAL, price_was REAL,
    currency TEXT, PRIMARY KEY (key, from_day)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS verdicts (key TEXT NOT NULL, day TEXT NOT NULL, decision TEXT NOT NULL, reasons TEXT, rpg_p REAL,
    PRIMARY KEY (key, day)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS shown (day TEXT NOT NULL, place INTEGER NOT NULL, key TEXT NOT NULL, title TEXT, shop TEXT,
    price_now REAL, price_was REAL, currency TEXT, saved_usd REAL, card TEXT, PRIMARY KEY (day, place)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS refused (day TEXT NOT NULL, step TEXT NOT NULL, key TEXT NOT NULL, title TEXT, shop TEXT, reason TEXT,
    PRIMARY KEY (day, step, key)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS memory (key TEXT PRIMARY KEY, last_seen TEXT NOT NULL, answer TEXT NOT NULL) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS deals_shop ON deals (shop_id, last_seen);
CREATE INDEX IF NOT EXISTS shown_key ON shown (key);
"""


def key_of(url):
    """The link without scheme and extras, but with the version of the product: each version has its own price."""
    variant = re.search(r"[?&](variant=\d+)", url)
    return norm_url(url) + (f"?{variant[1]}" if variant else "")


def connect(path=None):
    con = sqlite3.connect(path or PATH, check_same_thread=False)        # the check reads the history from its workers
    con.executescript(SCHEMA)
    return con


def save_deals(con, date, deals):
    """The deals read on one day. Days must be given in order, oldest first."""
    rows = {}
    for d in deals:
        rows.setdefault(key_of(d["url"]), d)
    con.executemany(
        """INSERT INTO deals VALUES (?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT (key) DO UPDATE SET url=excluded.url, title=excluded.title,
           shop=excluded.shop, shop_id=coalesce(excluded.shop_id, shop_id), type=excluded.type, currency=excluded.currency,
           image=coalesce(excluded.image, image), description=coalesce(excluded.description, description), last_seen=excluded.last_seen
           WHERE excluded.last_seen >= last_seen""",
        [(k, d["url"], d.get("title"), d.get("shop"), d.get("shop_id"), d.get("type"), d.get("currency"),
          (d.get("hints") or {}).get("image"), (d.get("hints") or {}).get("description"), date, date) for k, d in rows.items()])
    save_prices(con, date, {k: (d.get("price_now"), d.get("price_was"), d.get("currency")) for k, d in rows.items()})
    return len(rows)


def save_prices(con, date, prices):
    """prices: {key: (now, was, currency)}. An unchanged price makes its period longer, unless the deal was away in between."""
    before = _day_before(con, date)
    con.execute("DELETE FROM prices WHERE from_day = ?", (date,))
    con.execute("UPDATE prices SET to_day = ? WHERE to_day = ? AND from_day < ?", (before or date, date, date))
    last = {k: (f, *price) for k, f, *price in
            con.execute("SELECT key, from_day, price_now, price_was, currency FROM prices WHERE to_day = ?", (before,))} if before else {}
    longer, new = [], []
    for k, price in prices.items():
        p = last.get(k)
        if p and p[1:] == price:
            longer.append((date, k, p[0]))
        else:
            new.append((k, date, date, *price))
    con.executemany("UPDATE prices SET to_day = ? WHERE key = ? AND from_day = ?", longer)
    con.executemany("INSERT INTO prices VALUES (?,?,?,?,?,?)", new)
    con.execute("INSERT OR REPLACE INTO days VALUES (?,?)", (date, len(prices)))


def _day_before(con, date):
    return con.execute("SELECT max(day) FROM days WHERE day < ?", (date,)).fetchone()[0]


def save_verdicts(con, date, rows):
    """rows: [(key, decision, reasons, rpg_p)]. Only a decision that is not the one we had is a new row."""
    con.execute("DELETE FROM verdicts WHERE day = ?", (date,))
    had = {k: dec for k, dec, _ in con.execute("SELECT key, decision, max(day) FROM verdicts WHERE day < ? GROUP BY key", (date,))}
    con.executemany("INSERT OR REPLACE INTO verdicts VALUES (?,?,?,?,?)",
                    [(k, date, dec, "; ".join(why or []), p) for k, dec, why, p in rows if had.get(k) != dec])


def save_shown(con, date, deals, cards=True):
    con.execute("DELETE FROM shown WHERE day = ?", (date,))
    con.executemany("INSERT INTO shown VALUES (?,?,?,?,?,?,?,?,?,?)",
                    [(date, n, key_of(d["url"]), d["title"], d["shop"], d["price_now"], d["price_was"], d["currency"], d.get("saved_usd"),
                      json.dumps(d, ensure_ascii=False) if cards else None) for n, d in enumerate(deals, 1)])


def save_refused(con, date, step, rows):
    con.execute("DELETE FROM refused WHERE day = ? AND step = ?", (date, step))
    con.executemany("INSERT OR REPLACE INTO refused VALUES (?,?,?,?,?,?)",
                    [(date, step, key_of(r["url"]), r["title"], r.get("shop"), r.get("reason") or r.get("why")) for r in rows])


def load_memory(con):
    """-> {norm_url: remembered result}, see scraper.check.remember."""
    return {k: json.loads(a) for k, a in con.execute("SELECT key, answer FROM memory")}


def save_memory(con, memory):
    """Adds and replaces; what is not in `memory` stays until the clean-up."""
    con.executemany("INSERT OR REPLACE INTO memory VALUES (?,?,?)",
                    [(k, m["last_seen"], json.dumps(m, ensure_ascii=False, sort_keys=True)) for k, m in memory.items()])


def clean(con, date):
    """Delete what is older than KEEP_DAYS. A product seen since then keeps its row, its running price and its last
    decision, however old. Counted from the last day read, so a wrong date cannot empty the database. -> rows deleted."""
    last = con.execute("SELECT max(day) FROM days").fetchone()[0]
    if not last:
        return 0
    oldest = (datetime.date.fromisoformat(min(date, last)) - datetime.timedelta(days=KEEP_DAYS)).isoformat()
    before = con.total_changes
    for table, column in (("days", "day"), ("prices", "to_day"), ("deals", "last_seen"), ("shown", "day"), ("refused", "day")):
        con.execute(f"DELETE FROM {table} WHERE {column} < ?", (oldest,))
    # A check that could not decide is not remembered again, so the date of an answer can be older than its product's.
    live = {norm_url(u) for u, in con.execute("SELECT url FROM deals")}
    con.executemany("DELETE FROM memory WHERE key = ?",
                    [(k,) for k, in con.execute("SELECT key FROM memory WHERE last_seen < ?", (oldest,)).fetchall() if k not in live])
    con.execute("""DELETE FROM verdicts WHERE day < ? AND (key NOT IN (SELECT key FROM deals) OR EXISTS
                   (SELECT 1 FROM verdicts v WHERE v.key = verdicts.key AND v.day > verdicts.day AND v.day <= ?))""", (oldest, oldest))
    return con.total_changes - before


def site(con, date):
    """-> the site's file for a day, from the database."""
    return {"date": date, "deals": [json.loads(c) for c, in con.execute("SELECT card FROM shown WHERE day = ? ORDER BY place", (date,))]}


def go_live(date, doc, second_reading=(), one_by_one=(), path=None):
    """Save the day's list and what was refused. -> the site's file as the database gives it back."""
    con = connect(path)
    try:
        with con:
            save_shown(con, date, doc["deals"])
            save_refused(con, date, "second reading", second_reading)
            save_refused(con, date, "one by one", one_by_one)
        return {**doc, **site(con, date)}
    finally:
        con.close()


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m scraper.db")
    ap.add_argument("step", choices=["day"])
    ap.add_argument("--date", default=datetime.date.today().isoformat())
    args = ap.parse_args(argv)
    report = json.loads((REPORTS / f"check-report-{args.date}.json").read_text())
    con = connect()
    with con:
        save_verdicts(con, args.date, [(key_of(d["url"]), d["decision"], d.get("reasons"), (d.get("check") or {}).get("rpg_p"))
                                       for d in report["deals"]])
        gone = clean(con, args.date)
    con.execute("VACUUM")
    n = (con.execute("SELECT deals FROM days WHERE day = ?", (args.date,)).fetchone() or [0])[0]
    total = con.execute("SELECT count(*) FROM deals").fetchone()[0]
    con.close()
    print(f"database: {n} deals of {args.date} saved, {total} in all, {gone} old rows deleted ({PATH.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
