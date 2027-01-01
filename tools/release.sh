#!/bin/bash
# release.sh MAC_PROGRAM MAC_SETUP LINUX_PROGRAM OUT: packs a release from the built programs.
# MAC_SETUP is `apps/setup_mac`, for the disk image; see tools/mac/dmg.sh for what that needs.
# Then it writes the new version and checksums into flake.nix and Formula/splat.rb.
# The version is the one in the VERSION file. Upload everything in OUT to the release `v<version>`.
set -euo pipefail
mac=$(realpath "$1") setup=$(realpath "$2") linux=$(realpath "$3")
mkdir -p "$4"
out=$(realpath "$4")
cd "$(dirname "$0")/.."
version=$(cat VERSION)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

pack() { # NAME PROGRAM [FILE...]
    mkdir "$work/$1"
    install -m 755 "$2" "$work/$1/splat"
    cp -R LICENSE licences "${@:3}" "$work/$1/"
    # The same input always gives the same bytes.
    tar --sort=name --owner=0 --group=0 --numeric-owner --mtime=@0 --mode=u+rw,go=rX \
        -C "$work" -cf - "$1" | gzip -9n > "$out/$1.tar.gz"
}
pack splat-macos-arm64 "$mac" tools/mac/install.sh tools/mac/uninstall.sh tools/mac/icons
pack splat-linux-x86_64 "$linux" tools/linux/splat.desktop art/splat.svg
tools/mac/dmg.sh "$mac" "$setup" "$out/splat-macos-arm64.dmg"
(cd "$out" && sha256sum splat-*.tar.gz splat-*.dmg > SHA256SUMS)

m=$(sha256sum "$out/splat-macos-arm64.tar.gz" | cut -d' ' -f1)
l=$(sha256sum "$out/splat-linux-x86_64.tar.gz" | cut -d' ' -f1)
sed -i -E "s/version = \"[^\"]*\"; # release/version = \"$version\"; # release/
s/\"[0-9a-f]{64}\"; # macos/\"$m\"; # macos/
s/\"[0-9a-f]{64}\"; # linux/\"$l\"; # linux/" flake.nix
sed -i -E "s|/download/v[^/]*/|/download/v$version/|; s/sha256 \"[0-9a-f]{64}\"/sha256 \"$m\"/" Formula/splat.rb
cat "$out/SHA256SUMS"
