import datetime
import json
import unittest
from unittest import mock

from scraper import best
from scraper.common import FetchError

NOW = datetime.datetime(2026, 12, 28, 6, 0, tzinfo=datetime.timezone.utc)
TEXT = "A complete campaign in a haunted valley, with maps, monsters and forty new magic items."


def raw(n, **kw):
    d = {"type": "sale", "title": f"Quest number {n} of the valley PDF", "shop_id": f"shop{n}", "source": "recipe", "price_now": 10.0,
         "price_was": 50.0, "currency": "USD", "url": f"https://shop{n}.example/p", "hints": {"description": TEXT},
         "checked_at": "2026-12-28T02:00:00+00:00"}
    d.update(kw)
    return d


def page(title, now=10.0, was=50.0, currency="USD", weight=0):
    """A product page as Paizo's: the shop's data in a script, the same prices in the text."""
    data = {"product_attributes": {"instock": True, "purchasable": True, "weight": {"value": weight}, "price": {
        "without_tax": {"value": now, "currency": currency}, "rrp_without_tax": {"value": was, "currency": currency}}}}
    return mock.Mock(body=f"""<html><head><title>{title}</title></head><body><h1>{title}</h1><b class="price">${now:.2f}</b> <s>${was:.2f}</s>
        <script>var BCData = {json.dumps(data)};</script></body></html>""".encode(), encoding="utf-8")


def pick(deals, load=None, data=None, known=None, **kw):
    entries = [{"type": d["type"], "id": d["url"], "url": d["url"], "title": d["title"], "saved_usd": d["price_was"] - d["price_now"]} for d in deals]
    by_url = {d["url"]: d for d in deals}

    def shown(url):
        d = by_url[url]
        return page(d["title"], d["price_now"], d["price_was"], d["currency"], weight=1 if d["type"] == "physical" else 0)
    return best.pick(entries, by_url, "2026-12-28", now=NOW, known={} if known is None else known, page=load or shown,
                     data=data or mock.Mock(side_effect=FetchError("dead", "x", "no")), shops=[], **kw)


class Ranking(unittest.TestCase):
    def test_biggest_savings_first_and_no_more_than_asked(self):
        out, _ = pick([raw(1, price_was=20.0), raw(2, price_was=110.0), raw(3, price_was=60.0)], size=2)
        self.assertEqual([d["saved_usd"] for d in out], [100.0, 50.0])

    def test_a_deal_that_saves_less_than_ranked_gives_way_to_the_next(self):
        deals = [raw(1, price_was=110.0), raw(2, price_was=60.0), raw(3, price_was=59.0), raw(4, price_was=40.0)]
        now = {d["url"]: d["price_was"] for d in deals} | {deals[1]["url"]: 50.0}       # ranked at 50 saved, saves 40 today
        out, _ = pick(deals, size=2, load=lambda u: page(next(d["title"] for d in deals if d["url"] == u), 10.0, now[u]))
        self.assertEqual([d["saved_usd"] for d in out], [100.0, 49.0])

    def test_one_edition_of_a_book(self):
        out, why = pick([raw(1, title="The Blight PDF (5e)"), raw(2, title="The Blight PDF (PF)")])
        self.assertEqual(len(out), 1)

    def test_no_limit_per_shop_or_for_bundles(self):
        deals = [raw(n, shop_id="one", title=f"Bundle {n} of the valley PDF") for n in range(40)]
        self.assertEqual(len(pick(deals)[0]), 40)

    def test_the_version_that_saves_most_is_the_one_shown(self):
        out, why = pick([raw(1, title="The Blight PDF", price_was=30.0), raw(2, title="The Blight Deluxe PDF", price_was=90.0)])
        self.assertEqual([d["saved_usd"] for d in out], [80.0])
        self.assertEqual(why["another version of a deal in the list"], 1)


    def test_one_product_in_many_versions(self):
        def key(title, source="shopify-api"):
            return best.product_key({"title": title, "source": source})
        for a, b in (("Dune: Adventures in the Imperium | Roll20 VTT", "Dune - Adventures in the Imperium – Core Rulebook Standard Edition"),
                     ("Tome of Beasts 1 (2023) Limited Edition + PDF Bundle", "Tome of Beasts 1 Limited Edition (2023)")):
            self.assertEqual(key(a), key(b))
        self.assertNotEqual(key("Rogue Trader", "bundle-page"), key("Rogue Trader Core Rulebook"))
        self.assertNotEqual(key("The Necromancer's Game: Player's Handbook"), key("The Necromancer's Game: Game Master's Guide"))


