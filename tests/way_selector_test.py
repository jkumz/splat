"""The interactive selector on sway. Usage: way_selector_test.py SHOT REPLAY WORK PIL_PATH SEED ROUNDS [MODE...]
Runs selector_test.py there. MODE is a line for each monitor, such as "1280x800 position 0 0 scale 1"."""
import os, subprocess, sys
from wayland_rig import sway

lines = sys.argv[7:] or ["1280x800 position 0 0 scale 1"]
with sway([f"output HEADLESS-{i + 1} mode {line}" for i, line in enumerate(lines)], len(lines)):
    test = os.path.join(os.path.dirname(os.path.abspath(__file__)), "selector_test.py")
    sys.exit(subprocess.run([sys.executable, test, *sys.argv[1:7]]).returncode)
