"""The site shows only the best deals (user, 28 Dec 2026): the 100 that save the most money.

pick() walks the deals from the biggest saving down and keeps one when all of this holds:
  - it is not another version of a product already kept: each product once, in the version that saves the most
  - somebody in the United States can buy it: digital, or its shop delivers there (delivers_to_us)
  - reading it again at its shop, now, confirms product, version, price, old price, stock and format (scraper.recheck)
  - it has a picture and a real description; for a bundle, what is included when the shop lists it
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
from scraper.recheck import BLOCKS, Wrong, look, words

BEST = 100
US_DELIVERY = ROOT / "data" / "shops" / "us-delivery.json"
META_DAYS = 30                 # a Shopify shop's delivery countries are asked again after this long
DESCRIPTION_CHARS = 220
READERS = 16                   # shops read at the same time
# US dollars for one unit (European Central Bank, 24 Dec 2026).
USD_RATES = {"USD": 1, "EUR": 1.0695, "GBP": 1.2775, "CAD": 0.6962, "AUD": 0.6517}

EDITION_WORDS = re.compile(
    r"\+ pdf bundle\b|\b(core rulebook|rulebook|core book|corebook|pdf|hardback|hardcover|softcover|paperback|pocket edition|special edition|limited edition|standard edition|collector'?s edition|"
    r"deluxe|digital|print|roll20|foundry|fantasy grounds|vtt|restock|set|book|the|a|and|for|5e|5th edition|d&d|pf|ose|osr)\b", re.I)
GERMAN_ETC = re.compile(r"\b(der|die|das|und|ist|ein|eine|für|mit|von|les|des|est|dans|pour|una|los|las|para|della|sono)\b", re.I)


# ---------------------------------------------------------------- United States

def load_delivery(path=US_DELIVERY):
    return json.loads(path.read_text()) if path.exists() else {}


def delivers_to_us(d, known, date, load=fetch_json):
    """-> True, False, or None when nobody knows. `known` is us-delivery.json; Shopify answers are added to it.
    Raises Wrong when nobody knows because the shop refused our robot."""
    sid = d["shop_id"]
    row = known.get(sid)
    if d.get("source") == "shopify-api" and (row is None or row.get("via") == "meta.json" and
                                             _days(row["checked"], date) > META_DAYS):
        p = urllib.parse.urlsplit(d["url"])
        url = f"{p.scheme}://{p.netloc}/meta.json"
        try:
            countries = load(url).get("ships_to_countries") or []
        except (FetchError, ValueError, AttributeError) as e:
            if not row and getattr(e, "kind", None) in BLOCKS:
                raise Wrong(f"delivery page does not open ({e.kind})", blocked=True, retry=url if e.kind == "blocked" else None)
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
    r"pre-?orders?\b[^.!?]*[.!?]+\s*|"                                          # 2027-01-01, Nimble: when it ships, not what it is
    r"[^.!?]{0,120}\b(?:download immediately|still in production|estimated shipping)\b[^.!?]*[.!?]+\s*|"
    r"authors?:.{0,250}?isbn:\s*[\d-]+\s+|"
    r"[^.!?]{0,60}\$\d+(?:\.\d\d)?[^.!?]*[.!?]+\s*)", re.I)
SHOP_TEXT = re.compile(r"official store for|publisher of your", re.I)      # the shop's text on every page
EMPTY = re.compile(r"^(?:by [^.]{1,60}\.|pdf bundle\b.*|(?:[\w&' ./-]+, )*[\w&' ./-]+\.)$", re.I)


# What only the printed version has: a card that sells the digital one must not promise it (2027-01-02, Nimble Complete Set).
PRINT_ONLY = re.compile(r"\b(?:storage box|slipcase|printed (?:version|copy)|physical (?:version|copy))\b", re.I)
DIGITAL = re.compile(r"\b(?:digital|pdf)\b", re.I)


def tidy(text, title="", whole=False, digital=False):
    """Shop text -> a card description, or None when it says nothing about the product. whole: the shop does not cut its text."""
    t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(html.unescape(text or "")))).strip()
    t = re.sub(r"(?<=\w) ([,.;:!?])(?=\s|$)(?!\s*\.)", r"\1", t)            # "<em>Necropolis</em>, but" without a gap
    t = re.sub(r"(?<=[a-z][.!?])(?=[A-Z][a-z]+ )", " ", t)      # "more fun.Includes the digital files"
    rest = t[len(title):].lstrip(" :.-–!") if title and t.lower().startswith(title.lower()) else ""
    t = t if rest[:1].islower() else rest or t                # "Gangs of Titan City is a new ..." keeps its subject
    while FILLER.match(t):
        t = FILLER.sub("", t, count=1)
    # a price inside the shop's text is often an old one and would contradict the card
    t = " ".join(s for s in re.split(r"(?<=[.!?])(?<!vs\.)\s+", t)
                 if not re.search(r"\$\s?\d(?!.{0,12}million)", s) and not (digital and PRINT_ONLY.search(s))).strip()
    if len(t) < 40 or SHOP_TEXT.match(t) or EMPTY.match(t) and len(t) < 80 or words(t) <= words(title):
        return None
    if len(t) <= DESCRIPTION_CHARS:                           # the scraper cuts long texts at 300 characters
        if whole and t[-1].isalnum():
            return t + "."
        return t if t[-1] in ".!?…\"”’')" else t.rsplit(" ", 1)[0].rstrip(" ,;:-–") + "…"
    m = re.match(r"(.{80,%d}[.!?])\s" % DESCRIPTION_CHARS, t)
    return m.group(1) if m else t[:DESCRIPTION_CHARS].rsplit(" ", 1)[0].rstrip(" ,;:-–") + "…"


BUNDLE = re.compile(r"\b(bundle|mega-?bundle|package|collection)\b", re.I)
INCLUDES = re.compile(r"\b(?:contents|includes?|contains?|comes with|you(?:'ll| will)? get)\b(?P<rest>[^<:.!?]{0,60}):?", re.I)
SAYS = re.compile(r"\b(?:(?:bundle|package|set|collection)\b.{0,40}\b(?:includes|contains)|a collection of|more than \d+|bundle is for|all (?:two|three|four|five|six|seven|eight|nine|ten|\d+))\b", re.I)
NUMBERS = dict(zip("two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen "
                   "nineteen twenty".split(), range(2, 21)))


def _plain(markup):
    return re.sub(r"\s+([,.!?])", r"\1", re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup or "")))).strip(" ,;:.\xa0")


def _list(items, total=None):
    """-> "Includes A, B, C and 5 more." within DESCRIPTION_CHARS, or None for fewer than two items."""
    names = [re.sub(r"(?i)\b(core rulebook|book|kit) \1$", r"\1", re.split(r"[!?] |, plus ", i)[0]) for i in items]
    names = list(dict.fromkeys(n for n in names if len(n) > 2))
    total = max(total or 0, len(names))
    if len(names) < 2 or max(map(len, names)) > 110:          # paragraphs, not a list of things
        return None
    kept = []
    for n in names:
        if len("Includes " + ", ".join(kept + [n])) > DESCRIPTION_CHARS - 15:
            break
        kept.append(n)
    if not kept:
        return None
    left = total - len(kept)
    comma = "; " if any("," in n for n in kept) else ", "     # "Level 1, A-F" is one thing, not two
    return "Includes " + (comma.join(kept) + f" and {left} more." if left else comma.join(kept[:-1]) + f" and {kept[-1]}.")


def contents(d, about, body):
    """What a bundle holds, from the list in the shop's own text; None when the shop gives no list or this is no bundle."""
    if d.get("shop_id") == "bundle-of-holding":
        m = re.search(r"For just\s*(?:<[^>]+>\s*)*US\$.*?(?::</p>\s*<ul>.*?</ul>|</p>)", body, re.S)
        if not m:
            return None
        count = re.search(r"you get (?:all )?(?:<em>)?(\w+)", m.group(0))
        titles = re.findall(r"<a\b[^>]*>(.*?)</a>", m.group(0).split("including", 1)[-1], re.S)
        return _list([_plain(t) for t in titles], NUMBERS.get(count.group(1).lower()) if count else None)
    if d["type"] != "bundle" and not BUNDLE.search(d["title"]):
        return None
    text = re.sub(r"<!--.*?-->", " ", about or "", flags=re.S)
    for m in INCLUDES.finditer(text):
        after = text[m.end():]
        ul = re.match(r"\s*(?:</?(?:p|strong|b|em|i|span|h\d|br|div|meta)\b[^>]*>\s*|:\s*)*<ul\b[^>]*>(.*)", after, re.S | re.I)
        if ul:
            items, depth = [], 0                              # only the list's own lines, not the lists inside them
            for tag in re.finditer(r"<(/?)(ul|ol|li)\b[^>]*>([^<]*(?:<(?!/?(?:ul|ol|li)\b)[^<]*)*)", "<ul>" + ul.group(1), re.S | re.I):
                closing, name, inner = tag.groups()
                if name.lower() != "li":
                    depth += -1 if closing else 1
                    if not depth:
                        break
                elif not closing and depth == 1:
                    items.append(_plain(inner))
            found = _list(items)
        else:                                                 # "This bundle contains <a>X</a>, <a>Y</a> and <a>Z</a>."
            sentence = re.split(r"</p>|</div>", (m.group("rest") or "") + after, maxsplit=1)[0]
            linked = re.search(r"<(?:a|em)\b", sentence)
            line = re.sub(r"^(?:the|both|all)\b", "", _plain(sentence).split(". ")[0]).strip()
            parts = [re.sub(r"^and ", "", p.strip()) for p in line.split(",")]
            found = _list(parts) if linked and len(parts) > 2 and max(map(len, parts)) < 60 else None
        if found:
            return found
    says = [t for t in re.split(r"(?<=[.!?])\s+", _plain(re.sub(r"</(?:p|h\d|li|div)>", ". ", text)).replace("!.", "!").replace("..", "."))
            if SAYS.search(t) and "$" not in t and 40 <= len(t) <= DESCRIPTION_CHARS]
    return re.sub(r"\W*[:;]\W*$", ".", says[0]) if says else None


