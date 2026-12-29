"""Pictures shown by `pin`, turned and scaled, against Pillow in floating point and numpy. Usage:
pin_test.py PIN_CHECK FOLDER [ROUNDS] [SEED]. FOLDER must be on a real disk."""
import os, subprocess, sys
import numpy as np
from PIL import Image

check, folder = sys.argv[1:3]
rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 60
chance = np.random.default_rng(int(sys.argv[4]) if len(sys.argv) > 4 else 1)

def picture(w, h, kind):
    if kind == "noise":
        a = chance.integers(0, 256, (h, w, 4), "u1")
    elif kind == "flat":
        a = np.full((h, w, 4), chance.integers(0, 256, 4), "u1")
    else:
        # Thin lines and hard edges, as text and window frames have.
        a = np.full((h, w, 4), 245, "u1")
        for _ in range(60):
            x, y = chance.integers(0, w), chance.integers(0, h)
            if chance.random() < 0.5:
                a[y, x:x + 90] = chance.integers(0, 256, 4)
            else:
                a[y:y + 40, x] = chance.integers(0, 256, 4)
    a[..., 3] = 0
    return a

def shrink(a, to):
    """Exact area average of the rows of `a`."""
    n = a.shape[0]
    total = np.concatenate([np.zeros((1,) + a.shape[1:]), np.cumsum(a, 0, "f8")])
    at = np.arange(to + 1) * n / to
    low = np.minimum(at.astype(int), n - 1)
    edge = total[low] + (at - low)[:, None, None] * (total[low + 1] - total[low])
    return np.diff(edge, axis=0) * to / n

def expected(a, w, h, smooth):
    """The original scaled, before turning."""
    H, W = a.shape[:2]
    if (w, h) == (W, H):
        return a[..., :3].astype("f8"), 0
    if not smooth:
        x = (2 * np.arange(w) + 1) * W // (2 * w)
        y = (2 * np.arange(h) + 1) * H // (2 * h)
        return a[y][:, x, :3].astype("f8"), 0
    long_from, long_to = (W, w) if W >= H else (H, h)
    if long_to * 4 < long_from * 3:
        f = a[..., :3].astype("f8")
        f = shrink(shrink(f, h).transpose(1, 0, 2), w).transpose(1, 0, 2)
        return f, 1
    f = np.stack([np.asarray(Image.fromarray(a[..., c].astype("f4"), "F")
                             .resize((w, h), Image.Resampling.BICUBIC)) for c in range(3)], -1)
    return np.clip(f, 0, 255), 1

def run(a, jobs):
    h, w = a.shape[:2]
    a.tofile(f"{folder}/in.raw")
    words = []
    for n, (turns, W, H, smooth, bw, bh) in enumerate(jobs):
        words += [turns, W, H, int(smooth), bw, bh, f"{folder}/out{n}.raw"]
    p = subprocess.run([check, f"{folder}/in.raw", str(w), str(h), folder, *map(str, words)],
                       capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, (p.returncode, p.stderr[-600:], (w, h), jobs)
    assert p.stderr.count("allocations=0 ") == len(jobs), p.stderr
    out = []
    for n, (turns, W, H, *_) in enumerate(jobs):
        b = np.fromfile(f"{folder}/out{n}.raw", "u1").reshape(H, W, 4)
        assert not b[..., 3].any()
        out.append(b[..., :3])
    return out, p.stderr

SIZES = [(1, 1), (63, 65), (64, 64), (129, 100), (100, 129), (65, 1), (1, 200), (300, 20)]
worst = 0.0
for n in range(rounds):
    w, h = SIZES[n] if n < len(SIZES) else chance.integers(1, 420, 2)
    kind = ("noise", "lines", "flat")[n % 3]
    a = picture(w, h, kind)
    jobs, wanted = [], []
    for k in range(8):
        turns = int(k % 4)
        zoom = 100 if k < 4 else int(chance.integers(12, 320))
        flat_w, flat_h = max(1, round(w * zoom / 100)), max(1, round(h * zoom / 100))
        smooth = bool(k != 7)
        shown = (flat_w, flat_h) if turns % 2 == 0 else (flat_h, flat_w)
        block = [(128, 64), (64, 128), (37, 29), (90, 91)][int(chance.integers(0, 4))]
        jobs.append((turns, *shown, smooth, *block))
        e, allowed = expected(a, flat_w, flat_h, smooth)
        wanted.append((np.rot90(e, -turns), allowed))
    got, _ = run(a, jobs)
    for job, g, (e, allowed) in zip(jobs, got, wanted):
        off = np.abs(g - e).max()
        assert off <= allowed, ("wrong pixels", (w, h), kind, job, off)
        worst = max(worst, off)
        if kind == "flat":
            assert (g == a[0, 0, :3]).all(), ("a flat colour changed", (w, h), job)
# 150 weights for each pixel: rounding them must not darken a white picture.
a = np.full((150, 15000, 4), 255, "u1")
a[..., 3] = 0
assert (run(a, [(0, 100, 1, True, 128, 64)])[0][0] == 255).all(), "white became darker"
print(f"{rounds} pictures, {8 * rounds} views, at most {worst:.2f} levels off")

for w, h in ((1920, 1080), (3840, 2160)):
    a = picture(w, h, "lines")
    jobs = [(0, w, h, 1, 128, 64), (1, h, w, 1, 128, 64), (0, w * 97 // 100, h * 97 // 100, 1, 128, 64),
            (0, w // 2, h // 2, 1, 128, 64)]
    print(w, h, [int(l.split()[0][3:]) / 1000 for l in run(a, jobs)[1].splitlines()], "ms: plain, "
          "turned, 97%, 50%")
print("ok")
