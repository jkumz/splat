"""What the settings file means: python3 settings_test.py SETTINGS_CHECK"""
import datetime
import os
import pathlib
import random
import shutil
import subprocess
import sys
import tempfile

USUAL = {"folder": "", "font": "", "notices": "true", "tray": "true", "smooth": "true", "again": "false", "ask": "false", "colour": "none",
         "sizes": "0 " * 13, "hotkey": "",
         "pattern": "", "format": "png 75"}

with tempfile.TemporaryDirectory(prefix="a b") as base:
    home = pathlib.Path(base, "home ü")
    (home / "Pictures").mkdir(parents=True)
    kept = home / "kept here"
    kept.mkdir()
    stock = home / ".config/flameshot/flameshot.ini"
    file = home / ".config/splat/splat.ini"

    def run(*args, cwd=None, **env):
        return subprocess.run([sys.argv[1], *args], capture_output=True, text=True, check=True, cwd=cwd,
                              env={"HOME": str(home), **env}).stdout

    def means(text, **want):
        file.write_text(text)
        got = dict(line.split("=", 1) for line in run().splitlines())
        pictures = got.pop("pictures")
        assert got == {**USUAL, **want}, (text, got)
        assert pictures == (want.get("folder") or str(home / "Pictures")), pictures

    assert "tray=true" in run(), "no file at all"
    path = run("new").strip()
    assert path == str(file) and file.stat().st_mode & 0o777 == 0o600
    text = file.read_text()
    means(text)
    # Every line that is only commented out works once the sign is gone.
    options = [line[1:] for line in text.splitlines() if line.startswith(";") and "=" in line and line[1] != " "]
    assert len(options) == 16, options
    means("\n".join(line[1:] if line[1:] in options else line for line in text.splitlines()), tray="false",
          font="Helvetica Neue", pattern="%F_%H-%M", format="jpg 75", smooth="false", again="true", ask="true", colour="255 0 0", hotkey="Ctrl+Shift+X",
          sizes="3 3 3 3 0 3 0 8 0 0 3 0 3 ")
    file.write_text("mine")
    assert run("new").strip() == path and file.read_text() == "mine", "a file that exists stays as it is"
    means(f"[General]\nsavePath={kept}\n", folder=str(kept))
    means("[General]\nsavePath=/nowhere\ndrawColor=red\ndrawThickness=0\ndrawFontSize=x\n")
    means("[General]\nsavePath=relative\nTAKE_SCREENSHOT=F1\n")
    means("[Shortcuts]\nTAKE_SCREENSHOT=Meta+Shift+X\ndisabledTrayIcon=true\n", hotkey="Meta+Shift+X")
    means("[shortcuts]\nTAKE_SCREENSHOT=Meta+Shift+X\n")
    means("[General]\nsaveAsFileExtension=.JPEG\njpegQuality=101\n", format="jpg 75")
    means("[General]\nsaveAsFileExtension=webp\njpegQuality=100\n", format="webp 100")
    means("[General]\nsaveAsFileExtension=gif\n", format="png 75")
    means("[General]\njpegQuality=0\nfilenamePattern=a b %d\n", format="png 0", pattern="a b %d")
    # The keys inside the selector.
    def keys(text, system="linux"):
        file.write_text("[Shortcuts]\n" + text)
        said = [line.split("=", 1) for line in run("keys", system).splitlines()]
        return {name: value for name, value in said if name != "wrong"}, [v for n, v in said if n == "wrong"]
    usual, wrong = keys("")
    assert len(usual) == 44 and not wrong
    # The default keys of Flameshot 13.3, for what Splat has too.
    flameshot = dict(PENCIL="P", DRAWER="D", ARROW="A", SELECTION="S", RECTANGLE="R", CIRCLE="C", MARKER="M", TEXT="T",
                     CIRCLECOUNT="", PIXELATE="B", INVERT="I", MOVESELECTION="Ctrl+M", UNDO="Ctrl+Z", REDO="Ctrl+Shift+Z",
                     COPY="Ctrl+C", SAVE="Ctrl+S", EXIT="Ctrl+Q", PIN="", OPEN_APP="Ctrl+O", ACCEPT="Return",
                     CANCEL="Ctrl+Backspace", DELETE_CURRENT_TOOL="Del", TOGGLE_PANEL="Space", GRAB_COLOR="G",
                     SELECT_ALL="Ctrl+A", MOVE_LEFT="Left", RESIZE_DOWN="Shift+Down", COMMIT_CURRENT_TOOL="Ctrl+Return",
                     SIZEINCREASE="", SIZEDECREASE="")
    for name, key in flameshot.items():
        assert usual["TYPE_" + name].split("|")[0] == key, (name, usual)
    mac = keys("", "mac")[0]
    assert mac["TYPE_COPY"] == "Ctrl+C|Cmd+C" and mac["TYPE_STRIKEOUT"] == "Ctrl+Alt+X|Cmd+Option+X", mac
    assert keys("TYPE_COPY=ctrl+shift+c\nTYPE_PIN=Meta+F5")[0] == {**usual, "TYPE_COPY": "Ctrl+Shift+C|Ctrl+Shift+C",
                                                                  "TYPE_PIN": "Meta+F5|Super+F5"}
    assert keys("TYPE_COPY=\n") == ({**usual, "TYPE_COPY": "|"}, [])
    # As in stock, a key that the file names goes before a usual one, in either order of the actions.
    assert keys("TYPE_LINE=x\nTYPE_PIN=Ctrl+C\nTYPE_PENCIL=D\n") == (
        {**usual, "TYPE_COPY": "|", "TYPE_PIN": "Ctrl+C|Ctrl+C", "TYPE_PENCIL": "D|D", "TYPE_DRAWER": "|"}, [])
    got, wrong = keys("TYPE_PIN=F2\nTYPE_COPY=F2\nTYPE_SAVE=Hyper+S\nTYPE_UNDO=Esc\n")
    assert got["TYPE_COPY"] == "F2|F2" and got["TYPE_PIN"] == "|" and got["TYPE_SAVE"] == usual["TYPE_SAVE"], got
    assert len(wrong) == 3 and "TYPE_SAVE" in wrong[0] + wrong[1] and "TYPE_UNDO" in wrong[0] + wrong[1], wrong
    assert wrong[2] == "TYPE_COPY and TYPE_PIN have the same key. It counts for TYPE_COPY.", wrong
    for text, want in {"Ctrl++": "Ctrl++|Ctrl++|Cmd++", "+": "+|+|+", "Ctrl+,": "Ctrl+,|Ctrl+,|Cmd+,", "pgdown": "PgDown|PgDown|PgDown",
                       "Enter": "Return|Enter|Enter", "Delete": "Del|Delete|Delete", "f12": "F12|F12|F12", "7": "7|7|7",
                       "Shift+Alt+Meta+Ctrl+a": "Meta+Ctrl+Alt+Shift+A|Super+Ctrl+Alt+Shift+A|Control+Cmd+Option+Shift+A"}.items():
        assert run("stroke", text).strip() == want, (text, run("stroke", text))
    for text in ("", "Ctrl+", "+a", "Ctrl", "F0", "F36", "F1x", "é", "Ctrl+é", "Esc", "Ctrl+X, Ctrl+Y", " ", "a" * 70):
        assert run("stroke", text) == "", text
    file.write_text("[Shortcuts]\nTYPE_COPY=F3\nTYPE_SAVE=F4\n")
    stock.parent.mkdir()
    stock.write_text("[Shortcuts]\nTYPE_COPY=F6\nTYPE_UNDO=F7\n")
    both = dict(line.split("=", 1) for line in run("keys", "linux").splitlines())
    assert (both["TYPE_COPY"], both["TYPE_SAVE"], both["TYPE_UNDO"]) == ("F3|F3", "F4|F4", "F7|F7"), both
    stock.unlink(); stock.parent.rmdir()
    # A folder that this user may not even look into stays the user's choice, and is no file's name.
    if os.getuid() == 0:
        with tempfile.TemporaryDirectory() as open_base:
            os.chmod(open_base, 0o755)
            shut = pathlib.Path(open_base, "shut")
            shut.mkdir(mode=0o700)
            program = shutil.copy(sys.argv[1], open_base)
            pathlib.Path(open_base, "splat").mkdir()
            own = pathlib.Path(open_base, "splat/splat.ini")
            own.write_text(f"savePath={shut}\n")
            for path in (own, own.parent, program): os.chmod(path, 0o755)
            said = subprocess.run([program], capture_output=True, text=True, check=True, user=65534, group=65534,
                                  env={"HOME": open_base, "XDG_CONFIG_HOME": open_base}).stdout
            assert f"folder={shut}\n" in said and f"pictures={shut}\n" in said, said
    # Stock's file counts where my own says nothing or nonsense, and is never touched.
    stock.parent.mkdir()
    theirs = "[General]\ndisabledTrayIcon=true\ndrawColor=#00ff00\ndrawThickness=7\nfilenamePattern=%H\n"
    stock.write_text(theirs)
    sevens = "7 7 7 7 0 7 0 0 0 0 7 0 7 "
    means("", tray="false", colour="0 255 0", sizes=sevens, pattern="%H")
    means("[General]\ndisabledTrayIcon=false\ndrawColor=red\ndrawThickness=2\n", colour="0 255 0",
          sizes=sevens.replace("7", "2"), pattern="%H")
    file.unlink()
    assert "tray=false" in run()
    run("new")
    assert stock.read_text() == theirs
    stock.unlink()
    file.unlink()
    other = pathlib.Path(base, "x")
    (other / "flameshot").mkdir(parents=True)
    (other / "flameshot/flameshot.ini").write_text("disabledTrayIcon=true")
    assert "tray=false" in run(XDG_CONFIG_HOME=str(other)) and "tray=true" in run(XDG_CONFIG_HOME="x", cwd=base)
    # Changing one value. Qt itself reads the result, and nothing else in the file changes.
    from PyQt5.QtCore import QSettings
    rng = random.Random(7)
    pieces = ["a", "ü", "日本", " ", '"', "\\", ",", ";", "=", "%F", "@", "@@", "#", "[x]", "/", "1"]
    keys = [("General", "filenamePattern"), ("General", "jpegQuality"), ("Shortcuts", "TAKE_SCREENSHOT")]
    olds = ["", "; mine", "[General]\n;jpegQuality=1\n", "[Shortcuts]\nTAKE_SCREENSHOT=F1 ; old\n\n[General]\nfoo=1, 2",
            "\ufeff[General]\r\njpegQuality=3\r\njpegQuality=4\r\n[Other]\r\njpegQuality=5\r\n",
            "\ufeff[Shortcuts]\nTAKE_SCREENSHOT=F1\n",
            "jpegQuality=8\n[Shortcuts]\nx=\"a\\\\\"\n", text]
    looks = []
    def everything():
        # Qt remembers a file whose size and time are the same, so each look gets a name of its own.
        looks.append(pathlib.Path(base, f"look{len(looks)}"))
        looks[-1].write_bytes(file.read_bytes())
        s = QSettings(str(looks[-1]), QSettings.IniFormat)
        s.setIniCodec("UTF-8")
        return {key: s.value(key) for key in s.allKeys()}
    for n in range(200):
        file.write_text(rng.choice(olds), newline="")
        wanted = everything()
        comments = [line for line in file.read_text().splitlines() if line.startswith(";")]
        for part, key in rng.sample(keys, rng.randrange(1, 4)):
            value = "".join(rng.choices(pieces, k=rng.randrange(7)))
            run("set", part, key, value)
            wanted[key if part == "General" else f"{part}/{key}"] = value
        assert everything() == wanted, (n, file.read_text(), everything(), wanted)
        assert [line for line in file.read_text().splitlines() if line.startswith(";")] == comments
    assert file.stat().st_mode & 0o777 == 0o600 and [f.name for f in file.parent.iterdir()] == ["splat.ini"]
    # A link stays one.
    real = pathlib.Path(base, "real.ini")
    real.write_text("jpegQuality=8\n")
    file.unlink()
    file.symlink_to(real)
    run("set", "General", "jpegQuality", "9")
    assert file.is_symlink() and real.read_text() == "jpegQuality=9\n"
    file.unlink()
    print("ok changes, as Qt reads them")
    # Each size goes to its own tools and to no others.
    for key, places in {"Rectangle": [4], "Marker": [6], "CircleCounter": [8], "Pixelate": [9]}.items():
        means(f"draw{key}Size=5", sizes="".join("5 " if i in places else "0 " for i in range(13)))

