"""Deals we could not check because a shop refused our robot, for the owner (user, 29 Dec 2026: "I want to be informed").

Only deals that would have been among the 100. A block can hide one in three places:
  - the second reading (scraper.recheck): the shop refuses the page, or refuses robots altogether
  - the picture: the page is refused and the shop's data has none
  - the whole shop: refused during the night's reading, so a deal shown yesterday is not even in today's data
publish writes data/deals/blocked-deals-<date>.json every day, [] when there are none; scripts/check_site.py reads it.
"""
from scraper.best import edition_key

WHOLE_SHOP = "the shop refused the whole reading"


def _page(url):
    return url.split("?")[0].rstrip("/")


def floor(shown, size=100):
    """What a deal must save more than to enter the list; 0 while the list is not full."""
    return min((d["saved_usd"] for d in shown), default=0) if len(shown) >= size else 0


def deals(shown, failed=(), hidden=(), metas=None, checked=(), scrape=None, before=None, names=None, size=100):
    """shown: today's list; failed: what the second reading refused; hidden: deals without a picture; metas: {url: page
    meta}; checked: every deal read today; scrape: the scrape report; before: the site's file of the
    day before; names: {shop id: the name on its cards}.
    -> [{title, shop, url, saved_usd, reason}], biggest saving first."""
    def row(d, reason):
        return {"title": d["title"], "shop": d.get("shop"), "url": d["url"], "saved_usd": d.get("saved_usd"), "reason": reason}

    least = floor(shown, size)
    out = [row(f, f["reason"]) for f in failed if f.get("blocked")]
    for d in hidden:
        if (metas or {}).get(d["url"], {}).get("error") in ("blocked", "robots", "robot check") and (d.get("saved_usd") or 0) > least:
            out.append(row(d, "its page does not open, so there is no picture"))
    refused = {(names or {}).get(s["id"]) for s in (scrape or {}).get("shops", []) if s.get("status") == "blocked"}
    read = {_page(d["url"]) for d in checked}
    for d in (before or {}).get("deals", []):
        if d["shop"] in refused and _page(d["url"]) not in read and (d.get("saved_usd") or 0) > least:
            out.append(row(d, WHOLE_SHOP))
    products = {}                                        # one line per product, as on the site: the version that saves the most
    for r in sorted(out, key=lambda r: -(r["saved_usd"] or 0)):
        products.setdefault(edition_key(r["title"]), r)
    return list(products.values())
