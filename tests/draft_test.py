"""The text an input method works on, against a model in Python: draft_test.py DRAFT_CHECK [ROUNDS]

The model keeps characters and not units, so it is another way to the same answers."""
import os
import random
import subprocess
import sys

program = sys.argv[1]
rounds = int(sys.argv[2]) if len(sys.argv) > 2 else 400
rng = random.Random(int(os.environ.get("SEED", "1")))
LETTERS = ["a", "é", "ß", "か", "漢", "한", "😀", "👩", "\u200d", "🇹", "\n", " ", "\U00010000", "\U0010ffff", "\ue000", "\ud7ff"]
NOWHERE = (1 << 63) - 1  # NSNotFound
DIRT = ["\r\n", "\r", "\x1b", "\t", "\x7f", "\x85", "\uf700", "\udc00", "\ud800"]


def units(text):
    return text.encode("utf-16-be", "surrogatepass")


def clean(text):
    out, at = "", 0
    while at < len(text):
        c = text[at]
        at += 1
        if c == "\r":
            at += text[at:at + 1] == "\n"
            c = "\n"
        if c != "\n" and (c < " " or "\x7f" <= c < "\xa0" or "\uf700" <= c <= "\uf8ff"):
            continue
        out += "\ufffd" if "\ud800" <= c <= "\udfff" else c
    return out


class Model:
    def __init__(self):
        self.text, self.caret, self.part, self.clause, self.changes = "", 0, (0, 0), (0, 0), 0

    def place(self, unit, whole=None):
        """The character at a unit. Inside of a pair it is the one that the pair makes."""
        seen = 0
        for i, c in enumerate(self.text if whole is None else whole):
            seen += len(units(c)) // 2
            if unit < seen:
                return i
        return len(self.text if whole is None else whole)

    def width(self, end):
        return len(units(self.text[:end])) // 2

    def target(self, at, length):
        if at < 0:
            return self.part if self.part[0] < self.part[1] else (self.caret, self.caret)
        size = self.width(len(self.text))
        first = self.place(min(at, size))
        return first, self.place(min(self.width(first) + length, size))

    def put(self, text, at, length):
        first, end = self.target(at, length)
        if not text and first == end:
            self.settle()
            return None
        new = self.text[:first] + text + self.text[end:]
        if len(new.encode()) > 4096:
            return None
        self.text = new
        self.changes += 1
        return first

    def insert(self, text, at, length):
        first = self.put(clean(text), at, length)
        if first is not None:
            self.caret = first + len(clean(text))
        self.part = self.clause = (self.caret, self.caret)
        return "full" if first is None and clean(text) else "yes"

    def mark(self, text, inner, clause, at, length):
        text = clean(text)
        first = self.put(text, at, length)
        if first is None:
            return "full" if text else "yes"
        spot = lambda unit: first + self.place(unit, text)
        self.part = first, first + len(text)
        self.caret = spot(inner[1])
        self.clause = spot(clause[0]), max(spot(clause[0]), spot(clause[1]))
        return "yes"

    def settle(self):
        self.changes += self.part[0] < self.part[1]
        self.part = self.clause = (self.caret, self.caret)

    def state(self, said):
        places = [self.caret, *self.part, *self.clause]
        byte = lambda i: len(self.text[:i].encode())
        return " ".join(map(str, [said, self.changes, self.width(len(self.text)), *map(self.width, places),
                                  *map(byte, places), "." + self.text.encode().hex()]))


def word(rng, most):
    text = "".join(rng.choices(LETTERS, k=rng.randint(0, most)))
    if rng.random() < 0.15:
        text += rng.choice(DIRT) + rng.choice(["", "x", "か", "\ue000"])
    # Halves next to each other would be a pair, which Python keeps as two.
    return text.encode("utf-16-be", "surrogatepass").decode("utf-16-be", "surrogatepass") \
        if "\ud800" not in text else text


said = subprocess.run([program, "nowhere"], capture_output=True, text=True, check=True).stdout
assert said.split()[0] == str(NOWHERE), "macOS gets this number, too"
total = 0
for index in range(rounds):
    m, steps, want = Model(), [], []
    size = lambda: m.width(len(m.text))
    for _ in range(rng.randint(1, 25)):
        kind = rng.random()
        at = -1 if rng.random() < 0.6 else rng.randint(0, size() + 3)
        said_at = NOWHERE if at < 0 else at
        length = rng.choice([0, 0, 1, 2, 5, 1 << 62])
        said = "yes"
        if kind < 0.1:
            start = clean(word(rng, 9)) if rng.random() < 0.8 else clean(word(rng, 9) * 900)
            while len(start.encode()) > 4096:
                start = start[:-1]
            m.text, caret = start, rng.randint(0, len(start))
            m.caret, m.part, m.clause = caret, (caret, caret), (caret, caret)
            steps.append("reset,%s,%d" % (start.encode().hex(), len(start[:caret].encode())))
        elif kind < 0.4:
            text = word(rng, 6)
            steps.append("insert,%s,%d,%d" % (units(text).hex(), said_at, length))
            said = m.insert(text, at, length)
        elif kind < 0.8:
            text = word(rng, 6)
            n = [rng.randint(0, 9) for _ in range(4)]
            steps.append("mark,%s,%d,%d,%d,%d,%d,%d" % (units(text).hex(), *n, said_at, length))
            said = m.mark(text, n[:2], n[2:], at, length)
        elif kind < 0.87:
            steps.append("settle")
            m.settle()
        elif kind < 0.93:
            changes, commands, handled = rng.choice([0, 0, 1, 2]), rng.choice([0, 0, 1]), rng.choice([0, 1])
            steps.append("key,,%d,%d,%d" % (changes, commands, handled))
            # The input method has the key if it says so, wrote something, or was composing. A command is
            # its way to give the key back, also after writing.
            has_it = handled or changes or m.part[0] < m.part[1]
            said = "free" if commands or not has_it else "kept"
        else:
            at = max(at, 0)
            steps.append("part,,%d,%d" % (at, length))
            end = min(size(), at + length)
            said = "none" if at > size() or (end <= at and length) else "%d+%d" % (at, end)
        want.append(m.state(said))
    got = subprocess.run([program, *steps], capture_output=True, text=True, timeout=20)
    lines = got.stdout.splitlines()
    for step, a, b in zip(steps, lines + ["(ended) " + got.stderr[-300:]] * len(steps), want):
        assert a == b, "round %d\nstep %s\ngot  %s\nwant %s" % (index, step[:300], a[:400], b[:400])
    total += len(steps)
print("ok %d steps" % total)
