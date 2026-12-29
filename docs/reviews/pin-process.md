# Pinned pictures: which process owns them, and how they live and die

Marks: **[R]** ran here (Xvfb, kernel 6.18, Blood 0.0.26, glibc), **[S]** read in source, **[G]** guess or arithmetic. "Chosen" marks my own limits. Memory is private dirty from `smaps_rollup` unless it says otherwise. The pin programs are throwaway Blood prototypes, not finished pins.

## Decisions
1. **One extra process for all pins of a display, `shot pins`.** The first pin starts it, the last one ends it. It is the same program file. The resident never holds a pin, and nothing changes for people who do not pin.
2. **It is found like the resident:** it owns the X selection `_SHOT_PINS`, with a random abstract socket name as a property. If nobody owns it, the capture starts one, as it starts `shot hold` today.
3. **Sent:** one packet with place, size and key, plus one file of raw pixels in encrypted pages. One page is one tile of 64x64 pixels (16,384 bytes). No PNG: we would need a decoder.
4. **The answer comes after the window is mapped and the server confirmed it.** A capture that gives up does `shutdown(SHUT_RD)`, then looks once more. The pin process removes the window if it cannot deliver its answer. So exit 0 always means exactly one pin.
5. **Copy and save from a pin:** the pin process passes the file to a short-lived `shot pack`, which makes the PNG and uses the existing copy and save code. It needs about 0.5 to 1.5 MB for at most 0.2 s.
6. **Pins outlive the resident.** Stock closes them on Quit; we do not. They end with Esc, close, the display, or a signal. Nothing is restored after a restart.
7. **Ordinary managed windows, never override-redirect, never raising themselves.** Screen lockers then stay on top.
8. **At most 32 pins (chosen).** The 33rd is refused in words, and the picture is saved to a file instead.
9. `--pin` on `gui` and `screen`. Stock has no `full --pin` [S]; leave it out.

## What stock does [S]
| Question | Answer | Where |
|---|---|---|
| Owner | The daemon. Every pin is a widget in its list | `flameshotdaemon.cpp` `attachPin` |
| Handover | `QDataStream` bytes over D-Bus: pixmap, rectangle, scale | `createPin` |
| No daemon | D-Bus starts it from its service file | `data/dbus` |
| Failure | `call()` ignores the reply. The capture still exits 0 | `flameshotdaemon.cpp:472` |
| Quit in the tray | `QCoreApplication::quit`: pins and clipboard are gone | `trayicon.cpp:177` |
| Options | `--pin` on `gui` and `screen`, not on `full` | `main.cpp:437-460` |
| Order of tasks | Geometry, raw, save, copy, pin. All that were asked for | `flameshot.cpp` `exportCapture` |
| Pin button | Closes the selector and adds "pin" to the tasks from the command line | `pintool.cpp` `pressed` |
| Copy, save in the pin's menu | Encodes in the daemon. Save hides the pin while the file dialog is open | `pinwidget.cpp` |
| Keys | Esc, Ctrl+Q (setting), 0 to 9 for opacity | `pinwidget.cpp` |

Other tools: Deepin's recorder has a **separate process for all pins**, `deepin-pin-screenshots`, started over D-Bus [S: `src/pin_screenshots`]. ksnip keeps pins in its main process [S: `PinWindowHandler`].

## 1. Who owns a pin
### Measured
| What | Private | Outside `smaps` |
|---|---|---|
| Resident, no pins | 416 KiB | |
| `shot hold` | 268 | page tables 61, stack 16, slab 9, server 6 |
| Pin process, 1 pin of 100x100 | 228 | page tables 53, stack 16, slab about 10, server 14 |
| The same, 10 pins / 40 pins | 228 / 236 | server: no measurable growth |
| The same, 1 pin of 800x600 / 3840x2160 | 232 / 232 | |
| Resident with 1 / 16 pins, own X connection and page buffers | 508 / 512 | not measured |

All [R]. "Outside" is the change of `/proc/meminfo` and of Xvfb's private memory over 40 processes, per process. **A pin process costs about 325 KiB in total, a further pin about 0.2 KiB in it.**

The picture costs more than the process:

| | Per 800x600 pin | Per 3840x2160 pin |
|---|---|---|
| Server memory, no compositor | 0 to 7 KiB [R] | 0 [R] |
| Server memory, with a compositor (picom) | **1,881 KiB** [R], width x height x 4 | 32 MiB [G] |
| A pixmap of our own on top | as much again [G] | as much again [G] |
| Encrypted file | 1.9 MB on disk, cached pages can be dropped | 33 MB |

