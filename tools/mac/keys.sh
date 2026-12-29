#!/bin/bash
# keys.sh: which event loop really receives a hotkey. Needs somebody at the keyboard.
#
# Three times 10 seconds. Each press must print "hotkey". Changes nothing and keeps the answer in
# keys.txt beside itself.
set -u
cd "$(dirname "$0")" || exit 1
for mode in hotkey hotkey-plain hotkey-app; do
    echo "== $mode: press Control+Option+Command+K three times now (10 seconds)"
    STEP=10 ./mac_check "$mode" 2>&1
    echo
done | tee keys.txt
echo "Done. Presses seen: $(grep -c '^hotkey$' keys.txt) of 9"
