"""The program that stays, driven by another X11 client, looked at through /proc.
Usage: resident_test.py SHOT CRYPTO_PATH XCLIP [ROUNDS] [SEED]. Needs DISPLAY without a window
manager, and xmodmap and setxkbmap."""
import ctypes, os, random, shutil, signal, struct, subprocess, sys, tempfile, time
shot, crypto, xclip = sys.argv[1:4]
rounds = int(sys.argv[4]) if len(sys.argv) > 4 else 40
sys.path[:0] = [crypto, os.path.dirname(os.path.abspath(__file__))]
from xclient import Client
folder = tempfile.mkdtemp()
PRINT, ESCAPE, CONTROL, SHIFT, ALT, SUPER, CAPS, NUM = (0xFF61, 0xFF1B, 0xFFE3, 0xFFE1, 0xFFE9,
                                                       0xFFEB, 0xFFE5, 0xFF7F)
# Holders whose parent ended come to us, so that we can count and stop them.
assert ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) == 0
c = Client()

def until(test, wait=3.0, what="nothing happened"):
    end = time.time() + wait
    while time.time() < end:
        if test():
            return
        time.sleep(0.01)
    assert False, what

def children(pid):
    with open(f"/proc/{pid}/task/{pid}/children") as f:
        return [int(p) for p in f.read().split()]

def words(pid):
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return f.read().split(b"\0")[1:-1]
    except (FileNotFoundError, ProcessLookupError):
        return []

def status(pid, name):
    with open(f"/proc/{pid}/status") as f:
        return next(l.split()[1] for l in f if l.startswith(name + ":"))

def private(pid):
    with open(f"/proc/{pid}/smaps_rollup") as f:
        return sum(int(l.split()[1]) for l in f if l.startswith("Private_Dirty"))

def grabbed():
    """A selector has the keyboard."""
    r = c.call(31, 0, struct.pack("<IIBBxx", c.root, 0, 1, 1))
    if r[1] == 0:
        c.send(32, 0, struct.pack("<I", 0))
        c.sync()
    return r[1] == 1

def tap(symbol, *mods, hold=0.0):
    """A negative symbol is a key number."""
    code = c.codes[symbol] if symbol > 0 else -symbol
    for m in mods:
        c.fake(2, c.codes[m])
    c.fake(2, code)
    c.sync()
    time.sleep(hold)
    c.fake(3, code)
    for m in reversed(mods):
        c.fake(3, c.codes[m])
    c.sync()

def lock_captures(on):
    """With the lock in our hands every capture ends at once with a message, so the messages
    count the starts."""
    atom = struct.unpack_from("<I", c.call(16, 0, struct.pack("<Hxx", 13) + b"_SHOT_CAPTURE"), 8)
    c.send(22, 0, struct.pack("<III", c.window if on else 0, atom[0], 0))
    c.sync()

class Resident:
    def __init__(self, *args, program=shot, expect=True):
        self.path = os.path.join(folder, "log")
        self.log = open(self.path, "w")
        self.p = subprocess.Popen([program, *args], stderr=self.log, stdout=self.log)
        if expect:
            until(lambda: self.is_idle(), what="did not start: " + self.said())
            time.sleep(0.15)

    def is_idle(self):
        with open(f"/proc/{self.p.pid}/wchan") as f:
            return f.read().startswith(("do_sys_poll", "do_poll", "poll_"))\
                or status(self.p.pid, "State") == "S"

    def said(self):
        with open(self.path) as f:
            return f.read()

    def starts(self):
        return self.said().count("a selector is open already")

    def selecting(self):
        return children(self.p.pid) and grabbed()

    def open(self):
        tap(PRINT)
        until(self.selecting, what="the hotkey did not open a selector: " + self.said())
        return children(self.p.pid)[0]

    def is_ready(self):
        assert self.p.poll() is None, ("the resident ended", self.p.poll(), self.said())
        return not children(self.p.pid)

    def end(self):
        self.p.send_signal(signal.SIGTERM)
        code = self.p.wait(8)
        assert code == 0, (code, self.said())

def make_window():
    w = c.new_id()
    c.send(1, 0, struct.pack("<IIhhHHHHIII", w, c.root, 0, 0, 1, 1, 0, 2, 0, 0x800, 0x400000))
    c.sync()
    return w

