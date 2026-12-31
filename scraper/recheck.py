"""The last check before a deal goes on the site: read it again, now, from the shop itself.

look(d) opens the shop's own product data AND the page a visitor lands on, and returns what they say today (Seen).
It raises Wrong(reason) when anything does not hold; scraper.best then takes the next deal in line.

  product    the name is still the one we read, with the same edition words and numbers
  version    the version we price ("Book + PDF") still exists, the link opens it, and it is not for other countries only
  price      the current price comes from the shop's product data and is also visible on the page
  old price  the same: in the product data and visible on the page, outside the blocks of related products
  stock      the shop says it can be bought now; a sale with an end date has not ended
  format     printed or digital, as the shop states it (it ships / it has a weight / the version's name)

Where only one of the two can be read:
  DriveThruRPG        its pages refuse robots: product data only (its public API)
  bundles             the page is the shop's data
  any other web shop  the page only: both prices, "in stock" and the format must be stated on it
  itch.io             the page only; it refuses our cloud machine, so the Mac opens it (scraper.mac)
"""
import dataclasses
import datetime
import html as html_lib
import json
import re
import urllib.parse

from scraper.common import FetchError, fetch, is_discount, load_shops, money
from scraper.trim import _AMOUNT, _SYMBOL, normalize_money, trim

DRIVETHRU_API = "https://api.drivethrurpg.com/api/vBeta/products/"
BLOCKS = ("blocked", "robots")          # kinds of FetchError that mean: the shop refused our robot
NO_ROBOTS = ("drivethrurpg.com",)

PRINT = re.compile(r"\b(hardcover|hardback|softcover|paperback|print(?:ed)?|physical|box(?:ed)?|slipcase|dice|cards?|deck|screen|poster|book ?\+|leatherette)\b", re.I)
DIGITAL = re.compile(r"\b(pdfs?|digital|e-?books?|epub|vtt|roll20|foundry|fantasy grounds|mp3|stl)\b", re.I)
EDITION = re.compile(r"\b(pdf|hardcover|softcover|paperback|pocket|deluxe|limited|special|standard|collector'?s|digital|bundle|"
                     r"roll20|foundry|5e|pf|ose|osr|\d+(?:st|nd|rd|th|e)?|i{1,3}|iv|vi{0,3})\b", re.I)
_PLACE = r"(?:U\.?K\.?|United Kingdom|E\.?U\.?|Europe(?:an)?(?: Union)?|Canad(?:a|ian)|AU|Australian?|NZ|New Zealand|Germany|France|Japan|ROW)"
ELSEWHERE = re.compile(
    rf"\b{_PLACE}\b(?: (?:customers?|orders?|shipping|residents?|backers?))?[ -]+[Oo]nly\b|"
    rf"\b[Oo]nly (?:ships?|available|sold|for sale|for|in|to)(?: (?:to|in|within|for))?(?: (?:the|customers in))* {_PLACE}\b|"
    rf"\b(?:ships?|shipping|available|sold)(?: to| in| within)? only (?:to|in|within)(?: the)? {_PLACE}\b|"
    r"\b(?:not (?:available|for sale|sold|shipped|ship)|(?:do|can)(?:es)?(?:n't| ?not) ship|no shipping|outside|excluding|except)"
    r"(?: (?:to|in|of|for|within))?(?: the)? (?:USA?|U\.S\.A?\.?|United States|North America)\b|\b[Nn]on-US\b")
SOLD_OUT = {"OutOfStock", "SoldOut", "Discontinued"}
BUYABLE = {"InStock", "LimitedAvailability", "OnlineOnly", "PreOrder", "BackOrder", "PreSale"}


class Wrong(Exception):
    """The deal does not hold. str() is the reason, counted in the daily report.
    blocked: the shop refused our robot, so nobody knows whether the deal holds; the owner is told (scraper.blocked).
    retry: the page that refused this connection and may answer the Mac's (scraper.mac); not set when robots.txt says no."""

    def __init__(self, reason, blocked=False, retry=None):
        super().__init__(reason)
        self.blocked, self.retry = blocked, retry


@dataclasses.dataclass
class Seen:
    now: float
    was: float
    currency: str
    printed: bool
    url: str
    version: str = None      # "Hardcover", "Book + PDF"; None when the product comes in one version
    ends: str = None
    body: str = ""
    about: str = ""         # the shop's own product text (HTML)


def refuses_robots(url):
    host = urllib.parse.urlsplit(url).netloc
    return any(host == h or host.endswith("." + h) for h in NO_ROBOTS)


# ---------------------------------------------------------------- the pieces

