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
| `typeset` | Finds fonts and turns typed text into outlines, with the system's HarfBuzz |
| `x11` | X11 login, monitors, capture, covering windows and input |
| `host` | Local sockets that carry a file, children and signals |
| `clip` | Owns the clipboard and serves one picture from an encrypted file |
| `bus` | D-Bus client: login, calls, replies and signals |
| `pin` | Shows any part of an encrypted picture, turned and scaled |
| `ini` | Reads settings files as Qt does |
| `apps/shot` | Screenshots from the command line, the selector (`shot gui`), and the program that stays in the background (`shot`) |
| `apps/replay` | Replays an edit script and writes a PNG |
| `apps/*_check`, `tests` | Test programs, and the independent checks that run them |
| `apps/style` | Checks line length, function length and assertion count |

## Using it
`shot` stays in the background. Print starts the selector, and the tray icon has a menu. `shot --help` lists everything else. Start it with your desktop, for example with a line `exec --no-startup-id shot` in the i3 settings.

- If something else has the Print key, free it there or use `--hotkey Ctrl+Print`.
- i3bar only shows icons of an older kind. The hotkey works without a tray, and `snixembed` can translate.
- From `~/.config/flameshot/flameshot.ini` it reads `savePath`, `fontFamily`, `showDesktopNotification`, `disabledTrayIcon`, `drawColor`, `drawThickness`, `drawRectangleSize`, `drawMarkerSize`, `drawFontSize`, `drawCircleCounterSize`, `drawPixelateSize` and `antialiasingPinZoom`. It never writes the file. The background program reads it when it starts, each capture reads it anew.
- In the text tool, Ctrl+V pastes.
- The Pin button, or `--pin`, keeps a picture on the screen. Drag it, zoom with the wheel, turn it with R and L, set its opacity with 1 to 9 and 0, close it with Esc. Right click opens a menu that also copies and saves; the line around the picture then turns green, or red if it failed.

## Building and testing
Build one program with `blood build replay.main -o replay`. Each script in `tests` says how to run it. `raster_oracle.py` needs PyQt5, `store_test.py` needs root for a small disk image. `text_test.py` needs uharfbuzz and Pillow with Raqm. `shot_test.py`, `selector_test.py`, `object_test.py`, `writing_test.py`, `key_test.py`, `hang_test.py`, `clip_test.py`, `resident_test.py`, `desk_test.py` and `selector_memory.py` need a running X server. `clip_test.py` also needs the Python package `cryptography`, xclip, PyQt5 and GTK 3. `bus_test.py` and `desk_test.py` need `dbus-daemon` and GLib, `ini_test.py` needs PyQt5. `fake_server_test.py` and `hang_test.py` need root.

`hundred_test.py` measures memory over 100 captures, `pins_memory.py` over 1,000 pins. `handover_model.py` and `pin_model.py` need no display: they walk through every order of events when a picture is handed over. `pins_test.py` takes the name of the window manager that runs and was run with openbox, xfwm4, i3, awesome, bspwm, mutter and KWin.

Typing text needs `libharfbuzz.so.0` 7 or later. Where the system has no library folder, as on NixOS, set `SHOT_HARFBUZZ` to the file. Everything else works without it.
