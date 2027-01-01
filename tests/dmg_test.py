"""The disk image for macOS, read back. Usage: dmg_test.py DMG.

Checks what lets the Finder find the picture of the window: its record in .DS_Store names the files
by number, and the disk by name and date. It says nothing about how macOS draws the window.
"""
import pathlib
import struct
import sys
import zlib

tools = pathlib.Path(__file__).resolve().parent.parent / "tools/mac"
image = open(sys.argv[1], "rb").read()
assert image[1024:1028] == b"H+\0\4", "the volume lies uncompressed at the start"
size = struct.unpack_from(">I", image, 1024 + 40)[0]
made = struct.unpack_from(">I", image, 1024 + 16)[0]
first, length = struct.unpack_from(">2I", image, 1024 + 112 + 160 + 16)
node_size = struct.unpack_from(">H", image, first * size + 32)[0]
found = {}
for node in range(first * size, (first + length) * size, node_size):
    if image[node + 8] != 0xFF:
        continue
    for i in range(struct.unpack_from(">H", image, node + 10)[0]):
        key = node + struct.unpack_from(">H", image, node + node_size - 2 * (i + 1))[0]
        parent, letters = struct.unpack_from(">IH", image, key + 2)
        name = image[key + 8:key + 8 + 2 * letters].decode("utf-16-be")
        record = key + 2 + struct.unpack_from(">H", image, key)[0]
        if image[record:record + 2] in (b"\0\1", b"\0\2"):
            number = struct.unpack_from(">I", image, record + 8)[0]
            at = struct.unpack_from(">I", image, record + 88 + 16)[0] * size
            long = struct.unpack_from(">Q", image, record + 88)[0]
            found[parent, name] = (number, record, image[at:at + long])
top = found[1, "Splat"]
assert top[0] == 2 and struct.unpack_from(">H", image, top[1] + 56)[0] == 0x0400, "no own icon"
assert found[2, ".VolumeIcon.icns"][2] == (tools / "icons/Splat.icns").read_bytes()
folder = found[2, ".background"][0]
file, = (tools / "dmg").glob("window-*.tiff")
picture, _, data = found[folder, file.name]
assert data == file.read_bytes() and zlib.crc32(data) == int(file.name[7:15], 16)
store = found[2, ".DS_Store"][2]
assert store == (tools / "dmg/DS_Store").read_bytes()
at = store.index(b"\5Splat", store.index(b"backgroundImageAlias")) - 10
# An alias: kind, name and date of the disk, its type, folder, name and number of the file.
_, disk, date, _, _, parent, name, number = struct.unpack_from(
    ">H28pI2sHI64pI", store, at + 8)
print("record:", disk, date, parent, name, number, "- disk:", made, folder, picture)
assert (disk, name) == (b"Splat", file.name.encode()) and (parent, number) == (folder, picture)
assert date == made == struct.unpack_from(">I", image, top[1] + 12)[0], "the date of the disk"
assert made != 2082844800, "1970, as in every build before: an older disk would be mixed up with it"
seen = [name for parent, name in found if parent == 2 and name[0] != "."]
assert sorted(seen) == ["Applications", "Splat.app"], seen
assert all(name.encode("utf-16-be") in store for name in seen), seen
inside = {name for _, name in found}
assert {"LICENSE"} | {f.name for f in (tools.parent.parent / "licences").iterdir()} <= inside
print("ok")
