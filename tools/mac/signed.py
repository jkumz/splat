"""signed.py FILE: checks the signature inside a Mach-O file page by page, and says what it links.

macOS kills a program whose pages do not match, without a word. So this is checked before copying.
"""
import hashlib
import struct
import sys

SIGNATURE, DYLIB, WEAK = 0x1D, 0xC, 0x80000018
data = open(sys.argv[1], "rb").read()
magic, cpu, _, _, count = struct.unpack_from("<5I", data)
assert (magic, cpu) == (0xFEEDFACF, 0x0100000C), "not a 64-bit ARM Mach-O"
at, place, libraries = 32, None, []
for _ in range(count):
    command, size = struct.unpack_from("<2I", data, at)
    if command == SIGNATURE:
        place = struct.unpack_from("<2I", data, at + 8)
    if command in (DYLIB, WEAK):
        name = at + struct.unpack_from("<I", data, at + 8)[0]
        libraries.append(data[name:data.index(b"\0", name)].decode())
    at += size
assert place, "no signature"
start = place[0]
_, _, blobs = struct.unpack_from(">3I", data, start)
pages = bad = 0
for i in range(blobs):
    blob = start + struct.unpack_from(">2I", data, start + 12 + 8 * i)[1]
    if struct.unpack_from(">I", data, blob)[0] != 0xFADE0C02:
        continue
    hashes, _, _, codes, limit = struct.unpack_from(">5I", data, blob + 16)
    width, _, _, shift = struct.unpack_from("4B", data, blob + 36)
    page = 1 << shift
    for n in range(codes):
        real = hashlib.sha256(data[n * page:min((n + 1) * page, limit)]).digest()[:width]
        bad += real != data[blob + hashes + n * width:blob + hashes + (n + 1) * width]
    pages += codes
assert pages and not bad, "%d of %d pages do not match the signature" % (bad, pages)
print("%d bytes, %d pages match the signature, links %s"
      % (len(data), pages, " ".join(l.split("/")[-1] for l in libraries)))
