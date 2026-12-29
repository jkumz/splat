"""Random edit sessions against a plain list model that is replayed from scratch.

Usage: python3 -I edit_test.py REPLAY WORKDIR
The model below knows nothing of slots, versions or damage. It keeps the list a user would expect
and the final list is drawn by a fresh run with one single paint. That run also reads the untouched
picture in the other byte order and with gaps between the rows, as macOS and Wayland keep it.
"""
import concurrent.futures
import copy
import io
import random
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

PROGRAM, WORK = sys.argv[1], Path(sys.argv[2])
WORK.mkdir(parents=True, exist_ok=True)
WIDTH, HEIGHT = 1300, 700
KINDS = ["line", "arrow", "curved", "outline", "box", "ellipse", "marker", "counter", "invert", "pixelate"]
failures = []


def replay(name, lines, picture, frames=256, scale=1.0, output="raw", shown=False):
    height, width = picture.shape[:2]
    script, source, out = (WORK / f"{name}.{kind}" for kind in ("txt", "in", output))
    script.write_text("\n".join(lines) + "\n")
    source.write_bytes(picture.tobytes())
    done = subprocess.run([PROGRAM, script, source, str(width), str(height), out, WORK, str(int(scale * 256)),
                           str(frames), *(["shown"] if shown else [])], capture_output=True, text=True, timeout=100, check=False)
    source.unlink()
    if done.returncode:
        return None, done.stderr[-700:]
    return out.read_bytes(), done.stderr.replace("\n", " ")


def check(name, good, detail=""):
    print("ok  " if good else "FAIL", name, detail)
    if not good:
        failures.append(name)


class Model:
    """What the user sees: a list of annotations, with whole copies for undo."""

    def __init__(self, rng):
        self.rng, self.items, self.past, self.future, self.lines = rng, [], [], [], []

    def step(self, line, change):
        self.past.append(copy.deepcopy(self.items))
        self.future = []
        change()
        self.lines.append(line)

    def spot(self):
        return [self.rng.randint(-80, WIDTH + 80), self.rng.randint(-80, HEIGHT + 80)]

    def frame(self):
        x, y = self.spot()
        return [x, y, x + self.rng.randint(-300, 300), y + self.rng.randint(-200, 200)]

    def colour(self):
        return [self.rng.randrange(256) for _ in range(3)] + [self.rng.choice([255, 255, 90])]

    def add(self):
        kind = self.rng.choice(KINDS)
        number = sum(i["kind"] == "counter" and not i["hidden"] for i in self.items) + 1 if kind == "counter" else 0
        item = {"kind": kind, "width": self.rng.randint(0, 30), "colour": self.colour(), "at": self.frame(),
                "number": number, "hidden": False}
        self.step(line_of(item), lambda: self.items.append(item))

    def stroke(self):
        x, y = (2 * v for v in self.spot())
        points = []
        for _ in range(self.rng.choice([1, 2, 30, 30, 2500])):
            points.append((x, y))
            x += self.rng.randint(-14, 14)
            y += self.rng.randint(-14, 14)
        xs, ys = zip(*points)
        item = {"kind": "stroke", "width": self.rng.randint(0, 20), "colour": self.colour(), "points": points,
                "at": [min(xs), min(ys), max(xs), max(ys)], "number": 0, "hidden": False}
        self.step(line_of(item), lambda: self.items.append(item))

    def move(self):
        index = self.rng.randrange(len(self.items))
        at = list(self.items[index]["at"])
        dx, dy = self.rng.randint(-200, 200), self.rng.randint(-200, 200)
        at = [at[0] + dx, at[1] + dy, at[2] + dx, at[3] + dy]
        if self.rng.random() < 0.5:
            at[2], at[3] = at[2] + self.rng.randint(0, 90), at[3] + self.rng.randint(0, 90)
        self.step(f"move {index} {' '.join(map(str, at))}", lambda: self.items[index].update(at=at))

    def recolour(self):
        index, colour = self.rng.randrange(len(self.items)), self.colour()
        self.step(f"colour {index} {' '.join(map(str, colour))}", lambda: self.items[index].update(colour=colour))

    def delete(self):
        index = self.rng.randrange(len(self.items))
        if self.items[index]["hidden"]:
            return
        number = self.items[index]["number"]

        def change():
            self.items[index]["hidden"] = True
            for item in self.items:
                if number and not item["hidden"] and item["number"] > number:
                    item["number"] -= 1
        self.step(f"delete {index}", change)

    def swap(self):
        if len(self.items) > 1:
            a, b = self.rng.sample(range(len(self.items)), 2)

            def change():
                self.items[a], self.items[b] = self.items[b], self.items[a]
            self.step(f"swap {a} {b}", change)

    def undo(self):
        self.lines.append("undo")
        if self.past:
            self.future.append(self.items)
            self.items = self.past.pop()

    def redo(self):
        self.lines.append("redo")
        if self.future:
            self.past.append(self.items)
            self.items = self.future.pop()

    def run(self, count):
        choices = [(self.add, 30), (self.stroke, 8), (self.move, 14), (self.recolour, 5), (self.delete, 8),
                   (self.swap, 6), (self.undo, 16), (self.redo, 8), (lambda: self.lines.append("paint"), 12)]
        for _ in range(count):
            action = self.rng.choices([c[0] for c in choices], [c[1] for c in choices])[0]
            if self.items or action in (self.add, self.stroke, self.undo, self.redo):
                action()

    def fresh(self):
        lines = []
        for item in (i for i in self.items if not i["hidden"]):
            if item["kind"] == "stroke":
                index = sum(not line.startswith("move") for line in lines)
                lines += [line_of(item), f"move {index} {' '.join(map(str, item['at']))}"]
            else:
                lines.append(line_of(item))
        return lines


