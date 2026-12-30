"""Every way a wrong deal could reach the site, tried on purpose."""
import datetime
import json
import types
import unittest

from scraper import recheck
from scraper.common import FetchError

NOW = datetime.datetime(2026, 12, 29, 6, 0, tzinfo=datetime.timezone.utc)
TITLE = "Atlas of the Sunken Valley, Volume 2"


def resp(body):
    return types.SimpleNamespace(body=(body if isinstance(body, str) else json.dumps(body)).encode(), encoding="utf-8")


def html(title=TITLE, prices="<b>$20.00</b> <s>$60.00</s>", script="", related=""):
    return (f"<html><head><title>{title}</title></head><body><h1>{title}</h1>{prices}<script>{script}</script>"
            f'<div class="related-products">Another book {related}</div></body></html>')


def reason(d, load):
    try:
        recheck.look(d, NOW, load, SHOPS)
    except recheck.Wrong as e:
        return str(e)
    return "passed"


SHOPS = [{"id": "woo", "recipe": {"api_base": "https://woo.example/wp-json/wc/store/v1"}},
         {"id": "paizo", "recipe": {"price_now": ".now", "price_was": ".rrp"}}]


class Shopify(unittest.TestCase):
    deal = {"title": TITLE, "url": "https://s.example/products/atlas", "source": "shopify-api", "shop_id": "s", "hints": {"variant": "Book + PDF"}}

    def load(self, page=None, title=TITLE, currency="USD", **variant):
        v = {"id": 7, "title": "Book + PDF", "price": 2000, "compare_at_price": 6000, "available": True, "requires_shipping": True, **variant}
        self.opened = []

        def get(url):
            self.opened.append(url)
            if ".js?" in url:
                return resp({"title": title, "variants": [{"id": 1, "title": "PDF", "price": 900, "compare_at_price": None, "available": True}, v]})
            return resp(page or html(script='Shopify.currency = {"active":"%s","rate":"1.0"};' % currency))
        return get

    def test_a_right_deal_opens_on_the_version_it_prices(self):
        load = self.load()
        seen = recheck.look(self.deal, NOW, load, SHOPS)
        self.assertEqual((seen.now, seen.was, seen.currency, seen.printed, seen.version), (20.0, 60.0, "USD", True, "Book + PDF"))
        self.assertEqual(seen.url, "https://s.example/products/atlas?variant=7")
        self.assertEqual(self.opened[-1], "https://s.example/products/atlas?variant=7&country=US")

    def test_a_converted_price_may_differ_by_a_few_cents(self):
        def page(rate):
            return html(prices="<b>$20.02</b> <s>$60.00</s>", script='Shopify.currency = {"active":"USD","rate":"%s"};' % rate)
        self.assertEqual(recheck.look(self.deal, NOW, self.load(page=page("1.304")), SHOPS).now, 20.02)
        self.assertEqual(reason(self.deal, self.load(page=page("1.0"))), "price not on its page")

    def test_wrong_ones(self):
        cur = 'Shopify.currency = {"active":"USD"};'
        for want, kw in {
            "sold out": {"available": False},
            "no discount any more": {"compare_at_price": None},
            "the version on sale is gone": {"title_": "Book"},
            "price not on its page": {"price": 1500},
            "old price not on its page": {"page": html(prices="<b>$20.00</b>", script=cur, related="<s>$60.00</s>")},
            "currency not stated": {"page": html()},
        }.items():
            v = kw.pop("title_", None)
            load = self.load(**kw)
            d = dict(self.deal, hints={"variant": "Boxed Set"}) if v else self.deal
            self.assertEqual(reason(d, load), want)

    def test_another_product_volume_or_edition(self):
        for title in ("Bestiary of the Northern Wastes", TITLE.replace("2", "3"), TITLE + " Pocket Edition", TITLE + " PDF"):
            self.assertEqual(reason(self.deal, self.load(title=title)), "page shows something else", title)

    def test_versions_for_other_countries(self):
        for name in ("Hardcover & PDF (UK Only)", "Book, EU only", "Print (Canadian customers only)", "Print - not available in the US"):
            d = dict(self.deal, hints={"variant": name})
            load = self.load()

            def get(url, load=load, name=name):
                r = load(url)
                return resp(r.body.decode().replace("Book + PDF", name)) if ".js?" in url else r
            self.assertEqual(reason(d, get), "only for other countries", name)

    def test_ordinary_words_are_not_a_country_rule(self):
        for text in ("Only in the dark do the lights of Europe go out.", "Join us only if you dare", "The only guide to Canada's haunted north",
                     "A setting outside the usual", "We ship to the US, UK and EU"):
            self.assertIsNone(recheck.ELSEWHERE.search(text), text)


class WooCommerce(unittest.TestCase):
    deal = {"title": TITLE, "url": "https://woo.example/product/atlas/", "source": "woocommerce-api", "shop_id": "woo", "hints": {}}

    def load(self, page=None, form="Print", **kw):
        p = {"name": TITLE, "permalink": self.deal["url"], "is_in_stock": True, "is_purchasable": True, "attributes": [{"name": "Format", "terms": [{"name": form}]}],
             "prices": {"price": "2000", "regular_price": "6000", "currency_code": "USD", "currency_minor_unit": 2}, **kw}
        return lambda url: resp([p]) if "wp-json" in url else resp(page or html())

    def test_right_and_wrong(self):
        self.assertTrue(recheck.look(self.deal, NOW, self.load(), SHOPS).printed)
        self.assertFalse(recheck.look(self.deal, NOW, self.load(form="PDF"), SHOPS).printed)
        self.assertEqual(reason(self.deal, self.load(form="?")), "printed or digital not stated")
        self.assertEqual(reason(self.deal, self.load(is_in_stock=False)), "sold out")
        self.assertEqual(reason(self.deal, self.load(page=html(prices="<b>$20.00</b>"))), "old price not on its page")
        self.assertEqual(reason(self.deal, self.load(permalink="https://woo.example/product/other/")), "page shows something else")


