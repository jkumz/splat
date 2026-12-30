"""The settings window on a server without a window manager, and the waiting program that starts it
and takes over what was changed. Usage: form_test.py SHOT [PART...]. Needs DISPLAY, dbus-daemon,
xclip and a Python with GLib's Gio."""
import os, random, signal, struct, subprocess, sys, time, urllib.parse
from gi.repository import GLib
parts = sys.argv[2:]
sys.argv[2:] = ["none"]
none = lambda: None
# The fake portal and its bus.
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
import portal_test as rig
from portal_test import Portal, V, home, folder, shot, uris, x
WIDTH, HEIGHT, ROWS = 540, 576, 14
left, top = (x.width - WIDTH) // 2, (x.height - HEIGHT) // 2
own = home + "/.config/splat/splat.ini"
ENV = {**os.environ, "HOME": home, "XDG_CONFIG_HOME": home + "/.config",
       "PATH": folder + "/bin:" + os.environ["PATH"],
       "DBUS_SESSION_BUS_ADDRESS": f"unix:path={folder}/bus"}
ESCAPE, TAB, ENTER, END = 0xFF1B, 0xFF09, 0xFF0D, 0xFF57
HOTKEY, FOLDER, NAME, FORMAT, QUALITY, COLOUR, LINE, TEXT, FONT, ASK, AGAIN, SMOOTH, TRAY, NEWS = range(14)

def until(test, what, limit=5):
    end = time.time() + limit
    while not test():
        assert time.time() < end, what
        time.sleep(0.02)

def pixel(px, py):
    i = (py * x.width + px) * 4
    b = x.picture()[i:i + 3]
    return b[2] << 16 | b[1] << 8 | b[0]

def is_open():
    return pixel(left + 4, top + 4) == 0xF3F3F5

def start(text=""):
    with open(own, "w") as f:
        f.write(text)
    p = subprocess.Popen([shot, "settings"], env=ENV, stderr=subprocess.PIPE, text=True)
    until(is_open, "no window")
    focus()
    return p

def ours():
    r = x.call(15, 0, struct.pack("<I", x.root))
    for i in range(int.from_bytes(r[16:18], "little")):
        w = r[32 + i * 4:36 + i * 4]
        if int.from_bytes(x.call(14, 0, w)[16:18], "little") == WIDTH:
            return w
    raise AssertionError("no window of ours")

def focus():
    """No window manager gives us the keyboard, so the test does."""
    x.send(42, 1, ours() + bytes(4))
    x.sync()

def click(px, py):
    x.move(left + px, top + py)
    x.click()
    x.sync()
    time.sleep(0.03)

def row(i, px=250):
    click(px, 16 + 34 * i + 13)

def button(name):
    if name == "browse":
        return click(480, 16 + 34 + 13)
    click({"file": 60, "cancel": 370, "save": 480}[name], 16 + 15 * 34 + 4 + 14)

def write(text):
    x.key("a", "control")
    for c in text:
        base = {"#": ("3", "shift"), "%": ("5", "shift"), "/": ("/",), " ": (" ",)}.get(c)
        x.key(*(base or ((c.lower(), "shift") if c.isupper() else (c,))))

def lines():
    with open(own) as f:
        return f.read()

def ended(p, code=0):
    p.wait(5)
    assert p.returncode == code, (p.returncode, p.stderr.read())

def values():
    p = start("; mine\n[General]\nuiColor=1\n")
    row(NAME); write("test %Y")
    row(FORMAT, 190 + 55 * 2 + 20)
    row(QUALITY); write("9")
    row(COLOUR); write("#12a0f0")
    until(lambda: pixel(left + 330, top + 16 + 34 * COLOUR + 13) == 0x12A0F0, "no swatch")
    row(ASK); row(TRAY); row(SMOOTH); row(SMOOTH)
    button("save")
    ended(p)
    want = ["; mine", "[General]", "uiColor=1", 'filenamePattern="test %Y"', "saveAsFileExtension=webp",
            "jpegQuality=9", "drawColor=#12a0f0", "savePathFixed=false", "disabledTrayIcon=true"]
    assert sorted(lines().split("\n")) == sorted(want + [""]), lines()
    # The same values again: nothing to write.
    before = os.stat(own).st_mtime_ns, lines()
    p = subprocess.Popen([shot, "settings"], env=ENV, stderr=subprocess.PIPE, text=True)
    until(is_open, "no window"); focus()
    until(lambda: pixel(left + 330, top + 16 + 34 * COLOUR + 13) == 0x12A0F0, "the file is not shown")
    x.key(ENTER)
    ended(p)
    assert (os.stat(own).st_mtime_ns, lines()) == before
    print("what was changed is written, and nothing else")

