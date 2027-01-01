#!/bin/bash
# check.sh [--only "STEP..."] [--no-tray] [KEY]: every check that needs a real Mac, once, and installs this build.
#
# About ten minutes. The first four go by themselves: colours, the clipboard, what waiting costs,
# 100 captures. The rest needs somebody at the keyboard. It replaces what is on the clipboard.
# Steps for --only: colours clipboard waiting captures typing displays pins installed
# menu practice pin_practice files panels panel settings unsaved crashes keys escape.
# Everything is written to check.txt, which holds no pictures. The words go on to install.sh.
set -u
cd "$(dirname "$0")" || exit 1
steps="colours clipboard waiting captures typing displays pins installed menu"
if [ "${1:-}" = --only ]; then steps=$2; shift 2; fi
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
# Runs a program that has to end by itself in so many seconds.
within() {
    local seconds=$1 number start=$SECONDS
    shift
    "$@" & number=$!
    while kill -0 $number 2> /dev/null; do
        if [ $((SECONDS - start)) -ge "$seconds" ]; then
            kill $number
            echo "did not end by itself in $seconds seconds" >&2
            return 1
        fi
        sleep 0.2
    done
    wait $number
}
pixels() { sips -s format bmp "$1" --out "$2" > /dev/null 2>&1 && [ -s "$2" ]; }

colours() {
    echo "== Colours. The screen shows small coloured squares for 15 seconds. Hands off."
    sleep 2
    STEP=15 ./mac_check colours 2>&1 & pid=$!
    sleep 8
    # Without the squares the rest would compare a screen on which things move.
    if ! kill -0 "$pid" 2> /dev/null; then echo "FAIL the squares are gone"; pid=""; return; fi
    ./splat screen -r > "$work/ours.png"
    screencapture -x -m "$work/apple.png"
    wait "$pid"; pid=""
    if pixels "$work/ours.png" "$work/ours.bmp" && pixels "$work/apple.png" "$work/apple.bmp"; then
        said=$(./same_check "$work/ours.bmp" "$work/apple.bmp" 2>&1); echo "$said"
        # macOS's light for "the screen is recorded" stands above everything and fades.
        if [[ $said =~ in\ ([0-9]+)x([0-9]+)\ at\ [0-9]+,([0-9]+)$ ]] && ((BASH_REMATCH[1] <= 40 &&
            BASH_REMATCH[2] <= 40 && BASH_REMATCH[3] <= 40)); then
            echo "PASS same pixels as Apple's screencapture but for the recording light"
        elif [[ $said == *": same" ]]; then echo "PASS same pixels as Apple's screencapture"
        else echo "FAIL other pixels than Apple's screencapture"; fi
    else echo "FAIL no pictures to compare"; fi
    sips -g profile -g pixelWidth -g pixelHeight "$work/ours.png" "$work/apple.png" | grep -v '^/'
}

clipboard() {
    echo "== Clipboard."
    ./splat screen -c -p "$work/copied.png" > /dev/null
    osascript -e "set f to open for access POSIX file \"$work/pasted.png\" with write permission" \
        -e 'write (the clipboard as «class PNGf») to f' -e 'close access f' > /dev/null
    if [ -s "$work/copied.png" ] && cmp "$work/copied.png" "$work/pasted.png"; then
        echo "PASS the clipboard has exactly the saved picture"
    else echo "FAIL the clipboard has something else"; fi
}

waiting() {
    echo "== What waiting costs, with the icon and without."
    waiting_with
    waiting_with --no-tray
}

# Starts the waiting program with these words and measures it after 5 seconds.
waiting_with() {
    ./splat stay ${1+"$@"} --hotkey Ctrl+Alt+Cmd+K & pid=$!
    sleep 5
    memory "$pid" "waiting $*"
    kill "$pid"; wait "$pid" 2> /dev/null; pid=""
}

