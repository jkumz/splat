"""What xclient.Client does, on Wayland: screen contents, fake input, and who has the mouse.
The desktop is a wall of its own, so the pointer leaves it when something covers it."""
import mmap, os, subprocess, time
import numpy
from wayland_rig import wall, words

FORMATS = {0: "bgr", 1: "bgr", 0x34324258: "rgb", 0x34324241: "rgb"}
PLACES = {0xFF1B: 1, 0xFF0D: 28, 0xFF08: 14, 0xFF51: 105, 0xFF52: 103, 0xFF53: 106, 0xFF54: 108,
          0xFFFF: 111, 0xFFE3: 29, 0xFFE1: 42}
ROWS = {2: "1234567890", 16: "qwertyuiop", 30: "asdfghjkl", 44: "zxcvbnm"}

class Client:
    def __init__(self, pictures=None):
        self.wire, found = wall(pictures)
        self.monitors = sorted([one for one, _ in found], key=lambda one: (one.place, one.name))
        # Pixels of a row of monitors, as the program under test counts them.
        self.scales = [round(one.upright()[0] / one.units[0] * 120) / 120 for one in self.monitors]
        self.lefts, self.width, self.height = [], 0, 0
        for one in self.monitors:
            self.lefts.append(self.width)
            self.width += one.upright()[0]
            self.height = max(self.height, one.upright()[1])
        corners = [(one.place[0] + one.units[0], one.place[1] + one.units[1]) for one in self.monitors]
        self.corner = min(one.place[0] for one in self.monitors), min(one.place[1] for one in self.monitors)
        self.extent = max(x for x, _ in corners) - self.corner[0], max(y for _, y in corners) - self.corner[1]
        w = self.wire
        self.free = False
        self.with_pointer = 0
        self.at = (0, 0)
        self.group = 0
        seat = w.bind("wl_seat", 5)
        pointers, boards = w.bind("zwlr_virtual_pointer_manager_v1", 1), w.bind("zwp_virtual_keyboard_manager_v1", 1)
        self.pointer, self.board = w.new(), w.new()
        w.ask(pointers, 0, "uu", seat, self.pointer)
        w.ask(boards, 0, "uu", seat, self.board)
        self.layout("us")
        w.sync()
        self.real = w.new(self.on_pointer)
        w.ask(seat, 0, "u", self.real)
        self.screens, self.memory = w.bind("zwlr_screencopy_manager_v1", 3), w.bind("wl_shm", 1)
        self.codes = {ord(sign): first + i for first, row in ROWS.items() for i, sign in enumerate(row)} | PLACES
        self.move(5, 5)
        w.until(lambda: self.free)

    def on_pointer(self, event, data):
        if event < 2: self.free = event == 0
        # The wall shows no pointer.
        if event == 0: self.wire.ask(self.real, 0, "uuii", words(data)[0], 0, 0, 0)

    def layout(self, names):
        text = subprocess.run(["xkbcli", "compile-keymap", "--layout", names], capture_output=True, check=True).stdout + b"\0"
        file = os.memfd_create("layout")
        os.write(file, text)
        self.wire.ask(self.board, 0, "uu", 1, len(text), file=file)
        os.close(file)
        self.wire.sync()

    def sync(self): self.wire.sync()

    def grab(self):
        """Says if nothing covers the desktop."""
        self.sync()
        if not self.free:
            # Some versions of sway tell the wall only when the pointer moves.
            self.wire.ask(self.pointer, 0, "uii", 0, 0, 0)
            self.wire.ask(self.pointer, 4)
            self.sync()
        return self.free

    def picture(self):
        """The screen as rows of blue, green, red, unused."""
        whole = numpy.zeros((self.height, self.width, 4), numpy.uint8)
        for left, monitor in zip(self.lefts, self.monitors):
            one = self.picture_of(monitor)
            whole[:one.shape[0], left:left + one.shape[1], :3] = one
        return whole.tobytes()

    def picture_of(self, monitor):
        w, told, done = self.wire, [], []
        def on_frame(event, data):
            if event == 0: told.append(words(data, 4))
            if event == 1: told.append(words(data)[0])
            if event in (2, 3): done.append(event)
        frame = w.new(on_frame)
        w.ask(self.screens, 0, "uuu", frame, self.with_pointer, monitor.object)
        w.sync()
        format, width, height, stride = told[0]
        file, pool, buffer = os.memfd_create("copy"), w.new(), w.new()
        os.ftruncate(file, stride * height)
        w.ask(self.memory, 0, "uu", pool, stride * height, file=file)
        w.ask(pool, 0, "uuuuuu", buffer, 0, width, height, stride, format)
        w.ask(pool, 1)
        w.ask(frame, 0, "u", buffer)
        w.until(lambda: done)
        assert done == [2], "the test cannot see the screen"
        with mmap.mmap(file, stride * height) as map:
            a = numpy.frombuffer(map[:], numpy.uint8).reshape(height, stride // 4, 4)[:, :width, :3].copy()
        os.close(file)
        w.ask(buffer, 0)
        w.ask(frame, 1)
        if FORMATS[format] == "rgb": a = a[:, :, ::-1]
        if told[1] & 1: a = a[::-1]
        turn = monitor.turn
        if turn >= 4 and turn % 2 == 0: a = a[:, ::-1]
        if turn >= 4 and turn % 2: a = a[:, ::-1]
        return numpy.rot90(a, -(turn % 4))

    def move(self, x, y):
        """To the middle of a pixel. Beyond an edge the pointer stops, as on X11."""
        x, y = min(max(x, 0), self.width - 1), min(max(y, 0), self.height - 1)
        i = max(i for i, left in enumerate(self.lefts) if left <= x)
        one, scale = self.monitors[i], self.scales[i]
        y = min(y, one.upright()[1] - 1)
        across = (one.place[0] - self.corner[0] + (x - self.lefts[i] + 0.5) / scale) * 1000
        down = (one.place[1] - self.corner[1] + (y + 0.5) / scale) * 1000
        self.wire.ask(self.pointer, 1, "uuuuu", 0, int(across), int(down), self.extent[0] * 1000, self.extent[1] * 1000)
        self.wire.ask(self.pointer, 4)

    def press(self, button=1):
        if button in (4, 5):
            self.wire.ask(self.pointer, 5, "u", 0)
            self.wire.ask(self.pointer, 7, "uufi", 0, 0, 15 if button == 5 else -15, 1 if button == 5 else -1)
        else: self.wire.ask(self.pointer, 2, "uuu", 0, {1: 272, 2: 274, 3: 273}[button], 1)
        self.wire.ask(self.pointer, 4)

    def release(self, button=1):
        if button in (4, 5): return
        self.wire.ask(self.pointer, 2, "uuu", 0, {1: 272, 2: 274, 3: 273}[button], 0)
        self.wire.ask(self.pointer, 4)

    def click(self, button=1):
        self.press(button)
        self.release(button)

    def drag(self, *places, button=1):
        self.move(*places[0])
        self.press(button)
        for p in places[1:]: self.move(*p)
        self.release(button)
        self.sync()

    def hold(self, symbol, down):
        self.wire.ask(self.board, 1, "uuu", 0, self.codes[ord(symbol) if isinstance(symbol, str) else symbol], down)

    def set_state(self, modifiers):
        held = sum({"control": 4, "shift": 1}[m] for m in modifiers)
        self.wire.ask(self.board, 2, "uuuu", held, 0, 0, self.group)

    def key(self, symbol, *modifiers):
        self.set_state(modifiers)
        self.hold(symbol, 1)
        self.hold(symbol, 0)
        self.set_state(())
        self.sync()

    def lock_group(self, group):
        self.group = group
        self.set_state(())
        self.sync()
