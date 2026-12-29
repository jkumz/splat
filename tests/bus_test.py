"""The D-Bus client against dbus-daemon with its own tools and gdbus, and against a hostile fake
bus. Usage: bus_test.py BUS_CHECK [ROUNDS] [SEED]"""
import os, random, socket, struct, subprocess, sys, tempfile, threading, time
program = sys.argv[1]
rounds = int(sys.argv[2]) if len(sys.argv) > 2 else 3000
seed = int(sys.argv[3]) if len(sys.argv) > 3 else 1
folder = tempfile.mkdtemp()

def pad(b, n):
    return b + b"\0" * (-len(b) % n)

def text(s):
    s = s if isinstance(s, bytes) else s.encode()
    return struct.pack("<I", len(s)) + s + b"\0"

def message(kind, fields, body=b"", serial=1, flags=0, sig=""):
    """fields: list of (code, type, value)."""
    out = b""
    for code, t, v in fields + ([(8, "g", sig)] if sig else []):
        out = pad(out, 8) + bytes([code, 1]) + t.encode() + b"\0"
        if t == "u":
            out = pad(out, 4) + struct.pack("<I", v)
        elif t == "g":
            out += bytes([len(v)]) + v.encode() + b"\0"
        else:
            out = pad(out, 4) + text(v)
    head = struct.pack("<BBBBII", 108, kind, flags, 1, len(body), serial)
    return pad(head + struct.pack("<I", len(out)) + out, 8) + body

def call(member, body=b"", sig="", serial=5, flags=0, path="/a", extra=()):
    return message(1, [(1, "o", path), (2, "s", "a.b"), (3, "s", member), (7, "s", ":1.9"),
                       *extra], body, serial, flags, sig)

class Fake:
    """A bus that says whatever the test wants."""
    def __init__(self, ok=b"OK 0123\r\n", hello=True):
        name = f"\0shot-bus-{os.getpid()}-{random.random()}"
        listener = socket.socket(socket.AF_UNIX)
        listener.bind(name)
        listener.listen()
        self.p = subprocess.Popen([program, "unix:abstract=" + name[1:]], stdout=subprocess.PIPE,
                                  text=True)
        self.s, _ = listener.accept()
        self.s.settimeout(3)
        self.data = b""
        line = self.until(b"\r\n")
        assert line == b"\0AUTH EXTERNAL " + str(os.geteuid()).encode().hex().encode(), line
        self.s.sendall(ok)
        if not hello:
            return
        assert self.until(b"\r\n") == b"BEGIN"
        m = self.read()
        assert m["member"] == "Hello" and m["to"] == "org.freedesktop.DBus"
        self.s.sendall(message(4, [(1, "o", "/x"), (2, "s", "x.y"), (3, "s", "Early")]))
        self.s.sendall(message(2, [(5, "u", m["serial"])], text(":1.77"), sig="s"))
        assert self.p.stdout.readline() == "name :1.77\n"

    def until(self, mark):
        while mark not in self.data:
            more = self.s.recv(65536)
            assert more, "the program left"
            self.data += more
        line, self.data = self.data.split(mark, 1)
        return line

    def read(self):
        """An independent, strict reader."""
        while len(self.data) < 16 or len(self.data) < self.size():
            more = self.s.recv(65536)
            assert more, "the program left"
            self.data += more
        m, self.data = self.data[:self.size()], self.data[self.size():]
        order, kind, flags, version, body, serial, fields = struct.unpack_from("<BBBBIII", m)
        assert order == 108 and version == 1 and serial
        got, at = {"kind": kind, "flags": flags, "serial": serial}, 16
        while at < 16 + fields:
            at += -at % 8
            code, one, t = m[at], m[at + 1], chr(m[at + 2])
            assert one == 1 and m[at + 3] == 0
            at += 4
            if t == "u":
                v, = struct.unpack_from("<I", m, at)
                at += 4
            elif t == "g":
                v = m[at + 1:at + 1 + m[at]].decode()
                at += m[at] + 2
            else:
                n, = struct.unpack_from("<I", m, at)
                # The caller's name goes back as it came. A real bus writes that name itself.
                v = m[at + 4:at + 4 + n].decode(errors="replace")
                assert m[at + 4 + n] == 0
                at += 5 + n
            got[{1: "path", 2: "interface", 3: "member", 4: "error", 5: "reply", 6: "to",
                 8: "sig"}[code]] = v
        assert at == 16 + fields and not any(m[at:at + -at % 8])
        got["body"] = m[len(m) - body:] if body else b""
        return got

    def size(self):
        body, _, fields = struct.unpack_from("<III", self.data, 4)
        return 16 + (fields + 7) // 8 * 8 + body

    def alive(self, strict=True):
        """It must still answer the next good call, and have answered nothing else before."""
        self.s.sendall(call("Echo", text("ping"), "s", serial=99))
        while True:
            m = self.read()
            assert not strict or m.get("reply") == 99, ("an answer too many", m)
            if m.get("reply") == 99:
                assert m["kind"] == 2 and m["body"] == text(" ping"), m
                return

    def end(self):
        self.s.close()
        out = self.p.communicate(timeout=5)[0]
        assert self.p.returncode == 0 and out.endswith("lost\n"), (self.p.returncode, out[-300:])

