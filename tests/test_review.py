"""Nothing goes online before Claude has read it (scraper.review)."""
import json
import pathlib
import tempfile
import types
import unittest
from unittest import mock

from scraper import daily, review

DAY, NEXT = "2026-12-30", "2026-12-31"


def deal(n, title=None, **kw):
    return dict({"title": title or f"Game {n}", "shop": "Shop", "url": f"https://s.example/{n}", "type": "sale", "format": None,
                 "price_now": 10, "price_was": 10 + 100 - n, "currency": "USD", "saved_usd": 100 - n, "summary": f"About {n}."}, **kw)


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())

    def prepare(self, deals, date=DAY):
        return review.prepare({"date": date, "deals": deals}, date, self.dir)

    def reply(self, text, date=DAY):
        (self.dir / "judge" / date / "review.answers").write_text(text)

    def settle(self, size=3, date=DAY):
        return review.settle(date, self.dir, size)

    def titles(self, **kw):
        return [d["title"] for d in self.settle(**kw)[0]["deals"]]


class Review(Base):
    def test_a_spare_takes_the_place_of_a_wrong_deal(self):
        self.assertEqual(self.prepare([deal(1), deal(2, "Fiction bundle"), deal(3), deal(4), deal(5)]), 5)
        self.reply("1 y\n2 n novels\n3 y\n4 y\n5 y\n")
        site, out = self.settle()
        self.assertEqual([d["title"] for d in site["deals"]], ["Game 1", "Game 3", "Game 4"])
        self.assertEqual([(o["title"], o["why"]) for o in out], [("Fiction bundle", "novels")])

    def test_one_unread_deal_stops_it(self):
        self.prepare([deal(1), deal(2), deal(3)])
        with self.assertRaisesRegex(review.ReviewError, "3 deals were not read"):
            self.settle()
        self.reply("1 y\n3 y\n")
        with self.assertRaisesRegex(review.ReviewError, "Game 2"):
            self.settle()

    def test_a_line_that_is_not_an_answer_stops_it(self):
        self.prepare([deal(1)])
        for bad in ("1 maybe", "1 n", "7 y", "yes to all"):
            self.reply(bad + "\n")
            with self.assertRaises(review.ReviewError):
                self.settle()

    def test_too_few_left_means_pick_again(self):
        deals = [deal(n) for n in range(1, 3 + review.SPARES + 1)]
        self.prepare(deals)
        self.reply("".join(f"{n} {'y' if n < 3 else 'x price'}\n" for n in range(1, len(deals) + 1)))
        with self.assertRaisesRegex(review.ReviewError, "only 2 deals left"):
            self.settle()

    def test_fewer_deals_are_fine_when_there_were_no_more(self):
        self.prepare([deal(1), deal(2)])
        self.reply("1 y\n2 y")
        self.assertEqual(len(self.titles()), 2)

    def test_the_second_pick_lists_only_what_is_new_or_changed(self):
        self.prepare([deal(1), deal(2), deal(3)])
        self.reply("1 y\n2 y\n3 n miniatures\n")
        self.settle()
        self.assertTrue(review.refused(deal(3), DAY, self.dir))
        self.assertEqual(self.prepare([deal(1), deal(2, summary="Now something else."), deal(4)]), 2)
        listing = (self.dir / "judge" / DAY / "review.txt").read_text()
        self.assertNotIn("Game 1", listing)
        self.assertIn("1. Game 2", listing)
        self.assertIn("2. Game 4", listing)

    def test_answers_survive_a_second_pick_without_go_live(self):
        self.prepare([deal(1), deal(2)])
        self.reply("1 y\n2 y\n")
        self.assertEqual(self.prepare([deal(1), deal(2)]), 0)
        self.assertEqual(len(self.titles()), 2)

    def test_the_next_day_a_no_stays_and_the_rest_is_read_again(self):
        self.prepare([deal(1), deal(2), deal(3)])
        self.reply("1 y\n2 n novels\n3 x old price makes no sense\n")
        self.settle()
        self.assertTrue(review.refused(deal(3), DAY, self.dir))
        self.assertTrue(review.refused(deal(2), NEXT, self.dir))
        self.assertFalse(review.refused(deal(3), NEXT, self.dir))
        self.assertEqual(self.prepare([deal(1), deal(3)], NEXT), 2)

    def test_blocked_deals_below_the_100_are_dropped(self):
        for name in ("blocked-deals", "mac-request"):
            (self.dir / f"{name}-{DAY}.json").write_text(json.dumps([{"saved_usd": 99.5}, {"saved_usd": 50}]))
        self.assertEqual(review.narrow(DAY, [deal(1), deal(2)], self.dir, size=2), 1)
        self.assertEqual(len(json.loads((self.dir / f"blocked-deals-{DAY}.json").read_text())), 1)


class GoLive(Base):
    def ctx(self):
        return types.SimpleNamespace(date=DAY, fake=False, skip_run=False, baseline=False, preview=False, go_live=False,
                                     claude_check=True, max_agent_jobs=0, cost_alarm=5.0)

    def go(self, db_path=None):
        live = self.dir / "live.json"
        with mock.patch.object(daily, "_git", lambda *a: types.SimpleNamespace(stdout="main\n")):
            results, report = daily.golive_only(self.ctx(), self.dir, live, db_path or self.dir / "t.sqlite")
        return results["golive"], live, report

    def day(self, **status):
        res = {n: {"status": status.get(n, "ok"), "seconds": 0} for n in daily.STAGE_ORDER if n != "golive"}
        daily.save_day(self.ctx(), res, [], self.dir)

    def test_nothing_goes_online_unread(self):
        self.day()
        self.prepare([deal(1), deal(2)])
        res, live, _ = self.go()
        self.assertEqual(res["status"], "refused")
        self.assertFalse(live.exists())
        self.reply("1 y\n2 n novels\n")
        res, live, report = self.go()
        self.assertEqual(res["status"], "ok")
        self.assertEqual([d["title"] for d in json.loads(live.read_text())["deals"]], ["Game 1"])
        self.assertIn("(novels)", report.read_text())

    def test_a_broken_database_does_not_stop_the_site(self):
        self.day()
        self.prepare([deal(1)])
        self.reply("1 y\n")
        res, live, _ = self.go(db_path=self.dir / "no" / "such" / "folder.sqlite")
        self.assertEqual(res["status"], "ok")
        self.assertIn("NOT saved in the database", res["note"])
        self.assertEqual(len(json.loads(live.read_text())["deals"]), 1)

    def test_a_failed_step_or_no_run_stops_it(self):
        self.prepare([deal(1)])
        self.reply("1 y\n")
        self.assertEqual(self.go()[0]["status"], "refused")
        for step in ("check", "publish"):
            self.day(**{step: "error"})
            self.assertEqual(self.go()[0]["status"], "refused")

    def test_picked_again_waits_for_the_reading(self):
        self.day()
        results, report = daily.publish_again(self.ctx(), {"publish": lambda c: {"status": "ok", "note": "100 deals"}}, self.dir)
        self.assertEqual(results["golive"]["status"], "skipped")
        self.assertIn("Built again", report.read_text())


if __name__ == "__main__":
    unittest.main()