def words(text):
    return {w for w in re.findall(r"[a-z0-9]+", html_lib.unescape(text or "").lower()) if len(w) > 2}


def same_product(want, got):
    """Two names of one product: nearly all words in common, and exactly the same edition words and numbers."""
    def marks(t):
        return {m.lower() for m in EDITION.findall(html_lib.unescape(t or ""))}
    a, b = words(want), words(got)
    return bool(a) and marks(want) == marks(got) and len(a & b) >= 0.8 * max(len(a), len(b))


def is_printed(text):
    """-> True, False, or None when the words do not say."""
    return True if PRINT.search(text or "") else False if DIGITAL.search(text or "") else None


def _open(load, url):
    try:
        return load(url)
    except FetchError as e:
        raise Wrong(f"page does not open ({e.kind})", blocked=e.kind in BLOCKS, retry=e.url if e.kind == "blocked" else None)


def _json(load, url):
    try:
        resp = _open(load, url)
        return json.loads(resp.body)
    except ValueError:
        raise Wrong("the shop's data cannot be read")


def _page(load, url):
    resp = _open(load, url)
    return resp.body.decode(getattr(resp, "encoding", None) or "utf-8", "ignore")


def names_on(body):
    metas = [t for t in re.findall(r"<meta\b[^>]*>", body, re.I) if re.search(r'["\']og:title["\']', t)]
    found = [m.group(1) or m.group(2) for m in (re.search(r'content\s*=\s*(?:"([^"]*)"|\'([^\']*)\')', t) for t in metas) if m]
    return " ".join(html_lib.unescape(x or "") for x in found + re.findall(r"<title[^>]*>(.*?)</title>", body, re.S | re.I)[:1]
                    + [re.sub(r"<[^>]+>", " ", h) for h in re.findall(r"<h1\b[^>]*>(.*?)</h1>", body, re.S | re.I)])


def prices_shown(text):
    """Every amount next to a currency sign, on either side of it ("Volume 2 $20.00 $60.00" -> 2, 20, 60)."""
    found = re.findall(rf"{_SYMBOL}[ \xa0]?({_AMOUNT})", text, re.I) + re.findall(rf"({_AMOUNT})[ \xa0]?{_SYMBOL}", text, re.I)
    return {normalize_money(x) for x in found}


def _on_page(d, body, url, now, was, slack=0.0):
    """The page is this product and shows both prices, outside the blocks of related products. -> the prices it shows.
    slack: cents the two may differ by, for shops that convert their prices to dollars."""
    want = words(d["title"])
    if len(want & words(names_on(body))) < min(2, len(want)):
        raise Wrong("page shows something else")
    shown = prices_shown(trim(body, url)["text"])

    def seen(price, reason):
        near = min(shown, key=lambda x: abs(x - price), default=None)
        if near is None or abs(near - price) > slack + 1e-9:
            raise Wrong(reason)
        return near
    return seen(now, "price not on its page"), seen(was, "old price not on its page")


def _discount(now, was):
    if not is_discount(now, was):
        raise Wrong("no discount any more")


# ---------------------------------------------------------------- one reader per kind of shop

def _shopify(d, load):
    p = _json(load, d["url"] + ".js?country=US")
    if not same_product(d["title"], p.get("title")):
        raise Wrong("page shows something else")
    variants = p.get("variants") or []
    name = (d.get("hints") or {}).get("variant")
    same = [v for v in variants if v.get("title") == (name or "Default Title")] or (variants if len(variants) == 1 and not name else [])
    if not same:
        raise Wrong("the version on sale is gone")
    v = same[0]
    if v.get("available") is not True:
        raise Wrong("sold out")
    now, was = money(v.get("price"), 2), money(v.get("compare_at_price"), 2)
    _discount(now, was)
    # several versions: without ?variant= the page can open on another one, with another price
    url = d["url"] + (f"?variant={v['id']}" if len(variants) > 1 else "")
    body = _page(load, url + ("&" if "?" in url else "?") + "country=US")
    m = re.search(r'Shopify\.currency\s*=\s*\{[^}]*"active"\s*:\s*"([A-Z]{3})"', body)
    if not m:
        raise Wrong("currency not stated")
    rate = re.search(r'Shopify\.currency\s*=\s*\{[^}]*"rate"\s*:\s*"([\d.]+)"', body)
    now, was = _on_page(d, body, url, now, was, slack=0.03 if rate and float(rate.group(1)) != 1 else 0.0)
    text = f"{d['title']} {name or ''}"
    only_pdf = re.fullmatch(r"\s*(?:pdf|digital|e-?book)(?: only| version| edition)?\s*", name or "", re.I)
    printed = not only_pdf and (bool(v.get("requires_shipping")) or bool(PRINT.search(text)) and not DIGITAL.search(text))
    return Seen(now, was, m.group(1), printed, url, name, body=body), p.get("description")


