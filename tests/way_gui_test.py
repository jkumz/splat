"""What only Wayland has: pointer shapes, held keys, touch pads, monitors that come and go, and
`shot screen` where the pointer is. Usage: way_gui_test.py SHOT"""
import io, os, random, subprocess, sys, time
import numpy
from PIL import Image
from wayland_rig import CURSORS, sway
from wclient import Client

shot = sys.argv[1]
ESCAPE, ENTER, RIGHT = 0xFF1B, 0xFF0D, 0xFF53

def screen(x):
    return numpy.frombuffer(x.picture(), numpy.uint8).reshape(x.height, x.width, 4)[..., 2::-1]

def start(x, *words):
    p = subprocess.Popen([shot, "gui", *words], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         env={**os.environ, "SHOT_STATS": "1"})
    end = time.time() + 8
    while x.grab():
        assert p.poll() is None and time.time() < end, p.communicate(timeout=1)
        time.sleep(0.03)
    time.sleep(0.3)
    return p

def end(p, code):
    out, err = p.communicate(timeout=10)
    assert p.returncode == code and "allocations=0" in err, (p.returncode, out, err)
    return out.strip()

def shape(x, *place):
    x.move(*place)
    x.sync()
    time.sleep(0.15)
    red, green, blue = screen(x)[place[1], place[0]].tolist()
    return {colour: name for name, colour in CURSORS.items()}.get(red << 16 | green << 8 | blue)

one = "output HEADLESS-1 mode 1280x800 position 0 0 scale 1"
with sway([one], cursors=True):
    x = Client()
    x.with_pointer = 1
    p = start(x)
    assert shape(x, 50, 50) == "crosshair"
    x.drag((300, 200), (310, 210), (600, 400))
    wanted = {"move": [(450, 300)], "ew-resize": [(300, 300), (600, 300)], "ns-resize": [(450, 200)],
              "nwse-resize": [(300, 200), (600, 400)], "nesw-resize": [(600, 200), (300, 400)],
              "crosshair": [(800, 600)]}
    for name, places in wanted.items():
        for place in places: assert shape(x, *place) == name, (name, place, shape(x, *place))
    x.key(ESCAPE)
    end(p, 2)
print("ok pointer shapes")

def left_after(x, act):
    p = start(x, "-g")
    x.drag((300, 200), (310, 210), (599, 399))
    act()
    x.sync()
    x.key(ENTER)
    return int(end(p, 0).split("+")[1])

with sway([one, "input * repeat_delay 300", "input * repeat_rate 20"]):
    x = Client()
    def held(seconds):
        x.hold(RIGHT, 1)
        x.sync()
        time.sleep(seconds)
        x.hold(RIGHT, 0)
    assert left_after(x, lambda: held(0.15)) == 301, "a short press repeats"
    moved = left_after(x, lambda: held(1.35)) - 300
    assert 17 <= moved <= 24, ("one press and about 21 repeats", moved)
    # A held key that the program closes with must not act on whatever comes next.
    def other_key():
        x.hold(RIGHT, 1)
        x.hold(0xFFE1, 1)
        time.sleep(0.8)
        x.hold(0xFFE1, 0)
        x.hold(RIGHT, 0)
    assert left_after(x, other_key) <= 301 + 12
print("ok held keys")

