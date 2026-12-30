#!/bin/bash
# again.sh: the checks that need nobody, about five minutes. Install the build with install.sh.
cd "$(dirname "$0")" || exit 1
exec ./check.sh --only "${STEPS:-colours practice files panels panel settings unsaved pin_practice}"
