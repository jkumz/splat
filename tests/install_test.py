"""tools/mac/install.sh, open.sh and uninstall.sh with stand-ins for Apple's commands: installs,
then opens Splat.app from the disk image, from both Applications folders and while it runs. No Mac
needed, and it says nothing about whether macOS likes the result. Usage: install_test.py LOGIN_CHECK"""
import os, pathlib, plistlib, shutil, subprocess, sys, tempfile

check = os.path.abspath(sys.argv[1])
tools = pathlib.Path(__file__).resolve().parent.parent / "tools/mac"
STAND_INS = {
    "codesign": 'exit 0', "tccutil": 'exit 0', "pkill": 'exit 1', "sleep": 'exit 0',
    "pgrep": '[ -e "$STATE/flameshot" ]', "shasum": 'sha1sum "$@"',
    "launchctl": '''case "$1" in
bootout) [ -e "$STATE/runs" ] && rm "$STATE/runs" ;;
bootstrap) [ -e "$STATE/late" ] && { rm "$STATE/late"; exit 5; }; [ -e "$3" ] && touch "$STATE/runs" ;;
print) [ -e "$STATE/runs" ] || exit 1
    [ -e "$STATE/taken" ] && echo "splat: another program has this hotkey" >> "$HOME/Library/Logs/Splat.log"
    # System Settings quits it: no process for a while, then another one.
    if [ -e "$STATE/quit" ]; then
        n=$(cat "$STATE/quit"); echo $((n + 1)) > "$STATE/quit"
        [ $n -lt 2 ] && printf '\\tpid = 42\\n'; [ $n -gt 6 ] && printf '\\tpid = 43\\n'; exit 0
    fi
    [ ! -e "$STATE/dead" ] && printf '\\tstate = running\\n\\tpid = 42\\n' ;;
esac''',
    "xattr": 'exit 0',
    "open": '''[ "$2" = -W ] && [ -e "$STATE/allowed" ] && echo on > "$4"
[ "$2" = -W ] && [ "${!#}" = permission ] && [ -e "$STATE/quit" ] && touch "$STATE/allowed"; exit 0''',
    "osascript": '''cat > /dev/null; shift
printf '%s\\n--\\n' "$*" >> "$STATE/asked"
if [ "${!#}" = OK ]; then echo OK; exit; fi
for b in "${@:2}"; do [ "$b" = "$ANSWER" ] && { echo "$b"; exit; }; done; exit 1''',
}
BUDDY = """#!/usr/bin/python3 -I
import plistlib, sys
verb, _, rest = sys.argv[2].partition(" ")
path, _, value = rest.partition(" ")
keys = path.strip(":").split(":")
try: d = plistlib.load(open(sys.argv[3], "rb"))
except OSError: sys.exit(1)
if verb == "Add":
    d.setdefault(keys[0], {})[keys[1]] = value.partition(" ")[2]
    plistlib.dump(d, open(sys.argv[3], "wb"))
    sys.exit()
try:
    for k in keys: d = d[int(k) if isinstance(d, list) else k]
except (KeyError, IndexError): sys.exit(1)
print(d)
"""

