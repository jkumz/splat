"""The resident on the session bus: tray, menu, notifications and captureScreen, with fakes made
with GLib. Usage: desk_test.py SHOT. Needs DISPLAY and a Python with GLib's Gio."""
import os, signal, shutil, socket, struct, subprocess, sys, tempfile, time
from gi.repository import Gio, GLib
shot = sys.argv[1]
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
from xclient import Client
folder = tempfile.mkdtemp()
c = Client()
loop = GLib.MainContext.default()
NONE = Gio.DBusCallFlags.NONE
WATCHER, NOTICES = "org.kde.StatusNotifierWatcher", "org.freedesktop.Notifications"

def until(test, wait=4.0, what="nothing happened"):
    end = time.time() + wait
    while time.time() < end:
        loop.iteration(False)
        if test():
            return
        time.sleep(0.003)
    assert False, what() if callable(what) else what

def rest(seconds):
    end = time.time() + seconds
    while time.time() < end:
        loop.iteration(False)
        time.sleep(0.003)

class Daemon:
    def __init__(self):
        self.path = os.path.join(folder, "bus")
        if os.path.exists(self.path):
            os.unlink(self.path)
        services = os.path.join(folder, "services")
        os.makedirs(services, exist_ok=True)
        conf = os.path.join(folder, "bus.conf")
        with open(conf, "w") as f:
            f.write(f"""<busconfig><type>session</type><listen>unix:path={self.path}</listen>
                <servicedir>{services}</servicedir><policy context="default">
                <allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/>
                <allow own="*"/></policy></busconfig>""")
        self.p = subprocess.Popen(["dbus-daemon", "--config-file=" + conf, "--nofork"],
                                  stderr=subprocess.DEVNULL)
        until(lambda: os.path.exists(self.path))
        time.sleep(0.05)

    def join(self):
        flags = Gio.DBusConnectionFlags
        c = Gio.DBusConnection.new_for_address_sync(
            "unix:path=" + self.path, flags.AUTHENTICATION_CLIENT |
            flags.MESSAGE_BUS_CONNECTION, None, None)
        c.set_exit_on_close(False)
        return c

    def end(self):
        self.p.kill()
        self.p.wait()

class Server:
    """Owns a name and writes down its calls. `answer` gives a reply, None for silence, or an
    exception's text."""
    def __init__(self, bus, name, path, xml, answer):
        self.c = bus.join()
        self.name, self.calls, self.answer = name, [], answer
        node = Gio.DBusNodeInfo.new_for_xml(xml)
        self.c.register_object(path, node.interfaces[0], self.on_call, None, None)
        self.own()

    def own(self, flags=4):
        r = self.c.call_sync("org.freedesktop.DBus", "/", "org.freedesktop.DBus", "RequestName",
                             GLib.Variant("(su)", (self.name, flags)), None, NONE, 2000)
        assert r.unpack()[0] in (1, 4), r

    def leave(self):
        self.c.call_sync("org.freedesktop.DBus", "/", "org.freedesktop.DBus", "ReleaseName",
                         GLib.Variant("(s)", (self.name,)), None, NONE, 2000)

    def on_call(self, connection, sender, path, interface, member, args, call):
        self.calls.append((sender, member, args.unpack(), args, call, time.time()))
        r = self.answer(self, member, args)
        if isinstance(r, str):
            call.return_dbus_error("org.x.Error", r)
        elif r is not None:
            call.return_value(r)

def watcher(bus, answer=lambda s, m, a: GLib.Variant("()", ())):
    return Server(bus, WATCHER, "/StatusNotifierWatcher", f"""<node><interface name="{WATCHER}">
        <method name="RegisterStatusNotifierItem"><arg type="s" direction="in"/></method>
        </interface></node>""", answer)

def notices(bus, answer=lambda s, m, a: GLib.Variant("(u)", (40 + len(s.calls),))):
    return Server(bus, NOTICES, "/org/freedesktop/Notifications", f"""<node>
        <interface name="{NOTICES}"><method name="Notify"><arg type="s" direction="in"/>
        <arg type="u" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/>
        <arg type="s" direction="in"/><arg type="as" direction="in"/>
        <arg type="a{{sv}}" direction="in"/><arg type="i" direction="in"/>
        <arg type="u" direction="out"/></method></interface></node>""", answer)

