"""Editing annotations: random work against a model that is a plain list.
Usage: object_test.py SHOT REPLAY WORK PIL_PATH SEED STEPS. Needs DISPLAY.

The model keeps every annotation in a cell of its own, so it always knows what a click hits. At
the end `replay` paints the model's list from nothing, and the saved file must be equal."""
import copy, math, os, random, subprocess, sys, time
shot, replay, work, pil, seed, steps = sys.argv[1:7]
seed, steps = int(seed), int(steps)
sys.path[:0] = [pil, os.path.dirname(os.path.abspath(__file__))]
import numpy as np
from PIL import Image
from xclient import Client
os.makedirs(work, exist_ok=True)
rng = random.Random(seed)
x = Client()
W, H = x.width, x.height
desktop = np.frombuffer(x.picture(), np.uint8).reshape(H, W, 4)[:, :, 2::-1].copy()
CELL_W, CELL_H = 130, 120
LEFT, TOP, COLUMNS, ROWS = 60, 40, 8, 5
RIGHT, BOTTOM = LEFT + COLUMNS * CELL_W, TOP + ROWS * CELL_H
DELETE, ENTER = 0xFFFF, 0xFF0D
COLOURS = [(128, 0, 0), (255, 0, 0), (255, 255, 0), (0, 255, 0), (0, 128, 0), (0, 255, 255),
           (0, 0, 255), (255, 0, 255), (128, 0, 128)]
KEYS = {"line": "d", "arrow": "a", "outline": "s", "box": "r", "ellipse": "c", "marker": "m",
        "invert": "i", "pixelate": "b", "stroke": "p"}
sizes = {"line": 3, "arrow": 3, "outline": 3, "box": 1, "ellipse": 3, "marker": 5, "invert": 3,
         "pixelate": 2, "stroke": 3, "counter": 1}
colour = COLOURS[1]
objects, past, future = [], [], []

def cell_of(o):
    return (o["a"][0] - LEFT) // CELL_W, (o["a"][1] - TOP) // CELL_H

def free_cell():
    used = {cell_of(o) for o in objects if not o["hidden"]}
    free = [(c, r) for c in range(COLUMNS) for r in range(ROWS) if (c, r) not in used]
    return rng.choice(free) if free else None

def corner(cell):
    return LEFT + cell[0] * CELL_W, TOP + cell[1] * CELL_H

def snapshot():
    past.append(copy.deepcopy(objects))
    future.clear()

def on_it(o):
    """A painted place away from every handle."""
    (ax, ay), (bx, by) = o["a"], o["b"]
    if o["kind"] in ("line", "arrow", "marker"):
        return round(ax + (bx - ax) / 2), round(ay + (by - ay) / 2)
    if o["kind"] == "outline":
        return ax + (bx - ax) // 4, ay
    if o["kind"] == "ellipse":
        rx, ry = (bx - ax + 1) / 2, (by - ay + 1) / 2
        return round(ax + rx + rx * math.cos(0.8)), round(ay + ry + ry * math.sin(0.8))
    if o["kind"] == "stroke":
        (l, t), (r, b) = o["box"]
        fx = (bx - ax) / (r - l)
        fy = (by - ay) / (b - t)
        seen = [(ax + (px - l) * fx, ay + (py - t) * fy) for px, py in o["points"]]
        seen += [((p[0] + q[0]) / 2, (p[1] + q[1]) / 2) for p, q in zip(seen, seen[1:])]
        knobs = [(u, v) for u in (ax, (ax + bx) / 2, bx) for v in (ay, (ay + by) / 2, by)
                 if (u, v) != ((ax + bx) / 2, (ay + by) / 2)]
        far = max(seen, key=lambda p: min(math.dist(p, k) for k in knobs))
        return round(far[0]), round(far[1])
    if o["kind"] == "counter":
        return ax, ay
    return ax + (bx - ax) // 4, ay + (by - ay) // 4

def click(p, button=1):
    x.move(*p)
    x.click(button)
    x.sync()

