"""The clipboard owner against a compositor of ours that is strict about the rules, and that refuses, lies, stops
or floods. Usage: way_clip_hostile_test.py SHOT SEEDS CRYPTO_PATH"""
import array, os, random, select, signal, socket, struct, subprocess, sys, tempfile, threading, time, traceback
from concurrent.futures import ThreadPoolExecutor
shot, seeds = sys.argv[1], int(sys.argv[2])
sys.path[:0] = [sys.argv[3]]
import sealed
import way_hostile_test as base
from way_hostile_test import message

SEAT, NEW, OLD = (7, "wl_seat", 9), (8, "ext_data_control_manager_v1", 1), (9, "zwlr_data_control_manager_v1", 2)
ENDS = {"device": 1, NEW[1]: 2, OLD[1]: 2, "offer": 1}
DATA = b"\x89PNG\r\n\x1a\n" + random.Random(1).randbytes(300_000)
THEIRS = 0xFF000000

class Desk(base.Desk):
    def __init__(self, link, rules):
        super().__init__(link, rules)
        self.source, self.owned, self.count, self.device = None, False, 0, None
        self.lock = threading.Lock()

    def send(self, data):
        with self.lock: super().send(data)

    def offer(self, *types):
        """Announces somebody's clipboard, in the lowest free number like libwayland."""
        number = next(n for n in range(THEIRS, THEIRS + 99) if n not in self.objects)
        self.objects[number] = "offer"
        return message(self.device, 0, number) + b"".join(message(number, 0, t) for t in types), number

    def selected(self, *types):
        data, number = self.offer(*types)
        return data + message(self.device, 1, number)

    def make(self, number, kind):
        # The rule that real servers enforce, for numbers that may be used again.
        assert number not in self.objects and number <= self.highest + 1, (number, kind)
        self.highest = max(self.highest, number)
        self.objects[number] = kind

    def gone(self, number, request=None):
        if self.objects[number] in ENDS: assert request == ENDS[self.objects[number]], (self.objects[number], request)
        del self.objects[number]
        if number < THEIRS and self.moment("delete"): self.send(message(1, 1, number))

    def on(self, target, request, body):
        kind, field = self.objects[target], lambda i: struct.unpack_from("<I", body, i * 4)[0]
        if request == ENDS.get(kind): self.gone(target, request)
        elif kind == "display" or kind == "registry": super().on(target, request, body)
        elif kind in (NEW[1], OLD[1]) and request == 0: self.make(field(0), "tender"); self.source = field(0)
        elif kind in (NEW[1], OLD[1]):
            assert self.objects[field(1)] == "wl_seat"
            self.make(field(0), "device"); self.device = field(0)
            if self.moment("device"):
                self.send(self.selected("text/plain", "TEXT") if self.rules.get("before", 1) else message(self.device, 1, 0))
        elif kind == "tender":
            assert request == 0 and body[4:13] == b"image/png", body
        elif kind == "device":
            assert request == 0 and field(0) == self.source
            if not self.moment("claim"): return
            self.owned = True
            self.send(self.selected("image/png"))
        else: raise AssertionError((kind, request))

    def ask(self, kind="image/png", count=1):
        """Somebody pastes. Gives the reading ends."""
        ours = []
        for _ in range(count):
            end, theirs = os.pipe()
            with self.lock:
                self.link.sendmsg([message(self.source, 0, kind)], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, struct.pack("i", theirs))])
            os.close(theirs)
            ours.append(end)
        return ours

def read(end):
    with os.fdopen(end, "rb", 0) as file:
        got = b""
        while True:
            if not select.select([file], [], [], 6)[0]: return b"stuck"
            part = file.read(1 << 20)
            if not part: return got
            got += part

class Session:
    """A holder on a desktop with these rules."""
    def __init__(self, rules):
        self.folder = tempfile.TemporaryDirectory()
        path = self.folder.name
        door = socket.socket(socket.AF_UNIX)
        door.bind(path + "/wayland-0")
        door.listen()
        self.problems, self.desk = [], None
        def serve():
            link = door.accept()[0]
            self.desk = desk = Desk(link, {"offers": [SEAT, NEW], **rules})
            try: desk.run()
            except (EOFError, ConnectionError, BrokenPipeError): pass
            except Exception as problem:
                self.problems.append(repr(problem))
                if "TRACE" in os.environ: traceback.print_exc()
            link.close()
            door.close()
        self.thread = threading.Thread(target=serve, daemon=True)
        self.thread.start()
        self.holder, connection = sealed.holder(shot, {"WAYLAND_DISPLAY": "wayland-0", "XDG_RUNTIME_DIR": path, "PATH": os.environ["PATH"]})
        begun = time.time()
        self.answer = sealed.offer(connection, DATA)
        self.seconds = time.time() - begun
        connection.close()

    def ended(self, code=0, wait=3):
        got = self.holder.wait(wait)
        self.thread.join(3)
        assert got == code and not self.problems, (got, self.problems, self.holder.stderr.read())
        self.holder.stderr.close()
        self.folder.cleanup()

