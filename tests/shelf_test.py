"""Displays as the selector sees them on macOS: python3 shelf_test.py PRESS_CHECK SEEDS

Random desktops against a slow and simple model: whole pixels, checked one by one."""
import random
import subprocess
import sys


def desktop(rng):
    """Displays that touch or do not, the first with its bottom left corner at 0, 0."""
    found, x = [], 0
    for i in range(rng.randrange(1, 17) if rng.random() < 0.2 else rng.randrange(1, 5)):
        scale = rng.choice([1, 2, 2, 1.5])
        w, h = rng.choice([(1728, 1117), (2560, 1440), (1920, 1080), (1080, 1920), (3008, 1692),
                           (rng.randrange(320, 3000, 2), rng.randrange(320, 2000, 2))])
        y = 0 if i == 0 else rng.randrange(-900, 900)
        left = x if rng.random() < 0.5 or i == 0 else -x - w
        found.append((round(w * scale), round(h * scale), left, y, w, h))
        x += w
    return found


def nearest(kept, x, y):
    """The display that has the point, else the one with the least way to go."""
    ways = []
    for i, (_, _, a, b, w, h) in enumerate(kept):
        if a <= x < a + w and b < y <= b + h:
            return i
        ways.append((max(a - x, 0, x - a - w) + max(b - y, 0, y - b - h), i))
    return min(ways)[1]


rooms = 0
for seed in range(int(sys.argv[2])):
    rng = random.Random(seed)
    all_ = desktop(rng)
    points = []
    for w, h, a, b, pw, ph in all_:
        points += [(a, b), (a + pw, b + ph), (a, b + ph), (a + pw, b), (a + 0.5, b + 0.5),
                   (a + pw - 0.5, b + ph - 0.3)]
        points += [(round(rng.uniform(a - 40, a + pw + 40), 1), round(rng.uniform(b - 40, b + ph + 40), 1))
                   for _ in range(4)]
    words = [str(v) for d in all_ for v in d] + [str(round(v * 10)) for p in points for v in p]
    out = subprocess.run([sys.argv[1], "shelf", str(len(all_)), *words], check=True,
                         capture_output=True, text=True).stdout.splitlines()
    stands = [None if o == "none" else tuple(map(int, o.split())) for o in out[:len(all_)]]
    kept = [d for d, s in zip(all_, stands) if s]
    stands = [s for s in stands if s]
    rooms += len(all_) - len(kept)
    assert stands[0] == (0, 0), seed
    for i, ((x, y), d) in enumerate(zip(stands, kept)):
        assert x % 64 == 0 and y % 64 == 0, (seed, "a cell would belong to two displays")
        for (u, v), e in list(zip(stands, kept))[:i]:
            assert x >= u + e[0] or u >= x + d[0] or y >= v + e[1] or v >= y + d[1], (seed, "overlap")
    size = (max(s[0] + d[0] for s, d in zip(stands, kept)), max(s[1] + d[1] for s, d in zip(stands, kept)))
    assert max(size) <= 16384 and out[len(all_)] == "%d %d" % size, (seed, size)
    if sum(d[0] + 63 for d in all_) <= 16384:
        assert len(kept) == len(all_), (seed, "there was room")
    for (x, y), line in zip(points, out[len(all_) + 1:], strict=True):
        i = nearest(kept, x, y)
        w, h, a, b, pw, ph = kept[i]
        across = min(max(int((x - a) * w / pw // 1), 0), w - 1)
        down = min(max(int((h - (y - b) * h / ph) // 1), 0), h - 1)
        got = tuple(map(int, line.split()))
        want = (i, stands[i][0] + across, stands[i][1] + down)
        # A tenth of a point may fall on either side of a pixel's edge.
        assert got[0] == want[0] and abs(got[1] - want[1]) <= 1 and abs(got[2] - want[2]) <= 1, \
            (seed, (x, y), got, want)
        # Back again: the pixel's place on the desktop, counted from the bottom.
        place = a + (got[1] - stands[i][0]) * pw / w, b + ph - (got[2] - stands[i][1] + 1) * ph / h, pw / w
        # Displays have the same scale both ways, but for less than a pixel over the whole height.
        assert all(abs(g / 1000 - p) < t for g, p, t in zip(got[3:], place, (0.01, 1, 0.01))), (seed, got, place)
print("ok", sys.argv[2], "desktops,", rooms, "displays without room")
