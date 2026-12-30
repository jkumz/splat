"""`splat full` against a compositor of ours that lies, stops, splits and floods.
Usage: way_hostile_test.py SHOT [SEEDS]"""
import array, io, mmap, os, random, socket, struct, subprocess, sys, tempfile, threading, time, traceback
from concurrent.futures import ThreadPoolExecutor
from PIL import Image

shot, seeds = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 300
W, H = 37, 23
SHM, OUTPUT, PLACES = (1, "wl_shm", 1), (2, "wl_output", 4), (3, "zxdg_output_manager_v1", 3)
NEW = [(4, "ext_output_image_capture_source_manager_v1", 1), (5, "ext_image_copy_capture_manager_v1", 1)]
OLD = [(6, "zwlr_screencopy_manager_v1", 3)]

def message(target, event, *fields):
    body = b""
    for field in fields:
        if isinstance(field, bytes): body += field
        elif isinstance(field, str):
            raw = field.encode() + b"\0"
            body += struct.pack("<I", len(raw)) + raw + b"\0" * (-len(raw) % 4)
        else: body += struct.pack("<I", field & 0xffffffff)
    return struct.pack("<II", target, len(body) + 8 << 16 | event) + body

class Desk:
    """One connection. `rules` changes what it does, by the name of a moment or a value."""
    def __init__(self, link, rules):
        self.link, self.rules, self.objects, self.files, self.buffer = link, rules, {1: "display"}, [], b""
        self.highest, self.syncs = 1, 0
        self.copies = self.asked = 0
        self.pools, self.buffers, self.dice = {}, {}, random.Random(rules.get("seed", 0))
        self.pixels = random.Random(5).randbytes(W * H * 4)

    def moment(self, name):
        """Says if the normal answer should follow."""
        rule = self.rules.get(name)
        if rule is None: return True
        if rule == "silent": return False
        if rule == "close": raise EOFError
        if rule == "flood":
            # Large pieces, so that there is always more to read.
            water = message(self.output, 2) * 40_000
            while True: self.link.sendall(water)
        self.send(rule(self) if callable(rule) else rule)
        return name in self.rules.get("then", ())

    def send(self, data):
        if "seed" in self.rules:
            data = bytearray(data)
            for _ in range(self.dice.choice([0, 0, 0, 0, 1, 2])):
                data[self.dice.randrange(len(data))] = self.dice.choice([0, 1, 4, 255, self.dice.randrange(256)])
        if "files" in self.rules:
            spare = os.open("/dev/null", os.O_RDONLY)
            count = self.rules["files"]
            self.link.sendmsg([data], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [spare] * count))])
            os.close(spare)
        elif "split" in self.rules:
            for i in range(len(data)):
                self.link.sendall(data[i:i + 1])
                if i % 40 == 0: time.sleep(0.0002)
        else: self.link.sendall(data)

    def run(self):
        while True:
            data, extra, _, _ = self.link.recvmsg(65536, 1024)
            if not data: return
            for _, _, raw in extra: self.files += array.array("i", raw)
            self.buffer += data
            while len(self.buffer) >= 8:
                target, word = struct.unpack_from("<II", self.buffer)
                if len(self.buffer) < word >> 16: break
                body, self.buffer = self.buffer[8:word >> 16], self.buffer[word >> 16:]
                self.on(target, word & 0xffff, body)

    def make(self, number, kind):
        # The rule that real servers enforce.
        assert number not in self.objects and number <= self.highest + 1, (number, kind)
        self.highest = max(self.highest, number)
        self.objects[number] = kind

    def gone(self, number, request=None):
        # What was under way when the object went. The other side must drop it.
        end = {"session": (1, 5), "frame": (1, 3), "picture": (0, 4), "source": (0, 0), "buffer": (0, 0), "pool": (1, 0)}
        if request is not None:
            right, late = end[self.objects[number]]
            assert request == right, (self.objects[number], request)
            if "seed" not in self.rules: self.send(message(number, late, 0))
        del self.objects[number]
        if self.moment("delete"): self.send(message(1, 1, number))

    def on(self, target, request, body):
        kind, field = self.objects[target], lambda i: struct.unpack_from("<I", body, i * 4)[0]
        if kind == "display" and request == 1:
            self.make(field(0), "registry")
            self.registry = field(0)
            offers = self.rules.get("offers", [SHM, OUTPUT, PLACES, *NEW, *OLD])
            if self.moment("offers_"): self.send(b"".join(message(self.registry, 0, *offer) for offer in offers))
        elif kind == "display":
            self.syncs += 1
            self.make(field(0), "callback")
            if self.syncs == 2: self.describe()
            if self.moment(f"sync{self.syncs}"):
                self.send(message(field(0), 0, 7))
                self.gone(field(0))
        elif kind == "registry":
            size = field(1)
            name = body[8:7 + size].decode()
            version, number = struct.unpack_from("<II", body, 8 + (size + 3 & ~3))
            self.make(number, name)
            if name == "wl_output": self.output = number
            if name == "zwlr_screencopy_manager_v1": self.old_version = version
        elif kind == PLACES[1]:
            self.make(field(0), "place")
            self.place = field(0)
        elif kind.startswith(("ext_output", "ext_image")): self.on_new_manager(kind, field)
        elif kind == "session" and request == 0: self.make(field(0), "picture"); self.frame = field(0)
        elif kind == "picture" and request == 1: self.target = field(0)
        elif kind == "picture" and request == 3: self.copy(self.frame, 3, 4)
        elif kind == OLD[0][1]:
            self.make(field(0), "frame")
            self.asked += 1
            self.frame = field(0)
            if self.moment("needs"):
                stride = self.rules.get("stride", W * 4)
                self.send(b"".join(message(self.frame, 0, code, self.rules.get("width", W), self.rules.get("height", H), stride)
                                   for code in self.rules.get("formats", [1])) + (message(self.frame, 6) if self.old_version > 2 else b""))
        elif kind == "frame" and request == 0: self.target = field(0); self.copy(self.frame, 2, 3)
        elif kind == "wl_shm":
            self.make(field(0), "pool")
            self.pools[field(0)] = (self.files.pop(0), field(1))
        elif kind == "pool" and request == 0:
            self.make(field(0), "buffer")
            self.buffers[field(0)] = (*self.pools[target], *struct.unpack_from("<5I", body, 4))
        elif kind == "picture" and request == 2: pass
        else: self.gone(target, request)

    def describe(self):
        turn = self.rules.get("turn", 0)
        if not self.moment("monitor") or not self.objects.get(getattr(self, "output", 0)): return
        self.send(message(self.output, 0, -5, 9, 1, 1, 0, "maker", "model", turn) + message(self.output, 1, 1, W, H, 60000)
                  + message(self.output, 3, 1) + message(self.output, 4, "ÜBER-1") + message(self.output, 2))
        if hasattr(self, "place"):
            size = (H, W) if turn % 2 else (W, H)
            self.send(message(self.place, 0, -5, 9) + message(self.place, 1, *size) + message(self.place, 2))

    def on_new_manager(self, kind, field):
        if kind == NEW[0][1]: return self.make(field(0), "source")
        self.make(field(0), "session")
        self.session = field(0)
        self.asked += 1
        if self.moment("needs"):
            self.send(message(self.session, 0, self.rules.get("width", W), self.rules.get("height", H))
                      + b"".join(message(self.session, 1, code) for code in self.rules.get("formats", [1]))
                      + message(self.session, 3, 1, b"\x04\0\0\0\1\2\3\4") + message(self.session, 4))

    def copy(self, frame, ready, failed):
        self.copies += 1
        if self.copies <= self.rules.get("failures", 0): return self.send(message(frame, failed, *([0] if ready == 3 else [])))
        if not self.moment("ready"): return
        file, size, offset, width, height, stride, code = self.buffers[self.target]
        with mmap.mmap(file, size) as view:
            for y in range(height):
                line = height - 1 - y if self.rules.get("low") else y
                view[offset + line * stride:offset + line * stride + width * 4] = self.row(y, code)
        try: os.ftruncate(file, 1); raise AssertionError("the file can be cut")
        except PermissionError: pass
        extra = message(frame, 0, self.rules.get("turn", 0)) if ready == 3 else message(frame, 1, 1 if self.rules.get("low") else 0)
        self.send(extra + message(frame, ready, *([] if ready == 3 else [0, 1, 2])))

    def row(self, y, code):
        row = bytearray(self.pixels[y * W * 4:(y + 1) * W * 4])
        if code not in (0, 1): row[0::4], row[2::4] = row[2::4], row[0::4]
        return bytes(row)

