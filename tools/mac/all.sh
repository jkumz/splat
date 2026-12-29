#!/bin/bash
# all.sh: everything that waits for a Mac, one after another, about four minutes.
set -u
trap 'exit 130' INT
cd "$(dirname "$0")" || exit 1
./text.sh
./pin.sh
./stay.sh
echo "All done. Paste everything above."