def _unescape(text):
    """The text of a JSON string found in a page."""
    try:
        return json.loads(f'"{text}"', strict=False)
    except ValueError:
        return text.replace("\\/", "/").replace("\\n", " ").replace('\\"', '"')


def describe(d, body, about="", digital=False):
    """about: the shop's whole text. DriveThruRPG's short one, which the reader has, joins the last word of a line to the next."""
    h = d.get("hints") or {}
    ld = [_unescape(m)
          for m in re.findall(r'"description"\s*:\s*"((?:[^"\\]|\\.)+)"', body)]
    blocks = [m.group(1).split("<style")[0] for m in (re.search(p + r'[^>]*>(.{60,4000})', body, re.S) for p in
              ('id="tab-description"', 'itemprop="description"', 'class="formatted_description')) if m]
    stub = None
    for text in [about if d.get("source") == "drivethrurpg-api" else None, h.get("description"), h.get("blurb"), h.get("short_blurb"), *_meta(body, "og:description"),
                 *_meta(body, "description"), *blocks, *ld, about]:
        t = tidy(text, d["title"], whole=".itch.io/" in d["url"], digital=digital)
        if t and not (t.endswith("…") and len(t) < 80):
            return t
        stub = stub or t                                      # "The Nimble 2nd Edition 6 book set in a…": only if nothing says more
    return stub


