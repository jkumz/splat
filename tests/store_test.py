"""Runs the store test program on many seeds, a full disk, a damaged file and a searchable disk.

Usage: python3 -I store_test.py STORE_CHECK WORKDIR   (needs root for the small disk image)
"""
import concurrent.futures
import subprocess
import sys
from pathlib import Path

PROGRAM, WORK = sys.argv[1], Path(sys.argv[2])
MARKER = b"PLAINTEXT-MARKER"
WORK.mkdir(parents=True, exist_ok=True)
failures = []


def run(*arguments):
    done = subprocess.run([PROGRAM, *map(str, arguments)], capture_output=True, text=True,
                          timeout=100, check=False)
    return done.returncode, done.stderr.strip()


def check(name, good, detail):
    print("ok  " if good else "FAIL", name, detail[-200:].replace("\n", " "))
    if not good:
        failures.append(name)


with concurrent.futures.ThreadPoolExecutor(4) as pool:
    jobs = [(seed, 4000, frames) for seed in range(1, 9) for frames in (16, 64)]
    results = list(pool.map(lambda job: run(WORK, *job), jobs))
bad = [f"{job}: {text}" for job, (code, text) in zip(jobs, results) if code or "ok " not in text]
check(f"random operations, {len(jobs)} runs", not bad, "; ".join(bad) or results[0][1])
check("small session stays in memory", "spills=0 " in (text := run(WORK, 5, 60, 256)[1]), text)
code, text = run(WORK, 6, 4000, 16, 20_000)
check("one flipped bit is refused", code != 0 and "store.Error" in text and "ok " not in text, text)

image, mount = WORK / "disk.img", WORK / "disk"
mount.mkdir(exist_ok=True)
with image.open("wb") as file:
    file.truncate(3 << 20)
subprocess.run(["mkfs.ext4", "-q", "-F", "-O", "^has_journal", image], check=True)
subprocess.run(["mount", "-o", "loop,sync", image, mount], check=True)
try:
    # Large pools fill the disk while pages that were never written are still in memory.
    for frames, seed in ((128, 7), (128, 8), (128, 9), (16, 7)):
        code, text = run(mount, seed, 6000, frames)
        check(f"full disk refuses and keeps everything, {frames} frames",
              code == 0 and "refused=0" not in text, text)
    left = list(mount.glob(".scratch*"))
    check("no file name left", not left, str(left))
finally:
    subprocess.run(["umount", mount], check=True)
data = image.read_bytes()
used = sum(any(data[at:at + 4096]) for at in range(0, len(data), 4096)) * 4096
check("no plaintext on the raw disk", MARKER not in data and used > 1 << 20, f"{used} bytes in use")
sys.exit(bool(failures))