So draw from the file on `Expose`, tile by tile, and keep no pixmap. A full redraw took 2 ms of CPU at 800x600 and 27 ms at 4K, decryption included [R].

### Options
| | A. In the resident | B. One process per pin | **C. One for all pins** | D. The capture becomes the pin |
|---|---|---|---|---|
| Memory, no pins | +92 KiB **always** [R], about 45 if buffers are shared [G] | 0 | **0** | 0 |
| 1 pin / 5 pins | +92 / +93 | 325 / 1,625 | **325 / 326** | by `exec`: as B. By `fork` or staying: keeps the capture's memory |
| Bug or failed assertion | Hotkey, tray, clipboard and pins gone | One pin gone | All pins gone, the rest works | One pin gone |
| `xkill` on a pin | Own connection: all pins. Shared: the **resident exits 1** [R] | One pin | All pins [R: 3 of 3 gone] | One pin |
| No resident | Needs a second host anyway | Works | Works, the same path | Works |
| Resident quits, upgrades | Pins lost, or handed over with more code | Stay | Stay | Stay |
| X connections | 0 or 1 | 1 per pin | 1 | 1 per pin |
| Slow redraw delays a paste | Yes: 27 ms at 4K, and one program allows 10 ms (`clipboard.md`) | No | No | No |
| Code | Second loop and door in the resident, and a fallback | Least: no search, no door | Search and door as the resident has, own loop | As B |

**Why C and not A**, although A is smaller while a pin is open: A costs its 92 KiB all day, C costs 325 KiB only while something is pinned. C is cheaper overall unless pins are open more than 28% of the time (14% with shared buffers) [G, from the measured numbers]. Taking A's memory only when needed would break MEM-1. A on the resident's own connection costs almost nothing, but then a click with `xkill` ends the hotkey and the clipboard.

**Why not B or D:** simplest and best isolated, and equal at one pin. Five pins cost 1.3 MB more. If C's door proves troublesome, B is the way back: it is C without the door.

**If two pin processes start at once**, the loser of the selection keeps its pin and simply has no door. That costs 325 KiB for a while, and needs no retry.

### Inside the pin process
- Taken at start: X buffers 40 KiB, one sealed and one plain page (32), one tile (16), a table of 32 entries: window, file, key, place, size, 2 bits of rotation, opacity. Nothing is allocated later. Share one `Sealer` through `restart(key)`: the prototype does.
- The X event queue (1,024 entries, 32 KiB) can be much smaller here.
- Draw a limited number of tiles per turn, so a 4K redraw does not delay a move or a key.
- `WM_DELETE_WINDOW` must be supported. Without it window managers kill the whole connection. With it only one pin closed under Openbox [R].

## 2. The handover
### What is sent
| | Raw tiles, encrypted file | PNG, encrypted file | Pixels in server memory |
|---|---|---|---|
| Show, redraw | Any part, directly | Needs a decoder, from the start each time | Copy in the server |
| Memory | Page cache, can be dropped | as raw | width x height x 4 for good, twice with a compositor |
| Copy, save | Encode when asked | Ready | Read back, encode |
| Rotate | Swap tiles, then pixels in a tile | Needs everything decoded | Server work |
| Disk | 4 bytes per pixel | 0.1 to 3 | None |
| **Verdict** | **Take** | No | No |

Writing 4K takes little: making, sealing and mapping a 4K pin took 32 ms in all, 800x600 9 ms [R].

### Who does what
1. The capture closes its display connection, as today. It writes `-r`, `-p` and `-c` first, then the pin: stock's order, and the asked-for file is then safe.
2. It opens a private file as `open_private` does, and **reserves the full size with `fallocate`**. The size is known, unlike with a PNG. A full disk is noticed before anything is written [R: 8 MB refused at once on a 3 MB disk], so the next folder can be tried: cache, `/var/tmp`, then `TMPDIR`. A file system without `fallocate` skips this step.
3. It writes the tiles with a fresh key, then sends one packet: kind `Pin`, x, y, width, height, key, one descriptor.
4. The pin process checks user, version, sizes (1 to 16,384 each, at most 256 MiB: chosen) and that the file has exactly the expected size. It maps the window, waits for the server, answers `Y`, or `N` with a reason: full, bad packet, display refused.
5. No pin process, no answer in 2 s, or a broken connection: start one through a socket pair, wait up to 10 s. A refusal because of the limit does **not** start another.
6. If that fails too: save the picture as a normal file and exit 1, as `NotCopied` does today.

`clip.PICTURE_SIZE_MAX` (64 MiB) is too small here: an 8K screen needs 127 MiB raw. Pins need their own limit.