def pasted(target="image/png"):
    p = subprocess.run([xclip, "-o", "-selection", "clipboard", "-t", target], timeout=8,
                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return p.stdout

def holders():
    return [p for p in children(os.getpid()) if words(p) == [b"hold"]]

def copy_all():
    """In an open selector: everything, to the clipboard."""
    tap(ord("a"), CONTROL)
    time.sleep(0.1)
    tap(ord("c"), CONTROL)

def test_options():
    for args in (["--hotkey"], ["--hotkey", "S"], ["--hotkey", "Shift+S"], ["--hotkey", ""],
                 ["--hotkey", "Ctrl+"], ["--hotkey", "Hyper+F1"], ["--hotkey", "F36"],
                 ["--hotkey", "Ctrl++"], ["--hotkey", "code:7"], ["--hotkey", "Print", "gui"],
                 ["resident"], ["--what"], [""]):
        p = subprocess.run([shot, *args], timeout=3, stderr=subprocess.PIPE)
        assert p.returncode == 1 and p.stderr, (args, p)
    bad = subprocess.run([shot], timeout=3, stderr=subprocess.PIPE, env={"DISPLAY": ":987"})
    assert bad.returncode == 1 and b"X11" in bad.stderr, bad
    r = Resident()
    second = subprocess.run([shot], timeout=3, stderr=subprocess.PIPE)
    assert second.returncode == 0 and b"already running" in second.stderr
    assert r.is_ready()
    r.end()
    print("options: 13 wrong ones refused, no display said, a second copy steps back")

def test_keys():
    lock_captures(True)
    count = 0
    for chord, key, mods, wrong in (
            ("Print", PRINT, (), (PRINT, SHIFT)), ("ctrl+SHIFT+s", ord("s"), (CONTROL, SHIFT),
            (ord("s"), CONTROL)), ("Alt+Print", PRINT, (ALT,), (PRINT,)),
            ("Super+F9", 0xFFC6, (SUPER,), (0xFFC6,)), ("Ctrl+1", ord("1"), (CONTROL,),
            (ord("1"), ALT)), (f"code:{c.codes[0xFF13]}", 0xFF13, (), (PRINT,))):
        r = Resident("--hotkey", chord)
        n = 0
        for locks in ((), (CAPS,), (NUM,), (CAPS, NUM)):
            for k in locks:
                tap(k)
            tap(key, *mods)
            n += 1
            until(lambda: r.starts() == n and r.is_ready(), what=(chord, locks, r.said()))
            tap(*wrong)
            for k in locks:
                tap(k)
        time.sleep(0.2)
        assert r.starts() == n, (chord, "too many starts", r.said())
        count += n
        r.end()
    r = Resident("--hotkey", "none")
    tap(PRINT)
    time.sleep(0.2)
    assert r.starts() == 0
    r.end()
    # Holding the key makes the server repeat it.
    r = Resident()
    for n, hold in ((1, 0.05), (2, 3.0)):
        tap(PRINT, hold=hold)
        time.sleep(0.2)
        assert r.starts() == n, ("holding the key", hold, r.starts())
    # Print moves to F12's place, and later away from this keyboard.
    old, new = c.codes[PRINT], c.codes[0xFFC9]
    subprocess.run(["xmodmap", "-e", f"keycode {new} = Print", "-e", f"keycode {old} = F12"],
                   check=True)
    time.sleep(0.4)
    tap(-old)
    tap(0xFFC9)
    time.sleep(0.2)
    assert r.starts() == 3, ("moved key", r.said())
    names = subprocess.run(["xmodmap", "-pke"], stdout=subprocess.PIPE, text=True).stdout
    other = [int(l.split()[1]) for l in names.splitlines() if " Print" in l]
    assert len(other) == 2, "this keyboard has two Print keys"
    for n, code in enumerate(other):
        tap(-code)
        time.sleep(0.2)
        assert r.starts() == 4 + n, ("second Print key", r.said())
    subprocess.run(["xmodmap", *(w for k in other for w in ("-e", f"keycode {k} = F12"))],
                   check=True)
    until(lambda: "does not have the key" in r.said(), what="a missing key was not told")
    subprocess.run(["setxkbmap", "de"], check=True, stderr=subprocess.DEVNULL)
    time.sleep(0.5)
    c.codes = c.read_codes()
    tap(PRINT)
    until(lambda: r.starts() == 6, what=("German layout", r.said()))
    subprocess.run(["setxkbmap", "us"], check=True, stderr=subprocess.DEVNULL)
    time.sleep(0.5)
    c.codes = c.read_codes()
    r.end()
    lock_captures(False)
    print(f"keys: {count} presses with locks, one start while held, moved keys followed")

def grab_key(code, state, on=True):
    if on:
        c.send(33, 0, struct.pack("<IHBBBxxx", c.root, state, code, 1, 1))
    else:
        c.send(34, code, struct.pack("<IHxx", c.root, state))
    c.sync()

def test_taken():
    for state in (0, 2, 0x8000):
        grab_key(c.codes[PRINT], state)
        r = Resident()
        until(lambda: "already used" in r.said(), what=("a taken key was not told", state))
        assert r.said().count("already used") == 1
        # No grab of ours may be left. Ours would refuse this one.
        for s in range(256):
            if s != state:
                grab_key(c.codes[PRINT], s)
        r.end()
        grab_key(c.codes[PRINT], 0x8000, on=False)
        for s in range(256):
            grab_key(c.codes[PRINT], s, on=False)
    # A menu that has the whole keyboard gets the key itself.
    r = Resident()
    assert c.call(31, 0, struct.pack("<IIBBxx", c.root, 0, 1, 1))[1] == 0
    tap(PRINT)
    time.sleep(0.3)
    assert r.is_ready()
    c.send(32, 0, struct.pack("<I", 0))
    c.sync()
    r.open()
    tap(ESCAPE)
    until(r.is_ready)
    r.end()
    print("a taken hotkey is told once and left alone, an open menu keeps the key")

def test_children():
    r = Resident()
    child = r.open()
    assert words(child) == [b"gui", b"--tell"]
    fds = sorted(int(f) for f in os.listdir(f"/proc/{child}/fd"))
    links = [os.readlink(f"/proc/{child}/fd/{f}") for f in fds]
    assert not any("signalfd" in l for l in links), links
    for name in ("SigBlk", "SigIgn"):
        assert int(status(child, name), 16) == 0, (name, status(child, name))
    tap(ESCAPE)
    until(r.is_ready)
    # The selector gets the keyboard while the key is still down.
    c.fake(2, c.codes[PRINT])
    until(r.selecting, 1.0, "the hotkey keeps the keyboard")
    c.fake(3, c.codes[PRINT])
    # Each way to end, then the next capture works.
    tap(ESCAPE)
    until(r.is_ready)
    os.kill(r.open(), signal.SIGKILL)
    until(lambda: r.is_ready() and "unexpectedly" in r.said(), what="a killed capture")
    assert not grabbed()
    child = r.open()
    os.kill(child, signal.SIGSTOP)
    time.sleep(1.0)
    assert children(r.p.pid) == [child], "killed too soon"
    until(r.is_ready, 3.0, "a stopped capture holds the input for ever")
    assert not grabbed()
    child = r.open()
    os.kill(child, signal.SIGSTOP)
    time.sleep(0.5)
    os.kill(child, signal.SIGCONT)
    time.sleep(2.5)
    assert children(r.p.pid) == [child], "a capture that went on was killed"
    tap(ESCAPE)
    until(r.is_ready)
    # The command line gets a clear answer while a selector is open, and the other way round.
    r.open()
    p = subprocess.run([shot, "gui"], timeout=3, stderr=subprocess.PIPE)
    assert p.returncode == 3, p
    tap(ESCAPE)
    until(r.is_ready)
    # Ending the resident ends its selector.
    child = r.open()
    r.end()
    assert not os.path.exists(f"/proc/{child}") and not grabbed()
    print("a capture may end, die, stop, go on, and the next one works")

def test_replaced():
    program = os.path.join(folder, "shot")
    shutil.copy(shot, program)
    r = Resident(program=program)
    os.unlink(program)
    r.open()
    tap(ESCAPE)
    until(r.is_ready)
    r.end()
    print("a removed program file does not matter")

def test_pictures():
    r = Resident()
    r.open()
    copy_all()
    until(r.is_ready, 5.0)
    first = pasted()
    assert first.startswith(b"\x89PNG") and not holders(), "the resident did not take the picture"
    # A capture that dies or is cancelled leaves the old picture alone.
    r.open()
    tap(ESCAPE)
    until(r.is_ready)
    os.kill(r.open(), signal.SIGKILL)
    until(r.is_ready)
    assert pasted() == first
    # A connection that says nothing blocks the next one for a second, not for ever.
    import socket
    name = struct.unpack_from("<I", c.call(16, 0, struct.pack("<Hxx", 14) + b"_SHOT_RESIDENT"), 8)
    window = struct.unpack_from("<I", c.call(23, 0, struct.pack("<I", name[0])), 8)[0]
    a = c.call(20, 0, struct.pack("<IIIII", window, name[0], 0, 0, 64))
    address = a[32:32 + struct.unpack_from("<I", a, 16)[0]]
    assert address.startswith(b"@shot-") and len(address) == 38, address
    quiet = [socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) for _ in range(1)]
    for s in quiet:
        s.connect(b"\0" + address[1:])
    r.open()
    tap(ord("a"), CONTROL)
    time.sleep(0.1)
    c.drag((300, 300), (400, 380))
    time.sleep(0.1)
    copy_all()
    until(r.is_ready, 8.0)
    time.sleep(0.2)
    second = pasted()
    assert second.startswith(b"\x89PNG") and not holders(), "a silent guest kept others out"
    for s in quiet:
        s.close()
    for h in holders():
        os.kill(h, signal.SIGTERM)
    # The picture outlives the resident.
    r.open()
    copy_all()
    until(r.is_ready, 5.0)
    last = pasted()
    r.end()
    until(lambda: len(holders()) == 1, what="nobody holds the clipboard")
    assert pasted() == last
    # And a new resident takes over with the next copy.
    r = Resident()
    r.open()
    copy_all()
    until(lambda: r.is_ready() and not holders(), 5.0, "the holder did not end")
    assert pasted().startswith(b"\x89PNG")
    # A quiet end when the clipboard belongs to somebody else.
    subprocess.run([xclip, "-selection", "clipboard"], input=b"text", check=True)
    r.end()
    assert not holders() and pasted("STRING") == b"text"
    print("pictures go to the resident, survive it, and nobody else's is touched")

