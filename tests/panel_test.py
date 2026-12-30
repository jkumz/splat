"""The side panel, the colour picker, picking from the picture, and the list of annotations.
Usage: panel_test.py SHOT REPLAY WORK PIL_PATH [SHOTS]. Needs DISPLAY, 1280x800 at scale 1.

Oracles: Python's colorsys for tones, the desktop itself for picked colours, and `replay` for
finished pictures. With SHOTS the panel is also kept there as pictures."""
import colorsys, math, os, random, struct, subprocess, sys, time
shot, replay, work, pil = sys.argv[1:5]
shots = sys.argv[5] if len(sys.argv) > 5 else None
sys.path[:0] = [pil, os.path.dirname(os.path.abspath(__file__))]
import numpy as np
from PIL import Image
from xclient import Client
os.makedirs(work, exist_ok=True)
os.environ["XDG_CACHE_HOME"] = os.path.abspath(work)
x = Client()
W, H = x.width, x.height
assert (W, H) == (1280, 800), "these places are for 1280x800"
ESCAPE, ENTER, BACKSPACE, SPACE = 0xFF1B, 0xFF0D, 0xFF08, 32
OUT = f"{work}/panel.png"
# Places in the panel at scale 1, from the plan in overlay/panel.blood.
MIDDLE, RADIUS = (92.5, 184.5), 80.5
STRIP, STRIP_TOP, STRIP_LAST = 200, 104, 160
SLIDER, SLIDER_LAST = 80, 133
FIRST_ROW, ACTION = 376, 356
GRID, STEP, STEP_LAST = (40, 320), 112, 101

def screen():
    return np.frombuffer(x.picture(), np.uint8).reshape(H, W, 4)[:, :, 2::-1].copy()

def settled(limit=5.0):
    x.sync()
    end, last, same = time.time() + limit, screen(), 0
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

