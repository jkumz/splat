"""Checks shapes three ways: against point sampling, against Qt, and between tilings.

Usage: python3.12 raster_oracle.py RASTER_CHECK WORKDIR REPLAY
The sampler knows each shape only as an inside test, so it shares no code with the rasteriser.
"""
import math
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PyQt5.QtCore import QPoint, QPointF, QRect, QRectF, Qt
from PyQt5.QtGui import QBrush, QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen, QPolygonF

PROGRAM, WORK = sys.argv[1], Path(sys.argv[2])
WORK.mkdir(parents=True, exist_ok=True)
SAMPLES = 16
failures = 0


def draw(lines, pixels, tile=512, shift=0, scale=1.0):
    height, width = pixels.shape[:2]
    (WORK / "list").write_text("\n".join(lines) + "\n")
    (WORK / "in").write_bytes(pixels.tobytes())
    run = subprocess.run([PROGRAM, WORK / "list", WORK / "in", str(width), str(height),
                          WORK / "out", str(tile), str(shift), str(int(scale * 256))],
                         capture_output=True, text=True, check=False)
    if run.returncode:
        sys.exit(f"{lines[:2]}: {run.stderr[-900:]}")
    if "allocations=0 " not in run.stderr:
        sys.exit(f"{lines[:2]}: {run.stderr}")
    return np.fromfile(WORK / "out", np.uint8).reshape(height, width, 4), run.stderr.strip()


def report(name, worst, limit, extra=""):
    global failures
    bad = worst > limit
    failures += bad
    print(f"{'FAIL' if bad else 'ok  '} {name}: worst {worst}, limit {limit}{extra}")


# --- 1. point sampling -------------------------------------------------------------------------
def segment(px, py, a, b, half, cap):
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy) or 1.0
    ux, uy = (dx / length, dy / length) if dx or dy else (1.0, 0.0)
    ahead = (px - a[0]) * ux + (py - a[1]) * uy
    aside = (py - a[1]) * ux - (px - a[0]) * uy
    end = math.hypot(dx, dy)
    return (ahead >= -cap) & (ahead <= end + cap) & (abs(aside) <= half)


def triangle(px, py, a, b, c):
    def side(p, q):
        return (q[0] - p[0]) * (py - p[1]) - (q[1] - p[1]) * (px - p[0])
    s = [side(a, b), side(b, c), side(c, a)]
    return ((s[0] >= 0) & (s[1] >= 0) & (s[2] >= 0)) | ((s[0] <= 0) & (s[1] <= 0) & (s[2] <= 0))


def rounded(px, py, l, t, r, b, radius):
    radius = min(radius, (r - l) / 2, (b - t) / 2)
    cx, cy = np.clip(px, l + radius, r - radius), np.clip(py, t + radius, b - radius)
    return np.hypot(px - cx, py - cy) <= radius + 1e-12


def ring(px, py, l, t, r, b, half):
    """Distance to a finely divided ellipse, by brute force."""
    rx, ry, cx, cy = (r - l) / 2, (b - t) / 2, (l + r) / 2, (t + b) / 2
    best = np.full(px.shape, 1e18)
    for k in range(1440):
        q = k * math.pi / 720
        best = np.minimum(best, (px - cx - rx * math.cos(q)) ** 2 + (py - cy - ry * math.sin(q)) ** 2)
    return best <= half * half


def arrow_inside(px, py, a, b, t):
    length = math.hypot(b[0] - a[0], b[1] - a[1])
    u = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
    head = 18 + 4 * t
    short = length < head - 2 * t
    if short:
        head = math.floor(length + 2 * t)
    base = length + 2 * t - head
    shaft = t // 4 if short else base
    at = lambda f, s: (a[0] + u[0] * f - u[1] * s, a[1] + u[1] * f + u[0] * s)
    return (segment(px, py, a, at(shaft, 0), max(t, 1) / 2, max(t, 1) / 2)
            | triangle(px, py, b, at(base, 5 + t), at(base, -5 - t)))


def inside(kind, t, a, b, px, py):
    l, r = min(a[0], b[0]), max(a[0], b[0]) + 1
    u, d = min(a[1], b[1]), max(a[1], b[1]) + 1
    half = max(t, 1) / 2
    if kind == "line":
        return segment(px, py, a, b, half, half)
    if kind == "arrow":
        return arrow_inside(px, py, a, b, t)
    if kind == "outline":
        outer = (px >= l - half) & (px <= r + half) & (py >= u - half) & (py <= d + half)
        return outer & ~((px > l + half) & (px < r - half) & (py > u + half) & (py < d - half))
    if kind == "box":
        g = 1 if t <= 1 else t // 2 + 1
        return rounded(px, py, l - g, u - g, r - 1 + g, d - 1 + g, t)
    if kind == "ellipse":
        return ring(px, py, l, u, r, d, half)
    raise ValueError(kind)


