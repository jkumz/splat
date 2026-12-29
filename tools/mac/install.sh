#!/bin/bash
# install.sh [--no-tray] [KEY]: makes ~/Applications/Shot.app, starts it now and at every login.
#
# KEY is the hotkey. Without it the settings file counts, and without that Cmd+Shift+X. With
# --no-tray there is no icon in the menu bar, which saves memory. Run it again for a new build.
# uninstall.sh takes everything away again. Nothing here needs an administrator.
set -u
cd "$(dirname "$0")" || exit 1
words=()
if [ "${1:-}" = --no-tray ]; then words+=(--no-tray); shift; fi
if [ -n "${1:-}" ]; then words+=(--hotkey "$1"); fi
app="$HOME/Applications/Shot.app"
name=shot.hotkey
agent="$HOME/Library/LaunchAgents/$name.plist"
me="gui/$(id -u)"
fail() { echo "install.sh: $1" >&2; exit 1; }

if pgrep -xi flameshot > /dev/null; then
    fail "Flameshot is running and may hold the hotkey. Quit it, then run this again."
fi
if [ -e "$app" ] && ! grep -q local.shot "$app/Contents/Info.plist" 2> /dev/null; then
    fail "$app belongs to something else"
fi
# The one from last time, and one that was started from a terminal.
launchctl bootout "$me/$name" 2> /dev/null
pkill -U "$(id -u)" -f '^[^ ]*/shot( stay)?( --no-tray)?( --hotkey [^ ]*)?$'
sleep 1

old=$(shasum "$app/Contents/MacOS/shot" 2> /dev/null | cut -d' ' -f1)
rm -rf "$app.new"
mkdir -p "$app.new/Contents/MacOS" || fail "cannot write to ~/Applications"
cp shot "$app.new/Contents/MacOS/shot" || fail "cannot copy the program"
cat > "$app.new/Contents/Info.plist" << 'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0">
<dict>
  <key>CFBundleIdentifier</key>
  <string>local.shot</string>
  <key>CFBundleName</key>
  <string>Shot</string>
  <key>CFBundleExecutable</key>
  <string>shot</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleInfoDictionaryVersion</key>
  <string>6.0</string>
  <key>CFBundleShortVersionString</key>
  <string>0.1</string>
  <key>CFBundleVersion</key>
  <string>1</string>
  <key>LSMinimumSystemVersion</key>
  <string>15.0</string>
  <key>LSUIElement</key>
  <true/>
</dict>
</plist>
PLIST
codesign --force --sign - --identifier local.shot "$app.new" || fail "codesign failed"
rm -rf "$app"
mv "$app.new" "$app" || fail "cannot put Shot.app in its place"

# macOS knows the program by its content. After a change the old permission looks switched on in
# the settings but does not count, so it is taken away and asked for anew.
new=$(shasum "$app/Contents/MacOS/shot" | cut -d' ' -f1)
if [ -n "$old" ] && [ "$old" != "$new" ]; then tccutil reset ScreenCapture local.shot; fi

"$app/Contents/MacOS/shot" login ${words[@]+"${words[@]}"} || fail "this hotkey does not work"
# It fails while the old one is still ending.
launchctl bootstrap "$me" "$agent" 2> /dev/null || { sleep 2; launchctl bootstrap "$me" "$agent"; } ||
    fail "macOS did not start it"
sleep 2
pid=$(launchctl print "$me/$name" 2> /dev/null | sed -n 's/^[[:space:]]*pid = //p')
if [ -z "$pid" ]; then
    echo "install.sh: Shot ended at once. It says:" >&2
    "$app/Contents/MacOS/shot" stay ${words[@]+"${words[@]}"} & sleep 2; kill $! 2> /dev/null
    echo "Programs that may have the hotkey:" >&2
    pgrep -lif 'shot|cleanshot|raycast' >&2
    exit 1
fi
echo
echo "Shot runs and waits for ${1:-Cmd+Shift+X, or the key in the settings}."
echo "At the first press macOS asks for Screen Recording: switch on Shot in System Settings, then"
echo "press the hotkey again. macOS may offer to quit and reopen Shot, which is fine."
