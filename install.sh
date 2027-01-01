#!/bin/bash
# Installs the latest release of Splat:
#
#   curl -fsSL https://raw.githubusercontent.com/jkumz/splat/main/install.sh | bash
#
# macOS: makes ~/Applications/Splat.app and starts it now and at every login. Options go to
# tools/mac/install.sh: `| bash -s -- --no-tray Ctrl+Alt+S`.
# Linux: puts the program into ~/.local/bin (or $BIN), adds it to the menu of programs, and starts
# nothing.
# `| bash -s -- --uninstall` takes it away again. Nothing here needs an administrator.
set -euo pipefail

# Everything is in a function, so a download that breaks off runs nothing.
main() {
    local from="${SPLAT_URL:-https://github.com/jkumz/splat/releases/latest/download}"
    local bin="${BIN:-$HOME/.local/bin}" name
    local share="${XDG_DATA_HOME:-$HOME/.local/share}"
    local entry="$share/applications/splat.desktop"
    local icon="$share/icons/hicolor/scalable/apps/splat.svg"
    case "$(uname -s) $(uname -m)" in
        "Darwin arm64") name=splat-macos-arm64 ;;
        "Linux x86_64") name=splat-linux-x86_64 ;;
        *) fail "there is no build for $(uname -s) on $(uname -m)" ;;
    esac
    if [ "$name" = splat-macos-arm64 ] && [ "$(sw_vers -productVersion | cut -d. -f1)" -lt 15 ]
    then
        fail "macOS 15 or later is needed"
    fi
    if [ "$name" = splat-linux-x86_64 ] && [ "${1:-}" = --uninstall ]; then
        rm -f "$bin/splat" "$entry" "$icon"
        echo "Removed $bin/splat. Saved pictures stay where they are."
        return
    fi

    work=$(mktemp -d)
    trap 'rm -rf "$work"' EXIT
    echo "Downloading $name"
    curl -fsSL -o "$work/$name.tar.gz" "$from/$name.tar.gz" || fail "the download failed"
    curl -fsSL -o "$work/SHA256SUMS" "$from/SHA256SUMS" || fail "the download failed"
    cd "$work"
    grep " $name.tar.gz\$" SHA256SUMS > sum || fail "SHA256SUMS does not name $name.tar.gz"
    if command -v sha256sum > /dev/null; then sha256sum -c sum > /dev/null
    else shasum -a 256 -c sum > /dev/null
    fi || fail "the checksum does not match"
    tar -xzf "$name.tar.gz"

    if [ "$name" = splat-macos-arm64 ]; then
        if [ "${1:-}" = --uninstall ]; then "./$name/uninstall.sh"
        else "./$name/install.sh" "$@"
        fi
        return
    fi
    [ $# = 0 ] || fail "on Linux the only option is --uninstall"
    "./$name/splat" --help > /dev/null 2>&1 || fail "the program does not run here. It needs glibc 2.34 or later"
    mkdir -p "$bin"
    # A new file, because a running program cannot be overwritten.
    cp "$name/splat" "$bin/splat.new"
    mv -f "$bin/splat.new" "$bin/splat"
    # The menu may not look in $bin, so the entry names the whole path.
    mkdir -p "${entry%/*}" "${icon%/*}"
    while IFS= read -r line; do
        case "$line" in "Exec=splat "*) line="Exec=\"$bin/splat\" ${line#Exec=splat }" ;; esac
        printf '%s\n' "$line"
    done < "$name/splat.desktop" > "$entry"
    cp "$name/splat.svg" "$icon"
    echo "Installed $bin/splat. Start it with your desktop, or run: splat gui"
    case ":$PATH:" in *":$bin:"*) ;; *) echo "$bin is not in your PATH." ;; esac
}

fail() { echo "install.sh: $1" >&2; exit 1; }

main "$@"
