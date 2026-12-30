#!/bin/bash
# gui.sh: the selector on a real screen. Needs somebody at mouse and keyboard.
#
# It covers the display under the pointer. Escape or Ctrl+Q leaves it, and this script ends it after
# 60 seconds whatever happens. The second part replaces what is on the clipboard.
set -u
cd "$(dirname "$0")" || exit 1
mkdir -p pictures
export SPLAT_STATS=1
# Runs one selector, asks the kernel for its memory after 4 seconds, and ends it after 60.
session() {
    ./splat gui "$@" 2>&1 & pid=$!
    ( sleep 4; ./mac_check of "$pid" 2>&1 ) & look=$!
    ( sleep 60; kill "$pid" 2>/dev/null && echo "ended after 60 seconds" ) & guard=$!
    wait "$pid"; echo "exit status $?"
    kill "$guard" 2>/dev/null
    wait "$look" 2>/dev/null
}
{
    echo "1. Drag a selection. Press P and scribble, press D and drag a line, then Enter."
    read -r -p "   Press Return to start " _ < /dev/tty
    session -g -p pictures
    echo "2. Drag a selection, then press Cmd+C."
    read -r -p "   Press Return to start " _ < /dev/tty
    session
    osascript -e 'clipboard info'
} 2>&1 | tee gui.txt
echo "Done. Did the pointer change its shape over the selection's edges? Did anything flicker?"
