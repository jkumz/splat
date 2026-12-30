#!/bin/bash
# uninstall.sh: takes away what install.sh made. Saved pictures stay.
set -u
launchctl bootout "gui/$(id -u)/splat.hotkey" 2> /dev/null
rm -f "$HOME/Library/LaunchAgents/splat.hotkey.plist"
app="$HOME/Applications/Splat.app"
if grep -q local.splat "$app/Contents/Info.plist" 2> /dev/null; then rm -rf "$app"; fi
tccutil reset ScreenCapture local.splat
echo "Splat is gone. Saved pictures stay where they are."
