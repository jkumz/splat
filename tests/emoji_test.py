"""Coloured glyphs in texts, from CoreText's pictures to pixels.

usage: emoji_test.py TYPE_CHECK_MAC REPLAY WORK FONT EMOJI_FONT [ROUNDS]
TYPE_CHECK_MAC and FONT are those of coretext_test.py. The stand-in for CoreText paints each emoji as
a disc whose colours follow from its glyph number and run from side to side, so what must be on the
picture is known without asking the program. Needs numpy.
"""
import os
import random
import subprocess
import sys

import numpy as np

check, replay, work, font, emoji = sys.argv[1:6]
rounds = int(sys.argv[6]) if len(sys.argv) > 6 else 60
os.makedirs(work, exist_ok=True)
EM = 2048


def layout(text, **more):
    path = os.path.join(work, "record")
    env = dict(os.environ, FAKE_FONT=font, FAKE_FONTS=emoji, FAKE_JOINED="1", **more)
    done = subprocess.run([check, "set", "DejaVu Sans", text, path], capture_output=True, text=True, env=env)
    assert done.returncode == 0, (text, done.stderr[-600:])
    # Only fonts are still open: one for text and one for emoji.
    assert "alive=1\n" in done.stderr or "alive=2\n" in done.stderr, (text, done.stderr)
    lines = done.stdout.splitlines()
    return [int(v) for v in lines[0].split()[1:5]], open(path, "rb").read(), done, lines[0].endswith("true")


def pictures(record):
    """Place, box, sizes of each picture, and how many outlines there are besides."""
    number = lambda at, size: int.from_bytes(record[at:at + size], "little")
    at = 32 + (number(2, 2) + 3) // 4 * 4
    outlines = at + 12 * number(4, 4)
    found, others = [], 0
    for i in range(number(4, 4)):
        x, y, start = (number(at + 12 * i + 4 * k, 4) for k in range(3))
        start += outlines
        if record[start + 8] != 5:
            others += 1
            continue
        box = [number(start + 2 * k, 2) - 32768 for k in range(4)]
        levels, from_ = [], start + 10
        for power in range(record[start + 9], 3, -1):
            size = 4 << (2 * power)
            levels.append(np.frombuffer(record, np.uint8, size, from_).reshape(1 << power, -1, 4))
            from_ += size
        found.append((x - (1 << 31), y - (1 << 31), box, levels, start))
    return found, others


def disc(u, v, seen):
    """The stand-in's picture at u, v (0 to 1, v upwards). `seen` gives the glyph's alpha and blue."""
    inside = (u - 0.5) ** 2 + (v - 0.5) ** 2 <= 0.25
    alpha = seen[0]
    colour = np.stack([u * alpha, v * alpha, np.full_like(u, seen[1]), np.full_like(u, alpha)], -1)
    return np.where(inside[..., None], colour, 0), inside


