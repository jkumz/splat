"""Checks text layout and drawing against HarfBuzz and FreeType through Python.

usage: text_test.py TYPE_CHECK REPLAY WORK   (needs uharfbuzz, numpy and Pillow with Raqm)
"""
import os
import random
import subprocess
import sys
import unicodedata

import numpy as np
import uharfbuzz as hb
from PIL import Image, ImageDraw, ImageFont, features

check, replay, work = sys.argv[1:4]
os.makedirs(work, exist_ok=True)
EM = 2048
SIZE = 80
failures = 0


def report(name, ok, detail=""):
    global failures
    failures += not ok
    print(("ok   " if ok else "FAIL ") + name + (" " + detail if detail or not ok else ""))


def layout(text, family="DejaVu Sans", style=0):
    path = os.path.join(work, "record")
    done = subprocess.run([check, "set", family, text, path, str(style)],
                          capture_output=True, text=True)
    if done.returncode != 0:
        raise SystemExit("type_check failed: " + done.stderr[:500])
    lines = done.stdout.splitlines()
    box = [int(v) for v in lines[0].split()[1:5]]
    carets = [tuple(int(v) for v in line.split()[2:]) for line in lines[1:]]
    return box, carets, open(path, "rb").read(), done.stderr


def signed(data):
    return int.from_bytes(data, "little") - (1 << 31)


def glyphs(record):
    size = int.from_bytes(record[2:4], "little")
    count = int.from_bytes(record[4:8], "little")
    at = 32 + (size + 3) // 4 * 4
    outlines = at + 12 * count
    result = []
    for i in range(count):
        g = record[at + 12 * i:at + 12 * i + 12]
        result.append((signed(g[:4]), signed(g[4:8]),
                       outline(record, outlines + int.from_bytes(g[8:], "little"))))
    return result, record[32:32 + size]


def outline(record, at):
    commands = []
    at += 8
    while record[at]:
        kind = record[at]
        points = max(kind, 2) - 1
        at += 1
        values = [int.from_bytes(record[at + 2 * k:at + 2 * k + 2], "little") - 32768
                  for k in range(2 * points)]
        commands.append((kind, *values))
        at += 4 * points
    return commands


def reference(text, path, direction, script):
    """The same through HarfBuzz itself."""
    font = hb.Font(hb.Face(hb.Blob.from_file_path(path)))
    font.scale = (EM, EM)
    buffer = hb.Buffer()
    buffer.add_utf8(text.encode())
    buffer.direction = direction
    buffer.script = script
    hb.shape(font, buffer)
    result = []
    x = 0
    draw = hb.DrawFuncs()
    commands = []
    # Halves are rounded away from zero, as the layout does.
    near = lambda v: int(np.sign(v) * np.floor(abs(v) + 0.5))
    point = lambda v: tuple(near(c) if i % 2 == 0 else -near(c) for i, c in enumerate(v))
    draw.set_move_to_func(lambda *a: commands.append((1, *point(a[:2]))))
    draw.set_line_to_func(lambda *a: commands.append((2, *point(a[:2]))))
    draw.set_quadratic_to_func(lambda *a: commands.append((3, *point(a[:4]))))
    draw.set_cubic_to_func(lambda *a: commands.append((4, *point(a[:6]))))
    for info, place in zip(buffer.glyph_infos, buffer.glyph_positions):
        commands.clear()
        font.draw_glyph(info.codepoint, draw)
        if commands:
            result.append((x + place.x_offset, -place.y_offset, list(commands)))
        x += place.x_advance
    ascent = font.get_font_extents("ltr")
    return result, x, ascent