class Resident:
    def __init__(self, bus, *args, **more):
        self.log = os.path.join(folder, "log")
        env = {**os.environ, "DBUS_SESSION_BUS_ADDRESS": "unix:path=" + (bus.path if bus else
                                                                          "/none"), **more}
        self.p = subprocess.Popen([shot, *args], stderr=open(self.log, "w"), env=env)
        self.bus = bus
        self.name = None

    def said(self):
        with open(self.log) as f:
            return f.read()

    def ready(self, w):
        until(lambda: w.calls, what=lambda: "no registration: " + self.said())
        self.name = w.calls[-1][0]
        assert w.calls[-1][2] == (self.name,), w.calls
        return self

    def call(self, path, interface, member, args=None, wait=3000):
        return self.bus.me.call_sync(self.name, path, interface, member, args, None, NONE,
                                     wait).unpack()

    def refuses(self, error, *args):
        try:
            r = self.call(*args)
        except GLib.Error as e:
            assert error in e.message, (args, e.message)
            return
        assert False, (args, "was answered with", r)

    def children(self):
        with open(f"/proc/{self.p.pid}/task/{self.p.pid}/children") as f:
            return [int(p) for p in f.read().split()]

    def child(self):
        """The words of the capture that runs now."""
        for p in self.children():
            try:
                with open(f"/proc/{p}/cmdline", "rb") as f:
                    words = f.read().split(b"\0")
                if words[0] == b"splat":
                    return b" ".join(words[1:-1]).decode()
            except (FileNotFoundError, ProcessLookupError):
                pass
        return ""

    def cancel(self):
        """Ends an open selector."""
        def closed():
            c.fake(2, c.codes[0xFF1B])
            c.fake(3, c.codes[0xFF1B])
            c.sync()
            time.sleep(0.03)
            return not self.children()
        until(closed)

    def end(self):
        assert self.p.poll() is None, (self.p.poll(), self.said())
        self.p.terminate()
        until(lambda: self.p.poll() is not None, 8.0)
        assert self.p.returncode == 0, (self.p.returncode, self.said())

ITEM, MENU = ("/StatusNotifierItem", "org.kde.StatusNotifierItem"), ("/MenuBar",
                                                                    "com.canonical.dbusmenu")
PROPS = "org.freedesktop.DBus.Properties"
V = GLib.Variant
LABELS = ["Take screenshot", "Copy full screen", "Save full screen", None, "Settings", "Quit"]

def begin():
    bus = Daemon()
    bus.me = bus.join()
    return bus

