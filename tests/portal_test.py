"""Saving and opening through the desktop's dialogs, with a fake portal that also misbehaves.
Usage: portal_test.py SHOT. Needs DISPLAY, dbus-daemon and a Python with GLib's Gio."""
import os, subprocess, sys, tempfile, threading, time, urllib.parse
from gi.repository import Gio, GLib
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
from xclient import Client
shot = sys.argv[1]
folder = tempfile.mkdtemp()
home = folder + "/home"
os.makedirs(home + "/Pictures")
os.makedirs(home + "/.config/splat")
os.makedirs(folder + "/bin")
x = Client()
V, NONE = GLib.Variant, Gio.DBusCallFlags.NONE
SHIFT = "shift"
NAME, PLACE = "org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop"
XML = """<node><interface name="org.freedesktop.portal.FileChooser">
<method name="SaveFile"><arg type="s" direction="in"/><arg type="s" direction="in"/>
<arg type="a{sv}" direction="in"/><arg type="o" direction="out"/></method>
<method name="OpenFile"><arg type="s" direction="in"/><arg type="s" direction="in"/>
<arg type="a{sv}" direction="in"/><arg type="o" direction="out"/></method></interface>
<interface name="org.freedesktop.portal.OpenURI"><method name="OpenFile">
<arg type="s" direction="in"/><arg type="h" direction="in"/><arg type="a{sv}" direction="in"/>
<arg type="o" direction="out"/></method></interface></node>"""

with open(folder + "/bin/xdg-open", "w") as f:
    f.write(f'#!/bin/sh\nprintf "%s" "$1" > {folder}/new; mv {folder}/new {folder}/opened\n')
os.chmod(folder + "/bin/xdg-open", 0o755)
with open(folder + "/bus.conf", "w") as f:
    f.write(f"""<busconfig><type>session</type><listen>unix:path={folder}/bus</listen>
        <policy context="default"><allow send_destination="*" eavesdrop="true"/>
        <allow eavesdrop="true"/><allow own="*"/></policy></busconfig>""")
daemon = subprocess.Popen(["dbus-daemon", "--config-file", folder + "/bus.conf", "--nofork"])
while not os.path.exists(folder + "/bus"):
    time.sleep(0.02)
threading.Thread(target=GLib.MainLoop().run, daemon=True).start()

class Portal:
    """Answers a call with `act(self, sender, place)`, on a thread that may take its time."""
    def __init__(self, act):
        flags = Gio.DBusConnectionFlags
        self.c = Gio.DBusConnection.new_for_address_sync(
            f"unix:path={folder}/bus", flags.AUTHENTICATION_CLIENT | flags.MESSAGE_BUS_CONNECTION,
            None, None)
        self.c.set_exit_on_close(False)
        self.act, self.args, self.content = act, None, None
        for one in Gio.DBusNodeInfo.new_for_xml(XML).interfaces:
            self.c.register_object(PLACE, one, self.on_call, None, None)
        self.c.call_sync("org.freedesktop.DBus", "/", "org.freedesktop.DBus", "RequestName",
                         V("(su)", (NAME, 4)), None, NONE, 2000)

    def on_call(self, connection, sender, path, interface, member, args, call):
        self.member, self.args = member, args.unpack()
        if interface.endswith("OpenURI"):
            fd = call.get_message().get_unix_fd_list().get(self.args[1])
            with open(fd, "rb") as f:
                self.content = f.read()
        self.call, self.sender = call, sender
        self.place = f"{PLACE}/request/{sender[1:].replace('.', '_')}/{self.args[2]['handle_token']}"
        threading.Thread(target=self.act, args=(self,)).start()

    def show(self, place=None):
        self.call.return_value(V("(o)", (place or self.place,)))

    def respond(self, code, answer=None, place=None):
        # Sent to everybody, as some portals do it. Others send it to the caller only.
        body = GLib.Variant.new_tuple(V("u", code), answer or V("a{sv}", {}))
        self.c.emit_signal(None, place or self.place, "org.freedesktop.portal.Request", "Response",
                           body)
        try:
            self.c.flush_sync(None)
        except GLib.Error:
            pass  # The program was so quick that this connection is closed already.

    def end(self):
        self.c.close_sync(None)

