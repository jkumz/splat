#!/bin/bash
# check.sh [--no-tray] [KEY]: every check that needs a real Mac, once, and installs this build.
#
# About ten minutes. The first four go by themselves: colours, the clipboard, what waiting costs,
# 100 captures. The rest needs somebody at the keyboard. It replaces what is on the clipboard.
# Everything is written to check.txt, which holds no pictures. The words go on to install.sh.
set -u
cd "$(dirname "$0")" || exit 1
work=$(mktemp -d) || exit 1
trap 'rm -rf "$work" taken.txt' EXIT
trap 'exit 130' INT TERM

wait_for() { read -r -p "   $1, then press Return here " _ < /dev/tty; }
# Asks a question. Return alone means yes; anything else is noted as it was typed.
ask() {
    local answer
    read -r -p "   $1 Return for yes, or say what was wrong: " answer < /dev/tty
    echo "ANSWER $1 ${answer:-yes}"
}
memory() { ./mac_check of "$1" 2>&1 | sed "s/^mac_check of [0-9]*/memory of $2, now and at most, KiB:/"; }
others() {
    local name number
    for name in replayd pboard; do
        number=$(pgrep -x "$name" | head -1)
        [ -n "$number" ] && memory "$number" "$name $1"
    done
}
pixels() { sips -s format bmp "$1" --out "$2" > /dev/null 2>&1 && [ -s "$2" ]; }

colours() {
    echo "== 1. Colours. The screen shows small coloured squares for 15 seconds. Hands off."
    sleep 2
    STEP=15 ./mac_check colours 2>&1 & pid=$!
    sleep 5
    ./shot screen -r > "$work/ours.png"
    screencapture -x -m "$work/apple.png"
    wait "$pid"; pid=""
    if pixels "$work/ours.png" "$work/ours.bmp" && pixels "$work/apple.png" "$work/apple.bmp"; then
        if cmp -s "$work/ours.bmp" "$work/apple.bmp"; then echo "PASS same pixels as Apple's screencapture"
        else echo "FAIL other pixels than Apple's: $(cmp -l "$work/ours.bmp" "$work/apple.bmp" | wc -l) bytes"; fi
    else echo "FAIL no pictures to compare"; fi
    sips -g profile -g pixelWidth -g pixelHeight "$work/ours.png" "$work/apple.png" | grep -v '^/'
}

clipboard() {
    echo "== 2. Clipboard."
    ./shot screen -c -p "$work/copied.png" > /dev/null
    osascript -e "set f to open for access POSIX file \"$work/pasted.png\" with write permission" \
        -e 'write (the clipboard as «class PNGf») to f' -e 'close access f' > /dev/null
    if [ -s "$work/copied.png" ] && cmp "$work/copied.png" "$work/pasted.png"; then
        echo "PASS the clipboard has exactly the saved picture"
    else echo "FAIL the clipboard has something else"; fi
}

# Starts the waiting program with these words and measures it after 5 seconds.
waiting() {
    ./shot stay ${1+"$@"} --hotkey Ctrl+Alt+Cmd+K & pid=$!
    sleep 5
    memory "$pid" "waiting $*"
    kill "$pid"; wait "$pid" 2> /dev/null; pid=""
}

captures() {
    echo "== 4. 100 captures, about two minutes. Nothing shows."
    rm -f taken.txt
    others "before"
    ./mac_check starts 2>&1
    echo "captures that worked: $(wc -l < taken.txt 2> /dev/null | tr -d ' '), should be 90 to 100"
    others "after"
}

typing() {
    echo "== 5. Text. Drag a large selection, press T, click inside it. Then type:"
    echo "   a few words; Option+E and then E; Cmd+V; Ctrl+Cmd+Space and pick two emoji."
    echo "   If you use Chinese or Japanese, switch to it and type some, too."
    echo "   Then Escape once, and Enter."
    printf 'pasted: zażółć 日本 👍🏽' | pbcopy
    wait_for "Ready"
    SHOT_STATS=1 ./shot gui -p "$work/text.png" 2>&1 | grep -i footprint
    [ -s "$work/text.png" ] && open "$work/text.png"
    ask "Was the accent an é, and did the pasted words appear?"
    ask "Did the emoji window open, and do the emoji look like Apple's, not blurred?"
    ask "If you tried Chinese or Japanese: did the list of words show, next to the text?"
}

displays() {
    local count
    count=$(system_profiler SPDisplaysDataType 2> /dev/null | grep -c Resolution)
    echo "== 6. Displays: $count"
    if [ "$count" -lt 2 ]; then echo "SKIPPED needs a second display"; return; fi
    echo "   A selector opens on all of them. Select on one, then on the other, draw there, Enter."
    wait_for "Ready"
    ./shot gui -g -p "$work/display.png"
    [ -s "$work/display.png" ] && open "$work/display.png"
    ask "Did both work, and does the picture show the right part?"
}

pins() {
    local pinned
    echo "== 7. A pin. Drag a small selection and press Enter. It stays on the screen."
    if pgrep -f "shot pins" > /dev/null; then echo "SKIPPED close the open pins first"; return; fi
    wait_for "Ready"
    ./shot gui --pin
    pinned=$(pgrep -f "shot pins" | head -1)
    if [ -z "$pinned" ]; then echo "FAIL no pin"; return; fi
    memory "$pinned" "pin"
    wait_for "Click the pin and press Cmd+C once"
    memory "$pinned" "pin after 1 copy"
    wait_for "Press Cmd+C on it 10 more times, waiting for the green line each time"
    memory "$pinned" "pin after 11 copies"
    wait_for "Click it and press Escape"
}

installed() {
    echo "== 8. Install this build, and its icon."
    ./install.sh ${1+"$@"} || { echo "FAIL not installed"; return; }
    wait_for "Press the hotkey, allow Shot in System Settings, press it again until the selector
   opens, Escape"
    ask "Did the selector open?"
    case " $* " in *" --no-tray "*) ;; *)
        ask "Is there an icon in the menu bar, and does Take Screenshot in its menu work?"
        ask "Do Edit Settings and Open Screenshots Folder open the right things?"
        ask "Choose Use Changed Settings, then press the hotkey. Does it still work?";;
    esac
    number=$(launchctl print "gui/$(id -u)/shot.hotkey" 2> /dev/null | sed -n 's/^[[:space:]]*pid = //p')
    if [ -n "$number" ]; then memory "$number" "Shot.app"; else echo "FAIL Shot.app does not run"; fi
}

{
    pid=""
    # Programs in the background do not hear Ctrl+C, so the last one is ended here.
    trap '[ -n "$pid" ] && kill "$pid" 2> /dev/null' EXIT
    trap 'exit 130' INT TERM PIPE
    echo "Shot $(shasum shot | cut -c1-8), macOS $(sw_vers -productVersion)"
    colours
    clipboard
    echo "== 3. What waiting costs, with the icon and without."
    waiting
    waiting --no-tray
    captures
    typing
    displays
    pins
    installed ${1+"$@"}
    echo "== Done"
} 2>&1 | tee check.txt
grep -E '^(FAIL|SKIPPED|ANSWER)' check.txt | grep -v ' yes$'
echo "(Lines above this one repeat what failed, was skipped or was wrong.)"
echo "Paste everything above, or send the file $(pwd)/check.txt"