def _woocommerce(d, load, shop):
    slug = urllib.parse.urlsplit(d["url"]).path.rstrip("/").rsplit("/", 1)[-1]
    base = ((shop or {}).get("recipe") or {}).get("api_base")
    if not base:
        raise Wrong("cannot be checked again at its shop")
    found = _json(load, f"{base.rstrip('/')}/products?slug={slug}")
    p = next((x for x in found if isinstance(x, dict) and x.get("permalink", "").rstrip("/") == d["url"].rstrip("/")), None) if isinstance(found, list) else None
    if not p or not same_product(d["title"], p.get("name")):
        raise Wrong("page shows something else")
    if not (p.get("is_in_stock") and p.get("is_purchasable")):
        raise Wrong("sold out")
    prices = p.get("prices") or {}
    unit = prices.get("currency_minor_unit", 2)
    now, was = money(prices.get("price"), unit), money(prices.get("regular_price"), unit)
    _discount(now, was)
    if prices.get("price_range"):
        raise Wrong("several versions at different prices")
    body = _page(load, d["url"])
    _on_page(d, body, d["url"], now, was)
    form = " ".join(t.get("name", "") for a in p.get("attributes") or [] if a.get("name", "").lower() == "format" for t in a.get("terms") or [])
    return Seen(now, was, prices.get("currency_code"), is_printed(f"{form} {d['title']}"), d["url"], body=body), p.get("description")


def _bigcommerce_data(body):
    m = re.search(r"BCData = (\{.*?\});", body)
    try:
        return json.loads(m.group(1)).get("product_attributes") if m else None
    except ValueError:
        return None


def _web_page(d, load, shop):
    """Any other shop. Paizo and other BigCommerce shops carry the product's data in the page, apart from what it shows."""
    from scraper.readers.generic import Selector, _title, parse_page
    body = _page(load, d["url"])
    info = parse_page(body, d["url"], (shop or {}).get("recipe"))
    if not same_product(d["title"], info["title"] if info else _title(Selector(body), None)):
        raise Wrong("page shows something else")
    stock = set(re.findall(r'"availability"\s*:\s*"[^"]*?(\w+)"', body))
    data = _bigcommerce_data(body)
    version = None
    if data:
        price = data.get("price") or {}
        cur = (price.get("without_tax") or price.get("with_tax") or {})
        old = (price.get("rrp_without_tax") or price.get("rrp_with_tax") or price.get("non_sale_price_without_tax") or {})
        now, was, currency = money(cur.get("value")), money(old.get("value")), cur.get("currency")
        if not (data.get("instock") and data.get("purchasable")):
            raise Wrong("sold out")
        printed = True if ((data.get("weight") or {}).get("value") or 0) > 0 else is_printed(d["title"])
        chosen = next(iter((data.get("selected_attributes") or {}).values()), None)
        m = chosen and re.search(rf'data-product-attribute-value="{chosen}"[^>]*>\s*(?:<span[^>]*>)?([^<]+)', body)
        version = html_lib.unescape(m.group(1)).strip() if m else None
    elif not info:
        raise Wrong("price not on its page")
    else:
        now, was, currency = info["price_now"], info["price_was"], info["currency"]
        if not stock & BUYABLE:
            raise Wrong("sold out" if stock & SOLD_OUT else "stock not stated")
        printed = is_printed(d["title"])
    _discount(now, was)
    if stock and stock <= SOLD_OUT:
        raise Wrong("sold out")
    if not currency:
        raise Wrong("currency not stated")
    _on_page(d, body, d["url"], now, was)
    return Seen(now, was, currency, printed, d["url"], version, (info or {}).get("ends"), body), None


