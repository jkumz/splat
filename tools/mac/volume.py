"""volume.py HYBRID OUT: takes the HFS+ volume out of an image that xorriso made with -hfsplus.

macOS mounts a plain ISO image without a word: no window opens. An HFS+ volume can name a folder
whose window the Finder opens. xorriso has no option that works for the top folder, and its list of
used blocks can be off by one. It cannot say that the disk has an icon of its own. It also gives every file the type "????", which codesign
--strict refuses. And each build needs a date of its own. All that is put right here; dmg.sh has fsck.hfsplus check it.
"""
import struct
import sys

import disk_date

HEADER, TOP_FOLDER = 1024, 2
OWN_ICON = 0x0400  # the Finder's flag for a folder; for the top one it means .VolumeIcon.icns
FORKS = 112  # in the header: bitmap, extents overflow, catalog, attributes and startup file
data = open(sys.argv[1], "rb").read()
start = next(i for i in range(0, len(data), 512)
             if data[i + HEADER:i + HEADER + 4] == b"H+\0\4")
size, blocks = struct.unpack_from(">2I", data, start + HEADER + 40)
volume = bytearray(data[start:start + size * blocks])
assert len(volume) == size * blocks, "the volume is cut off"
assert size >= 2048


def pieces(fork):
    """Where a file lies, as (first block, count). It has room for eight pieces."""
    return [struct.unpack_from(">2I", volume, fork + 16 + 8 * i) for i in range(8)]


# The first block holds the header, the last one its spare copy.
used = {0, blocks - 1}
for i in range(5):
    for first, count in pieces(HEADER + FORKS + 80 * i):
        used.update(range(first, first + count))

# The files are in the leaves of the catalog, which is a B-tree in one piece.
catalog = pieces(HEADER + FORKS + 160)
first, length = catalog[0]
assert catalog[1] == (0, 0), "the catalog is in pieces"
marked, made = 0, 0
node_size = struct.unpack_from(">H", volume, first * size + 32)[0]
for node in range(first * size, (first + length) * size, node_size):
    if volume[node + 8] != 0xFF:  # not a leaf
        continue
    for i in range(struct.unpack_from(">H", volume, node + 10)[0]):
        key = node + struct.unpack_from(">H", volume, node + node_size - 2 * (i + 1))[0]
        record = key + 2 + struct.unpack_from(">H", volume, key)[0]
        number = struct.unpack_from(">I", volume, record + 8)[0]
        if volume[record:record + 2] == b"\0\1" and number == TOP_FOLDER:
            struct.pack_into(">H", volume, record + 56, OWN_ICON)
            marked += 1
            top = record
        if volume[record:record + 2] == b"\0\2":  # a file
            kind = volume[record + 48:record + 56]
            assert kind in (b"????????", b"slnkrhap"), kind  # or a link, which stays one
            name = volume[key + 8:record].decode("utf-16-be")
            if name.startswith("window-"):
                made = disk_date.of(name)
            if kind == b"????????":
                volume[record + 48:record + 56] = bytes(8)
            for fork in (record + 88, record + 168):
                for begin, count in pieces(fork):
                    used.update(range(begin, begin + count))

assert marked == 1 and made
struct.pack_into(">I", volume, top + 12, made)
assert max(used) < blocks
bitmap = size * pieces(HEADER + FORKS)[0][0]
for block in range(blocks):
    bit = 0x80 >> block % 8
    if block in used:
        volume[bitmap + block // 8] |= bit
    else:
        volume[bitmap + block // 8] &= ~bit
for header in (HEADER, len(volume) - HEADER):
    assert volume[header:header + 4] == b"H+\0\4"
    struct.pack_into(">I", volume, header + 16, made)
    struct.pack_into(">I", volume, header + 48, blocks - len(used))
    struct.pack_into(">I", volume, header + 80 + 8, TOP_FOLDER)  # the window to open
open(sys.argv[2], "wb").write(volume)
