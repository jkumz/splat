"""Typing texts in the selector. Usage: writing_test.py SHOT REPLAY TYPE_CHECK WORK PIL_PATH
[SEED ROUNDS]. Needs DISPLAY.
Check names in ONLY and the paths of xclip and xsel in XCLIP and XSEL choose what is run.

The expected picture is what `replay` paints for the text that a plain string model holds, in the
stored form that `type_check` makes, which text_test.py compares with HarfBuzz."""
import math, os, random, struct, subprocess, sys, time
shot, replay, check, work, pil = sys.argv[1:6]
seed = int(sys.argv[6]) if len(sys.argv) > 6 else 1
rounds = int(sys.argv[7]) if len(sys.argv) > 7 else 4
sys.path[:0] = [pil, os.path.dirname(os.path.abspath(__file__))]
import numpy as np
from PIL import Image
from xclient import Client
os.makedirs(work, exist_ok=True)
x = Client()
W, H = x.width, x.height
ESCAPE, ENTER, LEFT, UP, RIGHT, DOWN = 0xFF1B, 0xFF0D, 0xFF51, 0xFF52, 0xFF53, 0xFF54
HOME, END, DELETE, BACKSPACE = 0xFF50, 0xFF57, 0xFFFF, 0xFF08
RED = "255 0 0 255"

def screen():
    return np.frombuffer(x.picture(), np.uint8).reshape(H, W, 4)[:, :, 2::-1].copy()

desktop = screen()

def wait_for(done, what, limit=8.0):
    end = time.time() + limit
    while not done():
        assert time.time() < end, what
        time.sleep(0.03)

def start(out, **more):
    if os.path.exists(out):
        os.remove(out)
    p = subprocess.Popen([shot, "gui", "-p", out], stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, env={**os.environ, **more})
    wait_for(lambda: not x.grab(), "the selector never took the input")
    x.sync()
    return p

def finish(p, out, escape=True):
    """Ends typing or takes away what is selected, selects everything and saves."""
    if escape:
        x.key(ESCAPE)
    x.key("a", "control")
    x.key(ENTER)
    _, err = p.communicate(timeout=10)
    assert p.returncode == 0, (p.returncode, err)
    return np.asarray(Image.open(out).convert("RGB"))

def layout(names, *more):
    subprocess.run(["setxkbmap", names, *more], check=True)
    time.sleep(0.2)

def codes(level, group=0):
    """The key code for each symbol of a level of a layout."""
    count = x.last_key - x.first_key + 1
    r = x.call(101, 0, struct.pack("<BBxx", x.first_key, count))
    found = {}
    for i in range(count):
        at = 2 * group + level
        if at < r[1]:
            symbol, = struct.unpack_from("<I", r, 32 + (i * r[1] + at) * 4)
            found.setdefault(symbol, x.first_key + i)
    return found

def write(text, group=0):
    """Presses the keys for a text."""
    plain, shifted = codes(0, group), codes(1, group)
    for c in text:
        symbol = c if isinstance(c, int) else ENTER if c == "\n" else \
            ord(c) + 0xDA1 - 0xE01 if "\u0e01" <= c <= "\u0e5b" else ord(c)
        held = symbol not in plain
        code = (shifted if held else plain)[symbol]
        if held:
            x.fake(2, x.codes[0xFFE1])
        x.fake(2, code)
        x.fake(3, code)
        if held:
            x.fake(3, x.codes[0xFFE1])
    x.sync()

def stored(text, at, size=8, colour=RED, style=0):
    subprocess.run([check, "set", "", text, f"{work}/record", str(style)], check=True,
                   stdout=open(f"{work}/said", "w"), stderr=subprocess.DEVNULL)
    box = open(f"{work}/said").readline().split()[1:5]
    data = open(f"{work}/record", "rb").read().hex()
    return f"text {size} {colour} {at[0]} {at[1]} {' '.join(box)} {data}"

def wanted(*script):
    np.dstack([desktop, np.full((H, W), 255, np.uint8)]).tofile(f"{work}/desktop.rgba")
    open(f"{work}/script", "w").write("\n".join(script) + "\n")
    subprocess.run([replay, f"{work}/script", f"{work}/desktop.rgba", str(W), str(H),
                    f"{work}/want.rgba", work, "256", "64"], check=True, stderr=subprocess.PIPE)
    return np.fromfile(f"{work}/want.rgba", np.uint8).reshape(H, W, 4)[:, :, :3]

