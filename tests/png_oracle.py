"""Checks png_check output against Pillow, an independent decoder.

Usage: python3 -I png_oracle.py PNG_CHECK WORKDIR [PICTURE.png ...]
"""
import concurrent.futures
import io
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

PROGRAM, WORK = sys.argv[1], Path(sys.argv[2])
SIZE_LIMIT = 1.03  # against Pillow level 6
WORK.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(7)


def patterns(width, height):
    yield "flat", np.full((height, width, 4), 77, np.uint8)
    yield "noise", rng.integers(0, 256, (height, width, 4), np.uint8)
    y, x = np.mgrid[0:height, 0:width]
    yield "ramp", np.stack([x % 256, y % 256, (x + y) % 256, x * 0 + 255], -1).astype(np.uint8)
    yield "text", np.repeat((rng.random((height, width, 1)) < 0.1), 4, 2).astype(np.uint8) * 200


def distant(width, height):
    """Noise repeated 15 rows later, so matches sit near the end of the 32 KiB history."""
    rows = rng.integers(0, 256, (15, width, 4), np.uint8)
    pixels = np.tile(rows, (height // 15 + 1, 1, 1))[:height].copy()
    fresh = rng.random(height) < 0.3
    pixels[fresh] = rng.integers(0, 256, (int(fresh.sum()), width, 4), np.uint8)
    return pixels


def check(case):
    name, pixels, mode, sized = case
    height, width = pixels.shape[:2]
    raw, out = WORK / f"{name}.rgba", WORK / f"{name}.png"
    raw.write_bytes(pixels.tobytes())
    run = subprocess.run([PROGRAM, raw, str(width), str(height), out, mode],
                         capture_output=True, text=True, check=False)
    raw.unlink()
    if run.returncode:
        return f"FAIL {name}: exit {run.returncode} {run.stderr[-300:]}"
    channels = 3 if mode == "rgb" else 4
    image = Image.open(out)
    image.load()
    if image.mode != mode.upper() or not np.array_equal(np.asarray(image), pixels[..., :channels]):
        return f"FAIL {name}: pixels differ"
    if "allocations=0 " not in run.stderr:
        return f"FAIL {name}: {run.stderr}"
    if not sized:
        out.unlink()
        return None
    reference = io.BytesIO()
    Image.fromarray(pixels[..., :channels]).save(reference, "PNG", compress_level=6)
    ratio = out.stat().st_size / len(reference.getvalue())
    flag = "ok  " if ratio <= SIZE_LIMIT else "SIZE"
    return f"{flag} {name}: {out.stat().st_size} bytes, {ratio:.3f} of Pillow, {run.stderr.strip()}"


cases = [(f"{kind}-{w}x{h}-{mode}", p, mode, False)
         for w in [*range(1, 41), 257, 16384] for h in (1, 9)
         for mode in ("rgb", "rgba") for kind, p in patterns(w, h)]
cases += [(f"{kind}-tall-{mode}", p, mode, False) for mode in ("rgb", "rgba")
          for kind, p in patterns(700, 900)]
cases += [("distant-rgb", distant(720, 900), "rgb", False),
          ("distant-rgba", distant(540, 900), "rgba", False)]
with concurrent.futures.ThreadPoolExecutor(3) as pool:
    failures = [r for r in pool.map(check, cases) if r]
print(f"{len(cases) - len(failures)} of {len(cases)} generated pictures match", *failures[:10], sep="\n")
for path in sys.argv[3:]:
    pixels = np.asarray(Image.open(path).convert("RGBA"))
    line = check((Path(path).stem, pixels, "rgb", True))
    print(line)
    failures += [line] if not line.startswith("ok") else []
sys.exit(bool(failures))
