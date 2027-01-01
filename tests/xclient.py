"""A small X11 client for tests: screen contents, fake input and covering windows."""
import os, select, socket, struct

class Client:
    def __init__(self):
        self.heard = []
        self.socket = socket.socket(socket.AF_UNIX)
        number = os.environ["DISPLAY"].split(":")[1].split(".")[0]
        self.socket.connect("/tmp/.X11-unix/X" + number)
        self.socket.sendall(struct.pack("<BxHHHHxx", 108, 11, 0, 0, 0))
        self.stream = self.socket.makefile("rb")
        head = self.stream.read(8)
        assert head[0] == 1, "login refused"
        setup = self.stream.read(struct.unpack_from("<H", head, 6)[0] * 4)
        self.next_id = struct.unpack_from("<I", setup, 4)[0]
        vendor, = struct.unpack_from("<H", setup, 16)
        self.first_key = setup[26]
        self.last_key = setup[27]
        at = 32 + (vendor + 3) // 4 * 4 + setup[21] * 8
        self.root, = struct.unpack_from("<I", setup, at)
        self.width, self.height = struct.unpack_from("<HH", setup, at + 20)
        self.xtest = self.extension("XTEST")
        self.codes = self.read_codes()

    def send(self, major, minor, body=b""):
        body += b"\0" * (-len(body) % 4)
        self.socket.sendall(struct.pack("<BBH", major, minor, 1 + len(body) // 4) + body)

    def reply(self):
        while True:
            head = self.stream.read(32)
            assert head[0] != 0, ("X error", head[1], head[10])
            more = struct.unpack_from("<I", head, 4)[0] * 4 if head[0] == 1 else 0
            body = self.stream.read(more)
            if head[0] == 1:
                return head + body
            self.heard = self.heard[-99:] + [head]

    def call(self, major, minor, body=b""):
        self.send(major, minor, body)
        return self.reply()

    def sync(self):
        self.call(43, 0)

    def new_id(self):
        self.next_id += 1
        return self.next_id

    def extension(self, name):
        r = self.call(98, 0, struct.pack("<Hxx", len(name)) + name.encode())
        assert r[8], name + " is missing"
        return r[9]

    def picture(self):
        """The whole screen as rows of blue, green, red, unused."""
        return self.call(73, 2, struct.pack("<IhhHHI", self.root, 0, 0, self.width, self.height,
                                            0xFFFFFFFF))[32:]

    def read_codes(self):
        """The first key code that gives each symbol without modifiers."""
        count = self.last_key - self.first_key + 1
        r = self.call(101, 0, struct.pack("<BBxx", self.first_key, count))
        codes = {}
        for i in range(count):
            symbol, = struct.unpack_from("<I", r, 32 + i * r[1] * 4)
            codes.setdefault(symbol, self.first_key + i)
        return codes

    def fake(self, kind, detail=0, x=0, y=0):
        root = self.root if kind == 6 else 0
        self.send(self.xtest, 2, struct.pack("<BBxxIIxxxxxxxxhhxxxxxxxx", kind, detail, 0, root,
                                             x, y))

    def move(self, x, y):
        self.fake(6, 0, x, y)

    def press(self, button=1):
        self.fake(4, button)

    def release(self, button=1):
        self.fake(5, button)

    def click(self, button=1):
        self.press(button)
        self.release(button)

    def drag(self, *places, button=1):
        self.move(*places[0])
        self.press(button)
        for p in places[1:]:
            self.move(*p)
        self.release(button)
        self.sync()

    def key(self, symbol, *modifiers):
        names = {"control": 0xFFE3, "shift": 0xFFE1, "alt": 0xFFE9}
        code = self.codes[ord(symbol) if isinstance(symbol, str) else symbol]
        for m in modifiers:
            self.fake(2, self.codes[names[m]])
        self.fake(2, code)
        self.fake(3, code)
        for m in reversed(modifiers):
            self.fake(3, self.codes[names[m]])
        self.sync()

    def lock_group(self, group):
        """Switches the keyboard to layout 0 to 3."""
        xkb = self.extension("XKEYBOARD")
        self.call(xkb, 0, struct.pack("<HH", 1, 0))
        self.send(xkb, 5, struct.pack("<HBBBBBxH", 0x100, 0, 0, 1, group, 0, 0))
        self.sync()

    def cover(self):
        """Covers everything with one window, as a screen locker does."""
        w = self.new_id()
        self.send(1, 0, struct.pack("<IIhhHHHHIIII", w, self.root, 0, 0, self.width, self.height,
                                    0, 1, 0, 0x202, 0x777777, 1))
        self.send(8, 0, struct.pack("<I", w))
        self.sync()
        return w

    def destroy(self, w):
        self.send(4, 0, struct.pack("<I", w))
        self.sync()

    def grab(self):
        """Takes the keyboard and says if that worked."""
        status = self.call(31, 1, struct.pack("<IIBB", self.root, 0, 1, 1))[1]
        if status == 0:
            self.send(32, 0, struct.pack("<I", 0))
            self.sync()
        return status == 0
