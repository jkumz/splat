"""build.py: makes the icons and the picture of the disk image from the Strike mark.

Everything it writes is in the repository, so a release does not need it. It needs rsvg-convert
and the Python packages Pillow, ds_store and mac_alias.
"""
import datetime
import io
import pathlib
import re
import struct
import subprocess

import ds_store
import mac_alias
from PIL import Image, ImageCms

ART = pathlib.Path(__file__).resolve().parent
MAC = ART.parent / "tools/mac"
RED, PAPER, INK, WASH = "#BF2843", "#F7F1E9", "#21191D", "#F4CBBD"
MARK = re.search(r' d="([^"]+)"', (ART / "strike.svg").read_text())[1]
LOCKUP = re.search(r"<svg[^>]*>(.*)</svg>", (ART / "lockup-dark.svg").read_text(), re.S)[1]
WORDS = (ART / "words.svg").read_text()
SRGB = bytearray(ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
SRGB[24:36] = bytes(12)  # when it was made, so that the same input gives the same bytes
SRGB = bytes(SRGB)


def svg(w, h, body):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">{body}</svg>'


def render(text, w, h):
    done = subprocess.run(["rsvg-convert", "-w", str(w), "-h", str(h)], input=text.encode(),
                          capture_output=True, check=True)
    return Image.open(io.BytesIO(done.stdout)).convert("RGBA")


def mark(x, y, width, colour):
    """The mark with its middle at a point. Its path covers 5 to 119 across and 8 to 113 down."""
    return (f'<path transform="translate({x} {y}) scale({width / 114}) translate(-62 -60.5)" '
            f'fill="{colour}" fill-rule="evenodd" d="{MARK}"/>')


def png(image):
    out = io.BytesIO()
    image.save(out, "PNG", optimize=True, icc_profile=SRGB)
    return out.getvalue()


def squeeze(channel):
    """Apple's run-length code: 0 to 127 is a count of bytes, less 1; 128 to 255 a run, less 125."""
    out, i, plain = bytearray(), 0, bytearray()

    def flush():
        for at in range(0, len(plain), 128):
            out.append(len(plain[at:at + 128]) - 1)
            out.extend(plain[at:at + 128])
        plain.clear()
    while i < len(channel):
        run = 1
        while run < 130 and i + run < len(channel) and channel[i + run] == channel[i]:
            run += 1
        if run >= 3:
            flush()
            out += bytes((run + 125, channel[i]))
        else:
            plain += channel[i:i + run]
        i += run
    flush()
    return bytes(out)


def argb(image):
    r, g, b, a = (c.tobytes() for c in image.split())
    return b"ARGB" + b"".join(map(squeeze, (a, r, g, b)))


def icns(text):
    """All sizes from 16 to 1024. The two smallest kinds hold raw pixels, the others PNG."""
    sizes = {n: render(text, n, n) for n in (16, 32, 64, 128, 256, 512, 1024)}
    kinds = [(b"ic04", 16), (b"ic11", 32), (b"ic05", 32), (b"ic12", 64), (b"ic07", 128),
             (b"ic13", 256), (b"ic08", 256), (b"ic14", 512), (b"ic09", 512), (b"ic10", 1024)]
    parts = b""
    for kind, n in kinds:
        data = argb(sizes[n]) if kind in (b"ic04", b"ic05") else png(sizes[n])
        parts += kind + struct.pack(">I", len(data) + 8) + data
    return b"icns" + struct.pack(">I", len(parts) + 8) + parts


def corners(x, y, w, h, n):
    """Four corners of a selection around a point."""
    path = "".join(f"M{x + sx * (w / 2 - n)} {y + sy * h / 2}h{sx * n}v{-sy * n}"
                   for sx in (-1, 1) for sy in (-1, 1))
    return f'<path d="{path}" fill="none" stroke="{WASH}" stroke-width="1.5"/>'


# The app's icon. Apple's grid leaves a margin of 100 around a tile of 824. Linux has no such margin;
# the tile fills the picture there.
icon = svg(1024, 1024, f'<rect x="100" y="100" width="824" height="824" rx="185" fill="{RED}"/>'
           + mark(512, 512, 640, PAPER))
(ART / "icon.svg").write_text(icon + "\n")
(ART / "splat.svg").write_text(svg(
    44, 44, f'<rect width="44" height="44" rx="10" fill="{RED}"/>' + mark(22, 22, 36, PAPER))
    + "\n")
(MAC / "icons/Splat.icns").write_bytes(icns(icon))

# The menu bar's icon. macOS draws only its shape, because its name ends in "Template".
for name, n in (("SplatTemplate.png", 18), ("SplatTemplate@2x.png", 36)):
    drawn = render(svg(18, 18, mark(9, 9, 17, "#000")), n, n)
    (MAC / "icons" / name).write_bytes(png(drawn))

# The Linux tray's icon is part of the program: how much of each pixel the mark covers, 0 to f.
shape = render(svg(44, 44, mark(22, 22, 36, "#000")), 44, 44).split()[3].tobytes()
rows = ["".join(f"{(v + 8) // 17:x}" for v in shape[i:i + 44]) for i in range(0, 44 * 44, 44)]
tray = ART.parent / "apps/shot/tray.blood"
text, count = re.subn(r'(const MARK: str = ")[0-9a-f\n]*"', lambda m: m[1] + "\n".join(rows) + '"',
                      tray.read_text())
assert count == 1
tray.write_text(text)

# The window of the disk image. Labels are black or white with the system's look, and can be read
# on the red in both.
W, H, TOP, ROW = 640, 400, 164, 268
# The numbers of .background and window.tiff on the disk. tests/dmg_test.py checks them.
IDS = (18, 19)
PLACES = {"Install Splat.app": (148, ROW), "LICENSE": (372, ROW), "licences": (524, ROW)}
window = svg(W, H, f'<rect width="{W}" height="{H}" fill="{RED}"/>'
             f'<rect width="{W}" height="{TOP}" fill="{INK}"/>'
             f'<g transform="translate(22 14) scale(.36)">{LOCKUP}</g>'
             f'<g transform="translate(28 78)">{WORDS}</g>'
             + corners(148, ROW + 10, 172, 176, 16))
(ART / "window.svg").write_text(window + "\n")
pages = [render(window, W * k, H * k).convert("RGB") for k in (1, 2)]
# One file with both sizes: the second page has twice the pixels for the same inches.
pages[1].encoderinfo = {"dpi": (144, 144), "compression": "tiff_lzw", "icc_profile": SRGB}
pages[0].save(MAC / "dmg/window.tiff", save_all=True, append_images=pages[1:], dpi=(72, 72),
              compression="tiff_lzw", icc_profile=SRGB)

# What the Finder reads to lay the window out. The picture is found by this record, which looks for
# the name of the disk and its date first. dmg.sh sets every date to 1970, in every build.
made = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc)
disk = mac_alias.VolumeInfo("Splat", made, b"H+", mac_alias.ALIAS_EJECTABLE_DISK, 0, b"\0\0",
                            posix_path="/Volumes/Splat")
