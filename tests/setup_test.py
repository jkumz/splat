"""setup_test.py: runs tools/mac/dmg/setup.sh with stand-ins for macOS and the two installers.

Checks what each button runs, that an update keeps the options, and that Cancel does nothing.
"""
import gzip
import os
import plistlib
import subprocess
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = open(HERE + "/tools/mac/dmg/setup.sh").read()
OSASCRIPT = """#!/bin/bash
cat > /dev/null
shift
printf '%s\\n--\\n' "$*" >> "$LOG.asked"
if [ "${!#}" = OK ]; then echo OK; exit; fi
case " ${*:2} " in *" $ANSWER "*) echo "$ANSWER" ;; *) exit 1 ;; esac
"""
BUDDY = """#!/usr/bin/python3 -I
import plistlib, sys
number = int(sys.argv[2].rsplit(":", 1)[1])
try: print(plistlib.load(open(sys.argv[3], "rb"))["ProgramArguments"][number])
except (OSError, IndexError): sys.exit(1)
"""


def run(answer, options=None, fails=False, called="splat"):
    """Returns what was run, what was asked, and the exit code."""
    with tempfile.TemporaryDirectory() as home:
        inside = home + "/Install Splat.app/Contents/Resources"
        os.makedirs(inside)
        text = SCRIPT
        for name, path, body in (("osascript", "/usr/bin/osascript", OSASCRIPT),
                                 ("buddy", "/usr/libexec/PlistBuddy", BUDDY)):
            assert path in text
            text = text.replace(path, home + "/" + name)
            open(home + "/" + name, "w").write(body)
            os.chmod(home + "/" + name, 0o755)
        record = '#!/bin/bash\ncd "$(dirname "$0")"; [ "$(cat icons/a@2x LICENSE licences/b)" = icontermsmore ] || exit 1; echo "%s $* $(cat splat)" >> "$LOG"\n'
        install = record % "install"
        end = "echo 'install.sh: Flameshot is running.' >&2; exit 1\n" if fails else "exit 0\n"
        for name, body in (("setup.sh", text), ("install.sh", install + end),
                           ("uninstall.sh", record % "uninstall" + "echo first\necho Gone.\n")):
            open(inside + "/" + name, "w").write(body)
        gzip.open(inside + "/splat.gz", "wb").write(b"program")
        os.mkdir(inside + "/icons")
        os.mkdir(inside + "/licences")
        for name, body in (("icons/a@2x", "icon"), ("LICENSE", "terms"), ("licences/b", "more")):
            open(inside + "/" + name, "w").write(body)
        if options is not None:
            app = home + "/Applications/%s.app/Contents" % called.capitalize()
            os.makedirs(app)
            os.makedirs(home + "/Library/LaunchAgents")
            open(app + "/Info.plist", "w").write("local." + called)
            with open(home + "/Library/LaunchAgents/%s.hotkey.plist" % called, "wb") as f:
                plistlib.dump({"ProgramArguments": ["/x/splat", "stay"] + options}, f)
        log = home + "/log"
        done = subprocess.run(["bash", inside + "/setup.sh"], capture_output=True, text=True,
                              env=dict(os.environ, HOME=home, LOG=log, ANSWER=answer))
        assert not done.stderr, done.stderr
        read = lambda path: open(path).read() if os.path.exists(path) else ""
        return read(log), read(log + ".asked"), done.returncode


ran, asked, code = run("Install")
assert (ran, code) == ("install  program\n", 0), (ran, code)
assert "Press Cmd+Shift+X to" in asked and "Uninstall" not in asked, asked
for options, key in (([], "Cmd+Shift+X"), (["--no-tray"], "Cmd+Shift+X"),
                     (["--no-tray", "--hotkey", "Ctrl+Alt+S"], "Ctrl+Alt+S"),
                     (["--hotkey", "Ctrl+Alt+S"], "Ctrl+Alt+S")):
    ran, asked, code = run("Update", options)
    words = " ".join(w for w in options if w != "--hotkey")
    assert (ran, code) == ("install %s program\n" % words, 0), (ran, code)
    assert "Press %s to" % key in asked, asked
ran, asked, code = run("Uninstall", [])
assert (ran, code) == ("uninstall  program\n", 0) and "Gone. OK" in asked, (ran, asked, code)
for options in (None, []):
    ran, asked, code = run("Cancel me", options)
    assert (ran, code) == ("", 0) and asked.count("--\n") == 1, (ran, asked, code)
ran, asked, code = run("Install", None, fails=True)
assert code == 1 and "not installed.\n\nFlameshot is running. OK" in asked, (asked, code)
print("setup.sh: 10 runs, all as wanted")