def play(rules, words=("full", "-r"), desk_type=None):
    """Runs `splat` against these rules. Gives its exit status, what it said and its picture."""
    with tempfile.TemporaryDirectory() as folder:
        door = socket.socket(socket.AF_UNIX)
        door.bind(folder + "/wayland-0")
        door.listen()
        problems = []
        def serve():
            link = door.accept()[0]
            desk = (desk_type or Desk)(link, rules)
            try: desk.run()
            except (EOFError, ConnectionError, BrokenPipeError): pass
            except Exception as problem:
                problems.append(repr(problem))
                if "TRACE" in os.environ: traceback.print_exc()
            link.close()
            for file in [*desk.files, *(pool[0] for pool in desk.pools.values())]: os.close(file)
        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        begun = time.time()
        done = subprocess.run([*rules.get("under", ()), shot, *words], capture_output=True, timeout=30,
                              env={"WAYLAND_DISPLAY": "wayland-0", "XDG_RUNTIME_DIR": folder, "HOME": folder})
        thread.join(5)
        door.close()
        return done.returncode, done.stderr.decode(), done.stdout, time.time() - begun, problems

WANT = Image.frombytes("RGB", (W, H), random.Random(5).randbytes(W * H * 4), "raw", "BGRX")
def fine(**rules):
    code, said, picture, _, problems = play(rules)
    assert code == 0 and not problems, (rules, said, problems)
    got = Image.open(io.BytesIO(picture)).convert("RGB")
    assert got.size == WANT.size and got.tobytes() == WANT.tobytes(), rules

