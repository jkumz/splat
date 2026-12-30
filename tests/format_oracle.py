"""Checks the picture writer against libjpeg and Pillow.

JPEG files must be the same, byte for byte, as libjpeg's. The others are read back and compared
pixel by pixel. Usage: format_oracle.py FORMAT_CHECK_BINARY
"""

import io
import random
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy
from PIL import Image, ImageCms

CHECK = sys.argv[1]
SIZES = [(1, 1), (2, 1), (1, 2), (7, 9), (8, 8), (9, 7), (15, 17), (16, 16), (17, 15), (33, 41), (64, 24), (251, 130)]
QUALITIES = [0, 1, 10, 49, 50, 75, 90, 91, 100]


def pictures(rng, width, height):
    noise = numpy.frombuffer(rng.randbytes(width * height * 4), numpy.uint8).reshape(height, width, 4)
    yield "noise", noise
    yield "extremes", (noise > 127).astype(numpy.uint8) * 255
    y, x = numpy.mgrid[0:height, 0:width]
    yield "slope", numpy.stack([x * 3 % 256, y * 5 % 256, (x + y) % 256, x * 0], 2).astype(numpy.uint8)
    yield "white", numpy.full((height, width, 4), 255, numpy.uint8)


def write(folder, pixels, suffix, quality, profile=b"", size=None):
    height, width = size or pixels.shape[:2]
    (folder / "in").write_bytes(pixels.tobytes())
    (folder / "profile").write_bytes(profile)
    arguments = [CHECK, folder / "in", str(width), str(height), folder / "out", suffix, str(quality)]
    done = subprocess.run(arguments + ([folder / "profile"] if profile else []), capture_output=True, text=True)
    return done, (folder / "out").read_bytes() if done.returncode == 0 else b""


def jpeg_of(pixels, quality, profile):
    out = io.BytesIO()
    picture = Image.fromarray(pixels[:, :, :3].copy())
    # Qt keeps full colour above 90.
    picture.save(out, "JPEG", quality=quality or 1, subsampling=0 if quality > 90 else 2, icc_profile=profile or None)
    return out.getvalue()


def main():
    rng = random.Random(6)
    icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    files = 0
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)

        def check(what, pixels, suffix, quality, profile=b""):
            nonlocal files
            done, data = write(folder, pixels, suffix, quality, profile)
            assert done.returncode == 0, (what, suffix, quality, done.stderr[-600:])
            assert "allocations=0" in done.stderr, (what, suffix, done.stderr)
            if suffix.lower() in ("jpg", "jpeg"):
                assert data == jpeg_of(pixels, quality, profile), (what, pixels.shape, quality, len(profile))
            else:
                with Image.open(io.BytesIO(data)) as picture:
                    picture.load()
                    assert picture.format == {"bmp": "BMP", "ppm": "PPM", "tif": "TIFF", "tiff": "TIFF", "png": "PNG"}[suffix], suffix
                    assert numpy.array_equal(numpy.asarray(picture.convert("RGB")), pixels[:, :, :3]), (what, suffix, pixels.shape)
                    if suffix in ("tiff", "png"):
                        assert picture.info.get("icc_profile", b"") == profile, (suffix, "profile")
                if suffix == "bmp":
                    assert int.from_bytes(data[2:6], "little") == len(data)
                    if profile:
                        at = 14 + int.from_bytes(data[126:130], "little")
                        assert data[at:at + int.from_bytes(data[130:134], "little")] == profile
            files += 1

        for width, height in SIZES:
            for what, pixels in pictures(rng, width, height):
                for quality in QUALITIES if width < 60 or what != "white" else [75]:
                    check(what, pixels, "jpg", quality)
                if what in ("noise", "slope"):
                    for suffix in ("bmp", "ppm", "tiff", "png"):
                        check(what, pixels, suffix, 75)
                        check(what, pixels, suffix, 75, icc)
        wide = next(pictures(rng, 16384, 19))[1]
        for suffix in ("JPEG", "bmp", "ppm", "tif", "png"):
            check("wide", wide, suffix, 75)
        # More rows than one buffer of strips holds, and a profile in several parts.
        tall = next(pictures(rng, 3000, 300))[1]
        check("tall", tall, "tiff", 75, icc)
        for size in (65518, 65519, 65520, 200_001):
            check("profile", tall[:9, :9], "jpg", 75, icc + bytes(size - len(icc)))
        # A picture in fewer or more rows than promised, or higher than a JPEG can be, is refused.
        for suffix in ("jpg", "bmp", "ppm", "tiff", "png"):
            for height in (8, 10):
                done, _ = write(folder, tall[:9, :9], suffix, 75, size=(height, 9))
                assert done.returncode != 0 and "png.Error" in done.stderr, (suffix, height, done.stderr[-300:])
        done, _ = write(folder, numpy.zeros((65501, 1, 4), numpy.uint8), "jpg", 75)
        assert "png.Error" in done.stderr
        done, _ = write(folder, tall[:9, :9], "webp", 75)
        assert done.returncode != 0
        screen = numpy.asarray(Image.fromarray(tall).resize((3456, 2234)))
        times = [f"{s} {write(folder, screen, s, 75)[0].stderr.split()[0]}" for s in ("jpg", "png", "bmp", "tiff")]
    print(f"ok: {files} files; 3456x2234 noise: {', '.join(times)}")


main()
