#!/bin/bash
# pin.sh: pinned pictures. Needs somebody at mouse and keyboard, about three minutes. It replaces
# what is on the clipboard and saves one picture in ~/Pictures.
set -u
cd "$(dirname "$0")" || exit 1
ask() { read -r -p "   $1, then press Return here " _ < /dev/tty; }
count() { pgrep -f "shot pins" | wc -l | tr -d ' '; }
touch pin.txt.start
{
    if [ "$(count)" != 0 ]; then echo "pins are open already, close them first"; exit 1; fi
    for i in 1 2; do
        echo "$i. Drag a small selection and press Enter. It should stay where it was."
        ask "Ready"
        ./shot gui --pin; echo "exit status $?"
    done
    pid=$(pgrep -f "shot pins")
    echo "programs for two pins: $(count), must be 1"
    ./mac_check of "$pid" 2>&1
    echo "Drag a pin, use the wheel on it, then R, L, 5 and 0. Is the picture sharp, are its colours right?"
    ask "Try all of that"
    ./mac_check of "$pid" 2>&1
    vmmap -summary "$pid" 2>/dev/null | sed -n '/^Physical/p; /^REGION TYPE/,/^TOTAL/p' | grep -v " 0K *0K *0K *0K " | cut -c1-110
    echo "Click a pin and press Cmd+C. The thin line around it should turn green for a moment."
    ask "Then"
    osascript -e 'clipboard info' | cut -c1-120
    echo "Right-click the pin: a menu opens. Rotate it there, then choose Save to file. Green again?"
    ask "Then"
    new=$(find ~/Pictures -maxdepth 1 -name '*.png' -newer pin.txt.start 2>/dev/null | tail -1)
    echo "saved: ${new:-nothing}"
    [ -n "$new" ] && sips -g pixelWidth -g pixelHeight -g profile "$new" | tail -3
    echo "after that:"; ./mac_check of "$pid" 2>&1
    echo "Click each pin and press Escape, or choose Close in the menu."
    ask "Close both"
    sleep 1
    echo "programs left: $(count), must be 0"
    [ "$(count)" = 0 ] || kill "$pid"
    # The file for starting at login, in a folder that macOS does not look at.
    mkdir -p home/Library
    HOME="$PWD/home" ./shot login && plutil -lint home/Library/LaunchAgents/shot.hotkey.plist
    HOME="$PWD/home" ./shot login --off; ls home/Library/LaunchAgents
} 2>&1 | tee pin.txt
echo "Done. Paste everything above, and say what looked wrong."