class Paizo(unittest.TestCase):
    deal = {"title": TITLE, "url": "https://p.example/atlas/", "source": "recipe", "shop_id": "paizo", "hints": {}}

    def page(self, was=60.0, weight=1.5, instock=True, prices='<b class="now">$20.00</b> <s class="rrp">$60.00</s>', related=""):
        price = {"without_tax": {"value": 20.0, "currency": "USD"}, **({"rrp_without_tax": {"value": was, "currency": "USD"}} if was else {})}
        data = {"product_attributes": {"instock": instock, "purchasable": True, "weight": weight and {"value": weight}, "price": price}}
        return lambda url: resp(html(prices=prices, script=f"var BCData = {json.dumps(data)};", related=related))

    def test_a_printed_book_without_a_format_word_is_printed(self):
        self.assertTrue(recheck.look(self.deal, NOW, self.page(), SHOPS).printed)
        self.assertEqual(reason(self.deal, self.page(weight=None)), "printed or digital not stated")

    def test_the_false_discounts_of_27_december(self):
        """No sale: the shop's data has no old price, and the only one on the page belongs to a related product."""
        load = self.page(was=None, prices='<b class="now">$20.00</b>', related='<s class="rrp">$60.00</s>')
        self.assertEqual(reason(self.deal, load), "no discount any more")
        self.assertEqual(reason(self.deal, self.page(instock=False)), "sold out")


class Others(unittest.TestCase):
    def test_drivethrurpg_is_read_from_its_api_never_its_pages(self):
        d = {"title": TITLE, "url": "https://www.drivethrurpg.com/product/5/x", "source": "drivethrurpg-api", "shop_id": "drivethrurpg",
             "hints": {"product_id": 5, "option": "PDF"}}

        def load(**kw):
            o = {"optionValueName": "PDF", "type": "digital", "price": 5, "msrp": 40, "enabled": True, **kw}

            def get(url):
                self.assertEqual(url, "https://api.drivethrurpg.com/api/vBeta/products/5")
                return resp({"data": {"attributes": {"status": True, "enabled": "enabled", "description": {"name": TITLE}, "options": [o]}}})
            return get
        self.assertEqual(recheck.look(d, NOW, load(), SHOPS).was, 40.0)
        self.assertEqual(reason(d, load(msrp=0)), "no discount any more")
        self.assertEqual(reason(d, load(enabled=False)), "the version on sale is gone")

    def test_itch(self):
        d = {"title": TITLE, "url": "https://a.itch.io/x", "source": "recipe", "shop_id": "itch"}

        def load(now="12.00", was="$30.00", until="2099-01-01T00:00:00Z", button='<a class="button buy_btn">Buy Now</a>', files=1):
            ld = {"@type": "Product", "name": TITLE, "offers": {"@type": "Offer", "price": now, "priceCurrency": "USD", "priceValidUntil": until}}
            return lambda url: resp(f"""<html><head><title>{TITLE}</title><script type="application/ld+json">{json.dumps(ld)}</script></head><body>
                <h1>{TITLE}</h1><div class="buy_row">{button}<span class="original_price">{was}</span> <span class="dollars">$12.00</span></div>
                <div class="uploads">{'<div class="upload">Rules.pdf</div>' * files}</div></body></html>""")
        seen = recheck.look(d, NOW, load(), SHOPS)
        self.assertEqual((seen.now, seen.was, seen.currency, seen.printed, seen.ends), (12.0, 30.0, "USD", False, "2099-01-01"))
        self.assertEqual(reason(d, load(until="2020-01-01T00:00:00Z")), "ended")
        self.assertEqual(reason(d, load(button="")), "sold out")
        self.assertEqual(reason(d, load(now="11.00")), "price not on its page")
        self.assertEqual(reason(d, load(was="$12.00")), "no discount any more")
        self.assertEqual(reason(d, load(files=0)), "printed or digital not stated")

    def test_bundles_end(self):
        d = {"title": TITLE, "url": "https://bundleofholding.com/presents/X", "source": "bundle-page", "shop_id": "bundle-of-holding"}

        def load(ends):
            return lambda url: resp(html(prices=f'For just US$20.00, retail value $60.00 <div data-component="bundle-countdown" data-ends="{ends}"></div>'))
        self.assertEqual(recheck.look(d, NOW, load(int(NOW.timestamp()) + 86400), SHOPS).ends, "2026-12-30")
        self.assertEqual(reason(d, load(int(NOW.timestamp()) - 60)), "ended")

    def test_a_page_that_is_gone(self):
        def gone(url):
            raise FetchError("dead", url, "HTTP 404")
        self.assertEqual(reason(Paizo.deal, gone), "page does not open (dead)")


if __name__ == "__main__":
    unittest.main()
