"""The deal check without Jev: Claude answers one question, "is this a tabletop RPG product?".

python -m scraper.judge list --date D [--dir DIR]      write the products nobody has judged yet, as numbered lists
python -m scraper.judge check --date D [--dir DIR]     read the answers and check the whole day

list    DIR/<nn>.txt, one product per line. Only products with no earlier RPG answer (memory or a check
        report) are listed: a price change does not turn a book into a board game. One exception: a deal
        that saves BIG_SAVING or more and that Jev only found likely is asked once more, because it can reach
        the 100 on the site (2026-12-29: a miniatures game was number 14 on a Jev answer of 0.91).
        And a refusal given under older rules is asked once more when it saves that much (see RULES).
        A Claude agent reads agents/judge-brief.md and writes DIR/<nn>.answers: one line per product,
        "<number> y", "<number> n" or "<number> u" (unsure).
check   refuses to run while an answer is missing. Writes the same files as scraper.check. Code still keeps
        every number and the final decision (scraper.check.decide).

Difference with Jev: pages are not opened a second time. A price our reader took from the shop's own page
during tonight's read counts as seen. In November the second look never contradicted the reader.
Unsure products, and free ones outside itch.io and the everyday-discount shops, stay off the site
(needs_agent), as with Jev.
"""
import argparse
import collections
import datetime
import json
import pathlib
import re

from scraper import check
from scraper.common import RAW, ROOT, load_shops, norm_url
from scraper.history import History

REPORTS = ROOT / "data" / "deals"
PER_FILE = 250
ANSWERS = {"y": 0.95, "n": 0.05, "u": 0.5}
MODEL = "claude-sonnet"
BIG_SAVING = 15              # in the shop's own currency
# Raise this when agents/judge-brief.md starts accepting something it refused. 2 (29 Dec 2026): accessories made for
# RPGs, such as screens and maps, are in. Each answer keeps the number of the rules it was given under.
RULES = 2
LIMITED_FREE_SHOPS = {"itch"}        # an itch.io sale always has an end, so a price of 0 there is a giveaway


class JudgeError(Exception):
    pass


def known_answers(memory, folder=REPORTS):
    """{norm_url: p} from every earlier check; the newest wins."""
    known = {}
    for path in sorted(folder.glob("check-report-2*.json")):
        try:
            rows = json.loads(path.read_text()).get("deals", [])
        except ValueError:
            continue
        known.update({norm_url(d["url"]): d["check"]["rpg_p"] for d in rows if "rpg_p" in (d.get("check") or {})})
    known.update({k: m["check"]["rpg_p"] for k, m in memory.items() if "rpg_p" in (m.get("check") or {})})
    return known


def answered_by_these_rules(memory, folder=REPORTS):
    """The links whose answer was given under RULES or later."""
    out = {k for k, m in memory.items() if (m.get("check") or {}).get("rules", 1) >= RULES}
    for path in folder.glob("check-report-2*.json"):
        try:
            rows = json.loads(path.read_text()).get("deals", [])
        except ValueError:
            continue
        out |= {norm_url(d["url"]) for d in rows if (d.get("check") or {}).get("rules", 1) >= RULES}
    return out


def ask_again(deal, p, current=False):
    """A big saving resting on an older answer that was neither a clear yes nor Claude's own, or refused under
    older rules (`current`: the answer was given under today's)."""
    saving = (deal.get("price_was") or 0) - (deal.get("price_now") or 0)
    if p is None or saving < BIG_SAVING:
        return False
    if p < check.THRESHOLDS["rpg_no"]:
        return not current
    return p < ANSWERS["y"] and p != ANSWERS["u"]


def to_judge(raw, date, memory, known, rpg_only=(), current=()):
    """The deals that need an answer, one per link, in a stable order."""
    out = {}
    for d in raw:
        key = norm_url(d["url"])
        if check.code_check(d, date) or d.get("shop_id") in rpg_only:
            continue
        if (check.recall(memory, d) or key in known) and not ask_again(d, known.get(key), key in current):
            continue
        out.setdefault(key, d)
    return [out[k] for k in sorted(out)]


def line(n, deal):
    """One product as one short line: what the shop itself says about it."""
    row = check.product_row(deal)
    who = row["vendor"] or (deal.get("hints") or {}).get("seller_name") or (deal.get("hints") or {}).get("seller")
    bits = [row["title"], f"shop: {row['shop']}", who and f"by: {who}", row["product_type"] and f"type: {row['product_type']}",
            row["categories"] and "categories: " + ", ".join(row["categories"][:5]),
            row["tags"] and "tags: " + ", ".join(row["tags"][:8]), row["format"] and f"format: {row['format']}",
            "tag-ttrpg" in (row["listed_in"] or "") and "tagged TTRPG by its author",
            row["description"] and "text: " + row["description"][:200]]
    return f"{n} | " + " | ".join(re.sub(r"[\s|]+", " ", str(b)).strip() for b in bits if b)


def write_lists(deals, folder):
    folder.mkdir(parents=True, exist_ok=True)
    for old in list(folder.glob("*.txt")) + list(folder.glob("*.answers")):
        old.unlink()
    for k in range(0, len(deals), PER_FILE):
        rows = [line(k + i + 1, d) for i, d in enumerate(deals[k:k + PER_FILE])]
        (folder / f"{k // PER_FILE + 1:02}.txt").write_text("\n".join(rows) + "\n")
    (folder / "keys.json").write_text(json.dumps([norm_url(d["url"]) for d in deals]))