def start():
    if os.path.exists(OUT):
        os.remove(OUT)
    p = subprocess.Popen([shot, "gui", "-p", OUT], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    wait_for(lambda: not x.grab(), "the selector never took the input")
    settled()
    x.key("a", "control")
    x.key(SPACE)
    return p

def finish(p):
    x.key(ENTER)
    _, err = p.communicate(timeout=10)
    assert p.returncode == 0, (p.returncode, err)
    with Image.open(OUT) as im:
        return np.asarray(im.convert("RGB")).copy()

def click(at, button=1):
    x.move(*at)
    x.click(button)

def painted(*script):
    """What `replay` makes of a script on this desktop."""
    np.dstack([desktop, np.full((H, W), 255, np.uint8)]).tofile(f"{work}/desktop.rgba")
    out = f"{work}/wanted.png"
    with open(f"{work}/script", "w") as f:
        f.write("".join(f"add {line}\n" for line in script) + "paint\n")
    subprocess.run([replay, f"{work}/script", f"{work}/desktop.rgba", str(W), str(H), out, work,
                    "256", "64"], check=True, stdout=subprocess.DEVNULL)
    with Image.open(out) as im:
        return np.asarray(im.convert("RGB")).copy()

def keep(name):
    x.sync()
    if shots:
        Image.fromarray(settled()).save(f"{shots}/{name}.png")

def box_colour(p, at=(600, 400)):
    """Draws a filled box there and gives its colour in the saved picture."""
    x.key("r")
    x.drag(at, (at[0] + 10, at[1] + 10), (at[0] + 60, at[1] + 60))
    x.key("r")
    return tuple(int(v) for v in finish(p)[at[1] + 30, at[0] + 30])

def dress():
    """Gives the screen a picture with a different colour at every pixel."""
    down, right = np.mgrid[0:H, 0:W]
    a = np.dstack([right * 255 // W, down * 255 // H, (right * 7 + down * 13) % 256,
                   np.zeros((H, W), int)]).astype(np.uint8)
    image, tool = x.new_id(), x.new_id()
    depth = 24
    x.send(53, depth, struct.pack("<IIHH", image, x.root, W, H))
    x.send(55, 0, struct.pack("<III", tool, x.root, 0))
    for top in range(0, H, 40):
        x.send(72, 2, struct.pack("<IIHHhhBBxx", image, tool, W, 40, 0, top, 0, depth)
               + a[top:top + 40].tobytes())
    x.send(2, 0, struct.pack("<III", x.root, 1, image))
    x.send(61, 0, struct.pack("<IhhHH", x.root, 0, 0, 0, 0))
    x.sync()

dress()
desktop = settled()
assert len(np.unique(desktop.reshape(-1, 3), axis=0)) > 100_000, "the screen has no picture"

def check_disc():
    """A press on the disc and the strip gives the tone at that place."""
    rng = random.Random(3)
    for n in range(6):
        p = start()
        turn, far = rng.random() * 2 * math.pi, rng.random() * 90
        at = round(MIDDLE[0] + far * math.cos(turn)), round(MIDDLE[1] - far * math.sin(turn))
        x.drag((round(MIDDLE[0]), round(MIDDLE[1])), at)
        dx, dy = at[0] + 0.5 - MIDDLE[0], MIDDLE[1] - at[1] - 0.5
        value = 1.0
        if n % 2:
            row = rng.randrange(161)
            click((STRIP, STRIP_TOP + row))
            value = (STRIP_LAST - row) / STRIP_LAST
        if n == 0:
            keep("disc")
        want = colorsys.hsv_to_rgb((math.atan2(dy, dx) / (2 * math.pi)) % 1.0,
                                   min(math.hypot(dx, dy) / RADIUS, 1.0), value)
        got = box_colour(p)
        assert all(abs(g - w * 255) <= 2.5 for g, w in zip(got, want)), (at, got, want)
    print("ok disc and strip")

def check_hex():
    p = start()
    click((60, 288))
    for c in "12zf":
        x.key(c)
    x.key(BACKSPACE)
    for c in "34ab":
        x.key(c)
    keep("hex")
    x.key(ENTER)
    assert box_colour(p) == (0x12, 0x34, 0xAB)
    p = start()
    click((60, 288))
    for c in "12":
        x.key(c)
    x.key(ESCAPE)
    assert box_colour(p) == (255, 0, 0), "an unfinished number changed the colour"
    # The mark on the disc stands where the typed colour is, and the strip keeps its hue.
    ring = [(4.5 * math.cos(k * math.pi / 8), 4.5 * math.sin(k * math.pi / 8)) for k in range(16)]
    for name in ("d02468", "68d024", "2468d0", "d068c0", "48c0b0", "a0c830"):
        want = [int(name[i:i + 2], 16) for i in (0, 2, 4)]
        p = start()
        click((60, 288))
        for c in name:
            x.key(c)
        x.key(ENTER)
        hue, part, value = colorsys.rgb_to_hsv(*(v / 255 for v in want))
        place = (MIDDLE[0] + part * RADIUS * math.cos(hue * 2 * math.pi),
                 MIDDLE[1] - part * RADIUS * math.sin(hue * 2 * math.pi))
        def mark():
            """The middle of the darkest ring on the disc."""
            seen = screen().max(axis=2).astype(int)
            def dark(at):
                return sum(seen[int(at[1] + b), int(at[0] + a)] for a, b in ring)
            around = [(MIDDLE[0] + a, MIDDLE[1] + b) for a in range(-72, 73) for b in range(-72, 73)
                      if a * a + b * b < 72 * 72]
            return min(around, key=dark)
        wait_for(lambda: math.dist(mark(), place) <= 1.5, f"the mark for {name} at {place}")
        click((STRIP, STRIP_TOP))
        got = box_colour(p)
        full = [255 * w for w in colorsys.hsv_to_rgb(hue, part, 1.0)]
        assert all(abs(g - w) <= 2.5 for g, w in zip(got, full)), (name, got, full)
    print("ok number of a colour")

def check_grab():
    """The colour of the pixel that is pointed at, from the picture before it is darkened."""
    rng = random.Random(5)
    for n, how in enumerate(("click", "hold", "enter", "button", "escape")):
        at = rng.randrange(300, W), rng.randrange(H)
        p = start()
        if how == "button":
            click((100, 80))
        else:
            x.key("g")
        x.move(*at)
        if how == "enter":
            keep("small")
            x.key(ENTER)
        elif how == "escape":
            x.key(ESCAPE)
        else:
            x.press()
            x.sync()
            if how == "hold":
                time.sleep(0.4)
                keep("large")
            x.release()
        want = (255, 0, 0) if how == "escape" else tuple(int(v) for v in desktop[at[1], at[0]])
        got = box_colour(p)
        assert got == want, (how, at, got, want)
    # From an annotation, which is part of the picture.
    p = start()
    click((60, 288))
    for c in "00ff80":
        x.key(c)
    x.key(ENTER)
    x.key("r")
    x.drag((500, 300), (510, 310), (560, 360))
    x.key("r")
    x.key("c")
    click((60, 288))
    for c in "112233":
        x.key(c)
    x.key(ENTER)
    x.key("g")
    click((530, 330))
    x.key("c")
    assert box_colour(p, (700, 500)) == (0, 255, 128)
    print("ok colour from the picture")

def check_size():
    for part in (0, 40, 133):
        p = start()
        x.key("d")
        click((SLIDER + part, 20))
        x.drag((400, 300), (410, 310), (500, 380))
        size = 1 + round(part / SLIDER_LAST * 49)
        want = painted(f"line {size} 255 0 0 255 400 300 500 380")
        got = finish(p)
        assert np.array_equal(got, want), ("size", size, np.argwhere((got != want).any(axis=2))[:3])
    print("ok size")

def check_layers():
    """Choosing, moving and deleting in the list."""
    A = "box 1 255 0 0 255 400 300 500 400"
    B = "ellipse 3 255 0 0 255 450 350 600 450"
    C = "pixelate 2 255 0 0 255 480 380 620 420"
    def make():
        p = start()
        for key, a, b in (("r", (400, 300), (500, 400)), ("c", (450, 350), (600, 450)),
                          ("b", (480, 380), (620, 420))):
            x.key(key)
            x.drag(a, (a[0] + 10, a[1] + 10), b)
            x.key(key)
        return p
    def row(i):
        click((60, FIRST_ROW + 20 * i + 10))
    def equal(p, *script, chosen=True):
        if chosen:
            x.key(ESCAPE)
        got, want = finish(p), painted(*script)
        assert np.array_equal(got, want), (script, np.argwhere((got != want).any(axis=2))[:3])
    p = make()
    row(2)
    keep("list")
    click((30, ACTION + 5))
    equal(p, B, A, C)
    p = make()
    row(0)
    click((100, ACTION + 5))
    click((100, ACTION + 5))
    click((100, ACTION + 5))
    equal(p, C, A, B)
    p = make()
    row(1)
    click((170, ACTION + 5))
    equal(p, A, C, chosen=False)
    p = make()
    row(0)
    click((100, ACTION + 5))
    x.key("z", "control")
    equal(p, A, B, C)
    print("ok list of annotations")

def check_long_list():
    """More annotations than rows: the wheel brings the first one into the list."""
    p = start()
    x.key("d")
    script = []
    for i in range(30):
        a, b = (300 + i * 20, 100), (300 + i * 20, 300)
        x.drag(a, (a[0], 150), b)
        script.append(f"line 3 255 0 0 255 {a[0]} {a[1]} {b[0]} {b[1]}")
    x.key("d")
    x.move(60, FIRST_ROW + 50)
    for _ in range(40):
        x.click(5)
    click((60, FIRST_ROW + 10))
    keep("long")
    # 16 rows from the last place the list goes to, so the first row is number 15 from the start.
    click((170, ACTION + 5))
    got = finish(p)
    want = painted(*script[:15], *script[16:])
    assert np.array_equal(got, want), "the wrong one was deleted"
    print("ok long list")

def check_arrow():
    p = start()
    x.key("a")
    click((160, 355))
    keep("arrow")
    x.drag((400, 300), (410, 310), (550, 420))
    want = painted("curved 3 255 0 0 255 400 300 550 420")
    assert np.array_equal(finish(p), want), "not bent"
    print("ok bent arrow")

def check_text():
    """The font and the style from the panel, and the picture stays as it is when typing ends."""
    p = start()
    x.key("t")
    keep("text")
    click((600, 300))
    for c in "abc":
        x.key(c)
    before = settled()
    click((60, 376 + 20 * 3 + 10))
    click((25, 355))
    after = settled()
    changed = (before != after)[290:420, 560:800].any()
    assert changed, "another font looks the same"
    x.move(60, 432)
    x.click(5)
    keep("fonts")
    x.key(ESCAPE)
    x.key("t")
    got = finish(p)
    assert (got != desktop).any(), "no text"
    print("ok font")

def check_grid():
    """The dots, what keeps to them, what does not, and a picture without them."""
    def dots(step, seen):
        """Only pixels of the grid differ from the picture, by a part of the accent colour."""
        part = np.s_[100:700, 300:1200]
        want = desktop.astype(int)
        mixed = (want * 156 + np.array([116, 0, 150]) * 100) // 256
        want[::step, ::step] = mixed[::step, ::step]
        assert np.array_equal(seen[part], want[part]), f"dots at {step}"
    p = start()
    plain = settled()
    click(GRID)
    x.move(700, 750)
    time.sleep(3.2)
    dots(10, settled())
    keep("grid")
    x.move(*GRID)
    x.click(4)
    x.move(700, 750)
    dots(15, settled())
    x.move(*GRID)
    for _ in range(4):
        x.click(5)
    x.move(700, 750)
    dots(5, settled())
    x.drag((STEP, 320), (STEP + 50, 320), (STEP + 200, 320))
    x.move(700, 750)
    dots(50, settled())
    click((STEP + round(STEP_LAST / 9), 320))
    x.move(700, 750)
    dots(10, settled())
    x.key("d")
    x.drag((403, 307), (410, 310), (512, 386))
    x.key("d")
    x.key("b")
    x.fake(2, x.codes[0xFFE3])
    x.drag((603, 307), (612, 311), (712, 386))
    x.fake(3, x.codes[0xFFE3])
    x.key("b")
    # The end of the line follows its handle to a dot, and a line that is moved does not.
    click((455, 350))
    x.drag((510, 390), (520, 380), (547, 333))
    x.drag((475, 320), (478, 321), (482, 323))
    x.key(ESCAPE)
    got = finish(p)
    want = painted("line 3 255 0 0 255 407 313 557 333", "pixelate 2 255 0 0 255 603 307 712 386")
    assert np.array_equal(got, want), np.argwhere((got != want).any(axis=2))[[0, -1]]
    # Switched off again, nothing of it is left.
    p = start()
    click(GRID)
    click(GRID)
    x.move(700, 750)
    x.key("d")
    x.drag((403, 307), (410, 310), (512, 386))
    want = painted("line 3 255 0 0 255 403 307 512 386")
    assert np.array_equal(finish(p), want), "off, but it still counts"
    print("ok grid")

def check_leaving():
    """Space, the tab and a right click on a tool. Closed, nothing of it stays."""
    p = start()
    x.key(SPACE)
    x.move(700, 700)
    time.sleep(3.2)
    plain = settled()
    x.key(SPACE)
    assert not np.array_equal(plain, settled())
    click((230, 400))
    x.move(700, 700)
    assert np.array_equal(plain, settled()), "something of the panel stayed"
    click((8, 400))
    x.move(700, 700)
    opened = settled()
    x.key(SPACE)
    x.key("g")
    x.move(640, 360)
    x.key(ESCAPE)
    x.move(700, 700)
    assert np.array_equal(plain, settled()), "something of the magnifier stayed"
    x.click(3)
    x.sync()
    click((700, 640))
    x.move(700, 700)
    assert np.array_equal(opened, settled()), "the rainbow does not open the panel"
    x.key(ESCAPE)
    p.communicate(timeout=10)
    print("ok opening and closing")

names = os.environ.get("ONLY", "disc hex grab size grid layers long_list arrow text leaving").split()
for name in names:
    globals()[f"check_{name}"]()
assert np.array_equal(settled(), desktop)
print("all ok")
