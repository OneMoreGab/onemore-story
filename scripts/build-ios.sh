#!/usr/bin/env bash
# Build DoodLive for iPhone / iPad and install it on a connected device.
#   1. Unity Setup (scripting defines, ARKit loader) and the Xcode export to unity/Builds/ios
#   2. xcodebuild with automatic signing (Xcode must be signed in to an Apple account: Xcode > Settings > Accounts)
#   3. devicectl install + launch on the device
#
# Usage: DOODLIVE_TEAM_ID=<10-char team id> scripts/build-ios.sh [--export-only|--skip-export] [device id]
#   --export-only   stop after the Xcode project (no Apple account needed)
#   --skip-export   reuse unity/Builds/ios (Xcode side only)
# Device id: from `xcrun devicectl list devices`; default: the first connected iPhone or iPad.
# The phone: unlocked, "Trust This Computer" tapped, Settings > Privacy & Security > Developer Mode on.
set -euo pipefail
cd "$(dirname "$0")/../unity"
UNITY="${UNITY:-/Applications/Unity/Hub/Editor/6000.3.27f1/Unity.app/Contents/MacOS/Unity}"
MODE=all; [ "${1:-}" = "--export-only" ] && { MODE=export; shift; }; [ "${1:-}" = "--skip-export" ] && { MODE=xcode; shift; }
mkdir -p Logs Builds
FREE_GB=$(df -g . | awk 'NR==2{print $4}')   # a full disk mid-build wrote a corrupt sharedassets0.assets (LESSONS L67)
[ "${FREE_GB:-0}" -ge 10 ] || { echo "only ${FREE_GB} GB free; an iOS build needs about 10 (export + Xcode)"; exit 1; }
if pgrep -f "projectPath $PWD" >/dev/null; then echo "Another Unity has this project open; close it first"; exit 1; fi
FP="$(git -C .. rev-parse --short HEAD)$(git -C .. diff --quiet HEAD -- unity web assets tools 2>/dev/null || echo -dirty).$(date -u +%Y%m%d-%H%M)"
export DOODLIVE_FINGERPRINT="$FP"
run() {
  local method=$1 log="Logs/ios-$1-$(date +%Y%m%d-%H%M%S).log"
  echo "== $method (log: unity/$log)"
  "$UNITY" -batchmode -nographics -quit -projectPath "$PWD" -buildTarget iOS \
    -executeMethod "DoodLive.EditorTools.DoodLiveSetup.$method" -logFile "$PWD/$log" || {
      grep -E "error CS|Error building|BuildFailedException|DoodLive iOS" "$log" | head -20; exit 1; }
}
if [ "$MODE" != xcode ]; then
  run Setup
  run BuildIos
  echo "$FP" > Builds/ios.fingerprint
  echo "== Xcode project: unity/Builds/ios ($FP)"
fi
[ "$MODE" = export ] && exit 0

: "${DOODLIVE_TEAM_ID:?set DOODLIVE_TEAM_ID (Xcode > Settings > Accounts > your team, 10 characters)}"
DEV="${1:-$(xcrun devicectl list devices 2>/dev/null | awk '/(iPhone|iPad)/ && $0 !~ /simulat/ && $0 !~ /unavailable/ {for(i=1;i<=NF;i++) if ($i ~ /^[0-9A-F]{8}-[0-9A-F]{16}$/) {print $i; exit}}')}"
[ -n "$DEV" ] || { echo "no connected iPhone/iPad (unlock it, trust this Mac, turn on Developer Mode)"; exit 1; }
LOG="Logs/ios-xcodebuild-$(date +%Y%m%d-%H%M%S).log"
echo "== xcodebuild (log: unity/$LOG)"
xcodebuild -project Builds/ios/Unity-iPhone.xcodeproj -scheme Unity-iPhone -configuration Release \
  -destination "id=$DEV" -derivedDataPath Builds/ios-dd -allowProvisioningUpdates \
  DEVELOPMENT_TEAM="$DOODLIVE_TEAM_ID" CODE_SIGN_STYLE=Automatic build > "$LOG" 2>&1 || { grep -E "error:|Signing|provision" "$LOG" | head -20; exit 1; }
APP=$(ls -d Builds/ios-dd/Build/Products/Release-iphoneos/*.app | head -1)
echo "== installing $APP on $DEV"
xcrun devicectl device install app --device "$DEV" "$APP" | tail -2
xcrun devicectl device process launch --device "$DEV" today.onemorething.doodlive | tail -1
echo "installed build $(cat Builds/ios.fingerprint 2>/dev/null) on $DEV"
