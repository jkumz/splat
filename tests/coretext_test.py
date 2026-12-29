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


def layout(program, text, joined=True, font=font):
    path = os.path.join(work, "record")
    env = dict(os.environ, FAKE_FONT=font)
    if joined:
        env["FAKE_JOINED"] = "1"
    done = subprocess.run([program, "set", "DejaVu Sans", text, path], capture_output=True,
                          text=True, env=env)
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
    one, two = layout(check, text), layout(mac, text)
    assert one == two, (text, one[0][:300], two[0][:300])

# Vowel signs that stand before their letter: CoreText gives places that go back and forth.
for text in ["कि", "हिन्दी में", "क्षत्रिय कि", "x कि y"]:
    two, loose = layout(mac, text, font=sys.argv[5]), layout(mac, text, joined=False, font=sys.argv[5])
    assert loose[1] == two[1], text
    carets = [int(line.split()[2]) for line in loose[0].splitlines()[1:]]
    assert carets == sorted(carets) and carets[-1] > 0, (text, carets)
print("ok %d texts: same record and carets from both" % len(texts))
