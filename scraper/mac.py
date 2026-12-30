"""Deals the cloud machine may not check are checked from the Mac (user, 30 Dec 2026: "if cloud computer can't check,
move to the mac for that deal"). The same robot name, the same robots.txt, no disguise: only another connection (adr/0004).

  1. cloud  publish writes data/deals/mac-request-<date>.json: the deals that were kept out by a block
  2. Mac    python -m scraper.mac REQUEST PAGES     opens those deals' pages and saves what the shops answered
  3. cloud  publish, run again, finds data/deals/mac-pages-<date>.json.gz and checks those deals with it

The Mac only fetches: whether a deal holds is always decided by the cloud's code (scraper.recheck), on the Mac's pages.
Pages that robots.txt forbids are never passed on.
"""
import argparse
import datetime
import gzip
import json
import pathlib
import re
import urllib.parse

from scraper.common import FetchError, fetch

MAX_AGE_HOURS = 3              # older pages are no second reading any more


class Page:
    """What the code uses of a Scrapling response."""
    status, encoding, headers = 200, "utf-8", {}

    def __init__(self, text):
        self.body = text.encode()

    def json(self):
        return json.loads(self.body)


def request(failed, hidden, metas, raw, floor=0):
    """failed: rows of best.pick (those with a "retry" page); hidden: deals without a picture; raw: {url: deal};
    floor: a hidden deal is worth asking about when it saves more than the last of the 100.
    -> [{"deal", "also", "saved_usd"}] for the Mac; "also" is the page that refused the cloud."""
    out = [{"deal": raw[f["url"]], "also": [f["retry"]], "saved_usd": f.get("saved_usd")} for f in failed if f.get("retry")]
    out += [{"deal": raw[d["url"]], "also": [d["url"]], "saved_usd": d.get("saved_usd")} for d in hidden
            if metas.get(d["url"], {}).get("error") in ("blocked", "robot check") and (d.get("saved_usd") or 0) > floor]
    return out


def read(path, now=None):
    """-> {url: text} of the Mac's pages that are recent enough; {} without a file."""
    if not path.exists():
        return {}
    now = now or datetime.datetime.now(datetime.timezone.utc)
    pages = json.loads(gzip.decompress(path.read_bytes()))
    return {u: p["text"] for u, p in pages.items()
            if now - datetime.datetime.fromisoformat(p["at"]) < datetime.timedelta(hours=MAX_AGE_HOURS)}


def loader(pages, load=fetch):
    """fetch(), except that a page which refuses this machine is taken from the Mac's pages when they have it."""
    def get(url):
        try:
            return load(url)
        except FetchError as e:
            if e.kind != "blocked" or url not in pages:
                raise
            return Page(pages[url])
    return get


# ---------------------------------------------------------------- on the Mac

def _public(url):
    p = urllib.parse.urlsplit(url)
    return p.scheme == "https" and bool(re.fullmatch(r"([a-z0-9-]+\.)+[a-z]{2,}", p.hostname or "")) and p.port is None


def collect(rows, load=fetch):
    """Open every page the check of these deals needs. -> {url: {"at", "text"}}"""
    from scraper.recheck import Wrong, look
    pages = {}

    def keep(url):
        if not _public(url):
            raise FetchError("error", url, "not a public web address")
        if url not in pages:
            resp = load(url)
            pages[url] = {"at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                          "text": resp.body.decode(getattr(resp, "encoding", None) or "utf-8", "ignore")}
        return Page(pages[url]["text"])

    for row in rows:
        try:
            look(row["deal"], load=keep)
        except Wrong as e:                               # not a verdict: the cloud decides
            print(f"{row['deal']['url']}: {e}")
        except Exception as e:
            print(f"{row['deal']['url']}: {type(e).__name__}: {e}")
        for url in row.get("also") or []:
            try:
                keep(url)
            except FetchError as e:
                print(e)
    return pages


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m scraper.mac")
    ap.add_argument("request", type=pathlib.Path)
    ap.add_argument("pages", type=pathlib.Path)
    args = ap.parse_args(argv)
    rows = json.loads(args.request.read_text())
    pages = collect(rows)
    args.pages.write_bytes(gzip.compress(json.dumps(pages, ensure_ascii=False).encode()))
    print(f"{len(rows)} deals, {len(pages)} pages saved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