def fine(act=None, **rules):
    s = Session(rules)
    assert s.answer == b"Y", (rules, s.answer, s.problems, s.holder.poll())
    assert read(s.desk.ask()[0]) == DATA, (rules, s.problems)
    # Only the picture is left, and nothing of what was there before.
    assert "seed" in rules or sorted(set(s.desk.objects.values())) == ["display", "registry", "tender", "wl_seat"], s.desk.objects
    if act: act(s)
    try: s.desk.send(message(s.desk.source, 1))
    except OSError: assert act == twice
    s.ended()

def refused(limit=2, **rules):
    s = Session(rules)
    assert s.answer == b"N" and s.seconds < limit, (rules, s.answer, s.seconds, s.problems)
    s.ended(1)

def nine(s):
    ends = s.desk.ask(count=20)
    got = [read(end) for end in ends]
    assert set(got) <= {DATA, b""} and got.count(DATA) >= 8, [len(g) for g in got]

def odd_types(s):
    for kind in ("image/pn", "image/pngx", "", "image/png;" + "x" * 3000): assert read(s.desk.ask(kind)[0]) == b"", kind

def twice(s): s.desk.send(message(s.desk.source, 1) * 2)

def halves(s):
    """One event in two pieces, with the pipe in front."""
    end, theirs = os.pipe()
    data = message(s.desk.source, 0, "image/png")
    s.desk.link.sendmsg([data[:7]], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, struct.pack("i", theirs))])
    os.close(theirs)
    time.sleep(0.2)
    s.desk.link.sendall(data[7:])
    assert read(end) == DATA

def late_words(s):
    """Events for things that are long gone, and new offers nobody asked for."""
    s.desk.link.sendall(message(THEIRS, 0, "x") + message(THEIRS + 31, 0, "x") + message(s.desk.registry, 0, 99, "wl_output", 4) + message(s.desk.registry, 1, 99))
    assert read(s.desk.ask()[0]) == DATA


def early(desk):
    """Somebody pastes before we know that the clipboard is ours."""
    desk.ends = desk.ask(count=3)
    return desk.selected("image/png")

def early_ends(s): assert [read(end) for end in s.desk.ends] == [DATA] * 3


def passed(cut, pause):
    """The resident quits in the middle of an event. The connection goes to a holder, and with it
    what the desktop sent meanwhile."""
    with tempfile.TemporaryDirectory() as path:
        door = socket.socket(socket.AF_UNIX)
        door.bind(path + "/wayland-0")
        door.listen()
        desks, problems = [], []
        def serve(desk):
            try: desk.run()
            except (EOFError, ConnectionError): pass
            except Exception as problem: problems.append(repr(problem))
            desk.over = True
            desk.link.close()
        def accept():
            while True:
                try: link = door.accept()[0]
                except OSError: return
                desks.append(Desk(link, {"offers": [SEAT, NEW]}))
                threading.Thread(target=serve, args=[desks[-1]], daemon=True).start()
        threading.Thread(target=accept, daemon=True).start()
        env = {"WAYLAND_DISPLAY": "wayland-0", "XDG_RUNTIME_DIR": path, "PATH": os.environ["PATH"], "HOME": path, "DBUS_SESSION_BUS_ADDRESS": "unix:path=/none"}
        resident = subprocess.Popen([shot], env=env, stderr=subprocess.PIPE)
        lock, end = path + "/shot-wayland-0.lock", time.time() + 3
        while not os.path.exists(lock) or os.path.getsize(lock) < 38: assert time.time() < end; time.sleep(0.01)
        link = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        link.connect("\0" + open(lock).read(38)[1:])
        assert sealed.offer(link, DATA) == b"Y"
        desk = next(d for d in desks if d.owned)
        while "callback" in desk.objects.values(): time.sleep(0.001)
        with desk.lock: before = list(desk.objects.items())
        ours, theirs = os.pipe()
        data = message(desk.source, 0, "image/png")
        if cut: desk.link.sendmsg([data[:cut]], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, struct.pack("i", theirs))])
        time.sleep(0.05)
        resident.send_signal(signal.SIGTERM)
        time.sleep(pause)
        rest = data[cut:]
        if cut: desk.link.sendall(rest)
        else: desk.link.sendmsg([rest], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, struct.pack("i", theirs))])
        os.close(theirs)
        got = read(ours)
        assert got == DATA, ("a reader lost the picture", len(got), got[:9], problems, hasattr(desk, "over"))
        assert resident.wait(5) == 0
        assert all(read(e) == DATA for e in desk.ask(count=3)), "the holder does not serve"
        assert list(desk.objects.items()) == before and not problems and not hasattr(desk, "over"), (problems, before, desk.objects, hasattr(desk, "over"))
        # The holder must also understand answers to what the resident did.
        old = 40 if desk.source != 40 else 41
        desk.send(message(1, 1, old) + message(old, 0, 1) + message(desk.registry, 1, 5))
        assert read(desk.ask()[0]) == DATA, "stumbles over the first program's objects"
        desk.send(message(desk.source, 1))
        end = time.time() + 3
        while not hasattr(desk, "over"): assert time.time() < end, "the holder stays"; time.sleep(0.01)
        door.close()
        resident.stderr.close()

