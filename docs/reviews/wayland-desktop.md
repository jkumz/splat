# Clipboard, hotkey, background program and pins on Wayland

Review for phase 6. Capture, the selector's window, the wire client and keyboard input are covered elsewhere.
Marks: **[R]** ran here, **[S]** read in source or a specification, **[G]** guess. "Chosen" marks my own limits.
Ran: sway 1.9, labwc 0.7.1 and weston 13 (software renderer), mutter 46.2 and KWin 5.27.11 (OpenGL on the CPU), all headless. Clients were raw Python on the wire, plus the finished `shot` through Xwayland.
Only read: KWin 6, mutter main, Hyprland, niri, COSMIC, river, newer sway, all portals. No real GPU and no GNOME Shell was used.

## Recommendations
1. **Clipboard with data-control** (`ext_data_control_manager_v1`, else `zwlr_data_control_manager_v1`): resident and holder own it as on X11, without focus, surface or serial. Support both names, because KWin 6.5 dropped the old one.
2. **When a program that owns the clipboard quits, it passes on its Wayland connection**, not a new claim. The new program goes on serving the same source. This replaces the X11 timestamp and leaves no gap and no race [R].
3. **GNOME has no data-control.** The selector claims with `wl_data_device` while it still has the focus, serves mutter's own copy, and exits. Mutter then keeps the picture, so none of our programs stays [R].
4. **Success means:** a `selection` event for our own offer came back, and no `cancelled`, before the answer to `wl_display.sync`. Two compositor families refuse a claim silently.
5. **Hotkey:** the desktop's settings run `shot gui`. No portal in phase 6. The resident is therefore optional on Wayland; it still gives tray icon and notifications.
6. **Finding each other:** one lock file per display in `XDG_RUNTIME_DIR`, never deleted, with one locked byte and one random socket name each for resident, selector and pins.
7. **Pins on sway, Hyprland, KWin, labwc, niri, COSMIC, river:** one transparent layer surface per monitor that never moves, each pin a subsurface of it. Dragging was exact on all three compositors tried. Moving a layer surface by its margins ran away on sway.
8. **Pins on GNOME:** the finished X11 pin program through Xwayland. Place, on top, focus and drag worked unchanged [R].
9. **Pin memory:** draw once at the original size into a memfd, let the compositor zoom and turn, and discard our pixels after `wl_buffer.release`. Never before it. Never put this buffer in a file on the disk, because it is not encrypted.
10. Do the clipboard and the lock file first, then GNOME pins (almost no new code), then native pins.

## 1. Clipboard
### Who offers what
| Compositor | wlr-data-control | ext-data-control | Evidence |
| --- | --- | --- | --- |
| sway | 1.9 to 1.12 | from 1.11 | 1.9 [R], tags [S] |
| labwc | 0.7.1 to 0.9 | from 0.9.0 | 0.7.1 [R], tags [S] |
| KWin | 5.27 to 6.4 | from 6.4; **the only one from 6.5** | 5.27 [R], tags [S] |
| Hyprland | yes | 0.51 has it, 0.50 does not | tags [S] |
| niri | yes | in 25.02, not in 0.1.10.1 | tags [S] |
| river | yes | 0.4.0 has it, 0.3.9 does not | tags [S] |
| COSMIC | yes | in 1.0.0, not in beta 1 | tags [S] |
| mutter (GNOME); weston 13 | no | no, also not on mutter's main in December 2026 | 46.2, weston [R], main [S] |

- Both protocols have the same requests and events in the same order [R, compared by program]. One code path with two interface names is enough.
- Sandboxed programs do not get data-control on KWin and COSMIC [S]. Then use the GNOME path.

