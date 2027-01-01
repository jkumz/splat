"""tools/mac/install.sh and uninstall.sh with stand-ins for Apple's commands. No Mac needed, and
it says nothing about whether macOS likes the result. Usage: install_test.py LOGIN_CHECK"""
import os, pathlib, plistlib, shutil, subprocess, sys, tempfile

check = os.path.abspath(sys.argv[1])
tools = pathlib.Path(__file__).resolve().parent.parent / "tools/mac"
STAND_INS = {
    "codesign": 'exit 0', "tccutil": 'exit 0', "pkill": 'exit 1', "sleep": 'exit 0',
    "pgrep": '[ -e "$STATE/flameshot" ]', "shasum": 'sha1sum "$@"',
    "launchctl": '''case "$1" in
bootout) [ -e "$STATE/runs" ] && rm "$STATE/runs" ;;
bootstrap) [ -e "$STATE/late" ] && { rm "$STATE/late"; exit 5; }; [ -e "$3" ] && touch "$STATE/runs" ;;
print) [ -e "$STATE/runs" ] && [ ! -e "$STATE/taken" ] && printf '\\tstate = running\\n\\tpid = 42\\n' ;;
esac''',
}

with tempfile.TemporaryDirectory(prefix="a b") as base:
    base = pathlib.Path(base)
    home, state, bin, pack = (base / n for n in ("home ü", "state", "bin", "pack"))
    for folder in (home / "Library", state, bin, pack):
        folder.mkdir(parents=True)
    for name, body in STAND_INS.items():
        (bin / name).write_text(f'#!/bin/bash\necho "{name} $*" >> "$STATE/calls"\n{body}\n')
        (bin / name).chmod(0o755)
    for name in ("install.sh", "uninstall.sh"):
        shutil.copy(tools / name, pack)

    shutil.copytree(tools / "icons", pack / "icons")
    shutil.copytree(tools.parent.parent / "licences", pack / "licences")
    shutil.copy(tools.parent.parent / "LICENSE", pack)

    def program(note):
        (pack / "splat").write_text(f'#!/bin/bash\n# {note}\n[ "$1" = login ] && exec "{check}" "$HOME" "$0" stay "${{@:2}}"\n')
        (pack / "splat").chmod(0o755)

    def run(name, *args):
        (state / "calls").write_text("")
        done = subprocess.run([pack / name, *args], capture_output=True, text=True, cwd="/",
                              env={"PATH": f"{bin}:/usr/bin:/bin", "HOME": str(home), "STATE": str(state)})
        return done.returncode, done.stdout + done.stderr, (state / "calls").read_text()

    app, agent = home / "Applications/Splat.app", home / "Library/LaunchAgents/splat.hotkey.plist"
    (home / "Library/LaunchAgents").mkdir()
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
    assert code == 1 and "Splat ended at once" in said, said
    (state / "taken").unlink()
    code, said, _ = run("uninstall.sh")
    assert code == 0 and not app.exists() and not agent.exists() and not (state / "runs").exists(), said
    # Somebody else's program with this name stays.
    (app / "Contents").mkdir(parents=True)
    (app / "Contents/Info.plist").write_text("other")
    code, said, _ = run("install.sh")
    assert code == 1 and "belongs to something else" in said, said
    run("uninstall.sh")
    assert (app / "Contents/Info.plist").read_text() == "other"
print("ok")
