"""The site shows only the best deals (user, 28 Dec 2026): the 100 that save the most money.

pick() walks the deals from the biggest saving down and keeps one when all of this holds:
  - it is not another edition of a deal already kept, and its shop and the digital bundles are under their limits
  - somebody in the United States can buy it: digital, or its shop delivers there (delivers_to_us)
  - its page opens tonight (open_page). Shops whose pages refuse robots (DriveThruRPG, itch.io) are trusted
    only for deals their own data listed in the last day
  - its old price is on that page too, not only on a related product's
  - it has a picture and a real description
  - its price is in US dollars: what a Shopify shop shows a US visitor, else converted and marked approximate

Where a shop delivers: Shopify shops say it in /meta.json (ships_to_countries). For the others the answer comes
from their shipping page, by hand, in data/shops/us-delivery.json. No answer = printed products are not shown.
"""
import collections
import datetime
import html
import json
import re
import urllib.parse

from scraper.check import not_english
from scraper.common import ROOT, FetchError, fetch, fetch_json, is_discount, money
from scraper.trim import prices_in, trim

BEST = 100
PER_SHOP = 15
DIGITAL_BUNDLES = 20
US_DELIVERY = ROOT / "data" / "shops" / "us-delivery.json"
META_DAYS = 30                 # a Shopify shop's delivery countries are asked again after this long
TRUSTED_HOURS = 24
DESCRIPTION_CHARS = 220
# US dollars for one unit (European Central Bank, 24 Dec 2026).
USD_RATES = {"USD": 1, "EUR": 1.0695, "GBP": 1.2775, "CAD": 0.6962, "AUD": 0.6517}

DIGITAL_SHOPS = {"drivethrurpg", "bundle-of-holding", "humble-bundle", "itch"}
NO_ROBOTS = ("drivethrurpg.com", "itch.io")
PRINT_WORDS = re.compile(r"\b(hardcover|hardback|softcover|paperback|print|box(?:ed)? set|slipcase|dice|cards?|deck|screen|poster)\b", re.I)
BUNDLE_WORDS = re.compile(r"\b(bundle|collection|library package|mega-?bundle)\b", re.I)
EDITION_WORDS = re.compile(
    r"\b(pdf|hardcover|softcover|paperback|pocket edition|special edition|limited edition|standard edition|collector'?s edition|"
    r"deluxe|digital|print|roll20|foundry|fantasy grounds|vtt|restock|set|book|the|a|and|for|5e|5th edition|d&d|pf|ose|osr)\b", re.I)
GERMAN_ETC = re.compile(r"\b(der|die|das|und|ist|ein|eine|für|mit|von|les|des|est|dans|pour|una|los|las|para|della|sono)\b", re.I)


# ---------------------------------------------------------------- United States

def is_digital(d):
    if d["type"] == "physical":
        return False
    return d.get("shop_id") in DIGITAL_SHOPS or not PRINT_WORDS.search(d["title"])


def load_delivery(path=US_DELIVERY):
    return json.loads(path.read_text()) if path.exists() else {}


def delivers_to_us(d, known, date, load=fetch_json):
    """-> True, False, or None when nobody knows. `known` is us-delivery.json; Shopify answers are added to it."""
    sid = d["shop_id"]
    row = known.get(sid)
    if d.get("source") == "shopify-api" and (row is None or row.get("via") == "meta.json" and
                                             _days(row["checked"], date) > META_DAYS):
        p = urllib.parse.urlsplit(d["url"])
        url = f"{p.scheme}://{p.netloc}/meta.json"
        try:
            countries = load(url).get("ships_to_countries") or []
        except (FetchError, ValueError, AttributeError):
            return row["ships"] if row else None
        row = known[sid] = {"ships": bool({"US", "*"} & set(countries)), "via": "meta.json", "source": url, "checked": date}
    return row["ships"] if row else None


def _days(a, b):
    return (datetime.date.fromisoformat(b) - datetime.date.fromisoformat(a)).days


# ---------------------------------------------------------------- the deal's own page

def refuses_robots(url):
    host = urllib.parse.urlsplit(url).netloc
    return any(host == h or host.endswith("." + h) for h in NO_ROBOTS)


