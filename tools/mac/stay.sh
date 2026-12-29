#!/bin/bash
# stay.sh: the program that waits for the hotkey. Needs somebody at the keyboard for 30 seconds.
#
# Uses Control+Option+Command+K. Pictures go to ~/Pictures, as they will later. Ends only the
# program that it started, and keeps the answer in stay.txt beside itself.
set -u
cd "$(dirname "$0")" || exit 1
pictures() { find ~/Pictures -maxdepth 1 -name '*.png' | wc -l | tr -d ' '; }
{
    ./shot --hotkey Ctrl+Alt+Cmd+K & pid=$!
    sleep 5
    ./mac_check of "$pid" 2>&1
    before=$(pictures)
    echo "HOLD Control+Option+Command+K down for 5 seconds, then let go (10 seconds)"
    sleep 10
    held=$(pictures)
    echo "pictures from holding: $((held - before)), must be 1"
    echo "PRESS it 5 times, about once a second (10 seconds)"
    sleep 10
    echo "pictures from pressing: $(($(pictures) - held)), must be 5"
    ./mac_check of "$pid" 2>&1
    kill "$pid"
} 2>&1 | tee stay.txt
