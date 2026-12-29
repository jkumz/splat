"""Compares the keymap reader with libxkbcommon: every key, 256 modifier states, every group.
Usage: keymap_test.py PROGRAM ORACLE.so [FILE_OR_FOLDER...]
Without files it makes the keymaps of all layouts, all options, and mixes of layouts."""
import collections
import ctypes
import glob
import os
import random
import re
import subprocess
import sys
import tempfile
from multiprocessing import Pool

import numpy as np

# libxkbcommon 1.6 and 1.13 disagree about these: whether Caps Lock changes sharp s and the letters
# with a titlecase form, and whether raised letters are small ones, which decides about Caps Lock
# with AltGr on 13 layouts for the Mac and others.
UNSETTLED = [ord(c) for c in "ßªʷჼᵈⁿǄǇǊǱ"]
RECORD = 1 + 4 * 4 * 256
program, library = sys.argv[1:3]
table = open(os.path.join(os.path.dirname(__file__), "../keys/names.blood")).read().split("[")[2]
KNOWN = np.array(sorted({int(v, 16) for v in re.findall(r"0x([0-9A-F]+)u32", table)[1::2]}))


def make(folder):
    lib = ctypes.CDLL(library)
    text = open("/usr/share/X11/xkb/rules/base.lst").read()
    parts = {p.split("\n", 1)[0].strip(): p for p in text.split("\n! ")}
    layouts = [(m[1], "") for m in re.finditer(r"\n +(\S+)", parts["layout"])]
    variants = [(m[2], m[1]) for m in re.finditer(r"\n +(\S+) +(\S+):", parts["variant"])]
    options = re.findall(r"\n +(\S+:\S+)", parts["option"])
    chance = random.Random(1)
    wanted = [(a, b, "") for a, b in layouts + variants]
    wanted += [("us,de", ",", o) for o in options]
    for _ in range(200):
        some = chance.sample(layouts + variants, chance.randint(2, 4))
        wanted.append((",".join(a for a, _ in some), ",".join(b for _, b in some),
                       ",".join(chance.sample(options, chance.randint(0, 3)))))
    for i, names in enumerate(wanted):
        lib.oracle_make(*(n.encode() for n in names), f"{folder}/{i}.xkb".encode())


def kept(symbols):
    plain = (symbols >= 0x01000000) & (symbols <= 0x0110FFFF)
    return np.where(np.isin(symbols, KNOWN) | plain, symbols, 0)


def points(symbols, lib):
    """Two symbols can type the same letter, and capitals are made from letters."""
    distinct, place = np.unique(symbols, return_inverse=True)
    return np.array([lib.xkb_keysym_to_utf32(int(s)) for s in distinct])[place]


def check(files):
    lib = ctypes.CDLL(library)
    out = subprocess.run([program, *files], stdout=subprocess.PIPE).stdout
    size = 1 + 256 * RECORD
    if len(out) != len(files) * size:
        return [(files[len(out) // size], "the program ended")], 0
    wrong, states = [], 0
    row = (ctypes.c_uint32 * 256)()
    for i, path in enumerate(files):
        groups = lib.oracle_load(open(path, "rb").read())
        record = np.frombuffer(out, np.uint8, size, i * size)
        if (groups > 0) != bool(record[0]):
            wrong.append((path, f"read {record[0]}, oracle {groups}"))
            continue
        ours = record[1:].reshape(256, RECORD)
        for code in range(8, 256):
            mine = ours[code, 1:].copy().view("<u4").reshape(4, 256)
            for group in range(groups):
                lib.oracle_fill(code, group, row)
                right = kept(np.ctypeslib.as_array(row).copy())
                left = kept(mine[group].copy())
                states += 256
                # Numbers for Latin letters that are not the usual ones. No keymap by name has them.
                odd = (right >= 0x01000080) & (right <= 0x010000FF)
                bad = np.flatnonzero((left != right) & ~odd)
                if len(bad):
                    mine_types, theirs = points(left[bad], lib), points(right[bad], lib)
                    bad = bad[~np.isin(mine_types, UNSETTLED) & ~np.isin(theirs, UNSETTLED)]
                if len(bad) and (points(left[bad], lib) != points(right[bad], lib)).any():
                    wrong.append((path, code, group, len(bad), hex(bad[0]),
                                  hex(left[bad[0]]), hex(right[bad[0]])))
                if group == 0 and right[0] and ours[code, 0] != lib.oracle_repeats(code):
                    wrong.append((path, code, "repeat"))
    return wrong, states


with tempfile.TemporaryDirectory() as folder:
    if len(sys.argv) == 3:
        make(folder)
    given = sys.argv[3:] or [folder]
    files = [f for g in given for f in (sorted(glob.glob(g + "/*.xkb")) if os.path.isdir(g) else [g])]
    assert files, "no keymaps"
    with Pool(4) as pool:
        results = pool.map(check, [files[i:i + 8] for i in range(0, len(files), 8)])
wrong = [w for r in results for w in r[0]]
for w in wrong[:10]:
    print(*w)
print(f"{len(files)} keymaps, {sum(r[1] for r in results)} states, {len(wrong)} differences")
sys.exit(bool(wrong))
