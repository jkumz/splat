"""Private memory of `splat full -r` just before it ends. Usage: shot_memory.py SHOT"""
import re, subprocess, sys, time
whole = len(subprocess.run([sys.argv[1], "full", "-r"], stdout=subprocess.PIPE).stdout)
p = subprocess.Popen([sys.argv[1], "full", "-r"], stdout=subprocess.PIPE, bufsize=0)
left = whole - 90_000 # more than a pipe holds, so the program is stopped in a write
assert left > 0, "picture too small to stop the program near its end"
while left > 0:
    left -= len(p.stdout.read(min(left, 65536)))
time.sleep(0.1)
text = open(f"/proc/{p.pid}/status").read() + open(f"/proc/{p.pid}/smaps_rollup").read()
for key in ("VmHWM", "Private_Dirty", "Pss_Shmem"):
    print(key, re.search(key + r":\s+(\d+) kB", text)[1], "kB")
p.stdout.read()
p.wait()
