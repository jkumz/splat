#!/bin/bash
# uninstall.sh: takes away what install.sh made. Saved pictures stay.
set -u
launchctl bootout "gui/$(id -u)/shot.hotkey" 2> /dev/null
rm -f "$HOME/Library/LaunchAgents/shot.hotkey.plist"
app="$HOME/Applications/Shot.app"
if grep -q local.shot "$app/Contents/Info.plist" 2> /dev/null; then rm -rf "$app"; fi
tccutil reset ScreenCapture local.shot
echo "Shot is gone. Saved pictures stay where they are."
