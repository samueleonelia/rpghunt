import json
import unittest

from scripts.check_site import problems

HOME = '<script src="deals.js?v=1"></script>'


def data(date="2026-12-29", count=100):
    return json.dumps({"date": date, "deals": [{}] * count})


class CheckSite(unittest.TestCase):
    def test_updated_site_is_fine(self):
        self.assertEqual(problems(HOME, data(), "2026-12-29"), [])

    def test_missed_night_few_deals_and_broken_files_are_problems(self):
        self.assertIn("2026-12-28", problems(HOME, data("2026-12-28"), "2026-12-29")[0])
        self.assertIn("shows 99 deals instead of 100", problems(HOME, data(count=99), "2026-12-29")[0])
        self.assertEqual(problems(HOME, "<html>404", "2026-12-29"), ["the list of deals cannot be read"])
        self.assertEqual(problems("oops", data(), "2026-12-29"), ["the home page is not the deals page"])


if __name__ == "__main__":
    unittest.main()
