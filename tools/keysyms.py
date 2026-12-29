"""Writes keys/letters.blood: which character each old X11 key symbol stands for.
Usage: keysyms.py keysymdef.h > keys/letters.blood
Symbols from 0x01000000 on hold the character themselves, and Latin-1 needs no table."""
import re
import sys

pairs = {}
for line in open(sys.argv[1]):
    found = re.match(r"#define XK_\w+\s+0x([0-9a-f]+)\s*/\*[(<]?\s*U\+([0-9A-F]{4,6})", line)
    if found:
        symbol, point = (int(v, 16) for v in found.groups())
        if 0x100 <= symbol < 0xFE00:
            pairs.setdefault(symbol, point)
assert all(p < 65536 for p in pairs.values())
print("""/// Written by tools/keysyms.py. Do not edit.
namespace keys

/// Key symbols in rising order, each followed by its character.""")
print(f"const LETTERS: u64 = {len(pairs)}u64")
print(f"const TABLE: [u16; {2 * len(pairs)}] = [")
row = "   "
for symbol in sorted(pairs):
    item = f" 0x{symbol:X}u16, 0x{pairs[symbol]:X}u16,"
    if len(row + item) > 100:
        print(row)
        row = "   "
    row += item
print(row + "\n]")