def bad(words, limit=2, **rules):
    code, said, _, seconds, problems = play(rules)
    assert code == 1 and said.startswith("splat: ") and words in said, (rules, code, said)
    assert seconds < limit and not problems, (rules, seconds, problems)

BASE = [SHM, OUTPUT, PLACES]
def cases():
    for offers in ([*BASE, *NEW], [*BASE, *OLD], [SHM, OUTPUT, *OLD], [*BASE, (6, OLD[0][1], 1)], [*NEW, *OLD, *BASE],
                   [*BASE, *OLD, *((i, "zz_unknown_" + "x" * (i % 90), 9) for i in range(10, 500))]):
        yield fine, {"offers": offers}
        yield fine, {"offers": offers, "split": 1}
        yield fine, {"offers": offers, "files": 1}
        yield fine, {"offers": offers, "failures": 1}
        yield bad, {"words": "could not take", "offers": offers, "failures": 2}
        for formats in ([0], [1], [0x34324258], [0x34324241], [0x30335258, 0x34324258, 1], [0, 0x36314752]):
            # The first version tells one format only.
            if len(formats) > 1 and (*OLD[0][:2], 1) in offers: continue
            yield fine, {"offers": offers, "formats": formats}
        yield bad, {"words": "unknown pixel formats", "offers": offers, "formats": [0x30335258]}
        for moment in ("offers_", "sync1", "sync2", "needs", "ready"):
            said = "wl_shm" if moment == "offers_" else "does not answer"
            yield bad, {"words": said, "offers": offers, moment: "silent", "limit": 7}
            yield bad, {"words": "broke", "offers": offers, moment: "close"}
            for data in (b"\1\0\0\0\0\0\4\0", b"\1\0\0\0\0\0\0\0", b"\1\0\0\0\0\0\xff\xff", b"\1\0\0\0\0\0\x0a\0\0\0",
                         message(900, 0), message(5000, 0), message(0xFF000020, 0), message(0, 0), message(1, 9),
                         message(1, 1, 1), message(1, 1, 2), message(1, 1, 999), message(1, 1, 70000), message(1, 1), message(1, 0),
                         message(1, 0, 1, 2, 4000), message(1, 0, 1, 2, b"\3\0\0\0abcd")):
                yield bad, {"words": "broke", "offers": offers, moment: data}
            yield bad, {"words": "object 3, error 2: bad ???? \"x\"", "offers": offers, moment: message(1, 0, 3, 2, "bad \n\x1b\u00fc \"x\"")}
            yield bad, {"words": "x" * 200, "offers": offers, moment: message(1, 0, 3, 2, "x" * 3000)}
        for moment in ("needs", "ready"): yield bad, {"words": "does not answer", "offers": offers, moment: "flood", "limit": 7}
        for size in ({"width": 0}, {"height": 0}, {"width": 16385}, {"height": 0xffffffff}, {"width": 0x40000000}):
            yield bad, {"words": "broke", "offers": offers, **size}
        yield bad, {"words": "too large", "offers": offers, "width": 16384, "height": 16384, "stride": 65536}
    for stride in (0, W * 4 - 4, W * 4 + 1, W * 4 + 4100, 0xfffffffc):
        yield bad, {"words": "broke", "offers": [*BASE, *OLD], "stride": stride}
    yield fine, {"offers": [*BASE, *OLD], "stride": W * 4 + 4096}
    yield fine, {"offers": [*BASE, *OLD], "low": True}
    yield bad, {"words": "wl_shm", "offers": [OUTPUT, *NEW]}
    yield bad, {"words": "a monitor", "offers": [SHM, *NEW]}
    yield bad, {"words": "ext-image-copy-capture or wlr-screencopy", "offers": BASE}
    yield bad, {"words": "too large", "offers": [SHM, *((i, "wl_output", 4) for i in range(20, 37)), *OLD]}
    yield bad, {"words": "broke", "offers": [*BASE, *OLD, (9, "wl_shm", 0)]}
    yield bad, {"words": "broke", "offers": [*BASE, *OLD], "files": 28}
    # Ready before a copy was asked for, and a session that ends.
    yield bad, {"words": "broke", "offers": [*BASE, *OLD], "needs": lambda d: message(d.frame, 2, 0, 0, 0)}
    yield bad, {"words": "could not take", "offers": [*BASE, *NEW], "needs": lambda d: message(d.session, 5)}
    # An odd size that is otherwise harmless, with the right answers after it.
    odd = lambda d: struct.pack("<II", d.registry, 10 << 16 | 1) + b"\0\0"
    yield bad, {"words": "broke", "sync2": odd, "then": ["sync2"]}
    yield bad, {"words": "broke", "turn": 8}
    yield bad, {"words": "broke", "monitor": "silent"}

def fuzz(seed):
    offers = [*BASE, *(NEW if seed % 2 else OLD)]
    code, said, _, seconds, problems = play({"offers": offers, "seed": seed})
    assert code in (0, 1) and seconds < 12, (seed, code, said, seconds)
    assert code == 0 or said.startswith("splat: "), (seed, said)
    return code

def main():
    with ThreadPoolExecutor(24) as pool:
        jobs = [(kind, rules, pool.submit(kind, **rules)) for kind, rules in cases()]
        wrong = [str(job.exception()) for _, _, job in jobs if job.exception()]
        print(len(jobs), "cases,", len(wrong), "wrong", *wrong[:8], sep="\n")
        if wrong: sys.exit(1)
        codes = list(pool.map(fuzz, range(seeds)))
    print(len(codes), "changed streams,", codes.count(0), "of them still gave a picture")
    print("ok")

if __name__ == "__main__": main()