def test_quit_race(seed=2):
    """The resident quits while the command line copies. A copy that reported success is what
    everybody pastes afterwards, never the resident's older picture."""
    chance = random.Random(seed)
    sizes = []
    for n in range(rounds):
        r = Resident()
        r.open()
        copy_all()
        until(r.is_ready, 5.0)
        width = 100 + n
        p = subprocess.Popen([shot, "full", "-c", "--region", f"{width}x50+0+0"])
        time.sleep(chance.random() * 0.03)
        r.p.send_signal(signal.SIGTERM)
        assert p.wait(10) == 0 and r.p.wait(8) == 0
        # The older picture may still be on its way to a holder of its own.
        time.sleep(0.03)
        got = struct.unpack(">I", pasted()[16:20])[0]
        assert got == width, ("an old picture came back", n, got, width)
        assert len(holders()) == 1, "one of them must have given up"
        for h in holders():
            os.kill(h, signal.SIGTERM)
        until(lambda: not holders())
    print(f"{rounds} copies while the resident quits, the new picture always wins")

def width_of_paste():
    return struct.unpack(">I", pasted()[16:20])[0]

def end_holders():
    for h in holders():
        os.kill(h, signal.SIGTERM)
    until(lambda: not holders())

def with_old_picture():
    r = Resident()
    r.open()
    copy_all()
    until(r.is_ready, 5.0)
    return r