box, record, done, cut = layout("a\U0001F680b")
(found,), others = pictures(record)
x, y, sides, levels, _ = found
# At 16 points the emoji is 20 points large, 1 to the right and 2 below the line, plus a pixel around.
length = 20 * 128 * 128 / 126
assert others == 2 and not cut and len(levels) == 4
assert abs(sides[0] - (11 * 128 - length / 2)) <= 1 and abs(sides[2] - sides[0] - length) <= 1, sides
assert abs(sides[3] - (-(8 * 128) + length / 2)) <= 1 and sides[3] - sides[1] == sides[2] - sides[0], sides
assert box[2] > x + sides[2] - 200 and box[3] > 0
for large, small in zip(levels, levels[1:]):
    mean = large.reshape(small.shape[0], 2, small.shape[0], 2, 4).astype(int).sum((1, 3))
    assert (small == (mean + 2) // 4).all()
ys, xs = np.nonzero(levels[0][:, :, 3])
assert xs.min() == ys.min() == 1 and xs.max() == ys.max() == 126, (xs.min(), xs.max())
assert abs(int(levels[0][64, 100, 0]) / levels[0][64, 64, 3] - 99.5 / 126) < 0.03, "red grows to the right"
assert levels[0][20, 64, 1] > levels[0][100, 64, 1], "green grows upwards"

# Colour is asked for by a sign after the character; the text font has a heart, too.
assert pictures(layout("\u2764")[1])[1] == 1
found, others = pictures(layout("\u2764\ufe0f \u2764 7\ufe0f")[1])
assert (len(found), others) == (2, 1), "the plain heart stays plain"
# The same picture is stored once.
found, _ = pictures(layout("\U0001F680\U0001F680 \U0001F680")[1])
assert len(found) == 3 and len({f[4] for f in found}) == 1
# An empty picture, and one wider than high.
assert pictures(layout("\U0001F680", FAKE_EMPTY="1")[1]) == ([], 0)
wide = pictures(layout("\U0001F680", FAKE_FLAT="1")[1])[0][0]
ys, xs = np.nonzero(wide[3][0][:, :, 3])
assert xs.max() - xs.min() > 110 and 58 < ys.max() - ys.min() < 68 and abs(ys.max() + ys.min() - 127) <= 1
small = pictures(layout("\U0001F680", FAKE_SMALL="1")[1])[0][0]
ys, xs = np.nonzero(small[3][0][:, :, 3])
assert xs.min() == ys.min() == 1 and xs.max() == ys.max() == 126, "a font with small ones fills the square as well"
# A thousand different ones: smaller pictures, but all of them.
points = []
listing = subprocess.run(["fc-query", "-f", "%{charset}", emoji], capture_output=True, text=True, check=True)
for part in listing.stdout.split():
    low, _, high = part.partition("-")
    points += range(int(low, 16), int(high or low, 16) + 1)
many = "".join(chr(p) for p in points if p > 0x1F300 and not 0x1F600 <= p <= 0x1F64F)[:1024]
box, record, _, cut = layout(many)
found, others = pictures(record)
sizes = [len(f[3][0]) for f in found]
assert len(found) > 900 and len(found) + others == len(many) and not cut and len(record) <= 4 << 20, (len(found), cut)
assert sizes == sorted(sizes, reverse=True) and sizes[0] == 128 and sizes[-1] == 16, set(sizes)



def paint(text, box, record, width, at, size, back):
    script = f"text {width} 1 2 3 255 {at[0]} {at[1]} {' '.join(map(str, box))} {record.hex()}\n"
    files = [os.path.join(work, n) for n in ("script", "in.rgba", "out.rgba")]
    open(files[0], "w").write(script)
    back.tofile(files[1])
    done = subprocess.run([replay, files[0], files[1], str(size[0]), str(size[1]), files[2], work, "512", "64"],
                          capture_output=True)
    if done.returncode:
        return None
    return np.fromfile(files[2], np.uint8).reshape(size[1], size[0], 4)


def shares(start, side, count, pixels):
    """How much each of the picture's rows gives to each of the screen's: exact areas."""
    ratio = count / side
    half = max(ratio, 1) / 2
    centre = (np.arange(pixels) + 0.5 - start) * ratio
    low, high = (centre - half)[:, None], (centre + half)[:, None]
    i = np.arange(count)[None]
    part = np.clip(np.minimum(high, i + 1) - np.maximum(low, i), 0, None) / (2 * half)
    inside = (np.arange(pixels) >= np.floor(start)) & (np.arange(pixels) < np.ceil(start + side))
    return part * inside[:, None]


# A record that ends in the middle of a picture, and one with an unknown size, are refused.
box, record, _, _ = layout("\U0001F680")
white = np.full((100, 100, 4), 255, np.uint8)
assert paint("", box, record, 8, (5, 5), (100, 100), white) is not None
assert paint("", box, record[:-4], 8, (5, 5), (100, 100), white) is None
start = pictures(record)[0][0][4]
assert paint("", box, record[:start + 9] + b"\x08" + record[start + 10:], 8, (5, 5), (100, 100), white) is None

rng = random.Random(int(os.environ.get("SEED", "1")))
worst = 0
for index in range(rounds):
    text = "".join(rng.choices(["\U0001F680", "\U0001F681", "\U0001F40D", "\U0001F355", "\n", "\u2764\ufe0f"],
                               k=rng.randint(1, 4)))
    box, record, _, _ = layout(text)
    width = rng.choice([1, 2, 5, 8, 14, 30, 60, 90])
    unit = (width + 8) * 96 / 72 * 2 / EM
    at = rng.randint(-60, 200), rng.randint(-60, 160)
    size = 640, 400
    back = np.frombuffer(random.Random(index).randbytes(size[0] * size[1] * 4), np.uint8).copy()
    back = back.reshape(size[1], size[0], 4) // 32 * 8 + 90
    back[:, :, 3] = 255
    got = paint(text, box, record, width, at, size, back)
    exact = back.astype(float)
    want, sure = back.astype(float), np.ones(size[::-1], bool)
    for x, y, sides, levels, _ in pictures(record)[0]:
        pixel = (sides[2] - sides[0]) / 128
        full = (sides[2] - sides[0]) * unit
        level = next((v for v in reversed(levels) if len(v) >= full), levels[0]).astype(float)
        down = shares(at[1] + (y + sides[1]) * unit, full, len(level), size[1])
        over = shares(at[0] + (x + sides[0]) * unit, full, len(level), size[0])
        mean = np.einsum("yic,xi->yxc", np.einsum("yj,jic->yic", down, level, optimize=True), over, optimize=True)
        exact = np.floor(mean + 0.5) + np.floor(exact * (255 - np.floor(mean[..., 3:] + 0.5)) / 255 + 0.5)
        left, top = at[0] + (x + sides[0] + pixel) * unit, at[1] + (y + sides[1] + pixel) * unit
        side = 126 * pixel * unit
        v, u = np.mgrid[:size[1], :size[0]].astype(float) + 0.5
        u, v = (u - left) / side, 1 - (v - top) / side
        middle = levels[0][64, 64]
        over, inside = disc(u, v, (float(middle[3]), float(middle[2])))
        want = np.where(inside[..., None], over + want * (255 - over[..., 3:]) / 255, want)
        # Along the edge the picture is soft, over one of its pixels or one of the screen's.
        away = np.abs(np.hypot(u - 0.5, v - 0.5) - 0.5) * side
        sure &= away > 2 * max(1, side / 64)
    assert np.abs(got[:, :, :3] - exact[:, :, :3]).max() <= 1, (index, text, width, at)
    difference = np.abs(got[:, :, :3] - want[:, :, :3]).max(2)
    assert difference[sure].max(initial=0) <= 4 + 255 * 2 / max(side, 60), (index, text, width, at, difference[sure].max())
    # On the edge itself everything lies between the picture and what was there.
    worst = max(worst, difference[sure].max(initial=0))
print("ok %d paintings, largest difference inside %.1f" % (rounds, worst))