### Ways to own it
| Way | For | Against | Fits |
| --- | --- | --- | --- |
| data-control in resident or holder | No focus, no serial. Works for `full -c` too | Not on GNOME | **Yes, first choice** |
| `wl_data_device` from the selector | Works everywhere, the selector has focus and a serial anyway | The claim must come before the surface goes | **Yes, for `gui` on GNOME** |
| 1x1 window that takes the focus | What `wl-copy` does [S]. On mutter 46 it got the focus 2 to 15 ms after mapping [R] | The user's program loses the focus for a moment. GNOME Shell may refuse it [G] | For `full -c` and `screen -c` on GNOME |
| Our X11 owner through Xwayland | Existing code. `shot hold` claimed on mutter without focus, a Wayland program read the exact PNG [R] | Starts Xwayland if it does not run (13 MiB private, 63 MiB in all [R]) | Fallback for the row above |

Stock Flameshot uses KGuiAddons (data-control) if built with it. On GNOME it keeps the capture window alive until the data was fetched [S: `capturewidget.cpp`, `screenshotsaver.cpp`]. `wl-copy` forks and stays until `cancelled` [S].

### Requests, data-control
1. `get_registry`, `sync`. Bind the manager (version 1) and `wl_seat`.
2. `manager.get_data_device(seat)`, `manager.create_data_source`, `source.offer("image/png")`, `device.set_selection(source)`, `sync`.
3. Read until `done`. Seen on sway, labwc and KWin: `data_offer`, `offer`, `selection`, `done` [R]. A `selection` with an offer and no `cancelled` for this source means `OWNED`.
4. Destroy the offer, the device and the manager. **The source lives on** and we then get only `send` and `cancelled` [R on all three]. If the device stays, every copy and every text selection of the user wakes us with a new offer to destroy.
5. A new picture: new device, new source, `set_selection`. The old source gets `cancelled` [R]. Drop its file after its last transfer, as on X11.

### Requests, GNOME
1. Write and check the encrypted PNG first, while the selector's surface is still mapped. Claiming earlier would destroy the old picture before the new one is complete (CLIP-1).
2. `wl_data_device_manager.create_data_source`, `offer`, `wl_data_device.set_selection(source, serial)`, `sync`. The serial is that of the key press or click that said "copy".
3. Mutter's clipboard manager reads at once: its `send` arrived **before** `done` [R]. Serve every transfer that started before `done`, to the end.
4. Destroy the surface. The selection stays [R]. Exit. Mutter offers its copy from then on; a later program read all 25 MB [R].
- Mutter keeps that copy in its memory in any case, up to 200 MB [S]. Staying alive would save nothing.
- If no `send` came before `done`, or it failed, continue as a holder on the same connection until `cancelled`.
- Whether the selector may already look closed (a transparent buffer) while it waits for the encoder, with the focus kept, was not tried. [G] It should.

### Refusals
| Mistake | mutter 46 | sway, labwc | KWin 5.27 | niri, COSMIC |
| --- | --- | --- | --- | --- |
| No focus | `cancelled` [R] | **silent** [R] | `cancelled` for an old serial [R]; focus not checked [S] | **silent** [S] |
| Serial older than the last claim | **silent** [R] | **silent** [S] | `cancelled` [S] | no check [S] |

### Passing the clipboard on
The connection is a socket, so `SCM_RIGHTS` can carry it. One process claimed, sent its connection to another and ended. A paste of 25 MB from the second was exact on sway, labwc and KWin; on mutter the same worked inside one process with a second descriptor [R]. The next copy gave `cancelled` as usual.
- Before sending: `sync`, all events handled, no byte and no descriptor left over, then never read or write again.
- The message needs, besides today's fields: the connection, the source's number and interface, and the next free object number. So this one kind carries two descriptors.
- Transfers that already run stay with the old process until they end, as today.
- The picture must be on a connection of its own. The resident must not use that connection for anything else.

**Replacing an older picture.** Data-control has no time and no serial; the last claim wins. With recommendation 2 nobody claims a second time for the same picture, so an old one cannot come back. One case remains, as on X11: a capture that timed out after 2 s starts a holder, and a slow resident claims too. Both have the same picture, and the loser gets `cancelled`.

