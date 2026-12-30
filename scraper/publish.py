"""Publish (phase 4): turn the checked deals into the website's deals file.

python -m scraper.publish [--date D] [--out PATH] [--fake] [--no-images]

Input   data/deals/raw/<date>-checked.json    deals that passed the Jev check, plus the ones the browsing
                                              agent accepted (scraper.escalate appends them to the same file)
Output  --out, default data/deals/site-preview-<date>.json   same shape as docs/data/deals.json:
        {"date": ..., "deals": [...]}, every deal with exactly the old keys, best first (free first, then
        biggest discount), image from og:image, star rating from schema.org, link to docs/data/games.json,
        reviews by deal id.
Writing to docs/data/deals.json only happens with an explicit `--out docs/data/deals.json`. Anything built
with the fake Jev or the fake agent (--fake, or deals marked fake_jev / fake_agent) can only be written to a
file whose name ends in -FAKE.json.
A deal without a picture is left out of the site file; it comes back by itself on the first run that finds one.
Only the best deals are kept, see scraper/best.py. (--no-images skips the pictures and both rules.)
Image and rating come from each deal's own page (one polite request through scraper.common.fetch(); answers
are cached in data/deals/page-meta-cache.json for 14 days). The helper functions of scripts/build_deals.py
are imported, not copied.
"""
import argparse
import ast
import collections
import concurrent.futures
import datetime
import json
import pathlib
import re
import sys
import time
import urllib.parse

from scraper import best, blocked, mac, review
from scraper.common import RAW, ROOT, FetchError, fetch, load_shops, norm_url

sys.path.insert(0, str(ROOT / "scripts"))
import build_deals as old                    # noqa: E402  (image, rating, robot-check and name helpers)
from build_data import slugify               # noqa: E402

DEALS = ROOT / "data" / "deals"
META_CACHE = DEALS / "page-meta-cache.json"
CACHE_DAYS = 14                 # a page with an image is trusted this long
CACHE_DAYS_EMPTY = 2            # a page without one is tried again sooner
BLOCKS_BEFORE_SKIP = 3          # a site that refused this many pages in a row is not asked again in this run
LIVE = ROOT / "docs" / "data" / "deals.json"
IMAGE_BUDGET_SECONDS = 900      # stop opening pages after this long; the rest get their picture on the next run
LAST_STATS = {}                 # numbers of the last main() run (scraper.daily reads them for its report)
SITE_KEYS = ("type", "title", "game", "shop", "url", "price_now", "price_was", "currency", "discount_pct",
             "format", "ends", "summary", "confidence", "notes", "verified", "price_seen", "image", "rating",
             "game_id", "id", "reviews", "saved_usd", "approx")
WORKERS = 8


class PublishError(Exception):
    pass


# ---------------------------------------------------------------- catalog link

def guess_game(title, games):
    """The catalog game named in a title, or None. Whole words only, the longest name wins; names of four
    letters or fewer (Fate, Kult) must start the title. A wrong link is worse than none."""
    t = slugify(title or "").split("-")
    best = None
    for g in games:
        names = {slugify(g["name"])}
        if names and next(iter(names)).startswith("the-"):
            names.add(next(iter(names))[4:])
        for n in names:
            toks = n.split("-")
            if len(n) < 4:
                continue
            for i in range(len(t) - len(toks) + 1):
                if t[i:i + len(toks)] == toks and (len(n) > 4 or i == 0):
                    if best is None or (len(n), -i) > best[0]:
                        best = ((len(n), -i), g)
                    break
    return best[1] if best else None


# ---------------------------------------------------------------- page image and rating

