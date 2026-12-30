#!/bin/bash
# again.sh [--no-tray] [KEY]: only what the first run of check.sh found or could not show, and
# installs this build. About three minutes.
cd "$(dirname "$0")" || exit 1
exec ./check.sh --only "colours installed typing pins" ${1+"$@"}