# ---------------------------------------------------------------- the list

def edition_key(title):
    """The same for "The Blight (5e)", "The Blight (PF)" and "The Blight PDF"."""
    t = re.sub(r"^[a-z]{2}\d{3,5}l?\s|\([^)]*\)|\[[^\]]*\]", " ", title.lower())     # "AG3721 " is a stock code
    t = EDITION_WORDS.sub(" ", t)
    return " ".join(re.findall(r"[a-z0-9]+", t)) or title.lower()


def product_key(d):
    """One product, whatever its version. A bundle named after a game ("Rogue Trader") is not that game's rulebook."""
    return ("bundle: " if d.get("source") == "bundle-page" else "") + edition_key(d["title"])


def _foreign(d):
    text = " ".join(str((d.get("hints") or {}).get(k) or "") for k in ("description", "blurb"))
    return not_english(d["title"]) or len(GERMAN_ETC.findall(d["title"] + " " + text)) >= 4


def _look_ahead(deals, size, check):
    """Read the deals that would be the list if every one held, all shops at the same time (one request at a time per shop)."""
    products, first = set(), []
    for d in deals:
        key = product_key(d)
        if len(first) < size and key not in products and not _foreign(d):
            products.add(key)
            first.append(d)
    with concurrent.futures.ThreadPoolExecutor(max_workers=READERS) as pool:
        list(pool.map(check, first))