def _load_cache(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def page_meta(url, load=None):
    """-> {"image", "rating", "error"} from the deal's own page."""
    if url.startswith("fixture:"):
        return {"image": None, "rating": None, "error": "fixture"}
    try:
        resp = (load or fetch)(url)
    except FetchError as e:
        return {"image": None, "rating": None, "error": e.kind}
    except Exception as e:
        return {"image": None, "rating": None, "error": type(e).__name__}
    body = resp.body.decode(getattr(resp, "encoding", None) or "utf-8", "ignore")
    if old.is_robot_check(body):
        return {"image": None, "rating": None, "error": "robot check"}
    return {"image": old.share_image(body, url), "rating": old.shop_rating(body), "error": None}


def metas_for(urls, date, cache_path=META_CACHE, load=None, workers=WORKERS, budget=None, clock=time.monotonic):
    """-> ({url: meta}, stats). One request per uncached URL, parallel across shops. URLs come in priority
    order; once `budget` seconds are used the rest are skipped (not cached, so the next run does them).
    A page that cannot be opened keeps the picture we saw earlier, however old."""
    cache = _load_cache(cache_path) if cache_path else {}
    today = datetime.date.fromisoformat(date)
    out, todo, stats = {}, [], {"cached": 0, "fetched": 0, "failed": 0, "skipped_for_time": 0}
    for u in urls:
        c = cache.get(norm_url(u))
        if c:
            age = (today - datetime.date.fromisoformat(c["date"])).days
            if 0 <= age < (CACHE_DAYS if c.get("image") else CACHE_DAYS_EMPTY):
                out[u] = c
                stats["cached"] += 1
                continue
        todo.append(u)
    start = clock()
    blocks = collections.Counter()

    def one(u):
        site = ".".join(urllib.parse.urlsplit(u).netloc.split(".")[-2:])      # every seller on itch.io is one site
        if blocks[site] >= BLOCKS_BEFORE_SKIP:
            return {"image": None, "rating": None, "error": "blocked"}
        if budget is not None and clock() - start > budget:
            return {"image": None, "rating": None, "error": "time budget"}
        m = page_meta(u, load)
        if m["error"] == "blocked":
            blocks[site] += 1
        elif not m["error"]:
            blocks[site] = 0
        return m

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for u, m in zip(todo, pool.map(one, todo)):
            before = cache.get(norm_url(u)) or {}
            out[u] = {**m, "image": before.get("image"), "rating": before.get("rating")} if m["error"] else m
            if m["error"] == "time budget":
                stats["skipped_for_time"] += 1
                continue
            stats["fetched"] += 1
            stats["failed"] += 1 if m["error"] else 0
            if not m["error"]:
                cache[norm_url(u)] = {"date": date, "image": m["image"], "rating": m["rating"]}
    if cache_path and todo:
        cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1) + "\n")
    return out, stats


# ---------------------------------------------------------------- one deal

def dedupe(deals):
    """Same product listed twice (sister domains such as modiphius.net / modiphius.us): keep the first.
    Same rule as scripts/build_deals.py: same URL, same page path and price, or same shop brand, title start and price."""
    out, seen = [], set()
    for d in deals:
        path = urllib.parse.urlsplit(d["url"]).path.rstrip("/")
        brand = old.plain(d.get("shop") or "").split()[:1]
        title = [w for w in old.plain(d["title"]).split() if w not in old.STOP][:6]
        keys = {("url", d["url"]), ("title", tuple(brand), tuple(title), d.get("price_now"))}
        if len(path) > 10:
            keys.add(("path", path, d.get("price_now")))
        if not keys & seen:
            seen |= keys
            out.append(d)
    return out


SUMMARY_CHARS = 160      # the card shows about two lines


def _categories(value):
    if isinstance(value, list):
        return [str(c) for c in value]
    try:
        parsed = ast.literal_eval(value) if isinstance(value, str) else []
    except (ValueError, SyntaxError):
        return []
    return [str(c) for c in parsed] if isinstance(parsed, (list, tuple)) else []