### Sending
| Fact | Evidence |
| --- | --- |
| The pipe can be blocking (`wl-paste` on sway) or non-blocking (mutter) | [R] `EAGAIN` on the first full pipe |
| `poll`, then at most 4,096 bytes (`PIPE_BUF`): does not block with one writer, needs no change of flags | [R]; KGuiAddons does it [S] |
| 25 MB in 4,096-byte steps: 19 to 36 ms. In 16 KiB non-blocking steps: 13 to 25 ms | [R] |
| **A reader cannot see that we stopped early.** We sent 1,000,000 of 2,000,004 bytes and died; mutter kept the cut picture and gave it to later readers | [R] |

1. Ignore `SIGPIPE`. `EPIPE`, `POLLERR` or `POLLHUP` ends that transfer only.
2. One 16 KiB page buffer for all. A slot holds only descriptor, picture and offset. Decrypt the page again on each wake.
3. If the descriptor is not a pipe, set it non-blocking first.
4. Serve every ready slot one step per round, so that a fast reader does not hold up others.
5. Another type than `image/png`, or no free slot: close at once. The reader sees 0 bytes.
6. **EXP-2 is weaker here:** "exact or a clean failure" becomes "exact, or cut before `IEND`". To make cuts rare, check the tags of all pages once before claiming.
- **Types:** `image/png` only. On GNOME text ranks above PNG [S], so never offer both.
- **Klipper** stores no pictures unless told to or marked `x-kde-force-image-copy` [S]. Stock sets the mark; leave it out. Primary selection: no, as on X11.
- **Xwayland:** an X11 program with the focus read our 25 MB in 84 ms on sway. Without the focus it got nothing [R]; wlroots refuses on purpose [S]. That is not our fault to fix.
- **KWin sends `cancelled` twice** and also after we destroyed the source [R]. Ignore events for objects that are gone.

## 2. Hotkey
| Way | Where | For | Against |
| --- | --- | --- | --- |
| **Desktop runs `shot gui`** | everywhere | No code, no idle program, no prompt | The user sets it up once |
| Portal `GlobalShortcuts` | KDE from 5.27, GNOME from 48, Hyprland [S: tags]. Not wlr, not COSMIC | Works with a resident | Below |
| KGlobalAccel over D-Bus | KDE | No prompt | Own argument types, needs the resident |
| `.desktop` file with `X-KDE-Shortcuts` | KDE | KDE starts us, with an activation token [S] | Needs an installed file. Spectacle has Print |

**The portal, for later.** `CreateSession` gives a request whose `Response` signal carries the session (as a string, a known mistake of the interface). Then `BindShortcuts` once per session with a name, a description and `preferred_trigger`; the desktop shows a dialog. Then `Activated` signals, with `activation_token` where the backend gives one [S].
- **App id:** GNOME drops requests with an empty id [S: `cc-global-shortcuts-provider.c`]. A program outside a sandbox gets one from its systemd unit name `app-...`, or from portal 1.20 on through `org.freedesktop.host.portal.Registry.Register`, called once before any other portal call [S]. The id must match an installed `.desktop` file.
- KDE without an id uses a name made for this session [S], so the dialog would come at each start.
- On Hyprland the portal only registers a name. The user must still write a `bind` line [S], which could run `shot gui` directly.

**What to tell users** (menu wording from memory [G]; check it before it goes into the README)

| Desktop | Setting |
| --- | --- |
| sway | `bindsym Print exec shot gui` |
| Hyprland | `bind = , Print, exec, shot gui` |
| niri | `Print { spawn "shot" "gui"; }`, replacing its own screenshot line |
| river 0.3, labwc | `riverctl map normal None Print spawn 'shot gui'`; in labwc a `keybind` with an `Execute` action |
| KDE | System Settings, Shortcuts, add a command `shot gui`. Take Print from Spectacle first |
| GNOME | Settings, Keyboard, Custom Shortcuts. Free Print from "Take a screenshot interactively" first |
| COSMIC | Settings, Keyboard, Custom shortcuts |

