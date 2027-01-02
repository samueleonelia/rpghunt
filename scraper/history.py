"""Price history, kept by us (see agents/jev-check-spec.md, "Price history").

The prices are in our database (scraper.db, table `prices`), which keeps them for db.KEEP_DAYS days.
record(deals, date) saves the day's deals and prices (re-running the same date replaces that date).
facts(deal, today) tells the checker what we saw BEFORE today:
  days_seen     how many earlier days this URL was recorded
  lowest_before lowest price_now on those days (None when never seen)
  usual_price   the most common price_now on those days; on a tie the lowest (None when never seen)
  last_run      the shop's most recent earlier read that was not partial (a read with under half as many
                deals as today); the most recent one when all were partial; None on its first day
  new_on_sale   True when this URL was not among the shop's deals on last_run, nor in a partial read
                after it, so its discount started since (a new sale). False when there is no full
                earlier read to compare with, so a broken read cannot fake new sales.
Only days before `today` count for the price facts.
"""
import bisect
import collections
import threading

from scraper import db

PARTIAL_SHARE = 0.5      # a last read with fewer deals than this share of today's is not trusted for new_on_sale


class History:
    def __init__(self, path=None):
        self.con = db.connect(path)
        self._cache = {}
        self._lock = threading.Lock()          # the check asks from several workers

    def record(self, deals, date):
        with self.con:
            db.save_deals(self.con, date, deals)
        self._cache.clear()

    def _shop(self, shop_id):
        """-> ({key: [(day, price_now), ...]}, {day: number of deals read that day}) for one shop."""
        if shop_id not in self._cache:
            days = [d for d, in self.con.execute("SELECT day FROM days ORDER BY day")]
            rows, sizes = collections.defaultdict(list), collections.Counter()
            for key, first, last, now in self.con.execute(
                    "SELECT key, from_day, to_day, price_now FROM prices JOIN deals USING (key) WHERE shop_id = ?", (shop_id,)):
                for day in days[bisect.bisect_left(days, first):bisect.bisect_right(days, last)]:
                    rows[key].append((day, now))
                    sizes[day] += 1
            self._cache[shop_id] = rows, sizes
        return self._cache[shop_id]

    def facts(self, deal, today):
        with self._lock:
            rows, sizes = self._shop(deal["shop_id"])
        all_rows = rows.get(db.key_of(deal["url"]), [])
        earlier = [d for d in sizes if d < today]
        # A broken read cannot tell what left the sale: compare with the last read that was not partial.
        full = [d for d in earlier if not sizes.get(today) or sizes[d] >= PARTIAL_SHARE * sizes[today]]
        last_run = max(full or earlier, default=None)
        run = {"last_run": last_run,
               "new_on_sale": bool(full and not any(last_run <= r[0] < today for r in all_rows))}
        rows = [r for r in all_rows if r[0] < today and r[1] is not None]
        if not rows:
            return {"days_seen": 0, "lowest_before": None, "usual_price": None, **run}
        prices = [r[1] for r in rows]
        counts = collections.Counter(prices)
        top = max(counts.values())
        return {"days_seen": len({r[0] for r in rows}),
                "lowest_before": min(prices),
                "usual_price": min(p for p, c in counts.items() if c == top), **run}