### The late answer
For the clipboard a late answer is harmless, because the later owner wins. **For pins it would show two windows, or show one after we reported failure.** Rule: the capture calls `shutdown(SHUT_RD)`, then reads once without waiting. The pin process treats a failed send as "nobody wants this" and removes the window.
- Real sockets, giving up and answering within 60 us of each other: 6,000 rounds, 1,923 times both said yes, 4,077 times both said no, **0 disagreements** [R: `sd2.py`].
- A model of all orders with slow, refusing, ending and dying hosts and a killed capture: 313 states, always one pin after exit 0 and none after a failure. It finds both planted faults, no `shutdown` and keeping the pin after a failed answer [R: `model.py`].

### Options together
| Options | Result | Standard output |
|---|---|---|
| `--pin` | Pin only, no file | nothing |
| `--pin -c` | Copy, then pin | nothing |
| `--pin -p PATH` | File, then pin | the path |
| `--pin -r` | PNG to output, then pin | the PNG |
| `--pin -g` (gui) | Pin | the geometry |
| `gui --pin`, then Copy or Save | That, and the pin, as stock | as usual |
| `gui -c`, then the Pin button | Copy and pin, as stock | nothing |
| `full --pin` | Refused as a wrong option | |

Every task runs even if an earlier one failed. Exit codes stay: 0 everything asked for was done, 1 something was not, 2 cancelled, 3 a selector is open. The message names what failed and where the picture is.

## 3. Lifetime
| Question | Choice | Reason |
|---|---|---|
| Survive the resident quitting | **Yes** | Costs nothing with C. A pin may be the only copy, and restarts and upgrades should not remove it. Each pin closes with Esc |
| Survive the end of the session | No | It ends when the display connection ends. Ignoring SIGHUP would be wrong |
| Come back after a restart | No | Needs readable or keyed files on disk. Stock does not |
| Handle SIGTERM, SIGHUP, SIGINT | Leave the defaults | Nothing to tidy: the file has no name, the server drops windows and selection |
| Suspend | Nothing | The file and the key stay; a server that lost pixels sends `Expose` |
| Limit | 32 (chosen) | Bounds the table. With a compositor the server is the real cost |
| OOM score | Leave it | A pin process has the same score as the resident [R: 666 for a program this small]. The pixels are counted in the server |

**At the limit:** "32 pins are open. Close one first. The picture is in PATH." On standard error, and as a notification if the resident started the capture.

**Screen lock.** With Openbox, xfwm4, KWin and Mutter, a covering override-redirect window hid the old pin, and a pin that opened *while locked* also stayed hidden [R: `lock.py`]. i3lock also raises itself when something covers it [S: `i3lock.c:534`]. KDE and GNOME lock inside their own compositors [G]. Three rules follow: no override-redirect, no `raise` in answer to being covered, and no notification that contains the picture. i3 was not checked: my probe did not find the window there.

**Service managers.** If the resident runs as a systemd user service, its children are in its group, and stopping the service ends the pins too [G]. `shot hold` has the same limit today. Say so in the README. `KillMode=process` in the unit avoids it.

## 4. Copy and save from a pin
| | In the pin process | In the resident | **A child, `shot pack`** | PNG made beforehand |
|---|---|---|---|---|
| Memory | Encoder stays, about 0.3 MB [G] | the same, always | Gone after use | A second file per pin |
| Blocks windows | 0.2 s at 4K | Hotkey and pastes too | No | No |
| Wrong after rotating | No | No | No | **Yes** |
| New code | Little | Breaks the rule "no pixels in the resident" | One start, one packet | Write twice |

Measured encoder runs, whole capture process, peak anonymous memory [R]:

| | Peak | Time, start to end |
|---|---|---|
| 4K noise, to a file | 476 KiB | 157 ms |
| 4K noise, copied | 524 KiB | 200 ms |
| 800x600 noise, copied | 472 KiB | 16 ms |

`shot pack` also needs one row of tiles: 960 KiB at 3,840 pixels wide, 208 KiB at 800. So about 1.5 MB at most for a 4K pin.

**Copy:** `pack` encodes into a new encrypted file and calls `finish_copy` unchanged: the resident takes it, or a new `shot hold`. **Save:** it writes to the folder from the settings and sends `Saved` to the resident. Stock opens a file dialog; we have none.

- Prepare the `Program` once at start, with one reserved descriptor number, and `dup3` each job's socket onto it. `Program.detach` adds actions on every call, and they allocate.
- One job runs, one may wait; further presses are dropped (chosen). The end shows as end-of-file on the socket, then `waitpid`. `pack` keeps its own 60 s alarm.
- Rotation is 2 bits in the packet. Opacity and zoom are not copied: stock copies the unscaled, rotated picture [S].
- **Gap:** without a resident nobody shows "saved" or "failed". The pin itself should show it, for example with its border colour.

