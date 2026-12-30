"""The program that stays, on Wayland: one of a kind, keeps the clipboard, passes it on.
Usage: way_resident_test.py SHOT CRYPTO_PATH [ROUNDS]. SWAY as in wayland_rig.py."""
import fcntl, io, os, random, re, signal, socket, struct, subprocess, sys, threading, time
import numpy
from PIL import Image
import way_clip_test as base
from way_clip_test import Board, ends, paste, picture, rounds, shot, start
from wayland_rig import sway
from wclient import Client
ESCAPE = 0xFF1B
BUSLESS = {"SPLAT_STATS": "1", "DBUS_SESSION_BUS_ADDRESS": "unix:path=/none"}

def until(test, wait=4.0, what="nothing happened"):
    end = time.time() + wait
    while not test():
        assert time.time() < end, what() if callable(what) else what
        time.sleep(0.005)

def words_of(pid):
    try: return open(f"/proc/{pid}/cmdline", "rb").read().split(b"\0")[1:-1]
    except OSError: return []

def children(pid): return [int(p) for p in open(f"/proc/{pid}/task/{pid}/children").read().split()]
def holders(): return [p for p in children(os.getpid()) if words_of(p) == [b"hold"]]

def end_holders():
    for p in holders(): os.kill(p, signal.SIGTERM); os.waitpid(p, 0)

def lock_file(): return os.path.join(os.environ["XDG_RUNTIME_DIR"], "shot-wayland-1.lock")

class Resident:
    def __init__(self, *more, wait=True, env=BUSLESS):
        self.log = os.path.join(os.environ["XDG_RUNTIME_DIR"], f"log{random.random()}")
        self.p = subprocess.Popen([shot, *more], stderr=open(self.log, "w"), env={**os.environ, **env})
        if wait: until(self.is_there, what=self.said)

    def said(self): return open(self.log).read()
    def files(self): return len(os.listdir(f"/proc/{self.p.pid}/fd"))

    def is_there(self):
        assert self.p.poll() is None, (self.p.returncode, self.said())
        return socket_named(self.p.pid) and open(f"/proc/{self.p.pid}/wchan").read().find("poll") >= 0

    def end(self, code=0):
        self.p.send_signal(signal.SIGTERM)
        assert self.p.wait(8) == code, self.said()
        assert "allocations=0" in self.said(), self.said()

def socket_named(pid):
    """The name in the first slot of the lock file, if this program listens there."""
    try: name = open(lock_file(), "rb").read(38)
    except OSError: return None
    if len(name) < 38: return None
    listening = open("/proc/net/unix").read()
    return name.decode("latin1") if name.decode("latin1") in listening else None

def full(width=60, code=0, wait=10):
    p = subprocess.run([shot, "full", "-c", "--region", f"{width}x40+0+0"], stderr=subprocess.PIPE, timeout=wait)
    assert p.returncode == code, p

def width(data): return Image.open(io.BytesIO(data)).width

def test_single():
    r = Resident()
    second = subprocess.run([shot], stderr=subprocess.PIPE, timeout=3)
    assert second.returncode == 0 and b"already running" in second.stderr, second
    assert "gui" in Resident_said("--hotkey", "Print", first=r), "the hotkey was not explained"
    r.end()
    # Eight at once, however WAYLAND_DISPLAY is written: one stays. Killed, stopped, and again.
    path = os.path.join(os.environ["XDG_RUNTIME_DIR"], "wayland-1")
    for n in range(rounds):
        many = [subprocess.Popen([shot], stderr=subprocess.DEVNULL,
                                 env={**os.environ, **BUSLESS, "WAYLAND_DISPLAY": path if i % 2 else "wayland-1"})
                for i in range(8)]
        until(lambda: sum(p.poll() is None for p in many) == 1, what=lambda: [p.poll() for p in many])
        full(50 + n)
        assert not holders() and width(paste()) == 50 + n, n
        winner = next(p for p in many if p.poll() is None)
        winner.kill(); winner.wait()
    print(f"one resident out of 8, {rounds} times, killed each time")

def Resident_said(*words, first):
    first.end()
    r = Resident(*words)
    first.p = r.p
    return r.said()