picture = mac_alias.TargetInfo(
    mac_alias.ALIAS_KIND_FILE, "window.tiff", *IDS, made, b"\0\0\0\0", b"\0\0\0\0",
    folder_name=".background", cnid_path=[IDS[0]], carbon_path="Splat:.background:window.tiff",
    posix_path="/.background/window.tiff")
TITLE_BAR = 28
store = MAC / "dmg/DS_Store"
store.unlink(missing_ok=True)
with ds_store.DSStore.open(str(store), "w+") as d:
    d["."]["vSrn"] = ("long", 1)
    d["."]["bwsp"] = {
        "WindowBounds": "{{200, 200}, {%d, %d}}" % (W, H + TITLE_BAR), "SidebarWidth": 180,
        "ContainerShowSidebar": False, "PreviewPaneVisibility": False, "ShowSidebar": False,
        "ShowStatusBar": False, "ShowTabView": False, "ShowToolbar": False, "ShowPathbar": False}
    d["."]["icvp"] = {
        "viewOptionsVersion": 1, "backgroundType": 2, "arrangeBy": "none",
        "backgroundImageAlias": mac_alias.Alias(volume=disk, target=picture).to_bytes(),
        "backgroundColorRed": 1.0, "backgroundColorGreen": 1.0, "backgroundColorBlue": 1.0,
        "gridOffsetX": 0.0, "gridOffsetY": 0.0, "gridSpacing": 100.0, "iconSize": 112.0,
        "labelOnBottom": True, "scrollPositionX": 0.0, "scrollPositionY": 0.0,
        "showIconPreview": True, "showItemInfo": False, "textSize": 13.0}
    d["."]["icvl"] = (b"type", b"icnv")
    for name, place in PLACES.items():
        d[name]["Iloc"] = place
