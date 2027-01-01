"""The selector without a window system: python3 select_test.py SELECT_CHECK WORK SEEDS [SHOT]

Random sessions. Oracles: a full repaint, the other kind of picture, and with SHOT (needs DISPLAY)
the X11 program, which gets the same session through a real server."""
import concurrent.futures
import os
import random
import subprocess
import sys
import time

import numpy as np

PROGRAM, WORK, SEEDS = sys.argv[1], sys.argv[2], int(sys.argv[3])
SHOT = sys.argv[4] if len(sys.argv) > 4 else None
SPECIAL = {256: 0xFF1B, 257: 0xFF0D, 258: 0xFF51, 259: 0xFF53, 260: 0xFF52, 261: 0xFF54,
           262: 0xFF50, 263: 0xFF57, 264: 0xFFFF, 265: 0xFF08}
os.makedirs(WORK, exist_ok=True)


def session(rng, monitors, real):
    """Lines of one session that selects, draws and accepts."""
    m = monitors[rng.randrange(len(monitors))]
    left, top, right, bottom = m
    lines = []

    def place(margin=0):
        return rng.randrange(left - margin, right + margin), rng.randrange(top, bottom)

    def drag(*places):
        lines.append("m %d %d" % places[0])
        lines.append("p 1 %d %d" % places[0])
        lines.extend("m %d %d" % p for p in places[1:])
        lines.append("r 1 %d %d" % places[-1])
        lines.append("w 600")

    drag((left + 20, top + 20), (left + 40, top + 40), (right - 21, bottom - 91))
    for _ in range(rng.randrange(4, 14)):
        what = rng.randrange(10)
        inside = [(rng.randrange(left + 30, right - 30), rng.randrange(top + 30, bottom - 100))
                  for _ in range(rng.randrange(2, 7))]
        if what < 6:
            tool = ord(rng.choice("pdasrcmib"))
            lines.append(f"k {tool} 0")
            drag(*inside)
            if rng.random() < 0.7:
                lines.append(f"k {tool} 0")
        elif what == 6:
            lines.append(f"k 122 {rng.choice([2, 2, 3])}")
        elif what == 7 and not real:
            lines.append("m %d %d" % inside[0])
            lines.append("p %d %d %d" % (rng.choice([4, 5]), *inside[0]))
        elif what == 8 and rng.random() < 0.5:
            lines.append("k 109 2")
            drag(*inside)
            lines.append("k 109 2")
        elif what == 8:
            lines.append(f"k {rng.choice([258, 259, 260, 261])} {rng.choice([0, 1])}")
        elif not real:
            lines.append("k 116 0")
            lines.append("p 1 %d %d" % inside[0])
            lines.append("r 1 %d %d" % inside[0])
            lines.extend(f"k {rng.choice([*range(65, 91), *range(97, 123), 32, 257, 258, 265])} 0"
                         for _ in range(rng.randrange(1, 12)))
            for _ in range(rng.choice([0, 0, 2, 5])):
                count = rng.randrange(0, 9)
                lines.append(f"i {count} {rng.randint(0, count)}")
                if rng.random() < 0.2:
                    lines.append(f"k {rng.choice([257, 258, 260, 265, 97])} 0")
            lines.append("k 256 0")
        lines.append("w 600")
        if rng.random() < 0.5 and not real:
            lines.append("c")
            lines.append("m %d %d" % place(30))
    if not real:
        lines.append("w 4000")
        lines.append("c")
    return lines + ["k 257 0"]


def play(name, lines, monitors, picture, scales=()):
    """Plays a session over both kinds of picture. Gives the decision and the kept pixels."""
    height, width = picture.shape[:2]
    base = f"{WORK}/{name}"
    with open(f"{base}.session", "w") as f:
        first = ["n %d %d %d %d" % m for m in monitors]
        first += ["s %d %d" % s for s in enumerate(scales)]
        f.write("\n".join(first + lines) + "\n")
    padded = np.full((height, width * 4 + 192), 0x55, np.uint8)
    bgrx = padded[:, :width * 4].reshape(height, width, 4)
    bgrx[:, :, :3] = picture[:, :, ::-1]
    answers = []
    for kind, pixels in (("packed", picture), ("shown", padded)):
        pixels.tofile(f"{base}.{kind}")
        run = subprocess.run([PROGRAM, f"{base}.session", f"{base}.{kind}", kind, str(width),
                              str(height), f"{base}.out", WORK], capture_output=True, text=True,
                             timeout=50, check=False)
        os.remove(f"{base}.{kind}")
        assert run.returncode == 0, (name, kind, run.returncode, run.stderr[-400:])
        kept = open(f"{base}.out", "rb").read() if os.path.exists(f"{base}.out") else b""
        answers.append((run.stderr.strip(), kept))
        if kept:
            os.remove(f"{base}.out")
    assert answers[0] == answers[1], (name, answers[0][0], answers[1][0])
    return answers[0]