def cases():
    for cut in (0, 1, 4, 8, 23):
        for pause in (0.0, 0.002, 0.005, 0.01, 0.1): yield passed, {"cut": cut, "pause": pause}
    yield fine, {}
    yield fine, {"split": 1}
    yield fine, {"offers": [SEAT, OLD]}
    yield fine, {"offers": [OLD, NEW, SEAT, (11, "wl_seat", 5)]}
    yield fine, {"offers": [*((i, "zz_" + "x" * (i % 90), 9) for i in range(20, 500)), SEAT, NEW]}
    yield fine, {"before": 0}
    yield fine, {"claim": lambda d: d.selected("text/plain") + d.selected("TEXT") + d.selected("image/png")}
    yield fine, {"claim": lambda d: b"".join(d.selected("text/plain") for _ in range(30)) + d.selected("image/png")}
    yield fine, {"device": lambda d: (lambda a, b: a[0] + message(d.device, 3, a[1]) + b)(d.offer("x"), d.selected("y"))}
    yield fine, {"device": lambda d: (lambda a: a[0] + message(d.device, 1, a[1]) + message(d.device, 3, a[1]))(d.offer("x"))}
    yield fine, {"claim": early, "act": early_ends}
    for act in (nine, odd_types, twice, halves, late_words): yield fine, {"act": act}
    # It says nothing, it takes it back, or somebody else was faster.
    yield refused, {"claim": "silent"}
    yield refused, {"claim": lambda d: d.selected("image/png") + message(d.source, 1)}
    yield refused, {"claim": lambda d: message(d.source, 1) * 2}
    yield refused, {"claim": lambda d: message(d.device, 1, 0)}
    yield refused, {"claim": lambda d: message(d.device, 2)}
    yield refused, {"offers": [NEW]}
    yield refused, {"offers": [SEAT]}
    yield refused, {"offers": [SEAT, NEW, (12, "wl_seat", 0)]}
    broken = [b"\1\0\0\0\0\0\4\0", b"\1\0\0\0\0\0\xff\xff", message(63, 0), message(64, 0), message(70000, 0), message(THEIRS + 32, 0),
              message(1, 1, 1), message(1, 1, 2), message(1, 0, 1, 2, "no"), message(0, 0)]
    for moment in ("device", "claim", "sync1", "sync2", "sync3"):
        yield refused, {moment: "close"}
        yield refused, {moment: "silent", "limit": 7} if moment.startswith("sync") else {"claim": "silent"}
        for data in broken: yield refused, {moment: data}
    for data in (lambda d: message(d.device, 1, THEIRS + 9), lambda d: message(d.device, 0, 5), lambda d: message(d.device, 0, THEIRS + 32),
                 lambda d: message(d.device, 0), lambda d: message(d.source, 0, "image/png"), lambda d: message(d.source, 0, 900)):
        yield refused, {"claim": data}
    for data in broken: yield ends_, {"data": data}
    yield ends_, {"data": None}

def ends_(data):
    s = Session({})
    assert s.answer == b"Y"
    ends = s.desk.ask(count=3)
    time.sleep(0.05)
    if data: s.desk.link.sendall(data)
    else: s.desk.link.shutdown(socket.SHUT_RDWR)
    assert [read(end) for end in ends] == [DATA] * 3, data
    s.ended()

def fuzz(seed):
    """Changed bytes: any answer is right, but it must end, and never send half a picture."""
    s = Session({"seed": seed})
    if s.answer == b"Y":
        try:
            ends = s.desk.ask(count=2)
            s.desk.send(message(s.desk.source, 1))
            for end in ends: assert read(end) in (DATA, b""), seed
        except OSError: pass
    try: s.desk.link.shutdown(socket.SHUT_RDWR)
    except OSError: pass
    code = s.holder.wait(14)
    assert code in (0, 1), (seed, code, s.holder.stderr.read())
    s.holder.stderr.close()
    s.folder.cleanup()

def run(job):
    act, values = job
    try: act(**values)
    except BaseException: return f"{act.__name__} {values}: {traceback.format_exc(limit=-2)}"

if __name__ == "__main__":
    jobs = [*cases(), *((fuzz, {"seed": i}) for i in range(1, seeds + 1))]
    with ThreadPoolExecutor(8) as pool: wrong = [w for w in pool.map(run, jobs) if w]
    for one in wrong[:12]: print(one)
    print(f"{len(jobs) - seeds} cases and {seeds} changed streams, {len(wrong)} wrong")
    sys.exit(bool(wrong))
