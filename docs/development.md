# Developing Splat

Design reviews are in `reviews`. They still describe encrypted temporary files with a key in every message. That is gone: temporary files have no name, only the user can open them, and each page has a checksum. On macOS a picture that is pinned, or copied or saved from a pin, goes from program to program in shared memory.

| Folder | What it is |
| --- | --- |
| `png` | PNG encoder |
| `formats` | JPEG, WebP, BMP, PPM and TIFF encoders, and one writer for every kind |
| `raster` | Shapes, freehand strokes and pixelate |
| `store` | Records in fixed memory, spilling to a file |
| `core` | Annotations, undo, redo and the edited picture |
| `overlay` | What the selector does and how it looks, without window system code |
| `outline` | Built-in letters and icons, made by `tools/outlines.py` |
| `typeset` | Finds fonts and turns typed text into outlines, with the system's HarfBuzz |
| `x11` | X11 login, monitors, capture, covering windows and input |
| `way` | Wayland connection, monitors, capture by both protocols, rows of several turned or scaled monitors, covering windows and input |
| `host` | Local sockets that carry a file, children and signals |
| `clip` | Owns the clipboard and serves one picture from a file |
| `bus` | D-Bus client: login, calls, replies and signals |
| `pin` | Shows any part of a picture in a file, turned and scaled |
| `ini` | Reads settings files as Qt does, and changes one value in them |
| `settings` | What the two settings files mean, and saving to Splat's own |
| `mac` | macOS: capture, windows, input, clipboard, hotkey, pins, through Apple's own frameworks |
| `select` | The selector without window system code: X11 and macOS share it |
| `files` | Names saved pictures, and writes the file for starting at login on macOS |
| `apps/shot_mac` | The same program for macOS |
| `apps/shot` | Screenshots from the command line, the selector (`splat gui`), and the program that stays in the background (`splat`) |
| `apps/replay` | Replays an edit script and writes a PNG |
| `apps/*_check`, `tests` | Test programs, and the independent checks that run them |
| `art` | The Strike mark and what is drawn from it. `art/build.py` makes the icons, the tray's picture in `apps/shot/tray.blood` and the window of the disk image; its results are in the repository |
| `tools/linux` | The entry in the menu of programs |
| `apps/style` | Checks line length, function length and assertion count |

## Using it
`splat` stays in the background. Print starts the selector, and the tray icon has a menu. `splat --help` lists everything else. Start it with your desktop, for example with a line `exec --no-startup-id splat` in the i3 settings.

