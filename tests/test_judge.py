import pathlib
import tempfile
import unittest

from scraper import check, judge
from scraper.common import norm_url
from scraper.history import History
from tests.test_check import feed_deal

DATE = "2026-12-27"


def url(n):
    return f"https://shop.example/products/{n}"


class Lists(unittest.TestCase):
    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())
        self.deals = [feed_deal(url=url(n), title=f"Book {n}") for n in range(3)]

    def answer(self, text):
        (self.dir / "01.answers").write_text(text)

    def test_only_products_without_an_answer_are_listed(self):
        known = {norm_url(url(0)): 0.95}                    # judged before, at whatever price
        ended = feed_deal(url=url(9), price_now=30.0)       # not a discount: code drops it
        got = judge.to_judge(self.deals + [ended], DATE, {}, known)
        self.assertEqual([d["title"] for d in got], ["Book 1", "Book 2"])
        self.assertEqual(judge.to_judge(self.deals, DATE, {}, {}, rpg_only={"shop"}), [])

    def test_a_big_saving_on_an_unsure_old_answer_is_asked_once_more(self):
        big = feed_deal(url=url(0), price_was=60.0, price_now=30.0)
        key = norm_url(url(0))
        asked = {p: bool(judge.to_judge([big], DATE, {}, {key: p})) for p in (0.05, 0.5, 0.91, 0.95, 0.98)}
        self.assertEqual(asked, {0.05: True, 0.5: False, 0.91: True, 0.95: False, 0.98: False})
        self.assertEqual(judge.to_judge([big], DATE, {}, {key: 0.05}, current={key}), [])      # refused under today's rules
        small = feed_deal(url=url(0), price_was=20.0, price_now=10.0)
        self.assertEqual(judge.to_judge([small], DATE, {}, {key: 0.91}), [])

    def test_a_line_stays_one_line_and_names_the_itch_tag(self):
        d = feed_deal(title="A | odd\ntitle", found_via="https://itch.io/physical-games/on-sale/tag-ttrpg", hints={})
        self.assertEqual(judge.line(7, d), "7 | A odd title | shop: Shop | tagged TTRPG by its author")

    def test_answers_are_read_back_by_link(self):
        judge.write_lists(self.deals, self.dir)
        self.answer("1 y\n2 n\n3 u\n")
        self.assertEqual(judge.read_answers(self.dir),
                         {norm_url(url(0)): 0.95, norm_url(url(1)): 0.05, norm_url(url(2)): 0.5})

    def test_missing_double_or_odd_answers_stop_the_check(self):
        judge.write_lists(self.deals, self.dir)
        for bad in ("", "1 y\n2 n\n", "1 y\n2 n\n2 y\n3 y\n", "1 y\n2 n\n3 maybe\n", "1 y\n2 n\n3 y\n4 y\n"):
            with self.subTest(bad):
                self.answer(bad)
                with self.assertRaises(judge.JudgeError):
                    judge.read_answers(self.dir)


class Decisions(unittest.TestCase):
    def setUp(self):
        self.hist = History(":memory:")
        check._everyday_shops = {"retailer"}
        self.addCleanup(setattr, check, "_everyday_shops", None)

    def decide(self, deal, p, memory=None):
        results, _ = judge.judge_deals([deal], DATE, {norm_url(deal["url"]): p}, self.hist,
                                       {} if memory is None else memory)
        return results[0]["decision"]

    def test_yes_no_and_unsure(self):
        self.assertEqual([self.decide(feed_deal(), p) for p in (0.95, 0.05, 0.5, None)],
                         ["publish", "drop", "needs_agent", "needs_agent"])

    def test_a_price_read_from_the_shops_page_tonight_counts(self):
        self.assertEqual(self.decide(feed_deal(source="recipe"), 0.95), "publish")

    def test_everyday_shops_still_need_a_drop_we_saw(self):
        self.assertEqual(self.decide(feed_deal(shop_id="retailer"), 0.95), "wait")

    def test_free_counts_as_a_giveaway_only_on_itch(self):
        free = dict(type="free", price_now=0.0)
        memory = {norm_url(feed_deal()["url"]): {"price_now": 0.0, "currency": "USD", "decision": "publish", "date": DATE,
                                                 "last_seen": DATE, "reasons": ["ok"], "check": {}}}
        self.assertEqual(self.decide(feed_deal(**free), 0.95, memory), "needs_agent")      # whatever we said before
        self.assertEqual(self.decide(feed_deal(shop_id="itch", source="recipe", **free), 0.95), "publish")

    def test_the_verdict_is_remembered_until_the_price_changes(self):
        memory = {}
        self.decide(feed_deal(), 0.95, memory)
        self.assertEqual(self.decide(feed_deal(), 0.05, memory), "publish")
        again, _ = judge.judge_deals([feed_deal()], DATE, {norm_url(feed_deal()["url"]): 0.05}, self.hist, memory,
                                     fresh={norm_url(feed_deal()["url"])})
        self.assertEqual(again[0]["decision"], "drop")                  # asked again today: the new answer counts
        key = norm_url(feed_deal()["url"])
        judge.judge_deals([feed_deal()], DATE, {key: 0.05}, self.hist, memory := {}, current={key})
        self.assertEqual(judge.answered_by_these_rules(memory), {key})      # decided anew, but nobody has to answer again
        self.decide(feed_deal(), 0.95, memory := {})
        self.assertEqual(self.decide(feed_deal(price_now=9.0), 0.05, memory), "drop")


if __name__ == "__main__":
    unittest.main()