class UnitedStates(unittest.TestCase):
    def test_printed_products_need_a_shop_that_delivers_there(self):
        deals = [raw(1, type="physical"), raw(2, type="physical"), raw(3, type="physical"), raw(4, title="Big Book (Hardcover + PDF)")]
        out, why = pick(deals, known={"shop1": {"ships": True}, "shop2": {"ships": False}})
        both = pick(deals[3:], known={"shop4": {"ships": True}})[0]
        self.assertEqual(both[0]["type"], "physical")
        self.assertEqual([d["title"] for d in out], [deals[0]["title"]])
        self.assertEqual((why["no delivery to the United States"], why["delivery to the United States unknown"]), (1, 2))

    def test_shopify_shops_say_where_they_deliver(self):
        d = raw(1, type="physical", source="shopify-api", currency="CAD", price_now=15.0, price_was=74.0)
        variant = {"id": 1, "title": "Default Title", "price": 997, "compare_at_price": 5000, "available": True, "requires_shipping": True}

        def load(url):
            if ".js?" in url:
                return mock.Mock(body=json.dumps({"title": d["title"], "variants": [variant]}).encode())
            p = page(d["title"], 9.97, 50.0)
            p.body += b'<script>Shopify.currency = {"active":"USD","rate":"1.0"};</script>'
            return p
        for country, count in (("US", 1), ("CA", 0)):
            out, _ = pick([d], load=load, data=lambda url: {"ships_to_countries": [country]})
            self.assertEqual(len(out), count)
        out, _ = pick([d], load=load, known={"shop1": {"ships": True, "via": "by hand"}})
        self.assertEqual((out[0]["price_now"], out[0]["price_was"], out[0]["currency"], out[0]["approx"]), (9.97, 50.0, "USD", False))

    def test_other_currencies_are_converted_and_marked(self):
        out, _ = pick([raw(1, currency="GBP", price_now=10.0, price_was=30.0)])
        self.assertEqual((out[0]["price_now"], out[0]["currency"], out[0]["approx"]), (12.78, "USD", True))


class SecondReading(unittest.TestCase):
    def test_the_next_in_line_takes_the_place_of_a_deal_that_fails(self):
        deals = [raw(n, price_was=100.0 - n) for n in range(1, 6)]
        failed = []

        def load(url):
            n = int(url[len("https://shop")])
            return page(deals[n - 1]["title"], was=10.0 if n == 2 else 100.0 - n)
        out, why = pick(deals, load=load, size=3, failed=failed)
        self.assertEqual([d["url"][12] for d in out], ["1", "3", "4"])
        self.assertEqual([f["reason"] for f in failed], ["no discount any more"])

    def test_the_site_shows_what_the_second_reading_found(self):
        out, _ = pick([raw(1)], load=lambda u: page(raw(1)["title"], 12.0, 40.0))
        self.assertEqual((out[0]["price_now"], out[0]["price_was"], out[0]["saved_usd"], out[0]["discount_pct"]), (12.0, 40.0, 28.0, 70))

    def test_a_check_that_breaks_refuses_the_deal(self):
        out, why = pick([raw(1)], load=mock.Mock(side_effect=RuntimeError))
        self.assertEqual((out, why["check failed (RuntimeError)"]), ([], 1))


class Bundles(unittest.TestCase):
    d = {"type": "bundle", "title": "Valley Bundle", "shop_id": "s"}

    def test_the_shops_list_is_what_the_card_says(self):
        about = "<p>All of it!</p><p>This bundle includes:</p> <ul><li>Core Book</li><li>Maps <ul><li>North</li></ul></li><li>GM Screen</li></ul><ul><li>Other</li></ul>"
        self.assertEqual(best.contents(self.d, about, ""), "Includes Core Book, Maps and GM Screen.")
        self.assertEqual(best.contents(self.d, "<p>It contains <a>Auspex</a>, <a>Belluae</a>, and <a>Deadline</a>. Buy it.</p>", ""),
                         "Includes Auspex, Belluae and Deadline.")
        self.assertRegex(best.contents(self.d, "Contents: <ul>" + "".join(f"<li>Volume number {n} of the long saga</li>" for n in range(30)) + "</ul>", ""),
                         r"^Includes .* and 2\d more\.$")

    def test_a_bundle_of_holding(self):
        page = ('<p>For just <strong>US$20</strong> you get all <em>four</em> titles (retail value <strong>$90</strong>), including <a><em>Core</em></a>, '
                '<a><em>Screen</em></a> and these:</p>\n<ul><li><a>Atlas</a></li></ul><p><a>Not in it</a></p>')
        self.assertEqual(best.contents(dict(self.d, shop_id="bundle-of-holding"), "", page), "Includes Core, Screen, Atlas and 1 more.")

    def test_no_list_or_no_bundle(self):
        self.assertIsNone(best.contents(self.d, "<p>The best gift for a gamer.</p>", ""))
        self.assertIsNone(best.contents(dict(self.d, type="sale", title="Core Book"), "Contents: <ul><li>One</li><li>Two</li></ul>", ""))