def read_answers(folder):
    """-> {norm_url: p}. Raises JudgeError when an answer is missing, doubled or not y, n or u."""
    keys, out = json.loads((folder / "keys.json").read_text()), {}
    for lst in sorted(folder.glob("*.txt")):
        want = {int(l.split(" | ", 1)[0]) for l in lst.read_text().splitlines() if l.strip()}
        path = lst.with_suffix(".answers")
        got = {}
        for l in (path.read_text().splitlines() if path.exists() else []):
            if not l.strip():
                continue
            m = re.fullmatch(r"(\d+)[\s|:]+([ynu])", l.strip())
            if not m or int(m[1]) in got:
                raise JudgeError(f"{path.name}: bad or repeated line {l.strip()[:60]!r}")
            got[int(m[1])] = ANSWERS[m[2]]
        if set(got) != want:
            raise JudgeError(f"{path.name}: {len(want - set(got))} answers missing, {len(set(got) - want)} not asked for")
        out.update({keys[n - 1]: p for n, p in got.items()})
    if len(out) != len(keys):
        raise JudgeError(f"{len(keys) - len(out)} products have no answer")
    return out


def judge_deals(deals, date, answers, history, memory, leads=None, rpg_only=(), fresh=()):
    """-> (results, stats), same shape as scraper.check.check_deals. `memory` is updated in place.
    `fresh`: links answered today; their older verdict is not reused."""
    leads, results, stats = leads or {}, [], collections.Counter()
    for d in deals:
        why = check.code_check(d, date)
        lead = leads.get(check.lead_key(d["url"])) if check.everyday_shop(d) else None
        # A price of 0 in other shops' data is often a free sample next to the paid book (Stonetop, 2026-12-27):
        # never published without a look, not even on an older verdict.
        doubtful_free = d.get("type") == "free" and not check.everyday_shop(d) and d.get("shop_id") not in LIMITED_FREE_SHOPS
        m = None if why or doubtful_free or norm_url(d["url"]) in fresh else check.recall(memory, d, lead)
        if why:
            results.append({"decision": "drop", "stage": "code", "reasons": [why], "check": {}})
            continue
        if m:
            m["last_seen"] = date
            stats["reused_from_memory"] += 1
            results.append({"decision": m["decision"], "stage": "memory", "reasons": m["reasons"],
                            "check": {**m["check"], "reused_from": m["date"]}})
            continue
        p = 1.0 if d.get("shop_id") in rpg_only else answers.get(norm_url(d["url"]))
        if p is None:                       # a lead reopened it and nobody ever answered: next run asks
            res = {"decision": "needs_agent", "stage": "A", "reasons": ["no_page: not judged"], "check": {}}
        else:
            offer = None
            if check.everyday_shop(d) or (d.get("type") == "free" and not doubtful_free):
                offer = {"offer_kind": {"choice": "promotion", "confidence": 1.0}}
            seen = dict(d, source="shopify-api") if check.is_page_sourced(d) else d     # price read tonight
            decision, reasons, chk = check.decide(seen, p, offer, None, history.facts(d, date), lead=lead)
            res = {"decision": decision, "stage": "A" if p < check.THRESHOLDS["rpg_no"] else "B", "reasons": reasons, "check": {**chk, "rpg_stage_a": round(p, 3)}}
            if norm_url(d["url"]) in fresh:
                res["check"]["rules"] = RULES
        results.append(res)
        check.remember(memory, d, date, res)
    return results, stats


class _NoJev:
    """No Jev calls were made: the report's cost lines stay at zero."""
    usage = {"requests": 0, "cache_hits": 0, "input_tokens": 0, "output_tokens": 0, "errors": 0}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m scraper.judge")
    ap.add_argument("what", choices=["list", "check"])
    ap.add_argument("--date", default=datetime.date.today().isoformat())
    ap.add_argument("--dir", default=None, help="folder of the lists and answers (default data/deals/judge/<date>)")
    args = ap.parse_args(argv)
    folder = pathlib.Path(args.dir) if args.dir else REPORTS / "judge" / args.date
    memory_path = REPORTS / "check-memory.json"
    raw = json.loads((RAW / f"{args.date}-scraper.json").read_text())
    memory = json.loads(memory_path.read_text()) if memory_path.exists() else {}
    known = known_answers(memory)
    rpg_only = {s["id"] for s in load_shops() if s.get("rpg_only")}

    if args.what == "list":
        deals = to_judge(raw, args.date, memory, known, rpg_only, answered_by_these_rules(memory))
        write_lists(deals, folder)
        print(f"{len(raw)} deals, {len(deals)} to judge, in {len(list(folder.glob('*.txt')))} list(s): {folder}")
        return 0
    try:
        fresh = read_answers(folder)
    except (JudgeError, OSError, ValueError) as e:
        print(f"answers not usable: {e}")
        return 2
    history = History()
    history.record(raw, args.date)
    results, stats = judge_deals(raw, args.date, {**known, **fresh}, history, memory,
                                 check.load_trusted_leads(args.date), rpg_only, fresh)
    memory_path.write_text(json.dumps(check.prune(memory, args.date), ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    report = check.build_report(args.date, "claude", raw, results, stats, _NoJev(), check.THRESHOLDS)
    report["model"] = MODEL
    published = [dict(d, check={**r["check"], "decision": "publish", "checked_on": args.date, "model": MODEL,
                                "fake_jev": False}) for d, r in zip(raw, results) if r["decision"] == "publish"]
    (RAW / f"{args.date}-checked.json").write_text(json.dumps(published, ensure_ascii=False, indent=1) + "\n")
    (REPORTS / f"check-report-{args.date}.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n")
    c = report["counts"]
    print(f"in {c['deals_in']}: {c['reused_from_memory']} unchanged, {len(fresh)} judged today, dropped {c['dropped_total']}, "
          f"published {c['published']}, needs_agent {c['needs_agent']}, wait {c['wait']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
