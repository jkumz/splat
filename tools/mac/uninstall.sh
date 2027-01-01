#!/bin/bash
# uninstall.sh: takes Splat away, whether install.sh made it or it was dragged from the disk image.
# Saved pictures stay. It also lies in the app, in Contents/Resources.
set -u
launchctl bootout "gui/$(id -u)/splat.hotkey" 2> /dev/null
rm -f "$HOME/Library/LaunchAgents/splat.hotkey.plist"
# Before the app goes, because macOS looks it up by this name.
tccutil reset ScreenCapture local.splat
left=""
for app in /Applications/Splat.app "$HOME/Applications/Splat.app"; do
    if grep -q 'local\.splat<' "$app/Contents/Info.plist" 2> /dev/null; then
        rm -rf "$app" || left=" Move $app to the Trash yourself."
    fi
done
echo "Splat is gone. Saved pictures stay where they are.$left"
