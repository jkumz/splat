#!/bin/bash
# measure.sh [windows] [pictures]: runs mac_check on a Mac and prints one line per step.
#
# Without words it only loads frameworks and holds Control+Option+Command+K for a few seconds.
# "windows" shows a menu bar item and, twice, a black or frozen screen for 3 seconds; clicks go
# through. "pictures" takes pictures into memory; they are never written or sent. That needs the
# Screen Recording permission for the terminal and is skipped without it.
# Nothing is installed, changed or stopped except our own test programs.
set -u
check="$(cd "$(dirname "$0")" && pwd)/mac_check"
run() { STEP="${STEP:-3}" "$check" "$@" 2>&1; }

# The loops of the hotkey modes do not come back, so another process asks the kernel about them.
watch() {
    STEP=6 "$check" "$1" 2>&1 &
    sleep 4
    "$check" of $! 2>&1 | sed "s/^mac_check of [0-9]*/mac_check $1 waiting/"
    wait $! 2>/dev/null
}

sw_vers | tr '\n' ' '; echo; sysctl -n hw.model hw.memsize | tr '\n' ' '; echo
codesign -v "$check" && echo "signature accepted"
run idle
run load CoreFoundation HIToolbox
run load CoreFoundation IOSurface QuartzCore ScreenCaptureKit
run load AppKit
watch hotkey
watch hotkey-plain
MallocSpaceEfficient=1 watch hotkey
for word in "$@"; do
    case "$word" in
        windows) for mode in app tray panel; do run "$mode"; done;;
        pictures) for mode in picture picture-old cover cover-old hold; do run "$mode"; done;;
        *) echo "unknown word: $word"; exit 1;;
    esac
done
for name in WindowServer replayd pboard; do
    pid=$(pgrep -x "$name" | head -1)
    [ -n "$pid" ] && "$check" of "$pid" 2>&1 | sed "s/ of [0-9]*/ $name after/"
done
exit 0