def alone(seed):
    rng = random.Random(seed)
    two = seed % 2 == 0
    monitors = [(0, 0, 640, 480), (640, 60, 1240, 560)] if two else [(0, 0, 900, 560)]
    size = (560, 1240 if two else 900, 3)
    small = np.random.default_rng(seed).integers(0, 256, (70, 160, 3), np.uint8)
    picture = np.repeat(np.repeat(small, 8, 0), 8, 1)[:size[0], :size[1]].copy()
    return play(f"s{seed}", session(rng, monitors, False), monitors, picture)[0].split()[0]


def bare():
    """A large selection without a drawing takes memory for its border and buttons, not for a copy."""
    picture = np.random.default_rng(1).integers(0, 256, (900, 1400, 3), np.uint8)
    lines = ["m 100 100", "p 1 100 100", "m 200 200", "m 1300 700", "r 1 1300 700", "w 4000", "c", "k 257 0"]
    said = play("bare", lines, [(0, 0, 1400, 900)], picture)[0].split()
    assert said[0] == "accept" and said[1] == "1201x601+100+100", said
    assert int(said[-1].removeprefix("kept=")) < 1201 * 601 // 8, said


def panels():
    """The keys and the button for the system's panels, only where there are any."""
    picture = np.random.default_rng(1).integers(0, 256, (700, 1000, 3), np.uint8)
    select = ["m 100 100", "p 1 100 100", "m 200 200", "m 800 400", "r 1 800 400", "w 4000"]

    def end(*lines, own=True, named=()):
        return play("panels", [*named, *(["o"] if own else []), *select, *lines, "k 257 0"], [(0, 0, 1000, 700)], picture)[0].split()[0]

    # Shift is 1 and control is 2.
    assert end("k 115 3") == "save-as" and end("k 115 2") == "save" and end("k 111 2") == "open-with"
    assert end("k 111 0") == end("k 115 1") == "open" and end("k 99 2") == "copy"
    typing = ["k 116 0", "p 1 300 300", "r 1 300 300", "k 97 0"]
    assert end(*typing, "k 115 3") == "save-as" and end(*typing, "k 115 2") == "save"
    # With -p and the like the choice is made already.
    assert end("k 115 3", own=False) == end("k 111 2", own=False) == end(own=False) == "accept"
    # Other keys: 14 is copy, 15 save, 17 pin, 20 save as, 25 everything. 4 is alt and 8 super.
    def keyed(*lines):
        named = [v for v in lines if v[0] == "b"]
        return end(*[v for v in lines if v[0] != "b"], named=named)
    assert keyed("b 14 120 0", "k 120 0") == "copy" and keyed("b 14 120 0", "k 99 2") == "open"
    assert keyed("b 14 0 0", "k 99 2") == "open" and keyed("b 17 99 2", "k 99 2") == "pin"
    assert keyed("b 17 49 6", "k 49 6") == "pin" and keyed("b 17 49 6", "k 49 2") == "open"
    assert keyed("b 17 43 2", "k 43 3") == "pin", "shift only helps to type the plus"
    assert end("k 67 1", "k 99 3") == "open" and keyed("b 20 120 8", "k 120 8") == "save-as"
    # While typing, only keys that type nothing count.
    assert keyed("b 15 120 0", *typing, "k 120 0") == "open"
    assert keyed("b 15 120 4", *typing, "k 120 4") == "save" == keyed("b 15 120 0", *typing, "k 256 0", "k 120 0")
    assert end("k 97 2").startswith("open")
    # Some place on the bar is the button.
    places = [(x, 425) for x in range(110, 800, 41)] + [(825, y) for y in range(190, 330, 30)]
    found = {end(f"m {x} {y}", f"p 1 {x} {y}", f"r 1 {x} {y}") for x, y in places}
    assert {"open-with", "save", "pin", "copy", "cancel"} <= found, found