def pick(entries, raw, date, now=None, size=BEST, known=None, page=fetch, data=fetch_json, shops=None, failed=None):
    """entries: site deals with saved_usd; raw: {url: the scraper's deal}. -> (best deals, Counter of why others are out).
    failed: a list that gets one {title, shop, url, saved_usd, reason, blocked} for every deal the second reading refused."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    known = load_delivery() if known is None else known
    shops = load_shops() if shops is None else shops
    out, why, products, looked = [], collections.Counter(), set(), {}

    def check(d):
        if d["url"] not in looked:
            try:
                looked[d["url"]] = look(d, now, page, shops)
            except Wrong as e:
                looked[d["url"]] = e
            except Exception as e:                       # a page nobody foresaw is a deal nobody checked
                looked[d["url"]] = Wrong(f"check failed ({type(e).__name__})")
        return looked[d["url"]]

    def refuse(e, reason, blocked=False, retry=None):
        why[reason] += 1
        if failed is not None:
            d = raw[e["url"]]
            failed.append({"title": d["title"], "shop": d.get("shop"), "url": d["url"], "saved_usd": e["saved_usd"],
                           "reason": reason, "blocked": blocked, **({"retry": retry} if retry else {})})

    ranked = sorted((e for e in entries if e.get("saved_usd")), key=lambda e: (-e["saved_usd"], e["id"]))
    _look_ahead([raw[e["url"]] for e in ranked], size, check)
    for e in ranked:
        # A deal can save less at the second reading than it was ranked by, so go on while the next one may still beat the last.
        if len(out) >= size and e["saved_usd"] <= sorted((o["saved_usd"] for o in out), reverse=True)[size - 1]:
            break
        d = raw[e["url"]]
        key = product_key(d)
        problem = "another version of a deal in the list" if key in products else "not in English" if _foreign(d) else None
        if problem:
            why[problem] += 1
            continue
        seen = check(d)
        rate = None if isinstance(seen, Wrong) else USD_RATES.get(seen.currency)
        if isinstance(seen, Wrong) or not rate:
            if isinstance(seen, Wrong):
                refuse(e, str(seen), seen.blocked, seen.retry)
            else:
                refuse(e, "currency we cannot convert")
            continue
        if seen.printed:
            try:
                ships = delivers_to_us(d, known, date, data)
            except Wrong as wrong:
                refuse(e, str(wrong), wrong.blocked, wrong.retry)
                continue
            problem = None if ships else "no delivery to the United States" if ships is False else "delivery to the United States unknown"
        summary = None if problem else contents(d, seen.about, seen.body) or describe(
            d, seen.body, seen.about, digital=not seen.printed and bool(DIGITAL.search(seen.version or "")))
        if problem or not summary:
            why[problem or "no description"] += 1
            continue
        price_now, price_was = round(seen.now * rate, 2), round(seen.was * rate, 2)
        out.append(dict(e, url=seen.url, price_now=price_now, price_was=price_was, currency="USD", approx=seen.currency != "USD",
                        saved_usd=round(price_was - price_now, 2), discount_pct=round(100 * (price_was - price_now) / price_was),
                        summary=summary, format=seen.version, ends=seen.ends, verified="page" if seen.body else "source",
                        price_seen=True if seen.body else None,
                        type="physical" if seen.printed else "bundle" if d["type"] == "bundle" else "sale"))
        products.add(key)
    out.sort(key=lambda e: -e["saved_usd"])
    return out[:size], why