with sway([one]):
    x = Client()
    def slide(source, *values):
        for value in values:
            x.wire.ask(x.pointer, 5, "u", source)
            x.wire.ask(x.pointer, 3, "uuf", 0, 0, value)
            x.wire.ask(x.pointer, 4)
    def size(act):
        """The thickness of a line after turning."""
        out = os.path.join(os.environ["XDG_RUNTIME_DIR"], "line.png")
        before = screen(x)
        p = start(x, "-p", out)
        x.key("a", "control")
        x.key("d")
        act()
        x.drag((200, 300), (300, 300), (500, 300))
        x.key(ENTER)
        end(p, 0)
        got = numpy.asarray(Image.open(out))
        os.remove(out)
        return int((got[250:350, 350] != before[250:350, 350]).any(axis=1).sum())
    # Two steps make a line two pixels thicker.
    plain = size(lambda: None)
    assert size(lambda: [x.click(4), x.click(4)]) == plain + 2
    assert size(lambda: slide(1, *[-5] * 5)) == plain, "a finger that moves less than two steps"
    assert size(lambda: slide(1, *[-5] * 6)) == plain + 2, "two steps of a finger"
    assert size(lambda: slide(1, -29, 5, -14)) == plain, "a finger that turns back"
print("ok wheel and touch pad")

def check_changes(x, scale, seed):
    """After many small changes the screen is what a new selector shows for the same selection."""
    dice = random.Random(seed)
    p = start(x, "-g")
    # Another place than on a border, so that all selections have the same pointer.
    x.drag((300, 200), (310, 210), (620, 420))
    for _ in range(30):
        x.key(dice.choice([RIGHT, 0xFF51, 0xFF52, 0xFF54]), *(["shift"] if dice.random() < 0.5 else []))
        if dice.random() < 0.3: time.sleep(0.03)
    x.move(5, 5)
    x.sync()
    time.sleep(0.5)
    seen = screen(x)
    x.key(ENTER)
    region = end(p, 0)
    p = start(x, "-g", "--region", region)
    x.sync()
    time.sleep(0.3)
    wrong = (screen(x) != seen).any(axis=2)
    assert not wrong.any(), (scale, seed, region, wrong.sum(), numpy.argwhere(wrong)[:4])
    x.key(ENTER)
    assert end(p, 0) == region

for scale in ("1", "1.1", "1.25", "1.5", "1.7"):
    with sway([one.replace("scale 1", "scale " + scale)]):
        x = Client()
        for seed in range(4): check_changes(x, scale, seed)
print("ok small changes")

two = [one, "output HEADLESS-2 mode 800x600 position 1280 100 scale 1"]
with sway(two, 2):
    x = Client()
    full = screen(x)
    for place, area in [((400, 300), full[:800, :1280]), ((1500, 200), full[:600, 1280:])]:
        x.move(*place)
        x.sync()
        done = subprocess.run([shot, "screen", "-r"], capture_output=True, timeout=20)
        assert done.returncode == 0, done
        got = numpy.asarray(Image.open(io.BytesIO(done.stdout)))
        assert numpy.array_equal(got, area), place
        assert numpy.array_equal(screen(x), full), "something is left on the screen"
print("ok shot screen where the pointer is")

with sway(two, 2):
    x = Client()
    full = screen(x)
    x.move(400, 300)
    p = start(x, "-g")
    dark = screen(x)
    assert (dark[:800, :1280] != full[:800, :1280]).any(axis=2).mean() > 0.9
    assert numpy.array_equal(dark[:, 1280:], full[:, 1280:])
    x.move(1500, 200)
    x.sync()
    time.sleep(0.3)
    dark = screen(x)
    assert numpy.array_equal(dark[:, :1280], full[:, :1280]), "the monitor that the pointer left"
    assert (dark[:600, 1280:] != full[:600, 1280:]).any(axis=2).mean() > 0.9
    x.key(ESCAPE)
    end(p, 2)
print("ok only the monitor with the pointer is dark")

with sway(two, 2):
    x = Client()
    x.move(100, 100)
    p = start(x)
    subprocess.run(["swaymsg", "-s", next(os.path.join(os.environ["XDG_RUNTIME_DIR"], name)
                    for name in os.listdir(os.environ["XDG_RUNTIME_DIR"]) if name.startswith("sway-ipc")),
                    "output HEADLESS-2 disable"], check=True, capture_output=True)
    end(p, 2)
print("ok a monitor that goes")
print("all ok")
