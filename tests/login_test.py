"""The file for starting at login, read by Python's own plist reader. Usage: login_test.py CHECK"""
import pathlib, plistlib, subprocess, sys, tempfile

check = sys.argv[1]
with tempfile.TemporaryDirectory() as home:
    folder = pathlib.Path(home, "Library", "LaunchAgents")
    folder.parent.mkdir()
    for words in (["/usr/local/bin/splat"], ["/Users/a b/R&D <x>/splat", "--hotkey", "Cmd+Shift+X"],
                  ["/Users/ünï/\"q\"/日本/splat"]):
        for _ in range(2):
            path = subprocess.run([check, home, *words], capture_output=True, text=True, check=True).stdout.strip()
        assert [str(p) for p in folder.iterdir()] == [path], list(folder.iterdir())
        got = plistlib.loads(pathlib.Path(path).read_bytes())
        assert got == {"Label": "splat.hotkey", "ProgramArguments": words, "RunAtLoad": True, "KeepAlive": True, "ThrottleInterval": 30, "AbandonProcessGroup": True,
                       "LimitLoadToSessionType": "Aqua", "ProcessType": "Interactive",
                       "StandardErrorPath": f"{home}/Library/Logs/Splat.log"}, got
    for _ in range(2):
        subprocess.run([check, home], check=True)
        assert not list(folder.iterdir())
    folder.rmdir()
    folder.write_text("in the way")
    assert subprocess.run([check, home, "x"], capture_output=True).returncode != 0
print("ok")