captures() {
    echo "== 100 captures, about two minutes. Nothing shows."
    rm -f taken.txt
    others "before"
    ./mac_check starts 2>&1
    echo "captures that worked: $(wc -l < taken.txt 2> /dev/null | tr -d ' '), should be 90 to 100"
    others "after"
}

typing() {
    echo "== Text. Read this first. When you press Return here, the screen goes dark: that is Splat."
    echo "   1. Drag a large selection with the mouse."
    echo "   2. Press T, then click inside the selection. Now you can type."
    echo "   3. Type a few words. Then press Option+E, let go, and press E: that gives é."
    echo "   4. Press Cmd+V: 'pasted: zażółć 日本' and a thumb appear."
    echo "   5. Press Ctrl+Cmd+Space, pick two emoji, close that window."
    echo "   6. Press Escape once to finish the text, then Enter. The picture opens."
    printf 'pasted: zażółć 日本 👍🏽' | pbcopy
    wait_for "To start"
    SPLAT_STATS=1 ./splat gui -p "$work/text.png" 2>&1 | grep -E 'footprint|splat:|trap|mac:'
    if [ ! -s "$work/text.png" ]; then echo "FAIL no picture from the text step"; return; fi
    open "$work/text.png"
    ask "Was the accent an é, and did the pasted words appear?"
    ask "Did the emoji window open, and do the emoji look like Apple's, not blurred?"
}

# The selector types by itself: a letter, an accent, the clipboard, and the emoji window.
practice() {
    local words="pasted: zażółć 日本 👍🏽"
    echo "== Text without hands. The screen goes dark for about 15 seconds. Hands off."
    printf '%s' "$words" | LC_ALL=en_GB.UTF-8 pbcopy
    rm -f text.png
    SPLAT_PRACTICE=1 ./splat gui -p "$PWD/text.png" > /dev/null 2> "$work/said" & pid=$!
    for _ in $(seq 60); do
        kill -0 "$pid" 2> /dev/null || break
        # One above the selector: the emoji window.
        ./mac_check windows >> "$work/windows" 2>&1
        sleep 0.3
    done
    kill "$pid" 2> /dev/null && echo "FAIL the selector did not end"
    wait "$pid" 2> /dev/null; pid=""
    cat "$work/said"
    if grep -qF "typed: aé$words" "$work/said"; then echo "PASS a letter, an accent, bold, underlined and Cmd+V (look at text.png)"
    else echo "FAIL other text than a, é and the clipboard's"; fi
    if grep -q "layer 1001 " "$work/windows"; then echo "PASS the emoji window opened in front"
    else echo "FAIL no emoji window. There were:"; sort "$work/windows" | uniq -c; fi
    if [ -s text.png ]; then echo "PASS the picture was saved"; else echo "FAIL no picture"; fi
}

# Every kind of file, and selections from the command line. Nobody has to do anything.
files() {
    local suffix said
    echo "== Files and regions. The screen goes dark for a moment. Hands off."
    for suffix in png jpg webp heic bmp tiff ppm; do
        ./splat screen --region 640x400+20+100 -p "$work/one.$suffix" > /dev/null
        # Apple reads no PPM; its first line says enough.
        if [ $suffix = ppm ]; then said=$(head -c 11 "$work/one.ppm" | tr '\n' ' ')
        else said=$(sips -g format -g pixelWidth -g pixelHeight -g profile "$work/one.$suffix" 2>&1 |
            awk '/:/ { printf "%s ", $2 }'); fi
        case "$said" in *"640 400"*) echo "PASS $suffix: $said";; *) echo "FAIL $suffix: $said";; esac
    done
    # The whole display, which shows what each kind costs in memory, time and size.
    for suffix in png webp heic; do
        SPLAT_STATS=1 ./splat screen -p "$work/all.$suffix" 2>&1 > /dev/null | sed "s/^/$suffix, whole display: /"
        echo "$suffix, whole display: $(($(stat -f %z "$work/all.$suffix") / 1024)) KB in the file"
        pixels "$work/all.$suffix" "$work/all-$suffix.bmp" || echo "FAIL $suffix cannot be read"
    done
    said=$(XDG_CACHE_HOME="$work" ./splat gui -s -g --region 300x200+40+120 -p "$work/two.png" | head -1)
    [ "$said" = "300x200+40+120" ] && echo "PASS --region with -s" || echo "FAIL --region: $said"
    said=$(XDG_CACHE_HOME="$work" ./splat gui -s -g --last-region -p "$work/three.png" | head -1)
    [ "$said" = "300x200+40+120" ] && echo "PASS --last-region" || echo "FAIL --last-region: $said"
}

