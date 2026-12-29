"""A headless sway of our own, and a wall of noise on every monitor, over a bare socket.

SWAY names a command that runs another sway, such as a script that enters another system."""
import array, contextlib, mmap, os, random, select, shlex, socket, struct, subprocess, tempfile, time

def words(data, count=1, at=0):
    return struct.unpack_from(f"<{count}I", data, at)

def text(data, at=0):
    size, = words(data, 1, at)
    return data[at + 4:at + 3 + size].decode(), at + 4 + (size + 3 & ~3)

class Client:
    def __init__(self):
        self.socket = socket.socket(socket.AF_UNIX)
        self.socket.connect(os.path.join(os.environ["XDG_RUNTIME_DIR"], os.environ["WAYLAND_DISPLAY"]))
        self.next, self.buffer, self.handlers, self.offers = 2, b"", {}, []
        self.handlers[1] = self.on_display
        self.registry = self.new(self.on_offer)
        self.ask(1, 1, "u", self.registry)
        self.sync()

    def new(self, handler=None):
        self.next += 1
        self.handlers[self.next - 1] = handler or (lambda event, data: None)
        return self.next - 1

    def ask(self, target, request, kinds="", *values, file=None):
        body = b""
        for kind, value in zip(kinds, values):
            if kind == "u": body += struct.pack("<I", value)
            elif kind == "i": body += struct.pack("<i", value)
            elif kind == "f": body += struct.pack("<i", round(value * 256))
            else:
                raw = value.encode() + b"\0"
                body += struct.pack("<I", len(raw)) + raw + b"\0" * (-len(raw) % 4)
        extra = [] if file is None else [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [file]))]
        self.socket.sendmsg([struct.pack("<II", target, len(body) + 8 << 16 | request) + body], extra)

    def on_display(self, event, data):
        if event == 0: raise RuntimeError(text(data, 8)[0])

    def on_offer(self, event, data):
        if event == 0:
            interface, at = text(data, 4)
            self.offers.append((words(data)[0], interface, words(data, 1, at)[0]))

    def bind(self, interface, version, handler=None):
        for name, offered, highest in self.offers:
            if offered == interface: return self.bind_one(name, interface, min(version, highest), handler)

    def bind_one(self, name, interface, version, handler=None):
        object = self.new(handler)
        self.ask(self.registry, 0, "usuu", name, interface, version, object)
        return object

    def pump(self, wait):
        if not select.select([self.socket], [], [], wait)[0]: return
        data = self.socket.recv(65536)
        if not data: raise EOFError
        self.buffer += data
        while len(self.buffer) >= 8:
            target, word = words(self.buffer, 2)
            if len(self.buffer) < word >> 16: break
            body, self.buffer = self.buffer[8:word >> 16], self.buffer[word >> 16:]
            self.handlers.get(target, lambda event, data: None)(word & 0xffff, body)

    def until(self, done):
        end = time.time() + 10
        while not done():
            assert time.time() < end, "the compositor is silent"
            self.pump(0.1)

    def sync(self):
        answers = []
        self.ask(1, 0, "u", self.new(lambda event, data: answers.append(1)))
        self.until(lambda: answers)

class Monitor:
    def __init__(self, client, name):
        self.object = client.bind_one(name, "wl_output", 4, self.on_event)
        self.turn, self.name = 0, "?"
        self.place = self.size = self.units = None

    def on_event(self, event, data):
        if event == 0: self.turn, = words(data, 1, text(data, text(data, 20)[1])[1])
        if event == 1: self.size = words(data, 2, 4)
        if event == 4: self.name = text(data)[0]

    def on_place(self, event, data):
        if event == 0: self.place = struct.unpack("<2i", data)
        if event == 1: self.units = words(data, 2)

    def upright(self):
        return self.size[::-1] if self.turn % 2 else self.size

def noise(width, height, seed):
    """Rows that differ from each other, without see-through."""
    source = random.Random(seed)
    rows = []
    for _ in range(61):
        row = bytearray(source.randbytes(width * 4))
        row[3::4] = b"\xff" * width
        rows.append(bytes(row))
    return b"".join(rows[y * 7 % 61] for y in range(height))