**Is the resident needed?** On data-control compositors a holder of about its size runs only while a picture is on the clipboard. On GNOME nothing runs at all. Without a resident two things are missing: the tray icon, and notices that stay in GNOME (it removes them when the sender leaves the bus, see `tray.md`). On a Wayland session `shot` without arguments should not look for a hotkey, and should say once in its log how to bind one.

## 3. Finding each other
| Option | For | Against |
| --- | --- | --- |
| Fixed abstract name per display | The kernel frees it, no file | Anybody can take a known name first, also from a sandbox with network access |
| Socket file in `XDG_RUNTIME_DIR` | Folder is private | Stale files; removing one races with a new owner |
| D-Bus name | Freed by the bus | One per user, not per display. Stock may own it. Copying would need the bus |
| **Lock file plus random abstract name** | The kernel frees the lock with its holder. The name cannot be guessed. Nothing is ever deleted | Needs the runtime folder. Without it: no resident, always a holder |

**The file.** `$XDG_RUNTIME_DIR/shot-<name>.lock`. `<name>` is the last part of the path that `getpeername` gives for the Wayland connection. That is the same however `WAYLAND_DISPLAY` was written [R]. If it is empty (a connection inherited through `WAYLAND_SOCKET`), work without a resident.
- Open with `O_CREAT | O_CLOEXEC | O_NOFOLLOW`, mode 01600. The specification lets old files be cleaned up unless the sticky bit is set [G, from memory].
- Lock with `F_OFD_SETLK`, one byte each: 0 resident, 1 selector, 2 pins. Three slots of 38 bytes hold the socket names.
- After locking, compare `fstat` with `stat` of the path; if they differ the file was removed, so open again, at most 3 times. The owner listens first, locks, then writes its name. Readers ask with `F_OFD_GETLK`, read the name, connect, and check the user with `SO_PEERCRED`.
- A stale or half-written name gives `ECONNREFUSED`. That means "nobody", and the known way goes on: start a holder, or a pin program without a door.

300 rounds of 8 programs started at once, then killed: always one winner, reachable, the lock free afterwards, and never an answer from the old name [R].

| Promise | How it holds |
| --- | --- |
| CAP-2, one selector | Byte 1, held from before the first surface until a `sync` after its removal, released before the PNG is made |
| CAP-3, next press works | The kernel drops the lock at any end. A **stopped** selector keeps it: the resident kills it as today. Without a resident the selector's own time limit must do it |
| CLIP-1, CLIP-2 | Sections above; `OWNED` only after the check |
| PIN-1 | Same messages and the same `shutdown` before a second try. `pin_model.py` stays valid with "display" read as "lock file" |
| Single instance | Byte 0. No lock: "already running", exit |

- `fork` shares the lock. Children must get none of these descriptors, so `O_CLOEXEC` on each. Do not use old `F_SETLK`: closing any descriptor of the file would drop the lock.
- A GNOME session has both displays. Decide by `WAYLAND_DISPLAY` first, in one place, and use the lock file for **all** meetings there, also for the pins that run through Xwayland. Two meeting points would mean two residents.
- The resident needs one idle Wayland connection to learn that the session ended. No surface and no memory of note.
- The resident must not keep an X11 connection on GNOME. That would keep Xwayland alive all day.

## 4. Tray, notifications, activation tokens
- Both are D-Bus only and work unchanged. `tray.md` ran them under headless sway (Waybar, swaybar, mako) and headless GNOME 46.
- A resident started by D-Bus or systemd may lack `WAYLAND_DISPLAY`. Exit with a clear message. The README should name `dbus-update-activation-environment --systemd WAYLAND_DISPLAY`.
- KDE and GNOME call `ProvideXdgActivationToken` before a click [R in `tray.md`]. Keep the last one, at most 256 bytes (chosen), for 5 s, and give it to the child as `XDG_ACTIVATION_TOKEN`. The child's environment is laid out at start, so reserve the space.
- The child reads and removes the variable, and calls `xdg_activation_v1.activate(token, surface)` before the first commit with a buffer.
- A layer surface with exclusive keyboard needs no token. An ordinary window on mutter 46 got the focus without one [R]. So tokens are useful on GNOME only, and a missing one must never be an error.