def wrong():
    for i, text in ((HOTKEY, "abc"), (FOLDER, "/none"), (NAME, "a/b"), (QUALITY, "101"), (COLOUR, "#12"),
                    (LINE, "0"), (TEXT, ""), (TEXT, "x")):
        p = start("[General]\n")
        row(i); write(text)
        if not text:
            x.key("a", "control"); x.key(0xFF08)
        button("save")
        time.sleep(0.15)
        assert p.poll() is None and lines() == "[General]\n", (i, text)
        x.key(ESCAPE)
        ended(p)
        assert lines() == "[General]\n"
    p = start("[General]\n")
    row(NAME); write("lost")
    button("cancel")
    ended(p)
    assert lines() == "[General]\n"
    print("nonsense is not written, and neither is what was cancelled")

def typing():
    p = start("[General]\n")
    # Tab goes from the hotkey over the folder and its button to the name.
    for _ in range(3):
        x.key(TAB)
    x.key("a"); x.key("c"); x.key(0xFF51); x.key("b"); x.key(0xFF50); x.key("x"); x.key(0xFFFF)
    x.key(END); x.key("d"); x.key("e"); x.key(0xFF08)
    x.key(TAB); x.key(0xFF53); x.key(0xFF53); x.key(0xFF53); x.key(0xFF51)
    x.key(ENTER)
    ended(p)
    assert "filenamePattern=xbcd\n" in lines() and "saveAsFileExtension=webp" in lines(), lines()
    for text in ("übers 日本 %H", "one\ntwo", "a" * 990, "é" * 499):
        subprocess.run(["xclip", "-selection", "clipboard"], input=text.encode(), check=True)
        p = start("[General]\n")
        row(NAME)
        x.key("v", "control")
        time.sleep(0.2)
        x.key(ENTER)
        ended(p)
        want = text.split("\n")[0]
        got = lines()
        assert want in got if want.isascii() else "filenamePattern=" in got, got[:200]
    print("Tab, the arrows, deleting and pasting")

def choosing():
    chosen = home + "/a b é"
    os.makedirs(chosen, exist_ok=True)
    seen = []
    def act(p):
        seen.append(p.args)
        p.show()
        time.sleep(0.3)
        p.respond(0, uris("file://" + urllib.parse.quote(chosen)))
    portal = Portal(act)
    p = start("[General]\n")
    button("browse"); button("browse")
    row(QUALITY); write("5")          # The window goes on working behind the dialog.
    time.sleep(0.6)
    button("save")
    ended(p)
    portal.end()
    parent, title, options = seen[0]
    assert len(seen) == 1 and parent.startswith("x11:") and options["directory"] is True, seen
    assert "jpegQuality=5" in lines() and "savePath=" in lines(), lines()
    p = start("[General]\n")
    button("browse")
    time.sleep(0.4)
    assert p.poll() is None, "without a dialog the window stays"
    x.key(ESCAPE)
    ended(p)
    # The portal goes while its dialog is open.
    portal = Portal(lambda p: (p.show(), time.sleep(0.2), p.c.close_sync(None)))
    p = start("[General]\n")
    button("browse")
    time.sleep(0.8)
    row(QUALITY); write("6"); button("save")
    ended(p)
    assert "jpegQuality=6" in lines()
    p = start("[General]\n")
    if os.path.exists(folder + "/opened"):
        os.unlink(folder + "/opened")
    button("file")
    ended(p)
    until(lambda: os.path.exists(folder + "/opened"), "the file was not opened")
    assert open(folder + "/opened").read() == own
    print("the desktop's dialog for a folder, once, gone and missing, and the file")

def alive(pid):
    """The children of the program that still run, by their first word: gui, settings."""
    found = {}
    with open(f"/proc/{pid}/task/{pid}/children") as f:
        for c in f.read().split():
            try:
                with open(f"/proc/{c}/cmdline", "rb") as g:
                    found[g.read().split(b"\0")[1].decode()] = int(c)
            except (OSError, IndexError):
                pass
    return found