def uris(*all, **more):
    return V("a{sv}", {**more, "uris": V("as", all)})

def run(act, key="s", *modifiers, args=(), settings="", bus=True, limit=8):
    """Selects, presses the key, and gives the status, the path, what was said, and the portal."""
    with open(home + "/.config/splat/splat.ini", "w") as f:
        f.write("[General]\n" + settings)
    portal = Portal(act) if act else None
    env = {**os.environ, "HOME": home, "XDG_CONFIG_HOME": home + "/.config",
           "PATH": folder + "/bin:" + os.environ["PATH"],
           "DBUS_SESSION_BUS_ADDRESS": f"unix:path={folder}/{'bus' if bus else 'none'}"}
    p = subprocess.Popen([shot, "gui", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         env=env, text=True)
    end = time.time() + 8
    while x.grab():
        assert time.time() < end, "the selector never took the input"
        time.sleep(0.03)
    time.sleep(0.2)
    x.drag((100, 100), (200, 180), (300, 250))
    x.sync()
    time.sleep(0.1)
    x.key(key, *(["control"] if key != 0xFF0D else []), *modifiers)
    out, err = p.communicate(timeout=limit)
    if portal:
        portal.end()
    return p.returncode, out.strip(), err, portal

def chosen(path, before=None):
    def act(p):
        p.show()
        time.sleep(0.05)
        p.respond(0, uris("file://" + urllib.parse.quote(path), **(before or {})))
    return act

def is_usual(got, what):
    code, path, err, _ = got
    assert code == 0 and path.startswith(home + "/Pictures/") and "no dialog" in err, (what, got)
    with open(path, "rb") as f:
        assert f.read(4) == b"\x89PNG", what

def saving():
    target = home + "/é 100% #1?.webp"
    before = {"choices": V("a(ss)", [("a", "b")]), "n": V("(a(sa(us))tb)", ([("P", [(0, "*")])], 7, 1)),
              "bytes": V("ay", b"abc"), "x": V("x", 5), "g": V("g", "as")}
    code, path, err, p = run(chosen(target, before), "s", SHIFT)
    assert (code, path, err) == (0, target, ""), (code, path, err)
    with open(target, "rb") as f:
        assert f.read(12)[8:] == b"WEBP"
    parent, title, options = p.args
    assert parent == "" and title and options["current_name"].endswith(".png"), p.args
    assert bytes(options["current_folder"]) == (home + "/Pictures").encode() + b"\0", options
    assert options["filters"][0] == options["current_filter"] == ("PNG", [(0, "*.png")]), options
    assert len(options["filters"]) == 6
    # The dialog has asked about the file that is there.
    with open(home + "/old.jpg", "w") as f:
        f.write("old")
    code, path, _, p = run(chosen(home + "/old.jpg"), "s", settings="savePathFixed=false\n")
    assert code == 0 and path == home + "/old.jpg" and p.args, (code, path)
    with open(path, "rb") as f:
        assert f.read(2) == b"\xff\xd8"
    code, path, _, p = run(chosen("/no"), 0xFF0D, settings="savePathFixed=false\n",
                           args=("-p", home + "/given.png"))
    assert code == 0 and path == home + "/given.png" and p.args is None, "a path asks nothing"
    code, path, _, p = run(chosen("/no"), "s")
    assert code == 0 and p.args is None and "/Pictures/" in path, "Ctrl+S saves at once"
    code, path, err, p = run(chosen("/none/a.png"), "s", SHIFT)
    assert code == 1 and "folder does not exist" in err, (code, err)
    print("names with odd letters, other kinds, replaced files and paths that ask nothing")

def orders():
    good = lambda n: uris(f"file://{home}/{n}.png")
    def early(p):
        p.respond(0, good("early"))
        time.sleep(0.05)
        p.show()
    def old(p):
        p.show(PLACE + "/request/old")
        p.respond(0, good("old"), PLACE + "/request/old")
    def others(p):
        p.show()
        p.respond(0, good("wrong"), PLACE + "/request/other/one")
        p.respond(0, good("others"))
    for name, act in (("early", early), ("old", old), ("others", others)):
        code, path, err, _ = run(act, "s", SHIFT)
        assert (code, path) == (0, f"{home}/{name}.png"), (name, code, path, err)
    print("answers before the reply, at an old place, and after somebody else's")

def endings():
    def refuse(p): p.call.return_dbus_error("org.x.Error", "no")
    def cancel(p): p.show(); time.sleep(0.05); p.respond(1)
    def closed(p): p.show(); time.sleep(0.6); p.respond(2)
    def broken(p): p.show(); p.respond(2)
    def leave(p): p.show(); time.sleep(0.6); p.c.close_sync(None)
    for name, act in (("cancel", cancel), ("closed", closed)):
        code, path, err, _ = run(act, "s", SHIFT)
        assert code == 2 and path == "", (name, code, path, err)
    for name, act in (("refuse", refuse), ("broken", broken)):
        is_usual(run(act, "s", SHIFT), name)
    is_usual(run_leaving(leave), "leave")
    is_usual(run(None, "s", SHIFT), "no portal")
    is_usual(run(None, "s", SHIFT, bus=False), "no bus")
    is_usual(run(lambda p: None, "s", SHIFT, limit=25), "silence")
    print("cancelled, closed, refused, broken, gone, silent, missing, and without a bus")

def run_leaving(act):
    end = Portal.end
    Portal.end = lambda self: None
    try:
        return run(act, "s", SHIFT)
    finally:
        Portal.end = end

def lies():
    bad = [uris(), uris("http://a/b.png"), uris("file://host/b.png"), uris("file:///a%0"),
           uris("file:///a%zz"), uris("file:///a%00b"), uris("file:///a%ff.png"), uris("file://"),
           V("a{sv}", {"uris": V("s", "file:///a")}), V("a{sv}", {"uris": V("ay", b"abc")}),
           V("a{sv}", {"a": V("v", V("s", "x")), "uris": V("as", ["file:///a.png"])}),
           V("a{sv}", {f"k{i}": V("u", i) for i in range(100)}), V("s", "words"),
           uris("file:///" + "a" * 20000)]
    for i, answer in enumerate(bad):
        def act(p):
            p.show()
            p.respond(0, answer)
        # The last one does not fit into our buffer, so it is as good as none.
        if i == len(bad) - 1:
            def act(p):
                p.show()
                p.respond(0, answer)
                time.sleep(0.5)
                p.c.close_sync(None)
            is_usual(run_leaving(act), answer)
            continue
        is_usual(run(act, "s", SHIFT), answer)
    print(f"{len(bad)} answers that make no sense")

def opening():
    def fine(p): p.show(); time.sleep(0.05); p.respond(0)
    def cancel(p): p.show(); time.sleep(0.05); p.respond(1)
    def refuse(p): p.call.return_dbus_error("org.x.Error", "no")
    for act in (fine, cancel, refuse, None):
        if os.path.exists(folder + "/opened"):
            os.unlink(folder + "/opened")
        code, path, err, p = run(act, "o")
        assert code == 0 and path.startswith(home + "/Pictures/"), (code, path, err)
        if act in (fine, cancel):
            time.sleep(0.2)
            with open(path, "rb") as f:
                assert f.read() == p.content, "the portal got another file"
            assert p.args[2]["ask"] is True and not os.path.exists(folder + "/opened")
            continue
        end = time.time() + 3
        while not os.path.exists(folder + "/opened"):
            assert time.time() < end, "xdg-open was not started"
            time.sleep(0.02)
        with open(folder + "/opened") as f:
            assert f.read() == path
    os.unlink(folder + "/bin/xdg-open")
    os.environ["PATH"], before = "/none", os.environ["PATH"]
    code, path, err, _ = run(None, "o")
    os.environ["PATH"] = before
    assert code == 0 and path and "no program" in err, (code, path, err)
    print("the file reaches the portal, and xdg-open without one")

if __name__ == "__main__":
    try:
        parts = sys.argv[2:] or ["saving", "orders", "endings", "lies", "opening"]
        for part in parts:
            globals()[part]()
    finally:
        daemon.kill()
    print("ok")