## 5. Threats
| Threat | Today | Action |
|---|---|---|
| Another user | Cannot guess the socket name, and the user id is checked both ways | Same code |
| Another program of this user reads the pixels from the screen | Always possible on X11 | None. A pin is visible by purpose. Encryption does not help here |
| It opens `/proc/PID/fd/N` | Works, gets encrypted pages [R: opened] | `prctl(PR_SET_DUMPABLE, 0)` stops it [R] |
| It reads the key from `/proc/PID/mem` | Works here [R]. Ubuntu's `ptrace_scope=1` blocks it [G] | The same call stops it [R] |
| Core dump or swap holds keys | Possible | The same call stops core dumps [G]. Swap: accept |
| False packets, changed or shortened file | Sizes checked, every page has a tag | On a bad page paint grey, never exit: other pins live here |
| It takes `_SHOT_PINS` | Could then receive pictures. It can already take screenshots | Check the user id only |

`PR_SET_DUMPABLE 0` has a price: `/proc/self/environ` is then refused, even to ourselves [R]. Read it before the call. Starting `/proc/self/exe` still worked [R]. It suits `hold` and the resident too. Low value, one line: do it.

## Every event
| Event | What must happen |
|---|---|
| Pin button | One more window in the pin process, or the capture starts one. Waits for `Y`, exits 0 |
| Last pin closed | Close the door, end. A capture that connected meanwhile sees end-of-file and starts its own |
| Two captures start pin processes at once | Both work, one has no door |
| 33rd pin | `N`, full. Saved to a file, exit 1, words |
| Disk full or failing | Try the next folder, then save as PNG, exit 1. No packet was sent |
| Capture killed after the packet | No window stays, unless the answer was already sent |
| Pin process stopped or slow | After 2 s the capture starts another. When the first wakes, its answer fails and its window goes |
| Pin process crashes | All pins gone. Resident, clipboard and running `pack` go on |
| Resident quits, crashes, is upgraded | Pins stay. New captures go to the old pin process if the version matches, otherwise it answers `N` and they start their own |
| Display dies | Pin process ends with 1. The capture reports it and saves a file if one can be made |
| `xkill` on a pin, or the window manager closes one | All pins gone, nothing else. Closing takes only that pin |
| Copy or save fails | The pin stays and shows it |
| Page cannot be read | That tile is grey. Copy and save are refused for this pin |
| New capture while pins are open | They are in the picture, as in stock |

## Tests
| Test | Mistake it would catch |
|---|---|
| Extend `handover_model.py` with `model.py`: exit 0 means one window, failure means none | Two pins, lost pins |
| Stop the pin process, pin, wait 3 s, continue it; count windows with `QueryTree` | Late answer keeps a second window |
| Kill the capture at 50 random times | Half-made pin, leftover file |
| Close the last pin while another capture connects, 200 rounds | Pin lost in the closing door |
| 32 pins, then one more: file exists, exit 1, words | Silent loss |
| Small disk image as cache folder, second folder free, then neither | Stops at the first full folder |
| `KillClient` on a pin's window; the hotkey and a paste still work | Pins tied to the resident |
| Resident quits, restarts, is killed with 3 pins open | Pins tied to its life |
| 1,000 pins opened and closed beside one that stays: private memory, descriptors, `strace` without `brk` or `mmap` | Leaks, allocation after start |
| Copy and save after each rotation, compared with Pillow's rotation; close the pin meanwhile | Wrong pixels, wrong lifetime |
| Change one byte of the file | Whole process ends |
| Pin during a covering window, on each window manager | Shown over the locker |
| `--pin` with each of `-c -p -r -g`, and with one of them failing | Wrong order, wrong exit code |

## Unknown
- i3 and tiling window managers, real lockers, real suspend, hybrid graphics: not run.
- Server memory on real Xorg with a graphics driver may differ. Xvfb showed only the compositor's cost.
- Real pins will use more than the prototype: scaling, menu, icons. Budget 300 KiB private (chosen).
- How often people keep pins open. If most keep one all day, option A saves about 230 KiB for them.
- Whether users expect Quit to remove pins, as stock does. A tray entry "Close all pins" would answer it.

Probes in `/tmp/p5/process`: `mem.py`, `res.py`, `comp.py` (memory), `enc.py` (encoder), `kill.sh`, `kres.py` (lost connections), `lock.py`, `dump.py`, `fa.sh`, `sd2.py`, `model.py`. Prototype: `repo/apps/shot/pinproto.blood`.
