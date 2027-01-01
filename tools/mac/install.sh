#!/bin/bash
# install.sh [--no-tray] [KEY]: makes ~/Applications/Splat.app, starts it now and at every
# login.
#
# KEY is the hotkey. Without it the settings file counts, and without that Cmd+Shift+X. With
# --no-tray there is no icon in the menu bar, which saves memory. Run it again for a new build.
# uninstall.sh takes everything away again. Nothing here needs an administrator.
set -u
cd "$(dirname "$0")" || exit 1
app="$HOME/Applications/Splat.app"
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

rm -rf "$app.new"
mkdir -p "$app.new/Contents/MacOS" "$app.new/Contents/Resources/licences" || fail "cannot write to ~/Applications"
cp splat "$app.new/Contents/MacOS/splat" || fail "cannot copy the program"
# Homebrew and Nix keep it read-only, and codesign has to write to it.
chmod 755 "$app.new/Contents/MacOS/splat"
for f in icons/*; do cat "$f" > "$app.new/Contents/Resources/${f##*/}" || fail "cannot copy the icons"; done
for f in LICENSE licences/*; do cat "$f" > "$app.new/Contents/Resources/$f" || fail "cannot copy the licences"; done
cat Info.plist > "$app.new/Contents/Info.plist" || fail "cannot copy Info.plist"
for f in open.sh uninstall.sh; do
    cat "$f" > "$app.new/Contents/Resources/$f" && chmod 755 "$app.new/Contents/Resources/$f" ||
        fail "cannot copy $f"
done
codesign --force --sign - --identifier local.splat "$app.new" || fail "codesign failed"
rm -rf "$app"
mv "$app.new" "$app" || fail "cannot put Splat.app in its place"
# Without this the Finder may go on showing the icon of the app that was here before.
touch "$app"

# The rest is the same for an app that came from the disk image.
exec /bin/bash "$app/Contents/Resources/open.sh" --start "$@"