class Description(unittest.TestCase):
    def test_notes_and_empty_phrases_are_not_descriptions(self):
        self.assertEqual(best.tidy("Note: This product is designed for the 2014 edition. " + TEXT), TEXT)
        self.assertEqual(best.tidy(TEXT + " Normal price $96, now $60!"), TEXT)
        for text in ("By Atlas Games Shop.", "PDF bundle of RPG books.", "", None, "Maps, Hardcover, Player Options."):
            self.assertIsNone(best.tidy(text))

    def test_preorder_notes_are_skipped_and_the_whole_text_is_read_after_them(self):
        notes = ("Preorder: estimated shipping for the physical copy is Q2 2027. The current draft PDFs download immediately, and the final files "
                 "will be sent when they're ready. Digital extras (printable cards, VTT tokens) are still in production and will be sent when they're ready. ")
        real = "Includes everything in Nimble: the core rules, the heroes, the monsters and the adventures."
        self.assertIsNone(best.tidy(notes + "Includes ev"))                # what the reader keeps: 300 characters
        d = {"title": "Nimble All-In Deluxe", "url": "https://nimblerpg.com/products/x", "source": "shopify-json", "hints": {"description": notes + "Includes ev"}}
        self.assertEqual(best.describe(d, "", f"<p>{notes}</p><p>{real}</p>"), real)
        self.assertIsNone(best.describe(d, "", ""))

    def test_a_text_cut_to_a_stub_gives_way_to_a_longer_one(self):
        cut = "The Nimble 2nd Edition 6 book set in a beau"
        real = "The Nimble 2nd Edition 6 book set in a beautiful slipcase, with foil covers and ribbons for every book."
        d = {"title": "Nimble Slipcase Set", "url": "https://nimblerpg.com/products/x", "source": "shopify-json", "hints": {"description": cut}}
        self.assertEqual(best.describe(d, "", real), real)
        self.assertEqual(best.describe(d, "", real + "Includes the files."), real + " Includes the files.")
        self.assertEqual(best.describe(d, "", ""), "The Nimble 2nd Edition 6 book set in a…")
        body = '{"description":"Welcome \U0001f389 to a set with\\u0020everything \\"you\\" need to play this game at your own table tonight, with friends."}'
        self.assertEqual(best.describe(dict(d, hints={}), body),
                         'Welcome \U0001f389 to a set with everything "you" need to play this game at your own table tonight, with friends.')

    def test_the_digital_version_does_not_promise_what_only_the_printed_one_has(self):
        box = "For groups who want all of Nimble 2nd Edition, core and expansion, in one storage box."
        real = "It has the core rules, eleven heroes, the monsters and everything the expansion adds to them."
        d = {"title": "Nimble Complete Set", "url": "https://nimblerpg.com/products/x", "source": "shopify-json", "hints": {"description": box}}
        self.assertEqual(best.describe(d, "", real), box)
        self.assertEqual(best.describe(d, "", real, digital=True), real)

    def test_a_deal_without_one_is_left_out(self):
        self.assertEqual(pick([raw(1, hints={})])[0], [])


class DriveThruText(unittest.TestCase):
    def test_the_whole_text_is_used_because_the_short_one_joins_words(self):
        d = {"title": "Heart of St. Bathus (5e)", "url": "https://www.drivethrurpg.com/product/1/x", "source": "drivethrurpg-api",
             "hints": {"description": "Borne by a PaladinStolen by a Demon in the dark, he now lies suspended between life and death."}}
        about = "<p>Borne by a Paladin</p><p>Stolen by a <em>Demon</em>, he now lies suspended between life and death.</p>"
        self.assertEqual(best.describe(d, "", about), "Borne by a Paladin Stolen by a Demon, he now lies suspended between life and death.")
        self.assertIn("this box . . . lots", best.tidy("You will love what is in this box . . . lots of journals and cards!"))
        self.assertIn("PaladinStolen", best.describe(d, "", ""))           # without it, what the reader has


if __name__ == "__main__":
    unittest.main()
