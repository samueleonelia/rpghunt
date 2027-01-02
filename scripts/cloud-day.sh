#!/bin/bash
# The rest of the day on a cloud machine, after the night read: check the new deals and build the site.
# Run it from a clone whose data/deals/ already holds the day's merged read (scraper.run + scraper.rounds).
#
#   bash scripts/cloud-day.sh prepare DATE STATE_DIR
#       restores what is not in git, looks for new shops and missed deals, and writes the lists of products
#       nobody has judged yet: data/deals/judge/DATE/<nn>.txt
#   (Claude Sonnet agents answer each list, following agents/judge-brief.md)
#   bash scripts/cloud-day.sh finish DATE STATE_DIR
#       checks the deals, picks the 100 and some spares, and writes data/deals/judge/DATE/review.txt.
#       Nothing goes online yet
#   (Claude reads every line of it, following agents/review-brief.md, and writes review.answers next to it)
#   bash scripts/cloud-day.sh golive DATE STATE_DIR
#       puts the first 100 deals with a yes online (branch main only). Refused while one was not read
#
#   bash scripts/cloud-day.sh again DATE STATE_DIR [PAGES]
#       after "golive", when data/deals/mac-request-DATE.json is not empty: the Mac opened those deals' pages
#       (scraper/mac.py) and PAGES is its pages.json.gz; the 100 are picked again with them.
#       Then the reading (only new deals are listed) and "golive" once more. Without PAGES: only pick again,
#       for when the reading refused so many that fewer than 100 are left
#
# STATE_DIR/state.tar.gz carries what is not in git from one day to the next: our database
# (scraper/db.py: prices, earlier verdicts) and the picture cache. Without it every deal would count as new, so a missing file stops the run.
# The browsing agent starts no new jobs here: unclear deals stay off the site and are in the daily report.
set -u
cd "$(dirname "$0")/.." || exit 1
STEP=${1:?prepare, finish, golive or again}; DATE=${2:?date}; STATE=${3:?state folder}; shift 3
PY=${PYTHON:-.venv/bin/python}
DB=data/ttrpg-hunt.sqlite
KEEP=($DB data/deals/agent-memory.json data/deals/page-meta-cache.json data/deals/itch-pages.json)

# Keep what is not in git for the next day, and a copy of the database that can be opened on its own.
keep() {
    tar czf "$STATE/state.tmp" "${KEEP[@]}" && mv "$STATE/state.tmp" "$STATE/state.tar.gz"
    cp "$DB" "$STATE/db.tmp" && mv "$STATE/db.tmp" "$STATE/ttrpg-hunt.sqlite"
}

for f in "data/deals/raw/$DATE-scraper.json" "data/deals/scrape-report-$DATE.json" "$STATE/state.tar.gz"; do
    [ -f "$f" ] || { echo "missing $f"; exit 1; }
done

if [ "$STEP" = prepare ]; then tar xzf "$STATE/state.tar.gz" || exit 1; fi
# Without it a new, empty one would be made and every product would be judged again.
[ -s "$DB" ] || { echo "no database in this clone: $DB"; exit 1; }

case "$STEP" in
prepare)
    "$PY" -m scraper.discover --date "$DATE" || echo "finding new shops failed: going on without it"
    "$PY" -m scraper.missed --date "$DATE" || echo "looking for missed deals failed: going on without it"
    "$PY" -m scraper.judge list --date "$DATE"
    ;;
finish)
    "$PY" -m scraper.daily --date "$DATE" --claude-check --max-agent-jobs 0 "$@"
    code=$?
    "$PY" -m scraper.db day --date "$DATE" || echo "the database was NOT updated with the day's decisions, and old data was not deleted"
    cp "$STATE/state.tar.gz" "$STATE/state-before-$DATE.tar.gz"
    keep
    ls -1 "$STATE"/state-before-*.tar.gz | sort | head -n -3 | while read -r old; do rm -f "$old"; done
    exit $code
    ;;
again)
    if [ $# -gt 0 ]; then cp "$1" "data/deals/mac-pages-$DATE.json.gz" || exit 1; fi
    "$PY" -m scraper.daily --date "$DATE" --max-agent-jobs 0 --publish-only
    code=$?
    keep      # the copy from before the day stays
    exit $code
    ;;
golive)
    "$PY" -m scraper.daily --date "$DATE" --claude-check --max-agent-jobs 0 --go-live-only
    code=$?
    keep
    exit $code
    ;;
*) echo "usage: $0 prepare|finish|golive|again DATE STATE_DIR"; exit 2 ;;
esac
