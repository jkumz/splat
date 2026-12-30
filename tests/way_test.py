"""`splat screen` and `splat full` on sway against a wall of noise, and against `grim`.
Usage: way_test.py SHOT [quick]"""
import io, subprocess, sys
import numpy
from PIL import Image
from wayland_rig import sway, wall

shot, quick = sys.argv[1], len(sys.argv) > 2
TURNS = ["normal", "90", "180", "270", "flipped", "flipped-90", "flipped-180", "flipped-270"]

def picture(*words):
    done = subprocess.run([shot, *words, "-r"], capture_output=True, timeout=20)
    assert done.returncode == 0, done.stderr.decode()
    return numpy.array(Image.open(io.BytesIO(done.stdout)))

def pixels(monitor, raw):
    width, height = monitor.upright()
    return numpy.frombuffer(raw, numpy.uint8).reshape(height, width, 4)[:, :, 2::-1]

def refused(words, *command):
    done = subprocess.run([shot, *command, "-r"], capture_output=True, text=True, timeout=20)
    assert done.returncode == 1 and words in done.stderr, done
    return done

def in_order(found):
    return sorted(found, key=lambda one: (one[0].place, one[0].name))

def grim():
    """The screen by another program, which is right only at scale 1."""
    done = subprocess.run(["grim", "-l", "1", "-"], capture_output=True, check=True)
    return numpy.array(Image.open(io.BytesIO(done.stdout)).convert("RGB"))

for turn in TURNS[:2] if quick else TURNS:
    with sway([f"output HEADLESS-1 mode 1283x722 position 0 0 scale 1 transform {turn}"]):
        client, found = wall()
        want = pixels(*found[0])
        if turn.startswith("flipped") and not numpy.array_equal(grim(), want):
            # sway 1.9 draws the wall wrongly on mirrored monitors. The pictures must still agree.
            print("the wall is wrong at", turn)
            want = grim()
        assert numpy.array_equal(picture("screen"), want), turn
        assert numpy.array_equal(picture("full"), want), turn
        assert numpy.array_equal(grim(), want), "the wall itself is wrong"
        assert numpy.array_equal(picture("screen", "--region", "101x57+33+44"), want[44:101, 33:134]), turn
        refused("no such monitor, there are 1", "screen", "-n", "1")
        refused("outside", "screen", "--region", "10x10+1283+1283")
for scale in ["1.5"] if quick else ["1.1", "1.25", "1.333333", "1.5", "1.7", "2"]:
    with sway([f"output HEADLESS-1 mode 1920x1200 position 0 0 scale {scale} transform 270"]):
        client, found = wall()
        got, want = picture("screen"), pixels(*found[0])
        # The desktop has no place for the last pixels at an odd scale, and shows anything there.
        assert got.shape == want.shape and numpy.array_equal(got[:-2, :-2], want[:-2, :-2]), scale

with sway(["output HEADLESS-1 mode 800x600 position 0 0 scale 1", "output HEADLESS-2 mode 640x480 position 800 100 scale 1 transform 90",
           "output HEADLESS-3 mode 1024x768 position -1024 -50 scale 1"], 3):
    client, found = wall()
    found = in_order(found)
    refused("there are 3 monitors", "screen")
    for index, one in enumerate(found):
        assert numpy.array_equal(picture("screen", "-n", str(index)), pixels(*one)), index
    canvas = numpy.zeros((790, 1024 + 800 + 480, 3), numpy.uint8)
    for monitor, raw in found:
        part, (left, top) = pixels(monitor, raw), monitor.place
        canvas[top + 50:top + 50 + part.shape[0], left + 1024:left + 1024 + part.shape[1]] = part
    assert numpy.array_equal(picture("full"), canvas)
    assert numpy.array_equal(grim(), canvas)
    assert numpy.array_equal(picture("full", "--region", "1500x300+700+31"), canvas[31:331, 700:2200])

# Two scales: the finer monitor keeps its pixels, the other one is enlarged.
with sway(["output HEADLESS-1 mode 1200x900 position 0 0 scale 2", "output HEADLESS-2 mode 640x480 position 600 0 scale 1"], 2):
    client, found = wall()
    fine, coarse = (pixels(*one) for one in in_order(found))
    got = picture("full")
    assert got.shape == (960, 2480, 3) and not got[900:, :1200].any()
    assert numpy.array_equal(got[:900, :1200], fine)
    assert numpy.array_equal(got[:, 1200:], coarse.repeat(2, 0).repeat(2, 1))
with sway(["output HEADLESS-1 mode 1200x900 position 0 0 scale 1.5", "output HEADLESS-2 mode 640x480 position 800 0 scale 1"], 2):
    client, found = wall()
    fine, coarse = (pixels(*one) for one in in_order(found))
    got = picture("full")
    assert got.shape == (900, 2160, 3) and numpy.array_equal(got[:, :1200], fine)
    want = numpy.array(Image.fromarray(coarse).resize((960, 720), Image.BILINEAR)).astype(int)
    assert abs(got[:720, 1200:].astype(int) - want).max() <= 2, abs(got[:720, 1200:].astype(int) - want).max()
print("ok")