def equal(got, want, what):
    if not np.array_equal(got, want):
        Image.fromarray(got).save(f"{work}/got.png")
        Image.fromarray(want).save(f"{work}/wanted.png")
        ys, xs = np.nonzero((got != want).any(2))
        raise AssertionError(f"{what}: {len(xs)} pixels differ, {xs.min()},{ys.min()} to "
                             f"{xs.max()},{ys.max()}")

def click(at, button=1):
    x.move(*at)
    x.click(button)
    x.sync()

def double(at):
    # Long enough after the last press that it is not part of it.
    time.sleep(0.5)
    click(at)
    click(at)

out = f"{work}/out.png"
AT = (150, 120)

def check_plain():
    p = start(out)
    x.key("t")
    click(AT)
    write("Hello, World!\nsecond line")
    time.sleep(0.4)
    shown = screen()
    equal(finish(p, out), wanted(stored("Hello, World!\nsecond line", AT)), "plain text")
    # The caret stands after the last letter, in the colour of the text.
    red = (shown == (255, 0, 0)).all(2)
    columns = [c for c in range(W - 1) if red[:, c:c + 2].all(1).sum() >= 20]
    assert columns and AT[0] < columns[-1] < AT[0] + 400, columns
    print("ok typing")

def check_editing():
    """Random keys against a string."""
    rng = random.Random(seed)
    for n in range(rounds):
        text, caret = [], 0
        p = start(out)
        x.key("t")
        click(AT)
        for _ in range(rng.randrange(20, 90)):
            what = rng.randrange(14)
            if what < 7:
                c = rng.choice("abc fiWAV.,\n%xyz")
                write(c)
                text.insert(caret, c)
                caret += 1
            elif what == 7 and caret > 0:
                x.key(BACKSPACE)
                caret -= 1
                del text[caret]
            elif what == 8:
                x.key(DELETE)
                del text[caret:caret + 1]
            elif what == 9:
                x.key(LEFT)
                caret = max(caret - 1, 0)
            elif what == 10:
                x.key(RIGHT)
                caret = min(caret + 1, len(text))
            elif what == 11:
                x.key(HOME)
                while caret > 0 and text[caret - 1] != "\n":
                    caret -= 1
            elif what == 12:
                x.key(END)
                while caret < len(text) and text[caret] != "\n":
                    caret += 1
            if rng.random() < 0.2:
                time.sleep(0.03)
        got = finish(p, out)
        text = "".join(text)
        equal(got, wanted(stored(text, AT)) if text else desktop, f"seed {seed} {text!r}")
    print("ok editing, seed", seed, "rounds", rounds)

def check_lines():
    """Up, down and clicking put the caret where it is seen."""
    p = start(out)
    x.key("t")
    click(AT)
    write("iiii\nWWWWWW\nii")
    x.key(UP)          # To the narrow place of the wide line, which is inside the first W.
    x.key(HOME)
    x.key(RIGHT)
    x.key(RIGHT)
    x.key(DOWN)        # Farther right than the last line is long: its end.
    write("1")
    x.key(UP)
    click((AT[0] + 1, AT[1] + 5))
    write("2")
    text = "2iiii\nWWWWWW\nii1"
    equal(finish(p, out), wanted(stored(text, AT)), "moving between lines")
    print("ok lines and clicks")

def check_again():
    """Changing, moving, recolouring and deleting texts that are there already."""
    p = start(out)
    x.key("t")
    click(AT)
    write("first")
    x.key(ESCAPE)
    click((AT[0], AT[1] + 200))
    write("second")
    click((700, 700))   # Outside: ends typing and starts nothing.
    x.key("t")          # Puts the tool away.
    inside = (AT[0] + 8, AT[1] + 12)
    double(inside)
    write("!")
    x.click(4)
    x.click(4)
    x.key(ESCAPE)
    # The tool keeps its own size and colour, so the next text looks like the others.
    x.key("t")
    click((AT[0] + 300, AT[1]))
    write("third")
    x.key("t", "control")   # Means nothing.
    x.key(ESCAPE)
    x.key("t")
    second = (AT[0] + 8, AT[1] + 212)
    time.sleep(0.5)
    x.drag(second, (second[0] + 30, second[1] + 20), (second[0] + 60, second[1] + 41))
    got = finish(p, out)
    texts = [stored("first!", AT, 10), stored("second", (AT[0] + 60, AT[1] + 241)),
             stored("third", (AT[0] + 300, AT[1]))]
    equal(got, wanted(*texts), "changed texts")
    print("ok changing a text")

