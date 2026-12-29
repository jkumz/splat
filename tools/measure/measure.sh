#!/bin/sh
# Measures what one pkg/ui window costs on this machine, next to a running Flameshot.
# Reads /proc only for its own test program and for processes named "flameshot".
# Writes nothing outside this folder. Needs X11 or XWayland, about 20 seconds.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
export LD_LIBRARY_PATH="$here${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
size=$(xrandr 2>/dev/null | sed -n 's/^.* connected \(primary \)\{0,1\}\([0-9]*\)x\([0-9]*\)+.*/\2 \3/p' | sort -n | tail -1)
[ -n "$size" ] || size="1920 1080"
row() { # pid label
    awk -v l="$2" '/^Private_Dirty:/{d=$2} /^Private_Clean:/{c=$2} /^Pss:/{p=$2}
        END{printf "%-26s private %7.1f MB   pss %7.1f MB\n", l, (d+c)/1000, p/1000}' "/proc/$1/smaps_rollup"
}
gpu_kb() { # driver-reported GPU memory, where the kernel exposes it
    cat /proc/"$1"/fdinfo/* 2>/dev/null | awk '/^drm-(resident|memory)-/{s+=$2} END{print s+0}'
}
echo "display $size, session ${XDG_SESSION_TYPE:-unknown}"
for p in $(pgrep -x flameshot || true); do row "$p" "flameshot running"; done
for run in 1 2 3; do
    log="$here/run-$run.log"
    # shellcheck disable=SC2086
    WAYLAND_DISPLAY='' "$here/win" $size img full 0 2>"$log" &
    pid=$!
    sleep 3
    kill -0 "$pid" 2>/dev/null || { echo "window failed:"; cat "$log"; exit 1; }
    row "$pid" "window open, run $run"
    echo "  driver-reported GPU memory $(( $(gpu_kb "$pid") / 1000 )) MB"
    kill "$pid"
    wait "$pid" 2>/dev/null || true
done
