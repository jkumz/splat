"""Changes keymaps at random. The reader may read or refuse them, but it must always end.
Usage: keymap_fuzz.py PROGRAM SEED KEYMAP..."""
import random
import subprocess
import sys
import tempfile
import time

program, seed, *paths = sys.argv[1:]
chance = random.Random(int(seed))
texts = [open(p, "rb").read() for p in paths]
WORDS = [*(bytes([b]) for b in b'{}[];,="<>()+\\\0'), b"4294967296", b"-1", b"0x", b"none", b"key",
         b"Level255", b"Group9", b"type", b"actions[1]= [", b"virtualMods= 0xffffffff", b"\xff"]


def changed():
    text = bytearray(chance.choice(texts))
    for _ in range(chance.choice((1, 1, 2, 5))):
        at, kind = chance.randrange(len(text)), chance.randrange(5)
        if kind == 0:
            text[at] = chance.randrange(256)
        elif kind == 1:
            del text[at:at + chance.randrange(1, 200)]
        elif kind == 2:
            text[at:at] = chance.choice(WORDS)
        elif kind == 3:
            text[at:at] = text[at:at + chance.randrange(1, 3000)]
        else:
            del text[at:]
        text = text or bytearray(b"x")
    return bytes(text)


ended, tried, read = time.time() + 40, 0, 0
with tempfile.TemporaryDirectory() as folder:
    names = [f"{folder}/{i}" for i in range(50)]
    while time.time() < ended:
        for name in names:
            with open(name, "wb") as file:
                file.write(changed())
        run = subprocess.run([program, *names], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             timeout=20)
        size = len(run.stdout) // len(names)
        if run.returncode:
            print(run.stderr[-300:].decode())
            sys.exit(f"failed after {tried} keymaps, seed {seed}")
        read += sum(run.stdout[i * size] for i in range(len(names)))
        tried += len(names)
print(f"{tried} changed keymaps, {read} read, the others refused")