def renewing():
    with open(own, "w") as f:
        f.write("[Shortcuts]\nTAKE_SCREENSHOT=F8\n")
    c = Portal(none).c
    r = subprocess.Popen([shot, "--no-notifications"], env=ENV, stderr=subprocess.PIPE, text=True)
    F8, F9 = 0xFFC5, 0xFFC6
    def find():
        for name in c.call_sync("org.freedesktop.DBus", "/", "org.freedesktop.DBus", "ListNames", None, None,
                                rig.NONE, 2000).unpack()[0]:
            if name[0] != ":":
                continue
            try:
                pid, = c.call_sync("org.freedesktop.DBus", "/", "org.freedesktop.DBus",
                                   "GetConnectionUnixProcessID", V("(s)", (name,)), None, rig.NONE, 2000).unpack()
            except GLib.Error:
                continue
            if pid == r.pid:
                return name
    until(find, "not on the bus")
    first = find()
    def menu(id):
        c.call_sync(find(), "/MenuBar", "com.canonical.dbusmenu", "Event",
                    V("(isvu)", (id, "clicked", V("s", ""), 0)), None, rig.NONE, 2000)
    def capture(key):
        until(x.grab, "the keyboard is not free")
        time.sleep(0.2)
        x.key(key)
        time.sleep(0.5)
        came = not x.grab()
        if came:
            x.key(ESCAPE)
            until(lambda: "gui" not in alive(r.pid), "the selector stays")
        return came
    assert capture(F8) and not capture(F9), "the file names the key"
    menu(5)
    until(is_open, "no window from the menu"); focus()
    menu(5)
    assert capture(F8), "captures go on beside the window"
    assert list(alive(r.pid)) == ["settings"], alive(r.pid)
    focus(); row(HOTKEY); write("F9"); button("save")
    until(lambda: find() not in (None, first), "it did not start again")
    assert r.poll() is None
    assert capture(F9) and not capture(F8), "the new key counts"
    words = open(f"/proc/{r.pid}/cmdline", "rb").read().split(b"\0")
    assert words[:2] == [b"splat", b"--no-notifications"], words
    second = find()
    # Something that needs no restart.
    menu(5)
    until(is_open, "no window"); focus()
    row(QUALITY); write("7"); button("save")
    until(lambda: not alive(r.pid), "the window stays")
    time.sleep(0.2)
    assert find() == second and "jpegQuality=7" in lines()
    # From a terminal the window can only say what to do.
    p = subprocess.Popen([shot, "settings"], env=ENV, stderr=subprocess.PIPE, text=True)
    until(is_open, "no window"); focus()
    row(HOTKEY); write("F8"); button("save")
    time.sleep(0.3)
    assert p.poll() is None and "TAKE_SCREENSHOT=F8" in lines(), "it stays, and has saved"
    x.key(ESCAPE); ended(p)
    menu(6)
    r.wait(5)
    # The command line goes before the file.
    r = subprocess.Popen([shot, "--hotkey", "F9"], env=ENV, stderr=subprocess.PIPE, text=True)
    time.sleep(0.5)
    assert capture(F9) and not capture(F8)
    r.send_signal(signal.SIGTERM); r.wait(5)
    print("the waiting program opens the window, takes its next key, and stays the same process")

def sizes():
    """A tiling window manager gives it any size."""
    p = start("[General]\n")
    w = ours()
    for width, height in ((1, 1), (100, 2000), (3000, 30), (32767, 32767), (WIDTH, HEIGHT)):
        x.send(12, 0, w + struct.pack("<HHII", 12, 0, width, height))
        x.sync()
        time.sleep(0.2)
        x.key(TAB); x.key(TAB)
        assert p.poll() is None, (width, height, p.stderr.read())
    row(QUALITY); write("8"); button("save")
    ended(p)
    assert "jpegQuality=8" in lines()
    print("any size")

def chaos(rounds=6):
    for seed in range(rounds):
        r = random.Random(seed)
        p = start("[General]\n")
        keys = list(x.codes)
        for _ in range(300):
            if r.random() < 0.3:
                # Everything but the three buttons that end it.
                click(r.randrange(WIDTH), r.randrange(0, 16 + 15 * 34))
            else:
                k = r.choice(keys)
                if k not in (ESCAPE, ENTER, 0xFF8D, 32):
                    x.key(k, *r.choice([(), (), ("shift",), ("control",)]))
        time.sleep(0.2)
        assert p.poll() is None, (seed, p.stderr.read())
        x.key(ESCAPE)
        ended(p)
        assert lines() == "[General]\n"
    print(f"{rounds} rounds of random keys and clicks")

try:
    for part in parts or ["values", "wrong", "typing", "choosing", "renewing", "sizes", "chaos"]:
        globals()[part]()
finally:
    rig.daemon.kill()
    x.sync()
print("ok")