def facts_summary(d):
    """A plain line built from what the shop's data does say, for deals that come with no text."""
    h = d.get("hints") or {}
    if h.get("bundle_slug"):
        up = h.get("level_up_price")
        return (f"PDF bundle. Pay ${up} or more to add the bonus collection." if up else "PDF bundle of RPG books.")
    if h.get("sale_title") and (h.get("seller_name") or h.get("seller")):
        return f"{h['sale_title']} by {h.get('seller_name') or h['seller']}."
    cats = [c for c in _categories(h.get("categories")) if c.lower() not in ("uncategorized", "deals", "sale")]
    if cats:
        return ", ".join(cats[:3]) + "."
    who = h.get("seller_name") or h.get("vendor") or h.get("seller")
    if who:
        return f"By {who}."
    return None


def shop_summary(d):
    """A short card description from the shop's own product text: its first sentence, or a cut at a word
    boundary near SUMMARY_CHARS. None when the shop gave no text."""
    h = d.get("hints") or {}
    text = re.sub(r"\s+", " ", h.get("description") or h.get("blurb") or h.get("short_blurb") or "").strip()
    if not text:
        return facts_summary(d)
    m = re.match(r"(.{40,%d}?[.!?])(\s|$)" % SUMMARY_CHARS, text)
    if m:
        return m.group(1)
    if len(text) <= SUMMARY_CHARS:
        return text
    cut = text[:SUMMARY_CHARS].rsplit(" ", 1)[0].rstrip(",;:-")
    return cut + "…"


def listed_rating(d):
    """The rating the shop's own data carries (DriveThruRPG), in the site's form, or None."""
    h = d.get("hints") or {}
    if not h.get("rating") or not h.get("rating_count"):
        return None
    return {"value": float(h["rating"]), "count": int(h["rating_count"])}


def not_for_sale(d):
    """-> why a visitor cannot buy this offer ("sold out", "wholesale"), or None. Only Shopify shops tell us
    when something is sold out."""
    if (d.get("hints") or {}).get("available") is False:
        return "sold out"
    return "wholesale" if re.search(r"\bwholesale\b", d["title"], re.I) else None


def saved_usd(d):
    """Money saved in US dollars: it ranks the top deals. None (not ranked) when the price or currency is unknown."""
    now, was, rate = d.get("price_now"), d.get("price_was"), best.USD_RATES.get(d.get("currency"))
    if now is None or not was or was <= now or not rate:
        return None
    return round((was - now) * rate, 2)


def site_deal(d, games, catalog, reviews, meta):
    """One checked scraper deal -> one entry in the site's deals file (exactly SITE_KEYS)."""
    chk = d.get("check") or {}
    title, shop = d["title"].strip(), (d.get("shop") or "")
    short = shop.split(" (")[0]
    if short and title.lower().startswith(short.lower() + ":"):
        title = title[len(short) + 1:].strip()          # the shop is shown once on the card
    pct = d.get("discount_pct")
    if not pct and d.get("price_now") is not None and d.get("price_was"):
        pct = round(100 * (1 - d["price_now"] / d["price_was"]))
    game = d.get("game")
    if not game:
        g = guess_game(title, games)
        game = g["name"] if g else None
    page_seen = bool(chk.get("price_now_in_text") or chk.get("via") == "agent")
    out = {
        "type": d["type"], "title": title, "game": game, "shop": shop, "url": d["url"],
        "price_now": d["price_now"], "price_was": d.get("price_was"), "currency": d.get("currency"),
        "discount_pct": pct, "format": d.get("format"), "ends": d.get("ends"), "summary": d.get("summary") or shop_summary(d),
        "confidence": d.get("confidence", "high"), "notes": d.get("notes"),
        "verified": "page" if page_seen else "source", "price_seen": True if page_seen else None,
        "image": meta.get("image") or (d.get("hints") or {}).get("image"), "rating": meta.get("rating") or listed_rating(d),
        "game_id": catalog.get(slugify(game)) if game else None,
        "id": slugify(f"{shop} {title}")[:80],
    }
    out["reviews"] = reviews.get(out["id"], [])
    out["saved_usd"] = saved_usd(d)
    out["approx"] = False           # True: scraper.best converted the price from another currency
    return {k: out[k] for k in SITE_KEYS}