def open_page(d, now, load=fetch):
    """-> (page html or "", why not). The page must answer, still be this product, and not say it is sold out."""
    if refuses_robots(d["url"]):
        seen = datetime.datetime.fromisoformat(d["checked_at"])
        fresh = now - seen < datetime.timedelta(hours=TRUSTED_HOURS)
        return "", None if fresh else "page not seen in the last day"
    url = d["url"] + ("?country=US" if d.get("source") == "shopify-api" else "")
    try:
        resp = load(url)
    except FetchError as e:
        return "", f"page does not open ({e.kind})"
    body = resp.body.decode(getattr(resp, "encoding", None) or "utf-8", "ignore")
    names = " ".join(_meta(body, "og:title") + re.findall(r"<title[^>]*>(.*?)</title>", body, re.S | re.I)[:1])
    want, got = _words(d["title"]), _words(names)
    if d.get("shop_id") != "bundle-of-holding" and len(want & got) < min(2, len(want)):
        return "", "page shows something else"
    stock = set(re.findall(r'"availability"\s*:\s*"[^"]*?(\w+)"', body))
    if stock and stock <= {"OutOfStock", "SoldOut", "Discontinued"}:
        return "", "sold out"
    return body, None


def shows_old_price(d, body):
    """Is the old price on the deal's own page, outside the blocks of related products (scraper.trim drops those)?
    Shopify's comes from the product's own data (us_price), and digital shops have their own readers."""
    if not body or d.get("source") == "shopify-api" or d.get("shop_id") in DIGITAL_SHOPS:
        return True
    return d.get("price_was") in prices_in(trim(body, d["url"])["text"])


def _words(text):
    return {w for w in re.findall(r"[a-z0-9]+", html.unescape(text).lower()) if len(w) > 2}


def _meta(body, name):
    out = []
    for tag in re.findall(r"<meta\b[^>]*>", body, re.I):
        if re.search(r'(?:property|name)\s*=\s*["\']%s["\']' % re.escape(name), tag, re.I):
            m = re.search(r'content\s*=\s*"([^"]*)"|content\s*=\s*\'([^\']*)\'', tag, re.S)
            if m:
                out.append(html.unescape(html.unescape(m.group(1) or m.group(2) or "")))
    return out


def us_price(d, load=fetch_json):
    """-> (now, was, approximate) in US dollars, or None when there is no discount for a US visitor."""
    if d.get("source") == "shopify-api":
        try:
            variants = load(d["url"] + ".json?country=US")["product"]["variants"]
        except (FetchError, ValueError, KeyError, TypeError):
            return None
        name = (d.get("hints") or {}).get("variant") or "Default Title"
        same = [v for v in variants if v.get("title") == name] or variants[:1]
        v = same[0]
        now, was, rate = money(v.get("price")), money(v.get("compare_at_price")), USD_RATES.get(v.get("price_currency"))
        approx = v.get("price_currency") != "USD"
    else:
        now, was, rate = d["price_now"], d.get("price_was"), USD_RATES.get(d.get("currency"))
        approx = d.get("currency") != "USD"
    if not rate or not is_discount(now, was):
        return None
    return round(now * rate, 2), round(was * rate, 2), approx


# ---------------------------------------------------------------- description

# Openings that say nothing about the product: notes to buyers, codes, and sentences with an older price.
FILLER = re.compile(
    r"^(?:(?:please\s+)?note:?\s[^.!?]*[.!?]+\s*|your browser does not support[^.]*\.\s*|description\s*:?\s+|"
    r"(?:please note|if you have a code|you can also purchase)[^.!?]*[.!?]+\s*|you can also purchase.*? at a discount\s+|"
    r"authors?:.{0,250}?isbn:\s*[\d-]+\s+|"
    r"[^.!?]{0,60}\$\d+(?:\.\d\d)?[^.!?]*[.!?]+\s*)", re.I)
SHOP_TEXT = re.compile(r"official store for|publisher of your", re.I)      # the shop's text on every page
EMPTY = re.compile(r"^(?:by [^.]{1,60}\.|pdf bundle\b.*|(?:[\w&' ./-]+, )*[\w&' ./-]+\.)$", re.I)