with tempfile.TemporaryDirectory(prefix="a b") as base:
    base = pathlib.Path(base)
    home, state, bin, pack = (base / n for n in ("home ü", "state", "bin", "pack"))
    for folder in (home / "Library", state, bin, pack):
        folder.mkdir(parents=True)
    for name, body in STAND_INS.items():
        (bin / name).write_text(f'#!/bin/bash\necho "{name} $*" >> "$STATE/calls"\n{body}\n')
        (bin / name).chmod(0o755)
    (bin / "buddy").write_text(BUDDY)
    (bin / "buddy").chmod(0o755)
    shared = base / "shared apps"
    shared.mkdir()
    for name in ("install.sh", "open.sh", "uninstall.sh"):
        text = (tools / name).read_text()
        for path, other in (("/usr/libexec/PlistBuddy", '"$STATE/../bin/buddy"'),
                            ("/usr/bin/osascript", "osascript"),
                            ("(/Applications ", f'("{shared}" '),
                            ("in /Applications/", f'in "{shared}"/')):
            text = text.replace(path, other)
        (pack / name).write_text(text)
        (pack / name).chmod(0o755)
    shutil.copy(tools / "Info.plist", pack)

    shutil.copytree(tools / "icons", pack / "icons")
    shutil.copytree(tools.parent.parent / "licences", pack / "licences")
    shutil.copy(tools.parent.parent / "LICENSE", pack)

    def program(note):
        (pack / "splat").write_text(f'#!/bin/bash\n# {note}\n[ "$1" = login ] && exec "{check}" "$HOME" "$0" stay "${{@:2}}"\n')
        (pack / "splat").chmod(0o755)

    def run(name, *args, answer=""):
        for log in ("calls", "asked"):
            (state / log).write_text("")
        done = subprocess.run([pack / name, *args], capture_output=True, text=True, cwd="/",
                              env={"PATH": f"{bin}:/usr/bin:/bin", "HOME": str(home), "STATE": str(state),
                                   "ANSWER": answer})
        return done.returncode, done.stdout + done.stderr, (state / "calls").read_text()

    app, agent = home / "Applications/Splat.app", home / "Library/LaunchAgents/splat.hotkey.plist"
    (home / "Library/LaunchAgents").mkdir()
    (home / "Library/Logs").mkdir()
    for name in ("Shot",):
        (home / f"Applications/{name}.app/Contents").mkdir(parents=True)
        (home / f"Applications/{name}.app/Contents/Info.plist").write_text(
            f"<string>local.{name.lower()}</string>")
        (home / f"Library/LaunchAgents/{name.lower()}.hotkey.plist").write_text("old")
    program("one")
    (state / "flameshot").touch()
    code, said, _ = run("install.sh")
    assert code == 1 and "Flameshot is running" in said and not app.exists(), said
    (state / "flameshot").unlink()
    code, said, calls = run("install.sh")
    assert code == 0 and "waits for Cmd+Shift+X" in said and "local.splat" not in calls.split("codesign")[0], (said, calls)
    # The program had another name before. Both would wait for the same key.
    for name in ("Shot",):
        assert "launchctl bootout gui/%d/%s.hotkey\n" % (os.getuid(), name.lower()) in calls, calls
        assert "tccutil reset ScreenCapture local.%s\n" % name.lower() in calls, calls
        assert not (home / f"Applications/{name}.app").exists()
        assert not (home / f"Library/LaunchAgents/{name.lower()}.hotkey.plist").exists()
    assert plistlib.loads((app / "Contents/Info.plist").read_bytes())["CFBundleIdentifier"] == "local.splat"
    for name in ("LICENSE", "licences/OFL-1.1.txt"):
        assert (app / "Contents/Resources" / name).read_bytes() == (pack / name).read_bytes()
    assert plistlib.loads(agent.read_bytes())["ProgramArguments"] == [
        str(app / "Contents/MacOS/splat"), "stay"]
    # The same build again keeps the permission, another one asks anew.
    (state / "late").touch()
    code, said, calls = run("install.sh", "--no-tray", "Cmd+Alt+S")
    assert code == 0 and "tccutil" not in calls and "waits for Cmd+Alt+S" in said, (said, calls)
    assert plistlib.loads(agent.read_bytes())["ProgramArguments"][1:] == [
        "stay", "--no-tray", "--hotkey", "Cmd+Alt+S"]
    program("two")
    code, said, calls = run("install.sh")
    assert code == 0 and "tccutil reset ScreenCapture local.splat" in calls, (said, calls)
    (state / "taken").touch()
    code, said, _ = run("install.sh")
    assert code == 1 and "another program has this hotkey" in said, said
    (state / "taken").unlink()
    code, said, _ = run("uninstall.sh")
    assert code == 0 and not app.exists() and not agent.exists() and not (state / "runs").exists(), said

    # The disk image holds the app as install.sh makes it. Opened there, it asks before it does
    # anything, and no login entry ever names the disk.
    run("install.sh")
    disk = base / "disk/Splat.app"
    shutil.copytree(app, disk)
    run("uninstall.sh")
    top, script = shared / "Splat.app", "Contents/Resources/open.sh"
    words = lambda: plistlib.loads(agent.read_bytes())["ProgramArguments"]

    def open_app(which, answer=""):
        code, said, calls = run(which / script, answer=answer)
        return code, (state / "asked").read_text(), calls, said

    code, asked, calls, said = open_app(disk, "Cancel")
    assert asked.count("--\n") == 1 and "Uninstall" not in asked and not calls.count("launchctl"), asked
    assert not top.exists() and not agent.exists() and not said, said
    code, asked, calls, _ = open_app(disk, "Put It There")
    assert code == 0 and words() == [str(top / "Contents/MacOS/splat"), "stay"], (asked, calls)
    assert "Splat is running" in asked and (state / "runs").exists() and not app.exists()
    assert f"{top} --args permission" in calls and "cannot see the screen yet" in asked, asked
    # Opened again, as macOS does after a change of permissions: no word, no new permission.
    code, asked, calls, _ = open_app(top)
    assert code == 0 and not asked and "launchctl kickstart" in calls, (asked, calls)
    assert "bootout" not in calls and "tccutil" not in calls, calls
    assert f"open -n {top} --args permission" in calls, calls
    (state / "allowed").touch()
    # A new version dragged over it. The options stay, the permission is asked for anew.
    agent.write_bytes(plistlib.dumps(dict(plistlib.loads(agent.read_bytes()), ProgramArguments=words() + [
        "--no-tray", "--hotkey", "Ctrl+Alt+S"])))
    with open(top / "Contents/MacOS/splat", "a") as f:
        f.write("# newer\n")
    code, asked, calls, _ = open_app(top)
    assert code == 0 and "Press Ctrl+Alt+S to" in asked and "launchctl bootout" in calls, (asked, calls)
    assert "cannot see" not in asked, asked
    assert "tccutil reset ScreenCapture local.splat" in calls, calls
    assert words()[1:] == ["stay", "--no-tray", "--hotkey", "Ctrl+Alt+S"], words()
    # Only one copy stays, whichever way the other one came.
    code, said, _ = run("install.sh")
    assert code == 0 and "Removed the other copy" in said and not top.exists() and app.exists(), said
    shutil.copytree(disk, top)
    code, asked, _, _ = open_app(top)
    assert code == 0 and words()[0] == str(top / "Contents/MacOS/splat") and not app.exists(), asked
    # From the disk, with a copy in the home folder: the update goes to that one.
    run("install.sh")
    code, asked, _, _ = open_app(disk, "Update")
    assert code == 0 and app.exists() and not top.exists() and words()[0].startswith(str(app)), asked
    code, asked, _, _ = open_app(disk, "Uninstall")
    assert "Splat is gone" in asked and not app.exists() and not agent.exists(), asked
    (state / "flameshot").touch()
    code, asked, _, _ = open_app(disk, "Put It There")
    assert code == 1 and "Flameshot is running" in asked and not agent.exists(), asked
    (state / "flameshot").unlink()
    (state / "taken").touch()
    code, asked, _, _ = open_app(top)
    assert code == 1 and "another program has this hotkey" in asked and "is running" not in asked, asked
    (state / "taken").unlink()
    (state / "dead").touch()
    code, asked, _, _ = open_app(top)
    assert code == 1 and "does not keep it running" in asked and "is running" not in asked, asked
    (state / "dead").unlink()
    # The switch goes on, and System Settings quits the waiting program.
    run("uninstall.sh")
    (state / "allowed").unlink()
    (state / "quit").write_text("0")
    code, asked, calls, _ = open_app(disk, "Put It There")
    assert code == 0 and "Splat is running" in asked, asked
    assert int((state / "quit").read_text()) > 7, "it said so before the program was back"
    (state / "quit").unlink()
    run("uninstall.sh")
    assert not top.exists() and disk.exists() and not agent.exists()
    (top / "Contents").mkdir(parents=True)
    (top / "Contents/Info.plist").write_text("other")
    code, asked, _, _ = open_app(disk, "Put It There")
    assert code == 1 and "belongs to something else" in asked, asked
    # Somebody else's program with this name stays.
    (app / "Contents").mkdir(parents=True)
    (app / "Contents/Info.plist").write_text("other")
    code, said, _ = run("install.sh")
    assert code == 1 and "belongs to something else" in said, said
    run("uninstall.sh")
    assert (app / "Contents/Info.plist").read_text() == "other"
print("ok")
