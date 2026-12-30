"""volume.py HYBRID OUT: takes the HFS+ volume out of an image that xorriso made with -hfsplus.

macOS mounts a plain ISO image without a word: no window opens. An HFS+ volume can name a folder
whose window the Finder opens. xorriso has no option that works for the top folder, and counts one
block as used that belongs to nothing. It also gives every file the type "????", which codesign
--strict refuses. All that is put right here; dmg.sh has fsck.hfsplus check it.
"""
import struct
import sys

HEADER, TOP_FOLDER, STRAY_BLOCK = 1024, 2, 10
data = open(sys.argv[1], "rb").read()
start = next(i for i in range(0, len(data), 512)
             if data[i + HEADER:i + HEADER + 4] == b"H+\0\4")
size, blocks, free = struct.unpack_from(">3I", data, start + HEADER + 40)
volume = bytearray(data[start:start + size * blocks])
assert len(volume) == size * blocks, "the volume is cut off"
assert free == 0, "xorriso counts differently now"
bitmap = size * struct.unpack_from(">I", volume, HEADER + 112 + 16)[0]
volume[bitmap + STRAY_BLOCK // 8] &= ~(0x80 >> STRAY_BLOCK % 8)
for header in (HEADER, len(volume) - HEADER):  # the second one is a spare copy
    assert volume[header:header + 4] == b"H+\0\4"
    struct.pack_into(">I", volume, header + 48, 1)  # free blocks
    struct.pack_into(">I", volume, header + 80 + 8, TOP_FOLDER)  # the window to open

# The files are in the leaves of the catalog, which is a B-tree in one piece.
catalog, pieces = HEADER + 112 + 160, struct.Struct(">2I")
first, length = pieces.unpack_from(volume, catalog + 16)
assert pieces.unpack_from(volume, catalog + 24) == (0, 0), "the catalog is in pieces"
node_size = struct.unpack_from(">H", volume, first * size + 32)[0]
for node in range(first * size, (first + length) * size, node_size):
    if volume[node + 8] != 0xFF:  # not a leaf
        continue
    for i in range(struct.unpack_from(">H", volume, node + 10)[0]):
        key = node + struct.unpack_from(">H", volume, node + node_size - 2 * (i + 1))[0]
        record = key + 2 + struct.unpack_from(">H", volume, key)[0]
        if volume[record:record + 2] == b"\0\2":  # a file
            assert volume[record + 48:record + 56] == b"????????"
            volume[record + 48:record + 56] = bytes(8)
open(sys.argv[2], "wb").write(volume)