# The save panel and the menu of programs open and answer themselves.
panels() {
    local said
    echo "== The save panel and Open With, about 15 seconds. Both close by themselves. Hands off."
    mkdir -p "$work/splat" "$work/chosen"
    printf '[General]\nsavePath=%s\nsaveAsFileExtension=jpg\nfilenamePattern=check %%Y\n' "$work/chosen" \
        > "$work/splat/splat.ini"
    # Without a guard somebody's click would end a panel that hangs, and hide the fault.
    said=$(XDG_CONFIG_HOME="$work" SPLAT_STATS=1 SPLAT_PRACTICE=save within 15 ./splat gui 2> "$work/said")
    grep footprint "$work/said"
    case "$said" in */chosen/check\ 20[0-9][0-9].jpg) echo "PASS the save panel";; *) echo "FAIL the save panel: $said $(tail -1 "$work/said")";; esac
    sips -g format "$work/chosen/"* | tail -1
    said=$(XDG_CONFIG_HOME="$work" SPLAT_STATS=1 SPLAT_PRACTICE=open within 15 ./splat gui 2> "$work/said")
    grep footprint "$work/said"
    case "$said" in *"/usr/bin/open -a "*.app*check*) echo "PASS Open With";; *) echo "FAIL Open With: $said $(tail -1 "$work/said")";; esac
}

# The side panel, picking a colour and the settings window, all by themselves.
panel() {
    local want fonts
    echo "== The side panel, about 5 seconds. Hands off."
    SPLAT_STATS=1 SPLAT_PRACTICE=panel within 20 ./splat gui -p "$work/panel.bmp" > /dev/null 2> "$work/said"
    cat "$work/said"
    fonts=$(sed -n 's/^fonts: \([0-9]*\), annotations: 1$/\1/p' "$work/said")
    if [ "${fonts:-0}" -gt 20 ]; then echo "PASS the list of fonts and of annotations"
    else echo "FAIL the lists: $(tail -1 "$work/said")"; fi
    # The box was drawn 100 pixels large, 200 from the left and 300 from the top of the selection.
    want=$(sed -n 's/^picked: //p' "$work/said")
    # My own BMP holds the display's numbers. One made by sips would have them in sRGB.
    if [ -s "$work/panel.bmp" ] && [ -n "$want" ] &&
        [ "$(colour_at "$work/panel.bmp" 250 350)" = "$want" ]; then echo "PASS the picked colour was drawn"
    else echo "FAIL picked $want, drawn $(colour_at "$work/panel.bmp" 250 350)"; fi
}