def test_lock_file():
    r = Resident()
    good = open(lock_file(), "rb").read()
    assert os.stat(lock_file()).st_mode & 0o7777 == 0o1600
    # Nobody else is asked, whatever the file says, and the copy still works.
    for junk in (b"", b"@", b"@shot-" + b"g" * 32, b"@shot-" + b"0" * 32, b"/" + b"a" * 37, b"\0" * 38, b"\xff" * 38, b"@shot-" + b"0" * 31 + b"\n"):
        with open(lock_file(), "r+b") as f: f.truncate(0); f.write(junk)
        full(33)
        assert len(holders()) == 1 and width(paste()) == 33, junk
        end_holders()
    with open(lock_file(), "r+b") as f: f.write(good)
    full(34)
    assert not holders()
    # The file is removed: the next resident makes a new one, and only that one is asked.
    os.unlink(lock_file())
    other = Resident()
    full(35)
    assert not holders()
    os.unlink(lock_file())
    other.end(); r.end()
    end_holders()
    # Something else is in its place, or there is no place at all.
    os.mkdir(lock_file())
    p = subprocess.run([shot], stderr=subprocess.PIPE, timeout=3)
    assert p.returncode == 1 and b"XDG_RUNTIME_DIR" in p.stderr, p
    full(36)
    assert len(holders()) == 1 and width(paste()) == 36
    os.rmdir(lock_file())
    victim = lock_file() + ".victim"
    open(victim, "w").close()
    os.symlink(victim, lock_file())
    assert subprocess.run([shot], stderr=subprocess.PIPE, timeout=3).returncode == 1, "followed a link"
    assert os.path.getsize(victim) == 0
    os.unlink(lock_file())
    # A child must not keep the lock.
    end_holders()
    r = Resident()
    full(37)
    r.end()
    until(lambda: len(holders()) == 1)
    r = Resident()
    r.p.kill(); r.p.wait()
    r = Resident()
    r.end()
    end_holders()
    print("lock file: 8 kinds of junk, removed twice, a folder and a link in its place, no child keeps it")

def test_passed_on():
    """The resident ends, and nobody notices: no history sees a change, no reader loses a byte."""
    chance = random.Random(3)
    board.sync()
    for n in range(rounds):
        r = Resident()
        full(100 + n)
        whole = paste()
        board.sync()
        changes = len(board.changes)
        readers = []
        for _ in range(n % 4):
            ours, theirs = os.pipe()
            board.request(theirs); os.close(theirs)
            readers.append(ours)
        board.sync()
        r.p.send_signal(signal.SIGTERM)
        for _ in range(3):
            time.sleep(chance.random() * 0.004)
            ours, theirs = os.pipe()
            board.request(theirs); os.close(theirs); board.sync()
            readers.append(ours)
        for one in readers:
            with os.fdopen(one, "rb") as file: assert file.read() == whole, ("a reader lost its picture", n)
        assert r.p.wait(8) == 0
        assert len(holders()) == 1, holders()
        assert board.get() == whole and board.get() == whole
        assert len(board.changes) == changes, "the clipboard changed while it was passed on"
        base.copy("x")
        until(lambda: not holders() or not reap(), what="the holder did not notice that somebody else copied")
    print(f"{rounds} times passed on with up to 6 readers, no change to see")

def reap():
    try:
        while os.waitpid(-1, os.WNOHANG)[0]: pass
    except ChildProcessError: pass
    return holders()

def test_quit_race():
    """Somebody else copies, or we do, in the moment when the resident quits. The last one wins."""
    chance = random.Random(4)
    for n in range(rounds * 2):
        r = Resident()
        full(100 + n)
        r.p.send_signal(signal.SIGTERM)
        time.sleep(chance.random() * 0.012)
        if n % 2:
            base.copy(f"words {n}")
            assert r.p.wait(8) == 0
            time.sleep(0.05)
            assert paste("text/plain") == f"words {n}".encode(), ("an old picture came back", n)
        else:
            full(300 + n)
            assert r.p.wait(8) == 0
            time.sleep(0.05)
            assert width(paste()) == 300 + n, ("an old picture came back", n)
        base.copy("x")
        until(lambda: not reap(), what="more than one holder")
    print(f"{rounds * 2} copies while the resident quits, the last one always wins")

