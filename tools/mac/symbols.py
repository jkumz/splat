"""symbols.py SDK APPLE < link-log: writes the symbol lists that the linker needs.

SDK is mine and holds only names that my programs use. A name is accepted only if Apple's own list
for macOS 15.5 has it, so a Linux call cannot slip in. APPLE keeps Apple's lists; they are fetched
once, never committed and never given to the linker.
`symbols.py --names APPLE FILE...` checks the names that a program looks up while running.
"""
import pathlib
import re
import sys
import urllib.request

BASE = "https://raw.githubusercontent.com/alexey-lysiuk/macos-sdk/main/MacOSX15.5.sdk/"
FRAMEWORK = "System/Library/Frameworks/%s.framework/Versions/%s/%s.tbd"
LINKED = {
    "libSystem": ("usr/lib/libSystem.B.tbd", "/usr/lib/libSystem.B.dylib"),
    "libobjc": ("usr/lib/libobjc.A.tbd", "/usr/lib/libobjc.A.dylib"),
}
OPENED = [FRAMEWORK % (name, version, name) for name, version in [
    ("AppKit", "C"), ("Foundation", "C"), ("CoreFoundation", "A"), ("CoreGraphics", "A"),
    ("IOSurface", "A"), ("QuartzCore", "A"), ("ScreenCaptureKit", "A"), ("CoreMedia", "A"),
    ("CoreVideo", "A"), ("CoreText", "A"), ("ImageIO", "A"), ("UniformTypeIdentifiers", "A"),
    ("CoreAudio", "A")]]
HEADERS = [
    "%s.framework/Versions/%s/Headers/%s.h" % (framework, version, name)
    for framework, version, names in [
        ("AppKit", "C", "NSApplication NSWindow NSView NSScreen NSStatusBar NSStatusItem NSButton "
         "NSStatusBarButton NSEvent NSPanel NSPasteboard NSCursor NSMenu NSMenuItem "
         "NSResponder NSWorkspace NSRunningApplication NSImage NSTextInputContext NSTextInputClient "
         "NSSavePanel NSOpenPanel NSControl NSTextField NSPopUpButton NSFontManager NSColor "
         "NSColorWell NSColorPanel NSColorSpace NSGridView NSStackView NSLayoutAnchor "
         "NSLayoutConstraint NSText NSImageView NSDraggingItem NSDragging NSFont"),
        ("Foundation", "C", "NSArray NSData NSDate NSString NSError NSValue NSKeyValueCoding NSObject "
         "NSDictionary NSUserDefaults NSAttributedString NSURL NSFileManager NSRunLoop"),
        ("UniformTypeIdentifiers", "A", "UTType"),
        ("QuartzCore", "A", "CALayer CATransaction"),
        ("ScreenCaptureKit", "A", "SCShareableContent SCStream SCScreenshotManager"),
    ] for name in names.split()]
OPENED.append("System/Library/Frameworks/Carbon.framework/Versions/A/Frameworks/"
              "HIToolbox.framework/Versions/A/HIToolbox.tbd")
OPENED.append("System/Library/Frameworks/ApplicationServices.framework/Versions/A/Frameworks/"
              "HIServices.framework/Versions/A/HIServices.tbd")
OPENED.append("System/Library/Frameworks/CoreServices.framework/Versions/A/Frameworks/"
              "CarbonCore.framework/Versions/A/CarbonCore.tbd")


def fetch(apple, path):
    place = apple / path.replace("/", "_")
    if not place.exists():
        with urllib.request.urlopen(BASE + path, timeout=30) as answer:
            place.write_bytes(answer.read())
    return place.read_text()


def exports(text):
    """Every exported name, C functions with their underscore and classes as they are linked."""
    found = set()
    # `reexported-symbols` and `undefineds` are other keys; the second one must not count.
    text = re.split(r"\nundefineds:", text)
    parts = [text[0]] + [p[p.find("\n---"):] if "\n---" in p else "" for p in text[1:]]
    for part in parts:
        for key, body in re.findall(r"(symbols|objc-classes):\s*\[(.*?)\]", part, re.S):
            for name in re.split(r"[,\s]+", body.strip()):
                name = name.strip("'\"")
                if name and key == "symbols":
                    found.add(name)
                elif name:
                    found |= {"_OBJC_CLASS_$_" + name, "_OBJC_METACLASS_$_" + name}
    return found