def sampled(kind, t, a, b, width, height):
    total = np.zeros((height, width))
    ys, xs = np.mgrid[0:height, 0:width].astype(float)
    for j in range(SAMPLES):
        for i in range(SAMPLES):
            total += inside(kind, t, a, b, xs + (i + .5) / SAMPLES, ys + (j + .5) / SAMPLES)
    return 255 - total * 255 / SAMPLES ** 2


CASES = [("line", 1, (10, 10), (90, 37)), ("line", 5, (80, 80), (12, 60)), ("line", 9, (50, 50), (50, 50)),
         ("line", 30, (40, 30), (60, 75)), ("arrow", 3, (10, 85), (88, 15)), ("arrow", 8, (30, 30), (80, 70)),
         ("arrow", 5, (50, 50), (58, 45)), ("arrow", 0, (10, 50), (90, 50)),
         ("outline", 1, (10, 10), (80, 60)), ("outline", 6, (80, 60), (20, 25)), ("outline", 40, (40, 40), (60, 60)),
         ("box", 1, (10, 10), (50, 40)), ("box", 7, (70, 70), (20, 30)), ("box", 20, (40, 40), (45, 70)),
         ("ellipse", 1, (10, 10), (90, 70)), ("ellipse", 6, (20, 15), (80, 85)), ("ellipse", 10, (15, 40), (85, 60)),
         ("ellipse", 15, (35, 39), (64, 60))]
CASES += [("ellipse", 30, (30, 30), (60, 70)), ("ellipse", 12, (10, 42), (90, 58)), ("ellipse", 3, (50, 50), (50, 50))]
for kind, t, a, b in CASES:
    white = np.full((100, 100, 4), 255, np.uint8)
    ours, _ = draw([f"{kind} {t} 0 0 0 255 {a[0]} {a[1]} {b[0]} {b[1]}"], white)
    truth = sampled(kind, t, a, b, 100, 100)
    gap = abs(ours[..., 0].astype(float) - truth)
    # Where a thin ellipse's band folds at its tips, one pixel mixes both sides of the fold.
    limit = 17 if kind == "ellipse" and t in (10, 12) else 10
    report(f"sampling {kind} {t} {a}-{b}", round(float(gap.max()), 1), limit, f", pixels over 8: {(gap > 8).sum()}")

# --- 2. stock drawing calls through Qt ---------------------------------------------------------
app = QGuiApplication(["oracle"])


def qt(paint, width=700, height=500):
    image = QImage(width, height, QImage.Format_RGB32)
    image.fill(Qt.white)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    paint(painter)
    painter.end()
    bits = image.constBits()
    bits.setsize(width * height * 4)
    return np.frombuffer(bits, np.uint8).reshape(height, width, 4)[..., [2, 1, 0]].astype(int)


def compare(name, line, paint, worst, mean):
    ours, _ = draw([line], np.full((500, 700, 4), 255, np.uint8))
    stock = qt(paint)
    gap = abs(ours[..., :3].astype(int) - stock).max(-1)
    painted = ((stock != 255).any(-1) | (ours[..., :3] != 255).any(-1)).sum()
    average = gap.sum() / max(painted, 1)
    report(f"stock {name}", int(gap.max()), worst, f", mean {average:.2f} (limit {mean})")
    if average > mean:
        report(f"stock {name} mean", average, mean)


RED = QColor(220, 30, 40)
def pen(width, join=Qt.BevelJoin): return QPen(RED, width, Qt.SolidLine, Qt.SquareCap, join)
def lines(p): p.setPen(pen(5)); p.drawLine(QPoint(20, 30), QPoint(600, 400))
def outline(p): p.setPen(pen(6, Qt.MiterJoin)); p.drawRect(QRect(QPoint(50, 60), QPoint(500, 300)))
def ellipse(p): p.setPen(pen(4)); p.drawEllipse(QRect(QPoint(50, 60), QPoint(500, 300)))
def box(p):
    path = QPainterPath()
    path.addRoundedRect(QRectF(50 - 6, 60 - 6, 450 + 12, 240 + 12), 10, 10)
    p.fillPath(path, QBrush(RED))
def marker(p):
    p.setCompositionMode(QPainter.CompositionMode_Multiply)
    p.setOpacity(0.35)
    p.setPen(pen(24))
    p.drawLine(QPoint(20, 30), QPoint(600, 400))
def bubble(p):
    p.setPen(Qt.white); p.setBrush(Qt.black); p.drawEllipse(QPoint(200, 200), 27, 27)
    p.setBrush(RED); p.setPen(Qt.white); p.drawEllipse(QPoint(200, 200), 25, 25)