def compare_shaping():
    fonts = {}
    listing = subprocess.run([check, "fonts", ""], capture_output=True, text=True).stdout
    for line in listing.splitlines():
        rank, member, path = line.split(" ", 2)
        fonts[os.path.basename(path)] = path
    cases = [
        ("Latin", "Office fjord, AVA To 123", "DejaVu Sans", "DejaVuSans.ttf", "ltr", "Latn"),
        ("Latin CFF", "Waffle & Quilt", "Inter", "Inter-Regular.otf", "ltr", "Latn"),
        ("Combining", "e\u0301a\u0308 q\u0323\u0307", "Noto Sans", "NotoSans-Regular.ttf",
         "ltr", "Latn"),
        ("Greek", "Ξεσκεπάζω", "DejaVu Sans", "DejaVuSans.ttf", "ltr", "Grek"),
        ("Thai", "กำลังทดสอบภาษาไทยที่นี่", "Noto Sans Thai", "NotoSansThai-Regular.ttf",
         "ltr", "Thai"),
        ("Arabic", "السلام عليكم", "DejaVu Sans", "DejaVuSans.ttf", "rtl", "Arab"),
        ("Devanagari", "क्षत्रिय हिन्दी", "Noto Sans Devanagari",
         "NotoSansDevanagari-Regular.ttf", "ltr", "Deva"),
    ]
    for name, text, family, file, direction, script in cases:
        if file not in fonts:
            print("skip", name, "without", file)
            continue
        box, carets, record, _ = layout(text, family)
        mine, stored = glyphs(record)
        want, width, _ = reference(text, fonts[file], direction, script)
        # The baseline depends on the line, so heights are compared among glyphs.
        base = mine[0][1] - want[0][1] if mine and want else 0
        mine = [(x, y - base, o) for x, y, o in mine]
        same = [(a[0], a[1]) for a in mine] == [(a[0], a[1]) for a in want]
        drawn = same and all(a[2] == b[2] for a, b in zip(mine, want))
        report("shape " + name, same and drawn and stored == text.encode(),
               f"glyphs {len(mine)}/{len(want)} places {same} outlines {drawn}")
        ends = carets[-1][0] if direction == "ltr" else carets[0][0]
        report("width " + name, ends == width, f"{ends} {width}")
    return fonts


def paint(text, family, colour="255 0 0 255", at=(40, 30), size=(1400, 260), moves="", style=0):
    box, carets, record, _ = layout(text, family, style)
    script = f"text 22 {colour} {at[0]} {at[1]} {' '.join(map(str, box))} {record.hex()}\n"
    files = [os.path.join(work, n) for n in ("script", "in.rgba", "out.rgba")]
    open(files[0], "w").write(script + moves)
    np.full((size[1], size[0], 4), 255, np.uint8).tofile(files[1])
    subprocess.run([replay, files[0], files[1], str(size[0]), str(size[1]), files[2], work,
                    "512", "64"], check=True, capture_output=True)
    return np.fromfile(files[2], np.uint8).reshape(size[1], size[0], 4), box


def soft(a):
    """Mean over 5x5 pixels, which forgives FreeType's grid fitting."""
    s = np.pad(a.astype(np.float64), ((3, 2), (3, 2))).cumsum(0).cumsum(1)
    return (s[5:, 5:] - s[:-5, 5:] - s[5:, :-5] + s[:-5, :-5]) / 25


def compare_pictures(fonts):
    assert features.check("raqm")
    cases = [
        ("Latin", "Hamburgefonstiv 0123"),
        ("Hebrew", "שלום עולם"),
        ("Arabic in Latin", "abc السلام def"),
        ("Latin in Arabic", "السلام abc عليكم 123"),
        ("Numbers", "السعر 1,234.50 USD"),
    ]
    font = ImageFont.truetype(fonts["DejaVuSans.ttf"], SIZE,
                              layout_engine=ImageFont.Layout.RAQM)
    for name, text in cases:
        got, box = paint(text, "DejaVu Sans")
        want = Image.new("L", (got.shape[1], got.shape[0]), 255)
        # An anchor on the baseline, which the layout puts below the font's ascent.
        ascent = font.getmetrics()[0]
        ImageDraw.Draw(want).text((40, 30 + ascent), text, fill=0, font=font, anchor="ls")
        a = soft(got[:, :, 1])
        best = min(np.abs(a - np.roll(soft(np.asarray(want)), (dy, dx), (0, 1))).max()
                   for dy in range(-2, 3) for dx in range(-2, 3))
        ink = (np.asarray(want) < 128).sum()
        report("picture " + name, best < 90 and ink > 1000, f"largest difference {best:.0f}")


