"""What the settings file means: python3 settings_test.py SETTINGS_CHECK"""
import os
import pathlib
import subprocess
import sys
import tempfile

USUAL = {"folder": "", "font": "", "notices": "true", "tray": "true", "smooth": "true", "colour": "none",
         "sizes": "0 " * 12, "hotkey": ""}

with tempfile.TemporaryDirectory(prefix="a b") as base:
    home = pathlib.Path(base, "home ü")
    (home / "Pictures").mkdir(parents=True)
    kept = home / "kept here"
    kept.mkdir()
    file = home / ".config/flameshot/flameshot.ini"

    def run(*args, cwd=None, **env):
        return subprocess.run([sys.argv[1], *args], capture_output=True, text=True, check=True, cwd=cwd,
                              env={"HOME": str(home), **env}).stdout

    def means(text, **want):
        file.write_text(text)
        got = dict(line.split("=", 1) for line in run().splitlines())
        pictures = got.pop("pictures")
        assert got == {**USUAL, **want}, (text, got)
        assert pictures == (want.get("folder") or str(home / "Pictures")), pictures

    assert "tray=true" in run(), "no file at all"
    path = run("new").strip()
    assert path == str(file) and file.stat().st_mode & 0o777 == 0o600
    text = file.read_text()
    means(text)
    # Every line that is only commented out works once the sign is gone.
    options = [line[1:] for line in text.splitlines() if line.startswith(";") and "=" in line and line[1] != " "]
    assert len(options) == 8, options
    means("\n".join(line[1:] if line[1:] in options else line for line in text.splitlines()), tray="false",
          font="Helvetica Neue", smooth="false", colour="255 0 0", hotkey="Ctrl+Shift+X",
          sizes="3 3 3 3 0 3 0 8 0 0 3 3 ")
    file.write_text("mine")
    assert run("new").strip() == path and file.read_text() == "mine", "a file that exists stays as it is"
    means(f"[General]\nsavePath={kept}\n", folder=str(kept))
    means("[General]\nsavePath=/nowhere\ndrawColor=red\ndrawThickness=0\ndrawFontSize=x\n")
    means("[General]\nsavePath=relative\nTAKE_SCREENSHOT=F1\n")
    means("[Shortcuts]\nTAKE_SCREENSHOT=Meta+Shift+X\ndisabledTrayIcon=true\n", hotkey="Meta+Shift+X")
    means("[shortcuts]\nTAKE_SCREENSHOT=Meta+Shift+X\n")
    other = pathlib.Path(base, "x")
    (other / "flameshot").mkdir(parents=True)
    (other / "flameshot/flameshot.ini").write_text("disabledTrayIcon=true")
    assert "tray=false" in run(XDG_CONFIG_HOME=str(other)) and "tray=true" in run(XDG_CONFIG_HOME="x", cwd=base)
    # Each size goes to its own tools and to no others.
    for key, places in {"Rectangle": [4], "Marker": [6], "CircleCounter": [8], "Pixelate": [9]}.items():
        means(f"draw{key}Size=5", sizes="".join("5 " if i in places else "0 " for i in range(12)))
print("ok")
