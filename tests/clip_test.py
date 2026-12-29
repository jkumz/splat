"""The clipboard owner against a raw X11 client, xclip, Qt and GTK. Usage: clip_test.py SHOT
CRYPTO_PATH XCLIP. Needs DISPLAY and a Python with PyQt5 and GTK 3.

The pictures come from here, sealed by Python, so sizes and contents are free. They only start
like a PNG."""
import os, socket, struct, subprocess, sys, time
shot, crypto, xclip = sys.argv[1:4]
sys.path[:0] = [crypto, os.path.dirname(os.path.abspath(__file__))]
import sealed
from xclient import Client
PNG = b"\x89PNG\r\n\x1a\n"

class Reader(Client):
    """Asks for the clipboard like a program that pastes."""
    def __init__(self):
        self.events = []
        super().__init__()
        self.window = self.new_window()

    def new_window(self):
        w = self.new_id()
        self.send(1, 0, struct.pack("<IIhhHHHHIII", w, self.root, 0, 0, 1, 1, 0, 2, 0, 0x800,
                                    0x400000))
        self.sync()
        return w

    def reply(self):
        while True:
            r = self.take()
            if r[0] == 1:
                return r
            self.events.append(r)

    def take(self):
        head = self.stream.read(32)
        assert len(head) == 32, "the server closed the connection"
        more = struct.unpack_from("<I", head, 4)[0] * 4 if head[0] == 1 else 0
        return head + self.stream.read(more)

    def event(self, wait=5.0):
        self.socket.settimeout(wait)
        try:
            return self.events.pop(0) if self.events else self.take()
        except (socket.timeout, TimeoutError):
            self.stream = self.socket.makefile("rb")
            return None
        finally:
            self.socket.settimeout(None)

    def atom(self, name):
        r = self.call(16, 0, struct.pack("<Hxx", len(name)) + name.encode())
        return struct.unpack_from("<I", r, 8)[0]

    def convert(self, target, prop="ANSWER", window=None, when=0):
        prop = self.atom(prop) if prop else 0
        self.send(24, 0, struct.pack("<IIIII", window or self.window, self.atom("CLIPBOARD"),
                                     self.atom(target), prop, when))

    def notified(self, wait=5.0):
        """The property the owner names in its answer, 0 if refused."""
        while True:
            e = self.event(wait)
            assert e, "no answer to a request"
            if e[0] & 127 == 31:
                return struct.unpack_from("<I", e, 20)[0]

    def get(self, prop="ANSWER", window=None, take=True):
        prop = prop if isinstance(prop, int) else self.atom(prop)
        r = self.call(20, take, struct.pack("<IIIII", window or self.window, prop, 0, 0, 1 << 28))
        count, = struct.unpack_from("<I", r, 16)
        return struct.unpack_from("<I", r, 8)[0], r[32:32 + count * (r[1] // 8)]

    def set(self, prop, kind, bits, data, window=None):
        self.send(18, 0, struct.pack("<IIIBxxxI", window or self.window, self.atom(prop),
                                     self.atom(kind), bits, len(data) // (bits // 8)) + data)

    def written(self, prop="ANSWER", window=None, wait=5.0):
        """Waits for new contents. Gives false if none come."""
        prop, window = self.atom(prop), window or self.window
        end = time.time() + wait
        while time.time() < end:
            e = self.event(max(0.01, end - time.time()))
            if e and e[0] & 127 == 28 and e[16] == 0 \
                    and struct.unpack_from("<II", e, 4) == (window, prop):
                return True
        return False

    def ask(self, target, prop="ANSWER", when=0):
        """A whole answer as (type, bytes), or None if refused."""
        self.convert(target, prop, when=when)
        if not self.notified():
            return None
        self.sync()
        # Taking the announcement makes the first piece come, so forget old events before.
        self.events.clear()
        kind, data = self.get(prop)
        if kind != self.atom("INCR"):
            return kind, data
        return self.atom("image/png"), self.rest(prop)

    def begin(self, prop="ANSWER"):
        """Takes the announcement, which makes the owner send the first piece."""
        self.sync()
        self.events.clear()
        assert self.get(prop)[0] == self.atom("INCR"), "a piece came before its turn"

    def rest(self, prop="ANSWER"):
        """The pieces after an INCR, None if they stop before the end mark."""
        got = []
        while self.written(prop, wait=15.0):
            piece = self.get(prop)[1]
            if not piece:
                return b"".join(got)
            got.append(piece)
        return None

    def own(self):
        """Takes the clipboard away."""
        self.send(22, 0, struct.pack("<III", self.window, self.atom("CLIPBOARD"), 0))
        self.sync()

def picture(size):
    return (PNG + os.urandom(size))[:size]

def start(data):
    p, connection = sealed.holder(shot)
    assert sealed.offer(connection, data) == b"Y", "the picture was refused"
    connection.close()
    return p

def ends(p, wait=3.0):
    try:
        assert p.wait(wait) == 0, (p.returncode, p.stderr.read())
        return True
    except subprocess.TimeoutExpired:
        return False

def private(p):
    text = open(f"/proc/{p.pid}/smaps_rollup").read()
    return int(text.split("Private_Dirty:")[1].split()[0])

r = Reader()
png = r.atom("image/png")
print("sizes, raw client and xclip")
for size in (8, 65535, 65536, 65537, 131072, 25_000_000):
    data = picture(size)
    p = start(data)
    assert r.ask("image/png") == (png, data), size
    out = subprocess.run([xclip, "-o", "-selection", "clipboard", "-t", "image/png"],
                         capture_output=True, timeout=20).stdout
    assert out == data, (size, len(out))
    r.own()
    assert ends(p), "the holder stays after it lost the clipboard"

print("targets, time, multiple, refusals")
data = picture(200_000)
p = start(data)
names = [r.atom(n) for n in ("TARGETS", "TIMESTAMP", "MULTIPLE", "SAVE_TARGETS", "image/png")]
kind, got = r.ask("TARGETS")
assert kind == 4 and list(struct.unpack("<5I", got)) == names
kind, got = r.ask("TIMESTAMP")
since, = struct.unpack("<I", got)
assert kind == 19 and since > 0
assert r.ask("image/png", when=since) == (png, data)
assert r.ask("image/png", when=since - 1) is None, "a request from before was answered"
assert r.ask("UTF8_STRING") is None and r.ask("SAVE_TARGETS") is None
r.convert("TIMESTAMP", None)
assert r.notified() == r.atom("TIMESTAMP"), "old programs leave the property out"
pairs = [("TIMESTAMP", "A"), ("NONSENSE", "B"), ("image/png", "C"), ("MULTIPLE", "D")]
r.set("LIST", "ATOM_PAIR", 32, b"".join(struct.pack("<II", r.atom(a), r.atom(b))
                                         for a, b in pairs))
r.convert("MULTIPLE", "LIST")
assert r.notified() == r.atom("LIST")
answers = struct.unpack("<8I", r.get("LIST")[1])
assert answers[1::2] == (r.atom("A"), 0, r.atom("C"), 0), answers
assert struct.unpack("<I", r.get("A")[1])[0] == since
r.begin("C")
assert r.rest("C") == data
for bad in (b"", bytes(4), bytes(9 * 8)):
    r.set("LIST", "ATOM_PAIR", 32, bad)
    r.convert("MULTIPLE", "LIST")
    assert r.notified() == 0, bad

print("eight at once, a ninth is refused, the same place again")
for i in range(8):
    r.convert("image/png", f"P{i}")
    assert r.notified()
r.convert("image/png", "P8")
assert r.notified() == 0
r.convert("image/png", "P3")
assert r.notified(), "asking again for the same place must work"
for i in range(8):
    assert r.get(f"P{i}")[0] == r.atom("INCR")
kept = {i: b"" for i in range(8)}
open_ones = set(kept)
while open_ones:
    e = r.event()
    assert e, "a transfer stopped"
    if e[0] & 127 != 28 or e[16] != 0:
        continue
    prop, = struct.unpack_from("<I", e, 8)
    for i in list(open_ones):
        if prop == r.atom(f"P{i}"):
            piece = r.get(prop)[1]
            kept[i] += piece
            if not piece:
                open_ones.remove(i)
assert all(v == data for v in kept.values())

print("a late deletion is not taken for an answer")
r.convert("image/png", "BUSY")
assert r.notified()
r.set("LATE", "STRING", 8, b"left over")
prop = r.atom("LATE")
os.kill(p.pid, 19)
r.convert("image/png", "LATE")
r.send(19, 0, struct.pack("<II", r.window, prop))
r.sync()
os.kill(p.pid, 18)
assert r.notified() == prop
time.sleep(0.2)
r.begin("LATE")
assert r.rest("LATE") == data
r.begin("BUSY")
assert r.rest("BUSY") == data

print("a reader that dies, one that stops, and losing the clipboard meanwhile")
dead = Reader()
dead.convert("image/png")
assert dead.notified()
dead.get()
dead.socket.close()
dead.stream.close()
slow = Reader()
slow.convert("image/png")
assert slow.notified()
slow.begin()
assert slow.written()
r.convert("image/png")
assert r.notified()
r.begin()
assert r.written()
first = r.get()[1]
other = Reader()
other.own()
assert first + r.rest() == data, "a running transfer broke when the clipboard was lost"
assert p.poll() is None, "the holder left a reader behind"
began = time.time()
assert ends(p, 13.0) and time.time() - began > 5.0
assert len(slow.get()[1]) == 65536 and not slow.written(wait=0.5), "a cut picture got an end mark"

print("other toolkits")
image = subprocess.run([shot, "full", "-r"], capture_output=True).stdout
p = start(image)
code = {
    "Qt": "from PyQt5.QtWidgets import QApplication as A\nimport sys\na=A(sys.argv)\n"
          "i=a.clipboard().image()\nprint(i.width(),i.height())",
    "GTK": "import gi\ngi.require_version('Gtk','3.0')\nfrom gi.repository import Gtk,Gdk\n"
           "i=Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).wait_for_image()\n"
           "print(i.get_width(),i.get_height())"}
for name, text in code.items():
    out = subprocess.run(["/usr/bin/python3.12", "-c", text], capture_output=True, timeout=20,
                         env={**os.environ, "QT_QPA_PLATFORM": "xcb"})
    assert out.stdout.split() == [b"%d" % r.width, b"%d" % r.height], (name, out)

print("nothing readable on the disk")
number = [n for n in os.listdir(f"/proc/{p.pid}/fd")
          if "scratch" in os.readlink(f"/proc/{p.pid}/fd/{n}") or
          "deleted" in os.readlink(f"/proc/{p.pid}/fd/{n}")]
raw = open(f"/proc/{p.pid}/fd/{number[0]}", "rb").read()
assert len(raw) >= len(image) and b"IHDR" not in raw and b"PNG" not in raw[:64]
r.own()
assert ends(p)

print("damaged and hostile packets")
key = os.urandom(32)
good = picture(100_000)
def refused(packet, files, what):
    p, connection = sealed.holder(shot)
    sealed.send(connection, packet, files)
    got = sealed.answer(connection)
    assert got != b"Y", what
    assert ends(p), what
with sealed.seal(good, key) as f, sealed.seal(b"GIF8" + good[4:], key) as gif, \
        open("/dev/null") as null, sealed.seal(good, key) as broken:
    ok = sealed.head(1, len(good), key)
    n = f.fileno()
    refused(ok, [], "no file")
    refused(ok, [n, n, n], "three files")
    refused(ok, [n] * 20, "too many files")
    refused(ok, [null.fileno()], "a device")
    a, b = os.pipe()
    refused(ok, [a], "a pipe")
    folder = os.open("/", os.O_RDONLY)
    refused(ok, [folder], "a folder")
    refused(ok[:-1], [n], "a short packet")
    refused(ok + b"x", [n], "a long packet")
    refused(b"x" * 5000, [n], "a cut packet")
    refused(sealed.head(1, len(good), key, magic=b"SHOP"), [n], "another magic")
    refused(sealed.head(1, len(good), key, version=2), [n], "another version")
    refused(sealed.head(9, len(good), key), [n], "an unknown kind")
    refused(sealed.head(1, len(good) + 16384, key), [n], "a wrong size")
    refused(sealed.head(1, 0, key), [n], "no size")
    refused(sealed.head(1, 1 << 40, key), [n], "a huge size")
    refused(sealed.head(1, len(good), os.urandom(32)), [n], "a wrong key")
    refused(sealed.head(1, len(good), key), [gif.fileno()], "not a PNG")
    # A page in the middle is damaged: the reader must get no wrong byte and no end mark.
    broken.seek(5 * sealed.STORED + 100)
    broken.write(b"\0\1\2\3")
    broken.flush()
    p, connection = sealed.holder(shot)
    sealed.send(connection, ok, [broken.fileno()])
    assert sealed.answer(connection) == b"Y"
    r.convert("image/png")
    assert r.notified()
    r.begin()
    assert r.written() and r.get()[1] == good[:65536] and not r.written(wait=1.0)
    r.own()
    assert ends(p)

print("memory")
p = start(picture(25_000_000))
for _ in range(3):
    assert len(r.ask("image/png")[1]) == 25_000_000
before = private(p)
for _ in range(20):
    assert len(r.ask("image/png")[1]) == 25_000_000
assert private(p) == before, (before, private(p))
print(f"private memory with 25 MB on the clipboard: {before} kB")
r.own()
assert ends(p)
print("ok")