def test_private():
    """What a real capture left on the disk for the clipboard cannot be read there."""
    r = with_old_picture()
    image = pasted()
    raw = b""
    for n in os.listdir(f"/proc/{r.p.pid}/fd"):
        path = f"/proc/{r.p.pid}/fd/{n}"
        if "deleted" in os.readlink(path) and os.path.isfile(path):
            with open(path, "rb") as f:
                raw += f.read()
    assert b"IHDR" in image and len(raw) >= len(image)
    pieces = [image[i:i + 16] for i in range(0, len(image) - 16, 997)]
    assert not any(p in raw for p in pieces if len(set(p)) > 4) and b"IHDR" not in raw
    r.end()
    end_holders()
    print(f"none of {len(pieces)} pieces of the picture found on the disk")

def test_quit_slow():
    """A stopped capture keeps the leaving resident busy. A copy made now must outlive it."""
    r = with_old_picture()
    child = r.open()
    os.kill(child, signal.SIGSTOP)
    r.p.send_signal(signal.SIGTERM)
    time.sleep(0.3)
    p = subprocess.run([shot, "full", "-c", "--region", "77x50+0+0"], timeout=10)
    assert p.returncode == 0 and r.p.poll() is None, "the copy came too late to test this"
    assert r.p.wait(8) == 0
    assert width_of_paste() == 77, "the copy ended with the resident"
    end_holders()
    print("a copy to a leaving resident survives it")

