import unittest

from scraper import blocked, recheck
from scraper.common import FetchError
from scripts.check_site import news


def deal(n, saved=50.0, **kw):
    return dict({"title": f"Quest {n}", "shop": "Shop", "url": f"https://s.example/{n}", "saved_usd": saved}, **kw)


class Blocked(unittest.TestCase):
    def test_only_refusals_caused_by_a_block(self):
        rows = [deal(1, reason="sold out", blocked=False), deal(2, reason="page does not open (blocked)", blocked=True)]
        self.assertEqual([b["title"] for b in blocked.deals([], rows)], ["Quest 2"])

    def test_a_shop_that_refuses_the_whole_reading(self):
        before = {"deals": [deal(1, url="https://s.example/1?variant=7"), deal(2), deal(3, saved=5.0), deal(4, shop="Fine")]}
        scrape = {"shops": [{"id": "s", "status": "blocked"}, {"id": "fine", "status": "ok"}]}
        found = blocked.deals([deal(9, saved=20.0)], checked=[deal(2)], scrape=scrape, before=before, names={"s": "Shop", "fine": "Fine"}, size=1)
        self.assertEqual([b["title"] for b in found], ["Quest 1"])        # 2 was read, 3 saves too little, 4 simply ended

    def test_no_picture_because_of_a_block(self):
        metas = {deal(1)["url"]: {"error": "blocked"}, deal(2)["url"]: {"error": None}}
        self.assertEqual([b["title"] for b in blocked.deals([], hidden=[deal(1), deal(2)], metas=metas)], ["Quest 1"])

    def test_one_line_per_product(self):
        rows = [deal(n, title=t, saved=s, reason="x", blocked=True) for n, t, s in ((1, "Vault PDF", 20.0), (2, "Vault (Hardcover)", 40.0))]
        self.assertEqual([b["saved_usd"] for b in blocked.deals([], rows)], [40.0])

    def test_which_errors_are_blocks(self):
        for kind, is_block in (("blocked", True), ("robots", True), ("dead", False), ("error", False)):
            def load(url):
                raise FetchError(kind, url, "x")
            with self.assertRaises(recheck.Wrong) as caught:
                recheck.look({"title": "A", "url": "https://s.example/p", "source": "recipe"}, load=load, shops=[])
            self.assertEqual(caught.exception.blocked, is_block)
        with self.assertRaises(recheck.Wrong) as caught:
            recheck.look({"title": "A", "url": "https://www.drivethrurpg.com/product/1", "source": "recipe"}, shops=[])
        self.assertTrue(caught.exception.blocked)
        self.assertIsNone(caught.exception.retry)                         # robots.txt says no: not passed to the Mac

    def test_the_owner_hears_of_a_deal_once(self):
        lines = news([deal(1, reason="r"), deal(2, reason="r")], [deal(1, reason="r")])
        self.assertEqual(len(lines), 1)
        self.assertIn("Quest 2 | Shop | saves $50.00 | r | https://s.example/2", lines[0])


if __name__ == "__main__":
    unittest.main()
