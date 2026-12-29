import datetime
import unittest
from unittest import mock

from scraper import best
from scraper.common import FetchError

NOW = datetime.datetime(2026, 12, 28, 6, 0, tzinfo=datetime.timezone.utc)
TEXT = "A complete campaign in a haunted valley, with maps, monsters and forty new magic items."


def raw(n, **kw):
    d = {"type": "sale", "title": f"Quest number {n} of the valley", "shop_id": f"shop{n}", "source": "recipe", "price_now": 10.0,
         "price_was": 50.0, "currency": "USD", "url": f"https://shop{n}.example/p", "hints": {"description": TEXT},
         "checked_at": "2026-12-28T02:00:00+00:00"}
    d.update(kw)
    return d


def page(title, extra=""):
    return mock.Mock(body=f"<title>{title}</title>{extra}".encode(), encoding="utf-8")


def pick(deals, load=None, data=None, known=None, **kw):
    entries = [{"type": d["type"], "id": d["url"], "url": d["url"], "title": d["title"], "saved_usd": d["price_was"] - d["price_now"]} for d in deals]
    titles = {d["url"]: d["title"] for d in deals}
    was = {d["url"]: d["price_was"] for d in deals}
    load = load or (lambda u: page(titles[u.split("?")[0]], f"<body><h1>{titles[u.split('?')[0]]}</h1><s>${was[u.split('?')[0]]:.2f}</s></body>"))
    return best.pick(entries, {d["url"]: d for d in deals}, "2026-12-28", now=NOW, known={} if known is None else known,
                     page=load, data=data or mock.Mock(side_effect=FetchError("dead", "x", "no")), **kw)


class Ranking(unittest.TestCase):
    def test_biggest_savings_first_and_no_more_than_asked(self):
        out, _ = pick([raw(1, price_was=20.0), raw(2, price_was=110.0), raw(3, price_was=60.0)], size=2)
        self.assertEqual([d["saved_usd"] for d in out], [100.0, 50.0])

    def test_one_edition_of_a_book(self):
        out, why = pick([raw(1, title="The Blight (5e)"), raw(2, title="The Blight (PF)")])
        self.assertEqual(len(out), 1)

    def test_shop_limit(self):
        out, _ = pick([raw(n, shop_id="one") for n in range(best.PER_SHOP + 3)])
        self.assertEqual(len(out), best.PER_SHOP)


class UnitedStates(unittest.TestCase):
    def test_printed_products_need_a_shop_that_delivers_there(self):
        deals = [raw(1, type="physical"), raw(2, type="physical"), raw(3, type="physical"), raw(4, title="Big Book (Hardcover + PDF)")]
        out, why = pick(deals, known={"shop1": {"ships": True}, "shop2": {"ships": False}})
        both = pick(deals[3:], known={"shop4": {"ships": True}})[0]
        self.assertEqual(both[0]["type"], "physical")
        self.assertEqual([d["title"] for d in out], [deals[0]["title"]])
        self.assertEqual((why["no delivery to the United States"], why["delivery to the United States unknown"]), (1, 2))

    def test_shopify_shops_say_where_they_deliver_and_what_a_us_visitor_pays(self):
        d = raw(1, type="physical", source="shopify-api", currency="CAD", price_now=15.0, price_was=74.0)

        def data(url):
            if url.endswith("/meta.json"):
                return {"ships_to_countries": ["CA", "US"]}
            return {"product": {"variants": [{"title": "Default Title", "price": "9.97", "compare_at_price": "50.00", "price_currency": "USD"}]}}
        out, _ = pick([d], data=data)
        self.assertEqual((out[0]["price_now"], out[0]["price_was"], out[0]["currency"], out[0]["approx"]), (9.97, 50.0, "USD", False))

    def test_other_currencies_are_converted_and_marked(self):
        out, _ = pick([raw(1, currency="GBP", price_now=10.0, price_was=30.0)])
        self.assertEqual((out[0]["price_now"], out[0]["currency"], out[0]["approx"]), (12.78, "USD", True))


class Page(unittest.TestCase):
    def test_a_page_that_does_not_open_shows_something_else_or_is_sold_out(self):
        def gone(url):
            raise FetchError("dead", url, "HTTP 404")
        self.assertEqual(pick([raw(1)], load=gone)[0], [])
        self.assertEqual(pick([raw(1)], load=lambda u: page("Welcome to our store"))[0], [])
        self.assertEqual(pick([raw(1)], load=lambda u: page("Quest number 1 of the valley",
                                                             '{"availability":"https://schema.org/OutOfStock"}'))[0], [])

    def test_the_old_price_must_be_on_the_deals_own_page(self):
        def load(old, related):
            return lambda u: page("Quest number 1 of the valley", f"""<body><h1>Quest number 1 of the valley</h1><b>$10.00</b>{old}
                <div class="related-products"><b>Another book</b> {related}</div></body>""")
        self.assertEqual(len(pick([raw(1)], load=load("<s>$50.00</s>", ""))[0]), 1)
        out, why = pick([raw(1)], load=load("", "<s>$50.00</s>"))
        self.assertEqual((out, why["old price not on its page"]), ([], 1))

    def test_shops_that_refuse_robots_need_a_fresh_listing(self):
        new = raw(1, url="https://www.drivethrurpg.com/product/1", shop_id="drivethrurpg")
        old = raw(2, url="https://a.itch.io/b", shop_id="itch", checked_at="2026-12-26T02:00:00+00:00")
        out, _ = pick([new, old], load=mock.Mock(side_effect=AssertionError("must not be opened")))
        self.assertEqual([d["url"] for d in out], [new["url"]])


class Description(unittest.TestCase):
    def test_notes_and_empty_phrases_are_not_descriptions(self):
        self.assertEqual(best.tidy("Note: This product is designed for the 2014 edition. " + TEXT), TEXT)
        for text in ("By Atlas Games Shop.", "PDF bundle of RPG books.", "", None, "Maps, Hardcover, Player Options."):
            self.assertIsNone(best.tidy(text))

    def test_a_deal_without_one_is_left_out(self):
        self.assertEqual(pick([raw(1, hints={})])[0], [])


if __name__ == "__main__":
    unittest.main()
