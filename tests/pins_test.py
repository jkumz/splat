"""Pinned pictures, driven by another X11 client. Usage: pins_test.py SHOT PIN_CHECK FOLDER [WM]. FOLDER is on
a real disk. Set XCLIP to the program of that name. WM is the window manager that runs, none by default. Set ONLY to run some tests."""
import ctypes, io, os, random, re, resource, signal, struct, subprocess, sys, time
import numpy as np
from PIL import Image
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
from xclient import Client
shot, check, folder = sys.argv[1:4]
wm = sys.argv[4] if len(sys.argv) > 4 else "none"
assert ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) == 0  # Orphans come to us.
c = Client()
B = 2
ESCAPE = 0xFF1B

def until(test, wait=4.0, what="nothing happened"):
    end = time.time() + wait
    while time.time() < end:
        r = test()
        if r:
            return r
        time.sleep(0.01)
    raise AssertionError(what() if callable(what) else what)

def atom(name):
    return struct.unpack_from("<I", c.call(16, 0, struct.pack("<Hxx", len(name)) + name.encode()), 8)[0]

def prop(w, name):
    try:
        r = c.call(20, 0, struct.pack("<IIIII", w, atom(name) if isinstance(name, str) else name, 0, 0, 999))
    except AssertionError:
        return b""
    bits, size = r[1], struct.unpack_from("<I", r, 16)[0]
    return r[32:32 + size * bits // 8]

def words(w, name):
    b = prop(w, name)
    return struct.unpack(f"<{len(b) // 4}I", b)

def tree(w=None):
    out = []
    try:
        r = c.call(15, 0, struct.pack("<I", w or c.root))
    except AssertionError:
        return out
    for k in struct.unpack_from(f"<{struct.unpack_from('<H', r, 16)[0]}I", r, 32):
        out += [k] + tree(k)
    return out

def pins():
    # A window that gets its frame while we look can be seen twice.
    return list(dict.fromkeys(w for w in tree() if prop(w, 39) == b"flameshot-pin"))

def place(w):
    """Corner on the desktop and size."""
    g = c.call(14, 0, struct.pack("<I", w))
    t = c.call(40, 0, struct.pack("<IIhh", w, c.root, 0, 0))
    return struct.unpack_from("<hh", t, 12) + struct.unpack_from("<HH", g, 16)

def screen():
    c.sync()
    return np.frombuffer(c.picture(), "u1").reshape(c.height, c.width, 4)[..., :3].copy()

def part(x, y, w, h):
    return screen()[y:y + h, x:x + w]

def processes(word="pins"):
    out = []
    for p in os.listdir("/proc"):
        if p.isdigit():
            try:
                a = open(f"/proc/{p}/cmdline", "rb").read().split(b"\0")
                if a[0] == b"splat" and a[1:2] == [word.encode()] and \
                        open(f"/proc/{p}/stat").read().rsplit(")", 1)[1].split()[0] != "Z":
                    if ours(int(p)):
                        out.append(int(p))
            except (FileNotFoundError, ProcessLookupError):
                pass
    return out

def ours(pid):
    while pid > 1:
        if pid == os.getpid():
            return True
        pid = int(open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[1])
    return False

def noise_window():
    """An ordinary window with a picture that is different everywhere."""
    w, h = 700, 500
    a = np.random.default_rng(5).integers(0, 256, (h, w, 4), "u1")
    a = np.repeat(np.repeat(a[::4, ::4], 4, 0), 4, 1)[:h, :w]
    pix, gc, win = c.new_id(), c.new_id(), c.new_id()
    c.send(53, 24, struct.pack("<IIHH", pix, c.root, w, h))
    c.send(55, 0, struct.pack("<III", gc, pix, 0))
    for y in range(0, h, 50):
        c.send(72, 2, struct.pack("<IIHHhhBBxx", pix, gc, w, 50, 0, y, 0, 24) + a[y:y + 50].tobytes())
    c.send(1, 0, struct.pack("<IIhhHHHHIIII", win, c.root, 60, 50, w, h, 0, 1, 0, 0x201, pix,
                             1 if wm == "none" else 0))
    c.send(18, 0, struct.pack("<IIIBxxxI", win, 39, 31, 8, 4) + b"typi")
    c.send(18, 0, struct.pack("<IIIBxxxI", win, 40, 41, 32, 18)
           + struct.pack("<18I", 1, 60, 50, w, h, *([0] * 13)))
    c.send(8, 0, struct.pack("<I", win))
    c.sync()
    time.sleep(0.7 if wm != "none" else 0.1)
    return win

def pin(x, y, w, h, *more):
    before = set(pins())
    p = subprocess.run([shot, "screen", "-n", "0", "--pin", "--region", f"{w}x{h}+{x}+{y}", *more],
                       capture_output=True, text=True, timeout=20)
    assert p.returncode == 0, p.stderr
    new = set(pins()) - before
    assert len(new) == 1, ("windows after success", len(new))
    return new.pop()

def shows(win, wanted, at=None):
    """The pin shows exactly these pixels, and its line is around them."""
    def look():
        x, y, w, h = place(win)
        if at and (x + B, y + B) != at:
            return False
        got = part(x + B, y + B, w - 2 * B, h - 2 * B)
        return got.shape == wanted.shape and (got == wanted).all()
    def why():
        x, y, w, h = place(win)
        got = part(x + B, y + B, w - 2 * B, h - 2 * B)
        Image.fromarray(got[..., ::-1]).save(f"{folder}/wrong.png")
        off = "size" if got.shape != wanted.shape else (got != wanted).any(2).sum()
        return ("wrong picture", (x, y, w, h), at, off)
    until(look, 3.0, why)

def end_all():
    for p in processes() + processes("hold"):
        os.kill(p, signal.SIGTERM)
    until(lambda: not processes() and not pins())
    # A compositor needs a moment to take them off the screen.
    until(lambda: (part(X, Y, 600, 400) == clean).all(), what="something stays on the screen")

def test_place():
    """The pixels are the captured ones, at the captured place, and closing ends the program."""
    for x, y, w, h in ((X + 40, Y + 30, 300, 200), (X + 200, Y + 100, 131, 67), (X + 5, Y + 5, 1, 1)):
        wanted = part(x, y, w, h)
        win = pin(x, y, w, h)
        shows(win, wanted, (x, y))
        def line():
            a = screen()
            return all(tuple(a[sy, sx]) in ((0x96, 0, 0x74), (0x32, 0, 0x27)) for sx, sy in (
                (x - 1, y + h // 2), (x + w, y + h // 3), (x + w // 3, y - 2), (x + w // 2, y + h + 1)))
        until(line, what="no line around the picture")
        c.move(x + 1, y + 1)
        c.click()
        c.sync()
        time.sleep(0.1)
        c.key(ESCAPE)
        until(lambda: not pins(), what="Escape did not close the pin")
        until(lambda: not processes(), what="the program did not end with its last pin")
        end_all()

def test_drag():
    x, y = X + 50, Y + 40
    wanted = part(x, y, 240, 160)
    win = pin(x, y, 240, 160)
    shows(win, wanted, (x, y))
    time.sleep(0.5)
    c.drag((x + 20, y + 20), *[(x + 20 + 5 * n, y + 20 + 3 * n) for n in range(1, 31)])
    shows(win, wanted, (x + 150, y + 90))
    # A quick click must not take the pointer along.
    c.move(x + 170, y + 110)
    c.click()
    c.move(x + 300, y + 300)
    c.sync()
    time.sleep(0.2)
    assert place(win)[:2] == (x + 150 - B, y + 90 - B), \
        ("the pin follows a free pointer", place(win), (x + 148, y + 88))
    r = c.call(26, 0, struct.pack("<IHBBIII", c.root, 0, 1, 1, 0, 0, 0))
    assert r[1] == 0, "somebody kept the pointer"
    c.send(27, 0, struct.pack("<I", 0))
    end_all()

def test_focus():
    """A new pin does not take what is being typed. A click gives it the keys."""
    typed = c.call(43, 0)
    typed = struct.unpack_from("<I", typed, 8)[0]
    x, y = X + 50, Y + 40
    win = pin(x, y, 240, 160)
    for _ in range(6):
        time.sleep(0.1)
        now = struct.unpack_from("<I", c.call(43, 0), 8)[0]
        assert now != win, "the pin took the focus"
        if wm != "none":
            assert atom("_NET_WM_STATE_DEMANDS_ATTENTION") not in words(win, "_NET_WM_STATE")
    c.move(x + 30, y + 30)
    c.click()
    c.sync()
    time.sleep(0.1)
    for key, share in (("5", 5), ("1", 1), ("0", 10)):
        c.key(key)
        want = 0xFFFFFFFF if share == 10 else 0xFFFFFFFF // 10 * share
        until(lambda: words(win, "_NET_WM_WINDOW_OPACITY") == (want,), what="opacity " + key)
    c.key("q", "control")
    until(lambda: not pins(), what="Ctrl+Q did not close the pin")
    end_all()

def ask(win, first, second=0):
    c.send(25, 0, struct.pack("<IIBBHIIIIIII", win, 0, 33, 32, 0, win, atom("WM_PROTOCOLS"), first,
                              second, win, 0, 0))
    c.sync()

def test_close():
    """The window manager closes one pin and leaves the other."""
    look_a, look_b = part(X + 20, Y + 20, 100, 100), part(X + 200, Y + 20, 100, 100)
    a, b = pin(X + 20, Y + 20, 100, 100), pin(X + 200, Y + 20, 100, 100)
    time.sleep(0.4)
    for w in (a, b):  # Elsewhere, so that we see the pins and not what is below them.
        x, y = place(w)[:2]
        c.drag((x + 30, y + 30), (x + 40, y + 100), (x + 50, y + 180))
        # A window manager holds the press back to raise the window. What follows within that
        # millisecond is merged by the server, which no hand can do.
        time.sleep(0.2)
    shows(a, look_a, (X + 40, Y + 170))
    shows(b, look_b, (X + 220, Y + 170))
    assert len(processes()) == 1, "one program for all pins"
    ask(a, atom("WM_DELETE_WINDOW"))
    until(lambda: pins() == [b], what="one closes")
    # The program that goes on takes new ones.
    pin(X + 20, Y + 300, 100, 50)
    assert len(processes()) == 1
    end_all()

def drawn(a, turns, steps, smooth=1):
    """What the pin must show, from the program that was compared with Pillow."""
    h, w = a.shape[:2]
    raw = np.zeros((h, w, 4), "u1")
    raw[..., :3] = a
    raw.tofile(f"{folder}/in.raw")
    W, H = (max(1, (s * (100 + 3 * steps) + 50) // 100) for s in (w, h))
    if turns % 2:
        W, H = H, W
    subprocess.run([check, f"{folder}/in.raw", str(w), str(h), folder, str(turns), str(W), str(H), str(smooth),
                    "128", "32", f"{folder}/out.raw"], check=True, capture_output=True)
    return np.fromfile(f"{folder}/out.raw", "u1").reshape(H, W, 4)[..., :3]

def test_zoom():
    """The wheel keeps the pixel under the pointer, and nothing drifts."""
    x, y = X + 150, Y + 120
    wanted = part(x, y, 230, 170)
    win = pin(x, y, 230, 170)
    time.sleep(0.6)
    px, py = x + 60, y + 50
    c.move(px, py)
    for up, steps in ((5, 5), (0, -10), (5, 0), (12, 12), (0, 0)):
        now = getattr(test_zoom, "now", 0)
        for _ in range(abs(steps - now)):
            c.click(4 if steps > now else 5)
        c.sync()
        test_zoom.now = steps
        shows(win, drawn(wanted, 0, steps))
        left, top = place(win)[:2]
        share = (100 + 3 * steps) / 100
        assert abs(left + B + 60 * share - px) <= 2 and abs(top + B + 50 * share - py) <= 2, \
            ("the pixel under the pointer moved", steps, left + B + 60 * share - px)
    end_all()

def test_turn():
    x, y = X + 60, Y + 60
    wanted = part(x, y, 150, 97)
    win = pin(x, y, 150, 97)
    time.sleep(0.5)
    c.move(x + 20, y + 20)
    c.click()
    c.sync()
    time.sleep(0.1)
    for key, turns in (("r", 1), ("r", 2), ("l", 1), ("r", 2), ("r", 3), ("r", 0)):
        c.key(key)
        shows(win, drawn(wanted, turns, 0))
    c.key("r")
    for _ in range(4):
        c.click(4)
    c.sync()
    shows(win, drawn(wanted, 1, 4))
    end_all()

def test_wild(seed=7):
    """Many turns of the wheel at once, turns and moves end where a direct way would."""
    chance = random.Random(seed)
    x, y = X + 160, Y + 130
    wanted = part(x, y, 201, 143)
    win = pin(x, y, 201, 143)
    time.sleep(0.5)
    c.move(x + 50, y + 50)
    c.click()
    c.sync()
    time.sleep(0.1)
    steps, turns = 0, 0
    for _ in range(12):
        for _ in range(chance.randrange(1, 15)):
            up = chance.random() < (0.35 if steps > 5 else 0.6)
            # The longest side stays at 100 pixels or more.
            if up or (201 * (100 + 3 * (steps - 1)) + 50) // 100 >= 100:
                steps += 1 if up else -1
            c.click(4 if up else 5)
            c.sync()
            time.sleep(chance.choice((0, 0, 0.01, 0.03)))
        time.sleep(0.15)
        left, top = place(win)[:2]
        c.move(left + 20, top + 20)
        c.click()
        c.key("r")
        turns = (turns + 1) % 4
        time.sleep(0.1)
    shows(win, drawn(wanted, turns, steps))
    end_all()

def test_expose():
    """What other windows covered comes back."""
    if wm not in ("none",):
        return
    x, y = X + 30, Y + 30
    wanted = part(x, y, 400, 300)
    win = pin(x, y, 400, 300)
    shows(win, wanted, (x, y))
    chance = random.Random(3)
    for n in range(30):
        w = c.new_id()
        c.send(1, 0, struct.pack("<IIhhHHHHIIII", w, c.root, x + chance.randrange(-50, 380),
                                 y + chance.randrange(-50, 280), chance.randrange(1, 300),
                                 chance.randrange(1, 200), 0, 1, 0, 0x202, 0x00FF00, 1))
        c.send(8, 0, struct.pack("<I", w))
        for _ in range(5):
            c.send(12, 0, struct.pack("<IHxxii", w, 3, x + chance.randrange(-50, 380),
                                      y + chance.randrange(-50, 280)))
        c.sync()
        c.destroy(w)
    shows(win, wanted, (x, y))
    end_all()

def test_limit():
    """The 33rd is refused in words, and its picture is in a file."""
    for n in range(32):
        pin(X + 10 * n, Y + 5 * n, 20, 20)
    p = subprocess.run([shot, "screen", "-n", "0", "--pin", "--region", f"50x50+{X}+{Y}"], capture_output=True,
                       text=True, timeout=20)
    assert p.returncode == 1 and "32 pictures are pinned already" in p.stderr, p.stderr
    path = re.search(r"It is in (.*\.png)", p.stderr).group(1)
    assert Image.open(path).size == (50, 50)
    os.unlink(path)
    assert len(pins()) == 32 and len(processes()) == 1
    end_all()

def test_late():
    """A program that hangs and wakes up later must not leave a second window."""
    first = pin(X + 20, Y + 20, 60, 60)
    old, = processes()
    os.kill(old, signal.SIGSTOP)
    second = pin(X + 200, Y + 20, 60, 60)
    os.kill(old, signal.SIGCONT)
    time.sleep(0.7)
    assert sorted(pins()) == sorted([first, second]), len(pins())
    end_all()

def test_broken_file():
    """Bytes changed on the disk are shown as grey and end nothing."""
    x, y = X + 10, Y + 10
    win = pin(x, y, 200, 130)
    pid, = processes()
    # Hidden from us as long as we are not root.
    names = [n for n in os.listdir(f"/proc/{pid}/fd")
             if "scratch" in os.readlink(f"/proc/{pid}/fd/{n}")]
    fd = os.open(f"/proc/{pid}/fd/{names[0]}", os.O_WRONLY)
    os.pwrite(fd, b"x", 100)
    os.close(fd)
    w = c.cover()
    c.destroy(w)
    def grey():
        a = part(x, y, 200, 130)
        return (a[:64, :64] == 128).all() and not (a[64:, :] == 128).all()
    if wm == "none":
        until(grey, what="a damaged tile must be grey")
    assert pins() == [win]
    end_all()

DOWN, UP, ENTER = 0xFF54, 0xFF52, 0xFF0D
ENTRIES = ["copy", "save", "right", "left", "more", "less", "close"]

def menu():
    """Our popup: a window on the root that no window manager handles, with a menu's type."""
    kind = atom("_NET_WM_WINDOW_TYPE_POPUP_MENU")
    ours = {w >> 21 for w in pins()}
    return [w for w in tree() if w >> 21 in ours and words(w, "_NET_WM_WINDOW_TYPE") == (kind,)]

def open_menu(win):
    """Opens the menu and returns its place, once it is painted."""
    x, y, w, h = place(win)
    c.move(x + min(30, w // 2), y + min(30, h // 2))
    c.click(3)
    c.sync()
    until(menu, what="no menu")
    m = place(menu()[0])
    until(lambda: (part(m[0] + 1, m[1] + 1, m[2] - 2, 2) == 0xF6).all(),
          what=lambda: Image.fromarray(screen()[..., ::-1]).save(f"{folder}/wrong.png") or ("menu not painted", m))
    return m

def choose(win, entry):
    """By mouse. Rows are 24 pixels, with a line of 9 after the second and the sixth."""
    m = open_menu(win)
    n = ENTRIES.index(entry)
    c.move(m[0] + 40, m[1] + 4 + 24 * n + 9 * ((n > 1) + (n > 5)) + 12)
    c.click()
    c.sync()
    until(lambda: not menu(), what="the menu stays")

def saved():
    return set(os.listdir(pictures))

def pasted():
    p = subprocess.run([os.environ["XCLIP"], "-o", "-selection", "clipboard", "-t", "image/png"],
                       capture_output=True, timeout=5)
    return p.stdout

def decoded(data):
    return np.asarray(Image.open(io.BytesIO(data)).convert("RGB"))[..., ::-1]

def line_colour(win):
    x, y, w, h = place(win)
    return tuple(int(v) for v in screen()[y + h // 2, x])

def free():
    """Nobody holds the pointer or the keyboard."""
    r = c.call(26, 0, struct.pack("<IHBBIII", c.root, 0, 1, 1, 0, 0, 0))[1]
    c.send(27, 0, struct.pack("<I", 0))
    return r == 0 and c.grab()

def test_menu():
    """Mouse and keys. It is on the monitor everywhere, has all input, and gives it back."""
    x, y = X + 50, Y + 40
    wanted = part(x, y, 150, 97)
    win = pin(x, y, 150, 97)
    time.sleep(0.5)
    m = open_menu(win)
    assert not free(), "the menu does not hold the input"
    c.key(ESCAPE)
    until(lambda: not menu(), what="Escape did not close the menu")
    assert pins() == [win] and free()
    # Outside: the pin must not move, and what is below hears nothing.
    c.send(2, 0, struct.pack("<III", win0, 0x800, 0x0C))
    m = open_menu(win)
    c.heard.clear()
    before = place(win)
    c.drag((X + 420, Y + 330), (X + 430, Y + 350), (X + 440, Y + 360))
    until(lambda: not menu(), what="a click outside did not close the menu")
    c.sync()
    assert [e for e in c.heard if e[0] & 127 == 4] == [], "the click went on to the window below"
    c.send(2, 0, struct.pack("<III", win0, 0x800, 0))
    assert place(win) == before and pins() == [win] and free()
    for entry, turns in (("right", 1), ("right", 2), ("left", 1), ("left", 0)):
        choose(win, entry)
        shows(win, drawn(wanted, turns, 0))
    for entry, tenths in (("more", 10), ("less", 9), ("less", 8), ("more", 9), ("more", 10)):
        choose(win, entry)
        want = 0xFFFFFFFF if tenths == 10 else 0xFFFFFFFF // 10 * tenths
        until(lambda: words(win, "_NET_WM_WINDOW_OPACITY") == (want,), what=("opacity", tenths))
    # Press, move to an entry, let go.
    x, y = place(win)[:2]
    c.move(x + 20, y + 20)
    c.press(3)
    c.sync()
    m = place(until(menu)[0])
    c.move(m[0] + 40, m[1] + 4 + 48 + 9 + 12)
    c.release(3)
    c.sync()
    shows(win, drawn(wanted, 1, 0))
    # Up from nothing is the last one, which closes the pin.
    open_menu(win)
    c.key(UP)
    c.key(ENTER)
    until(lambda: not pins() and not menu(), what="Close did not close")
    until(free, what="the input is still held")
    end_all()

def test_menu_edges():
    """The menu lies on the monitor when the pin is in a corner."""
    if wm != "none":
        return
    for x, y in ((0, 0), (c.width - 60, 0), (0, c.height - 60), (c.width - 60, c.height - 60)):
        win = pin(x, y, 60, 60)
        l, t, w, h = place(win)
        c.move(min(max(x + 58 * (x > 0), 0), c.width - 1), min(max(y + 58 * (y > 0), 0), c.height - 1))
        c.click(3)
        c.sync()
        m = place(until(menu)[0])
        assert m[0] >= 0 and m[1] >= 0 and m[0] + m[2] <= c.width and m[1] + m[3] <= c.height, m
        time.sleep(0.05)
        assert pins() == [win] and menu(), "the opening click chose something"
        c.key(ESCAPE)
        until(lambda: not menu())
        end_all()

def test_menu_lost():
    """The pin goes while its menu is open, or another program has the keyboard."""
    a, b = pin(X + 20, Y + 20, 100, 100), pin(X + 300, Y + 200, 100, 100)
    time.sleep(0.5)
    open_menu(a)
    ask(a, atom("WM_DELETE_WINDOW"))
    until(lambda: pins() == [b] and not menu(), what="the menu outlives its pin")
    assert free()
    assert c.call(31, 1, struct.pack("<IIBB", c.root, 0, 1, 1))[1] == 0
    choose(b, "close")
    c.send(32, 0, struct.pack("<I", 0))
    until(lambda: not pins())
    end_all()

def test_pack():
    """Copy and save give the turned picture in its own size, whatever the zoom."""
    x, y = X + 50, Y + 40
    wanted = part(x, y, 330, 201)
    win = pin(x, y, 330, 201)
    time.sleep(0.5)
    for turns in range(4):
        want = np.rot90(wanted, -turns)
        before = saved()
        choose(win, "save")
        until(lambda: line_colour(win) == (0x4A, 0x9E, 0x1E), what="nothing says that it is saved")
        name, = saved() - before
        assert (decoded(open(f"{pictures}/{name}", "rb").read()) == want).all(), ("saved", turns)
        until(lambda: line_colour(win) != (0x4A, 0x9E, 0x1E), what="the line stays green")
        choose(win, "copy")
        until(lambda: line_colour(win) == (0x4A, 0x9E, 0x1E), what="nothing says that it is copied")
        assert (decoded(pasted()) == want).all(), ("copied", turns)
        choose(win, "right")
        c.click(4)
    # Closed at once: the copy is still made.
    pin2 = pin(X, Y, 60, 40)
    time.sleep(0.4)
    choose(pin2, "copy")
    choose(pin2, "close")
    until(lambda: len(pasted()) and decoded(pasted()).shape == (40, 60, 3), what="the copy was lost")
    until(lambda: not processes("pack"), what="a program stays")
    end_all()

def test_pack_fails():
    """The line turns red, no broken file stays, and the pin does."""
    win = pin(X + 10, Y + 10, 200, 130)
    pid, = processes()
    time.sleep(0.4)
    names = [n for n in os.listdir(f"/proc/{pid}/fd") if "scratch" in os.readlink(f"/proc/{pid}/fd/{n}")]
    fd = os.open(f"/proc/{pid}/fd/{names[0]}", os.O_WRONLY)
    os.pwrite(fd, b"x", 100)
    os.close(fd)
    before = saved()
    for entry in ("save", "copy"):
        choose(win, entry)
        until(lambda: line_colour(win) == (0x14, 0x14, 0xD0), what="nothing says that it failed")
        assert saved() == before, "a broken file"
        time.sleep(0.2)
    assert pins() == [win]
    end_all()

def test_private():
    """The file of a pin shows nothing of the picture, and nobody else can open the program."""
    x, y = X + 10, Y + 10
    wanted = part(x, y, 300, 200)
    pin(x, y, 300, 200)
    pid, = processes()
    names = [n for n in os.listdir(f"/proc/{pid}/fd") if "scratch" in os.readlink(f"/proc/{pid}/fd/{n}")]
    data = open(f"/proc/{pid}/fd/{names[0]}", "rb").read()
    rgb = wanted.reshape(-1, 3)
    for k in range(0, len(rgb) - 1, 997):
        for order in ((0, 1, 2), (2, 1, 0)):
            one = bytes(rgb[k][list(order)])
            for last in (b"\0", b"\xff"):
                assert (one + last) * 2 not in data, "readable pixels on the disk"
    assert len(set(data[:16384])) == 256 and len(data) == 20 * (len(data) // 20)
    assert os.stat(f"/proc/{pid}/fd/{names[0]}").st_nlink == 0, "the file has a name"
    end_all()

def test_killed():
    """After a crash the next pin starts a new program."""
    pin(X + 10, Y + 10, 100, 100)
    for p in processes():
        os.kill(p, signal.SIGKILL)
    until(lambda: not processes() and not pins())
    win = pin(X + 10, Y + 10, 100, 100)
    assert pins() == [win]
    end_all()

def test_full():
    """No room for the picture: no window, and the smaller PNG is saved."""
    before = saved()
    def small():
        resource.setrlimit(resource.RLIMIT_FSIZE, (300_000, 300_000))
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    p = subprocess.run([shot, "screen", "-n", "0", "--pin", "--region", f"300x200+{X}+{Y}"], preexec_fn=small,
                       restore_signals=False, capture_output=True, text=True, timeout=20)
    name, = saved() - before
    assert p.returncode == 1 and "could not be pinned. It is in" in p.stderr and name in p.stderr, p.stderr
    assert Image.open(f"{pictures}/{name}").size == (300, 200)
    assert not pins() and not processes()

def test_rough():
    """The setting for zoom without smoothing."""
    path = os.environ["XDG_CONFIG_HOME"] + "/flameshot/flameshot.ini"
    old = open(path).read()
    open(path, "w").write(old + "antialiasingPinZoom=false\n")
    x, y = X + 50, Y + 40
    wanted = part(x, y, 230, 170)
    win = pin(x, y, 230, 170)
    open(path, "w").write(old)
    time.sleep(0.5)
    c.move(x + 20, y + 20)
    c.click(4)
    c.click(4)
    c.sync()
    shows(win, drawn(wanted, 0, 2, 0))
    end_all()

def drawing(*args):
    """The selector, opened over the whole screen, with an area selected and settled."""
    p = subprocess.Popen([shot, "gui", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    until(lambda: p.poll() is not None or not free(), what="the selector does not open")
    time.sleep(0.3)
    c.drag((X + 200, Y + 150), (X + 300, Y + 200), (X + 420, Y + 270))
    time.sleep(0.4)
    return p

def test_button():
    """The Pin button pins what was drawn. If the options say what to do, Enter does it."""
    wanted = part(X + 200, Y + 150, 221, 121)
    for args in ((), ("-c",)):
        p = drawing(*args)
        if args:
            c.key(ENTER)
        else:
            c.move(X + 175, Y + 251)  # The last of the ring around the selection.
            c.click()
            c.sync()
        out, err = p.communicate(timeout=10)
        assert p.returncode == 0 and out == b"", (args, p.returncode, err)
        if args:
            assert (decoded(pasted()) == wanted).all() and not pins()
        else:
            win, = pins()
            shows(win, wanted, (X + 200, Y + 150))
        end_all()

def test_gui():
    """`gui --pin` with each other way out."""
    wanted = part(X + 200, Y + 150, 221, 121)
    path = os.path.abspath(f"{folder}/one.png")
    for args in ((), ("-c",), ("-r",), ("-g",), ("-p", path), ("-c", "-g", "-p", path)):
        if os.path.exists(path):
            os.unlink(path)
        p = drawing("--pin", *args)
        c.key(ENTER)
        out, err = p.communicate(timeout=10)
        assert p.returncode == 0, (args, err)
        win, = pins()
        shows(win, wanted, (X + 200, Y + 150))
        lines = [] if "-r" in args else out.decode().splitlines()
        assert lines == (["221x121+%d+%d" % (X + 200, Y + 150)] if "-g" in args else []) \
            + ([path] if "-p" in args else []), (args, lines)
        if "-r" in args:
            assert (decoded(out) == wanted).all()
        if "-p" in args:
            assert (decoded(open(path, "rb").read()) == wanted).all()
        if "-c" in args:
            assert (decoded(pasted()) == wanted).all()
        end_all()

pictures = os.path.abspath(f"{folder}/pictures")
os.makedirs(pictures, exist_ok=True)
os.makedirs(f"{folder}/config/flameshot", exist_ok=True)
with open(f"{folder}/config/flameshot/flameshot.ini", "w") as f:
    f.write(f"[General]\nsavePath={pictures}\n")
os.environ["XDG_CONFIG_HOME"] = os.path.abspath(f"{folder}/config")
win0 = noise_window()
X, Y = place(win0)[:2]
X, Y = max(X, 0) + 20, max(Y, 0) + 20
clean = part(X, Y, 600, 400)
only = os.environ.get("ONLY", "").split()
try:
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not only or name[5:] in only):
            start = time.time()
            test()
            print(f"{wm}: {name[5:]} {time.time() - start:.1f} s", flush=True)
    print("ok")
finally:
    for p in processes() + processes("hold"):
        os.kill(p, signal.SIGTERM)
