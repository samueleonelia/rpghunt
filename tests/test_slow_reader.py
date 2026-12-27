"""Shopify shops share one rate limit: one lane, one request at a time, another try at the end."""
import pathlib
import tempfile
import types
import unittest
from unittest import mock

from scraper import common, run
from scraper.common import FetchError
from scraper.readers import drivethrurpg, shopify, woocommerce


def answer(status=200, headers=None, body=b"{}"):
    return types.SimpleNamespace(status=status, headers=headers or {}, body=body)


class Lane(unittest.TestCase):
    def setUp(self):
        self.now, self.sleeps, self.calls = 1000.0, [], []
        blocked = pathlib.Path(tempfile.mkdtemp()) / "blocked-sites.json"
        for p in (mock.patch.object(common, "_shopify_hosts", {"a.com", "b.com"}),
                  mock.patch.object(common, "_lane_last", {}), mock.patch.object(common, "_lane_locks", {}),
                  mock.patch.object(common, "_allowed", lambda url: True),
                  mock.patch.object(common, "BLOCKED_SITES", blocked),
                  mock.patch.object(common.time, "monotonic", lambda: self.now),
                  mock.patch.object(common.time, "sleep", self.sleep),
                  mock.patch.object(common.Fetcher, "get", self.get)):
            p.start()
            self.addCleanup(p.stop)
        self.answers = []

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds

    def get(self, url, **_):
        self.calls.append((self.now, url))
        return self.answers.pop(0) if self.answers else answer()

    def test_two_shopify_shops_share_one_rest(self):
        common.fetch("https://a.com/products.json")
        common.fetch("https://www.b.com/products.json")
        self.assertEqual(self.calls[1][0] - self.calls[0][0], common.SHOPIFY_DELAY)

    def test_other_sites_do_not_wait_for_each_other(self):
        common.fetch("https://c.com/")
        common.fetch("https://d.com/")
        self.assertEqual(self.sleeps, [])

    def test_unknown_shopify_shop_joins_the_lane(self):
        self.answers = [answer(headers={"Powered-By": "Shopify"})]
        common.fetch("https://new.com/")
        self.assertEqual(common._lane("new.com")[0], common.SHOPIFY)

    def test_old_http_link_is_read_over_https(self):
        common.fetch("http://a.com/products.json")
        self.assertEqual(self.calls[0][1], "https://a.com/products.json")

    def test_human_check_page_is_a_block(self):
        self.answers = [answer(202, body=b"")]
        with self.assertRaises(FetchError) as cm:
            common.fetch("https://c.com/")
        self.assertEqual(cm.exception.kind, "blocked")

    def test_slow_down_waits_as_long_as_asked(self):
        self.answers = [answer(429, {"Retry-After": "60"}), answer()]
        common.fetch("https://a.com/")
        self.assertGreaterEqual(self.calls[1][0] - self.calls[0][0], 60)
        self.answers = [answer(429, {"retry-after": "60"}), answer()]
        common.fetch("https://c.com/")
        self.assertGreaterEqual(self.calls[3][0] - self.calls[2][0], 60)

    def test_wait_has_a_ceiling(self):
        self.answers = [answer(429, {"retry-after": "86400"}), answer()]
        common.fetch("https://a.com/")
        self.assertEqual(self.sleeps, [common.MAX_RETRY_AFTER])

    def test_server_error_is_tried_again(self):
        self.answers = [answer(522), answer()]
        self.assertEqual(common.fetch("https://c.com/").status, 200)
        self.answers = [answer(500)] * 3
        with self.assertRaises(FetchError) as cm:
            common.fetch("https://c.com/")
        self.assertEqual(cm.exception.kind, "error")

    def test_refused_every_time_is_a_block(self):
        self.answers = [answer(429)] * 3
        with self.assertRaises(FetchError) as cm:
            common.fetch("https://a.com/")
        self.assertEqual((cm.exception.kind, len(self.calls)), ("blocked", 3))


def row(shop, status="ok", errors=(), **extra):
    return {"id": shop["id"], "platform": shop["platform"], "status": status, "items_read": 1, "deals": 0,
            "errors": list(errors), "seconds": 0, **extra}


