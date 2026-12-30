"""The macOS hotkey's rules, checked on any system: python3 press_test.py PRESS_CHECK

Key numbers are Apple's, from HIToolbox/Events.h (kVK_*) and Carbon's cmdKey and its like."""
import random
import subprocess
import sys


def run(*words):
    return subprocess.run([sys.argv[1], *words], check=True, capture_output=True,
                          text=True).stdout.split()


KEYS = {"Cmd+Shift+X": "7:768", "ctrl+alt+s": "1:6144", "F13": "105:0", "Shift+F1": "122:512",
        "control+option+COMMAND+k": "40:6400", "cmd+space": "49:256", "cmd+0": "29:256",
        "f0": "none", "f21": "none", "X": "none", "Shift+x": "none", "Cmd+": "none", "+x": "none",
        "Foo+x": "none", "": "none", "cmd+11": "none"}
assert run("key", *KEYS) == list(KEYS.values())
# Qt's names on macOS: Ctrl is the Command key, Meta the Control key.
QT = {"Ctrl+Shift+X": "7:768", "Meta+Alt+S": "1:6144", "F13": "105:0", "Meta+Shift+x": "7:4608",
      "Shift+X": "none", "": "none", "Ctrl+X, Ctrl+C": "none"}
assert run("qt", *QT) == list(QT.values())

# Between Qt's words and those on a Mac: the same key either way.
def words(way, text):
    return subprocess.run([sys.argv[1], "words", way, text], check=True, capture_output=True, text=True).stdout[:-1]
assert words("qt", "Ctrl+Shift+X") == "Command+Shift+X" and words("qt", "Meta+Alt+s") == "Control+Option+S"
assert words("mac", "cmd+option+ctrl+f5") == "Ctrl+Alt+Meta+f5" and words("mac", "Foo+x") == "Foo+X"
for text, code in KEYS.items():
    if code != "none":
        assert run("qt", words("mac", text)) == [code] == run("key", words("qt", words("mac", text))), text

for text in ("/a b/c", "it's", "''", "$HOME `ls` \\ \"", "", "ü 日本", "a\nb;c"):
    said = subprocess.run([sys.argv[1], "quote", text], check=True, capture_output=True, text=True).stdout
    heard = subprocess.run(["/bin/sh", "-c", "printf %s " + said], check=True, capture_output=True, text=True)
    assert heard.stdout == text, (text, said)

rng = random.Random(3)
for _ in range(300):
    now, words, want = 1000, [], []
    for _ in range(rng.randrange(1, 9)):
        now += rng.randrange(1, 4000)
        words.append(f"d{now}")
        want.append(str(now))
        # The key is held: repeats come at most 1.8 s after the last event.
        for _ in range(rng.randrange(0, 30)):
            now += rng.randrange(1, 1801)
            words.append(f"d{now}")
        now += rng.randrange(0, 50)
        words.append(f"u{now}")
    assert run(*words) == want, words
assert run("d10", "d2509", "d5009") == ["10", "5009"], "a lost release must not block for ever"
print("ok", len(KEYS), "keys, 300 random sessions")