def wall(pictures=None):
    """Covers every monitor pixel by pixel, with noise or with one of `pictures` each. Gives the client and [(monitor, bgrx bytes)]."""
    client = Client()
    compositor, memory = client.bind("wl_compositor", 4), client.bind("wl_shm", 1)
    layers, views = client.bind("zwlr_layer_shell_v1", 4), client.bind("wp_viewporter", 1)
    places = client.bind("zxdg_output_manager_v1", 3)
    monitors = [Monitor(client, name) for name, interface, _ in client.offers if interface == "wl_output"]
    for monitor in monitors:
        client.ask(places, 1, "uu", client.new(monitor.on_place), monitor.object)
    client.sync()
    found = []
    for index, monitor in enumerate(monitors):
        width, height = monitor.upright()
        pixels = pictures[index] if pictures else noise(width, height, index)
        file = os.memfd_create("wall")
        os.ftruncate(file, len(pixels))
        mmap.mmap(file, len(pixels))[:] = pixels
        pool, buffer = client.new(), client.new()
        client.ask(memory, 0, "ui", pool, len(pixels), file=file)
        client.ask(pool, 0, "uiiiiu", buffer, 0, width, height, width * 4, 1)
        surface, view, given = client.new(), client.new(), []
        client.ask(compositor, 0, "u", surface)
        client.ask(views, 1, "uu", view, surface)
        layer = client.new(lambda event, data: given.append(words(data, 3)) if event == 0 else None)
        client.ask(layers, 0, "uuuus", layer, surface, monitor.object, 1, "wall")
        client.ask(layer, 1, "u", 15)
        client.ask(layer, 2, "i", -1)
        client.ask(surface, 6)
        client.until(lambda: given)
        client.ask(layer, 6, "u", given[-1][0])
        # Logical sizes are rounded, so the last pixels may have no place.
        scale = round(width * 120 / monitor.units[0]) / 120
        client.ask(view, 1, "ffff", 0, 0, min(width, given[-1][1] * scale), min(height, given[-1][2] * scale))
        client.ask(view, 2, "ii", *given[-1][1:])
        client.ask(surface, 1, "uii", buffer, 0, 0)
        client.ask(surface, 9, "iiii", 0, 0, width, height)
        drawn = []
        client.ask(surface, 3, "u", client.new(lambda event, data: drawn.append(1)))
        client.ask(surface, 6)
        client.until(lambda: drawn)
        found.append((monitor, pixels))
    client.sync()
    return client, found

CURSORS = {"left_ptr": 0x0101FF, "default": 0x01FF01, "crosshair": 0xFF0101, "move": 0xFFFF01,
           "ew-resize": 0xFF01FF, "ns-resize": 0x01FFFF, "nwse-resize": 0xFF8001, "nesw-resize": 0x8001FF}

def draw_cursors(folder, seen):
    """A theme whose pointers are one pixel, see-through or each of its own colour."""
    os.makedirs(os.path.join(folder, "test", "cursors"))
    for name, colour in CURSORS.items():
        colour = 0xFF << 24 | colour if seen else 0
        data = b"Xcur" + struct.pack("<15I", 16, 0x10000, 1, 0xFFFD0002, 24, 28, 36, 0xFFFD0002, 24, 1, 1, 1, 0, 0, 50)
        with open(os.path.join(folder, "test", "cursors", name), "wb") as file:
            file.write(data + struct.pack("<I", colour))

@contextlib.contextmanager
def sway(lines, outputs=1, cursors=False):
    """Runs sway with these settings, as the session of this process."""
    base = os.environ.get("RUN_DIR")
    with tempfile.TemporaryDirectory(prefix="sway-", dir=base) as folder:
        settings = os.path.join(folder, "config")
        with open(settings, "w") as file: file.write("\n".join([*lines, "seat seat0 xcursor_theme test 24", "xwayland disable", ""]))
        draw_cursors(folder, cursors)
        given = {"XCURSOR_PATH": folder, "XCURSOR_THEME": "test", "XCURSOR_SIZE": "24",
                 "XDG_RUNTIME_DIR": folder, "WLR_BACKENDS": "headless", "WLR_LIBINPUT_NO_DEVICES": "1",
                 "WLR_RENDERER": "pixman", "WLR_HEADLESS_OUTPUTS": str(outputs)}
        command = shlex.split(os.environ.get("SWAY", "sway"))
        named = [f"{k}={v}" for k, v in given.items()] if "SWAY" in os.environ else []
        log = open(os.path.join(folder, "log"), "w")
        program = subprocess.Popen([*command, *named, *(["sway"] if named else []), "-c", settings], stdout=log,
                                   stderr=log, env={"PATH": os.environ["PATH"], "HOME": folder, **given})
        os.environ.update(XDG_RUNTIME_DIR=folder, WAYLAND_DISPLAY="wayland-1")
        os.environ.pop("DISPLAY", None)
        try:
            for _ in range(100):
                if os.path.exists(os.path.join(folder, "wayland-1")): break
                time.sleep(0.05)
            else: raise RuntimeError(open(os.path.join(folder, "log")).read()[-2000:])
            time.sleep(0.3)
            yield program
        finally:
            program.terminate()
            program.wait(10)
