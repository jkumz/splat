#!/bin/bash
# stay.sh: the program that waits for the hotkey. Needs somebody at the keyboard for 40 seconds.
#
# Uses Control+Option+Command+K. Ends only what it started, and keeps the answer in stay.txt.
set -u
cd "$(dirname "$0")" || exit 1
# Prints how many different selectors ran in this many seconds, and ends the last one.
count_for() {
    local seen="" child
    trap 'exit 130' INT TERM PIPE
    for _ in $(seq $(($1 * 5))); do
        child=$(pgrep -P "$pid")
        case " $seen " in *" $child "*) ;; *) seen="$seen $child";; esac
        sleep 0.2
    done
    [ -n "$child" ] && kill "$child" 2>/dev/null
    echo "$seen" | wc -w | tr -d ' '
}
{
    # One that an interrupted run of this script left behind still has the hotkey.
    old=$(pgrep -f "splat --hotkey Ctrl\+Alt\+Cmd\+K")
    if [ -n "$old" ]; then echo "ending my old one: $old"; kill $old; sleep 1; fi
    pid=""
    # Programs in the background do not hear Ctrl+C, so it is ended here.
    trap '[ -n "$pid" ] && kill "$pid" 2>/dev/null' EXIT
    trap 'exit 130' INT TERM PIPE
    ./splat --hotkey Ctrl+Alt+Cmd+K & pid=$!
    sleep 5
    if ! kill -0 "$pid" 2>/dev/null; then echo "it did not stay"; pid=""; exit 1; fi
    ./mac_check of "$pid" 2>&1
    echo "HOLD Control+Option+Command+K for 5 seconds. A selector appears: let it be (12 seconds)"
    echo "selectors from holding: $(count_for 12), must be 1"
    sleep 1
    echo "PRESS it once, then Escape. Do that 3 times (20 seconds)"
    echo "selectors from pressing: $(count_for 20), must be 3"
    ./mac_check of "$pid" 2>&1
} 2>&1 | tee stay.txt