def draw():
    global objects
    cell = free_cell()
    if cell is None:
        return False
    kind = rng.choice([*sizes, "counter", "counter", "counter"])
    left, top = corner(cell)
    a = (left + rng.randrange(35, 45), top + rng.randrange(30, 40))
    b = (left + rng.randrange(80, 95), top + rng.randrange(75, 90))
    o = dict(kind=kind, size=sizes[kind], colour=colour, a=a, b=b, number=0, hidden=False)
    snapshot()
    if kind == "counter":
        # Its button: the ninth of 16 below the selection, of 33 pixels with gaps of 8.
        start = LEFT + (RIGHT - LEFT - (16 * 41 - 8)) // 2
        button = (start + 8 * 41 + 16, BOTTOM - 1 + 8 + 16)
        click(button)
        if rng.random() < 0.5:
            o["b"] = b = a
            click(a)
        else:
            o["b"] = b = (a[0] + 40, a[1] + 20)
            x.drag(a, (a[0] + 5, a[1]), b)
        o["number"] = 1 + max([p["number"] for p in objects if not p["hidden"]], default=0)
        click(button)
    else:
        x.key(KEYS[kind])
        if kind == "stroke":
            points = [a] + [(rng.randrange(a[0], b[0] + 1), rng.randrange(a[1], b[1] + 1))
                            for _ in range(5)] + [b]
            o["points"] = points
            o["box"] = ((min(p[0] for p in points), min(p[1] for p in points)),
                        (max(p[0] for p in points), max(p[1] for p in points)))
            o["a"], o["b"] = o["box"]
            x.drag(*points)
        else:
            x.drag(a, (a[0] + 30, a[1] + 9), b)
        x.key(KEYS[kind])
    objects.append(o)
    return True

def pick():
    seen = [i for i, o in enumerate(objects) if not o["hidden"]]
    return rng.choice(seen) if seen else None

def shifted(p, dx, dy):
    return p[0] + dx, p[1] + dy

