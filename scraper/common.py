"""Shared pieces for every shop reader: paths, polite fetching, the deal record.

Every reader returns a list of deals built with make_deal(). run.py writes them to
data/deals/raw/<date>-scraper.json, the same place and shape the old agents used,
so scripts/build_deals.py checks them unchanged.
"""
import datetime
import json
import pathlib
import re
import threading
import time
import unicodedata
import urllib.parse
import urllib.robotparser

from scrapling.fetchers import Fetcher

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOPS = ROOT / "data" / "shops" / "shops.json"
RAW = ROOT / "data" / "deals" / "raw"
TESTSET = ROOT / "data" / "testset"
# Every site that blocks us (good-bot rule: we never get around a block, we write it down).
# Updated by fetch() as blocks happen; the daily report lists it.
BLOCKED_SITES = ROOT / "data" / "shops" / "blocked-sites.json"

# Honest bot name, the only place it is defined. The page explains who we are and how to ask us to stop
# (text in agents/bot-page.md). robotparser matches the part before the "/", so a shop's robots.txt
# rules for "RPGHuntBot" apply to us.
UA = "RPGHuntBot/1.0 (+https://samueleonelia.github.io/rpghunt/bot.html)"
# Hosts we never request, whatever the caller asks: DriveThruRPG's website sits behind a bot wall we do not
# try to pass. Its data comes from api.drivethrurpg.com only (scraper/readers/drivethrurpg.py).
NEVER_FETCH = {"www.drivethrurpg.com", "drivethrurpg.com"}
DELAY = 1.5          # seconds between two requests to the same site
# Shopify counts our requests across ALL its shops together, so every Shopify shop shares one lane: one
# request at a time, SHOPIFY_DELAY apart (24 Dec 2026: 41 shops, 199 pages, no refusal; 8 at once: HTTP 429).
SHOPIFY = "shopify"
SHOPIFY_DELAY = 2.0
MAX_RETRY_AFTER = 120   # longest wait we accept from a "slow down" answer before trying again
BLOCKED = {202, 401, 403, 406, 503}   # 202: a "prove you are human" page instead of the shop (CoolStuffInc)
# A bot-wall page served with HTTP 200 (Amazon robot check, Cloudflare challenge), judged by its <title>.
BOT_WALL_TITLES = ("robot check", "just a moment", "attention required", "are you a robot",
                   "access denied", "verify you are human")
_TITLE = re.compile(rb"<title[^>]*>(.*?)</title>", re.I | re.S)
TYPES = {"sale", "bundle", "physical", "free"}
# Plain requests: our own User-Agent, no made-up Google referer, no browser impersonation,
# retries handled in fetch(). Impersonation is off on purpose: with it, Shopify served
# Exalted Funeral's products.json without compare-at prices (0 sale items instead of 213).
_OPTS = {"headers": {"User-Agent": UA}, "stealthy_headers": False, "impersonate": None,
         "retries": 1, "timeout": 30}


class FetchError(Exception):
    """A page we could not read. kind: blocked | dead | robots | error."""
    def __init__(self, kind, url, detail=""):
        super().__init__(f"{kind}: {url} {detail}".strip())
        self.kind, self.url, self.detail = kind, url, detail


_blocks_lock = threading.Lock()


def note_block(url, reason, today=None):
    """Write down that a site blocked us: data/shops/blocked-sites.json, one row per host.
    Never raises: a failed note must not stop a read."""
    host = _host(url).removeprefix("www.")
    today = today or datetime.date.today().isoformat()
    try:
        with _blocks_lock:
            sites = json.loads(BLOCKED_SITES.read_text()) if BLOCKED_SITES.exists() else {}
            row = sites.setdefault(host, {"first_seen": today, "reasons": {}})
            row["last_seen"] = today
            row["reasons"][reason] = today
            row["example_url"] = url
            BLOCKED_SITES.parent.mkdir(parents=True, exist_ok=True)
            BLOCKED_SITES.write_text(json.dumps(dict(sorted(sites.items())), indent=1) + "\n")
    except (OSError, ValueError):
        pass


