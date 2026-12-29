#!/bin/bash
# try.sh: the first run on a Mac, in about a minute and a half.
#
# Measures small programs, waits twice for Command+Shift+X, then takes a picture of the display
# under the pointer. Everything stays in this folder: nothing is sent, installed or changed.
set -u
cd "$(dirname "$0")" || exit 1
mkdir -p pictures
{
    ./measure.sh
    for mode in hotkey hotkey-plain; do
        echo "PRESS Command+Shift+X now, a few times (8 seconds, $mode)"
        STEP=8 ./mac_check "$mode" 2>&1 | tr -d '\0'
        echo
    done
    /usr/bin/time -l ./shot screen -p pictures 2>&1 |
        grep -E 'shot|png|real|footprint|Settings|perm'
    for picture in pictures/*.png; do
        [ -f "$picture" ] || continue
        sips -g pixelWidth -g pixelHeight -g profile "$picture"
        ls -l "$picture"
    done
} 2>&1 | tee results.txt
echo "Done. The results are in $PWD/results.txt"