def compare_carets():
    """Character positions that follow from advances alone."""
    text = "ab\n\nשלום\nx"
    box, carets, _, _ = layout(text)
    raw = text.encode()
    report("caret lines", [c[1] for c in carets] ==
           [raw[:i].count(b"\n") for i in range(len(raw) + 1)])
    rtl = carets[4:13:2]
    report("caret right to left", all(a[0] > b[0] for a, b in zip(rtl, rtl[1:]))
           and rtl[-1][0] == 0, str(rtl))
    lig, one, two = (layout(t, "DejaVu Sans")[1] for t in ("ffi", "f", "ff"))
    report("caret inside", lig[0][0] == 0 < lig[1][0] < lig[2][0] < lig[3][0])


def compare_limits():
    long = "\u0e01" * 1365
    box, carets, record, log = layout(long, "")
    report("longest line", len(carets) == 4096 and glyphs(record)[1] == long.encode(),
           log.split()[-1])
    lines = "\n" * 4096
    box, carets, record, log = layout(lines, "")
    report("most lines", carets[-1] == (0, 4096) and box[3] > 4096 * EM, log.split()[-1])
    text = "\u05e9\u05dc" * 1024
    box, carets, record, log = layout(text, "")
    report("longest right to left", carets[0][0] == max(c[0] for c in carets), log.split()[-1])
    box, carets, record, log = layout("\U0010fffd\ue000x", "")
    report("missing characters", len(glyphs(record)[0]) >= 1, log.split()[-1])


def random_texts(seed, rounds):
    """Nothing the user can type may stop the program."""
    rng = random.Random(seed)
    blocks = [(0x20, 0x7e), (0xa0, 0x24f), (0x300, 0x36f), (0x590, 0x6ff), (0x900, 0x97f),
              (0xe01, 0xe5b), (0x2000, 0x20cf), (0x4e00, 0x4eff), (0xac00, 0xac80),
              (0x1f300, 0x1f6ff), (0xfe00, 0xfe0f), (0xe0000, 0xe007f), (0x10, 0x10ffff)]
    for _ in range(rounds):
        letters = []
        for _ in range(rng.randrange(1, 60)):
            low, high = rng.choice(blocks[:-1] if rng.random() < 0.95 else blocks)
            c = chr(rng.randint(low, high))
            if unicodedata.category(c) not in ("Cc", "Cs"):
                letters.append(c)
            if rng.random() < 0.03:
                letters.append("\n")
        text = "".join(letters) or "x"
        style = rng.randrange(64)
        style -= style & 1 if style & 3 == 3 else 0
        box, carets, record, _ = layout(text, "", style)
        inside = all(0 <= c[0] <= box[2] for c in carets)
        if not inside or glyphs(record)[1] != text.encode():
            report("random text", False, repr((text, style)))
            return
    report("random texts", True, str(rounds))


MIDDLE, RIGHT, BOLD, ITALIC, UNDER, STRIKE = 1, 2, 4, 8, 16, 32


def pairs(commands):
    return [(c[0], [c[k:k + 2] for k in range(1, len(c), 2)]) for c in commands]


def compare_made_letters():
    """Bold and slanted letters follow from the plain ones by arithmetic."""
    text = "Office gjpqy\ne\u0301"
    plain = glyphs(layout(text)[2])[0]
    slanted = glyphs(layout(text, style=ITALIC)[2])[0]
    near = lambda v: int(abs(v) / 4) * (1 if v >= 0 else -1)
    want = [[(k, [(x + near(-y), y) for x, y in p]) for k, p in pairs(o)] for _, _, o in plain]
    report("slanted letters", want == [pairs(o) for _, _, o in slanted])
    fat = glyphs(layout(text, style=BOLD)[2])[0]
    want = [pairs(o) + [(k, [(x + 57, y) for x, y in p]) for k, p in pairs(o)] for _, _, o in plain]
    report("bold letters", want == [pairs(o) for _, _, o in fat])
    same = [layout(text, style=s)[1] == layout(text)[1] for s in (BOLD, ITALIC, UNDER, STRIKE)]
    report("styles keep the widths", all(same))


