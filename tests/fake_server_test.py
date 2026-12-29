"""A pretend X11 server: random pixels, every login and format case, and a server that lies.
Usage: fake_server_test.py SHOT WORK PIL_PATH"""
import array, os, random, resource, socket, struct, subprocess, sys, threading, time
shot, work, pil = sys.argv[1:4]
sys.path.insert(0, pil)
from PIL import Image
os.makedirs(work, exist_ok=True)
COOKIE = bytes(range(1, 17))
DISPLAY = 4242

class Server:
    def __init__(self, size, monitors, pointer=(0, 0), shm=(1, 2), randr=(1, 5), cookie=None,
                 depth=24, bits=32, masks=(0xFF0000, 0xFF00, 0xFF), noise=False, lie=None,
                 screens=1, moved=False, cut=None, order=0):
        self.__dict__.update({k: v for k, v in locals().items() if k != "self"})
        rng = random.Random(7)
        self.pixels = rng.randbytes(size[0] * size[1] * 4)
        self.used = []
        self.segment = None
        self.sent = 0

    def picture(self, box):
        im = Image.frombuffer("RGB", self.size, self.pixels, "raw", "BGRX", self.size[0] * 4, 1)
        out = Image.new("RGB", self.size)
        for m in self.monitors:
            m = (m[0], m[1], m[0] + m[2], m[1] + m[3])
            out.paste(im.crop(m), m[:2])
        return out.crop(box)

    def area(self, x, y, w, h):
        row = self.size[0] * 4
        return b"".join(self.pixels[(y + i) * row + x * 4:(y + i) * row + (x + w) * 4]
                        for i in range(h))

    def send(self, data):
        if self.cut is not None and self.sent + len(data) > self.cut:
            self.c.sendall(data[:self.cut - self.sent])
            raise ConnectionError
        self.sent += len(data)
        self.c.sendall(data)

    def get(self, n):
        out = b""
        while len(out) < n:
            part, extra, _, _ = self.c.recvmsg(n - len(out), 256)
            for level, kind, data in extra:
                self.files += array.array("i", data[:len(data) // 4 * 4])
            if not part:
                raise ConnectionError
            out += part
        return out

    def reply(self, seq, detail, fields, body=b""):
        if self.noise:
            for _ in range(3):
                self.send(struct.pack("<BBH28x", random.choice([12, 22, 33 | 128]), 0, seq))
            self.send(struct.pack("<BBHI24x", 35, 0, seq, 5) + bytes(20))
        body += bytes(-len(body) % 4)
        n = len(body) // 4
        if self.lie == "huge":
            n = 0xFFFFFFFF
        if self.lie == "short" and n:
            n = 1
        self.send((struct.pack("<BBHI", 1, detail, seq, n) + fields).ljust(32, b"\0") + body)

    def refuse(self, seq, code, op):
        self.send(struct.pack("<BBHIHB21x", 0, code, seq, 0, 0, op))

    def setup(self):
        head = self.get(12)
        assert head[0] == 108 and struct.unpack("<HHHH", head[2:10])[0] == 11
        n, d = struct.unpack("<HH", head[6:10])
        name = self.get(n + -n % 4)[:n]
        data = self.get(d + -d % 4)[:d]
        self.used.append(("login", name, data))
        if self.cookie and data != self.cookie:
            text = b"no permission\n\0\0"
            self.send(struct.pack("<BBHHH", 0, 14, 11, 0, 4) + text)
            return False
        vendor = b"fake vendor"
        body = struct.pack("<IIIIHHBBBBBBBB4x", 1, 0x400000, 0x1FFFFF, 0, len(vendor), 65535,
                           self.screens, 2, self.order, 0, 32, 32, 8, 255)
        body += vendor + bytes(-len(vendor) % 4)
        body += struct.pack("<BBB5x", 1, 1, 32) + struct.pack("<BBB5x", self.depth, self.bits, 32)
        for i in range(self.screens):
            last = i == self.screens - 1
            w, h = self.size if last else (10, 10)
            body += struct.pack("<IIIIIHHHHHHIBBBB", 77 if last else 5, 0, 0, 0, 0, w, h, 1, 1, 1, 1,
                                33, 0, 0, self.depth, 2)
            body += struct.pack("<BxH4x", 1, 0)
            body += struct.pack("<BxH4x", self.depth, 2)
            for v in (32, 33):
                m = self.masks if v == 33 else (1, 2, 3)
                body += struct.pack("<IBBHIII4x", v, 4, 8, 256, *m)
        n = len(body) // 4 if self.lie != "setup" else 9
        self.send(struct.pack("<BBHHH", 1, 0, 11, 0, n) + body)
        return True

    def serve(self, listener):
        try:
            self.c, _ = listener.accept()
            self.files = []
            if self.setup():
                self.loop()
        except (ConnectionError, OSError):
            pass
        finally:
            self.c.close()

    def loop(self):
        seq = 0
        while True:
            op, minor, n = struct.unpack("<BBH", self.get(4))
            r = self.get(n * 4 - 4)
            seq = (seq + 1) & 0xFFFF
            self.used.append((op, minor))
            if self.lie == "silent":
                time.sleep(12)
            if self.lie == "sequence" and seq == 2:
                seq += 1
            if op == 98:
                name = r[4:4 + struct.unpack("<H", r[:2])[0]]
                on = {b"RANDR": self.randr, b"MIT-SHM": self.shm}[name]
                self.reply(seq, 0, struct.pack("<BBBB", on is not None,
                                               {b"RANDR": 140, b"MIT-SHM": 130}[name], 0, 0))
            elif op == 14:
                self.reply(seq, 24, struct.pack("<IhhHHH", 77, 0, 0, *self.size, 0))
            elif op == 38:
                assert struct.unpack("<I", r)[0] == 77
                self.reply(seq, 1, struct.pack("<IIhhhhH", 77, 0, *self.pointer, 0, 0, 0))
            elif (op, minor) == (140, 0):
                self.reply(seq, 0, struct.pack("<II", *self.randr))
            elif (op, minor) == (140, 42):
                body = b"".join(struct.pack("<IBBHhhHHII", 1, 0, 1, 2, *m, 9, 9) + bytes(8)
                                for m in self.monitors)
                count = 0x7FFFFFFF if self.lie == "count" else len(self.monitors)
                self.reply(seq, 0, struct.pack("<III", 0, count, 0), body)
            elif (op, minor) == (130, 0):
                self.reply(seq, 0, struct.pack("<HHHHB", *self.shm, 0, 0, 0))
            elif (op, minor) == (130, 6):
                segment = struct.unpack("<I", r[:4])[0]
                assert segment & ~0x1FFFFF == 0x400000 and segment != self.segment
                self.segment = segment
            elif (op, minor) == (130, 4):
                w, x, y, cx, cy, planes, fmt, seg, at = struct.unpack("<IhhHHIB3xII", r)
                assert (w, planes, fmt, seg, at) == (77, 0xFFFFFFFF, 2, self.segment, 0)
                if self.moved:
                    self.moved = False
                    self.refuse(seq, 8, 130)
                    self.size, self.monitors = (50, 40), [(0, 0, 50, 40)]
                    self.pixels = random.Random(9).randbytes(8000)
                    continue
                data = self.area(x, y, cx, cy)
                assert os.fstat(self.files[-1]).st_size == len(data)
                os.pwrite(self.files[-1], data, 0)
                self.reply(seq, self.depth, struct.pack("<II", 33, len(data)))
            elif (op, minor) == (130, 2):
                assert struct.unpack("<I", r)[0] == self.segment
            elif op == 73:
                assert minor == 2
                w, x, y, cx, cy, planes = struct.unpack("<IhhHHI", r)
                self.reply(seq, self.depth, struct.pack("<I", 33), self.area(x, y, cx, cy))
            else:
                self.refuse(seq, 1, op)

def entry(family, address, number, name, data):
    out = struct.pack(">H", family)
    for field in (address, number, name, data):
        out += struct.pack(">H", len(field)) + field
    return out

def run(server, args, code=0, text="", auth=b"", display=f":{DISPLAY}", out=None):
    path = f"/tmp/.X11-unix/X{DISPLAY}"
    if os.path.exists(path):
        os.unlink(path)
    listener = socket.socket(socket.AF_UNIX)
    listener.bind(path)
    listener.listen(1)
    thread = threading.Thread(target=server.serve, args=(listener,), daemon=True)
    thread.start()
    open(f"{work}/auth", "wb").write(auth)
    env = dict(os.environ, DISPLAY=display, XAUTHORITY=f"{work}/auth", HOME=f"{work}/home")
    r = subprocess.run([shot, *args], env=env, stdout=out or subprocess.PIPE,
                       stderr=subprocess.PIPE, timeout=20)
    listener.close()
    os.unlink(path)
    err = r.stderr.decode()
    assert r.returncode == code and text in err, (args, r.returncode, err, server.used[-3:])
    assert "assert" not in err and "blood" not in err, err
    return r.stdout

def same(data, want, what):
    import io
    im = Image.open(io.BytesIO(data))
    im.load()
    assert im.size == want.size and im.tobytes() == want.tobytes(), (what, im.size, want.size)
    print("ok", what)

two = dict(size=(300, 200), monitors=[(0, 0, 130, 100), (130, 20, 170, 180)])
box = (0, 0, 300, 200)
s = Server(**two)
same(run(s, ["full", "-r"]), s.picture(box), "shared memory, gap is black")
assert (130, 4) in s.used and (130, 2) in s.used and (73, 2) not in s.used
for label, more in (("noise between replies", dict(noise=True)), ("no shared memory", dict(shm=None)),
                    ("old shared memory", dict(shm=(1, 1))), ("pixels by socket and noise",
                    dict(shm=None, noise=True)), ("depth 32", dict(depth=32))):
    s = Server(**two, **more)
    same(run(s, ["full", "-r"]), s.picture(box), label)
    assert ((73, 2) in s.used) == ("shm" in more), label
for randr in (None, (1, 4)):
    s = Server((90, 70), [(0, 0, 90, 70)], randr=randr)
    same(run(s, ["screen", "-r"]), s.picture((0, 0, 90, 70)), f"randr {randr}")
s = Server(**two, pointer=(129, 99))
same(run(s, ["screen", "-r"]), s.picture((0, 0, 130, 100)), "pointer on the last pixel of 0")
s = Server(**two, pointer=(130, 20))
same(run(s, ["screen", "-r"]), s.picture((130, 20, 300, 200)), "pointer on the first pixel of 1")
s = Server((300, 200), two["monitors"][::-1], pointer=(130, 20))
same(run(s, ["screen", "-r"]), s.picture((130, 20, 300, 200)), "the same with monitors reversed")
s = Server(**two, pointer=(5, 199))
same(run(s, ["screen", "-r"]), s.picture((0, 0, 130, 100)), "pointer in the gap uses monitor 0")
s = Server(**two)
same(run(s, ["full", "-r", "--region", "50x60+110+70"]), s.picture((110, 70, 160, 130)), "region")
s = Server(**two)
same(run(s, ["full", "-r", "--region", "500x600+280+190"]), s.picture((280, 190, 300, 200)),
     "region is clipped")
s = Server(**two, screens=2)
same(run(s, ["full", "-r"], display=f":{DISPLAY}.1"), s.picture(box), "second X screen")
s = Server(**two, moved=True)
same(run(s, ["full", "-r"]), Image.frombuffer("RGB", (50, 40), random.Random(9).randbytes(8000),
     "raw", "BGRX", 200, 1), "monitors change during the capture")
for w in (1, 7, 8, 9, 31, 33):
    s = Server((w, 5), [(0, 0, w, 5)])
    same(run(s, ["full", "-r"]), s.picture((0, 0, w, 5)), f"width {w}")

host = socket.gethostname().encode()
magic = b"MIT-MAGIC-COOKIE-1"
number = str(DISPLAY).encode()
bad = b"x" * 16
files = {
    "exact entry": entry(256, host, number, magic, COOKIE),
    "after others": entry(0, b"\x7f\0\0\1", number, magic, bad) + entry(256, b"else", number, magic,
        bad) + entry(256, host, b"1", magic, bad) + entry(256, host, number, b"XDM", bad)
        + entry(256, host, number, magic, COOKIE),
    "any host and display": entry(65535, b"", b"", magic, COOKIE)}
for label, auth in files.items():
    s = Server(**two, cookie=COOKIE)
    same(run(s, ["full", "-r"], auth=auth), s.picture(box), "cookie: " + label)
for label, auth in {"empty": b"", "wrong": entry(256, host, number, magic, bad),
                    "cut off": files["exact entry"][:-1],
                    "short": entry(256, host, number, magic, COOKIE[:15])}.items():
    run(Server(**two, cookie=COOKIE), ["full", "-r"], 1, "refused the login", auth=auth)
print("ok four bad cookie files are refused")

run(Server(**two, depth=16, bits=16), ["full", "-r"], 1, "not supported, depth 16")
run(Server(**two, depth=30, masks=(0x3FF00000, 0xFFC00, 0x3FF)), ["full", "-r"], 1, "depth 30")
run(Server(**two, order=1), ["full", "-r"], 1, "not supported")
for lie in ("huge", "short", "setup", "sequence", "count"):
    run(Server(**two, lie=lie, shm=None), ["full", "-r"], 1, "broke")
run(Server(**two, lie="silent"), ["full", "-r"], 1, "does not answer")
off = [(290, 190, 500, 500), (5000, 5000, 10, 10), (-50, -50, 20, 20)]
run(Server((300, 200), off), ["full", "-r"], 1, "broke")
print("ok wrong formats and five lies are refused")
whole = Server(**two, shm=None)
run(whole, ["full", "-r"])
rng = random.Random(3)
cuts = [0, 1, 7, 8, 9] + [rng.randrange(whole.sent) for _ in range(40)]
for cut in cuts:
    run(Server(**two, shm=None, cut=cut), ["full", "-r"], 1, "broke")
print("ok", len(cuts), "cut connections")

os.makedirs(f"{work}/home", exist_ok=True)
for f in os.listdir(f"{work}/home"):
    subprocess.run(["rm", "-rf", f"{work}/home/{f}"], check=True)
for args, text in ((["full", "-n", "1"], "only works"), ([], "connection to the X11 server broke"), 
                   (["x"], "unknown command"),
                   (["full", "-p"], "missing value"), (["full", "-z", "1"], "unknown option"),
                   (["full", "-d", "-1"], "must be a number"), (["full", "-d", "3600001"], "one hour"),
                   (["full", "-r", "-p", "a.png"], "not both"), (["full", "--region", "1x0+0+0"],
                   "must look"), (["full", "--region", "5x5+1"], "must look"),
                   (["full", "--region", "123456x5+1+1"], "must look")):
    run(Server(**two), args, 1, text)
run(Server(**two), ["screen", "-n", "2", "-r"], 1, "there are 2")
run(Server(**two), ["full", "--region", "5x5+300+0", "-r"], 1, "outside")
run(Server(**two), ["full", "-p", f"{work}/a.jpg"], 1, "must end in .png")
run(Server(**two), ["full", "-p", f"{work}/none/a.png"], 1, "cannot create")
for display in ("", "host:0", "localhost:10.0", ":x", ":", ":1.", ":123456"):
    run(Server(**two), ["full", "-r"], 1, "DISPLAY", display=display)
run(Server(**two), ["full", "-r"], 1, "could not be written", out=open("/dev/full", "wb"))
assert run(Server(**two), ["--help"]).startswith(b"Take a screenshot")
print("ok usage errors")
a = run(Server(**two), ["full"]).decode().strip()
assert os.path.dirname(a) == f"{work}/home" and time.strftime("%Y-%m-%d_%H-") in a, a
os.mkdir(f"{work}/home/Pictures")
b = [run(Server(**two), ["full"]).decode().strip() for _ in range(3)]
assert all(os.path.dirname(x) == f"{work}/home/Pictures" and os.path.exists(x) for x in b), b
assert len(set(b)) == 3
open(f"{work}/home/keep.png", "w").write("mine")
c = run(Server(**two), ["full", "-p", f"{work}/home/keep"]).decode().strip()
assert c.endswith("keep_1.png") and open(f"{work}/home/keep.png").read() == "mine"
started = time.time()
run(Server(**two), ["full", "-r", "-d", "300"])
assert 0.3 <= time.time() - started < 2
print("ok names and delay")

disk = f"{work}/disk"
os.makedirs(disk, exist_ok=True)
subprocess.run(["mount", "-t", "tmpfs", "-o", "size=64k", "none", disk], check=True)
try:
    run(Server(**two), ["full", "-p", f"{disk}/a.png"], 1, "could not be written")
    assert os.listdir(disk) == []
finally:
    subprocess.run(["umount", disk], check=True)
print("ok a full disk leaves no file")
