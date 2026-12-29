#!/bin/bash
# all.sh: everything that waits for a Mac, one after another, about five minutes.
set -u
cd "$(dirname "$0")" || exit 1
./text.sh
./pin.sh
./stay.sh
echo "All done. Paste everything above, and send the newest file from ~/shot-mac/pictures."
