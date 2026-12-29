#!/bin/bash
# build.sh PROGRAM OUT: builds a program for macOS on Linux. No Apple SDK is used.
# The first link reports the missing symbols; symbols.py lists them, if Apple has them; the next
# link then succeeds. WORK keeps the lists and Apple's own ones between runs.
set -u
here=$(cd "$(dirname "$0")" && pwd)
export WORK="${WORK:-/tmp/shot-mac}" BLOOD_CC="$here/clang"
export SDK="$WORK/sdk"
mkdir -p "$SDK" "$WORK/apple"
rm -f "$SDK/names.txt"
python3 "$here/symbols.py" "$SDK" "$WORK/apple" < /dev/null || exit 1
cd "$here/../.." || exit 1
for _ in 1 2 3; do
    if blood build "$1.main" --target macos-arm64 -o "$2" > "$WORK/log" 2>&1; then
        python3 "$here/signed.py" "$2" && exit 0
        exit 1
    fi
    grep -q 'undefined symbol\|library not found\|framework not found' "$WORK/log" || break
    python3 "$here/symbols.py" "$SDK" "$WORK/apple" < "$WORK/log" || exit 1
done
grep -v 'directory not found' "$WORK/log" | cut -c1-300 | head -"${LINES_MAX:-40}"
exit 1