def bot_wall_title(body):
    """-> the page title when an HTML body is a bot-wall page, else None."""
    m = _TITLE.search(body[:20000] if isinstance(body, bytes) else b"")
    title = m.group(1).decode("utf-8", "ignore").strip().lower() if m else ""
    return title if any(t in title for t in BOT_WALL_TITLES) else None


# One lock and one clock per lane, so a lane never gets two requests at once and always gets its rest.
# A lane is one site, or all Shopify shops together. Different lanes run in parallel.
_lane_locks, _lane_last, _robots = {}, {}, {}
_guard = threading.Lock()
_shopify_hosts = None


def _host(url):
    return urllib.parse.urlsplit(url).netloc.lower()


def _known_shopify():
    """Hosts of the Shopify shops in shops.json (read once), plus those fetch() recognised since."""
    global _shopify_hosts
    with _guard:
        if _shopify_hosts is None:
            _shopify_hosts = {_host(s["store_url"]).removeprefix("www.") for s in load_shops()
                              if s.get("platform") == SHOPIFY}
        return _shopify_hosts


def _lane(host):
    """-> (lane name, seconds of rest between two requests in it)."""
    if host.endswith(".myshopify.com") or host.removeprefix("www.") in _known_shopify():
        return SHOPIFY, SHOPIFY_DELAY
    return host, DELAY


def _header(resp, name):
    return next((v for k, v in (getattr(resp, "headers", None) or {}).items() if k.lower() == name), None)


def _get(url):
    """One request in its lane: waits for its turn and its rest."""
    host = _host(url)
    lane, delay = _lane(host)
    if lane == SHOPIFY and url.startswith("http://"):   # every Shopify shop has https; some saved links are older
        url = "https://" + url[len("http://"):]
    with _guard:
        lock = _lane_locks.setdefault(lane, threading.Lock())
    with lock:
        wait = delay - (time.monotonic() - _lane_last.get(lane, float("-inf")))
        if wait > 0:
            time.sleep(wait)
        try:
            resp = Fetcher.get(url, **_OPTS)
        finally:
            _lane_last[lane] = time.monotonic()
        if lane != SHOPIFY and str(_header(resp, "powered-by") or "").lower() == SHOPIFY:
            _known_shopify().add(host.removeprefix("www."))   # a shop we did not know: same lane from now on
        if resp.status == 429 and lane == SHOPIFY:            # the whole lane rests, not only this shop
            time.sleep(_retry_after(resp, 15))
        return resp


def _retry_after(resp, default):
    """Seconds the site asks us to wait (its Retry-After), between `default` and MAX_RETRY_AFTER."""
    asked = str(_header(resp, "retry-after") or "")
    return min(max(int(asked) if asked.isdigit() else 0, default), MAX_RETRY_AFTER)


_robots_locks = {}


def _allowed(url):
    host = _host(url)
    with _guard:
        lock = _robots_locks.setdefault(host, threading.Lock())
    with lock:  # one robots.txt fetch per site, even when many threads start at once
        return _allowed_locked(url, host)


def _allowed_locked(url, host):
    with _guard:
        rp = _robots.get(host)
    if rp is None:
        rp = urllib.robotparser.RobotFileParser()
        try:
            r = _get(f"https://{host}/robots.txt")
            rp.parse(r.body.decode("utf-8", "ignore").splitlines() if r.status == 200 else [])
        except Exception:
            rp.parse([])  # no robots.txt readable: nothing is disallowed
        with _guard:
            _robots[host] = rp
    return rp.can_fetch(UA, url)


