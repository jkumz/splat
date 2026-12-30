"""python3 same_test.py SAME_CHECK [ROUNDS]: BMP files of every layout, compared by same_check."""
import os
import random
import struct
import subprocess
import sys
import tempfile

ORDERS = [(16, 8, 0), (0, 8, 16), (24, 16, 8), (8, 16, 24)]


def bitmap(rng, picture, width, height):
    """The same picture in a random layout, with rubbish wherever nobody should look."""
    deep, up = rng.random() < 0.6, rng.random() < 0.5
    masks = deep and rng.random() < 0.7
    order = rng.choice(ORDERS) if masks else ORDERS[0]
    head = rng.choice([40, 108, 124]) if masks else 40
    body = b""
    for y in (range(height - 1, -1, -1) if up else range(height)):
        for x in range(width):
            red, green, blue = picture[y * width + x]
            if deep:
                spare = ({0, 8, 16, 24} - set(order)).pop()
                value = red << order[0] | green << order[1] | blue << order[2] | rng.randrange(256) << spare
                body += struct.pack("<I", value)
            else:
                body += bytes((blue, green, red))
        body += bytes(rng.randrange(256) for _ in range(-len(body) % 4))
    start = 14 + max(head, 52) + rng.choice([0, 2, 16])
    info = struct.pack("<IiiHHIIiiII", head, width, height if up else -height, 1, 32 if deep else 24,
                       3 if masks else 0, 0, 0, 0, 0, 0)
    if masks:
        info += b"".join(struct.pack("<I", 0xFF << s) for s in order)
    return struct.pack("<2sIII", b"BM", start + len(body), 0, start) + info.ljust(start - 14, b"\0") + body


def same(folder, a, b):
    for name, data in ("a", a), ("b", b):
        open(f"{folder}/{name}", "wb").write(data)
    done = subprocess.run([sys.argv[1], f"{folder}/a", f"{folder}/b"], capture_output=True, text=True)
    return done.returncode, done.stderr.strip().removeprefix("same_check: ")


with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as folder:
    rounds = int(sys.argv[2]) if len(sys.argv) > 2 else 300
    for seed in range(rounds):
        rng = random.Random(seed)
        width, height = rng.randint(1, 13), rng.randint(1, 9)
        if seed % 10 == 0:
            width, height = rng.choice([(rng.randint(250, 700), 2), (2, rng.randint(250, 700))])
        one = [tuple(rng.randrange(256) for _ in range(3)) for _ in range(width * height)]
        assert same(folder, bitmap(rng, one, width, height), bitmap(rng, one, width, height)) == (0, "same"), seed
        two = list(one)
        for at in rng.sample(range(len(one)), rng.randint(1, min(3, len(one)))):
            pixel = list(two[at])
            pixel[rng.randrange(3)] ^= rng.choice([1, 128, 255])
            two[at] = tuple(pixel)
        apart = [i for i in range(len(one)) if one[i] != two[i]]
        most = max(abs(u - v) for p, q in zip(one, two) for u, v in zip(p, q))
        across, down = [i % width for i in apart], [i // width for i in apart]
        want = "%d of %d pixels differ, by %d, in %dx%d at %d,%d" % (
            len(apart), len(one), most, max(across) - min(across) + 1, max(down) - min(down) + 1,
            min(across), min(down))
        assert same(folder, bitmap(rng, one, width, height), bitmap(rng, two, width, height)) == (1, want), seed
        whole = bitmap(rng, one, width, height)
        assert same(folder, whole, whole[:-1])[0] == 1, (seed, "a cut file")
        assert same(folder, whole, bitmap(rng, one + one, width, height * 2))[0] == 1, (seed, "sizes")
print("ok", rounds, "rounds")
