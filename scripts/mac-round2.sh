#!/bin/bash
# Round two on the Mac (see scraper/rounds.py), started by launchd when a request file appears in round2/in/.
# It has no timer: nothing is read until a request arrives. The daily cloud run writes the request and
# collects the result; no session on the Mac is needed.
#
#   round2/in/request.txt    line 1: the date (YYYY-MM-DD); then one shop id per line
#                            or the single word "check": open the pages of the deals in round2/in/check.json
#                            or the single word "remove": the job uninstalls itself
#   round2/in/check.json     written before request.txt: the cloud's data/deals/mac-request-<date>.json (scraper/mac.py)
#   round2/out/pages.json.gz what the shops answered, for the cloud
#   round2/out/status.txt    "running ...", "done <date> exit <code>" or "refused: ..."
#   round2/out/log.txt       the reader's log
#
# It only ever runs scraper.run (reads shops, writes data/deals) and scraper.mac (opens single deals): no Jev, no agent, no commit, no publishing.
# Install:  bash scripts/mac-round2.sh install      Remove:  bash scripts/mac-round2.sh remove
set -u
cd "$(dirname "$0")/.." || exit 1
LABEL=com.samueleonelia.rpghunt-round2
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
IN=round2/in/request.txt
OUT=round2/out
mkdir -p round2/in "$OUT"

say() { echo "$* ($(date '+%Y-%m-%d %H:%M:%S'))" > "$OUT/status.txt"; }

remove() {
    say "removed"
    rm -f "$PLIST"
    launchctl bootout "gui/$(id -u)/$LABEL"      # last: it also ends this script when launchd started it
}

case "${1:-}" in
install)
    mkdir -p "$(dirname "$PLIST")"
    cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$PWD/scripts/mac-round2.sh</string></array>
  <key>WatchPaths</key><array><string>$PWD/round2/in</string></array>
</dict></plist>
EOF
    launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null
    launchctl bootstrap "gui/$(id -u)" "$PLIST" && say "installed"
    exit ;;
remove) remove; exit ;;
"") ;;
*) echo "usage: $0 [install|remove]"; exit 2 ;;
esac

[ -f "$IN" ] || exit 0
sleep 2                                          # let the file finish arriving
mv "$IN" "$OUT/request.txt" || exit 1            # taken: the same request never runs twice

day= shops=()
while read -r line || [ -n "$line" ]; do
    if [ -z "$line" ]; then continue
    elif [ -z "$day" ]; then day=$line
    elif [[ $line =~ ^[a-z0-9][a-z0-9-]*$ ]]; then shops+=(--shop "$line")
    else say "refused: not a shop id"; exit 1; fi
done < "$OUT/request.txt"

if [ "$day" = remove ]; then remove; exit; fi
if [ "$day" = check ]; then
    mv round2/in/check.json "$OUT/check.json" || { say "refused: no check.json"; exit 1; }
    rm -f "$OUT/pages.json.gz"
    say "running check"
    caffeinate -i .venv/bin/python -m scraper.mac "$OUT/check.json" "$OUT/pages.json.gz" > "$OUT/check-log.txt" 2>&1
    say "done check exit $?"
    exit
fi
if ! [[ $day =~ ^20[0-9]{2}-[0-9]{2}-[0-9]{2}$ ]]; then say "refused: line 1 is not a date"; exit 1; fi
if [ ${#shops[@]} -eq 0 ]; then say "refused: no shops named"; exit 1; fi

say "running $day"
caffeinate -i .venv/bin/python -m scraper.run --date "$day" "${shops[@]}" > "$OUT/log.txt" 2>&1
say "done $day exit $?"
