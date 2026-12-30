import datetime
import gzip
import json
import pathlib
import tempfile
import unittest
from unittest import mock

from scraper import mac
from scraper.common import FetchError

URL = "https://a.itch.io/x"


def refuse(url):
    raise FetchError("blocked", url, "HTTP 403")


class Mac(unittest.TestCase):
    def test_only_a_refused_page_comes_from_the_mac(self):
        fresh = mock.Mock(body=b"cloud")
        self.assertIs(mac.loader({URL: "mac"}, lambda u: fresh)(URL), fresh)
        self.assertEqual(mac.loader({URL: "mac"}, refuse)(URL).body, b"mac")
        with self.assertRaises(FetchError):
            mac.loader({}, refuse)(URL)

        def robots(url):
            raise FetchError("robots", url)
        with self.assertRaises(FetchError):
            mac.loader({URL: "mac"}, robots)(URL)

    def test_old_pages_are_not_a_second_reading(self):
        now = datetime.datetime(2026, 12, 30, 4, 0, tzinfo=datetime.timezone.utc)
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "p.gz"
            self.assertEqual(mac.read(path), {})
            path.write_bytes(gzip.compress(json.dumps({"https://a/1": {"at": "2026-12-30T03:30:00+00:00", "text": "new"},
                                                       "https://a/2": {"at": "2026-12-29T03:30:00+00:00", "text": "old"}}).encode()))
            self.assertEqual(mac.read(path, now), {"https://a/1": "new"})

    def test_what_the_mac_is_asked(self):
        raw = {u: {"url": u} for u in ("a", "b", "c")}
        rows = mac.request([{"url": "a", "retry": "a.js"}, {"url": "b", "reason": "sold out"}], [{"url": "c", "saved_usd": 30}, {"url": "b", "saved_usd": 5}],
                           {"c": {"error": "blocked"}, "b": {"error": "blocked"}}, raw, floor=20)
        self.assertEqual(rows, [{"deal": {"url": "a"}, "also": ["a.js"], "saved_usd": None},
                                {"deal": {"url": "c"}, "also": ["c"], "saved_usd": 30}])

    def test_the_mac_opens_only_public_pages_and_each_once(self):
        load = mock.Mock(return_value=mock.Mock(body=b"<html></html>", encoding="utf-8"))
        rows = [{"deal": {"title": "A", "url": URL}, "also": [URL, "http://a.itch.io/x", "https://localhost/x", "https://192.168.1.1/x"]}]
        self.assertEqual(list(mac.collect(rows, load)), [URL])
        self.assertEqual(load.call_count, 1)


if __name__ == "__main__":
    unittest.main()
