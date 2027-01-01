#!/bin/bash
# dmg.sh PROGRAM SETUP OUT: makes the disk image for macOS on Linux.
#
# It holds one app, `Install Splat.app`: SETUP is its program (`apps/setup_mac`), which runs
# `dmg/setup.sh`. PROGRAM is Splat itself and is not changed. Needs xorriso, hfsprogs, and rcodesign from
# `cargo install apple-codesign` (or $RCODESIGN) for the ad hoc signature: without a valid one,
# macOS calls a downloaded app damaged and does not offer Open Anyway.
set -euo pipefail
program=$(realpath "$1") setup=$(realpath "$2") out=$(realpath "$3")
cd "$(dirname "$0")/../.."
version=$(cat VERSION)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
app="$work/disk/Install Splat.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
install -m 755 "$setup" "$app/Contents/MacOS/setup"
# Packed, because rcodesign would sign it anew.
gzip -9nc "$program" > "$app/Contents/Resources/splat.gz"
install -m 755 tools/mac/dmg/setup.sh tools/mac/install.sh tools/mac/uninstall.sh \
    "$app/Contents/Resources"
cp -R tools/mac/icons "$app/Contents/Resources/"
cp tools/mac/icons/Splat.icns "$app/Contents/Resources/"
cp -R LICENSE licences "$app/Contents/Resources/"
# The window: its picture, where things stand in it, and the icon of the disk. art/build.py made them.
mkdir "$work/disk/.background"
cp tools/mac/dmg/window-*.tiff "$work/disk/.background/"
cp tools/mac/dmg/DS_Store "$work/disk/.DS_Store"
cp tools/mac/icons/Splat.icns "$work/disk/.VolumeIcon.icns"
cat > "$app/Contents/Info.plist" << PLIST
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0">
<dict>
  <key>CFBundleIdentifier</key>
  <string>local.splat.setup</string>
  <key>CFBundleName</key>
  <string>Install Splat</string>
  <key>CFBundleIconFile</key>
  <string>Splat</string>
  <key>CFBundleExecutable</key>
  <string>setup</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleInfoDictionaryVersion</key>
  <string>6.0</string>
  <key>CFBundleShortVersionString</key>
  <string>$version</string>
  <key>CFBundleVersion</key>
  <string>1</string>
  <key>LSMinimumSystemVersion</key>
  <string>15.0</string>
  <key>LSUIElement</key>
  <true/>
</dict>
</plist>
PLIST
"${RCODESIGN:-rcodesign}" sign "$app" > "$work/log" 2>&1 || { cat "$work/log" >&2; exit 1; }
python3 tools/mac/signed.py "$app/Contents/MacOS/setup"

# The same input gives the same bytes.
find "$work/disk" -exec touch -h -d @0 {} +
SOURCE_DATE_EPOCH=0 xorrisofs -quiet -r -V Splat -hfsplus -o "$work/hybrid" "$work/disk"
python3 tools/mac/volume.py "$work/hybrid" "$work/volume"
fsck.hfsplus -fn "$work/volume" > "$work/log" 2>&1 || { cat "$work/log" >&2; exit 1; }
python3 tools/mac/udif.py "$work/volume" "$out"
