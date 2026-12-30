"""The desktop comes back when the selector hangs or dies. Usage: hang_test.py SHOT. Needs DISPLAY
and root, because a hang is made by writing an endless loop over the code of the running process."""
import os, signal, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xclient import Client
x = Client()

def start():
    p = subprocess.Popen([sys.argv[1], "gui", "-g"], stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, env={**os.environ, "SPLAT_STATS": "1"})
    end = time.time() + 5
    while x.grab():
        assert time.time() < end, "the selector never took the input"
        time.sleep(0.02)
    time.sleep(0.3)
    return p

def freed(limit):
    began = time.time()
    while not x.grab():
        assert time.time() - began < limit, "the input is still held"
        time.sleep(0.05)
    return round(time.time() - began, 1)

p = start()
x.key("t")
x.move(200, 200)
x.click()
# Pauses, because keys that wait together are shown together.
for c in "some words":
    x.key(c)
    time.sleep(0.05)
x.key(0xFF1B)
x.key("p")
x.press()
for i in range(100):
    x.move(100 + i * 7 % 500, 100 + i * 3)
    x.sync()
    time.sleep(0.005)
x.release()
x.key("p")
for _ in range(20):
    x.key("z", "control")
    time.sleep(0.02)
    x.key("z", "control", "shift")
x.key("q", "control")
_, err = p.communicate(timeout=5)
assert b"allocations=0\n" in err, err
print("ok no memory taken after the first picture")

p = start()
p.kill()
print("ok killed, free after s", freed(2))
p.wait()

p = start()
os.kill(p.pid, signal.SIGSTOP)
time.sleep(0.1)
place = int(open(f"/proc/{p.pid}/syscall").read().split()[-1], 16)
with open(f"/proc/{p.pid}/mem", "r+b", buffering=0) as memory:
    memory.seek(place)
    memory.write(b"\xeb\xfe")
os.kill(p.pid, signal.SIGCONT)
time.sleep(1)
assert p.poll() is None and not x.grab(), "the loop does not run"
print("ok endless loop, free after s", freed(25))
assert p.wait(5) == -signal.SIGALRM
