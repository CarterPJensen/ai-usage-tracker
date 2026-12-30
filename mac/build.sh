#!/bin/sh
# Builds dist/AI Usage Tracker.dmg. Needs Apple's Command Line Tools (xcode-select --install).
set -eu
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
contents="$work/dmg/AI Usage Tracker.app/Contents"
mkdir -p "$contents/MacOS" "$contents/Resources" "$work/icon.iconset" dist

swiftc -O -swift-version 5 -target arm64-apple-macos14.5 mac/main.swift -o "$contents/MacOS/AI Usage Tracker"
cp mac/Info.plist "$contents/"
cp app.py history.py lmstudio.py windows.py index.html icon.png "$contents/Resources/"

for size in 16 32 128 256 512; do
  sips -s format png -z $size $size icon.svg --out "$work/icon.iconset/icon_${size}x$size.png" >/dev/null
  sips -s format png -z $((size * 2)) $((size * 2)) icon.svg --out "$work/icon.iconset/icon_${size}x$size@2x.png" >/dev/null
done
iconutil -c icns "$work/icon.iconset" -o "$contents/Resources/icon.icns"

# Signed for this Mac only; other Macs warn on first open until it is notarized
codesign --force --sign - "$work/dmg/AI Usage Tracker.app"
ln -s /Applications "$work/dmg/Applications"
hdiutil create -quiet -ov -volname "AI Usage Tracker" -srcfolder "$work/dmg" -format UDZO "dist/AI Usage Tracker.dmg"
echo "Built dist/AI Usage Tracker.dmg"
