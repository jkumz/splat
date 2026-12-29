#!/bin/bash
# text.sh: the text tool, and where the selector's memory goes. Needs somebody at the keyboard.
#
# The first part only prints numbers. The second covers the display under the pointer for at most 60
# seconds and saves one picture. It changes no clipboard.
set -u
cd "$(dirname "$0")" || exit 1
mkdir -p pictures
export SHOT_STATS=1
{
    for text in "" "Hello, office AVAWA" "שלום abc (12)" "مرحبا" "สวัสดี น้ำ" "हिन्दी कि" "日本語" "a 😀 b" "é ñ"; do
        echo "== $text"
        ./type_check set "" "$text" record 2>&1 | tr '\n' ';'
        echo " size $(wc -c < record)"
    done
    rm -f record
    echo
    echo "Drag a selection, press T, click inside it. Type a word, then an accent with Option+E and"
    echo "then E, then something in another script if you have one. Press Escape once to finish the"
    echo "text, draw two long lines with D, wait 5 seconds, then press Enter."
    read -r -p "   Press Return to start " _ < /dev/tty
    ./shot gui -g -p pictures 2>&1 & pid=$!
    ( sleep 60; kill "$pid" 2>/dev/null && echo "ended after 60 seconds" ) & guard=$!
    # The last answer that comes before the program ends is the one that counts.
    while kill -0 "$pid" 2>/dev/null; do
        vmmap -summary "$pid" > new.txt 2>/dev/null && grep -q "^TOTAL" new.txt && mv new.txt memory.txt
        sleep 1
    done
    wait "$pid"; echo "exit status $?"
    kill "$guard" 2>/dev/null
    grep "Physical footprint" memory.txt
    # Region, resident and dirty size, for everything that has written pages.
    sed -n '/^REGION TYPE/,/^TOTAL/p' memory.txt | grep -v " 0K *0K *0K *0K " | cut -c1-110
    sed -n '/MALLOC ZONE/,$p' memory.txt
} 2>&1 | tee text.txt
echo "Done. Paste everything above, and send the newest file from ~/shot-mac/pictures."
