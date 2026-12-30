#!/bin/bash
# again.sh: the checks that need nobody, about four minutes. Install the build with install.sh.
cd "$(dirname "$0")" || exit 1
exec ./check.sh --only "${STEPS:-colours practice files panels pin_practice}"
