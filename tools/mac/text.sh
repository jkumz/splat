#!/bin/bash
# text.sh: how fast typing is, and where the selector's memory goes. Needs somebody at the keyboard.
#
# Covers the display under the pointer twice, for at most 60 seconds each, and saves two pictures.
# With "look" only the second part runs. The first one puts a short text on
# the clipboard. Nothing looks into the program while somebody types: that may stop it.
set -u
cd "$(dirname "$0")" || exit 1
mkdir -p pictures
export SPLAT_STATS=1
{
    pid="" guard=""
    # Programs in the background do not hear Ctrl+C, so they are ended here.
    trap '[ -n "$pid" ] && kill $pid $guard 2>/dev/null' EXIT
    trap 'exit 130' INT TERM PIPE
    session() {
        ./splat gui -g -p pictures 2>&1 & pid=$!
        ( sleep 60; kill "$pid" 2>/dev/null && echo "ended after 60 seconds" ) & guard=$!
        [ "$1" = look ] && sleep 20 && vmmap -summary "$pid" > memory.txt 2>/dev/null
        wait "$pid"; echo "exit status $?"
        kill "$guard" 2>/dev/null
        pid=""
    }
    if [ "${1:-}" != look ]; then
    echo "1. Drag a selection, press T, click inside it. Type a few lines, also with Backspace and"
    echo "   with a key held down. Then Cmd+V: the word pasted appears. Press"
    echo "   Escape once to finish the text, then Enter."
    printf 'pasted: zażółć 日本 %s' "$(date +%H:%M)" | pbcopy
    read -r -p "   Press Return to start " _ < /dev/tty
    session type
    fi
    echo "2. Drag a large selection, press D and draw two long lines. Then wait until 25 seconds"
    echo "   are over, and press Enter."
    read -r -p "   Press Return to start " _ < /dev/tty
    session look
    grep "Physical footprint" memory.txt
    # Region, resident and dirty size, for everything that has written pages.
    sed -n '/^REGION TYPE/,/^TOTAL/p' memory.txt | grep -v " 0K *0K *0K *0K " | cut -c1-110
    sed -n '/MALLOC ZONE/,$p' memory.txt
} 2>&1 | tee text.txt