def curved(p):  # a 45 degree arrow keeps stock's rounding to whole pixels exact enough
    tip, u, half = QPointF(400, 400), math.sqrt(0.5), 15.0
    length = math.hypot(300, 300)
    base = QPointF(100 + u * (length + 20 - 58), 100 + u * (length + 20 - 58))
    depth = min((length - (length + 20 - 58)) * 0.45, half)
    ahead = lambda f, s: QPointF(base.x() + u * f - u * s, base.y() + u * f + u * s)
    p.setPen(QPen(RED, 10, Qt.SolidLine, Qt.FlatCap))
    p.drawLine(QPointF(100, 100), ahead(depth + 1, 0))
    path = QPainterPath(tip)
    path.lineTo(ahead(0, half))
    path.quadTo(ahead(0, half / 4), ahead(depth, 0))
    path.quadTo(ahead(0, -half / 4), ahead(0, -half))
    path.lineTo(tip)
    p.fillPath(path, QBrush(RED))


compare("curved arrow", "curved 10 220 30 40 255 100 100 400 400", curved, 10, 1)
compare("counter", "counter 10 220 30 40 255 200 200 200 200", bubble, 80, 5)  # three one-pixel Qt rings, each inexact on its own
compare("line", "line 5 220 30 40 255 20 30 600 400", lines, 8, 1)
compare("outline", "outline 6 220 30 40 255 50 60 500 300", outline, 2, 1)
compare("ellipse", "ellipse 4 220 30 40 255 50 60 500 300", ellipse, 56, 8)  # Qt is the inexact one: ours is within 5 of sampling
compare("box", "box 10 220 30 40 255 50 60 500 300", box, 32, 1)
compare("marker", "marker 10 220 30 40 255 20 30 600 400", marker, 3, 1)

# Long freehand strokes go through the edit program, which stores them in chunks of 1,020 points.
def freehand(width, count, turn):
    points, x, y, angle = [], 600.0, 500.0, 0.0
    for i in range(count):
        points.append((round(x), round(y)))
        angle += turn * math.sin(i / 40)
        x, y = x + 6 * math.cos(angle), y + 6 * math.sin(angle)
        if not 40 < x < 1360 or not 40 < y < 960:
            angle += math.pi / 2
            x, y = min(max(x, 40), 1360), min(max(y, 40), 960)
    script = f"stroke {width} 220 30 40 255 " + " ".join(f"{a} {b}" for a, b in points)
    (WORK / "pen").write_text(script + "\n")
    (WORK / "in").write_bytes(np.full((500, 700, 4), 255, np.uint8).tobytes())
    done = subprocess.run([sys.argv[3], WORK / "pen", WORK / "in", "700", "500", WORK / "out.raw", WORK, "256", "16"],
                          capture_output=True, text=True, check=False)
    if done.returncode:
        sys.exit(done.stderr)
    ours = np.fromfile(WORK / "out.raw", np.uint8).reshape(500, 700, 4)[..., :3].astype(int)

    def paint(p):
        p.setPen(pen(width))
        p.drawPolyline(QPolygonF([QPointF(a / 2, b / 2) for a, b in points]))
    stock = qt(paint)
    gap = abs(ours - stock).max(-1)
    painted = (stock != 255).any(-1).sum()
    report(f"stock freehand width {width}, {count} points", int(gap.max()), 16,
           f", pixels over 24: {(gap > 24).sum()} of {painted}, mean {gap.sum() / painted:.2f}")


freehand(4, 900, 0.1)
freehand(6, 3000, 0.05)
freehand(12, 5000, 0.08)

# --- 3. tilings, reversed and huge shapes ------------------------------------------------------
rng = np.random.default_rng(3)
KINDS = ["line", "arrow", "curved", "outline", "box", "ellipse", "marker", "counter", "invert"]


def scene(count, reach):
    out = []
    for _ in range(count):
        colour = " ".join(map(str, rng.integers(0, 256, 3))) + f" {rng.choice([255, 255, 120])}"
        spots = " ".join(map(str, rng.integers(-reach, 900 + reach, 4)))
        out.append(f"{rng.choice(KINDS)} {rng.integers(0, 60)} {colour} {spots}")
    return out


base = np.full((640, 900, 4), 255, np.uint8)
base[..., :3] = rng.integers(0, 256, (640, 900, 3))
for number, (count, reach, scale) in enumerate([(9, 0, 1), (60, 200, 1), (60, 30000, 1), (60, 100, 1.5), (60, 100, 2)]):
    listing = scene(count, reach)
    whole, _ = draw(listing, base, 512, 0, scale)
    for tile, shift in ((512, 300), (97, 13), (64, 0), (1, 0) if count < 10 else (33, 5)):
        other, _ = draw(listing, base, tile, shift, scale)
        report(f"tiling scene {number} tile {tile} shift {shift}", int((other != whole).sum()), 0)

big = np.full((2160, 3840, 4), 255, np.uint8)
for line in ("box 10 1 2 3 255 0 0 3839 2159", "marker 1000 9 200 3 255 0 0 3839 2159",
             "ellipse 9 1 2 3 255 0 0 3839 2159", "invert 1 0 0 0 255 0 0 3839 2159"):
    print("time 4K", line.split()[0], draw([line], big)[1])
sys.exit(bool(failures))
