"""The interactive selector on a real server. Usage: selector_test.py SHOT REPLAY WORK PIL_PATH
[SEED ROUNDS]. Needs DISPLAY, and a Python that can load numpy and PIL from PIL_PATH.

Oracles: the desktop before the selector opened, the same screen after everything was painted
again, and `replay`, which paints a script of annotations."""
import os, random, struct, subprocess, sys, time
shot, replay, work, pil = sys.argv[1:5]
seed = int(sys.argv[5]) if len(sys.argv) > 5 else 1
rounds = int(sys.argv[6]) if len(sys.argv) > 6 else 12
sys.path[:0] = [pil, os.path.dirname(os.path.abspath(__file__))]
import numpy as np
from PIL import Image
WAYLAND = "WAYLAND_DISPLAY" in os.environ
if WAYLAND:
    from wclient import Client
else:
    from xclient import Client
os.makedirs(work, exist_ok=True)
os.environ["XDG_CACHE_HOME"] = os.path.abspath(work)
for name in os.listdir(work):
    if name.endswith(".png"):
        os.remove(f"{work}/{name}")
# DUMP=FOLDER keeps the desktop and what random use shows, WALL=FOLDER shows and wants the same.
dump, wall = os.environ.get("DUMP"), os.environ.get("WALL")
x = Client([np.load(f"{wall}/desktop.npy")[..., [2, 1, 0, 0]].tobytes()]) if wall else Client()
W, H = x.width, x.height
ESCAPE, ENTER, LEFT, UP, RIGHT, DOWN = 0xFF1B, 0xFF0D, 0xFF51, 0xFF52, 0xFF53, 0xFF54
BACKSPACE = 0xFF08

def screen():
    a = np.frombuffer(x.picture(), np.uint8).reshape(H, W, 4)
    return a[:, :, 2::-1].copy()

def settled(limit=5.0):
    """The screen once it has stopped changing."""
    x.sync()
    end = time.time() + limit
    last = screen()
    same = 0
    while time.time() < end:
        time.sleep(0.04)
        now = screen()
        same = same + 1 if np.array_equal(now, last) else 0
        last = now
        if same == 3:
            return now
    raise AssertionError("the screen does not settle")

def wait_for(done, what, limit=8.0):
    end = time.time() + limit
    while not done():
        assert time.time() < end, what
        time.sleep(0.03)

