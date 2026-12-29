"""Runs a sample of `universalmutator`'s changes to one file and lists those that no test sees.

Usage: mutants.py REPO FILE MUTANTS_DIR PROGRAM COUNT SEED WORKERS -- TEST [-- TEST...]
Make MUTANTS_DIR first: `mutate FILE universal --noCheck --mutantDir MUTANTS_DIR`. In a TEST, SHOT
stands for the program that was built. Blood has no such tool of its own. Comments and assertions are
left alone. Every 25th run is the unchanged program, which has to pass."""
import collections, concurrent.futures, difflib, hashlib, os, random, shutil, subprocess, sys, tempfile

at = sys.argv.index("--")
repo, file, folder, program, count, seed, workers = sys.argv[1:at]
tests, words = [], []
for word in [*sys.argv[at + 1:], "--"]:
    if word == "--": tests.append(words); words = []
    else: words.append(word)
plain = open(f"{repo}/{file}").read()

def change(path):
    """The changed line, or None where a change cannot matter or is not one line."""
    lines = [l for l in difflib.ndiff(plain.splitlines(), open(path).read().splitlines()) if l[:2] in ("- ", "+ ")]
    old = [l[2:].strip() for l in lines if l[0] == "-"]
    if not old or any(l.startswith(("//", "assert ")) for l in old): return None
    return "  =>  ".join(l[2:].strip() for l in lines)

def limited(command, seconds, **more):
    try: return subprocess.run(command, capture_output=True, text=True, timeout=seconds, **more).returncode
    except subprocess.TimeoutExpired: return -1

def one(job):
    path, place, homes = job
    home = homes.pop()
    try:
        shutil.copyfile(path, f"{home}/{file}")
        out = home + ".shot"
        if limited(["blood", "build", program, "-o", out], 90, cwd=home): return "not built", place
        code = hashlib.sha256(open(out, "rb").read()).hexdigest()
        if place is not None and code == same: return "same program", place
        for test in tests:
            if limited([out if w == "SHOT" else w for w in test], 60): return "found", place
        return "not seen", place
    finally: homes.append(home)

with tempfile.TemporaryDirectory() as root:
    homes = [f"{root}/{i}" for i in range(int(workers))]
    for home in homes: shutil.copytree(repo, home, ignore=shutil.ignore_patterns(".git"))
    limited(["blood", "build", program, "-o", f"{homes[0]}.shot"], 90, cwd=homes[0])
    same = hashlib.sha256(open(f"{homes[0]}.shot", "rb").read()).hexdigest()
    paths = [os.path.join(folder, name) for name in sorted(os.listdir(folder)) if file.endswith(name.rsplit(".", 1)[1])]
    random.Random(int(seed)).shuffle(paths)
    jobs = []
    for path in paths:
        if len(jobs) >= int(count): break
        if len(jobs) % 25 == 0: jobs.append((f"{repo}/{file}", None, homes))
        if place := change(path): jobs.append((path, place, homes))
    total = collections.Counter()
    with concurrent.futures.ThreadPoolExecutor(int(workers)) as pool:
        for verdict, place in pool.map(one, jobs):
            total[("unchanged: " if place is None else "") + verdict] += 1
            if verdict == "not seen" and place: print("NOT SEEN", place, flush=True)
            if verdict != "not seen" and place is None: print("THE UNCHANGED PROGRAM FAILS", flush=True)
print(dict(total))
