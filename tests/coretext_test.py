"""Checks the macOS side of `typeset` on Linux, against the HarfBuzz side.

usage: coretext_test.py TYPE_CHECK TYPE_CHECK_MAC WORK FONT HINDI [ROUNDS]
TYPE_CHECK_MAC is type_check built with every `is .MacOs` turned into `is .Linux` and with the path
of fake_coretext.so in place of CoreText's. FONT is the file of DejaVu Sans, HINDI one with
Devanagari letters.
"""
import os
import random
import subprocess
import sys

check, mac, work, font = sys.argv[1:5]
rounds = int(sys.argv[6]) if len(sys.argv) > 6 else 60
os.makedirs(work, exist_ok=True)


def layout(program, text, joined=True, font=font, style=0, **more):
    path = os.path.join(work, "record")
    env = dict(os.environ, FAKE_FONT=font, **more)
    if joined:
        env["FAKE_JOINED"] = "1"
    done = subprocess.run([program, "set", "DejaVu Sans", text, path, str(style)],
                          capture_output=True, text=True, env=env)
    assert done.returncode == 0, (text, done.stderr[-600:])
    if program == mac:
        # Only the main font is still open: nothing else was forgotten.
        assert "alive=1\n" in done.stderr, (text, done.stderr)
    return done.stdout, open(path, "rb").read()


PARTS = ["office fjord ", "AVAWA To. ", "שלום ", "(אבג) ", "مرحبا ", "لا ", "e\u0301a\u0308 ", "12.5 ",
         "\n", "Ωμέγα ", "Привет ", "\u200d", "\u202eabc", "𝔸𝕏 ", "ﬁ", "?! ", "x\u0323\u0302"]
random.seed(1)
texts = PARTS + ["", "a", "\n\n", "x" * 4096, "אב" * 1024, "abc שלום", "שלום abc", "abc مرحبا def"]
# A sign between two scripts belongs to either: we look at the whole line, CoreText at one direction.
# So texts with both directions in a line are only made by hand.
flat = [part for part in PARTS if not any("\u0590" < c < "\u0700" or c == "\u202e" for c in part)]
texts += ["\n".join(random.choices(PARTS, k=random.randint(2, 9))) for _ in range(rounds // 2)]
texts += ["x" + "".join(random.choices(flat, k=random.randint(2, 9))) for _ in range(rounds // 2)]
for text in texts:
    # No style, and one of the others in turn.
    for style in (0, 1 + texts.index(text) % 63):
        if style & 3 != 3:
            one, two = layout(check, text, style=style), layout(mac, text, style=style)
            assert one == two, (text, style, one[0][:300], two[0][:300])

# Vowel signs that stand before their letter: CoreText gives places that go back and forth.
for text in ["कि", "हिन्दी में", "क्षत्रिय कि", "x कि y"]:
    two, loose = layout(mac, text, font=sys.argv[5]), layout(mac, text, joined=False, font=sys.argv[5])
    assert loose[1] == two[1], text
    carets = [int(line.split()[2]) for line in loose[0].splitlines()[1:]]
    assert carets == sorted(carets) and carets[-1] > 0, (text, carets)
# Where the family has a bold or slanted face, that is taken, and only the rest is made here.
faces = {4: ("FAKE_BOLD", font.replace(".ttf", "-Bold.ttf")),
         8: ("FAKE_ITALIC", font.replace(".ttf", "-Oblique.ttf")),
         12: ("FAKE_BOTH", font.replace(".ttf", "-BoldOblique.ttf"))}
for have in [(4,), (8,), (4, 8), (4, 8, 12)]:
    given = {faces[k][0]: faces[k][1] for k in have if os.path.exists(faces[k][1])}
    if len(given) < len(have):
        print("skip faces", have)
        continue
    for want in (4, 8, 12):
        used = next((k for k in (want, 4, 8) if k & want == k and k in have), 0)
        file = faces[used][1] if used else font
        got = layout(mac, "Office gjp\nfjord", style=want, **given)
        assert got == layout(mac, "Office gjp\nfjord", font=file, style=want & ~used), (have, want)
        assert got != layout(mac, "Office gjp\nfjord"), (have, want)
# A font from the system's list, plain and bold, is laid out like that font as the main one.
others = [font, *(p for p in sys.argv[5:6])]
env = dict(os.environ, FAKE_FONT=font, FAKE_FAMILIES=",".join(others), FAKE_JOINED="1")
listed = subprocess.run([mac, "families", ""], capture_output=True, text=True, env=env, check=True)
assert listed.stdout.split("\n")[:-1] == [name[:40] for name in others], listed.stdout
for number, other in enumerate(others):
    for style in (0, 4, 48):
        path = os.path.join(work, "record")
        done = subprocess.run([mac, "set", "", "Office 12.5\nfjord", path, str(style), str(number + 1)],
                              capture_output=True, text=True, env=env)
        assert done.returncode == 0, done.stderr[-600:]
        got = done.stdout, open(path, "rb").read()
        assert got == layout(mac, "Office 12.5\nfjord", font=other, style=style), (other, style)
print("ok fonts from the list")
print("ok %d texts: same record and carets from both" % len(texts))
