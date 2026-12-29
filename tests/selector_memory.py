"""Memory and delays of the selector. Usage: selector_memory.py SHOT. Needs DISPLAY."""
import os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xclient import Client
x = Client()

def memory(pid):
    found = {}
    for line in open(f"/proc/{pid}/smaps_rollup"):
        words = line.split()
        if words[0] in ("Rss:", "Private_Dirty:", "Private_Clean:", "Shared_Dirty:"):
            found[words[0][:-1]] = int(words[1])
    return found

def ticks(pid):
    with open(f"/proc/{pid}/stat") as f:
        fields = f.read().rsplit(")", 1)[1].split()
    return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")

began = time.time()
p = subprocess.Popen([sys.argv[1], "gui", "-g"], stdout=subprocess.PIPE)
while x.grab():
    time.sleep(0.002)
print("input taken after ms", round((time.time() - began) * 1000))
picture = x.width * x.height * 4 // 1024
time.sleep(1)
print("picture KB", picture, "open", memory(p.pid))
x.drag((200, 150), (300, 300), (x.width - 200, x.height - 250))
time.sleep(0.5)
print("selected", memory(p.pid))
before = ticks(p.pid)
x.key("p")
x.move(400, 400)
x.press()
count = 1000
for i in range(count):
    x.move(400 + i % 500, 400 + i // 3)
    x.sync()
    time.sleep(0.001)
x.release()
x.sync()
time.sleep(0.5)
print("pencil: ms of CPU per movement", round((ticks(p.pid) - before) * 1000 / count, 3))
print("one stroke", memory(p.pid))
x.key("p")
x.key("t")
x.move(600, 900)
x.click()
x.sync()
time.sleep(0.5)
print("text opened", memory(p.pid))
before = ticks(p.pid)
for i in range(200):
    x.key("abcdefg hij"[i % 11])
    time.sleep(0.002)
time.sleep(0.5)
print("typing: ms of CPU per letter", round((ticks(p.pid) - before) * 1000 / 200, 3))
print("one text", memory(p.pid))
x.key(0xFF1B)
x.key(0xFF1B)
before = ticks(p.pid)
time.sleep(3)
print("CPU seconds in 3 idle seconds", round(ticks(p.pid) - before, 3))
x.key(0xFF1B)
x.key(0xFF1B)
p.wait(5)