def _itch(d, load, now_utc):
    """itch.io: the page's own data has price, currency and end of the sale; the buy box has the button and the old price."""
    from scraper.readers.generic import Selector, _jsonld_nodes, parse_amount
    body = _page(load, d["url"])
    sel = Selector(body)
    p = next((n for n in _jsonld_nodes(sel) if n.get("@type") == "Product"), {})
    offer = p.get("offers") if isinstance(p.get("offers"), dict) else {}
    if not same_product(d["title"], p.get("name")):
        raise Wrong("page shows something else")
    if not sel.css(".buy_row a.buy_btn"):
        raise Wrong("sold out")
    old = sel.css(".buy_row .original_price")
    now, was = money(offer.get("price")), parse_amount(str(old[0].get_all_text())) if old else None
    _discount(now, was)
    end = offer.get("priceValidUntil")
    end = datetime.datetime.fromisoformat(end.replace("Z", "+00:00")) if end else None
    if end and end <= now_utc:
        raise Wrong("ended")
    if not offer.get("priceCurrency"):
        raise Wrong("currency not stated")
    _on_page(d, body, d["url"], now, was)
    printed = False if sel.css(".uploads .upload, .upload_list_widget .upload") else None      # files to download
    about = sel.css(".formatted_description")
    return Seen(now, was, offer["priceCurrency"], printed, d["url"], ends=end.date().isoformat() if end else None, body=body), \
        str(about[0].html_content) if about else None


def _drivethrurpg(d, load):
    h = d.get("hints") or {}
    if h.get("prices_doubtful"):
        raise Wrong("the publisher's list prices are broken")
    a = ((_json(load, f"{DRIVETHRU_API}{h.get('product_id')}").get("data") or {}).get("attributes")) or {}
    if a.get("productId") not in (None, h.get("product_id")) or not same_product(d["title"], (a.get("description") or {}).get("name")):
        raise Wrong("page shows something else")
    if a.get("status") is not True or a.get("enabled") not in ("enabled", True):
        raise Wrong("sold out")
    same = [o for o in a.get("options") or [] if o.get("optionValueName") == h.get("option") and o.get("enabled")]
    if not same:
        raise Wrong("the version on sale is gone")
    o = min(same, key=lambda o: money(o.get("price")) or 0)
    now, was = money(o.get("price")), money(o.get("msrp"))
    _discount(now, was)
    return Seen(now, was, "USD", o.get("type") != "digital", d["url"], o.get("optionValueName")), (a.get("description") or {}).get("description")


def _bundle(d, load, now_utc):
    from scraper.readers import bundles
    body = _page(load, d["url"])
    if d.get("shop_id") == "humble-bundle":
        p = bundles.parse_humble_bundle(body)
        if not p or not p["tiers"] or not same_product(d["title"], p["name"]):
            raise Wrong("page shows something else")
        end = p["end"] and datetime.datetime.fromisoformat(p["end"][:19]).replace(tzinfo=datetime.timezone.utc)
        # Humble's value is that of everything, so it is compared with the price of everything, not of the first tier
        now, was, currency = p["tiers"][-1]["price"], p["msrp"], p["currency"]
    else:
        p = bundles.parse_boh_bundle(body)
        if not same_product(d["title"], p["title"]):
            raise Wrong("page shows something else")
        end = p["ends_ts"] and datetime.datetime.fromtimestamp(int(p["ends_ts"]), datetime.timezone.utc)
        now, was, currency = p["now"], p["was"], "USD"
    if not end:
        raise Wrong("end date not stated")
    if end <= now_utc:
        raise Wrong("ended")
    _discount(now, was)
    return Seen(now, was, currency, False, d["url"], ends=end.date().isoformat(), body=body), None


# ---------------------------------------------------------------- all together

def look(d, now=None, load=fetch, shops=None):
    """d: the scraper's deal. -> Seen, or raises Wrong(reason)."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    shop = next((s for s in (load_shops() if shops is None else shops) if s.get("id") == d.get("shop_id")), None)
    if d.get("ends") and d["ends"] < now.date().isoformat():
        raise Wrong("ended")
    source = d.get("source")
    if source == "drivethrurpg-api":
        seen, text = _drivethrurpg(d, load)
    elif refuses_robots(d["url"]):
        raise Wrong("cannot be checked again at its shop", blocked=True)
    elif re.search(r"(^|\.)itch\.io$", urllib.parse.urlsplit(d["url"]).netloc):
        seen, text = _itch(d, load, now)
    elif source == "shopify-api":
        seen, text = _shopify(d, load)
    elif source == "woocommerce-api":
        seen, text = _woocommerce(d, load, shop)
    elif source == "bundle-page":
        seen, text = _bundle(d, load, now)
    else:
        seen, text = _web_page(d, load, shop)
    if seen.printed is None:
        raise Wrong("printed or digital not stated")
    about = " ".join([d["title"], seen.version or "", re.sub(r"<[^>]+>", " ", text or (d.get("hints") or {}).get("description") or "")])
    if ELSEWHERE.search(html_lib.unescape(about)):
        raise Wrong("only for other countries")
    seen.ends = seen.ends or d.get("ends")
    seen.about = text or ""
    return seen
