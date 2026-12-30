"""Pasting into the text tool on Wayland: the picture must be the same as after typing the text.
Usage: way_paste_test.py SHOT. SWAY as in wayland_rig.py."""
import array, io, os, socket, subprocess, sys, tempfile, threading, time
import numpy
from PIL import Image
from wayland_rig import Client as Wire, sway, text as words_in, words
from wclient import Client
shot = sys.argv[1]
UTF8 = "text/plain;charset=utf-8"
ESCAPE, ENTER = 0xFF1B, 0xFF0D

class Owner(Wire):
    """Owns the clipboard, and gives each pipe to `serve`."""
    def __init__(self, types, serve):
        self.files, self.serve, self.asked, self.lost = [], serve, [], False
        super().__init__()
        manager = self.bind("ext_data_control_manager_v1", 1) or self.bind("zwlr_data_control_manager_v1", 1)
        seat = self.bind("wl_seat", 1)
        device, self.source = self.new(), self.new(self.on_source)
        self.ask(manager, 1, "uu", device, seat)
        self.ask(manager, 0, "u", self.source)
        for one in types: self.ask(self.source, 0, "s", one)
        self.ask(device, 0, "u", self.source)
        self.sync()
        self.running = True
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def on_source(self, event, data):
        if event == 1: self.lost = True; return
        self.asked.append(words_in(data)[0])
        threading.Thread(target=self.serve, args=[self.files.pop(0)], daemon=True).start()

    def run(self):
        while self.running: self.pump(0.05)

    def pump(self, wait):
        real = self.socket
        class Files:
            fileno = real.fileno
            def recv(_, size):
                data, extra, _, _ = real.recvmsg(size, 1024)
                for _, _, raw in extra: self.files += array.array("i", raw[:len(raw) // 4 * 4])
                return data
        self.socket = Files()
        self.socket.sendmsg = real.sendmsg
        try: super().pump(wait)
        finally: self.socket = real

    def end(self): self.running = False; self.thread.join(); self.socket.close()

def whole(data):
    def serve(pipe):
        with os.fdopen(pipe, "wb") as file: file.write(data)
    return serve

def slow(data, pause=0.004):
    def serve(pipe):
        for i in range(len(data)): os.write(pipe, data[i:i + 1]); time.sleep(pause)
        os.close(pipe)
    return serve

def endless(pipe):
    try:
        while True: os.write(pipe, b"i" * 999)
    except BrokenPipeError: pass
    os.close(pipe)

def silent(pipe): pass

def result(act):
    """Opens the text tool, does this between two typed letters, and gives the picture."""
    p = subprocess.Popen([shot, "gui", "-r"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={**os.environ, "SPLAT_STATS": "1"})
    end = time.time() + 8
    while x.grab(): assert p.poll() is None and time.time() < end, p.communicate(); time.sleep(0.03)
    time.sleep(0.2)
    x.key("t"); x.drag((60, 60), (60, 60)); x.key("a")
    act()
    x.key("z"); time.sleep(0.1)
    x.key(ESCAPE); x.key("a", "control"); x.key(ENTER)
    out, err = p.communicate(timeout=20)
    assert p.returncode == 0 and b"allocations=0" in err, (p.returncode, err)
    return numpy.asarray(Image.open(io.BytesIO(out)).convert("RGB"))

def typed(text): return result(lambda: [x.key(c) for c in text])
def paste(wait=0.3): x.key("v", "control"); time.sleep(wait)
def same(one, other, what): assert one.shape == other.shape and (one == other).all(), what

def owned(types, serve, wait=0.3, asked=None):
    owner = Owner(types, serve)
    got = result(lambda: paste(wait))
    owner.end()
    assert owner.asked == ([types[0]] if asked is None else asked), owner.asked
    return got

with sway(["output * resolution 1600x900 bg #203040 solid_color"]):
    x = Client()
    nothing, hello = typed(""), typed("hello2")
    assert (nothing != hello).any()
    same(result(paste), nothing, "an empty clipboard")
    subprocess.run(["wl-copy", "hello2"], check=True)
    same(result(paste), hello, "wl-copy")
    for types in ([UTF8], ["UTF8_STRING"], ["text/plain"]): same(owned(types, whole(b"hello2")), hello, types)
    same(owned(["text/plain", "STRING", "UTF8_STRING", "text/html", UTF8], whole(b"hello2"), asked=[UTF8]), hello, "many types")
    same(owned(["image/png", "text/html", "x" * 300], whole(b"hello2"), asked=[]), nothing, "no text")
    same(owned([UTF8], whole(b"")), nothing, "an empty text")
    print("ok pasted from wl-copy and from owners with 3 names for text, and nothing from others")

    odd = "Gr\u00fc\u00dfe \u20ac 1\r\n2\t3".encode()
    subprocess.run(["wl-copy"], input=odd, check=True)
    want = result(paste)
    assert (want != nothing).any()
    same(owned([UTF8], slow(odd), 0.6), want, "one byte at a time")
    line = b"0123456789 abcdef\n"
    subprocess.run(["wl-copy", "-t", UTF8], input=(line * 300)[:4095], check=True)
    want = result(lambda: paste(1.0))
    same(owned([UTF8], whole(line * 60_000), 1.0), want, "a text that is too long")
    owned([UTF8], endless, 1.0)
    print("ok pieces, long and endless texts")

    # An owner that says nothing does not stop the typing, and the next try may work.
    owner = Owner([UTF8], silent)
    def twice():
        paste(0.1); paste(0.1)
        x.key("h"); x.key("e")
        time.sleep(2.2)
        subprocess.run(["wl-copy", "llo2"], check=True)
        paste()
    same(result(twice), hello, "a silent owner")
    assert owner.asked == [UTF8], "asked again while waiting"
    # The text ends before the answer comes: it goes nowhere.
    owner.end()
    owner = Owner([UTF8], lambda pipe: (time.sleep(0.5), whole(b"hello2")(pipe)))
    def leave():
        paste(0.05)
        x.key(ESCAPE); time.sleep(0.7)
        x.drag((200, 60), (200, 60))
    late = result(leave)
    owner.serve = silent
    def without():
        x.key(ESCAPE); time.sleep(0.1); x.drag((200, 60), (200, 60))
    same(late, result(without), "a text that nobody waits for any more")
    owner.end()
    # Many changes while the selector is open: each brings an object that must be given back.
    def many():
        for n in range(80): subprocess.run(["wl-copy", f"no{n}"], check=True)
        subprocess.run(["wl-copy", "hello2"], check=True); time.sleep(0.1)
        paste()
    same(result(many), hello, "80 changes of the clipboard")
    print("ok silent and late owners, 80 changes of the clipboard")