def composed():
    """Text that an input method composes: shown with a line, kept without, replaced as a whole."""
    picture = np.random.default_rng(1).integers(0, 256, (400, 600, 3), np.uint8)
    start = ["m 20 20", "p 1 20 20", "m 40 40", "m 560 300", "r 1 560 300", "w 600", "k 116 0", "p 1 200 70",
             "r 1 200 70", "k 97 0", "k 98 0", "k 258 0"]

    def end(*lines, keep=False):
        lines = [*start, *lines, "w 600", "c", *(["k 256 0", "k 257 0"] if keep else [])]
        said, kept = play("composed", lines, [(0, 0, 600, 400)], picture, [200])
        return kept if keep else said.split()[2]

    plain = end("i 3 0", "k 259 0", "k 258 0")
    assert end("i 3 0") != plain, "a line shows what is still composed"
    assert end("i 3 2") not in (plain, end("i 3 0")), "a thicker one shows the clause"
    assert end("i 5 2", "c", "i 1 1", "c", "i 3 0", "k 259 0", "k 258 0") == plain, "nothing is left of older ones"
    assert end("i 5 0", "i 0 0") == end(), "nothing composed is nothing"
    kept = end("i 3 0", "k 259 0", keep=True)
    assert kept and kept == end("i 6 3", "i 3 3", keep=True), "the picture never has the lines"
    assert kept != end(keep=True)
    click = ["p 1 203 105", "r 1 203 105"]
    assert end("i 3 0", *click) == end("i 3 0", "k 259 0", *click), "a click ends composing"
    del start[-3:]
    assert end("i 3 0", keep=True) != end(keep=True), "a text without a single key press stays"


def beside(seed):
    """A monitor next to one of another scale gives what it gives alone."""
    rng = random.Random(seed)
    width, height, scale = rng.randrange(700, 1200), rng.randrange(500, 800), rng.choice([150, 200])
    other = rng.randrange(320, 700)
    left = (other + 63) // 64 * 64
    small = np.random.default_rng(seed).integers(0, 256, (150, 260, 3), np.uint8)
    large = np.repeat(np.repeat(small, 8, 0), 8, 1)[:max(height, 600), :left + width].copy()
    lines = session(rng, [(0, 0, width, height)], False)
    alone_ = play(f"a{seed}", lines, [(0, 0, width, height)], large[:height, left:].copy(), [scale])

    def moved(line):
        what, *n = line.split()
        at = {"m": 0, "p": 1, "r": 1}.get(what)
        if at is not None:
            n[at] = str(int(n[at]) + left)
        return " ".join([what, *n])

    next_ = play(f"b{seed}", [*map(moved, lines)], [(0, 0, other, 600),
                 (left, 0, left + width, height)], large, [rng.choice([100, 300]), scale])
    said = [[w for i, w in enumerate(a[0].split()) if i != 2 and not w.startswith("parts")]
            for a in (alone_, next_)]
    assert said[0] == said[1], (seed, said)
    one, two = (np.frombuffer(a[1], np.uint8).astype(int) for a in (alone_, next_))
    # Curves at another place round another way now and then: one pixel in 200 sessions so far.
    assert abs(one - two).max(initial=0) <= 1 and (one != two).sum() < 10, (seed, "another picture")


def on_server(x, seed):
    """The same session through a real server gives the same picture."""
    from PIL import Image
    grab = np.frombuffer(x.picture(), np.uint8).reshape(x.height, x.width, 4)[:, :, 2::-1].copy()
    monitors = [(0, 0, x.width, x.height)]
    lines = session(random.Random(seed), monitors, True)
    said, kept = play(f"x{seed}", lines, monitors, grab)
    path = f"{WORK}/x{seed}.png"
    program = subprocess.Popen([SHOT, "gui", "-p", path, "-g"], stdout=subprocess.PIPE)
    end = time.time() + 8
    while x.grab():
        assert time.time() < end, "the selector never took the input"
        time.sleep(0.05)
    time.sleep(0.3)
    for line in lines:
        what, *n = line.split()
        n = [int(v) for v in n]
        if what == "m":
            x.move(*n)
        elif what == "p":
            x.press(n[0])
        elif what == "r":
            x.release(n[0])
        elif what == "k":
            x.key(SPECIAL.get(n[0], n[0]), *(["shift"] if n[1] & 1 else []),
                  *(["control"] if n[1] & 2 else []))
        elif what == "w":
            x.sync()
            time.sleep(n[0] / 1000)
    out = program.communicate(timeout=20)[0].decode().split()
    assert program.returncode == 0, program.returncode
    assert said.split()[1] == out[0], (said, out)
    with Image.open(path) as image:
        got = np.asarray(image.convert("RGBA"))
    want = np.frombuffer(kept, np.uint8).reshape(got.shape)
    different = int((got != want).any(2).sum())
    assert different == 0, (seed, different, "pixels differ from the X11 program")


if SHOT:
    sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
    from xclient import Client
    client = Client()
    for number in range(1, SEEDS + 1):
        on_server(client, number)
    print("ok", SEEDS, "sessions like on X11")
else:
    bare()
    composed()
    panels()
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        ends = list(pool.map(alone, range(1, SEEDS + 1)))
        list(pool.map(beside, range(1, SEEDS + 1)))
    print("ok", SEEDS, "sessions,", {e: ends.count(e) for e in sorted(set(ends))})
