#!/bin/bash
# install.sh [--no-tray] [KEY]: makes ~/Applications/Splat.app, starts it now and at every
# login.
#
# KEY is the hotkey. Without it the settings file counts, and without that Cmd+Shift+X. With
# --no-tray there is no icon in the menu bar, which saves memory. Run it again for a new build.
# uninstall.sh takes everything away again. Nothing here needs an administrator.
set -u
cd "$(dirname "$0")" || exit 1
words=()
if [ "${1:-}" = --no-tray ]; then words+=(--no-tray); shift; fi
if [ -n "${1:-}" ]; then words+=(--hotkey "$1"); fi
app="$HOME/Applications/Splat.app"
name=splat.hotkey
agent="$HOME/Library/LaunchAgents/$name.plist"
me="gui/$(id -u)"
fail() { echo "install.sh: $1" >&2; exit 1; }

if pgrep -xi flameshot > /dev/null; then
    fail "Flameshot is running and may hold the hotkey. Quit it, then run this again."
fi
if [ -e "$app" ] && ! grep -q local.splat "$app/Contents/Info.plist" 2> /dev/null; then
    fail "$app belongs to something else"
fi
# Before 0.1.0 the program was Shot.app. Both would want the same hotkey.
for before in Shot; do
    id=$(echo "$before" | tr '[:upper:]' '[:lower:]')
    grep -q "local.$id<" "$HOME/Applications/$before.app/Contents/Info.plist" 2> /dev/null || continue
    launchctl bootout "$me/$id.hotkey" 2> /dev/null
    rm -rf "$HOME/Applications/$before.app"
    rm -f "$HOME/Library/LaunchAgents/$id.hotkey.plist" "$HOME/Library/Logs/$before.log"
    tccutil reset ScreenCapture "local.$id"
    echo "Removed the old $before.app."
done
# The one from last time, and one that was started from a terminal.
launchctl bootout "$me/$name" 2> /dev/null
pkill -U "$(id -u)" -f '^[^ ]*/(splat|shot)( stay)?( --no-tray)?( --hotkey [^ ]*)?$'
sleep 1

old=$(shasum "$app/Contents/MacOS/splat" 2> /dev/null | cut -d' ' -f1)
rm -rf "$app.new"
mkdir -p "$app.new/Contents/MacOS" "$app.new/Contents/Resources/licences" || fail "cannot write to ~/Applications"
cp splat "$app.new/Contents/MacOS/splat" || fail "cannot copy the program"
# Homebrew and Nix keep it read-only, and codesign has to write to it.
chmod 755 "$app.new/Contents/MacOS/splat"
for f in icons/*; do cat "$f" > "$app.new/Contents/Resources/${f##*/}" || fail "cannot copy the icons"; done
for f in LICENSE licences/*; do cat "$f" > "$app.new/Contents/Resources/$f" || fail "cannot copy the licences"; done
cat > "$app.new/Contents/Info.plist" << 'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0">
<dict>
  <key>CFBundleIdentifier</key>
  <string>local.splat</string>
  <key>CFBundleName</key>
  <string>Splat</string>
  <key>CFBundleIconFile</key>
  <string>Splat</string>
  <key>CFBundleExecutable</key>
  <string>splat</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleInfoDictionaryVersion</key>
  <string>6.0</string>
  <key>CFBundleShortVersionString</key>
  <string>0.1.0</string>
  <key>CFBundleVersion</key>
  <string>1</string>
  <key>LSMinimumSystemVersion</key>
  <string>15.0</string>
  <key>LSUIElement</key>
  <true/>
</dict>
</plist>
PLIST
codesign --force --sign - --identifier local.splat "$app.new" || fail "codesign failed"
rm -rf "$app"
mv "$app.new" "$app" || fail "cannot put Splat.app in its place"
# Without this the Finder may go on showing the icon of the app that was here before.
touch "$app"

# macOS knows the program by its content. After a change the old permission looks switched on in
# the settings but does not count, so it is taken away and asked for anew.
new=$(shasum "$app/Contents/MacOS/splat" | cut -d' ' -f1)
if [ -n "$old" ] && [ "$old" != "$new" ]; then tccutil reset ScreenCapture local.splat; fi

"$app/Contents/MacOS/splat" login ${words[@]+"${words[@]}"} || fail "this hotkey does not work"
# It fails while the old one is still ending.
launchctl bootstrap "$me" "$agent" 2> /dev/null || { sleep 2; launchctl bootstrap "$me" "$agent"; } ||
    fail "macOS did not start it"
sleep 2
pid=$(launchctl print "$me/$name" 2> /dev/null | sed -n 's/^[[:space:]]*pid = //p')
if [ -z "$pid" ]; then
    echo "install.sh: Splat ended at once. It says:" >&2
    "$app/Contents/MacOS/splat" stay ${words[@]+"${words[@]}"} & sleep 2; kill $! 2> /dev/null
    echo "Programs that may have the hotkey:" >&2
    pgrep -lif 'splat|cleanshot|raycast' >&2
    exit 1
fi
echo
echo "Splat runs and waits for ${1:-Cmd+Shift+X, or the key in the settings}."
echo "At the first press macOS asks for Screen Recording: switch on Splat in System Settings, then"
echo "press the hotkey again. macOS may offer to quit and reopen Splat, which is fine."
