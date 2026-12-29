"""Writes keys/names.blood: the symbols that Wayland's keymaps give by name.
Usage: keynames.py keys/letters.blood xkbcommon-keysyms.h... > keys/names.blood
Only symbols that the program can use are kept: what types something, waits for a letter, moves
the caret, or switches a virtual modifier. Any other name gives no symbol."""
import re
import sys

# The symbols that keymaps bind to virtual modifiers, found in 3,042 keymaps.
SWITCHES = {0xFE03, 0xFE04, 0xFE05, 0xFE11, 0xFE12, 0xFE13, 0xFF14, 0xFF20, 0xFF2D, 0xFF7F,
            *range(0xFFE7, 0xFFEF)}
CONTROLS = {0xFF08, 0xFF09, 0xFF0D, 0xFF1B, 0xFFFF, *range(0xFF50, 0xFF58), *range(0xFF80, 0xFFBE)}


def hashed(name):
    value = 0x811C9DC5
    for byte in name.encode():
        value = (value ^ byte) * 0x01000193 & 0xFFFFFFFF
    return value


table = open(sys.argv[1]).read().split("TABLE", 1)[1]
letters = {int(v, 16) for v in re.findall(r"0x([0-9A-F]+)u16", table)[::2]}


def is_kept(s):
    return (0x20 <= s < 0x7F or 0xA0 <= s <= 0xFF or s in letters or 0xFE50 <= s < 0xFE7E
            or s in SWITCHES or s in CONTROLS or 0x01000000 <= s <= 0x0110FFFF)


names = {}
for path in sys.argv[2:]:
    for name, value in re.findall(r"#define XKB_KEY_(\w+)\s+0x([0-9a-fA-F]+)", open(path).read()):
        names[name] = int(value, 16)
assert len({hashed(n) for n in names}) == len(names), "two names share a hash"
kept = sorted((hashed(n), s) for n, s in names.items() if is_kept(s))
print("""/// Written by tools/keynames.py. Do not edit.
namespace keys

/// The hash of each symbol's name in rising order, followed by the symbol.""")
print(f"const NAMES: u64 = {len(kept)}u64")
print(f"const NAMED: [u32; {2 * len(kept)}] = [")
row = "   "
for name, symbol in kept:
    item = f" 0x{name:X}u32, 0x{symbol:X}u32,"
    if len(row + item) > 100:
        print(row)
        row = "   "
    row += item
print(row + "\n]")