def build(date, checked, games, reviews, metas):
    """-> the site document {"date", "deals"} from checked deals. metas: {url: meta}."""
    catalog = {slugify(g["name"]): g["id"] for g in games}
    out, ids = [], set()
    for d in checked:
        entry = site_deal(d, games, catalog, reviews, metas.get(d["url"], {}))
        if entry["id"] in ids:
            continue
        ids.add(entry["id"])
        out.append(entry)
    out.sort(key=lambda d: (d["type"] != "free", -(d.get("discount_pct") or 0)))
    return {"date": date, "deals": out}


def _json(path):
    return json.loads(path.read_text()) if path.exists() else {}


def split_by_picture(deals):
    """-> (shown, hidden): a deal without a picture is not shown on the site."""
    return [d for d in deals if d.get("image")], [d for d in deals if not d.get("image")]


# ---------------------------------------------------------------- guard rails

def is_fake_input(deals):
    return any((d.get("check") or {}).get("fake_jev") or (d.get("check") or {}).get("fake_agent") for d in deals)


def resolve_out(out, date, fake):
    if out is None:
        return DEALS / f"site-preview-{date}{'-FAKE' if fake else ''}.json"
    p = pathlib.Path(out)
    return p if p.is_absolute() else pathlib.Path.cwd() / p


# ---------------------------------------------------------------- main