def start(*args):
    p = subprocess.Popen([shot, "gui", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    wait_for(lambda: not x.grab(), "the selector never took the input")
    settled()
    return p

def end(p, code):
    out, err = p.communicate(timeout=10)
    assert p.returncode == code, (p.returncode, err)
    wait_for(x.grab, "the input is still held", 1.0)
    return out

def monitors():
    if WAYLAND:
        return [(left, 0, left + one.upright()[0], one.upright()[1]) for left, one in zip(x.lefts, x.monitors)]
    r = subprocess.run(["xrandr", "--listmonitors"], text=True, stdout=subprocess.PIPE,
                       stderr=subprocess.DEVNULL)
    if r.returncode != 0:
        # The server has no RandR, so there is one monitor.
        return [(0, 0, W, H)]
    text = r.stdout
    found = []
    for line in text.splitlines()[1:]:
        size, left, top = line.split()[2].split("+")
        w, h = (int(v.split("/")[0]) for v in size.split("x"))
        found.append((int(left), int(top), int(left) + w, int(top) + h))
    return found

MONITORS = monitors()
# MONITOR=INDEX is where the pointer starts.
first_one = int(os.environ.get("MONITOR", 0))
MONITORS = MONITORS[first_one:] + MONITORS[:first_one]
mx, my, mr, mb = MONITORS[0]
seen = np.zeros((H, W), bool)
for m in MONITORS:
    seen[m[1]:m[3], m[0]:m[2]] = True

def crop(a, box):
    return a[box[1]:box[3], box[0]:box[2]]

def load(path):
    with Image.open(path) as im:
        assert im.mode == "RGB", im.mode
        return np.asarray(im).copy()

def equal(a, b, what, off=0):
    """`off` is how much a colour may differ: Wayland's compositor darkens, and rounds in its own way."""
    assert a.shape == b.shape, (what, a.shape, b.shape)
    bad = np.argwhere((np.abs(a.astype(np.int16) - b) > off).any(axis=2))
    if len(bad):
        Image.fromarray(a).save(f"{work}/bad-a.png")
        Image.fromarray(b).save(f"{work}/bad-b.png")
        raise AssertionError((what, len(bad), "pixels, from", bad.min(0), "to", bad.max(0)))

desktop = settled()
if wall:
    # At an odd scale the desktop has no place for the last pixels.
    kept = (0, 0, W, H) if all(s == 1 for s in x.scales) else (0, 0, W - 2, H - 2)
    equal(crop(desktop, kept), crop(np.load(f"{wall}/desktop.npy"), kept), "the wall itself")
dimmed = (desktop.astype(np.uint16) * 65 >> 8).astype(np.uint8)

def check_opening():
    x.move(mx + 5, my + 5)
    p = start("-p", work)
    now = screen()
    help_box = ((mx + mr) // 2 - 260, (my + mb) // 2 - 120, (mx + mr) // 2 + 260,
                (my + mb) // 2 + 120)
    here = np.zeros((H, W), bool)
    here[my:mb, mx:mr] = True
    here[help_box[1]:help_box[3], help_box[0]:help_box[2]] = False
    at = np.argwhere(here & (np.abs(now.astype(np.int16) - dimmed) > WAYLAND).any(axis=2))
    assert not len(at), ("the monitor is not dimmed", len(at), "pixels, from", at.min(0), "to", at.max(0))
    for m in MONITORS[1:]:
        equal(crop(now, m), crop(desktop, m), "another monitor")
    x.key(ESCAPE)
    end(p, 2)
    equal(settled(), desktop, "the desktop after cancelling")
    print("ok opening, dimming, cancelling")

def check_selection():
    a, b = (mx + 200, my + 150), (mx + 640, my + 420)
    box = (a[0], a[1], b[0] + 1, b[1] + 1)
    out = f"{work}/plain.png"
    p = start("-p", out, "-g")
    x.drag(a, (a[0] + 9, a[1] + 3), b)
    now = settled()
    inner = (box[0] + 8, box[1] + 8, box[2] - 8, box[3] - 40)
    equal(crop(now, inner), crop(desktop, inner), "inside the selection")
    above = (mx, my, mr, box[1] - 10)
    equal(crop(now, above), crop(dimmed, above), "above the selection", WAYLAND)
    x.key(ENTER)
    text = end(p, 0).decode().split("\n")
    assert text[:2] == [f"{box[2] - box[0]}x{box[3] - box[1]}+200+150", out], text
    equal(load(out), crop(desktop, box), "the saved selection")
    os.remove(out)
    print("ok selecting, geometry, saving")

def result(*steps, args=()):
    """The geometry after some steps."""
    p = start("-g", *args)
    for s in steps:
        s()
        x.sync()
        time.sleep(0.05)
    x.key(ENTER)
    text = end(p, 0).decode().strip()
    size, left, top = text.split("+")
    w, h = size.split("x")
    return int(left), int(top), int(w), int(h)

def check_adjusting():
    make = lambda: x.drag((mx + 300, my + 200), (mx + 310, my + 210), (mx + 599, my + 399))
    def pulled(a, b, want):
        got = result(make, lambda: x.drag((mx + a[0], my + a[1]), (mx + a[0] + 1, my + a[1]),
                                          (mx + b[0], my + b[1])))
        assert got == want, (a, b, got, want)
    pulled((450, 300), (460, 280), (310, 180, 300, 200))
    pulled((450, 300), (-900, 300), (0, 200, 300, 200))
    pulled((300, 200), (280, 190), (280, 190, 320, 210))
    pulled((599, 399), (650, 420), (300, 200, 351, 221))
    pulled((599, 200), (610, 250), (300, 250, 311, 150))
    pulled((300, 399), (320, 390), (320, 200, 280, 191))
    pulled((300, 300), (340, 10), (340, 200, 260, 200))
    pulled((599, 300), (250, 10), (250, 200, 51, 200))
    pulled((450, 200), (10, 100), (300, 100, 300, 300))
    pulled((450, 399), (10, 500), (300, 200, 300, 301))
    whole = (0, 0, mr - mx, mb - my)
    assert result(lambda: x.key("a", "control")) == whole
    got = result(make, lambda: x.key(LEFT), lambda: x.key(UP), lambda: x.key(UP),
                 lambda: x.key(RIGHT, "shift"), lambda: x.key(DOWN, "shift"))
    assert got == (299, 198, 301, 201), got
    corner = lambda: x.drag((mr - 100, mb - 80), (mr - 50, mb - 50), (mr + 500, mb + 500))
    got = result(corner, lambda: x.key(RIGHT, "shift"), lambda: x.key(DOWN, "shift"),
                 lambda: x.key(RIGHT), lambda: x.key(DOWN))
    assert got == (whole[2] - 100, whole[3] - 80, 100, 80), got
    assert result(make, lambda: x.key(BACKSPACE, "control")) == whole
    assert result(args=("--region", "50x40+7+9")) == (7, 9, 50, 40)
    # What was selected last comes back, on its own monitor. Nothing is needed for -s to take it.
    make_far = lambda: x.drag((mx + 20, my + 30), (mx + 30, my + 30), (mx + 219, my + 129))
    assert result(make_far) == (20, 30, 200, 100)
    assert result(args=("--last-region",)) == (20, 30, 200, 100)
    p = start("--last-region")
    x.key(ESCAPE)
    end(p, 2)
    for more in (["--region", "50x40+7+9"], ["--last-region"]):
        r = subprocess.run([shot, "gui", "-s", "-g", "-r", *more], capture_output=True, timeout=20)
        assert r.returncode == 0, r.stderr
        raw = f"{work}/again.png"
        with open(raw, "wb") as f:
            f.write(r.stdout)
        equal(load(raw), crop(desktop, (mx + 7, my + 9, mx + 57, my + 49)), f"-s {more}")
    assert subprocess.run([shot, "gui", "--region", "5x5+99999+0"], timeout=20, capture_output=True).returncode == 1
    cache = os.path.join(os.environ["XDG_CACHE_HOME"], "splat/region")
    with open(cache) as f:
        assert f.read().startswith("50x40+7+9 ")
    for bad in ("", "50x40+7+9", "5x5+99999+0 0\n", "50x40+7+9 99\n", "50x40+7+9 x\n", "0x4+7+9 0", "50x40+7 0"):
        with open(cache, "w") as f:
            f.write(bad)
        assert result(args=("--last-region",)) == whole, bad
    # With the tool every drag moves the selection, and the wheel means nothing.
    move = lambda: x.key("m", "control")
    drag = lambda: x.drag((mx + 20, my + 20), (mx + 25, my + 20), (mx + 60, my + 5))
    assert result(make, move, drag) == (340, 185, 300, 200)
    assert result(make, move, move, lambda: x.drag((mx + 310, my + 210), (mx + 320, my + 210), (mx + 320, my + 220))) \
        == (310, 210, 300, 200), "and without it a drag inside does"
    assert result(move, make) == (300, 200, 300, 200), "nothing to move yet"
    print("ok moving, pulling, keys, --region, --last-region")

def check_modes():
    p = start("-s", "-r")
    x.drag((mx + 50, my + 60), (mx + 55, my + 60), (mx + 149, my + 99))
    raw = f"{work}/raw.png"
    with open(raw, "wb") as f:
        f.write(end(p, 0))
    equal(load(raw), crop(desktop, (mx + 50, my + 60, mx + 150, my + 100)), "-s -r")
    p = start()
    # Without a lock on Wayland yet, a second selector would open there.
    second = None if WAYLAND else subprocess.run([shot, "gui"], stderr=subprocess.PIPE, timeout=15)
    assert WAYLAND or second.returncode == 3 and b"open already" in second.stderr, second
    p.kill()
    p.wait()
    wait_for(x.grab, "the input is still held after a crash")
    equal(settled(), desktop, "the desktop after a crash")
    p = start()
    x.key("s", "control")
    path = end(p, 0).decode().strip()
    equal(load(path), crop(desktop, MONITORS[0]), "saved without a selection")
    os.remove(path)
    print("ok hasty mode, second selector, crash, default name")

def run_replay(script):
    """What the core paints for a script on the desktop picture."""
    rgba = np.dstack([desktop, np.full((H, W), 255, np.uint8)])
    rgba[~seen] = (0, 0, 0, 255)
    rgba.tofile(f"{work}/desktop.rgba")
    with open(f"{work}/script", "w") as f:
        f.write(script)
    subprocess.run([replay, f"{work}/script", f"{work}/desktop.rgba", str(W), str(H),
                    f"{work}/want.rgba", work, "256", "64"], check=True, stdout=subprocess.PIPE)
    return np.fromfile(f"{work}/want.rgba", np.uint8).reshape(H, W, 4)[:, :, :3]

def check_tools():
    """Each tool, compared with the same annotations painted by a script."""
    sel = (mx + 20, my + 20, mr - 20, mb - 90)
    out = f"{work}/tools.png"
    p = start("-p", out)
    x.drag(sel[:2], (sel[0] + 9, sel[1] + 9), (sel[2] - 1, sel[3] - 1))
    script = []
    red = "255 0 0 255"
    tools = [("d", "line", 3), ("a", "arrow", 3), ("s", "outline", 3), ("r", "box", 1),
             ("c", "ellipse", 3), ("m", "marker", 5), ("i", "invert", 3), ("b", "pixelate", 2)]
    for i, (key, kind, size) in enumerate(tools):
        left, top = mx + 60 + i % 4 * 140, my + 60 + i // 4 * 120
        x.key(key)
        x.drag((left, top), (left + 30, top + 50), (left + 101, top + 67))
        script.append(f"add {kind} {size} {red} {left} {top} {left + 101} {top + 67}")
        x.key(key)
    x.key("p")
    places = [(mx + 100 + 7 * i, my + 330 + i * i % 37) for i in range(40)]
    x.drag(*places)
    script.append(f"stroke 3 {red} " + " ".join(f"{2 * a + 1} {2 * b + 1}" for a, b in places))
    # A line that is taken back and one that is taken back and returned.
    x.key("d")
    x.drag((mx + 500, my + 330), (mx + 510, my + 340), (mx + 590, my + 390))
    x.key("z", "control")
    x.drag((mx + 500, my + 360), (mx + 510, my + 340), (mx + 590, my + 300))
    script.append(f"add line 3 {red} {mx + 500} {my + 360} {mx + 590} {my + 300}")
    x.key("z", "control")
    x.key("z", "control", "shift")
    # Escape in the middle of a drag leaves nothing.
    x.move(mx + 300, my + 300)
    x.press()
    x.move(mx + 400, my + 350)
    x.key(ESCAPE)
    x.release()
    # Two clicks with the counter cannot be reached by a key, so a wheel turn on the line instead.
    x.click(4)
    x.click(4)
    x.drag((mx + 200, my + 460), (mx + 210, my + 460), (mx + 420, my + 470))
    script.append(f"add line 5 {red} {mx + 200} {my + 460} {mx + 420} {my + 470}")
    x.key("d")
    x.move(mx + 2, my + 2)
    x.sync()
    time.sleep(3.2)
    now = settled()
    x.key(ENTER)
    end(p, 0)
    got = load(out)
    want = run_replay("\n".join(script) + "\n")
    equal(got, crop(want, sel), "the tools")
    inner = (sel[0] + 8, sel[1] + 8, sel[2] - 8, sel[3] - 8)
    equal(crop(now, inner), crop(want, inner), "the tools on the screen")
    os.remove(out)
    print("ok tools, size, undo, redo, escape")

def check_colour():
    """The wheel's fourth colour is yellow: 108 degrees against the clock from the top."""
    out = f"{work}/colour.png"
    p = start("-p", out)
    x.key("a", "control")
    x.move(mx + 300, my + 300)
    x.click(3)
    x.move(mx + 300 - 57, my + 300 + 19)
    x.click(1)
    x.key("r")
    x.drag((mx + 40, my + 40), (mx + 60, my + 60), (mx + 99, my + 99))
    x.key(ENTER)
    end(p, 0)
    assert (load(out)[45:95, 45:95] == (255, 255, 0)).all(), "not yellow"
    os.remove(out)
    print("ok colour wheel")

def check_bubble():
    p = start("-g")
    x.move(mx + 400, my + 300)
    before = settled()
    x.click(4)
    x.sync()
    time.sleep(0.25)
    corner = (mx + 12, my + 12, mx + 62, my + 62)
    changed = (crop(screen(), corner) != crop(before, corner)).any(axis=2).sum()
    assert changed > 1500, changed
    time.sleep(0.7)
    equal(settled(), before, "after the size bubble")
    x.key(ESCAPE)
    end(p, 2)
    print("ok size bubble")

def check_marks():
    """Handles appear on a click and go away without a trace."""
    p = start("-g")
    x.key("a", "control")
    x.key("d")
    x.drag((mx + 300, my + 200), (mx + 310, my + 210), (mx + 500, my + 300))
    x.key("d")
    x.move(mx + 700, my + 500)
    x.sync()
    time.sleep(3.2)
    before = settled()
    x.move(mx + 400, my + 250)
    x.click()
    x.move(mx + 700, my + 500)
    chosen = settled()
    for a, b in ((300, 200), (500, 300)):
        assert tuple(chosen[my + b, mx + a]) == (30, 111, 232), chosen[my + b, mx + a]
    assert (chosen != before).any(axis=2).sum() < 400
    x.key(ESCAPE)
    equal(settled(), before, "after deselecting")
    x.key(ESCAPE)
    end(p, 2)
    print("ok handles of an annotation")

def check_layouts():
    """Shortcuts work in a Russian layout, and after the layout changes while running."""
    def layout(names):
        x.layout(names) if WAYLAND else subprocess.run(["setxkbmap", names], check=True)
        time.sleep(0.2)
    layout("us,ru")
    x.lock_group(1)
    whole = (0, 0, mr - mx, mb - my)
    make = lambda: x.drag((mx + 300, my + 200), (mx + 310, my + 210), (mx + 599, my + 399))
    assert result(make, lambda: x.key("a", "control")) == whole
    x.lock_group(0)
    # On a French keyboard the key of Q gives A.
    q = x.codes[ord("q")]
    def french():
        layout("fr")
        x.codes[ord("a")] = q
        x.key("a", "control")
    keep = x.codes[ord("a")]
    assert result(make, french) == whole
    x.codes[ord("a")] = keep
    layout("us,fr")
    x.lock_group(1)
    x.codes[ord("a")] = q
    assert result(make, lambda: x.key("a", "control")) == whole
    x.codes[ord("a")] = keep
    x.lock_group(0)
    layout("us")
    print("ok keyboard layouts")

def check_painting():
    """Random use. The screen must be what a complete repaint shows."""
    rng = random.Random(seed)
    m = MONITORS[seed % len(MONITORS)]
    place = lambda: (rng.randrange(m[0] - 30, m[2] + 30), rng.randrange(m[1] - 30, m[3] + 30))
    x.move((m[0] + m[2]) // 2, (m[1] + m[3]) // 2)
    p = start("-g")
    wheel = seed % 2 == 0
    for n in range(rounds):
        for _ in range(rng.randrange(3, 14)):
            what = rng.randrange(12)
            if what < 5:
                x.drag(*[place() for _ in range(rng.randrange(2, 7))])
            elif what < 8:
                x.key(rng.choice([*"pdasrcmibg ", 0xFFFF, ESCAPE if wheel else "p"]))
            elif what == 8:
                x.key("z", "control", *(["shift"] if rng.random() < 0.4 else []))
            elif what == 9:
                x.move(*place())
                x.click(rng.choice([1, 3, 4, 5]))
            elif what == 10:
                x.key(rng.choice([LEFT, UP, RIGHT, DOWN]), *(["shift"] if n % 2 else []))
            else:
                x.move(*place())
            x.sync()
            time.sleep(0.03)
            if p.poll() is not None:
                # A random click on the button that closes.
                assert p.returncode in (0, 2), (p.returncode, p.stderr.read())
                p = start("-g")
        # The label and the bubble must not end between the two looks.
        x.sync()
        time.sleep(3.2)
        first = settled()
        if dump:
            np.save(f"{dump}/{seed}-{n}.npy", first)
        if wall:
            equal(crop(first, kept), crop(np.load(f"{wall}/{seed}-{n}.npy"), kept), f"seed {seed} round {n}: not as on X11", 1)
        if WAYLAND:
            continue
        w = x.cover()
        wait_for(x.grab, "a screen locker cannot take the input")
        x.destroy(w)
        wait_for(lambda: not x.grab(), "the input was not taken back")
        equal(first, settled(), f"seed {seed} round {n}: parts were not painted")
    x.key("q", "control")
    if p.poll() is None:
        time.sleep(0.2)
        if p.poll() is None:
            x.key("q", "control")
    end(p, 2)
    print("ok random use, seed", seed, "rounds", rounds)

if dump:
    np.save(f"{dump}/desktop.npy", desktop)
if rounds > 0:
    check_painting()
if seed == 1:
    check_opening()
    check_selection()
    check_adjusting()
    check_modes()
    check_tools()
    check_colour()
    check_bubble()
    check_layouts()
    check_marks()
assert np.array_equal(settled(), desktop)
print("all ok")
