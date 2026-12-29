# Flameshot port in Blood

Design reviews are in `docs/reviews`.

| Folder | What it is |
| --- | --- |
| `png` | PNG encoder |
| `raster` | Shapes, freehand strokes and pixelate |
| `store` | Records in fixed memory, spilling to an encrypted file |
| `core` | Annotations, undo, redo and the edited picture |
| `overlay` | What the selector does and how it looks, without window system code |
| `outline` | Built-in letters and icons, made by `tools/outlines.py` |
| `x11` | X11 login, monitors, capture, covering windows and input |
| `apps/shot` | Screenshots from the command line, and the selector (`shot gui`) |
| `apps/replay` | Replays an edit script and writes a PNG |
| `apps/*_check`, `tests` | Test programs, and the independent checks that run them |
| `apps/style` | Checks line length, function length and assertion count |

Build one program with `blood build replay.main -o replay`. Each script in `tests` says how to run it. `raster_oracle.py` needs PyQt5, `store_test.py` needs root for a small disk image. `shot_test.py`, `selector_test.py` and `selector_memory.py` need a running X server, and `fake_server_test.py` needs root.
