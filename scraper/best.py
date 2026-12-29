"""The site shows only the best deals (user, 28 Dec 2026): the 100 that save the most money.

pick() walks the deals from the biggest saving down and keeps one when all of this holds:
  - it is not another edition of a deal already kept, and its shop and the digital bundles are under their limits
  - somebody in the United States can buy it: digital, or its shop delivers there (delivers_to_us)
  - reading it again at its shop, now, confirms product, version, price, old price, stock and format (scraper.recheck)
  - it has a picture and a real description
  - its price is in US dollars: what a Shopify shop shows a US visitor, else converted and marked approximate
The site shows what the second reading found, not what the night's reading found. A deal that fails gives its place
to the next in line, so the list stays at 100 as long as enough deals hold.

Where a shop delivers: Shopify shops say it in /meta.json (ships_to_countries). For the others the answer comes
from their shipping page, by hand, in data/shops/us-delivery.json. No answer = printed products are not shown.
"""
import collections
import concurrent.futures
import datetime
import html
import json
import re
import urllib.parse

from scraper.check import not_english
from scraper.common import ROOT, FetchError, fetch, fetch_json, load_shops
from scraper.recheck import Wrong, look, words

BEST = 100
PER_SHOP = 15
DIGITAL_BUNDLES = 20
US_DELIVERY = ROOT / "data" / "shops" / "us-delivery.json"
META_DAYS = 30                 # a Shopify shop's delivery countries are asked again after this long
DESCRIPTION_CHARS = 220
READERS = 16                   # shops read at the same time
# US dollars for one unit (European Central Bank, 24 Dec 2026).
USD_RATES = {"USD": 1, "EUR": 1.0695, "GBP": 1.2775, "CAD": 0.6962, "AUD": 0.6517}

DIGITAL_SHOPS = {"drivethrurpg", "bundle-of-holding", "humble-bundle", "itch"}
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


# ---------------------------------------------------------------- description

def _meta(body, name):
    out = []
    for tag in re.findall(r"<meta\b[^>]*>", body, re.I):
        if re.search(r'(?:property|name)\s*=\s*["\']%s["\']' % re.escape(name), tag, re.I):
            m = re.search(r'content\s*=\s*"([^"]*)"|content\s*=\s*\'([^\']*)\'', tag, re.S)
            if m:
                out.append(html.unescape(html.unescape(m.group(1) or m.group(2) or "")))
    return out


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
    if len(t) < 40 or SHOP_TEXT.match(t) or EMPTY.match(t) and len(t) < 80 or words(t) <= words(title):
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


def _bundle(d, digital):
    return digital and (d["type"] == "bundle" or bool(BUNDLE_WORDS.search(d["title"])))


class _Limits:
    """One edition of a book, so many deals per shop, so many digital bundles."""

    def __init__(self):
        self.editions, self.shops, self.bundles = set(), collections.Counter(), 0

    def refuse(self, d, digital):
        if edition_key(d["title"]) in self.editions:
            return "another edition of a deal in the list"
        if self.shops[d["shop_id"]] >= PER_SHOP:
            return f"over {PER_SHOP} from one shop"
        if _bundle(d, digital) and self.bundles >= DIGITAL_BUNDLES:
            return f"over {DIGITAL_BUNDLES} digital bundles"
        return None

    def add(self, d, digital):
        self.editions.add(edition_key(d["title"]))
        self.shops[d["shop_id"]] += 1
        self.bundles += _bundle(d, digital)


def _foreign(d):
    text = " ".join(str((d.get("hints") or {}).get(k) or "") for k in ("description", "blurb"))
    return not_english(d["title"]) or len(GERMAN_ETC.findall(d["title"] + " " + text)) >= 4


def _look_ahead(deals, size, check):
    """Read the deals that would be the list if every one held, all shops at the same time (one request at a time per shop)."""
    limits, first = _Limits(), []
    for d in deals:
        digital = is_digital(d)
        if len(first) < size and not limits.refuse(d, digital) and not _foreign(d):
            limits.add(d, digital)
            first.append(d)
    with concurrent.futures.ThreadPoolExecutor(max_workers=READERS) as pool:
        list(pool.map(check, first))


def pick(entries, raw, date, now=None, size=BEST, known=None, page=fetch, data=fetch_json, shops=None, failed=None):
    """entries: site deals with saved_usd; raw: {url: the scraper's deal}. -> (best deals, Counter of why others are out).
    failed: a list that gets one {title, shop, url, reason} for every deal the second reading refused."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    known = load_delivery() if known is None else known
    shops = load_shops() if shops is None else shops
    out, why, limits, looked = [], collections.Counter(), _Limits(), {}

    def check(d):
        if d["url"] not in looked:
            try:
                looked[d["url"]] = look(d, now, page, shops)
            except Wrong as e:
                looked[d["url"]] = e
            except Exception as e:                       # a page nobody foresaw is a deal nobody checked
                looked[d["url"]] = Wrong(f"check failed ({type(e).__name__})")
        return looked[d["url"]]

    ranked = sorted((e for e in entries if e.get("saved_usd")), key=lambda e: (-e["saved_usd"], e["id"]))
    _look_ahead([raw[e["url"]] for e in ranked], size, check)
    for e in ranked:
        if len(out) >= size:
            break
        d = raw[e["url"]]
        problem = limits.refuse(d, is_digital(d)) or ("not in English" if _foreign(d) else None)
        if problem:
            why[problem] += 1
            continue
        seen = check(d)
        rate = None if isinstance(seen, Wrong) else USD_RATES.get(seen.currency)
        if isinstance(seen, Wrong) or not rate:
            reason = str(seen) if isinstance(seen, Wrong) else "currency we cannot convert"
            why[reason] += 1
            if failed is not None:
                failed.append({"title": d["title"], "shop": d.get("shop"), "url": d["url"], "reason": reason})
            continue
        problem = limits.refuse(d, not seen.printed)     # the shop's own word on the format can differ from our guess
        if not problem and seen.printed:
            ships = delivers_to_us(d, known, date, data)
            problem = None if ships else "no delivery to the United States" if ships is False else "delivery to the United States unknown"
        summary = None if problem else describe(d, seen.body)
        if problem or not summary:
            why[problem or "no description"] += 1
            continue
        price_now, price_was = round(seen.now * rate, 2), round(seen.was * rate, 2)
        out.append(dict(e, url=seen.url, price_now=price_now, price_was=price_was, currency="USD", approx=seen.currency != "USD",
                        saved_usd=round(price_was - price_now, 2), discount_pct=round(100 * (price_was - price_now) / price_was),
                        summary=summary, format=seen.version, ends=seen.ends, verified="page" if seen.body else "source",
                        price_seen=True if seen.body else None,
                        type="physical" if seen.printed else "bundle" if d["type"] == "bundle" else "sale"))
        limits.add(d, not seen.printed)
    out.sort(key=lambda e: -e["saved_usd"])
    return out, why
