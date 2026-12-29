"""The clipboard on Wayland against a headless sway, wl-clipboard and a raw client.
Usage: way_clip_test.py SHOT CRYPTO_PATH [ROUNDS]. SWAY as in wayland_rig.py.

The pictures come from here, sealed by Python, so sizes and contents are free. They only start
like a PNG."""
import array, ctypes, fcntl, os, random, select, signal, struct, subprocess, sys, tempfile, time
shot, crypto = sys.argv[1:3]
rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 20
sys.path[:0] = [crypto, os.path.dirname(os.path.abspath(__file__))]
import sealed
from wayland_rig import Client, sway, text, words
PNG = b"\x89PNG\r\n\x1a\n"
# Holders whose parent ended come to us, so that we can count and stop them.
assert ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) == 0

class Board(Client):
    """Watches the clipboard like a history does, and asks for it with pipes of its own."""
    def __init__(self):
        super().__init__()
        self.changes, self.types, self.current = [], {}, 0
        seat = self.bind("wl_seat", 1)
        manager = self.bind("ext_data_control_manager_v1", 1) or self.bind("zwlr_data_control_manager_v1", 1)
        device = self.new(self.on_device)
        self.ask(manager, 1, "uu", device, seat)
        self.sync()

    def on_device(self, event, data):
        number, = words(data)
        if event == 0:
            self.types[number] = []
            self.handlers[number] = lambda event, data: self.types[number].append(text(data)[0])
        if event == 1: self.current = number; self.changes.append(number)

    def request(self, end, kind="image/png"):
        self.ask(self.current, 0, "s", kind, file=end)

    def get(self, kind="image/png", waits=True, step=1 << 20, pause=0.0):
        self.sync()
        ours, theirs = os.pipe()
        if not waits: fcntl.fcntl(theirs, fcntl.F_SETFL, os.O_NONBLOCK)
        self.request(theirs, kind)
        os.close(theirs)
        with os.fdopen(ours, "rb", 0) as file:
            got = []
            while True:
                assert select.select([file], [], [], 15)[0], "the picture stopped"
                part = file.read(step)
                if not part: return b"".join(got)
                got.append(part)
                time.sleep(pause)

def picture(size): return (PNG + os.urandom(size))[:size]

def start(data):
    p, connection = sealed.holder(shot)
    assert sealed.offer(connection, data) == b"Y", ("the picture was refused", p.wait(3))
    connection.close()
    return p

def ends(p, wait=3.0):
    try: code = p.wait(wait)
    except subprocess.TimeoutExpired: return False
    assert code == 0, (code, p.stderr.read())
    return True

def paste(kind="image/png"):
    return subprocess.run(["wl-paste", "-n", "-t", kind], capture_output=True, timeout=20).stdout

def copy(words):
    subprocess.run(["wl-copy", words], timeout=5, check=True)

def test_sizes():
    for size in (8, 4095, 4096, 4097, 16383, 16384, 16385, 65536, 1_000_003, 25_000_000):
        data = picture(size)
        p = start(data)
        assert paste() == data and board.get() == data and board.get(waits=False) == data, size
        assert board.types[board.current] == ["image/png"], board.types
        copy("x")
        assert ends(p), "the holder stays after it lost the clipboard"
    print("sizes: 10, from 8 bytes to 25 MB, with wl-paste and with pipes that wait and do not")

def test_refused():
    before = picture(5000)
    keeper = start(before)
    key = os.urandom(32)
    data = picture(50_000)
    for change in ("page", "head", "size", "file"):
        p, connection = sealed.holder(shot)
        with sealed.seal(b"\0" + data[1:] if change == "head" else data, key) as f:
            if change == "page": f.seek(sealed.STORED + 99); f.write(b"!"); f.flush()
            size = len(data) + (sealed.PAGE if change == "size" else 0)
            end = os.pipe()
            files = [end[0] if change == "file" else f.fileno()]
            sealed.send(connection, sealed.head(1, size, key), files)
            for one in end: os.close(one)
            assert sealed.answer(connection) == b"N", change
            assert p.wait(3) == 1
        assert board.get() == before, change
    copy("x")
    assert ends(keeper)
    print("4 broken pictures refused, the old one stays")