## 5. Pins
### Kind of window
| | Place | On top | Drag | Focus | Fits |
| --- | --- | --- | --- | --- | --- |
| Layer surface of the pin's size, moved by margins | yes | yes | **Unreliable**, below | on click | No |
| **Transparent layer surface over the monitor, pins as subsurfaces** | yes | yes | exact [R] | on click | **Yes** |
| `xdg_toplevel` | no | no | `move` by the compositor | takes it when it opens [R on mutter] | Last resort |
| **X11 window through Xwayland, mutter** | exact [R] | `ABOVE` accepted [R] | 200,100 px asked, 200,100 px moved [R] | typing undisturbed until the click [R] | **Yes, on GNOME** |
| The same on sway 1.9 | **centred instead** [R] | no | not tried | not taken [R] | No |

**Why not margins.** In sway 1.9, coordinates during a press count from where the surface was at the press. The usual rule (margin plus pointer minus hold) then ran off to 123,154 px for a target of 950 px [R; S: `seatop_down.c`]. Other compositors count from the current place, and a client cannot tell which it has. With a surface that never moves the question does not arise: 401 of 401 moves were right on sway, labwc and KWin [R].

### Requests, layer shell
1. Per monitor: `create_surface`, `get_layer_surface(surface, output, top, "flameshot-pins")`, all four anchors, size 0x0, exclusive zone -1, keyboard `none`, **empty input region**, `commit`. Wait for `configure`, `ack_configure`.
2. Attach one transparent 1x1 buffer and stretch it with `wp_viewport.set_destination` to the monitor's size. 4 bytes instead of 8 or 32 MiB.
3. Per pin: subsurface, `set_desync`, empty input region, buffer, viewport with the shown size. The line is four more subsurfaces that share one 1x1 buffer [R]. One surface behind the picture would shine through a see-through pin.
4. Input region of the parent: the union of all pins. A click beside a pin did not reach us [R].
5. Move: `subsurface.set_position`, new input region, commit of the **parent**. At most one move per frame.
6. Raise: `subsurface.place_above`.
7. A pin over the edge appears on both monitors with the same buffer. During a drag the first monitor's surface keeps the pointer; add the monitor's place to its coordinates.

### Focus (PIN-4)
| Keyboard mode | sway 1.9 | labwc 0.7.1 | KWin 5.27 | niri |
| --- | --- | --- | --- | --- |
| `on_demand` when mapped | not taken | **taken** | **taken** | **taken** [S] |
| `none`, then `on_demand` at the press | focus with the *next* click | focus at once | focus at once | expected at once [G] |
| `none` | never | never | on click anyway | never [S] |
| `exclusive` at the press, then `on_demand` | focus lost again | works | not tried | not tried |

All [R] unless marked. **Rule:** map with `none`, set `on_demand` at a press on a pin. If `enter` follows without another click, go back to `none` on `leave`. If not (sway), leave it at `on_demand`. On sway the first click then drags but gives no keys. Every pin can still be closed from the menu. All pins share one focus; the last clicked one gets the keys.