def test_item():
    bus = begin()
    w = watcher(bus)
    r = Resident(bus, "--hotkey", "none").ready(w)
    all, = r.call(ITEM[0], PROPS, "GetAll", V("(s)", (ITEM[1],)))
    assert set(all) == {"Category", "Id", "Title", "Status", "IconName", "IconPixmap", "ToolTip",
                        "ItemIsMenu", "Menu"}
    assert all["ItemIsMenu"] is False and all["Menu"] == "/MenuBar" and all["IconName"] == ""
    assert all["Status"] == "Active" and all["Category"] == "ApplicationStatus"
    assert all["ToolTip"] == ("", [], "Take a screenshot", "")
    for (w1, h1, pixels), size in zip(all["IconPixmap"], (22, 44)):
        assert (w1, h1, len(pixels)) == (size, size, size * size * 4)
        assert set(pixels[::4]) == {0, 255}, "only full or no opacity, for swaybar"
        assert bytes(pixels[:4]) == bytes(4)
        # The tile near an edge, and the mark to the left of its hole.
        at = lambda x, y: bytes(pixels[(y * size // 44 * size + x * size // 44) * 4:][:4])
        assert at(22, 2) == b"\xff\xbf\x28\x43" and at(10, 22) == b"\xff\xf7\xf1\xe9"
        assert at(22, 22) == at(22, 2), "the hole"
    for name, value in all.items():
        assert r.call(ITEM[0], PROPS, "Get", V("(ss)", (ITEM[1], name))) == (value,), name
    menu, = r.call(MENU[0], PROPS, "GetAll", V("(s)", (MENU[1],)))
    assert menu == {"Version": 2, "Status": "normal", "TextDirection": "ltr",
                    "IconThemePath": []}, menu
    for path, word in (("/", "captureScreen"), (ITEM[0], "Activate"), (MENU[0], "GetLayout")):
        xml, = r.call(path, "org.freedesktop.DBus.Introspectable", "Introspect")
        Gio.DBusNodeInfo.new_for_xml(xml)
        assert word in xml
    r.call("/any", "org.freedesktop.DBus.Peer", "Ping")
    # What nobody should ask.
    r.refuses("UnknownProperty", ITEM[0], PROPS, "Get", V("(ss)", (ITEM[1], "Nope")))
    r.refuses("UnknownInterface", ITEM[0], PROPS, "GetAll", V("(s)", ("a.b",)))
    r.refuses("InvalidArgs", ITEM[0], PROPS, "GetAll")
    r.refuses("ReadOnly", ITEM[0], PROPS, "Set", V("(ssv)", (ITEM[1], "Id", V("s", "x"))))
    r.refuses("UnknownMethod", *ITEM, "Explode")
    r.refuses("UnknownMethod", "/", "org.flameshot.Flameshot", "attachPin", V("(ay)", (b"",)))
    r.refuses("UnknownObject", "/other", ITEM[1], "Activate", V("(ii)", (0, 0)))
    r.refuses("UnknownMethod", MENU[0], "a.b", "GetLayout")
    r.end()
    bus.end()
    print("item: all properties, one by one too, three descriptions, 8 wrong questions")

def test_menu():
    bus = begin()
    w = watcher(bus)
    r = Resident(bus, "--hotkey", "none").ready(w)
    kde = r.call(*MENU, "GetLayout", V("(iias)", (0, 1, [])))
    gnome = r.call(*MENU, "GetLayout", V("(iias)", (0, -1, ["type", "children-display"])))
    names = ["type", "label", "visible", "enabled", "children-display", "accessible-desc"]
    xfce = r.call(*MENU, "GetLayout", V("(iias)", (0, -1, names)))
    assert kde == gnome == xfce
    revision, (root, props, children) = kde
    assert revision == 1 and root == 0 and props == {"children-display": "submenu"}
    assert [e[0] for e in children] == [1, 2, 3, 4, 5, 6] and not any(e[2] for e in children)
    assert [e[1].get("label") for e in children] == LABELS
    assert children[3][1] == {"type": "separator"}
    one = r.call(*MENU, "GetLayout", V("(iias)", (2, -1, [])))
    assert one == (1, (2, {"label": "Copy full screen"}, [])), one
    group, = r.call(*MENU, "GetGroupProperties", V("(aias)", ([0, 6, 1, 99, -1], [])))
    assert group == [(0, props), (6, {"label": "Quit"}), (1, {"label": LABELS[0]})], group
    group, = r.call(*MENU, "GetGroupProperties", V("(aias)", ([], names)))
    assert [g[0] for g in group] == [0, 1, 2, 3, 4, 5, 6]
    assert r.call(*MENU, "AboutToShow", V("(i)", (0,))) == (False,)
    many = V("(iias)", (0, -1, ["x" * 200] * 60))
    assert r.call(*MENU, "GetLayout", many) == kde
    r.refuses("InvalidArgs", *MENU, "GetLayout", V("(iias)", (77, 1, [])))
    r.refuses("InvalidArgs", *MENU, "GetGroupProperties", V("(aias)", ([1] * 65, [])))
    r.refuses("InvalidArgs", *MENU, "Event", V("(is)", (1, "clicked")))
    r.refuses("UnknownMethod", *MENU, "EventGroup", V("(a(isvu))", ([],)))
    # Only a click starts something, whatever type the extra value has.
    for id, what in ((1, "opened"), (1, "hovered"), (0, "clicked"), (4, "clicked"),
                     (9, "clicked"), (-1, "clicked")):
        r.call(*MENU, "Event", V("(isvu)", (id, what, V("s", ""), 0)))
    rest(0.4)
    assert not r.children()
    sent = time.time()
    r.call(*MENU, "Event", V("(isvu)", (1, "clicked", V("i", 0), 7)))
    until(r.child)
    assert time.time() - sent > 0.14, "the menu was still on the screen"
    held = [os.readlink(f"/proc/{r.children()[0]}/fd/{n}") for n in os.listdir(f"/proc/{r.children()[0]}/fd")]
    # The selector has the lock file open for its own seat.
    assert sum(".lock" in name for name in held) <= 1, ("the resident's lock was handed down", held)
    assert r.child() == "gui --tell"
    r.cancel()
    for start in (lambda: r.call(*ITEM, "Activate", V("(ii)", (3, 4))),
                  lambda: r.call("/", "org.flameshot.Flameshot", "captureScreen")):
        start()
        until(r.child)
        assert r.child() == "gui --tell"
        r.cancel()
    for name in ("SecondaryActivate", "ContextMenu"):
        r.call(*ITEM, name, V("(ii)", (0, 0)))
    r.call(*ITEM, "Scroll", V("(is)", (120, "Vertical")))
    owner = r.bus.me.call_sync("org.freedesktop.DBus", "/", "org.freedesktop.DBus",
                               "GetNameOwner", V("(s)", ("org.flameshot.Flameshot",)), None, NONE,
                               1000).unpack()
    assert owner == (r.name,)
    r.call(*MENU, "Event", V("(isvu)", (6, "clicked", V("s", ""), 0)))
    until(lambda: r.p.poll() is not None)
    assert r.p.returncode == 0
    bus.end()
    print("menu: KDE's, GNOME's and XFCE's questions, clicks, 4 wrong questions, quit")

def test_watcher():
    bus = begin()
    r = Resident(bus, "--hotkey", "none")
    rest(0.4)
    assert r.p.poll() is None and r.said() == "", "no tray is no problem"
    w = watcher(bus)
    r.ready(w)
    rest(0.2)
    assert len(w.calls) == 1
    w.leave()
    rest(0.1)
    w.own(flags=1)
    until(lambda: len(w.calls) == 2, what="the tray came back")
    # From one owner to the next without a pause.
    second = watcher(bus) if False else None
    third = Server.__new__(Server)
    third.c, third.name, third.calls = bus.join(), WATCHER, []
    third.answer = lambda s, m, a: None
    node = Gio.DBusNodeInfo.new_for_xml(f"""<node><interface name="{WATCHER}"><method
        name="RegisterStatusNotifierItem"><arg type="s" direction="in"/></method></interface>
        </node>""")
    third.c.register_object("/StatusNotifierWatcher", node.interfaces[0], third.on_call, None,
                            None)
    third.own(flags=2)
    until(lambda: len(third.calls) == 1, what="no registration with the new owner")
    # It never answers. Everything else must go on.
    assert r.call("/", "org.freedesktop.DBus.Peer", "Ping") == ()
    r.end()
    r = Resident(bus, "--hotkey", "none", "--no-tray")
    rest(0.4)
    assert len(third.calls) == 1, "--no-tray"
    r.end()
    # Somebody has the stock name already.
    stock = Server(bus, "org.flameshot.Flameshot", "/", """<node><interface name="a.b"/></node>""",
                   lambda *a: None)
    third.calls.clear()
    r = Resident(bus, "--hotkey", "none").ready(third)
    assert r.said() == ""
    r.end()
    bus.end()
    print("tray: late, gone and back, replaced, silent, unwanted; stock's name taken")

def test_bus_lost():
    bus = begin()
    w = watcher(bus)
    r = Resident(bus, "--hotkey", "Print").ready(w)
    bus.end()
    rest(0.3)
    assert r.p.poll() is None
    c.fake(2, c.codes[0xFF61])
    c.fake(3, c.codes[0xFF61])
    c.sync()
    until(r.child, what="the hotkey needs no bus")
    r.cancel()
    bus = begin()
    r.bus = bus
    w = watcher(bus)
    r.ready(w)
    assert r.call("/", "org.freedesktop.DBus.Peer", "Ping") == ()
    # The bus stops reading and answering for a while.
    bus.p.send_signal(signal.SIGSTOP)
    c.fake(2, c.codes[0xFF61])
    c.fake(3, c.codes[0xFF61])
    c.sync()
    until(r.child, what="a hanging bus must not matter")
    r.cancel()
    bus.p.send_signal(signal.SIGCONT)
    assert r.call("/", "org.freedesktop.DBus.Peer", "Ping") == ()
    r.end()
    bus.end()
    r = Resident(None, "--hotkey", "Print")
    rest(0.5)
    c.fake(2, c.codes[0xFF61])
    c.fake(3, c.codes[0xFF61])
    c.sync()
    until(r.child, what="without a bus")
    r.cancel()
    r.end()
    print("bus: lost and found again, hanging, never there")

def door():
    """The address where the resident waits for captures."""
    if hasattr(c, "door"):
        return c.door()
    atom = struct.unpack_from("<I", c.call(16, 0, struct.pack("<Hxx", 14) + b"_SHOT_RESIDENT"), 8)
    window = struct.unpack_from("<I", c.call(23, 0, struct.pack("<I", atom[0])), 8)[0]
    a = c.call(20, 0, struct.pack("<IIIII", window, atom[0], 0, 0, 64))
    return a[32:32 + struct.unpack_from("<I", a, 16)[0]]

def send_words(text):
    """As a capture does it."""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    s.connect(b"\0" + door()[1:])
    s.send(b"SHOT" + struct.pack("<IIIII", 2, 2, len(text), 0, 0) + text)
    s.close()

def test_notices():
    bus = begin()
    w, n = watcher(bus), notices(bus)
    parent = os.path.join(folder, "parent")
    home = os.path.join(parent, "a<b>&ü")
    os.makedirs(home)
    r = Resident(bus, "--hotkey", "none", HOME=home).ready(w)
    def click(id):
        r.call(*MENU, "Event", V("(isvu)", (id, "clicked", V("s", ""), 0)))
    def words(call):
        app, replaces, icon, title, body, actions, hints, wait = call[2]
        assert (app, icon, actions, wait) == ("Splat", "", [], -1)
        assert hints == {"urgency": 1, "desktop-entry": "splat"}
        assert call[3].get_child_value(6).lookup_value("urgency", None).get_type_string() == "y"
        return title, body, replaces
    click(3)
    until(lambda: n.calls, what=r.said)
    title, body, replaces = words(n.calls[0])
    files = os.listdir(home)
    assert len(files) == 1 and files[0].endswith(".png"), (files, n.calls[0][2], r.said())
    clean = os.path.join(home, files[0]).replace("&", "&amp;").replace("<", "&lt;")\
        .replace(">", "&gt;")
    assert (title, body, replaces) == ("Screenshot saved", clean, 0), n.calls[0]
    until(lambda: not r.children())
    click(2)
    until(lambda: len(n.calls) == 2)
    assert words(n.calls[1]) == ("Screenshot copied", "", 41), n.calls[1]
    until(lambda: not r.children())
    # Words that are no text would make the bus throw me out.
    for raw, shown in ((b"a\xffb\xc0\x80c\xed\xa0\x80d\xf4\x90\x80\x80e\xe2\x82", "a?b??c???d????e??"),
                       (b"a\0b\nc\x7f", "a?b?c?"), ("é€😀".encode(), "é€😀"),
                       (b"&" * 1024, "&amp;" * 1023)):
        n.calls.clear()
        send_words(raw)
        until(lambda: n.calls)
        assert words(n.calls[0])[1].rstrip("&amp;") == shown.rstrip("&amp;"), n.calls[0]
        rest(0.05)
    n.calls[:] = [None] * 2
    # A failure with its reason, and one that has no chance to say anything.
    shutil.rmtree(parent)
    open(parent, "w").close()
    click(3)
    until(lambda: len(n.calls) == 3)
    title, body, _ = words(n.calls[2])
    assert title == "Screenshot failed" and "cannot create the file" in body, n.calls[2]
    rest(0.5)
    assert len(n.calls) == 3, "said twice"
    r.call(*ITEM, "Activate", V("(ii)", (0, 0)))
    until(r.children)
    os.kill(r.children()[0], signal.SIGKILL)
    until(lambda: len(n.calls) == 4)
    assert "unexpectedly" in words(n.calls[3])[1], (n.calls[3][2], r.said())
    # A server that does not answer gets one more message at most, the newest.
    n.answer = lambda s, m, a: None
    os.unlink(parent)
    os.makedirs(home)
    for i in range(10):
        until(lambda: not r.children())
        click(3 if i % 2 else 2)
        until(r.children)
    until(lambda: not r.children())
    rest(0.3)
    assert len(n.calls) == 5, len(n.calls)
    assert r.call("/", "org.freedesktop.DBus.Peer", "Ping") == ()
    n.answer = lambda s, m, a: V("(u)", (78,))
    n.calls[4][4].return_value(V("(u)", (77,)))
    until(lambda: len(n.calls) == 6)
    assert words(n.calls[5])[::2] == ("Screenshot saved", 77), n.calls[5]
    rest(0.3)
    assert len(n.calls) == 6
    # The next server has other numbers.
    n.leave()
    fresh = notices(bus)
    click(2)
    until(lambda: fresh.calls)
    assert words(fresh.calls[0])[2] == 0
    until(lambda: not r.children())
    r.end()
    w.calls.clear()
    r = Resident(bus, "--hotkey", "none", "--no-notifications", HOME=home).ready(w)
    r.call(*MENU, "Event", V("(isvu)", (3, "clicked", V("s", ""), 0)))
    until(r.children)
    until(lambda: not r.children())
    rest(0.3)
    assert len(fresh.calls) == 1
    r.end()
    bus.end()
    print("notifications: saved, copied, failed, killed, odd file names, a silent server")

def test_steady():
    """No memory is asked for while panels talk to it."""
    bus = begin()
    w, n = watcher(bus), notices(bus)
    r = Resident(bus, "--hotkey", "none").ready(w)
    def talk(count):
        for _ in range(count):
            r.call(ITEM[0], PROPS, "GetAll", V("(s)", (ITEM[1],)))
            r.call(*MENU, "GetLayout", V("(iias)", (0, -1, [])))
            r.refuses("UnknownMethod", *ITEM, "Explode")
    talk(20)
    trace = os.path.join(folder, "trace")
    s = subprocess.Popen(["strace", "-o", trace, "-e", "trace=brk,mmap,mremap", "-p",
                          str(r.p.pid)], stderr=subprocess.DEVNULL)
    rest(0.4)
    def private():
        with open(f"/proc/{r.p.pid}/smaps_rollup") as f:
            return sum(int(l.split()[1]) for l in f if l.startswith("Private_Dirty"))
    os.sync()
    before = private()
    talk(300)
    r.call(*MENU, "Event", V("(isvu)", (3, "clicked", V("s", ""), 0)))
    until(lambda: n.calls)
    after = private()
    rest(0.2)
    s.send_signal(signal.SIGINT)
    s.wait()
    with open(trace) as f:
        calls = [l for l in f if l.startswith(("brk", "mremap")) or l.startswith("mmap")
                 and "MAP_STACK" not in l]
    assert not calls and after <= before + 16, (before, after, calls[:3])
    r.end()
    bus.end()
    print(f"900 questions: {before} KiB before, {after} KiB after, no memory asked for")

only = os.environ.get("ONLY")
try:
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not only or name in only.split()):
            test()
    print("ok")
except BaseException:
    print(open(os.path.join(folder, "log")).read())
    raise
finally:
    shutil.rmtree(folder, ignore_errors=True)
    subprocess.run(["pkill", "-P", str(os.getpid())])