REFUSED = "blocked: u HTTP 429 after retries"


class Rounds(unittest.TestCase):
    def read(self, shops, plan):
        """plan: {shop id: [result of 1st try, 2nd try...]}; a result is (deals, status, errors, extra)."""
        self.asked, self.waits = [], []

        def run_shop(shop):
            self.asked.append(shop["id"])
            deals, status, errors, extra = plan.get(shop["id"], [([], "ok", (), {})]).pop(0) \
                if plan.get(shop["id"]) else ([], "ok", (), {})
            return deals, row(shop, status, errors, **extra)
        with mock.patch.object(run, "run_shop", run_shop), mock.patch.object(run.time, "sleep", self.waits.append), \
                mock.patch("builtins.print"):
            return run.read_shops(shops)

    def shops(self, *ids, platform="shopify"):
        return [{"id": i, "platform": platform} for i in ids]

    def test_refused_shop_gets_another_try(self):
        out = self.read(self.shops("a", "b"), {"a": [([], "blocked", [REFUSED], {})]})
        self.assertEqual(self.asked, ["a", "b", "a"])
        self.assertEqual(out["a"][1]["status"], "ok")
        self.assertEqual(self.waits, [run.RETRY_WAITS[0]])

    def test_after_three_refusals_the_rest_wait_for_the_next_round(self):
        no = ([], "blocked", [REFUSED], {})
        out = self.read(self.shops("a", "b", "c", "d", "e"), {"a": [no], "b": [no], "c": [no]})
        self.assertEqual(self.asked, ["a", "b", "c", "a", "b", "c", "d", "e"])
        self.assertTrue(all(r["status"] == "ok" for _, r in out.values()))

    def test_real_block_is_not_tried_again(self):
        self.read(self.shops("a", platform="generic"), {"a": [([], "blocked", ["blocked: u HTTP 403"], {})]})
        self.assertEqual((self.asked, self.waits), (["a"], []))

    def test_worse_second_try_does_not_replace_the_first(self):
        cut = ([1, 2], "error", ["page 3"], {"incomplete": "page 3"})
        no = ([], "blocked", [REFUSED], {})
        out = self.read(self.shops("a"), {"a": [cut, no, no]})
        self.assertEqual(out["a"][0], [1, 2])

    def test_other_platforms_are_read_too(self):
        out = self.read(self.shops("a") + self.shops("w", "x", platform="generic"), {})
        self.assertEqual(set(out), {"a", "w", "x"})


class CutShort(unittest.TestCase):
    """A page that fails half way: the deals so far are kept, the shop is not reported as fine."""

    def fail_on_second(self, first):
        pages = iter([first])

        def fake(url):
            try:
                return next(pages)
            except StopIteration:
                raise FetchError("blocked", url, "HTTP 429 after retries")
        return fake

    def test_readers_say_so(self):
        cases = [(shopify, {"store_url": "https://a.com/"}, {"products": [{"id": 1, "variants": []}]}),
                 (woocommerce, {"recipe": {"api_base": "https://w.com/x"}}, [{"id": 1}]),
                 (drivethrurpg, {}, {"data": [{"attributes": {"productId": 1}}], "links": {"next": "?page=2"}})]
        for reader, shop, first in cases:
            parsed = (None, False) if reader is woocommerce else None
            with self.subTest(reader.__name__), mock.patch.object(reader, "fetch_json", self.fail_on_second(first)), \
                    mock.patch.object(reader, "parse_product", return_value=parsed):
                _, stats = reader.read_with_stats(shop)
                self.assertIn("page 2", stats["incomplete"])

    def test_run_reports_an_error_and_keeps_the_deals(self):
        with mock.patch.object(run, "load_reader", lambda p: lambda s: ([1, 2], {"items_read": 9, "incomplete": "page 2"})):
            deals, r = run.run_shop({"id": "a", "platform": "shopify"})
        self.assertEqual((deals, r["status"], r["deals"], r["errors"]), ([1, 2], "error", 2, ["page 2"]))


if __name__ == "__main__":
    unittest.main()
