#!/bin/bash
# The rest of the day on a cloud machine, after the night read: check the new deals and build the site.
# Run it from a clone whose data/deals/ already holds the day's merged read (scraper.run + scraper.rounds).
#
#   bash scripts/cloud-day.sh DATE STATE_DIR              build only: data/deals/site-preview-DATE.json
#   bash scripts/cloud-day.sh DATE STATE_DIR --go-live    also publish (needs branch main; the guards in
#                                                         scraper.daily still apply)
#
# STATE_DIR/state.tar.gz carries what is not in git from one day to the next: earlier verdicts, price
# history and the picture cache. Without it every deal would count as new, so a missing file stops the run.
# TYPESAFE_API_KEY must be set (any value when the network adds the real key).
# The browsing agent does not start new jobs here: what Jev cannot settle stays off the site and is
# listed in the daily report.
set -u
cd "$(dirname "$0")/.." || exit 1
DATE=${1:?date}; STATE=${2:?state folder}; shift 2
PY=${PYTHON:-.venv/bin/python}
KEEP=(data/prices data/deals/check-memory.json data/deals/agent-memory.json
      data/deals/page-meta-cache.json data/deals/itch-pages.json)

for f in "data/deals/raw/$DATE-scraper.json" "data/deals/scrape-report-$DATE.json" "$STATE/state.tar.gz"; do
    [ -f "$f" ] || { echo "missing $f"; exit 1; }
done
tar xzf "$STATE/state.tar.gz" || exit 1

"$PY" -m scraper.daily --date "$DATE" --skip-run --max-agent-jobs 0 "$@"
code=$?

cp "$STATE/state.tar.gz" "$STATE/state-before-$DATE.tar.gz"
tar czf "$STATE/state.tmp" "${KEEP[@]}" && mv "$STATE/state.tmp" "$STATE/state.tar.gz"
ls -1 "$STATE"/state-before-*.tar.gz | sort | head -n -3 | while read -r old; do rm -f "$old"; done
exit $code