# Another program has the keyboard when the selector opens, as after installing, or takes it later.
# Tried on macOS 26.7 with SLPSGetKeyFocusProcess: a window and the window server agree on who has the
# keyboard, but for milliseconds. A window that has it back so fast may never notice that it lost it.
keys() {
    echo "== Another window wants the keyboard, about 25 seconds. The screen goes dark 3 times. Hands off."
    steal keys-lost 0 2
    if ! thief_had_it; then echo "FAIL the check: the other window never got the keyboard"
    elif grep -q 'at the end: no' "$work/said"; then echo "PASS the check sees a selector that does not take the keyboard back"
    else echo "FAIL the check: the keyboard came back without being taken: $(taken)"; fi
    steal keys 0 2; judge_keys "a window that comes later"
    steal keys 2 0; judge_keys "a window that was there first, as after installing"
}
# steal PRACTICE A B: the other window comes, A seconds later the selector; or that one first and B.
steal() {
    : > "$work/thief"
    { sleep "$3"; STEP=30 exec ./mac_check thief; } 2> "$work/thief" & pid=$!
    sleep "$2"
    if [ "$1" = by-hand ]; then SPLAT_STATS=1 within 20 ./splat gui > /dev/null 2> "$work/said"
    else SPLAT_STATS=1 SPLAT_PRACTICE=$1 within 20 ./splat gui > /dev/null 2> "$work/said"; fi
    status=$?
    # What the other window gets now, it gets because the selector is gone.
    kill "$pid" 2> /dev/null; wait "$pid" 2> /dev/null; pid=""
}
taken() { sed -n 's/^keyboard taken back: \([0-9]*\)x$/\1/p' "$work/said"; }
thief_had_it() { grep -q '^thief: got' "$work/thief" || [ "$(taken)" -gt 0 ] 2> /dev/null; }
judge_keys() {
    if ! thief_had_it; then echo "FAIL the check: with $1, the other window never got the keyboard"
    elif grep -q 'at the end: yes' "$work/said"; then echo "PASS the selector has the keyboard despite $1"
    else echo "FAIL $1 kept the keyboard: $(tr '\n' ';' < "$work/said")"; fi
}

# The same with a real key: only a person's Escape shows that keys arrive.
escape() {
    echo "== Escape, twice. Each time the screen goes dark. Wait 4 seconds, then press Escape once."
    echo "   If nothing happens, wait: it ends by itself after 20 seconds."
    wait_for "Ready"
    steal by-hand 2 0; judge_escape "a window that was there first, as after installing"
    sleep 1
    steal by-hand 0 2; judge_escape "a window that came later"
}
judge_escape() {
    if [ "$status" != 2 ]; then echo "FAIL Escape did not close the selector, with $1: status $status, $(tr '\n' ';' < "$work/said")"
    elif ! thief_had_it; then echo "FAIL the check: Escape came before the other window. Wait longer next time"
    else echo "PASS Escape closed the selector despite $1"; fi
}

# The colour of one pixel of a BMP from sips, as #rrggbb.
colour_at() {
    local start width height bits row at b
    [ -s "$1" ] || return
    number() { od -An -t u"$3" -j "$2" -N "$3" "$1" | tr -d ' '; }
    start=$(number "$1" 10 4); width=$(number "$1" 18 4); height=$(od -An -t d4 -j 22 -N 4 "$1" | tr -d ' ')
    bits=$(number "$1" 28 2); row=$(((width * bits / 8 + 3) / 4 * 4))
    if [ "$height" -gt 0 ]; then at=$((start + (height - 1 - $3) * row + $2 * bits / 8))
    else at=$((start + $3 * row + $2 * bits / 8)); fi
    b=$(od -An -t x1 -j "$at" -N 3 "$1" | tr -d ' ')
    echo "#${b:4:2}${b:2:2}${b:0:2}"
}

settings() {
    local file=$work/splat/splat.ini line missing=""
    echo "== The settings window, about 5 seconds. It fills itself in, saves and closes. Hands off."
    mkdir -p "$work/splat"
    printf '; mine\n[General]\njpegQuality=60\n' > "$file"
    XDG_CONFIG_HOME="$work" SPLAT_STATS=1 SPLAT_PRACTICE=settings within 15 ./splat settings 2>&1
    for line in "; mine" jpegQuality=60 saveAsFileExtension=tiff drawFontSize=12 fontFamily=Helvetica \
        saveLastRegion=true TAKE_SCREENSHOT=Ctrl+Shift+K TYPE_PENCIL=Ctrl+Shift+J \
        'filenamePattern="ü %F"'; do grep -qxF "$line" "$file" || missing="$missing [$line]"; done
    # The system may round a colour by one step on its way through the window.
    grep -qE '^drawColor=#1[123](7f|80|81)(ef|f0|f1)$' "$file" || missing="$missing [drawColor]"
    if [ -z "$missing" ]; then echo "PASS the settings window"
    else echo "FAIL the settings window, not in the file:$missing"; cat "$file"; fi
}

