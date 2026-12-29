#!/bin/bash
# all.sh: everything that waits for a Mac, one after another, about three minutes.
set -u
cd "$(dirname "$0")" || exit 1
./gui.sh
./stay.sh
echo "All done. Paste everything above, or say that it is finished."