def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m scraper.publish")
    ap.add_argument("--date", default=datetime.date.today().isoformat())
    ap.add_argument("--out", default=None, help="default data/deals/site-preview-<date>.json; the live site file needs an explicit path")
    ap.add_argument("--fake", action="store_true", help="read the -FAKE checked file; output must end in -FAKE.json")
    ap.add_argument("--no-images", action="store_true", help="do not open the deals' pages (no image, no rating)")
    ap.add_argument("--image-budget", type=int, default=IMAGE_BUDGET_SECONDS,
                    help="seconds to spend opening pages for pictures (default 900); the rest wait for the next run")
    args = ap.parse_args(argv)

    src = RAW / f"{args.date}-checked{'-FAKE' if args.fake else ''}.json"
    if not src.exists():
        print(f"missing {src.relative_to(ROOT)}; run: python -m scraper.check --date {args.date}{' --fake' if args.fake else ''}")
        return 1
    checked = json.loads(src.read_text())
    fake = args.fake or is_fake_input(checked)
    out_path = resolve_out(args.out, args.date, fake)
    if fake and not out_path.name.endswith("-FAKE.json"):
        print(f"refused: these deals come from the fake Jev or fake agent, so the output must end in -FAKE.json (got {out_path.name})")
        return 2

    games = json.loads(old.GAMES.read_text())
    reviews = json.loads(old.REVIEWS.read_text()) if old.REVIEWS.exists() else {}
    deals = dedupe([d for d in checked if not not_for_sale(d)])
    refused = collections.Counter(filter(None, map(not_for_sale, checked)))
    deals.sort(key=lambda d: (d["type"] != "free", -(d.get("discount_pct") or 0)))     # best deals get their picture first
    stats = {"cached": 0, "fetched": 0, "failed": 0, "skipped_for_time": 0}
    metas = {}
    pages = mac.read(DEALS / f"mac-pages-{args.date}.json.gz")
    page = mac.loader(pages)
    if not args.no_images:
        # Deals whose shop data already carries a picture skip the page visit (they lose only the
        # star rating, which shop pages rarely have outside itch.io).
        need = [d["url"] for d in deals if not (d.get("hints") or {}).get("image")]
        metas, stats = metas_for(need, args.date, budget=args.image_budget)
        for u in need:                                  # pages the Mac opened for us
            if u in pages and metas[u]["error"]:
                metas[u] = page_meta(u, page)
    doc = build(args.date, deals, games, reviews, metas)
    hidden, why, failed = [], {}, []
    if not args.no_images:
        doc["deals"], hidden = split_by_picture(doc["deals"])
        known, wide = best.load_delivery(), best.BEST + review.SPARES      # the spares: scraper/review.py
        kept = [d for d in doc["deals"] if fake or not review.refused(d, args.date, DEALS)]
        taken_out, doc["deals"] = len(doc["deals"]) - len(kept), kept
        doc["deals"], why = best.pick(doc["deals"], {d["url"]: d for d in deals}, args.date, known=known, failed=failed, size=wide,
                                      page=page, data=lambda u: page(u).json())
        if taken_out:
            why["refused by the reading one by one"] = taken_out
        if not fake:
            (DEALS / f"second-check-{args.date}.json").write_text(json.dumps(failed, ensure_ascii=False, indent=1) + "\n")
            before, rows = _json(LIVE), DEALS / f"blocked-deals-{args.date}.json"
            if before.get("date") == args.date and rows.exists():      # second run of the day: the live list is already today's
                before = {"deals": [r for r in _json(rows) if r["reason"] == blocked.WHOLE_SHOP]}
            kept_out = blocked.deals(doc["deals"], failed, hidden, metas, checked, _json(DEALS / f"scrape-report-{args.date}.json"),
                                     before, {s["id"]: s.get("name") for s in load_shops()}, wide)
            (DEALS / f"blocked-deals-{args.date}.json").write_text(json.dumps(kept_out, ensure_ascii=False, indent=1) + "\n")
            wanted = mac.request(failed, hidden, metas, {d["url"]: d for d in deals}, blocked.floor(doc["deals"], wide))
            (DEALS / f"mac-request-{args.date}.json").write_text(json.dumps(wanted, ensure_ascii=False, indent=1) + "\n")
            best.US_DELIVERY.write_text(json.dumps(known, ensure_ascii=False, indent=1) + "\n")
            unread = review.prepare(doc, args.date, DEALS)
            print(f"to read one by one before going online: {unread} deals (data/deals/judge/{args.date}/review.txt)")
        doc["deals"] = doc["deals"][:best.BEST]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(doc, ensure_ascii=False, indent=1))

    by_type = {}
    for d in doc["deals"]:
        by_type[d["type"]] = by_type.get(d["type"], 0) + 1
    n = doc["deals"]
    print(f"{len(checked)} checked deals, {len(deals)} after duplicates, {len(n)} published to "
          f"{out_path.relative_to(ROOT) if out_path.is_relative_to(ROOT) else out_path}")
    print("by type:", by_type, "| linked to catalog:", sum(1 for d in n if d["game_id"]),
          "| hidden, no picture:", len(hidden),
          "| left out, sold out:", refused["sold out"], "wholesale:", refused["wholesale"], "| with rating:", sum(1 for d in n if d["rating"]),
          "| with reviews:", sum(1 for d in n if d["reviews"]))
    print(f"pages: {stats['fetched']} opened ({stats['failed']} failed), {stats['cached']} from cache"
          + (f", {stats['skipped_for_time']} left for the next run (time budget)" if stats["skipped_for_time"] else ""))
    if why:
        print("passed over on the way down:", "; ".join(f"{k}: {n}" for k, n in why.items()))
        print(f"refused when read again at the shop: {len(failed)}")
        for f in failed:
            print(f"  {f['reason']}: {f['title']} ({f['url']})")
    LAST_STATS.clear()
    LAST_STATS.update(stats, published=len(n), no_picture=len(hidden),
                      sold_out=refused["sold out"], wholesale=refused["wholesale"],
                      passed_over=dict(why), refused_again=failed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
