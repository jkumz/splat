#!/bin/bash
# open.sh: what Splat.app does when somebody opens it. It lies in the app.
#
# From an Applications folder it starts Splat now and at every login, and shows how to let it see the
# screen. Later it only makes sure that Splat runs and may do so. From anywhere else, such as the disk image, it offers
# to put the app there first, because a login entry must not point to a disk that goes away.
#
# open.sh --start [--no-tray] [KEY]: the same start without questions, for install.sh.
set -u
here=$(cd "$(dirname "$0")" && pwd -P)
app=${here%/Contents/Resources}
name=splat.hotkey
agent="$HOME/Library/LaunchAgents/$name.plist"
me="gui/$(id -u)"
log="$HOME/Library/Logs/Splat.log"
note=""
key="Cmd+Shift+X, or the keys in your settings,"
words=()
places=(/Applications "$HOME/Applications")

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

stop() {
    if [ "$asks" = yes ]; then ask "Splat could not start.

$1" OK > /dev/null; else echo "splat: $1" >&2; fi
    exit 1
}

is_splat() { grep -q 'local\.splat<' "$1/Contents/Info.plist" 2> /dev/null; }

entry() { /usr/libexec/PlistBuddy -c "Print :$1" "$agent" 2> /dev/null; }

sum_of() { shasum "$1/Contents/MacOS/splat" 2> /dev/null | cut -d' ' -f1; }

# Runs the program in $app with the word $1, and prints what it says. macOS starts it, because the
# permission is the app's own; started from here it would be asked as a part of the terminal.
by_macos() {
    local said
    said=$(mktemp) || return
    open -n -W --stdout "$said" "$app" --args "$1" 2> /dev/null
    cat "$said"
    rm -f "$said"
}

pid_of() { launchctl print "$me/$name" 2> /dev/null | sed -n 's/^[[:space:]]*pid = //p'; }

# Why the waiting program cannot work, if it has said so since this script began. Captures write to
# the same file, so only its own sentences count (apps/shot_mac/holder.blood).
log_size=$(wc -c 2> /dev/null < "$log" || echo 0)
complaint() {
    tail -c "+$((log_size + 1))" "$log" 2> /dev/null |
        sed -n -E 's/^splat: (.*(has this hotkey|refused the hotkey|this macOS lacks).*)/\1/p' | tail -1
}

# Goes on once the waiting program has run for a second without a complaint. Else ends with the
# reason.
check_running() {
    local pid
    for _ in 1 2 3 4 5 6 7 8 9 10; do
        pid=$(pid_of)
        sleep 1
        if [ -n "$(complaint)" ]; then
            stop "It said: $(complaint)
Programs that may have the hotkey: $(pgrep -li 'splat|cleanshot|raycast' | tr '\n' ' ')"
        fi
        if [ -n "$pid" ] && [ "$pid" = "$(pid_of)" ]; then return; fi
    done
    stop "macOS does not keep it running. Open Splat again."
}

# Shows the way to the permission if it is missing. When it is switched on, System Settings asks
# whether to quit Splat and open it again, and quits the waiting program. macOS then starts it anew,
# so this waits for that, but not for long: the answer may be Later.
get_permission() {
    local pid
    if [ -n "$(by_macos allowed)" ]; then return; fi
    pid=$(pid_of)
    by_macos permission > /dev/null
    # Asked anew, because macOS may have ended the one before when the user switched Splat on.
    if [ -z "$(by_macos allowed)" ]; then
        note="It cannot see the screen yet. At the first press macOS asks for Screen Recording.${note:+

$note}"
        return
    fi
    for _ in 1 2 3 4 5; do
        if [ "$(pid_of)" != "$pid" ]; then return; fi
        sleep 1
    done
}

# The login entry holds: the program, stay, [--no-tray], [--hotkey KEY].
read_options() {
    local i=2 word
    while word=$(entry "ProgramArguments:$i"); do
        words+=("$word")
        case "$word" in --*) ;; *) key=$word ;; esac
        i=$((i + 1))
    done
}

# Puts this app into an Applications folder: where Splat is already, else the one for all users.
put() {
    local folder="" place
    for place in "${places[@]}"; do
        if [ -z "$folder" ] && is_splat "$place/Splat.app" && [ -w "$place" ]; then folder=$place; fi
    done
    if [ -z "$folder" ]; then
        folder=${places[0]}
        # Only an administrator may write there.
        if [ ! -w "$folder" ]; then folder=${places[1]}; mkdir -p "$folder"; fi
    fi
    local to="$folder/Splat.app"
    if [ -e "$to" ] && ! is_splat "$to"; then stop "$to belongs to something else."; fi
    rm -rf "$to.new"
    cp -R "$app" "$to.new" || stop "Cannot write to $folder."
    # The mark of a download. macOS has already asked about it before it let this app start.
    xattr -dr com.apple.quarantine "$to.new" 2> /dev/null
    rm -rf "$to" && mv "$to.new" "$to" ||
        { rm -rf "$to.new"; stop "Cannot replace $to. Drag Splat there instead."; }
    touch "$to"
    app=$to
}

