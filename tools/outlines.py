"""Writes outline/table.blood: letters, digits and icons as line and curve commands.
Usage: outlines.py FLAMESHOT_SOURCE NOTO_FOLDER > outline/table.blood   (needs fontTools)
Letters come from Noto Sans (OFL 1.1), icons from Google's Material icons as changed by Flameshot
(Apache 2.0). See licences/."""
import struct, sys, xml.etree.ElementTree as E
from fontTools.misc.transform import Transform
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.recordingPen import RecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.svgLib.path import parse_path
from fontTools.ttLib import TTFont
source, fonts = sys.argv[1:3]
ICONS = ["pencil", "line", "arrow-bottom-left", "square-outline", "square", "circle-outline",
         "marker", "format-text", "circlecount-outline", "pixelate", "invert", "cursor-move",
         "undo-variant", "redo-variant", "content-copy", "content-save", "close", "pin",
         "accept"]
# From the same Material icons, but not in Flameshot's folder.
MORE = {
    "cursor-move": "M13,6V11H18V7.75L22.25,12L18,16.25V13H13V18H16.25L12,22.25L7.75,18H11V13H6V16.25"
                   "L1.75,12L6,7.75V11H11V6H7.75L12,1.75L16.25,6H13Z",
    "open-in-new": "M14,3V5H17.59L7.76,14.83L9.17,16.24L19,6.41V10H21V3M19,19H5V5H12V3H5"
                   "A2,2 0 0,0 3,5V19A2,2 0 0,0 5,21H19A2,2 0 0,0 21,19V12H19V19Z",
}
data, index, widths = bytearray(), [], []

def point(p):
    x, y = round(p[0]), round(p[1])
    assert -32768 <= x <= 32767 and -32768 <= y <= 32767
    return struct.pack("<hh", x, y)

def add(record, width):
    index.append(len(data))
    widths.append(round(width))
    for op, args in record:
        if op == "moveTo":
            data.extend(b"\1" + point(args[0]))
        elif op == "lineTo":
            data.extend(b"\2" + point(args[0]))
        elif op == "qCurveTo":
            assert args[-1] is not None
            for i in range(len(args) - 1):
                a = args[i]
                b = args[i + 1]
                end = b if i == len(args) - 2 else ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                data.extend(b"\3" + point(a) + point(end))
        else:
            assert op in ("closePath", "endPath"), op
    data.append(0)

def pens(transform):
    out = RecordingPen()
    return out, TransformPen(Cu2QuPen(out, 1.0, all_quadratic=True), transform)

regular = TTFont(f"{fonts}/NotoSans-Regular.ttf")
bold = TTFont(f"{fonts}/NotoSans-Bold.ttf")
def letter(font, code, transform):
    out, pen = pens(transform)
    name = font.getBestCmap()[code]
    font.getGlyphSet()[name].draw(pen)
    return out.value, font["hmtx"][name][0]

flip = Transform(1, 0, 0, -1, 0, 0)
for code in range(32, 127):
    add(*letter(regular, code, flip))
for code in range(48, 58):
    add(*letter(bold, code, flip))
for name in ICONS:
    out, pen = pens(Transform(100, 0, 0, 100, 0, 0))
    if name in MORE:
        parse_path(MORE[name], pen)
        add(out.value, 2400)
        continue
    root = E.parse(f"{source}/data/img/material/black/{name}.svg").getroot()
    view = [float(v) for v in (root.get("viewBox") or "0 0 24 24").split()]
    assert view == [0, 0, 24, 24], (name, view)
    for e in root.iter():
        assert not e.get("transform"), name
        if e.tag.endswith("path"):
            parse_path(e.get("d"), pen)
        elif e.tag.endswith("text"):
            em = 1600 / regular["head"].unitsPerEm
            record, width = letter(regular, ord(e.text), Transform(em, 0, 0, -em, 0, 1700))
            left = 1200 - width * em / 2
            shift = lambda p: (p[0] + left, p[1])
            out.value += [(op, tuple(shift(p) for p in a)) for op, a in record]
        elif e.tag.split("}")[-1] not in ("svg", "g", "title", "defs"):
            sys.exit(f"{name}: unknown element {e.tag}")
    add(out.value, 2400)
index.append(len(data))
assert len(data) < 65536 and regular["head"].unitsPerEm == 1000

print("""/// Made by tools/outlines.py. Do not edit.
///
/// Commands: 0 end, 1 move, 2 line, 3 curve, each followed by one or two points of two signed
/// 16-bit numbers. Glyphs 0 to 94 are ASCII from the space, 95 to 104 bold digits, then icons.
namespace outline
""")
print(f"pub const UNITS_LETTER: f64 = 1000.0\npub const UNITS_ICON: f64 = 2400.0")
print(f"pub const GLYPHS: u64 = {len(widths)}u64")
print(f"const INDEX: [u16; {len(index)}] = [" + ", ".join(f"{v}u16" for v in index) + "]")
print(f"const WIDTHS: [u16; {len(widths)}] = [" + ", ".join(f"{v}u16" for v in widths) + "]")
print(f"const DATA: [u8; {len(data)}] = b\"" + "".join(f"\\x{b:02x}" for b in data) + "\"")
