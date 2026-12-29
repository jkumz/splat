"""desk_test.py on Wayland: the same tray, menu and notifications. Usage: way_desk_test.py SHOT"""
import os, runpy, sys, types
from wayland_rig import sway
from wclient import Client

class Hands(Client):
    """What desk_test.py uses of an X11 client."""
    def __init__(self):
        super().__init__()
        self.places, self.codes = self.codes, {symbol: symbol for symbol in self.codes}

    def fake(self, kind, symbol):
        self.wire.ask(self.board, 1, "uuu", 0, self.places[symbol], kind == 2)

    def door(self):
        with open(os.path.join(os.environ["XDG_RUNTIME_DIR"], "shot-wayland-1.lock"), "rb") as file:
            return file.read(38)

sys.modules["xclient"] = types.ModuleType("xclient")
sys.modules["xclient"].Client = Hands
# The rest of it presses the hotkey.
os.environ["ONLY"] = "test_item test_menu test_watcher test_notices"
with sway(["output * resolution 800x600 bg #203040 solid_color"]):
    runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "desk_test.py"), run_name="__main__")
