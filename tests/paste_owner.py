"""Owns the clipboard with a text, in ways that programs do. Usage: paste_owner.py MODE FILE.
Modes: qt; pieces, in odd sizes and starting with nothing special; latin, without UTF-8; refuse;
silent; endless. Prints "ready" when it owns the clipboard."""
import struct, sys, os
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
mode, data = sys.argv[1], open(sys.argv[2], "rb").read()

if mode == "qt":
    from PyQt5.QtWidgets import QApplication
    app = QApplication([])
    app.clipboard().setText(data.decode())
    app.processEvents()
    print("ready", flush=True)
    sys.exit(app.exec())

from xclient import Client
c = Client()
window = c.new_id()
c.send(1, 0, struct.pack("<IIhhHHHHIII", window, c.root, 0, 0, 1, 1, 0, 2, 0, 0x800, 0x400000))

def atom(name):
    r = c.call(16, 0, struct.pack("<Hxx", len(name)) + name.encode())
    return struct.unpack_from("<I", r, 8)[0]

def event():
    head = c.stream.read(32)
    if len(head) < 32:
        sys.exit()
    if head[0] == 1:
        c.stream.read(struct.unpack_from("<I", head, 4)[0] * 4)
    return head

def write(to, name, kind, body, bits=8):
    c.send(18, 0, struct.pack("<IIIBxxxI", to, name, kind, bits, len(body) * 8 // bits) + body)

def deleted(to, name):
    while True:
        e = event()
        if e[0] & 127 == 28 and struct.unpack_from("<II", e, 4) == (to, name) and e[16] == 1:
            return

utf8, incr, string = atom("UTF8_STRING"), atom("INCR"), 31
c.send(22, 0, struct.pack("<III", window, atom("CLIPBOARD"), 0))
c.sync()
print("ready", flush=True)
while True:
    e = event()
    if e[0] & 127 != 30:
        continue
    time, _, to, selection, target, name = struct.unpack_from("<IIIIII", e, 4)
    if mode == "silent":
        continue
    good = target == (string if mode == "latin" else utf8) and mode != "refuse"
    if good and mode == "latin":
        write(to, name, string, data)
    elif good:
        c.send(2, 0, struct.pack("<III", to, 0x800, 0x400000))
        write(to, name, incr, struct.pack("<I", len(data)), 32)
    c.send(25, 0, struct.pack("<II", to, 0) + struct.pack(
        "<BBHIIIII", 31, 0, 0, time, to, selection, target, name if good else 0) + bytes(8))
    if not good or mode == "latin":
        continue
    at, sizes = 0, [1, 2, 3, 5, 700, 1, 4000]
    while at < len(data) or mode == "endless":
        deleted(to, name)
        size = sizes[0]
        sizes = sizes[1:] + sizes[:1]
        write(to, name, utf8, data[at:at + size] or b"more")
        at += size
    deleted(to, name)
    write(to, name, utf8, b"")