# A folder that takes nothing: the picture must turn up elsewhere, with a reason and an alert.
unsaved() {
    local home=$work/home pid said
    echo "== A folder that cannot be written. An alert shows for 3 seconds. Hands off."
    mkdir -p "$home/Pictures" "$home/Library/Logs" "$home/.config/splat" "$work/shut"
    chmod 555 "$work/shut"
    printf '[General]\nsavePath=%s\n' "$work/shut" > "$home/.config/splat/splat.ini"
    XDG_CONFIG_HOME="$home/.config" HOME="$home" ./splat gui -s --region 300x200+40+120 2> "$work/said"
    said=$(cat "$work/said")
    if [[ $said == *"does not allow"*"It is here: $home/Pictures/"* ]] && ls "$home/Pictures/"*.png > /dev/null 2>&1 &&
        grep -q "does not allow" "$home/Library/Logs/Splat.log"; then echo "PASS a failed save keeps the picture"
    else echo "FAIL a failed save: $said"; fi
    XPC_SERVICE_NAME=splat.hotkey XDG_CONFIG_HOME="$home/.config" HOME="$home" \
        ./splat gui -s --region 300x200+40+120 2> "$work/said" & pid=$!
    sleep 5
    case "$(ps -p $pid -o comm=)" in *osascript*) echo "PASS the alert";; *) echo "FAIL no alert: $(cat "$work/said")";; esac
    kill $pid 2> /dev/null
    chmod 755 "$work/shut"
}

# macOS lets go of what I gave it whenever it likes, even after I am done with it.
crashes() {
    local i said failed=0
    echo "== What macOS keeps for longer than I do, then 100 captures. Nothing shows, about a minute."
    if [ -x ./mac_check_before ]; then
        ./mac_check_before blocks > "$work/said" 2>&1
        if grep -q "crash: SIG" "$work/said"; then echo "PASS the program before the fix crashes: $(grep -m1 "crash: SIG" "$work/said")"
        else echo "FAIL the program before the fix does not crash: $(tail -1 "$work/said")"; fi
    fi
    ./mac_check blocks > "$work/said" 2>&1
    if grep -q "100 were let go" "$work/said"; then echo "PASS no crash after the fix"
    else echo "FAIL $(head -3 "$work/said" | tr '\n' ' ')"; fi
    for ((i = 0; i < 100; i++)); do
        rm -f "$work/loop.ppm"
        # Freed memory is overwritten at once, so that nobody can use it unnoticed.
        MallocScribble=1 MallocPreScribble=1 ./splat screen --region 640x400+20+100 \
            -p "$work/loop.ppm" > /dev/null 2> "$work/said"
        [ -s "$work/loop.ppm" ] || { failed=$((failed + 1)); head -2 "$work/said"; }
    done
    if [ $failed = 0 ]; then echo "PASS 100 captures"; else echo "FAIL $failed of 100 captures"; fi
}

# A pin copies itself 600 times and closes. Its memory has to come to rest.
pin_practice() {
    local pinned now last="" before="" i=0
    echo "== A pin without hands: 600 copies, two or three minutes. A small picture shows."
    if pgrep -f "splat pins" > /dev/null; then echo "SKIPPED close the open pins first"; return; fi
    SPLAT_PRACTICE=1 ./splat screen --pin
    pinned=$(pgrep -f "splat pins" | head -1)
    if [ -z "$pinned" ]; then echo "FAIL no pin"; return; fi
    while [ $i -lt 150 ] && kill -0 "$pinned" 2> /dev/null; do
        now=$(./mac_check of "$pinned" 2>&1 | awk '$4 > 0 { print $4 }')
        [ -n "$now" ] && last=$now && printf '%s ' "$now"
        i=$((i + 1)); echo "$now" >> "$work/pin"
        sleep 2
    done
    echo "KiB, every 2 seconds"
    kill "$pinned" 2> /dev/null && echo "FAIL the pin did not end"
    # macOS takes about 1 MB more at some moment, sooner or later. What counts is that it stops: the
    # last third of the copies may not go above the highest point before it.
    before=$(grep . "$work/pin" | head -n "$((i * 2 / 3))" | sort -n | tail -1)
    last=$(grep . "$work/pin" | tail -n "$((i / 3))" | sort -n | tail -1)
    if [ $((${last:-99999} - ${before:-0})) -lt 300 ]; then echo "PASS level: at most $before KiB, and $last in the last third"
    else echo "FAIL still growing: at most $before KiB, and $last in the last third"; fi
}