def test_daemon():
    d = subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--print-address"],
                         stdout=subprocess.PIPE, text=True)
    try:
        address = d.stdout.readline().strip()
        p = subprocess.Popen([program, "tcp:host=x;" + address, "test.shot"],
                             stdout=subprocess.PIPE, text=True)
        assert p.stdout.readline().startswith("name :1.")
        env = {**os.environ, "DBUS_SESSION_BUS_ADDRESS": address}
        def tool(*args, fail=False):
            r = subprocess.run(args, env=env, capture_output=True, text=True, timeout=10)
            assert (r.returncode != 0) == fail, (args, r)
            return r.stderr if fail else r.stdout
        time.sleep(0.3)
        assert ":1." in tool("gdbus", "call", "--session", "--dest=org.freedesktop.DBus",
                             "--object-path=/", "--method=org.freedesktop.DBus.GetNameOwner",
                             "test.shot")
        base = ("dbus-send", "--session", "--print-reply", "--dest=test.shot", "/x")
        out = tool(*base, "a.b.Echo", "string:Grüße €", "uint32:4000000000", "boolean:true",
                   "byte:200", "string:")
        assert 'string " Grüße € 4000000000 1 200 "' in out, out
        assert 'string " 3 1 2 (3)"' in tool(*base, "a.b.Echo", "array:uint32:3,1,2")
        out = " ".join(tool(*base, "a.b.Variants").split())
        for part in ('string "a" variant string "text"', 'string "b" variant boolean true',
                     'string "c" variant array [ ]',
                     'struct { string "" array [ ] string "title" string "" }'):
            assert part in out, (part, out)
        assert "UnknownMethod: no" in tool(*base, "a.b.Refuse", fail=True)
        assert "LimitsExceeded" in tool(*base, "a.b.Long", fail=True)
        out = tool("gdbus", "call", "--session", "--dest=test.shot", "--object-path=/q/r",
                   "--method=a.b.Echo", "hello")
        assert out == "(' hello',)\n", out
        # 30 callers at once, and one that sends 1 MB.
        many = [subprocess.Popen(["dbus-send", "--session", "--print-reply",
                                  "--dest=test.shot", "/x", "a.b.Echo", f"string:{i}"], env=env,
                                 stdout=subprocess.PIPE, text=True) for i in range(30)]
        big = subprocess.Popen(["dbus-send", "--session", "--dest=test.shot", "/x", "a.b.Echo",
                                *["string:" + "x" * 100_000] * 10], env=env)
        for i, q in enumerate(many):
            assert f'string " {i}"' in q.communicate(timeout=10)[0]
        assert big.wait() == 0
        assert "hello" in tool(*base, "a.b.Echo", "string:hello")
        d.terminate()
        assert p.communicate(timeout=5)[0].endswith("lost\n")
    finally:
        d.kill()
    print("dbus-daemon, dbus-send and gdbus agree with it, 30 callers at once, 1 MB ignored")

def test_login():
    f = Fake(ok=b"REJECTED EXTERNAL\r\n", hello=False)
    f.end()
    f = Fake(ok=b"x" * 600, hello=False)
    f.end()
    started = time.time()
    f = Fake(ok=b"", hello=False)
    assert f.p.communicate(timeout=5)[0] == "lost\n" and time.time() - started < 2.5
    for address in ("", "unix:path=/nowhere", "unix:path=" + "a" * 300, "unix:path=%2", ";;,,=",
                    "tcp:host=a", "unix:", "unix:path=%zz"):
        r = subprocess.run([program, address], capture_output=True, text=True, timeout=5)
        assert r.returncode == 0 and r.stdout in ("lost\n", "no address\n"), (address, r)
    print("login: refused, endless, silent, and 8 useless addresses")