def fetch(url, tries=3):
    """GET a page politely. Returns a Scrapling Response (.status, .body, .json(), .css()).

    Respects robots.txt, rests between requests to one site (all Shopify shops count as one site),
    backs off on HTTP 429 and tries again on a server error (5xx).
    Raises FetchError when the page is blocked, gone, or disallowed.
    """
    host = _host(url)
    if host in NEVER_FETCH:
        note_block(url, "bot wall (known, never fetched)")
        raise FetchError("blocked", url, "never fetched: this host serves a bot wall")
    if not _allowed(url):
        note_block(url, "robots.txt disallows us")
        raise FetchError("robots", url, "disallowed by robots.txt")
    for attempt in range(tries):
        last = attempt == tries - 1
        try:
            resp = _get(url)
        except Exception as e:
            if last:
                raise FetchError("error", url, type(e).__name__)
            continue
        if resp.status == 429:
            if not last and _lane(host)[0] != SHOPIFY:      # the Shopify lane has already rested in _get()
                time.sleep(_retry_after(resp, 15 * (attempt + 1)))
            continue
        if resp.status in BLOCKED:
            note_block(url, f"HTTP {resp.status}")
            raise FetchError("blocked", url, f"HTTP {resp.status}")
        if resp.status >= 500:
            if last:
                raise FetchError("error", url, f"HTTP {resp.status}")
            time.sleep(5)
            continue
        if resp.status >= 400:
            raise FetchError("dead", url, f"HTTP {resp.status}")
        wall = bot_wall_title(resp.body)
        if wall:
            note_block(url, f"bot wall page ({wall[:40]})")
            raise FetchError("blocked", url, f"bot wall page: {wall[:60]}")
        return resp
    note_block(url, "rate limit (HTTP 429 after retries)")
    raise FetchError("blocked", url, "HTTP 429 after retries")


def fetch_json(url):
    return fetch(url).json()


def plain(text):
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def norm_url(url):
    """Comparable form of a URL: no scheme, no www, no query, no trailing slash.
    Game Nerdz writes some products as products.php?productId=N: there the number is the product, so it stays."""
    p = urllib.parse.urlsplit(url or "")
    host = p.netloc.lower().removeprefix("www.")
    product = re.search(r"(?:^|&)(productId=\d+)", p.query)
    return host + p.path.rstrip("/") + (f"?{product[1]}" if product else "")


_DTRPG_PRODUCT = re.compile(r"^/(?:[a-z]{2}/)?product/(\d+)(?:/|$)")


def drivethru_product_id(url):
    """Product id from a www.drivethrurpg.com product link (/product/<id>/<slug>, also /en/product/...);
    None for anything else. The API reader and EN World links both carry this id, the slug may differ."""
    p = urllib.parse.urlsplit(url or "")
    host = p.netloc.lower().split(":")[0]
    if host not in ("drivethrurpg.com", "www.drivethrurpg.com"):
        return None
    m = _DTRPG_PRODUCT.match(p.path)
    return int(m.group(1)) if m else None


def money(value, minor_unit=None):
    """'12.50', 1250 (with minor_unit=2) or 12.5 -> 12.5; None when missing or not a number."""
    if value in (None, ""):
        return None
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return round(n / 10 ** minor_unit, 2) if minor_unit else round(n, 2)


def make_deal(*, shop, type, title, url, price_now, price_was, currency, source,
              found_via, game=None, format=None, ends=None, hints=None, notes=None):
    """One deal in the raw format build_deals.py reads.

    shop: the shop entry from shops.json (its id and name are copied).
    source: which reader saw it (shopify-api, woocommerce-api, itch-data, drivethrurpg-api, bundle-page, jsonld, recipe).
    hints: free facts for later checks (product type, tags, variant name...). Never a verdict.
    Prices come only from the shop's own data; a reader never guesses them.
    """
    assert type in TYPES, type
    pct = None
    if price_now is not None and price_was:
        pct = round(100 * (1 - price_now / price_was))
    return {
        "type": type,
        "title": title.strip(),
        "game": game,
        "shop": shop["name"],
        "shop_id": shop["id"],
        "url": url,
        "price_now": price_now,
        "price_was": price_was,
        "currency": currency,
        "discount_pct": pct,
        "format": format,
        "ends": ends,
        "summary": None,
        "found_via": found_via,
        "source": source,
        "confidence": "high",
        "hints": hints or {},
        "notes": notes,
        "checked_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
    }


def is_discount(price_now, price_was):
    """A real discount: both prices known and the current one lower."""
    return price_now is not None and price_was is not None and price_now < price_was


def load_shops():
    return json.loads(SHOPS.read_text()) if SHOPS.exists() else []


def save_shops(shops):
    SHOPS.parent.mkdir(parents=True, exist_ok=True)
    SHOPS.write_text(json.dumps(shops, ensure_ascii=False, indent=1) + "\n")