def is_closed(end, wait=2.0):
    """The writer closed the pipe without sending anything."""
    return bool(select.select([end], [], [], wait)[0]) and os.read(end, 1) == b""

def test_readers():
    data = picture(3_000_000)
    p = start(data)
    assert board.get("text/plain") == b"" and board.get("image/bmp") == b""
    # Eight at once, all stopped, then a ninth, then the eight go on.
    pipes = [os.pipe() for _ in range(9)]
    board.sync()
    for i, (_, end) in enumerate(pipes):
        if i % 2: fcntl.fcntl(end, fcntl.F_SETFL, os.O_NONBLOCK)
        board.request(end)
        os.close(end)
        board.sync()
        time.sleep(0.05)
    assert is_closed(pipes[8][0]), "a ninth reader was not refused"
    got = {end: b"" for end, _ in pipes[:8]}
    while any(len(v) < len(data) for v in got.values()):
        ready = select.select(list(got), [], [], 5)[0]
        assert ready, "a reader got no more"
        for end in ready: got[end] += os.read(end, random.choice((1, 100, 5000, 70_000)))
    assert all(v == data for v in got.values()) and all(is_closed(end) for end in got)
    # Readers that go away in the middle, and one that stopped, harm nobody.
    stopped, end = os.pipe()
    board.request(end); os.close(end); board.sync()
    for i in range(20):
        ours, end = os.pipe()
        board.request(end); os.close(end); board.sync()
        os.read(ours, 1 + i * 997)
        os.close(ours)
        if i % 5 == 0: assert board.get(step=60_000) == data
    # One that made room for a little and then stopped: a large step would block for ever.
    halfway, end = os.pipe()
    board.request(end); os.close(end); board.sync()
    time.sleep(0.1)
    for _ in range(3): os.read(halfway, 4096); time.sleep(0.05)
    assert board.get() == data
    os.close(halfway)
    # A socket and a file are no pipes, but may be named.
    for flag in (0, os.O_NONBLOCK):
        with tempfile.TemporaryFile() as file:
            board.request(file.fileno()); board.sync()
            end = time.time() + 5
            while os.fstat(file.fileno()).st_size < len(data): assert time.time() < end; time.sleep(0.02)
            time.sleep(0.05)
            assert os.pread(file.fileno(), 1 << 30, 0) == data
    # The holder does not wait for ever, but as long as somebody reads now and then.
    copy("x")
    assert board.get("text/plain") == b"x" and p.poll() is None, "who reads already was cut off"
    begun = time.time()
    assert ends(p, 14), "waits for a reader that stopped"
    assert time.time() - begun > 7, "gave up too soon"
    os.close(stopped)
    print("readers: 8 at once, the 9th refused, 20 gone, 1 stopped, files instead of pipes")

def test_slow():
    data = picture(400_000)
    p = start(data)
    ours, end = os.pipe()
    board.sync(); board.request(end); os.close(end); board.sync()
    copy("x")
    got = b""
    for _ in range(3):
        time.sleep(5)
        got += os.read(ours, 100_000)
    while True:
        part = os.read(ours, 1 << 20)
        if not part: break
        got += part
    assert got == data and ends(p), "a slow reader was cut off after somebody else copied"
    print("a reader that pauses 5 s three times gets everything")

def rest(p):
    text = open(f"/proc/{p.pid}/smaps_rollup").read()
    return int(text.split("Private_Dirty:")[1].split()[0])

if __name__ == "__main__":
    with sway(["output * resolution 800x600 bg #203040 solid_color"]):
        board = Board()
        test_sizes()
        test_refused()
        test_readers()
        test_slow()
        p = start(picture(25_000_000))
        time.sleep(0.2)
        print("holder:", rest(p), "KiB of its own")
        copy("x")
        assert ends(p)