def test_edges():
    f = Fake()
    for size in (0, 1, 16000):
        f.s.sendall(call("Echo", text("y" * size), "s"))
        assert f.read()["body"] == text(" " + "y" * size)
    f.alive()
    # Exactly the limit, one more, and a big one in small pieces.
    room = 16384 - len(call("Echo", b"", "ay"))
    f.s.sendall(call("Echo", b"z" * room, "ay"))
    assert f.read()["body"] == text(" ...")
    f.s.sendall(call("Echo", b"z" * (room + 1), "ay"))
    f.alive()
    # A path where a name belongs.
    f.s.sendall(message(1, [(1, "o", "/a"), (3, "o", "Echo"), (7, "s", ":1.9")], serial=8))
    f.alive()
    for i in range(0, 200_000, 7919):
        big = call("Echo", b"z" * 200_000, "ay")
        f.s.sendall(big[i:i + 7919])
    f.s.sendall(big[i + 7919:])
    f.alive()
    for b in call("Echo", text("slow"), "s"):
        f.s.sendall(bytes([b]))
    assert f.read()["body"] == text(" slow")
    # The other byte order is skipped, not an end.
    f.s.sendall(struct.pack(">BBBBIII", 66, 1, 0, 1, 40, 7, 0) + b"q" * 40)
    f.alive()
    f.s.sendall(call("Echo", text("no answer"), "s", flags=1))
    f.alive()
    f.end()
    # Not D-Bus at all, or longer than the standard allows: leave.
    for bad in (b"HTTP/1.1 200 OK\r\n", b"l\1\0\2" + bytes(12), b"l\1\0\1" + b"\xff" * 12):
        f = Fake()
        f.s.sendall(bad)
        assert f.p.communicate(timeout=5)[0].endswith("lost\n")
    print("edges: 0 B to the limit, one byte more, single bytes, other byte order, not D-Bus")

def test_stuck():
    """A bus that does not read must not stop the program, and nothing may get lost."""
    f = Fake()
    count = 400
    sent = b"".join(call("Echo", text(str(i) + "k" * 4000), "s", serial=i + 1)
                    for i in range(count))
    writer = threading.Thread(target=lambda: (f.s.settimeout(20), f.s.sendall(sent)))
    # Somebody must empty its output.
    threading.Thread(target=lambda: [None for _ in f.p.stdout], daemon=True).start()
    writer.start()
    time.sleep(0.5)
    for i in range(count):
        m = f.read()
        assert m["reply"] == i + 1 and m["body"] == text(" " + str(i) + "k" * 4000), i
    writer.join()
    f.s.close()
    assert f.p.wait(5) == 0
    print(f"{count} answers arrive in order after the bus was stuck")

def test_fuzz():
    chance = random.Random(seed)
    f = Fake()
    threading.Thread(target=lambda: [None for _ in f.p.stdout], daemon=True).start()
    good = [call("Echo", text("a") + struct.pack("<I", 7), "su"),
            call("Echo", struct.pack("<IIII", 12, 1, 2, 3), "au"), call("Variants"),
            call("Long"), message(2, [(5, "u", 9)], text("r"), sig="s"),
            message(3, [(5, "u", 9), (4, "s", "a.b")], text("r"), sig="s"),
            message(4, [(1, "o", "/"), (2, "s", "a.b"), (3, "s", "S")], text("q"), sig="s")]
    for i in range(rounds):
        m = bytearray(chance.choice(good))
        # The start stays, and the sizes are made to fit, so that the stream goes on.
        for _ in range(chance.randrange(1, 6)):
            at = chance.randrange(16, len(m))
            m[at] = chance.choice((0, 1, 7, 8, 64, 127, 255, chance.randrange(256)))
        if chance.random() < 0.3:
            total = len(m) - 16
            fields = chance.randrange(total + 1) // 8 * 8 - chance.randrange(8)
            fields = max(fields, 0)
            struct.pack_into("<I", m, 12, fields)
            struct.pack_into("<I", m, 4, total - (fields + 7) // 8 * 8)
        if chance.random() < 0.2:
            m[1], m[2] = chance.randrange(256), chance.randrange(4)
        f.s.sendall(bytes(m))
        if i % 10 == 0:
            f.alive(strict=False)
    f.alive(strict=False)
    f.s.close()
    assert f.p.wait(5) == 0
    print(f"{rounds} damaged messages, still answering")

only = os.environ.get("ONLY")
for name, test in list(globals().items()):
    if name.startswith("test_") and (not only or only == name):
        test()
print("ok")
