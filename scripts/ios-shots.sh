#!/usr/bin/env bash
# Layout screenshots on a connected iPhone / iPad, every screen in portrait and landscape, no touches needed.
# Uses devicectl (Xcode 26+): it rotates the device's interface and takes the screenshot; the app's QA launch
# arguments (-open <book>, -grownups 1, -lang <l>) pick the screen. Needs scripts/build-ios.sh done first and
# Developer Mode on. Output: docs/qa/ios-<fingerprint>/<device>-<orientation>-<screen>.png
# Usage: scripts/ios-shots.sh [device id] [lang]
set -euo pipefail; cd "$(dirname "$0")/.."
DEV="${1:-$(xcrun devicectl list devices 2>/dev/null | awk '/(iPhone|iPad)/ && $0 !~ /simulat/ && $0 !~ /unavailable/ {for(i=1;i<=NF;i++) if ($i ~ /^[0-9A-F]{8}-[0-9A-F]{16}$/) {print $i; exit}}')}"
LANG_ARG="${2:-}"; BID=today.onemorething.doodlive
[ -n "$DEV" ] || { echo "no connected iPhone/iPad"; exit 1; }
FP=$(cat unity/Builds/ios.fingerprint); OUT="docs/qa/ios-$FP"; mkdir -p "$OUT"
NAME=$(xcrun devicectl list devices 2>/dev/null | grep "$DEV" | grep -oE "\((iPad|iPhone)[0-9,]+\)" | tr -d '()' | tr ',' '_')
d() { xcrun devicectl device "$@" --device "$DEV" >/dev/null 2>&1 || echo "  (devicectl $1 $2 failed: is the device unlocked?)"; }
shot() {   # <orientation> <screen> <wait> [app args...]
  local o=$1 s=$2 w=$3; shift 3
  d orientation set "$o"
  xcrun devicectl device process launch --device "$DEV" --terminate-existing "$BID" -- ${LANG_ARG:+-lang "$LANG_ARG"} "$@" >/dev/null 2>&1
  sleep "$w"
  xcrun devicectl device capture screenshot --device "$DEV" --destination "$OUT/$NAME-$o-$s.png" >/dev/null 2>&1 && echo "  $NAME-$o-$s" || echo "  FAILED $o $s"
}
echo "== iOS layout shots for $FP on $DEV ($NAME) -> $OUT"
for o in portrait landscapeLeft; do
  shot $o shelf 6
  shot $o book 6 -open david-goliath
  shot $o grownups 6 -grownups 1
done
d orientation set portrait
echo "== done: $(ls "$OUT" | wc -l | tr -d ' ') files"
