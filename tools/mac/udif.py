"""udif.py VOLUME OUT: packs a volume as a disk image that macOS mounts read-only.

A bare volume named .dmg mounts, too, but writable: opening it changes the downloaded file, and its
checksum is wrong from then on. The volume lies in the image as it is, followed by a list of its
pieces and by the trailer "koly", which marks Apple's format. All numbers are big-endian.
"""
import plistlib
import struct
import sys
import zlib

SECTOR, PIECE = 512, 512
RAW, END, CRC32, WHOLE_DISK = 1, 0xFFFFFFFF, 2, 0xFFFFFFFE
VARIANT = 2  # as Apple's own images have it. With 1 macOS does not open the image.
data = open(sys.argv[1], "rb").read()
sectors = len(data) // SECTOR
assert sectors * SECTOR == len(data)


def checksum(of):
    return struct.pack(">3I124x", CRC32, 32, zlib.crc32(of))


runs = [struct.pack(">2I4Q", RAW, 0, at, min(PIECE, sectors - at), at * SECTOR,
                    min(PIECE, sectors - at) * SECTOR) for at in range(0, sectors, PIECE)]
runs.append(struct.pack(">2I4Q", END, 0, sectors, 0, len(data), 0))
table = struct.pack(">4sI3Q2I24x", b"mish", 1, 0, sectors, 0, PIECE + 8, WHOLE_DISK)
table += checksum(data) + struct.pack(">I", len(runs)) + b"".join(runs)
entry = {"Attributes": "0x0050", "CFName": "whole disk (Apple_HFS : 0)", "Data": table,
         "ID": "0", "Name": "whole disk (Apple_HFS : 0)"}
listing = plistlib.dumps({"resource-fork": {"blkx": [entry]}})
trailer = struct.pack(">4s3I5Q2I16x", b"koly", 4, 512, 1, 0, 0, len(data), 0, 0, 1, 1)
trailer += checksum(data) + struct.pack(">2Q120x", len(data), len(listing))
trailer += checksum(struct.pack(">I", zlib.crc32(data))) + struct.pack(">IQ12x", VARIANT, sectors)
assert len(trailer) == 512
open(sys.argv[2], "wb").write(data + listing + trailer)