def write(sdk, name, install, names):
    classes = sorted(n.split("$_", 1)[1] for n in names if n.startswith("_OBJC_CLASS_$_"))
    plain = sorted("'%s'" % n for n in names if not n.startswith("_OBJC_"))
    text = ("--- !tapi-tbd\ntbd-version: 4\ntargets: [ arm64-macos ]\ninstall-name: '%s'\n"
            "exports:\n  - targets: [ arm64-macos ]\n    symbols: [ %s ]\n"
            % (install, ", ".join(plain)))
    if classes:
        text += "    objc-classes: [ %s ]\n" % ", ".join(classes)
    place = sdk / "usr/lib"
    place.mkdir(parents=True, exist_ok=True)
    (place / (name + ".tbd")).write_text(text + "...\n")


def link(sdk, apple):
    book = sdk / "names.txt"
    names = set(book.read_text().split()) if book.exists() else set()
    names |= set(re.findall(r"undefined symbol: (\S+)", sys.stdin.read()))
    known = {name: exports(fetch(apple, path)) for name, (path, _) in LINKED.items()}
    unknown = sorted(n for n in names if not any(n in k for k in known.values()))
    if unknown:
        sys.exit("not in macOS 15.5, or in a library that we do not link: " + " ".join(unknown))
    book.write_text("\n".join(sorted(names)))
    for name, (_, install) in LINKED.items():
        write(sdk, name, install, {n for n in names if n in known[name]})


def selectors(apple):
    """Every method of the headers that I use, and the two methods of every property."""
    found = {"alloc", "init", "isKindOfClass:"}  # NSObject.h is in the runtime's folder
    for path in HEADERS:
        text = fetch(apple, "System/Library/Frameworks/" + path)
        text = re.sub(r"/\*.*?\*/|//[^\n]*", " ", text, flags=re.S)
        for method in re.findall(r"^\s*[-+]\s*\([^;{]*;", text, re.M):
            parts = re.findall(r"(\w+)\s*:\s*\(", method)
            single = re.match(r"\s*[-+]\s*\([^)]*\)\s*(\w+)", method)
            found.add("".join(p + ":" for p in parts) if parts else single and single.group(1))
        for line in re.findall(r"@property[^;]*;", text):
            getter = re.search(r"getter\s*=\s*(\w+)", line)
            line = re.sub(r"\b(API|NS|CF|CA|UI|SC)_\w+(\s*\((?:[^()]|\([^()]*\))*\))?", " ", line)
            name = re.findall(r"\w+", line)[-1]
            found |= {getter.group(1) if getter else name,
                      "set%s%s:" % (name[0].upper(), name[1:])}
    return found


def looked_up(apple, files):
    methods = selectors(apple)
    known = set()
    for path in OPENED + [path for path, _ in LINKED.values()]:
        known |= exports(fetch(apple, path))
    count = 0
    missing = []
    for file in files:
        text = pathlib.Path(file).read_text()
        for name in re.findall(r"(?:symbol(?:_anywhere)?|Dl\.sym)\([^()]*?c\"(\w+)\"", text):
            count += 1
            missing += [] if "_" + name in known else [name]
        for name in re.findall(r"class\(c\"(\w+)\"\)", text):
            count += 1
            missing += [] if "_OBJC_CLASS_$_" + name in known else ["class " + name]
        for name in re.findall(r"@objc\(\"([\w:]+)\"\)", text):
            count += 1
            missing += [] if name in methods else ["method " + name]
    if missing:
        sys.exit("not in macOS 15.5: " + ", ".join(sorted(set(missing))))
    print("%d names looked up while running, all in macOS 15.5" % count)


if sys.argv[1] == "--names":
    looked_up(pathlib.Path(sys.argv[2]), sys.argv[3:])
else:
    link(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]))
