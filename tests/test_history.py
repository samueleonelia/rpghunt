import pathlib
import tempfile
import unittest

from scraper.history import History


def deal(price_now, price_was=30.0, url="https://s.example/p/a", shop="s"):
    return {"shop_id": shop, "url": url, "price_now": price_now, "price_was": price_was}


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.path = pathlib.Path(tempfile.mkdtemp()) / "t.sqlite"
        self.h = History(self.path)

    def test_no_history(self):
        self.assertEqual(self.h.facts(deal(10), "2026-10-17"),
                         {"days_seen": 0, "lowest_before": None, "usual_price": None,
                          "last_run": None, "new_on_sale": False})

    def test_usual_price_and_lowest_before(self):
        for day, price in [("2026-10-10", 20.0), ("2026-10-11", 20.0), ("2026-10-12", 18.0), ("2026-10-13", 20.0)]:
            self.h.record([deal(price)], day)
        f = self.h.facts(deal(15), "2026-10-17")
        self.assertEqual(f, {"days_seen": 4, "lowest_before": 18.0, "usual_price": 20.0,
                             "last_run": "2026-10-13", "new_on_sale": False})

    def test_new_on_sale_when_absent_from_the_last_read(self):
        other = [deal(5.0, url=f"https://s.example/p/o{i}") for i in range(4)]
        self.h.record(other + [deal(9.0, url="https://s.example/p/back")], "2026-10-17")
        self.h.record(other, "2026-10-19")                                   # "back" left the sale
        new, back = deal(12.0, url="https://s.example/p/new"), deal(9.0, url="https://s.example/p/back")
        self.h.record(other + [new, back], "2026-10-22")
        self.assertTrue(self.h.facts(new, "2026-10-22")["new_on_sale"])      # never seen before
        self.assertTrue(self.h.facts(back, "2026-10-22")["new_on_sale"])     # on sale again
        self.assertFalse(self.h.facts(other[0], "2026-10-22")["new_on_sale"])
        self.assertEqual(self.h.facts(new, "2026-10-22")["last_run"], "2026-10-19")

    def test_first_day_of_a_shop_is_never_new_on_sale(self):
        self.h.record([deal(5.0)], "2026-10-22")
        self.assertFalse(self.h.facts(deal(5.0), "2026-10-22")["new_on_sale"])

    def test_partial_last_read_does_not_fake_new_sales(self):
        self.h.record([deal(5.0, url="https://s.example/p/x")], "2026-10-19")      # broken read: 1 deal
        today = [deal(5.0, url=f"https://s.example/p/t{i}") for i in range(10)]
        self.h.record(today, "2026-10-22")
        self.assertFalse(self.h.facts(today[0], "2026-10-22")["new_on_sale"])

    def test_after_a_partial_read_the_last_full_one_decides(self):
        old = [deal(5.0, url=f"https://s.example/p/t{i}") for i in range(10)]
        new, partial = deal(5.0, url="https://s.example/p/new"), deal(5.0, url="https://s.example/p/partial")
        self.h.record(old, "2026-11-30")
        self.h.record([old[0], partial], "2026-12-02")                             # cut half way
        self.h.record(old + [new, partial], "2026-12-27")
        f = {k: self.h.facts(d, "2026-12-27") for k, d in (("old", old[5]), ("new", new), ("partial", partial))}
        self.assertEqual({k: v["new_on_sale"] for k, v in f.items()}, {"old": False, "new": True, "partial": False})
        self.assertEqual(f["new"]["last_run"], "2026-11-30")

    def test_usual_price_tie_takes_the_lower(self):
        self.h.record([deal(20.0)], "2026-10-10")
        self.h.record([deal(15.0)], "2026-10-11")
        self.assertEqual(self.h.facts(deal(15), "2026-10-17")["usual_price"], 15.0)

    def test_today_is_not_counted_so_order_does_not_matter(self):
        self.h.record([deal(20.0)], "2026-10-16")
        before = self.h.facts(deal(15), "2026-10-17")
        self.h.record([deal(15.0)], "2026-10-17")
        self.assertEqual(self.h.facts(deal(15), "2026-10-17"), before)

    def test_the_same_date_twice_replaces_the_price(self):
        for price in (20.0, 20.0, 19.0):
            self.h.record([deal(price)], "2026-10-16")
        f = self.h.facts(deal(1), "2026-10-17")
        self.assertEqual((f["days_seen"], f["usual_price"]), (1, 19.0))

    def test_a_day_the_deal_was_away_is_not_counted(self):
        other = deal(5.0, url="https://s.example/p/o")
        for day, deals in (("2026-10-10", [deal(20.0), other]), ("2026-10-11", [other]), ("2026-10-12", [deal(20.0), other])):
            self.h.record(deals, day)
        self.assertEqual(self.h.facts(deal(1), "2026-10-17")["days_seen"], 2)

    def test_persists_between_instances_and_shops_are_separate(self):
        self.h.record([deal(20.0), deal(5.0, url="https://t.example/p/b", shop="t")], "2026-10-10")
        h2 = History(self.path)
        self.assertEqual(h2.facts(deal(1), "2026-10-17")["usual_price"], 20.0)
        self.assertEqual(h2.facts(deal(1, url="https://t.example/p/b", shop="t"), "2026-10-17")["usual_price"], 5.0)


if __name__ == "__main__":
    unittest.main()
