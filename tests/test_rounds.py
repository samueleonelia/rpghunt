"""Round one in the cloud, round two on the Mac for the shops that are left."""
import json
import pathlib
import tempfile
import unittest
from unittest import mock

from scraper import rounds, run


def row(sid, status="ok", deals=0, *errors):
    return {"id": sid, "platform": "generic", "status": status, "items_read": 1, "deals": deals,
            "errors": list(errors), "seconds": 1}


def deal(sid, n):
    return {"shop_id": sid, "url": f"https://{sid}.com/{n}"}


class Left(unittest.TestCase):
    def test_failed_shops_but_never_a_robots_txt_no(self):
        rows = [row("fine"), row("itch", "blocked", 0, "blocked: u HTTP 403"), row("cut", "error", 3, "page 2"),
                row("no", "blocked", 0, "robots: u disallowed by robots.txt")]
        self.assertEqual(rounds.left(rows), ["itch", "cut"])


class Pick(unittest.TestCase):
    def test_only_better_results_are_taken(self):
        first = [row("fine", "ok", 5), row("itch", "blocked"), row("cut", "error", 3), row("wall", "blocked")]
        second = [row("fine", "ok", 9), row("itch", "ok", 2), row("cut", "error", 1), row("wall", "blocked")]
        deals = [deal("itch", 1), deal("itch", 2), deal("cut", 1)]
        out = rounds.pick(first, deals, second)
        self.assertEqual(set(out), {"itch"})
        self.assertEqual((len(out["itch"][0]), out["itch"][1]["round"]), (2, 2))


class Merge(unittest.TestCase):
    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())
        self.shops = [{"id": "a"}, {"id": "itch"}]
        for p in (mock.patch.object(run, "RAW", self.dir / "raw"), mock.patch.object(run, "REPORTS", self.dir),
                  mock.patch.object(run, "ROOT", self.dir), mock.patch.object(run, "load_shops", lambda: self.shops),
                  mock.patch.object(run, "save_shops", lambda s: None),
                  mock.patch.object(run.alarm, "apply", lambda rows, date: []), mock.patch("builtins.print")):
            p.start()
            self.addCleanup(p.stop)
        run.save({"a": ([deal("a", 1)], row("a", "ok", 1)), "itch": ([], row("itch", "blocked", 0, "HTTP 403"))}, "2026-12-24")
        self.raw, self.report = self.dir / "mac-raw.json", self.dir / "mac-report.json"
        self.raw.write_text(json.dumps([deal("itch", 1), deal("itch", 2)]))

    def merge(self, date):
        self.report.write_text(json.dumps({"date": date, "shops": [row("itch", "ok", 2)]}))
        return rounds.main(["merge", "--date", "2026-12-24", str(self.raw), str(self.report)])

    def test_both_rounds_end_in_one_file(self):
        self.assertEqual(self.merge("2026-12-24"), 0)
        self.assertEqual(len(json.loads((self.dir / "raw" / "2026-12-24-scraper.json").read_text())), 3)
        totals = json.loads((self.dir / "scrape-report-2026-12-24.json").read_text())["totals"]
        self.assertEqual((totals["ok"], totals["blocked"], totals["deals_unique"]), (2, 0, 3))

    def test_another_days_file_is_refused(self):
        self.assertEqual(self.merge("2026-12-23"), 1)
        self.assertEqual(len(json.loads((self.dir / "raw" / "2026-12-24-scraper.json").read_text())), 1)


if __name__ == "__main__":
    unittest.main()