# Starts Splat from $app with $words, now and at every login.
start() {
    local program="$app/Contents/MacOS/splat" sum before other said
    if pgrep -xi flameshot > /dev/null; then
        stop "Flameshot is running and may hold the hotkey. Quit it, then try again."
    fi
    sum=$(sum_of "$app")
    before=$(entry EnvironmentVariables:SPLAT_BUILD)
    # The one from last time, and one that was started from a terminal.
    launchctl bootout "$me/$name" 2> /dev/null
    pkill -U "$(id -u)" -f '^[^ ]*/(splat|shot)( stay)?( --no-tray)?( --hotkey [^ ]*)?$'
    sleep 1
    # One copy is enough. A second one would be an old version that can be opened by mistake.
    for other in "${places[@]}"; do
        other="$other/Splat.app"
        if [ "$other" -ef "$app" ] || ! is_splat "$other"; then continue; fi
        if rm -rf "$other" 2> /dev/null; then echo "Removed the other copy, $other."
        else note="There is another copy, $other. Move it to the Trash."; echo "$note"; fi
    done
    # macOS knows the program by its content. After a change the old permission looks switched on
    # in the settings but does not count, so it is taken away and asked for anew.
    if [ "$before" != "$sum" ]; then tccutil reset ScreenCapture local.splat; fi

    said=$("$program" login ${words[@]+"${words[@]}"} 2>&1) || stop "${said#splat: }"
    echo "$said"
    /usr/libexec/PlistBuddy -c "Add :EnvironmentVariables:SPLAT_BUILD string $sum" "$agent"
    # It fails while the old one is still ending.
    launchctl bootstrap "$me" "$agent" 2> /dev/null ||
        { sleep 2; launchctl bootstrap "$me" "$agent"; } || stop "macOS did not start it."
    check_running
}

opened() {
    local choice installed="" place
    for place in "${places[@]}"; do
        case "$app" in "$(cd "$place" 2> /dev/null && pwd -P)"/?*) installed=here ;; esac
    done
    if [ "$installed" = here ]; then
        # macOS opens the app like this too, after a change of its permissions.
        if [ "$(entry ProgramArguments:0)" = "$app/Contents/MacOS/splat" ] &&
            [ "$(entry EnvironmentVariables:SPLAT_BUILD)" = "$(sum_of "$app")" ]; then
            launchctl kickstart "$me/$name" || launchctl bootstrap "$me" "$agent"
            check_running
            open -n "$app" --args permission
            return
        fi
    else
        for place in "${places[@]}"; do
            if is_splat "$place/Splat.app"; then installed=yes; fi
        done
        if [ -n "$installed" ]; then
            choice=$(ask "Splat is already in your Applications folder. Update it with this version, or uninstall it?" \
                Cancel Uninstall Update)
        else
            choice=$(ask "Splat works from your Applications folder. Put it there and start it?" \
                Cancel "Put It There")
        fi
        case "$choice" in
        Uninstall) ask "$(/bin/bash "$here/uninstall.sh" 2>&1 | tail -1)" OK; return ;;
        Update | "Put It There") put ;;
        *) return ;;
        esac
    fi
    read_options
    start
    get_permission
    check_running
    ask "Splat is running. Press $key to take a screenshot. It starts again whenever you log in.${note:+

$note}" OK
    # System Settings may have quit it while this was open. The user may have, too, from its menu.
    if launchctl print "$me/$name"; then check_running; fi
}

# In one piece, because the script may be replaced while it runs.
main() {
    if [ "${1:-}" != --start ]; then asks=yes; opened > /dev/null; exit; fi
    asks=no
    shift
    if [ "${1:-}" = --no-tray ]; then words+=(--no-tray); shift; fi
    if [ -n "${1:-}" ]; then words+=(--hotkey "$1"); fi
    start
    echo
    echo "Splat runs and waits for ${1:-Cmd+Shift+X, or the key in the settings}."
    echo "It needs Screen Recording. If that is not on yet, System Settings opens with a small window"
    echo "beside it: drag Splat into the list. macOS may offer to quit and reopen it, which is fine."
    open -n "$app" --args permission
    exit
}
main "$@"