### Zoom, turn, opacity, menu
- **Zoom** with `set_destination`, **turn** with `set_buffer_transform`: no new pixels, correct on sway [R]. Both belong in one commit. `buffer_scale` stays 1.
- The compositor's filter is simpler than ours, and shrinking a lot will shimmer [G]. `antialiasingPinZoom` cannot be honoured.
- If shrinking looks bad, draw a buffer in the shown size about 300 ms after the last wheel tick. It costs a second picture for a moment.
- **Fractional scale:** `wp_fractional_scale_v1` gives the scale. A pin shows captured pixels one to one if its destination is the size divided by the scale. Position it on whole physical pixels where possible, else it is blurred.
- **Opacity:** `wp_alpha_modifier_v1` in KWin from 6.2, sway from 1.10, labwc from 0.9, Hyprland [S: tags]. niri 25.08 has none [S]. Without it, draw again with premultiplied pixels from the encrypted file.
- **Menu:** `xdg_popup` through `zwlr_layer_surface_v1.get_popup`, with `grab(seat, serial)` before the first commit. A click elsewhere gave `popup_done` on sway and labwc, on sway twice [R]. A second layer surface would not notice clicks elsewhere.

### Memory
One picture is 7.9 MiB at 1920x1080 and 31.6 MiB at 3840x2160. Measured with one buffer of that size [R]:

| Compositor | `release` | Its own copy | Our copy after `release` and discard |
| --- | --- | --- | --- |
| mutter 46, OpenGL | 14 ms, 54 ms at 4K | 8.0, 31.7 MiB | **0** |
| KWin 5.27, OpenGL | never while shown | 7.9, 31.6 MiB | must stay: 7.9, 31.6 MiB |
| sway, labwc, weston, software | never while shown | none, it uses ours | must stay |
| sway, labwc with OpenGL | at the commit [S] | one | 0 |
| Hyprland | at the commit [S] | one | 0 |
| niri, COSMIC (Smithay), KWin main | with the next buffer [S] | one | must stay |

- **Discard** with `fallocate(PUNCH_HOLE)` on the memfd after `release`. Do not shorten the file: that makes the compositor's read fail and would end our connection [G]. Discarding *before* `release` showed a wrong picture after the next repaint on sway and labwc [R].
- After `release` the compositor may not read our pixels again. Moving, zooming and turning attach nothing, so nothing has to be drawn again. No compositor was available that both releases early and lets us read the screen, so this rests on the protocol [S].
- **A file on the disk instead of a memfd:** the kernel could write it out without swap, but the pixels are plain and would reach the disk. That breaks PRIV-1. A memfd can still go to swap.
- A memfd does not count as private memory. `pins_memory.py` must also count its blocks (`st_blocks`), or MEM-3 would look better than it is.
- **GNOME through Xwayland, one 1080p pin:** pin program 464 KiB, Xwayland +7.9 MiB, mutter +8.1 MiB [R]. Without another X11 program add Xwayland itself, about 13 MiB private.
- MEM-4 ("the display holds no picture") cannot be kept on Wayland. Say so in the plan.

| One pin of the whole screen | X11 with compositor | GNOME | sway or Hyprland, GPU | KDE, niri, COSMIC |
| --- | --- | --- | --- | --- |
| 1080p, ours + theirs | 0.5 + 8 MiB | 0.5 + 16 MiB | about 0.5 + 8 MiB | about 8.5 + 8 MiB |
| 4K | 0.5 + 32 MiB [G] | 0.5 + 64 MiB [G] | about 0.5 + 32 MiB | about 32 + 32 MiB |

The two right columns are sums of measured parts and source reading, not runs.

## Limits to set (chosen, unless known)
| What | Limit |
| --- | --- |
| Transfers at once; without progress | 8; 10 s, as on X11 |
| Wait for `done` after a claim; GNOME's copy | 2 s; 10 s without progress |
| Offers of others kept | 0, destroy at once; at most 64 types read each |
| Monitors with pins; surfaces | 8; 32 pins x 5 per monitor |
| All shared pixels together | 256 MiB. Above: refuse the pin and save the file, as today |
| Activation token | 256 bytes, 5 s, used once |

## Leave out
Portal hotkey, KGlobalAccel, portal clipboard, primary selection, more types, pins as `xdg_toplevel` (without Xwayland, `--pin` saves a file and exits with 1), our scaler for native pins, udmabuf, Plasma's own shell protocol.