- If something else has the Print key, free it there or use `--hotkey Ctrl+Print`.
- i3bar only shows icons of an older kind. The hotkey works without a tray, and `snixembed` can translate.
- Settings come from `~/.config/flameshot/flameshot.ini` first and from `~/.config/splat/splat.ini` second, in the same words, so the second one wins. It reads `savePath`, `filenamePattern`, `saveAsFileExtension`, `jpegQuality`, `fontFamily`, `showDesktopNotification`, `disabledTrayIcon`, `drawColor`, `drawThickness`, `drawRectangleSize`, `drawMarkerSize`, `drawFontSize`, `drawCircleCounterSize`, `drawPixelateSize`, `antialiasingPinZoom`, `saveLastRegion`, `savePathFixed` and the hotkey, `TAKE_SCREENSHOT` under `[Shortcuts]` (on Linux `none` for no hotkey; `--hotkey` goes before it). It never writes Flameshot's file. The settings window writes Splat's own file, and leaves its comments and other lines alone. The background program reads it when it starts, each capture reads it anew.
- The Move tool, Ctrl+M, moves the selection from anywhere. The last selection is kept in `splat/region` in the cache folder, for `--last-region`.
- Every key of the selector can be changed, in the settings window (`Hotkeys`, then click one and press the new key) or under `[Shortcuts]` in either file, with Flameshot's names: `TYPE_COPY=Ctrl+Shift+C`. A name with nothing after it means no key. Actions that Flameshot has no name for are `TYPE_SAVE_AS`, `TYPE_BOLD`, `TYPE_ITALIC`, `TYPE_UNDERLINE`, `TYPE_STRIKEOUT`, `TYPE_ALIGN_LEFT`, `TYPE_ALIGN_CENTER` and `TYPE_ALIGN_RIGHT`. On macOS the files say `Ctrl` for Command, `Meta` for Control and `Alt` for Option, as Qt does. A key that a file names goes before another action's default. If a file names one key twice, the first action keeps it and the selector says so on stderr, on macOS in the log. Escape always leaves. `overlay/shortcuts.blood` has the list.
- The settings window opens from the tray icon's menu or with `splat settings`. On Linux it is an X11 window drawn by `apps/shot/form.blood`, with its behaviour in `preferences.blood`. It is a program of its own that ends when it closes. After a change of the hotkey, the icon or the notifications, the waiting program starts itself again in the same process. Its built-in letters are ASCII only: others show as "?" but are kept and saved right.
- Ctrl+S saves at once to the folder. `savePathFixed=false` makes it ask for a name, and Ctrl+Shift+S always does. Ctrl+O and its button save the picture and open it in a program of your choice. On Linux the desktop's own dialogs do this, through xdg-desktop-portal over D-Bus (`apps/shot/portal.blood`). Without a portal the picture goes straight to the folder, and `xdg-open` opens it.
- WebP files are lossless. HEIC is written by macOS, so only there, and takes about 65 MB for a moment for a whole 3456x2234 display, where PNG and WebP take under 6.
- Text styles, before or while typing: Ctrl+B bold, Ctrl+I italic, Ctrl+U underline, Ctrl+Shift+X strikeout (Cmd+Option+X on macOS, where Cmd+Shift+X starts a capture), Ctrl+Shift+L, E and R for left, middle and right. macOS takes the family's own bold or slanted face where there is one. Otherwise, and always on Linux, `typeset/styles.blood` changes the letters.
- Space, a right click on a tool, or the tab at the left edge opens the side panel: size, any colour as a disc or as `#rrggbb`, text styles, the fonts, straight or bent arrows, and the list of annotations, which can be put in another order or deleted there. G picks a colour from the picture with a magnifier.
- In the text tool, Ctrl+V pastes.
- The Pin button, or `--pin`, keeps a picture on the screen. Drag it, zoom with the wheel, turn it with R and L, set its opacity with 1 to 9 and 0, close it with Esc. Right click opens a menu that also copies and saves; the line around the picture then turns green, or red if it failed.

## macOS
For Apple silicon, macOS 15 or later. It was run on one Mac, an M3 Pro with macOS 26.

- `splat` stays in the background and waits for Cmd+Shift+X, or for the key after `--hotkey`. `tools/mac/install.sh [--no-tray] [KEY]` makes `~/Applications/Splat.app` and starts it now and at every login, `uninstall.sh` takes all of it away. The disk image holds the same app, to be dragged into Applications. When somebody opens the app, it runs `tools/mac/open.sh` inside it, which makes the login entry and starts Splat, and offers to put the app into Applications if it lies anywhere else. Only one copy stays, the one that was installed or opened last. Stock Flameshot takes the same key, so quit it first or choose another.
- The waiting program has an icon in the menu bar; `--no-tray` or `disabledTrayIcon=true` leaves it out and saves some memory. Its menu opens the settings window, and so does `splat settings`. The window is a program of its own that ends when it closes, so it costs the waiting program nothing. Apple's window for colours takes up to 200 MB while it opens, so it is only made after a press on "Choose…". `mac/form.blood` draws it, `apps/shot_mac/preferences.blood` has its rows.
- When the app is opened and macOS does not let it see the screen yet, it opens System Settings at the right list and shows a small window beside it with its icon, to be dragged into the list (`mac/guide.blood`, a program of its own). Without that, macOS asks at the first capture. Started from a terminal, the terminal's permission counts. A program without a certificate is known by its content, so each new build has to be allowed again.
- In the selector, Cmd does what Ctrl does on Linux. Accents, Chinese, Japanese and Korean input, and the emoji palette (Ctrl+Cmd+Space) work in the text tool. For pins see `splat --help`.
- Cmd+Shift+S opens the save panel, `savePathFixed=false` makes Cmd+S do so, too. Cmd+O and its button save the picture and open it in a program from a menu. `mac/panel.blood` has both; they run after the selector is gone, in the capture's own process.
- BMP and PPM files have no colour profile, as in stock: Apple's programs refuse a BMP with one. So their colours look slightly different on a wide display; the other kinds are exact.
- When a picture cannot be saved, it goes to `~/Pictures`, to the home folder or to the clipboard, and an alert says why. `~/Library/Logs/Splat.log` keeps that and whatever the waiting program says.
- One selection cannot span several displays: it stays on the one where it began.

