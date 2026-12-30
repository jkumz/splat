#!/bin/bash
# again.sh: the checks that need nobody, about eight minutes. Install the build with install.sh.
cd "$(dirname "$0")" || exit 1
exec ./check.sh --only "${STEPS:-colours practice files crashes panels panel settings unsaved keys pin_practice}"