def replaced(path, text="new"):
    done = subprocess.run([sys.argv[1], "replace", str(path), text], capture_output=True, text=True)
    return done.stdout.splitlines(), done.returncode


with tempfile.TemporaryDirectory(prefix="ü ") as base:
    base = pathlib.Path(base)
    for file, kind in {"a": "png", "a.jpg": "jpg", "a.b.tiff": "tiff", "a.gif": "png", ".jpg": "png", "a.": "png"}.items():
        for _ in range(2):  # New, and then over the last one.
            (other, *said), code = replaced(base / file)
            assert (said, code) == ([kind, str(base / file)], 0), (file, said, code)
            assert pathlib.Path(other).parent == base and other != str(base / file)
            assert [f.name for f in base.iterdir()] == [file] and (base / file).read_text() == "new"
        # The old one stays if the new one cannot be written.
        assert replaced(base / file, "fail")[1] != 0
        assert [f.name for f in base.iterdir()] == [file] and (base / file).read_text() == "new"
        (base / file).unlink()
    # A leftover of another name is not touched, and a folder in the place is an error.
    (base / ".splat-0").write_text("theirs")
    assert replaced(base / "x.png")[1] == 0 and (base / ".splat-0").read_text() == "theirs"
    (base / "folder").mkdir()
    assert replaced(base / "folder")[1] != 0 and len(list(base.iterdir())) == 3
    assert replaced(base / "missing" / "x.png")[1] != 0


