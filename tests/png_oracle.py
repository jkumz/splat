"""Checks png_check output against Pillow, an independent decoder.

Usage: python3 -I png_oracle.py PNG_CHECK WORKDIR [PICTURE.png ...]
"""
import concurrent.futures
import io
import subprocess
import sys
import zlib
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


def check_profile(size):
    """Pillow reads the same profile back, and the pixels are the same."""
    profile = rng.integers(0, 256, size, np.uint8).tobytes()
    pixels = rng.integers(0, 256, (5, 40, 4), np.uint8)
    raw, icc, out = WORK / "icc.rgba", WORK / "icc.icc", WORK / f"icc-{size}.png"
    raw.write_bytes(pixels.tobytes())
    icc.write_bytes(profile)
    run = subprocess.run([PROGRAM, raw, "40", "5", out, "rgb", icc], capture_output=True, text=True,
                         check=False)
    if size == 0 or size > 1 << 20:
        return None if run.returncode else f"FAIL profile {size}: accepted"
    if run.returncode or "allocations=0 " not in run.stderr:
        return f"FAIL profile {size}: exit {run.returncode} {run.stderr[-300:]}"
    data = out.read_bytes()
    at = 8
    while at < len(data):
        end = at + 12 + int.from_bytes(data[at:at + 4])
        if zlib.crc32(data[at + 4:end - 4]) != int.from_bytes(data[end - 4:end]):
            return f"FAIL profile {size}: checksum of {data[at + 4:at + 8]}"
        at = end
    image = Image.open(out)
    if image.info.get("icc_profile") != profile:
        return f"FAIL profile {size}: another profile"
    same = np.array_equal(np.asarray(image), pixels[..., :3])
    return None if same else f"FAIL profile {size}: pixels differ"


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
SIZES = (0, 1, 548, 4096, 65535, 65536, 131070, 131071, 1 << 20, (1 << 20) + 1)
wrong = [r for r in map(check_profile, SIZES) if r]
print(f"{len(SIZES) - len(wrong)} of {len(SIZES)} profiles right", *wrong, sep="\n")
failures += wrong
for path in sys.argv[3:]:
    pixels = np.asarray(Image.open(path).convert("RGBA"))
    line = check((Path(path).stem, pixels, "rgb", True))
    print(line)
    failures += [line] if not line.startswith("ok") else []
sys.exit(bool(failures))
