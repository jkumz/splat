"""python3 wish_test.py PRESS_CHECK [ROUNDS]: when the emoji window is opened.

The rule, from tries on a Mac: 200 ms after we came in front, once, and only while we still are.
Nothing if we are not in front within a second."""
import random
import subprocess
import sys


def opened(start, looks):
    since = None
    for now, ours in looks:
        if since is None:
            if ours:
                since = now
            elif now - start >= 1000:
                return []
        elif not ours:
            return []
        elif now - since >= 200:
            return [now]
    return []


count = 0
for seed in range(int(sys.argv[2]) if len(sys.argv) > 2 else 500):
    rng = random.Random(seed)
    start = now = rng.randrange(10**9)
    arrival = start + rng.choice([0, 5, 14, 300, 980, 1000, 1100, 5000])
    leaves = arrival + rng.choice([50, 199, 200, 210, 10**6, 10**6, 10**6])
    looks = []
    for _ in range(rng.randint(1, 80)):
        looks.append((now, arrival <= now < leaves))
        now += rng.choice([0, 1, 20, 20, 20, 20, 200])
    if seed == 0:
        start, looks = 7, [(1007, False), (1008, True), (1300, True)]
    if seed == 1:
        start, looks = 7, [(1006, False), (1007, True), (1207, True)]
    words = ["%s%d" % ("+" if ours else "", at) for at, ours in looks]
    said = subprocess.run([sys.argv[1], "wish", str(start), *words], check=True, capture_output=True, text=True).stdout
    want = opened(start, looks)
    count += len(want)
    assert list(map(int, said.split())) == want, (seed, said, want)
print("ok, opened", count, "times")