def tidy(text, title=""):
    """Shop text -> a card description, or None when it says nothing about the product."""
    t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(html.unescape(text or "")))).strip()
    rest = t[len(title):].lstrip(" :.-–!") if title and t.lower().startswith(title.lower()) else ""
    t = t if rest[:1].islower() else rest or t                # "Gangs of Titan City is a new ..." keeps its subject
    while FILLER.match(t):
        t = FILLER.sub("", t, count=1)
    if len(t) < 40 or SHOP_TEXT.match(t) or EMPTY.match(t) and len(t) < 80 or _words(t) <= _words(title):
        return None
    if len(t) <= DESCRIPTION_CHARS:                           # the scraper cuts long texts at 300 characters
        return t if t[-1] in ".!?…\"”’')" else t.rsplit(" ", 1)[0].rstrip(" ,;:-–") + "…"
    m = re.match(r"(.{80,%d}[.!?])\s" % DESCRIPTION_CHARS, t)
    return m.group(1) if m else t[:DESCRIPTION_CHARS].rsplit(" ", 1)[0].rstrip(" ,;:-–") + "…"


def describe(d, body):
    h = d.get("hints") or {}
    ld = [m.encode().decode("unicode_escape", "ignore") if "\\u" in m else m.replace("\\/", "/").replace("\\n", " ").replace('\\"', '"')
          for m in re.findall(r'"description"\s*:\s*"((?:[^"\\]|\\.)+)"', body)]
    blocks = [m.group(1).split("<style")[0] for m in (re.search(p + r'[^>]*>(.{60,4000})', body, re.S) for p in
              ('id="tab-description"', 'itemprop="description"')) if m]
    for text in [h.get("description"), h.get("blurb"), h.get("short_blurb"), *_meta(body, "og:description"),
                 *_meta(body, "description"), *blocks, *ld]:
        t = tidy(text, d["title"])
        if t:
            return t
    return None


# ---------------------------------------------------------------- the list

def edition_key(title):
    """The same for "The Blight (5e)", "The Blight (PF)" and "The Blight PDF"."""
    t = re.sub(r"^[a-z]{2}\d{3,5}l?\s|\([^)]*\)|\[[^\]]*\]", " ", title.lower())     # "AG3721 " is a stock code
    t = EDITION_WORDS.sub(" ", t)
    return " ".join(re.findall(r"[a-z0-9]+", t)) or title.lower()


def pick(entries, raw, date, now=None, size=BEST, known=None, page=fetch, data=fetch_json):
    """entries: site deals with saved_usd; raw: {url: the scraper's deal}. -> (best deals, Counter of why others are out)."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    known = load_delivery() if known is None else known
    out, why, editions = [], collections.Counter(), set()
    shops, bundles = collections.Counter(), 0
    for e in sorted((e for e in entries if e.get("saved_usd")), key=lambda e: (-e["saved_usd"], e["id"])):
        if len(out) >= size:
            break
        d = raw[e["url"]]
        digital = is_digital(d)
        bundle = digital and (d["type"] == "bundle" or bool(BUNDLE_WORDS.search(d["title"])))
        key = edition_key(d["title"])
        if key in editions:
            why["another edition of a deal in the list"] += 1
            continue
        if shops[d["shop_id"]] >= PER_SHOP:
            why[f"over {PER_SHOP} from one shop"] += 1
            continue
        if bundle and bundles >= DIGITAL_BUNDLES:
            why[f"over {DIGITAL_BUNDLES} digital bundles"] += 1
            continue
        text = " ".join(str((d.get("hints") or {}).get(k) or "") for k in ("description", "blurb"))
        if not_english(d["title"]) or len(GERMAN_ETC.findall(d["title"] + " " + text)) >= 4:
            why["not in English"] += 1
            continue
        if not digital:
            ships = delivers_to_us(d, known, date, data)
            if not ships:
                why["no delivery to the United States" if ships is False else "delivery to the United States unknown"] += 1
                continue
        body, problem = open_page(d, now, page)
        if problem:
            why[problem] += 1
            continue
        if not shows_old_price(d, body):
            why["old price not on its page"] += 1
            continue
        price = us_price(d, data)
        if not price:
            why["no US price or no discount in it"] += 1
            continue
        summary = describe(d, body)
        if not summary:
            why["no description"] += 1
            continue
        was_now = price[1] - price[0]
        e = dict(e, price_now=price[0], price_was=price[1], currency="USD", approx=price[2], saved_usd=round(was_now, 2),
                 discount_pct=round(100 * was_now / price[1]), summary=summary,
                 type=e["type"] if digital else "physical")      # "Hardcover + PDF" is not a digital sale
        out.append(e)
        editions.add(key)
        shops[d["shop_id"]] += 1
        bundles += bundle
    out.sort(key=lambda e: -e["saved_usd"])
    return out, why