Footprint on that Mac with a display of 3456 x 2234, as Activity Monitor counts it:

| | MB |
| --- | --- |
| Waiting for the hotkey, before and after four captures | 3.7 and 4.4 |
| Selecting | 13 to 14 |
| With two long lines | 18 |
| Waiting with the menu bar icon | 8.2 to 9; more than twice as much |
| With text | 20, before the last saving |
| Two small pins, and after a menu, a copy and a save | 9 to 15, and 17.8 |
| Stock Flameshot 13.3.0, waiting | 199, and 267 after 3.5 days |

`tools/mac/build.sh shot_mac OUT` builds it on Linux; `tools/mac/check.sh` installs it and goes through every check on a Mac with somebody at the keyboard.

## Building and testing
Build one program with `blood build replay.main -o replay`. Each script in `tests` says how to run it. `format_oracle.py` needs Pillow, `raster_oracle.py` needs PyQt5, `store_test.py` needs root for a small disk image. `text_test.py` needs uharfbuzz and Pillow with Raqm. `shot_test.py`, `selector_test.py`, `object_test.py`, `writing_test.py`, `key_test.py`, `hang_test.py`, `clip_test.py`, `resident_test.py`, `desk_test.py` and `selector_memory.py` need a running X server. `clip_test.py` also needs the Python package `xxhash`, xclip, PyQt5 and GTK 3. `bus_test.py` and `desk_test.py` need `dbus-daemon` and GLib, `ini_test.py` needs PyQt5. `fake_server_test.py` and `hang_test.py` need root.

`hundred_test.py` measures memory over 100 captures, `pins_memory.py` over 1,000 pins. `handover_model.py` and `pin_model.py` need no display: they walk through every order of events when a picture is handed over. `pins_test.py` takes the name of the window manager that runs and was run with openbox, xfwm4, i3, awesome, bspwm, mutter and KWin.

Typing text needs `libharfbuzz.so.0` 7 or later. Where the system has no library folder, as on NixOS, set `SPLAT_HARFBUZZ` to the file. Everything else works without it.

## Releasing
1. Write the new version into `VERSION`, and into `CFBundleShortVersionString` in `tools/mac/Info.plist`.
2. Build the programs. The names of the files count, because a Mac signature holds its own.

	```sh
	blood build shot.main -o linux/splat
	tools/mac/build.sh shot_mac mac/splat
	```

3. Run `tools/release.sh mac/splat linux/splat dist`. It packs both, makes the disk image, which needs xorriso, hfsprogs and `cargo install apple-codesign`, and writes the version and the checksums into `flake.nix` and `Formula/splat.rb`. `tests/dmg_test.py dist/splat-macos-arm64.dmg` checks that the Finder can find the picture of its window.
4. Commit, tag the commit `v<version>`, push both, and upload everything in `dist` to a GitHub release with that tag.
