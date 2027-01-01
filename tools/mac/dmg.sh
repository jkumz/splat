#!/bin/bash
# dmg.sh PROGRAM OUT: makes the disk image for macOS on Linux.
#
# It holds Splat.app, the same as install.sh makes, and a link to the Applications folder to drag
# it to. Needs xorriso, hfsprogs, and rcodesign from `cargo install apple-codesign` (or $RCODESIGN)
# for the ad hoc signature: without a valid one, macOS calls a downloaded app damaged and does not
# offer Open Anyway.
set -euo pipefail
program=$(realpath "$1") out=$(realpath "$2")
cd "$(dirname "$0")/../.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
app="$work/disk/Splat.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
install -m 755 "$program" "$app/Contents/MacOS/splat"
install -m 755 tools/mac/open.sh tools/mac/uninstall.sh tools/mac/icons/* "$app/Contents/Resources"
chmod 644 "$app/Contents/Resources/"*.{icns,png}
install -m 644 tools/mac/Info.plist "$app/Contents"
cp -R LICENSE licences "$app/Contents/Resources/"
# The window: its picture, where things stand in it, and the icon of the disk. art/build.py made them.
mkdir "$work/disk/.background"
cp tools/mac/dmg/window-*.tiff "$work/disk/.background/"
cp tools/mac/dmg/DS_Store "$work/disk/.DS_Store"
cp tools/mac/icons/Splat.icns "$work/disk/.VolumeIcon.icns"
ln -s /Applications "$work/disk/Applications"
"${RCODESIGN:-rcodesign}" sign "$app" > "$work/log" 2>&1 || { cat "$work/log" >&2; exit 1; }
python3 tools/mac/signed.py "$app/Contents/MacOS/splat"

# The same input gives the same bytes. The Finder shows the date, so it is when this version began.
date=$(git log -1 --format=%ct -- VERSION)
chmod -R u=rwX,go=rX "$work/disk"
find "$work/disk" -exec touch -h -d "@$date" {} +
SOURCE_DATE_EPOCH=$date xorrisofs -quiet -R -V Splat -hfsplus -o "$work/hybrid" "$work/disk"
python3 tools/mac/volume.py "$work/hybrid" "$work/volume"
fsck.hfsplus -fn "$work/volume" > "$work/log" 2>&1 || { cat "$work/log" >&2; exit 1; }
python3 tools/mac/udif.py "$work/volume" "$out"
