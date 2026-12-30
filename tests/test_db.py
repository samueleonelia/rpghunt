"""Our own database (scraper.db): prices as periods, decisions when they change, the site's list as it was read."""
import pathlib
import tempfile
import unittest

from scraper import db

D1, D2, D3, D4 = "2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31"


def deal(n, now=10.0, was=20.0, **kw):
    return dict({"url": f"https://www.s.example/p/{n}?utm=x", "title": f"Game {n}", "shop": "Shop", "shop_id": "shop", "type": "sale",
                 "currency": "USD", "price_now": now, "price_was": was}, **kw)


class Database(unittest.TestCase):
    def setUp(self):
        self.path = pathlib.Path(tempfile.mkdtemp()) / "t.sqlite"
        self.con = db.connect(self.path)
        self.addCleanup(self.con.close)

    def prices(self, n=1):
        return self.con.execute("SELECT from_day, to_day, price_now FROM prices WHERE key = ? ORDER BY from_day", (f"s.example/p/{n}",)).fetchall()

    def test_an_unchanged_price_is_one_row(self):
        for day in (D1, D2):
            db.save_deals(self.con, day, [deal(1)])
        db.save_deals(self.con, D3, [deal(1, now=8.0)])
        self.assertEqual(self.prices(), [(D1, D2, 10.0), (D3, D3, 8.0)])
        self.assertEqual(self.con.execute("SELECT first_seen, last_seen FROM deals").fetchall(), [(D1, D3)])

    def test_a_deal_that_went_away_starts_a_new_period(self):
        db.save_deals(self.con, D1, [deal(1)])
        db.save_deals(self.con, D2, [deal(2)])
        db.save_deals(self.con, D3, [deal(1)])
        self.assertEqual(self.prices(), [(D1, D1, 10.0), (D3, D3, 10.0)])

    def test_the_same_day_twice_replaces_it(self):
        db.save_deals(self.con, D1, [deal(1), deal(2)])
        for now in (10.0, 7.0, 10.0):
            db.save_deals(self.con, D2, [deal(1, now=now)])
        self.assertEqual(self.prices(1), [(D1, D2, 10.0)])
        self.assertEqual(self.prices(2), [(D1, D1, 10.0)])

    def test_each_version_of_a_product_has_its_price(self):
        db.save_deals(self.con, D1, [deal(1, url="https://s.example/p?variant=1"), deal(1, now=5.0, url="https://s.example/p?variant=2")])
        self.assertEqual(self.con.execute("SELECT count(*) FROM prices").fetchone()[0], 2)

    def test_a_decision_is_saved_when_it_changes(self):
        for day, dec in ((D1, "publish"), (D2, "publish"), (D3, "drop"), (D4, "publish")):
            db.save_verdicts(self.con, day, [("k", dec, ["ok"], 0.9)])
        self.assertEqual(self.con.execute("SELECT day, decision FROM verdicts").fetchall(), [(D1, "publish"), (D3, "drop"), (D4, "publish")])

    def test_the_site_gets_back_exactly_the_list_that_was_read(self):
        doc = {"date": D1, "deals": [deal(2, summary="Più \u201clungo\u201d", saved_usd=12.5, reviews=[]), deal(1, saved_usd=10)]}
        out = db.go_live(D1, doc, [dict(deal(3), reason="sold out")], [dict(deal(4), why="novels")], self.path)
        self.assertEqual(out, doc)
        self.assertEqual(self.con.execute("SELECT step, title, reason FROM refused ORDER BY title").fetchall(),
                         [("second reading", "Game 3", "sold out"), ("one by one", "Game 4", "novels")])
        shorter = {"date": D1, "deals": doc["deals"][:1]}
        self.assertEqual(db.go_live(D1, shorter, path=self.path), shorter)          # published again the same day


if __name__ == "__main__":
    unittest.main()