def check_styles():
    """Each key changes one thing, before typing, while typing and in a text that is there."""
    p = start(out)
    x.key("t")
    x.key("b", "control")          # Before the first letter: for this and the next texts.
    click(AT)
    write("one\nlonger")
    x.key("i", "control")
    x.key("r", "control", "shift")
    x.key("x", "control", "shift")
    x.key("x", "control", "shift")
    x.key(ESCAPE)
    click((AT[0], AT[1] + 200))
    x.key("u", "control")
    write("second")
    x.key("i", "control")
    x.key(ESCAPE)
    x.key("t")
    first = (AT[0] + 60, AT[1] + 40)
    double(first)
    write("!")
    x.key(BACKSPACE)
    x.key("e", "control", "shift")
    x.key("b", "control")
    x.key(ESCAPE)
    x.key("t")
    click((AT[0] + 300, AT[1] + 200))
    write("third")                  # As the second left the tool.
    got = finish(p, out)
    texts = [stored("one\nlonger", AT, style=8 | 1),
             stored("second", (AT[0], AT[1] + 200), style=4 | 2 | 16),
             stored("third", (AT[0] + 300, AT[1] + 200), style=4 | 2 | 16)]
    equal(got, wanted(*texts), "styles")
    # Undo takes a change of style back like any other change.
    p = start(out)
    x.key("t")
    click(AT)
    write("word")
    x.key(ESCAPE)
    x.key("t")
    double((AT[0] + 8, AT[1] + 12))
    x.key("x", "control", "shift")
    x.key(ESCAPE)
    time.sleep(0.2)
    changed = screen()
    x.key("z", "control")
    got = finish(p, out, escape=False)
    equal(got, wanted(stored("word", AT)), "undoing a style")
    assert not np.array_equal(changed[AT[1]:AT[1] + 40, AT[0]:AT[0] + 90],
                              got[AT[1]:AT[1] + 40, AT[0]:AT[0] + 90])
    print("ok styles")

def check_nothing():
    """Empty texts leave nothing, also in the history."""
    p = start(out)
    x.key("t")
    click(AT)
    write("keep")
    x.key(ESCAPE)
    click((500, 500))
    write("ab")
    x.key(BACKSPACE)
    x.key(BACKSPACE)
    x.key(ESCAPE)
    x.key("t")
    double((AT[0] + 8, AT[1] + 12))
    x.key(LEFT)
    x.key(ESCAPE)            # Not changed, so no step.
    x.key("z", "control")    # Takes back "keep".
    x.key("z", "control", "shift")
    double((AT[0] + 8, AT[1] + 12))
    for _ in range(4):
        x.key(BACKSPACE)
    x.key(ESCAPE)            # Empty, so it is deleted.
    x.key("t")
    click((300, 500))
    write("x")
    x.key(ESCAPE)
    x.key("z", "control")    # Takes back "x".
    x.key("t")
    x.key("z", "control")    # Takes back the deletion.
    equal(finish(p, out, False), wanted(stored("keep", AT)), "empty texts")
    p = start(out)
    x.key("t")
    click(AT)
    write("gone")
    x.key(ESCAPE)
    x.key("t")
    double((AT[0] + 8, AT[1] + 12))
    x.key(LEFT)
    x.key(ESCAPE)            # Opened but not changed, so no step.
    x.key("z", "control")
    equal(finish(p, out, False), desktop, "opened without a change")
    print("ok empty texts and undo")

def pick_green():
    """Colour 4 of 10 on the wheel, against the clock from the top."""
    x.move(640, 400)
    x.click(3)
    x.sync()
    turn = 4 * 2 * math.pi / 10
    click((640 - round(60 * math.sin(turn)), 400 - round(60 * math.cos(turn))))

