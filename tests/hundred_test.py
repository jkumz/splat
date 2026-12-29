"""Many captures in a row, with the picture copied, saved or dropped. Usage: hundred_test.py SHOT
XCLIP COUNT. Needs DISPLAY and a session bus. Prints the resident's private memory."""
import os, statistics, subprocess, sys, time
shot, xclip, count = sys.argv[1], sys.argv[2], int(sys.argv[3])
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
from xclient import Client
x = Client()
p = subprocess.Popen([shot])
time.sleep(1)
os.sync()

def memory(pid, *names):
    with open(f"/proc/{pid}/smaps_rollup") as f:
        return sum(int(l.split()[1]) for l in f if l.split(":")[0] in names)

def children():
    with open(f"/proc/{p.pid}/task/{p.pid}/children") as f:
        return [int(c) for c in f.read().split()]

def private():
    return memory(p.pid, "Private_Dirty")

def wait_for(done, what, wait=20):
    end = time.time() + wait
    while not done():
        assert time.time() < end, what
        time.sleep(0.005)

first, seen, opened, peak = private(), [], [], 0
for i in range(count):
    started = time.time()
    x.key(0xFF61)
    wait_for(lambda: children() and not x.grab(), "no selector")
    opened.append(time.time() - started)
    peak = max(peak, memory(children()[0], "Private_Dirty", "Private_Clean"))
    x.key("a", "control")
    if i % 3 == 2:
        x.key(0xFF1B)
        x.key(0xFF1B)
    else:
        x.key("sc"[i % 3], "control")
    wait_for(lambda: not children(), "the capture did not end")
    seen.append(private())
paste = subprocess.run([xclip, "-o", "-selection", "clipboard", "-t", "image/png"],
                       stdout=subprocess.PIPE, timeout=20).stdout
assert paste.endswith(b"IEND\xaeB`\x82")
after = private()
fds = len(os.listdir(f"/proc/{p.pid}/fd"))
p.terminate()
assert p.wait(5) == 0
assert max(seen + [after]) <= first + 64, (first, max(seen), after)
print(f"{x.width}x{x.height}, {count} captures: resident {first} KiB before, {max(seen)} at most, "
      f"{after} after pasting {len(paste) >> 10} KiB, {fds} open files")
print(f"selector open after {statistics.median(opened) * 1000:.0f} ms (median), "
      f"{max(opened) * 1000:.0f} ms (worst), and its private memory {peak} KiB")
print("ok")