def move():
    i, cell = pick(), free_cell()
    if i is None or cell is None:
        return False
    snapshot()
    o = objects[i]
    now, then = corner(cell_of(o)), corner(cell)
    dx, dy = then[0] - now[0], then[1] - now[1]
    p = on_it(o)
    x.drag(p, shifted(p, 3, 1), shifted(p, dx // 2, dy), shifted(p, dx, dy))
    o["a"], o["b"] = shifted(o["a"], dx, dy), shifted(o["b"], dx, dy)
    return True

def bend():
    i = pick()
    if i is None or objects[i]["kind"] == "counter":
        return False
    snapshot()
    o = objects[i]
    click(on_it(o))
    (ax, ay), (bx, by) = o["a"], o["b"]
    left, top = corner(cell_of(o))
    if o["kind"] in ("line", "arrow", "marker"):
        to = (left + rng.randrange(35, 45), top + rng.randrange(30, 40))
        if rng.random() < 0.5:
            x.drag((ax + 3, ay - 2), (ax + 9, ay), to)
            o["a"] = to
        else:
            to = shifted(to, 45, 45)
            x.drag((bx - 2, by + 3), (bx + 9, by), to)
            o["b"] = to
    else:
        to = (left + rng.randrange(36, 45), top + rng.randrange(31, 40))
        side = rng.randrange(3)
        if to == (ax - 2, ay + 1):    # Back where it began means no change.
            to = shifted(to, 1, 1)
        if side == 0:
            x.drag((ax - 2, ay + 1), (ax - 5, ay - 9), to)
            o["a"] = to
        elif side == 1:
            x.drag((ax, (ay + by) // 2 + 2), (ax - 5, ay - 9), to)
            o["a"] = (to[0], ay)
        else:
            to = shifted(to, 45, 45)
            x.drag(((ax + bx) // 2, by), (bx - 5, by - 9), to)
            o["b"] = (bx, to[1])
    return True

def recolour():
    global colour
    i = pick()
    if i is None:
        return False
    o = objects[i]
    p = on_it(o)
    n = rng.randrange(9)          # The tenth, first on the wheel, opens the panel.
    if COLOURS[n] != o["colour"]:
        snapshot()
    click(p, 3)
    cx = max(min(p[0], W - 80), 80)
    cy = max(min(p[1], H - 80), 80)
    turn = (n + 1) * 2 * math.pi / 10
    click((round(cx - 60 * math.sin(turn)), round(cy - 60 * math.cos(turn))))
    colour = o["colour"] = COLOURS[n]
    return True

def resize():
    i = pick()
    if i is None or objects[i]["kind"] == "invert":
        return False
    o = objects[i]
    click(on_it(o))
    snapshot()
    up = rng.random() < 0.6 or o["size"] < 4
    for _ in range(rng.randrange(1, 4)):
        click(on_it(o), 4 if up else 5)
        o["size"] = min(o["size"] + 1, 50) if up else max(o["size"] - 1, 1)
    return True

def delete():
    i = pick()
    if i is None:
        return False
    snapshot()
    o = objects[i]
    click(on_it(o))
    x.key(DELETE)
    o["hidden"] = True
    if o["number"]:
        for p in objects:
            if not p["hidden"] and p["number"] > o["number"]:
                p["number"] -= 1
    return True

def undo():
    global objects
    x.key("z", "control")
    if past:
        future.append(objects)
        objects = past.pop()
    return True

def redo():
    global objects
    x.key("z", "control", "shift")
    if future:
        past.append(objects)
        objects = future.pop()
    return True

def regret():
    """Escape in the middle of a move."""
    i = pick()
    if i is None:
        return False
    p = on_it(objects[i])
    x.move(*p)
    x.press()
    x.move(p[0] + 40, p[1] + 60)
    x.move(p[0] + 90, p[1] + 10)
    x.key(0xFF1B)
    x.release()
    x.sync()
    return True

def script():
    lines, slot = [], 0
    for o in objects:
        if o["hidden"]:
            continue
        rgb = "%d %d %d 255" % o["colour"]
        (ax, ay), (bx, by) = o["a"], o["b"]
        if o["kind"] == "stroke":
            lines.append(f"stroke {o['size']} {rgb} " +
                         " ".join(f"{2 * p[0] + 1} {2 * p[1] + 1}" for p in o["points"]))
            lines.append(f"move {slot} {2 * ax + 1} {2 * ay + 1} {2 * bx + 1} {2 * by + 1}")
        else:
            number = f" {o['number']}" if o["number"] else ""
            lines.append(f"add {o['kind']} {o['size']} {rgb} {ax} {ay} {bx} {by}{number}")
        slot += 1
    return "\n".join(lines) + "\n"

out = f"{work}/out.png"
if os.path.exists(out):
    os.remove(out)
np.dstack([desktop, np.full((H, W), 255, np.uint8)]).tofile(f"{work}/desktop.rgba")
p = subprocess.Popen([shot, "gui", "-p", out], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
end = time.time() + 5
while x.grab():
    assert time.time() < end, "the selector never took the input"
    time.sleep(0.03)
time.sleep(0.3)
x.drag((LEFT, TOP), (LEFT + 9, TOP), (RIGHT - 1, BOTTOM - 1))
log = []
for n in range(steps):
    act = rng.choice([draw, draw, draw, move, move, bend, bend, recolour, resize, delete, undo,
                      undo, redo, regret])
    if act():
        log.append(act.__name__)
    assert p.poll() is None, (log[-3:], p.stderr.read())
x.move(5, 5)
x.key(ENTER)
_, err = p.communicate(timeout=20)
assert p.returncode == 0, (p.returncode, err, log[-5:])
with open(f"{work}/script", "w") as f:
    f.write(script())
subprocess.run([replay, f"{work}/script", f"{work}/desktop.rgba", str(W), str(H),
                f"{work}/want.rgba", work, "256", "64"], check=True, stdout=subprocess.PIPE)
want = np.fromfile(f"{work}/want.rgba", np.uint8).reshape(H, W, 4)[TOP:BOTTOM, LEFT:RIGHT, :3]
with Image.open(out) as im:
    got = np.asarray(im)
bad = np.argwhere((got != want).any(axis=2))
if len(bad):
    Image.fromarray(want).save(f"{work}/want.png")
    raise AssertionError((seed, len(bad), bad.min(0), bad.max(0), log))
print("ok seed", seed, "steps", len(log), "annotations", sum(not o["hidden"] for o in objects))