def check_colour():
    """The wheel of colours works while typing, and Ctrl+S keeps what was typed."""
    p = subprocess.Popen([shot, "gui"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         env={**os.environ, "HOME": work})
    wait_for(lambda: not x.grab(), "the selector never took the input")
    x.key("a", "control")
    x.key("t")
    click(AT)
    write("green")
    pick_green()
    write("s")
    x.key("s", "control")
    said, err = p.communicate(timeout=10)
    assert p.returncode == 0, err
    got = np.asarray(Image.open(said.decode().strip()).convert("RGB"))
    equal(got, wanted(stored("greens", AT, 8, "0 255 0 255")), "coloured text")
    # The colour of a text that is changed is not the colour for the next one.
    p = start(out)
    x.key("t")
    click(AT)
    write("red")
    x.key(ESCAPE)
    x.key("t")
    pick_green()
    double((AT[0] + 8, AT[1] + 12))
    write("!")
    x.key(ESCAPE)
    x.key("t")
    click((400, 300))
    write("green")
    equal(finish(p, out), wanted(stored("red!", AT), stored("green", (400, 300), 8, "0 255 0 255")),
          "two colours")
    print("ok colour and saving while typing")

def check_keyboards():
    layout("us,th")
    x.lock_group(1)
    p = start(out)
    thai = "\u0e01\u0e33\u0e25\u0e31\u0e07\u0e17\u0e35\u0e48"
    x.key("t")
    click(AT)
    write(thai, 1)
    x.key(BACKSPACE)      # Only the tone mark.
    write("\u0e49", 1)
    got = finish(p, out)
    x.lock_group(0)
    equal(got, wanted(stored(thai[:-1] + "\u0e49", AT)), "Thai")
    layout("us", "-variant", "intl")
    p = start(out)
    x.key("t")
    click(AT)
    acute, grave = 0xFE51, 0xFE50
    write([*"caf", acute, "e", acute, " ", grave, grave, acute, grave, "a"])
    got = finish(p, out)
    layout("us", "-variant", "")
    equal(got, wanted(stored("cafe\u0301'`'a\u0300", AT)), "accents")
    print("ok Thai and accents")

def check_without():
    """Without HarfBuzz the rest works."""
    p = start(out, SPLAT_HARFBUZZ="/nowhere")
    x.key("t")
    click(AT)
    write("d")            # So this is the key of the line tool.
    x.drag((200, 200), (210, 210), (300, 260))
    equal(finish(p, out), wanted(f"add line 3 {RED} 200 200 300 260"), "no HarfBuzz")
    print("ok without HarfBuzz")

def pasted(mode, data, before="a", after="z", waits=0.5, end="z",
           times=1):
    """Types, pastes, types again. Gives what the picture shows."""
    with open(f"{work}/clip", "wb") as f:
        f.write(data)
    if mode in ("xclip", "xsel"):
        words = [os.environ[mode.upper()], *(["-selection", "clipboard"] if mode == "xclip" else
                                             ["-n", "-b", "-i"])]
        owner = subprocess.Popen([*words] + (["-quiet"] if mode == "xclip" else []),
                                 stdin=open(f"{work}/clip"), stderr=subprocess.DEVNULL)
        time.sleep(0.3)
    else:
        here = os.path.dirname(os.path.abspath(__file__))
        owner = subprocess.Popen([sys.executable, f"{here}/paste_owner.py", mode, f"{work}/clip"],
                                 stdout=subprocess.PIPE, text=True)
        assert owner.stdout.readline() == "ready\n"
    try:
        p = start(out)
        x.key("t")
        click(AT)
        write(before + end)
        for _ in end:
            x.key(LEFT)
        for _ in range(times):
            x.key("v", "control")
            time.sleep(waits)
        write(after)
        time.sleep(0.1)
        return finish(p, out)
    finally:
        owner.kill()
        owner.wait()

def check_paste():
    text = "Grüße, 1 < 2\n\u0e01\u0e33 €\nend"
    for mode in ("xclip", "xsel", "qt", "pieces"):
        equal(pasted(mode, text.encode()), wanted(stored("a" + text + "zz", AT)), mode)
    equal(pasted("latin", b"caf\xe9 \xa3"), wanted(stored("acafé £zz", AT)), "Latin-1")
    equal(pasted("xclip", b"ha", times=3), wanted(stored("ahahahazz", AT)), "three times")
    for mode in ("refuse", "silent"):
        equal(pasted(mode, b"no"), wanted(stored("azz", AT)), mode)
    equal(pasted("xclip", b""), wanted(stored("azz", AT)), "nothing")
    # Line ends of all kinds, tabs, signs without a picture, and bytes that are no text.
    odd = b"1\r\n2\r3\n\n4\x005\x1b[6\t7\xe2\x80\xa88\xc2\x859\xff!\xe2\x82"
    clean = "1\n2\n3\n\n45[6    7\n89\ufffd!\ufffd"
    equal(pasted("pieces", odd), wanted(stored("a" + clean + "\ufffdzz", AT)), "odd text")
    print("ok pasting from xclip, xsel, Qt and raw owners")

def check_paste_long():
    """A text holds 4,096 bytes. What is too much is left out, and nothing hangs."""
    line = "0123456789 abcdef\n"
    fits = (line * 300)[:4096 - 2]
    data = (line * 60_000).encode()
    for mode in ("xclip", "pieces", "endless"):
        got = pasted(mode, data if mode == "xclip" else data[:9000], waits=1.0)
        equal(got, wanted(stored("a" + fits + "z", AT)), "long from " + mode)
    # A letter of three bytes that would go beyond the end.
    data = "x" * 4093 + "€€"
    equal(pasted("pieces", data.encode(), after=""), wanted(stored("a" + "x" * 4093 + "z", AT)),
          "cut before a letter")
    # Here the sign for a broken letter would fit, but nothing was broken.
    data = (("i" * 199 + "\n") * 21)[:4093]
    got = pasted("pieces", (data + "\U0001f600").encode(), "", "", end="")
    equal(got, wanted(stored(data, AT)),
          "cut in a letter")
    print("ok long pastes")

def check_settings():
    """Colour, sizes, folder and font from stock's settings file."""
    home = f"{work}/home"
    folder = f"{home}/My shots, all"
    os.makedirs(f"{home}/.config/flameshot", exist_ok=True)
    os.makedirs(folder, exist_ok=True)
    def use(text):
        with open(f"{home}/.config/flameshot/flameshot.ini", "w") as f:
            f.write(text)
    def draw(*more):
        env = {**os.environ, "HOME": home}
        env.pop("XDG_CONFIG_HOME", None)
        p = subprocess.Popen([shot, "gui", *more], stdout=subprocess.PIPE, env=env)
        wait_for(lambda: not x.grab(), "the selector never took the input")
        x.key("d")
        x.drag((200, 200), (210, 210), (300, 260))
        x.key("t")
        click(AT)
        write("word")
        x.key(ESCAPE)
        x.key("a", "control")
        if more:
            x.key(ENTER)
        else:
            x.key("s", "control")
        said = p.communicate(timeout=10)[0].decode().strip()
        return os.path.dirname(said), np.asarray(Image.open(said).convert("RGB"))
    blue = "18 52 171 255"
    use("[General]\ndrawColor=#1234ab\ndrawThickness=9\ndrawFontSize=12\n"
        f"savePath=\"{folder}\"\nuiColor=#740096\n\n[Shortcuts]\nTYPE_COPY=\n")
    where, got = draw()
    assert where == folder, where
    equal(got, wanted(f"add line 9 {blue} 200 200 300 260", stored("word", AT, 12, blue)), "ini")
    # The command line goes first, and nonsense is ignored.
    where, _ = draw("-p", home)
    assert where == home, where
    use("[General]\ndrawColor=#12\ndrawThickness=0\ndrawFontSize=big\nsavePath=/nowhere\n")
    where, got = draw()
    assert where == home, where
    equal(got, wanted(f"add line 3 {RED} 200 200 300 260", stored("word", AT)), "bad ini")
    use("[General]\ndrawThickness=4000\n")
    equal(draw()[1], wanted(f"add line 50 {RED} 200 200 300 260", stored("word", AT)), "wide")
    print("ok settings")

only = os.environ.get("ONLY")
if only:
    for name in only.split():
        globals()["check_" + name]()
    sys.exit()
if seed == 1:
    check_plain()
    check_lines()
    check_again()
    check_styles()
    check_nothing()
    check_colour()
    check_keyboards()
    check_without()
check_editing()
