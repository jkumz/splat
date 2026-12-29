"""The settings reader against Qt's own. Usage: ini_test.py INI_CHECK [ROUNDS] [SEED]. Needs PyQt5.
"""
import os, random, subprocess, sys, tempfile
from PyQt5.QtCore import QSettings
program = sys.argv[1]
rounds = int(sys.argv[2]) if len(sys.argv) > 2 else 20000
chance = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 1)
# With a part, the test files use this part and key in place of [General] and savePath.
KEY = os.environ.get("KEY", "savePath")
PART, NAME = ["General", *KEY.split("/")][-2:]

def renamed(data):
    if PART == "General":
        return data
    # What was the general part stands under a name that must be exact.
    return data.replace(b"savePath", NAME.encode()).replace(b"[General]", b"[%s]" % PART.encode())

def by_qt(path):
    s = QSettings(path, QSettings.IniFormat)
    s.setIniCodec("UTF-8")
    v = s.value(KEY)
    if not isinstance(v, str):
        return "none"
    # Half pairs have no UTF-8 form. Both sides show them as the sign for "unknown".
    v = v.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    return "=" + "".join(f" {b}" for b in v.encode())

FIXED = [b"", b"savePath=/tmp", b"[General]\nsavePath=/home/me/My Pictures\n",
         b"[general]\r\nsavePath = \"/a b/ \" \r\n", b"[Other]\nsavePath=/x\n[General]\n",
         b"[General]\nsavePath=/a\n[Shortcuts]\nsavePath=/b\n[General]\nfoo=1\n",
         b"[General]\nsavePath=/a\nsavePath=/b\n", b"[General]\nsavePath=a, b\n",
         "[General]\nsavePath=/h/Bilder ü€😀\n".encode(), b"[General]\nsavePath=/h/\\xfc\\x20ac\\xd83d\\xde00z",
         b"[General]\n;savePath=/no\nsavePath=/yes;no\n", b"[General]\nsavePath=a\\\nb\n",
         b"\xef\xbb\xbf[General]\nsavePath=/bom\n", b"[General]\nsavePath=@@home\n",
         b"[General]\nsavePath=@ByteArray(abc)\n", b"[General]\nsavePath=@Invalid()\n",
         b"[General]\nsavePath=@x\n", b"[General]\nsavePath=\\101\\0\n", b"[General]\nsavePath\n",
         b"[General]\nsavePath=\n", b"[General]\nsavePath=\"\"\n", b"[%General]\nsavePath=/p\n"]
PARTS = [b"savePath", b"savePath=", b"[General]", b"[general ]", b"[x]", b"[", b"]", b"\n", b"\n",
         b"\r\n", b"\r", b" ", b"\t", b"=", b";", b"\"", b"\"", b"\\", b"\\", b",", b"\\x41",
         b"\\xd83d", b"\\xde00", b"\\n", b"\\t", b"\\\"", b"\\7", b"\\101", b"x", b"/a/b", b"g",
         "é".encode(), "😀".encode(), b"@", b"@@", b"@Variant(", b")", b"other=1\n", b"8", b"\\q"]
work = tempfile.mkdtemp()
def check(files):
    paths = []
    for i, data in enumerate(files):
        paths.append(os.path.join(work, f"{i}.ini"))
        with open(paths[-1], "wb") as f:
            f.write(renamed(data))
    r = subprocess.run([program, KEY, *paths], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr[-500:]
    lines = r.stdout.splitlines()
    values = 0
    files = [renamed(data) for data in files]
    for path, data, line in zip(paths, files, lines):
        want = by_qt(path)
        values += want != "none"
        # We do not guess at text that is not UTF-8, for example after half a letter was escaped.
        if line == "none" and " 239 191 189" in want:
            continue
        assert line == want, (data, "ours", line, "Qt", want)
    assert len(lines) == len(files)
    return values

check(FIXED)
found = 0
for _ in range(0, rounds, 500):
    batch = []
    for _ in range(500):
        body = b"".join(chance.choice(PARTS) for _ in range(chance.randrange(1, 14)))
        if chance.random() < 0.7:
            body = b"[General]\nsavePath=" + body
        batch.append(body)
    found += check(batch)
print(f"{len(FIXED)} written and {rounds} random files read like Qt, {found} with a value")
print("ok")