def compare_lines(fonts):
    """Bars under and through letters: nothing may be cut out where they cross."""
    for family, file in (("DejaVu Sans", "DejaVuSans.ttf"), ("Inter", "Inter-Regular.otf")):
        if file not in fonts:
            print("skip lines without", file)
            continue
        text = "gjpqy Sx"
        ink = lambda style: 255 - paint(text, family, style=style)[0][:, :, 1].astype(int)
        for extra in (0, BOLD, ITALIC, BOLD | ITALIC):
            bare = ink(extra)
            for line in (UNDER, STRIKE, UNDER | STRIKE):
                both = ink(extra | line)
                # A bar alone: that of spaces as wide as the text is not known, so each pixel is
                # held against the letters, and full rows against the whole width.
                holes = (both < bare - 2).sum()
                full = (both > 250).sum(1)
                width = layout(text, family)[0][2] * 80 // EM
                rows = (full >= width * 0.97).sum()
                bars = bin(line).count("1")
                report(f"lines {family} {extra} {line}", holes == 0 and 3 * bars <= rows <= 11 * bars,
                       f"holes {holes} full rows {rows}")
    # Where fontTools says the line goes.
    from fontTools.ttLib import TTFont
    post = TTFont(fonts["DejaVuSans.ttf"])["post"]
    record = layout("ab", style=UNDER)[2]
    letters, bar = glyphs(record)[0][:-1], glyphs(record)[0][-1]
    down = bar[1] - letters[0][1]
    # fontTools gives the middle of the line in post, or its upper edge; both are close.
    report("place of the line", abs(down + post.underlinePosition) <= post.underlineThickness,
           f"{down} {post.underlinePosition} {post.underlineThickness}")
    through = [g[1] for g in glyphs(layout("ab", style=STRIKE)[2])[0]]
    small = TTFont(fonts["DejaVuSans.ttf"])["glyf"]["x"].yMax
    report("place of the line through", abs(through[0] - small / 2 - 51 - through[-1]) < EM / 16,
           f"{through[0] - through[-1]} {small}")
    long = "\u0e01" * 1365
    box, _, record, _ = layout(long, style=UNDER)
    bars = [g for g in glyphs(record)[0] if len(g[2]) == 4 and g[2][0] == (1, 0, 0)]
    ends = [(g[0], g[0] + g[2][2][1]) for g in bars]
    report("long line", len(bars) > 1 and ends[0][0] == 0 and ends[-1][1] >= box[2] - 200
           and all(a[1] == b[0] for a, b in zip(ends, ends[1:])), str(ends[-1:]))
    box, _, record, _ = layout("\n\n", style=UNDER | STRIKE)
    report("no line without letters", glyphs(record)[0] == [])


def compare_sides():
    text = "a long line\nof\n\nשלום\nthree"
    box, carets, record, _ = layout(text)
    widths = [max([c[0] for c in carets if c[1] == line]) for line in range(5)]
    for name, side, part in (("middle", MIDDLE, 2), ("right", RIGHT, 1)):
        for extra in (0, UNDER):
            before = layout(text, style=extra)
            after = layout(text, style=side | extra)
            moves = [(max(widths) - w) // part for w in widths]
            want = [(c[0] + moves[c[1]], c[1]) for c in before[1]]
            old, new = glyphs(before[2])[0], glyphs(after[2])[0]
            steps = {b[0] - a[0] for a, b in zip(old, new)}
            report(f"side {name} {extra}", want == after[1] and steps <= set(moves)
                   and [g[1:] for g in old] == [g[1:] for g in new] and after[0][2] >= max(widths))


fonts = compare_shaping()
compare_made_letters()
compare_lines(fonts)
compare_sides()
compare_pictures(fonts)
compare_carets()
compare_limits()
random_texts(int(os.environ.get("SEED", "1")), int(os.environ.get("ROUNDS", "150")))
sys.exit(failures > 0)
