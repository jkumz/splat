"""Moves the pointer: warp.py X Y. Uses the X11 wire format directly, without a cookie."""
import os, socket, struct, sys
s = socket.socket(socket.AF_UNIX)
s.connect("/tmp/.X11-unix/X" + os.environ["DISPLAY"].lstrip(":").split(".")[0])
s.sendall(struct.pack("<BxHHHHxx", 108, 11, 0, 0, 0))
f = s.makefile("rb")
ok, _, _, n = struct.unpack("<BBHxxH", f.read(8)[:8])
d = f.read(n * 4)
assert ok == 1
vendor, = struct.unpack_from("<H", d, 16)
root, = struct.unpack_from("<I", d, 32 + (vendor + 3) // 4 * 4 + d[21] * 8)
s.sendall(struct.pack("<BxHIIhhHHhh", 41, 6, 0, root, 0, 0, 0, 0, int(sys.argv[1]), int(sys.argv[2])))
s.sendall(struct.pack("<BxHI", 38, 2, root))
f.read(32)