## Fallback by desktop
| Desktop | Clipboard | Hotkey | Pins |
| --- | --- | --- | --- |
| sway, labwc, river, Hyprland, niri, COSMIC | data-control | compositor settings | layer shell |
| KDE 5.27, 6 | data-control, either name | System Settings | layer shell |
| GNOME | focus claim, mutter keeps it. `full -c`: 1x1 window, else X11 owner | GNOME Settings | X11 pins through Xwayland; without it save a file |
| weston and others with neither | focus claim, then a holder until `cancelled` | their settings | none, or X11 if present |

Choose by the globals and `DISPLAY`, never by the desktop's name.

## Test plan
Run headless: sway, labwc, KWin, mutter. KWin needs a copy of its program without file capabilities, still named `kwin_wayland`. Input: virtual pointer and keyboard on sway and labwc, `org_kde_kwin_fake_input` with `KWIN_WAYLAND_NO_PERMISSION_CHECKS=1`, `org.gnome.Mutter.RemoteDesktop` on mutter.

| Test | Bug to plant |
| --- | --- |
| `wl-paste` at 0, 1, 4,095, 4,096, 4,097, 65,536 bytes and 25 MB | last partial page dropped |
| Pipes blocking and non-blocking, reader that stops, closes early, 9 at once | write 64 KiB to a blocking pipe; `SIGPIPE` not ignored |
| Claim without focus and with an old serial | treat "no `cancelled`" as success |
| Copy, then `wl-copy` at random times while the resident quits | holder claims again instead of taking the connection |
| Connection handed over with an unread event | one event left in the old buffer |
| mutter: end at each step of the claim, then paste | exit before the transfer that started before `done` ends |
| Lock file: 8 starts, kill, stop, file removed, junk in the name slot | lock without `O_CLOEXEC`; name written before listening |
| Drag 400 random moves on three compositors, end place compared | margins instead of a fixed parent |
| Typing in another program while a pin opens | `on_demand` at mapping |
| Discard, then cover and uncover the pin, compare the screen | discard without waiting for `release` |
| Memory with 1 and 32 pins: `smaps_rollup` and `st_blocks` | buffer kept after `release` |
| Monitor removed while pins are on it | `closed` ignored |
| `handover_model.py` with "connection moves" instead of "claim with a time" | both programs read the connection |

## Not checked
- Real GPUs, GNOME Shell with its own focus rules and clipboard extensions, GNOME 47 and later, Plasma 6, Hyprland, niri, COSMIC, river: read only.
- **The cost of a transparent surface over the whole monitor.** It may stop direct output of full-screen games and videos while a pin exists. Any layer surface may do so. Measure on hardware before settling.
- X11 pins on a scaled GNOME: probably too large and blurred at 200% [G]. Two monitors, touch, two seats.
- `shot` through Xwayland on KWin: Xwayland crashed at its start here.
- The portal was read, not run. The versions here (portal 1.18, GNOME backend 46) are too old.

## Sources
Compositors at the tags named above and their main branches of December 2026, from the projects' GitHub repositories: `swaywm/sway`, `labwc/labwc`, `KDE/kwin`, `GNOME/mutter`, `hyprwm/Hyprland`, `YaLTeR/niri`, `Smithay/smithay`, `pop-os/cosmic-comp`, `riverwm/river`. wlroots 0.17.1 and mutter 46.2 from Ubuntu's source archive. Portals: `flatpak/xdg-desktop-portal` and the KDE, GNOME, Hyprland, wlr and COSMIC backends; `GNOME/gnome-control-center`. Others: `bugaevc/wl-clipboard`, `KDE/kguiaddons`, `KDE/kglobalacceld`, `KDE/plasma-workspace`, Flameshot 15. Protocol files from `wayland-protocols` 1.45.
Probes, temporary: `/tmp/p6/desk/exp` (`handover.py`, `nodev.py`, `confirm.py`, `gn.py`, `trunc.py`, `drag.py`, `drag2.py`, `pinbuf.py`, `view.py`, `lock.py`, `pipe.c`).