def name(pattern, seconds):
    return subprocess.run([sys.argv[1], "name", pattern, str(seconds)], capture_output=True, text=True, check=True).stdout[:-1]


# Names of files, against Python's strftime.
signs = "%Y %y %C %m %b %B %d %e %j %a %A %u %V %H %I %p %M %S %F %T %R %D %% x ü".split()
rng = random.Random(4)
moments = [0, 951782400, 951868799, 1230768000, 1609459199, 1293839999, 4102444799]
moments += [rng.randrange(4102444800) for _ in range(150)]
for moment in moments:
    pattern = " ".join(rng.sample(signs, 9))
    when = datetime.datetime.fromtimestamp(moment, datetime.timezone.utc)
    want = when.strftime(pattern).replace("/", "\u2044").replace(":", "-")
    assert name(pattern, moment) == want, (pattern, moment, want, name(pattern, moment))
for sign in signs:
    for moment in moments[:7]:
        when = datetime.datetime.fromtimestamp(moment, datetime.timezone.utc)
        assert name(sign, moment) == when.strftime(sign).replace("/", "\u2044").replace(":", "-"), (sign, moment)
assert name("", 0) == "1970-01-01_00-00"
assert name("%", 0) == "1970-01-01_00-00", "a sign that is cut off, and nothing else"
assert name("shot%", 0) == "shot" and name("%Q%ü", 0) == "%Q%ü" and name("a\nb", 0) == "ab"
assert name("../%Y", 0) == "..\u20441970"
long = name("ü" * 3000, 0)
assert long == "ü" * 100, len(long)
print("ok")
