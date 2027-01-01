#!/bin/bash
# setup.sh: what `Install Splat.app` does. It asks, then runs install.sh or uninstall.sh.
#
# Those two are the same scripts that curl, Nix and Homebrew use, so there is one installed copy,
# ~/Applications/Splat.app, however it got there. An update keeps the hotkey and --no-tray.
set -u
here=$(cd "$(dirname "$0")" && pwd)
cd "$here" || exit 1
app="$HOME/Applications/Splat.app"
agent="$HOME/Library/LaunchAgents/splat.hotkey.plist"

# ask TEXT BUTTON...: prints the button. The last one is the default, and Cancel counts for Esc.
ask() {
    /usr/bin/osascript - "$@" 2> /dev/null << 'SCRIPT'
on run argv
    set theButtons to rest of argv
    set lastOne to count of theButtons
    tell current application to activate
    set theAnswer to display dialog (item 1 of argv) with title "Splat" buttons theButtons default button lastOne
    return button returned of theAnswer
end run
SCRIPT
}

if grep -q local.splat "$app/Contents/Info.plist" 2> /dev/null; then
    choice=$(ask "Splat is already installed. Update it with the version on this disk image, or uninstall it?" \
        Cancel Uninstall Update)
else
    choice=$(ask "Install Splat in the Applications folder of your home folder?

It starts now and every time you log in." Cancel Install)
fi

# Copies without the mark of a download, which the installed program would otherwise inherit.
# macOS has already asked about this app before it let it start.
work=$(mktemp -d) || exit 1
trap 'rm -rf "$work"' EXIT
gunzip -c < "$here/splat.gz" > "$work/splat" || exit 1
for f in install.sh uninstall.sh; do cat "$here/$f" > "$work/$f" || exit 1; done
chmod 755 "$work"/*
mkdir "$work/icons" "$work/licences" || exit 1
for f in LICENSE icons/* licences/*; do cat "$f" > "$work/$f" || exit 1; done

case "$choice" in
Install | Update)
    words=() key=Cmd+Shift+X
    # The file holds: the program, stay, [--no-tray], [--hotkey KEY].
    i=2
    while word=$(/usr/libexec/PlistBuddy -c "Print :ProgramArguments:$i" "$agent" 2> /dev/null); do
        case "$word" in
        --no-tray) words+=("$word") ;;
        --hotkey) ;;
        *) words+=("$word") key=$word ;;
        esac
        i=$((i + 1))
    done
    if said=$("$work/install.sh" ${words[@]+"${words[@]}"} 2>&1); then
        ask "Splat is running. Press $key to take a screenshot.

The first time, macOS asks for Screen Recording. Switch on Splat in System Settings, then press the keys again." OK
    else
        ask "Splat was not installed.

${said#install.sh: }" OK
        exit 1
    fi
    ;;
Uninstall)
    ask "$("$work/uninstall.sh" 2>&1 | tail -1)" OK
    ;;
esac > /dev/null
