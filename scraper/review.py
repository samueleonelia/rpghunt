"""Every deal of the 100 is read by Claude, one by one, BEFORE the list goes online (30 Dec 2026: on two nights a wrong
deal was visible for some minutes, because the reading came after).

  1. publish picks the 100 and SPARES more, all read again at their shops, and calls prepare(): the numbered list
     data/deals/judge/<date>/review.txt. Deals already read today, and unchanged, are not listed again.
  2. Claude reads it (agents/review-brief.md) and writes review.answers next to it: "<number> y",
     "<number> n <why>" (never on this site) or "<number> x <why>" (not today).
  3. go-live (scraper.daily --go-live-only) takes the first 100 with a yes. One deal without an answer stops it.

data/deals/review-memory.json keeps the answers: a "n" stays out on the next days too, "y" and "x" count for one day.
"""
import json
import re

from scraper import best, blocked
from scraper.common import ROOT

DEALS = ROOT / "data" / "deals"
SPARES = 25                    # deals ready to take the place of the ones the reading refuses
ANSWER = re.compile(r"(\d+)[.:]?\s+([ynx])\b[\s:,-]*(.*)", re.I)


class ReviewError(Exception):
    pass


def _load(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def _save(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")


def _paths(date, folder):
    d = folder / "judge" / date
    return d / "review.txt", d / "review.answers", d / "review-keys.json", folder / "review-memory.json"


def key(d):
    return " ".join(f"{d['shop']} | {d['title']}".lower().split())


def card(d):
    """What a "yes" was given to: when one of these changes, the deal is read again."""
    return [d["url"], d.get("type"), d.get("summary")]


def answer(d, memory, date):
    """-> "y", "n", "x", or None when this deal still has to be read."""
    m = memory.get(key(d))
    if not m or m["answer"] != "n" and m["date"] != date or m["answer"] == "y" and m["card"] != card(d):
        return None
    return m["answer"]


def refused(d, date, folder=None):
    return answer(d, _load(_paths(date, folder or DEALS)[3], {}), date) in ("n", "x")


def line(n, d):
    text = " ".join((d.get("summary") or "NO DESCRIPTION").split())
    return (f"{n}. {d['title']} | {d['shop']} | {d['type']}{', ' + d['format'] if d.get('format') else ''} | "
            f"${d['price_now']:.2f}, was ${d['price_was']:.2f} | {text} | {d['url']}")


def prepare(doc, date, folder=None):
    """doc: the site file with the 100 and the spares. Writes it down with the list of deals to read. -> how many."""
    folder = folder or DEALS
    listing, answers, keys, mem = _paths(date, folder)
    take_answers(date, folder, strict=False)               # answers given to an earlier pick of today still count
    memory = _load(mem, {})
    todo = [d for d in doc["deals"] if answer(d, memory, date) is None]
    _save(folder / f"candidates-{date}.json", doc)
    _save(keys, {str(n): {"key": key(d), "title": d["title"], "url": d["url"], "card": card(d)} for n, d in enumerate(todo, 1)})
    listing.write_text("".join(line(n, d) + "\n" for n, d in enumerate(todo, 1)))
    answers.unlink(missing_ok=True)
    return len(todo)


def take_answers(date, folder=None, strict=True):
    """Read review.answers into the memory. strict: a line nobody can read, or a refusal without a reason, is an error."""
    listing, answers, keys, mem = _paths(date, folder or DEALS)
    if not answers.exists():
        return
    rows, memory = _load(keys, {}), _load(mem, {})
    for text in filter(None, map(str.strip, answers.read_text().splitlines())):
        m = ANSWER.fullmatch(text)
        if not m or m[1] not in rows or (m[2].lower() != "y" and not m[3].strip()):
            if strict:
                raise ReviewError(f"cannot use this line of review.answers: {text[:80]}")
            continue
        row = rows[m[1]]
        memory[row["key"]] = {"answer": m[2].lower(), "why": m[3].strip(), "date": date,
                              **{k: row[k] for k in ("title", "url", "card")}}
    _save(mem, {k: v for k, v in memory.items() if v["answer"] == "n" or v["date"] == date})


def settle(date, folder=None, size=best.BEST):
    """-> (the site file with the deals that may go online, the refused ones). Raises ReviewError when it may not go online."""
    folder = folder or DEALS
    take_answers(date, folder)
    memory = _load(_paths(date, folder)[3], {})
    doc = _load(folder / f"candidates-{date}.json", None)
    if doc is None:
        raise ReviewError("there is no list of deals to read; run publish first")
    good, out, unread = [], [], []
    for d in doc["deals"]:
        if len(good) == size:
            break
        a = answer(d, memory, date)
        if a == "y":
            good.append(d)
        elif a is None:
            unread.append(d)
        else:
            out.append({"title": d["title"], "shop": d["shop"], "url": d["url"], "why": memory[key(d)]["why"]})
    if unread:
        raise ReviewError(f"{len(unread)} deals were not read one by one yet, the first is \"{unread[0]['title']}\"")
    if len(good) < size and len(doc["deals"]) >= size + SPARES:      # a shorter list means there was nothing more to pick
        raise ReviewError(f"only {len(good)} deals left after the reading; pick again (cloud-day.sh again)")
    return dict(doc, deals=good), out


def narrow(date, shown, folder=None, size=best.BEST):
    """The spares made publish look further down than the 100: keep only the blocked deals that would have entered them."""
    folder, least = folder or DEALS, blocked.floor(shown, size)
    for name in ("blocked-deals", "mac-request"):
        path = folder / f"{name}-{date}.json"
        if path.exists():
            _save(path, [r for r in _load(path, []) if (r.get("saved_usd") or 0) > least])
    return len(_load(folder / f"mac-request-{date}.json", []))