displays() {
    local count
    count=$(system_profiler SPDisplaysDataType 2> /dev/null | grep -c Resolution)
    echo "== Displays: $count"
    if [ "$count" -lt 2 ]; then echo "SKIPPED needs a second display"; return; fi
    echo "   A selector opens on all of them. Select on one, then on the other, draw there, Enter."
    wait_for "Ready"
    ./splat gui -g -p "$work/display.png"
    [ -s "$work/display.png" ] && open "$work/display.png"
    ask "Did both work, and does the picture show the right part?"
}

pins() {
    local pinned
    echo "== A pin. When you press Return here, the screen goes dark again. Drag a small"
    echo "   selection and press Enter. The picture stays on the screen, on top."
    if pgrep -f "splat pins" > /dev/null; then echo "SKIPPED close the open pins first"; return; fi
    wait_for "To start"
    ./splat gui --pin
    pinned=$(pgrep -f "splat pins" | head -1)
    if [ -z "$pinned" ]; then echo "FAIL no pin"; return; fi
    memory "$pinned" "pin"
    wait_for "Click the pin and press Cmd+C once"
    memory "$pinned" "pin after 1 copy"
    wait_for "Press Cmd+C on it 10 more times, waiting for the green line each time"
    memory "$pinned" "pin after 11 copies"
    wait_for "Click it and press Escape"
}

installed() {
    echo "== Install this build, and its icon."
    ./install.sh ${1+"$@"} || { echo "FAIL not installed"; return; }
    echo "   Press the hotkey and allow Splat in System Settings. Then press the hotkey again:"
    echo "   the screen goes dark. Drag a selection, wait 3 seconds, then press Escape."
    wait_for "When that is done"
    ask "Did the screen stay dark until you pressed Escape?"
    number=$(launchctl print "gui/$(id -u)/splat.hotkey" 2> /dev/null | sed -n 's/^[[:space:]]*pid = //p')
    if [ -n "$number" ]; then memory "$number" "Splat.app"; else echo "FAIL Splat.app does not run"; fi
}

menu() {
    case " $* " in *" --no-tray "*) return;; esac
    ask "Is there an icon in the menu bar, and does Take Screenshot in its menu work?"
    ask "Do Edit Settings and Open Screenshots Folder open the right things?"
    ask "Choose Use Changed Settings, then press the hotkey. Does it still work?"
}

{
    pid=""
    # Programs in the background do not hear Ctrl+C, so the last one is ended here.
    trap '[ -n "$pid" ] && kill "$pid" 2> /dev/null' EXIT
    trap 'exit 130' INT TERM PIPE
    echo "Splat $(shasum splat | cut -c1-8), macOS $(sw_vers -productVersion)"
    for step in $steps; do "$step" ${1+"$@"}; done
    log="$HOME/Library/Logs/Splat.log"
    if [ -s "$log" ]; then echo "== The last lines of $log"; tail -15 "$log"; fi
    echo "== Done"
} 2>&1 | tee check.txt
grep -E '^(FAIL|SKIPPED|ANSWER)' check.txt | grep -v ' yes$'
echo "(Lines above this one repeat what failed, was skipped or was wrong.)"
echo "Paste everything above, or send the file $(pwd)/check.txt"
! grep -q "^FAIL" check.txt