def test_quit_late_holder():
    """The holder of the old picture is held up until a newer picture was copied."""
    hits = 0
    for n in range(8):
        r = with_old_picture()
        r.p.send_signal(signal.SIGTERM)
        late = []
        end = time.monotonic() + 2.0
        while not late and time.monotonic() < end:
            late = children(r.p.pid)
        if not late:
            assert r.p.wait(8) == 0
            end_holders()
            continue
        os.kill(late[0], signal.SIGSTOP)
        p = subprocess.run([shot, "full", "-c", "--region", f"{90 + n}x50+0+0"], timeout=10)
        os.kill(late[0], signal.SIGCONT)
        assert p.returncode == 0 and r.p.wait(8) == 0
        time.sleep(0.1)
        hits += 1
        assert width_of_paste() == 90 + n, "the old picture pushed out the new one"
        end_holders()
    assert hits >= 4, ("the holder was never caught in time", hits)
    print(f"{hits} holders held up, the newer picture stays")

def test_two_captures():
    """Two captures at random times: never two selectors, and the display is free afterwards."""
    chance = random.Random(4)
    refused = 0
    for n in range(rounds):
        programs = []
        for _ in range(2):
            programs.append(subprocess.Popen([shot, "gui"], stderr=subprocess.DEVNULL,
                                             stdout=subprocess.DEVNULL))
            time.sleep(chance.random() * 0.02)
        until(lambda: sum(p.poll() is None for p in programs) == 1 and grabbed(),
              what=f"round {n}: not exactly one selector")
        codes = [p.poll() for p in programs]
        assert 3 in codes, codes
        refused += 1
        next(p for p in programs if p.poll() is None).send_signal(
            chance.choice([signal.SIGTERM, signal.SIGKILL]))
        for p in programs:
            p.wait(5)
        until(lambda: not grabbed(), what="the display stayed locked")
    print(f"{rounds} pairs of captures, {refused} times the second was refused")

def test_again():
    """A press while a capture is only writing starts the next one, a double press does not."""
    for wait, more in ((0.0, False), (1.2, True)):
        r = Resident()
        tap(PRINT)
        until(lambda: children(r.p.pid))
        child = children(r.p.pid)[0]
        # Stopped before it has the keyboard, it cannot get the second press itself.
        os.kill(child, signal.SIGSTOP)
        assert not grabbed(), "the capture was faster than the test"
        time.sleep(wait)
        tap(PRINT)
        time.sleep(0.05)
        assert children(r.p.pid) == [child], "two captures at once"
        os.kill(child, signal.SIGCONT)
        until(r.selecting)
        tap(ESCAPE)
        time.sleep(0.4)
        assert bool(children(r.p.pid)) == more, (wait, children(r.p.pid))
        r.end()
    print("a double press starts one capture, a late press starts the next")

def test_steady(seed=1):
    """Many captures leave the memory, the descriptors and the process list as they were."""
    chance = random.Random(seed)
    r = Resident()
    trace = os.path.join(folder, "trace")
    for _ in range(3):
        r.open()
        copy_all()
        until(r.is_ready, 5.0)
    os.sync()
    before, files = private(r.p.pid), len(os.listdir(f"/proc/{r.p.pid}/fd"))
    s = subprocess.Popen(["strace", "-o", trace, "-e", "trace=brk,mmap,mremap", "-p",
                          str(r.p.pid)], stderr=subprocess.DEVNULL)
    time.sleep(0.5)
    ends = [0, 0, 0, 0]
    for _ in range(rounds):
        child = r.open()
        way = chance.randrange(4)
        ends[way] += 1
        if way == 0:
            tap(ESCAPE)
        elif way == 1:
            copy_all()
        elif way == 2:
            time.sleep(chance.random() * 0.05)
            os.kill(child, signal.SIGKILL)
        else:
            copy_all()
            time.sleep(chance.random() * 0.1)
            try:
                os.kill(child, signal.SIGKILL)
            except ProcessLookupError:
                pass
        until(r.is_ready, 5.0)
        if chance.random() < 0.3:
            assert pasted().endswith(b"IEND\xaeB`\x82"), "half a picture"
    time.sleep(0.3)
    s.send_signal(signal.SIGINT)
    s.wait()
    after = private(r.p.pid)
    assert after <= before + 16, ("memory grew", before, after)
    assert len(os.listdir(f"/proc/{r.p.pid}/fd")) <= files + 1, "descriptors leak"
    with open(trace) as f:
        calls = [l for l in f if l.startswith(("brk", "mremap")) or l.startswith("mmap")
                 and "MAP_STACK" not in l]
    assert not calls, ("memory was asked for", calls[:3])
    r.end()
    for h in holders():
        os.kill(h, signal.SIGTERM)
    print(f"{rounds} captures, ends {ends}: {before} KiB before, {after} KiB after")

c.window = make_window()
only = os.environ.get("ONLY")
try:
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not only or only == name):
            test()
    print("ok")
finally:
    for h in holders():
        os.kill(h, signal.SIGTERM)
    shutil.rmtree(folder)