def line_of(item):
    colour = " ".join(map(str, item["colour"]))
    if item["kind"] == "stroke":
        return f"stroke {item['width']} {colour} " + " ".join(f"{x} {y}" for x, y in item["points"])
    number = f" {item['number']}" if item["number"] else ""
    return f"add {item['kind']} {item['width']} {colour} {' '.join(map(str, item['at']))}{number}"


BASE = np.full((HEIGHT, WIDTH, 4), 255, np.uint8)
BASE[..., :3] = np.random.default_rng(1).integers(0, 256, (HEIGHT, WIDTH, 3))


def session(seed):
    model = Model(random.Random(seed))
    model.run(140)
    scale = [1.0, 1.25, 2.0][seed % 3]
    edited, first = replay(f"s{seed}", model.lines, BASE, [16, 256][seed % 2], scale)
    fresh, second = replay(f"f{seed}", model.fresh(), BASE, 256, scale, shown=True)
    if edited is None or fresh is None:
        return f"{seed}: {first} {second}"
    if "allocations=0" not in first:
        return f"{seed}: {first}"
    if edited != fresh:
        gap = np.frombuffer(edited, np.uint8) != np.frombuffer(fresh, np.uint8)
        ys, xs = np.nonzero(gap.reshape(HEIGHT, WIDTH, 4).any(-1))
        return f"{seed}: {len(ys)} pixels differ, x {xs.min()}-{xs.max()} y {ys.min()}-{ys.max()}"
    back, third = replay(f"u{seed}", model.lines + ["undo"] * 200, BASE, 16, scale)
    if back != BASE.tobytes():
        return f"{seed}: undoing everything does not give the original {third[-200:]}"
    return None


count = int(sys.argv[3]) if len(sys.argv) > 3 else 60
with concurrent.futures.ThreadPoolExecutor(4) as pool:
    bad = [r for r in pool.map(session, range(count)) if r]
check(f"{count} random sessions equal a fresh replay, and undo to the original", not bad, "\n".join(bad[:4]))

# Two pictures that differ only under the box must give the same result there.
secret = BASE.copy()
secret[100:300, 200:600, :3] ^= 0x5A
for name, box, view in (("middle", (200, 100, 599, 299), None), ("whole picture", (0, 0, WIDTH - 1, HEIGHT - 1), None),
                        ("top left", (0, 0, 700, 400), None)):
    line = [f"add pixelate 4 0 0 0 255 {' '.join(map(str, box))}"]
    check(f"pixelate hides its content, {name}", (one := replay("p1", line, BASE)[0]) is not None
          and one == replay("p2", line, secret)[0])

# One script with every tool, written as PNG twice and compared with the raw output.
rows = [f"add {kind} 6 200 40 40 255 {60 + 110 * i} 80 {150 + 110 * i} 260" for i, kind in enumerate(KINDS)]
rows += ["stroke 8 20 90 220 255 " + " ".join(f"{100 + 20 * i} {900 + (i * 37) % 90}" for i in range(60)),
         "delete 1", "undo", "redo", "swap 3 4", "move 0 10 10 90 600", "paint"]
one, first = replay("every", rows, BASE, output="png")
two, _ = replay("every", rows, BASE, output="png")
raw, _ = replay("every", rows, BASE)
pixels = np.asarray(Image.open(io.BytesIO(one)).convert("RGBA")) if one else None
check("every tool in one script gives the same PNG twice, equal to the raw picture",
      one is not None and one == two and pixels.tobytes() == raw and "allocations=0" in first)

# Unlimited annotations in fixed memory, and time to undo with very many below.
for amount in (10, 1_000, 100_000):
    rng = random.Random(amount)
    lines = [f"add box 3 {rng.randrange(256)} 9 200 255 {(x := rng.randrange(1100))} {(y := rng.randrange(600))} "
             f"{x + 200} {y + 50}" for _ in range(amount)]
    text = replay("many", lines + ["paint", "undo"], BASE, 256)[1]
    check(f"{amount} annotations", "allocations=0" in text and "refused=0" in text, re.sub(r"\s+", " ", text))
sys.exit(bool(failures))
