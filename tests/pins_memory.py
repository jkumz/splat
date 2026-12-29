"""Memory of the program that shows pins, and of the display. Usage: pins_memory.py SHOT FOLDER
[PINS]. Needs a running X server that nobody else uses, best a fresh one."""
import os, socket, subprocess, sys, time
sys.argv = [sys.argv[0], sys.argv[1], "none", sys.argv[2], "none"] + sys.argv[3:]
os.environ["ONLY"] = "nothing"
# A program's stack holds its environment, so a long one would count as ours.
for name in set(os.environ) - {"ONLY", "DISPLAY", "HOME", "PATH", "XAUTHORITY", "XCLIP", "XDG_RUNTIME_DIR"}: del os.environ[name]
here = os.path.dirname(os.path.abspath(__file__))
exec(open(f"{here}/pins_test.py").read())
count = int(sys.argv[5]) if len(sys.argv) > 5 else 1000

def private(pid):
    text = open(f"/proc/{pid}/smaps_rollup").read()
    return sum(int(text.split(k + ":")[1].split()[0]) for k in ("Private_Dirty", "Private_Clean")), \
        int(text.split("Private_Dirty:")[1].split()[0]), int(text.split("Rss:")[1].split()[0])

def mapped(pid):
    return sum(int(l.split()[1]) for l in open(f"/proc/{pid}/smaps") if l.startswith("Size:"))

def files(pid): return len(os.listdir(f"/proc/{pid}/fd"))

def server():
    peer = c.socket.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
    return struct.unpack("3i", peer)[0]

x = server()
c.sync()
before = private(x)[1]
whole = f"{c.width}x{c.height}+0+0"
first = pin(0, 0, c.width, c.height)
pid, = processes()
time.sleep(1)
print("one pin of the whole screen", whole, private(pid), "KiB private, private dirty, RSS")
picture, held = c.width * c.height * 4 // 1024, private(x)[1] - before
print("the display holds", held, "KiB more; picture", picture)
# A compositor keeps every window's picture. Without one nobody may.
composited = struct.unpack_from("<I", c.call(23, 0, struct.pack("<I", atom("_NET_WM_CM_S0"))), 8)[0]
assert composited or held < picture // 8, "the display holds the picture"
small = pin(X + 10, Y + 10, 300, 200)
time.sleep(0.4)
def use(win):
    x, y, w, h = place(win)
    c.move(x + w // 2, y + h // 2)
    c.click()
    c.key("r")
    c.click(4)
    c.click(3)
    c.sync()
    until(menu)
    c.key(ESCAPE)
    until(lambda: not menu())
    c.click(5)
    c.key("l")
    c.sync()
use(small)
time.sleep(0.2)
start, size, open_files = private(pid), mapped(pid), files(pid)
print("after zoom, turn and menu", start, "mapped", size)
begin = time.time()
for n in range(count):
    p = subprocess.run([shot, "screen", "--pin", "--region", f"40x30+{X + 60}+{Y + 60}"])
    assert p.returncode == 0
    if n % 50 == 0:
        win = [w for w in pins() if w not in (first, small)][0]
        use(win)
    # The newest is on top, and Escape needs the focus.
    c.move(X + 80, Y + 75)
    c.click()
    c.key(ESCAPE)
    if n % 50 == 0 or n == count - 1:
        until(lambda: len(pins()) == 2)
        assert processes() == [pid]
end = private(pid)
print(f"after {count} more pins", end, "mapped", mapped(pid), f"{time.time() - begin:.0f} s")
assert mapped(pid) == size, "it took more memory"
assert files(pid) == open_files, "files of closed pins are still open"
assert end[1] - start[1] <= 16 and end[1] <= 512, "more than allowed"
print("the display holds", private(x)[1] - before, "KiB more")
end_all()
print("ok")
