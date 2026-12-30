"""Real server: `splat` must equal xwd. Usage: shot_test.py SHOT WORK PIL_PATH.
Needs DISPLAY to point at a running server."""
import os, struct, subprocess, sys
shot, work, pil = sys.argv[1:4]
sys.path.insert(0, pil)
from PIL import Image
os.makedirs(work, exist_ok=True)

def xwd():
    d = subprocess.run(["xwd", "-root", "-silent"], check=True, stdout=subprocess.PIPE).stdout
    h = struct.unpack(">25I", d[:100])
    start = h[0] + h[19] * 12
    return Image.frombuffer("RGB", (h[4], h[5]), d[start:], "raw", "BGRX", h[12], 1)

def run(*args, code=0, **kw):
    r = subprocess.run([shot, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kw)
    assert r.returncode == code, (args, r.returncode, r.stderr)
    return r

def equal(path, want, what):
    got = Image.open(path)
    got.load()
    assert got.mode == "RGB" and got.size == want.size, (what, got.mode, got.size, want.size)
    assert got.tobytes() == want.tobytes(), what + " differs from xwd"
    print("ok", what, got.size)

monitors = []
for line in subprocess.run(["xrandr", "--listmonitors"], check=True, text=True,
                           stdout=subprocess.PIPE).stdout.splitlines()[1:]:
    size, x, y = line.split()[2].split("+")
    w, h = (int(v.split("/")[0]) for v in size.split("x"))
    monitors.append((int(x), int(y), int(x) + w, int(y) + h))
screen = xwd()
whole = Image.new("RGB", screen.size)
for m in monitors:
    whole.paste(screen.crop(m), m[:2])
box = (min(m[0] for m in monitors), min(m[1] for m in monitors),
       max(m[2] for m in monitors), max(m[3] for m in monitors))
whole = whole.crop(box)

full = f"{work}/full.png"
for f in os.listdir(work):
    os.remove(f"{work}/{f}")
assert run("full", "-p", full).stdout.decode().strip() == full
equal(full, whole, "full")
second = run("full", "-p", full).stdout.decode().strip()
assert second == f"{work}/full_1.png", second
for i, m in enumerate(monitors):
    out = f"{work}/m{i}.png"
    run("screen", "-n", str(i), "-p", out)
    equal(out, screen.crop(m), f"screen {i}")
    out = f"{work}/r{i}.png"
    run("screen", "-n", str(i), "--region", "33x21+7+5", "-p", out)
    equal(out, screen.crop((m[0] + 7, m[1] + 5, m[0] + 40, m[1] + 26)), f"region on {i}")
    out = f"{work}/p{i}.png"
    subprocess.run(["python3", "-I", os.path.join(os.path.dirname(__file__), "warp.py"),
                    str(m[0] + 3), str(m[1] + 3)], check=True)
    run("screen", "-p", out)
    equal(out, screen.crop(m), f"screen under pointer {i}")
raw = run("full", "-r").stdout
assert raw == open(full, "rb").read()
print("ok raw equals the file")

# A suffix or the settings choose the kind of file. The clipboard and standard output stay PNG.
for suffix, kind in {"jpg": "JPEG", "JPEG": "JPEG", "bmp": "BMP", "ppm": "PPM", "tiff": "TIFF", "webp": "WEBP"}.items():
    out = run("full", "-p", f"{work}/kind.{suffix}").stdout.decode().strip()
    assert out == f"{work}/kind.{suffix}", out
    got = Image.open(out)
    assert got.format == kind and got.size == whole.size, (suffix, got.format)
    if kind != "JPEG":
        assert got.convert("RGB").tobytes() == whole.tobytes(), suffix
run("full", "-p", f"{work}/kind.gif", code=1)
assert run("full", "-p", f"{work}/kind").stdout.decode().strip() == f"{work}/kind.png"
folder = f"{work}/home/shots"
for path in (folder, f"{work}/home/.config/splat"):
    os.makedirs(path, exist_ok=True)
for f in os.listdir(folder):
    os.remove(f"{folder}/{f}")
with open(f"{work}/home/.config/splat/splat.ini", "w") as f:
    f.write(f"[General]\nsavePath={folder}\nfilenamePattern=my shot%%\nsaveAsFileExtension=jpg\n")
env = {k: v for k, v in os.environ.items() if k != "XDG_CONFIG_HOME"} | {"HOME": f"{work}/home"}
env.setdefault("XAUTHORITY", os.path.expanduser("~/.Xauthority"))
said = [run("full", env=env).stdout.decode().strip() for _ in range(2)]
assert said == [f"{folder}/my shot%.jpg", f"{folder}/my shot%_1.jpg"], said
assert Image.open(said[1]).format == "JPEG"
assert run("full", "-r", env=env).stdout == raw
print("ok kinds of files")