def test_stuck():
    r = Resident()
    full(70)
    os.kill(r.p.pid, signal.SIGSTOP)
    begun = time.time()
    full(71)
    assert time.time() - begun < 4 and len(holders()) == 1 and width(paste()) == 71
    os.kill(r.p.pid, signal.SIGCONT)
    time.sleep(0.3)
    # It finds the packet, but nobody waits for the answer. The picture is the same one.
    assert width(paste()) == 71
    full(72)
    assert width(paste()) == 72
    until(lambda: not reap())
    # A guest that says nothing keeps others waiting for a second, not for ever.
    guest = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    guest.connect("\0" + socket_named(r.p.pid)[1:])
    full(73)
    assert width(paste()) == 73 and not holders()
    board.sync()
    for n in range(5):
        ours, theirs = os.pipe()
        board.request(theirs); os.close(theirs); board.sync()
        time.sleep(0.02); os.close(ours); time.sleep(0.02)
    assert width(paste()) == 73, "a reader that went away ended the resident"
    r.end()
    end_holders()
    # A reader that stopped keeps it busy after it passed the clipboard on. Only the holder may
    # still listen then, or one of them misses what the other one read.
    for n in range(rounds):
        r = Resident()
        # Large enough that it does not fit into a pipe.
        link = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        link.connect("\0" + socket_named(r.p.pid)[1:])
        assert base.sealed.offer(link, picture(300_000)) == b"Y"
        link.close()
        ours, theirs = os.pipe()
        board.sync(); fcntl.fcntl(ours, 1031, 4096)
        board.request(theirs); os.close(theirs); board.sync()
        time.sleep(0.05)
        r.p.send_signal(signal.SIGTERM)
        until(lambda: any(words_of(p) == [b"hold"] for p in children(r.p.pid)))
        holder = next(p for p in children(r.p.pid) if words_of(p) == [b"hold"])
        time.sleep(0.05)
        assert r.p.poll() is None, "the reader did not keep it busy"
        base.copy("x")
        until(lambda: not words_of(holder), what="the holder never heard that somebody else copied")
        os.close(ours)
        assert r.p.wait(8) == 0
    print("a stopped resident and a silent guest hold up a copy for 2 s at most")

def test_selectors():
    x = Client()
    def select():
        p = subprocess.Popen([shot, "gui"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        until(lambda: not x.grab() or p.poll() is not None, 8)
        return p
    first = select()
    assert first.poll() is None
    time.sleep(0.2)
    second = subprocess.run([shot, "gui"], capture_output=True, timeout=5)
    assert second.returncode == 3 and b"open already" in second.stderr, second
    assert subprocess.run([shot, "full", "-r"], capture_output=True, timeout=5).returncode == 0
    x.key(ESCAPE)
    assert first.wait(5) == 2
    # Killed, the next one opens. Stopped, it is in the way until it is killed.
    first = select(); first.kill(); first.wait()
    until(x.grab)
    first = select()
    time.sleep(0.2)
    x.key(ESCAPE)
    assert first.wait(5) == 2
    # Two at once: exactly one opens.
    for _ in range(rounds):
        both = [subprocess.Popen([shot, "gui"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for _ in range(2)]
        until(lambda: sorted(str(p.poll()) for p in both) == ["3", "None"], what=lambda: [p.poll() for p in both])
        one = next(p for p in both if p.poll() is None)
        until(lambda: not x.grab(), 8)
        one.terminate(); one.wait()
        until(x.grab)
    # The picture is still being written when the next selector opens, and it is not in the next picture.
    print(f"{rounds} pairs of selectors, one opens each time")
    r = Resident()
    for n in range(3):
        p = select()
        time.sleep(0.3)
        x.key(ord("a"), "control"); time.sleep(0.1); x.key(ord("c"), "control")
        assert p.wait(8) == 0, p.stderr.read()
        image = Image.open(io.BytesIO(paste()))
        assert image.size == (x.width, x.height) and not holders()
        # The wall is what the picture shows, and nothing of our own.
        screen = numpy.frombuffer(x.picture(), numpy.uint8).reshape(x.height, x.width, 4)[..., 2::-1]
        assert (numpy.asarray(image.convert("RGB")) == screen).all()
    r.end()
    end_holders()
    print("copied from the selector: the resident has it, and it shows the desktop")

def test_steady(count=100):
    r = Resident()
    for n in range(3): full(400)
    paste()
    time.sleep(0.3)
    before, files = base.rest(r.p), r.files()
    for n in range(count):
        full(100 + n)
        if n % 5 == 0: assert width(paste()) == 100 + n
    time.sleep(0.3)
    after = base.rest(r.p)
    print(f"resident: {before} KiB of its own, {after} KiB after {count} copies, {files} open files")
    assert after <= before + 8 and r.files() == files and after < 512
    r.end()
    end_holders()

def test_desktop_ends(program):
    r = Resident()
    full(80)
    board.socket.close()
    program.terminate(); program.wait(10)
    assert r.p.wait(3) == 1 and "the desktop ended" in r.said(), r.said()
    assert not holders()
    print("ends with the desktop")

if __name__ == "__main__":
    only = os.environ.get("ONLY")
    with sway(["output * resolution 800x600 bg #203040 solid_color"]) as program:
        board = Board()
        for test in (test_single, test_lock_file, test_passed_on, test_quit_race, test_stuck, test_selectors, test_steady):
            if not only or only in test.__name__: test()
        if not only or only in "test_desktop_ends": test_desktop_ends(program)
