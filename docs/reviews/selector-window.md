# How the selector shows itself on X11 with the least memory

Marks: **[M]** measured here (Python on the wire, painting loop in C, Xvfb or real Xorg 21.1.12 with the dummy driver). **[S]** read in source or documentation. **[G]** guess. No real GPU was available: every GPU statement is [S] or [G].

## Decision

**Our own X11 windows, one per monitor. No stored frame.** The window's pixels are always computed again from three things: the frozen picture, the drawn tiles, and the current selection and controls. Only damaged rectangles are computed, into two shared strips of 256 KiB, and sent with `ShmPutImage`. The next strip waits for `ShmCompletion`.

- New client memory: **about 0.6 MiB**, against 126 to 135 MB private plus textures for `pkg/ui`.
- New server memory: **0** when the window is drawn straight to the screen. One window-sized copy (33 MB at 4K) when a compositor redirects it. No client design avoids that copy, but we can ask the compositor to skip it.
- `ShmCreatePixmap`, server pixmaps, RENDER and Present are not used for painting.
- Keyboard: read the key map with **`XkbGetMap`**, not core `GetKeyboardMapping`.

This replaces two earlier decisions:
1. Critique finding 6 (convert the picture to RGBA) is no longer needed. Keep BGRX everywhere and swap colours only while writing PNG rows, as `shot` already does. The canvas and its drawn tiles must then use BGRX too.
2. The frozen picture can be sealed against writing, so nothing, including the X server, can change it.

## Options

4K, one monitor, on top of the frozen picture (33 MB, shared) and the drawn tiles, which every option needs.

| Option | Client memory | Server or GPU memory | Speed | Complexity | How it fails |
|---|---|---|---|---|---|
| A. `pkg/ui` | 126 to 135 MB private (earlier measurement) | Textures plus window buffers | Good on a GPU [G] | Low for us, large C libraries | No keys in these windows; needs a working GPU stack |
| **B1. Strips + `ShmPutImage`, no stored frame** | **0.5 MiB** | **0** | 4K repaint 6.6 ms, drag step 0.12 ms median [M] | Medium | Must wait for completion |
| B1b. Same strips through the socket (`PutImage`) | 0.25 MiB | 0 (server's input buffer grows meanwhile) | Sending alone 8.3 ms per 4K frame [M] | Lowest | Slower. Use as fallback |
| B2. Full-size shared back buffer | 33 MB | 0 | 10.3 ms [M]: slower, because it leaves the CPU cache | Low | Memory |
| B3. Frozen picture as shared pixmap + `CopyArea` | 0 extra | 0 extra | Same upload each time | Medium | Off on NVIDIA by default and with EXA; needs a **writable** segment |
| B4. Frozen picture as ordinary server pixmap | 0 | **+32.4 MB [M]** | Fast `CopyArea` | Medium | Memory moves to the server; dimmed areas still need work |
| B5. RENDER dimming | 0 | +33 MB, or a visible bright-then-dark flash | Fast on a GPU | Medium | Flash without a compositor, unless painted off screen first |
| B6. Window background = server pixmap | 0 | +33 MB | Server repaints by itself | Low | Memory; cannot show live changes |
| C1. See-through or shaped dark windows | about 0 | 0 to 33 MB | Best | Low | Screen is not frozen, and see-through needs a compositor. Breaks the requirement |
| C2. Compress the frozen picture, decode per strip | Could shrink the 33 MB several times [G] | 0 | Unmeasured | High | Worst case (noise) still needs full size. Possible later step |

### Why shared pixmaps lose
- The server says yes on Xvfb and Xorg [M]. `miScreenInit` registers it, so modesetting and amdgpu inherit it [S]. EXA, used by nouveau, registers none [S]. NVIDIA's `AllowSHMPixmaps` is **off by default**, because such pixmaps "degrade performance in many circumstances"; `ShmPutImage` still works there [S].
- With glamor the shared pixmap has no texture. `CopyArea` from it runs `glamor_copy_cpu_fbo`, then `glTexSubImage2D` [S]: the same upload as `ShmPutImage`. In Xephyr with glamor at 1080p: 2.1 ms against 2.2 ms [M].
- `ShmCreatePixmap` on a read-only segment fails with `BadAccess` [M]. We would lose the write seal.
- A bright area can use `ShmPutImage` **directly from the frozen memfd**: 5.0 ms for all of 4K, no painting [M]. That gives the useful part of B3 on every driver.

### Who pays
| Memory | Paid by | Evidence |
|---|---|---|
| Frozen memfd | One copy, counted as shared in both processes. Half to each in PSS | [M] |
| Two strips | Same | [M] server grew by 2 MB with 2 x 1 MiB strips, none private |
| Window, not redirected | Nobody: it is part of the screen | [M] 0 kB |
| Window, redirected | X server: +32,404 kB at 4K, returned when unredirected | [M]. With glamor it is a texture [S] |
| Upload staging | GPU driver, short-lived | [G], unmeasured |

## Flicker, tearing, compositors

| Question | Answer |
|---|---|
| Flicker without compositor | None. Each pixel changes once, straight to its final value. 870 samples during 3,688 random selection changes: no colour that was neither old nor new [M] |
| Tearing without compositor | Possible: we write the visible screen at any moment. A frame of several strips can also show half old, half new for one refresh [G]. modesetting's TearFree or a compositor hides it |
| Vertical sync | `PresentPixmap` needs a pixmap. `PresentNotifyMSC` needs none and works as a frame clock: one event per 16.3 to 17.3 ms [M]. Leave out of version 1 |
| First frame | Use background `None`. The server then leaves the old screen in place when mapping [M], and copies it into a new redirected pixmap [S]. Map to full first frame: 5 to 8 ms plain, 13 to 16 ms composited, over both test monitors [M] |
| Flash when mapping or closing | None seen with Openbox, xfwm4 and picom through mapping, dragging and closing; KWin and Mutter through mapping and dragging [M]. Samples come from `GetImage`, not a real display |
| Closing | Send the undimmed picture, **then** destroy. Otherwise a frozen application leaves our dark pixels, and the next capture contains them. Both cases were seen [M] |

**Is the window redirected?** Asked with `NameWindowPixmap` on real Xorg, two monitors [M]:

| Compositor | Hint absent | `_NET_WM_BYPASS_COMPOSITOR` = 1 | One window over both monitors |
|---|---|---|---|
| xfwm4 | no | no | no |
| Mutter | only one of two windows is freed | same | no |
| KWin 5.27 | yes | yes, hint ignored | yes |
| picom, default | yes | yes, hint ignored | yes |
| picom `--unredir-if-possible` | yes | **no** | no |

Set the hint to 1. i3lock does the same [S]. It never cost anything here and saves 33 MB per 4K monitor in one case.
Redirecting and unredirecting kept the contents and sent no `Expose` [M].
Mutter frees an override-redirect window only if it **equals a monitor rectangle exactly**, or covers the screen [S].

**One window or several?** Several:
- a window over uneven monitors includes areas nobody sees, and a redirected copy would include them too;
- glamor splits pixmaps above the GPU's texture limit [S];
- hot-plug then changes one window, not all.

One window would free both copies under Mutter. If that matters more than uneven layouts, it is a small later change, because all our coordinates are desktop coordinates.

## Speed

Budget at 60 Hz: 16.7 ms from mouse move to visible pixel, at 144 Hz 6.9 ms. Measured at 4K on one shared core, Xvfb:

| Work | Time [M] |
|---|---|
| Whole 4K frame, 2 x 64 KiB strips | 17.8 ms |
| **Whole 4K frame, 2 x 256 KiB** | **6.6 ms** (painting 4.4) |
| Whole 4K frame, 1 x 1 MiB; 2 x 1 MiB; 2 x 4 MiB | 9.6; 4.9; 4.4 ms |
| Resize drag, up to 60 px per step | median 0.12, 99% 0.26 to 0.32, worst 1.3 ms |
| Moving a 2500x1500 selection | median 0.13, worst 1.8 ms |

Uploads to a discrete GPU add the bus transfer: a few ms for a full 4K frame [G].

**Damage.** For a selection change, repaint only `old minus new` and `new minus old`: at most 4 rectangles each. Add the old and new boxes of border, handles, size label, toolbar and magnifier. The incremental result equalled a full repaint exactly [M]. Reuse the 64 px cells of `core.Damage` and send runs of cells.

**Motion.** Xorg delivers every motion event: 24,000 sent at 8,000 Hz, 24,000 received [M]. So:
1. Read everything already waiting. Keep only the newest position for drags. Keep **every** position for the pencil and marker.
2. Paint one frame, wait for its strips, read again.

This needs no timer and cannot build a backlog. The largest batch was 30 events.
Without a limit it paints more frames than a display shows (up to about 8,000 per second here). Start frames at least 4 ms apart to save power.
`PointerMotionHint` is not worth it: it costs a round trip per move and loses pencil points.

**Waiting for `ShmCompletion` is required.** Reusing a strip at once gave 2,510 wrong strips of 2,540; waiting gave 0 [M]. The event arrives even if the window is unmapped [M]. A refused request sends an error and **no** completion [M], so either one must release the strip. Match by sequence number. When it arrives the server has read the strip; it does not mean the pixels are on the display.

## Input

### Grabs
| Fact | Evidence |
|---|---|
| Grabs fail with `NotViewable` before the window is mapped | [M] |
| One pointer grab on one window covers all monitors. Use root coordinates | [M] |
| Nobody can take an active grab. Core and XInput2 grabs share one slot, so XInput2 is no way around | [M], [S] |
| Exception: the XKB "break grabs" key actions, off by default | [G], from memory |
| While we hold the keyboard, window manager shortcuts do not fire, and a focus change by another program takes no keys | [M] |
| **While the hotkey is held down, its owner holds the keyboard**: our grab gets `AlreadyGrabbed`. It works at once if the owner sends `UngrabKeyboard`, otherwise when the key is released | [M] |
| An open menu holds both. Clicks on our window go to the menu until it closes | [M] |
| After `SIGKILL`, windows and grabs were gone in under 1 ms | [M] |
| **While we hold the grab, the screen cannot be locked**: i3lock gave up after 2.5 s, screen left unlocked | [M] |
| If we let go when fully covered, i3lock locks normally | [M] |

**Policy**
1. The resident sends `UngrabKeyboard` and flushes before starting the capture. When a window manager starts us, we must wait for the key release.
2. Map windows, paint, then grab both. Retry only `AlreadyGrabbed` and `Frozen`, every 50 ms for up to 10 s, with the picture visible. A click or Escape that closes the open menu also ends the wait.
3. After 10 s: close with a message. Never stay visible without the keyboard. Practice: slop 5 tries of 1 ms, slock 600 ms [S].
4. **Never raise ourselves again.** i3lock raises itself whenever it is covered [S]; two such programs would fight for ever.
5. `VisibilityNotify` fully obscured on any window: release both grabs, unmap. Reopen on a new hotkey press if edits exist. A compositor that redirects us suppresses this event [S], so also watch root `MapNotify` for an override-redirect window covering a monitor.
6. Lockers that try to grab **before** mapping (slock [S]) are not detected this way. After 5 minutes without input, release the grabs and close. If logind's lock signal is available, act on it as well.
7. **Hang protection.** A hung process that holds the grabs locks the user out. Call `alarm(10)` before work and `alarm(0)` before `poll`. The signal's default action ends us and frees the desktop: 1.01 s with `alarm(1)` [M]. Costs no memory.

### Keys without libxkbcommon
| | Core `GetKeyboardMapping` | **`XkbGetMap`** (key types + symbols) |
|---|---|---|
| Correct against libxkbcommon | One layout: normal, Shift and AltGr right; Caps Lock wrong on up to 29 of 56 keys (il), 11 (cz). Two or more layouts: AltGr often wrong. Third layout: mostly wrong [M]. This was a simple decoder; a cleverer one would do better but still guesses | **2,402,816 lookups, 30 layout sets, all 256 modifier states: 0 different** [M] |
| Reply | 6,976 bytes for one layout | Largest seen 7,884 bytes |
| Why | It guesses how groups and levels were squeezed into columns | It carries the server's own rules |

Send `XkbUseExtension` first. Without it, groups 2, 3 and 4 all look like Mod5 in the event state; with it, bits 13 and 14 give the group [M]. After it, `MappingNotify` no longer arrives: select XKB map and new-keyboard events [M].

**Key to symbol**
1. Group = state bits 13-14. If the key has fewer groups, wrap, clamp or redirect as its `groupInfo` says.
2. Take the key's type for that group. Find the active entry whose mask equals `state & type.mask`. That gives the level, else level 0.
3. Symbol = `syms[group * width + level]`. If Caps Lock is on and the type did not consume it, use the upper-case symbol.

**Symbol to text**
- `20-7E` and `A0-FF` are Latin-1. `01000100` and up is the code point plus `01000000`. Keypad symbols map to digits and operators.
- About 674 older symbols (Thai, Cyrillic, Greek, Hebrew, Polish ...) need a table: 2,696 read-only bytes.
- Dead keys: remember the mark, combine with the next letter. 695 pairs for 18 marks: 4,170 bytes. Dead key then Space, or the same key twice, types the mark. If nothing combines, type both. German, French, Polish, Spanish and Thai typing need no more.

**Lost:** Compose key sequences and the user's `~/.XCompose`; input methods, so no Chinese, Japanese or Korean typing (already accepted in phase 0); some Vietnamese letters built from two marks. Paste could cover these later.

**Other rules:** match letter shortcuts by symbol; if the active group has no Latin letter, try the other groups, so Ctrl+Z works in Russian. Key repeat arrives as release and press pairs: ignore releases except modifiers.

## Pictures, cursors, sizes
- **Depth.** Use the root visual at depth 24; the fourth byte is ignored. A depth-32 window without its own colormap and border pixel fails with `BadMatch` [M], and brings nothing. 30-bit screens stay refused, as in `x11`.
- **Cursors.** The server's `cursor` font needs no library: two requests per shape. Six shapes accepted [M]. They are small and unthemed. On HiDPI, use `CreateCursor` with our own 1-bit pictures at 2x. During a grab, change the shape with `ChangeActivePointerGrab` [M].
- **HiDPI.** Everything is physical pixels; scale only controls. Read `RESOURCE_MANAGER` on the root, find the line starting `Xft.dpi:`, divide by 96 [M: found 144]. Clamp to 1 to 4. The X server gives no reliable per-monitor scale: sizes in mm are often wrong [G]. Mixed-DPI desktops get one scale.
- **Request size.** The core limit is 262,140 bytes. `ShmPutImage` is always 40. The socket fallback fits 17 rows at 4K. BIG-REQUESTS is not needed. Coordinates are signed 16-bit, windows at most 32,767 pixels.

## Hot-plug
Select RandR changes on the root. Unplugging during our grab produced RandR events, `ConfigureNotify` and visibility changes; grabs survived [M].
- Wait 200 ms after the last event, call `GetMonitors` again.
- The frozen picture and all edits stay as they are. Move, add or remove windows to match the new list. Parts outside the frozen picture are plain dark.
- If no monitor overlaps the selection, keep it: saving still works.

## Exact request sequence

All little-endian. Byte 0 is the major number, byte 1 the minor or a data byte, bytes 2-3 the length in 4-byte units. `x11.Connection` already does steps 1 and 2 except the seal.

**1. Freeze:** `memfd_create(MFD_ALLOW_SEALING)`, size, seal shrink and grow (6), `AttachFd` writable, `ShmGetImage`, `ShmDetach`, any request with a reply. Then seal with `F_SEAL_FUTURE_WRITE | F_SEAL_SEAL` (0x11). Read-only maps still work, `pwrite` and writable maps are refused [M]. Do not use `F_SEAL_WRITE`: older kernels then refuse shared read-only maps as well [G].

**2. Look up:** `GetMonitors`, extensions MIT-SHM, RANDR, XKEYBOARD, atom `_NET_WM_BYPASS_COMPOSITOR`.

**3. Keyboard**
| Request | Layout after the 4-byte head |
|---|---|
| `XkbUseExtension` (minor 0), 8 bytes | 4 u16 = 1, 6 u16 = 0. Reply byte 1 = supported |
| `XkbSelectEvents` (1), 16 | 4 u16 device 0x100, 6 u16 which = 3, 8 u16 clear = 0, 10 u16 all = 3, 12 u16 0xFF, 14 u16 0xFF |
| `XkbGetMap` (8), 28 | 4 u16 device 0x100, 6 u16 full = 3 (types, symbols), all else 0 |

`XkbGetMap` reply: byte 15 type count, byte 17 first key, byte 20 key count, data from 40.
- Type: mask u8, real mods u8, virtual mods u16, levels u8, entries u8, preserve u8, pad. Then per entry 8 bytes: active u8, mask u8, level u8, 5 unused. If preserve is set, 4 more bytes per entry, of which the first is the kept mask.
- Key: 4 type numbers u8, groupInfo u8 (low 4 bits = groups, top 2 = overflow rule, bits 4-5 = redirect group), width u8, symbol count u16. Then the symbols, u32 each.

**4. Per monitor**
| Request | Layout |
|---|---|
| `CreateWindow` (1), depth byte 0 = copy | 4 window, 8 root, 12 i16 x, 14 i16 y, 16 u16 w, 18 u16 h, 20 u16 border 0, 22 u16 class 1, 24 visual 0, 28 mask = 0x4A00, then: override 1, events 0x3804F (keys, buttons, motion, exposure, visibility, structure), cursor. No background bit means `None` |
| `ChangeProperty` (18), mode 0 | 4 window, 8 atom, 12 type 6 (CARDINAL), 16 u8 32, 20 u32 1, 24 u32 1 |
| `MapWindow` (8) | 4 window |

Once: `CreateGC` (55): 4 id, 8 root, 12 mask 0x10000, 16 u32 0 (no `GraphicsExpose` events).

**5. Segments:** `AttachFd` (SHM minor 6): 4 segment, 8 u8 read-only = 1, descriptor beside it. Once for the two strips, once for the frozen picture. Sync, so an error shows here.

**6. Watch the root:** `ChangeWindowAttributes` (2): 4 root, 8 mask 0x800, 12 events 0x80000 (substructure). `RRSelectInput` (4): 4 root, 8 u16 = 7.

**7. Paint:** `ShmPutImage` (SHM minor 3), 40 bytes:

| At | Field | Strip | Straight from the frozen picture |
|---|---|---|---|
| 4, 8 | window, GC | | |
| 12, 14 | u16 total width, height | w, h of the strip | whole picture |
| 16, 18 | u16 source x, y | 0, 0 | place in the picture |
| 20, 22 | u16 source width, height | w, h | w, h |
| 24, 26 | i16 place in window | | |
| 28, 29, 30 | u8 depth 24, format 2, send event 1 | | |
| 32, 36 | segment, u32 offset | strip number x 262,144 | 0 |

Completion event: type = SHM event base, bytes 2-3 sequence, 4 window, 12 segment, 16 offset. Before sending, check that source plus size stays inside the total; the server answers `BadValue` otherwise [M].

**8. Grab** after the first frame
| Request | Layout |
|---|---|
| `GrabPointer` (26), owner events 0 | 4 window, 8 u16 mask 0x4C, 10 u8 1, 11 u8 1 (both async), 12 confine 0, 16 cursor, 20 time 0 |
| `GrabKeyboard` (31), owner events 0 | 4 window, 8 time 0, 12 u8 1, 13 u8 1 |

Reply byte 1: 0 success, 1 already grabbed, 2 bad time, 3 not viewable, 4 frozen.
New cursor: `ChangeActivePointerGrab` (30): 4 cursor, 8 time 0, 12 u16 0x4C.

**9. Loop:** `poll`; read all; newest position; damage; paint; send; wait. On `Expose`, add its rectangle to the damage.

**10. Close:** undimmed picture to every window, sync, `UngrabKeyboard` (32), `UngrabPointer` (27), `DestroyWindow` (4), sync. Encode the PNG only after that, so the user has the desktop back.

## Fixed limits (chosen)

| Limit | Value |
|---|---|
| Strips | 2 x 262,144 bytes: 17 rows at 4K width, 4 at 16,384 |
| X11 buffers | 2 x 4,096 as now: 128 events per read |
| Key map store | 32,768 bytes. A larger reply: keep keys that fit, log it |
| Symbol and dead-key tables | 6,866 bytes, read-only |
| Monitors and windows | 16 |
| Cursors | 8 |
| Damage rectangles per frame | 64, then merge into cells |
| `RESOURCE_MANAGER` | Scan at most 65,536 bytes as a stream |
| Motion events per frame | 1,024, then paint |
| Grab retry | 50 ms, 10 s in total |
| Wait for one completion | 10 s, as for replies now; the 10 s alarm is reset before each wait |
| Idle | 5 minutes |
| **New private or shared memory** | **about 570 KB** |

Total with this design at 4K: frozen 33.2 MB (shared), drawn tiles 0 to 33.2 MB as used, about 7.8 MB for pool, rasteriser, encoder and X11 buffers from the critique's table, plus 0.6 MB here.

## Failures

| Case | Response |
|---|---|
| No SHM 1.2, or attach refused | Same strips through `PutImage` (72), one strip at a time |
| `BadAlloc` or `BadValue` on a put | Release the strip, repaint once through `PutImage`, then close with an error |
| Completion never comes | Error after 10 s, close |
| Grab refused | Retry, then close with a message |
| Fully covered, or locker starts | Release grabs, unmap |
| Notification window on top | Ignore. It repairs itself through `Expose` |
| Monitor added, removed or resized | Re-place windows, keep edits |
| Layout changed while open | Read the key map again, forget a pending dead key |
| No XKEYBOARD | Core map, first group, Shift only; say text entry is limited |
| X server gone | Exit; the resident reports it |
| We crash | Server cleans up in about 1 ms |
| We hang | `alarm` ends us |
| Compositor starts or stops while open | Nothing to do; repaint on `Expose` |
| Repaint of annotations unfinished | Show the finished tiles, continue in slices, never block input |

## Tests that would catch mistakes

| Test | Catches |
|---|---|
| Rebuild the whole frame separately and compare with `GetImage` after each of 1,000 random moves | Missed damage, off-by-one edges |
| Second client samples the window during random changes; only old and new colours allowed | Flicker, wrong paint order |
| Unique value per strip, compared afterwards | Reusing a strip too early |
| Fake server: completion missing, late, doubled, or replaced by an error | Hang, lost strip |
| Every key, 256 modifier states, 30 layout sets against libxkbcommon | Wrong key decoding |
| XTEST: Print held 2 s; a menu-like client holding both grabs; focus theft | Grab policy |
| `SIGKILL`, `SIGSTOP` and an endless loop while grabbed; then another client must get the grab | User locked out. `SIGSTOP` also stops the alarm: the resident must kill the child |
| i3lock started while open | Screen left unlocked |
| `xrandr --off`, on, resolution change while dragging | Hot-plug |
| `NameWindowPixmap` and server memory under each compositor | Unexpected 33 MB |
| Covered application that never repaints; compare the screen before and after | Dark remains after closing |
| `strace` after the first frame: no `mmap`, `brk` | Allocation after start |
| 8,000 Hz motion for 60 s: bounded delay, every pencil point kept | Backlog, lost points |

## Open risks
1. **No real GPU.** Upload cost, driver staging memory and tearing need the owner's machine. Measure server memory there too: the software Xephyr run grew by 16.5 MB at 1080p after full-frame puts and kept it.
2. **NVIDIA's driver is closed.** Only its README supports the claims here.
3. **KWin and default picom** keep a window-sized copy whatever we do. Report it as the compositor's memory.
4. Lockers that grab before mapping are only handled by the idle limit or logind's signal.
5. Tablets and touch arrive as plain pointer events, without pressure [G]. Not tested.
6. Painting speed is from C with vector instructions. Blood must reach about 1 GB/s; earlier work saw 6x slower blending when the compiler did not vectorise.
7. Python measurements include Python's own delay. Real numbers should be lower.
8. Wayland sessions are out of scope: through Xwayland these windows cannot cover or freeze the desktop.

## Sources

**Source code read (relevant parts):** xorg-server [shm.c](https://raw.githubusercontent.com/XQuartz/xorg-server/master/Xext/shm.c), [miscrinit.c](https://raw.githubusercontent.com/XQuartz/xorg-server/master/mi/miscrinit.c), [mivaltree.c](https://raw.githubusercontent.com/XQuartz/xorg-server/master/mi/mivaltree.c), [events.c](https://raw.githubusercontent.com/XQuartz/xorg-server/master/dix/events.c), [compalloc.c](https://raw.githubusercontent.com/XQuartz/xorg-server/master/composite/compalloc.c), [glamor_copy.c](https://raw.githubusercontent.com/XQuartz/xorg-server/master/glamor/glamor_copy.c), [glamor_transfer.c](https://raw.githubusercontent.com/XQuartz/xorg-server/master/glamor/glamor_transfer.c), [glamor.c](https://raw.githubusercontent.com/XQuartz/xorg-server/master/glamor/glamor.c), [exa.c](https://raw.githubusercontent.com/XQuartz/xorg-server/master/exa/exa.c), [xkbUtils.c](https://raw.githubusercontent.com/XQuartz/xorg-server/master/xkb/xkbUtils.c), [xkbEvents.c](https://raw.githubusercontent.com/XQuartz/xorg-server/master/xkb/xkbEvents.c). [Mutter 46 window-x11.c](https://raw.githubusercontent.com/GNOME/mutter/46.0/src/x11/window-x11.c), [picom win.c](https://raw.githubusercontent.com/yshui/picom/next/src/wm/win.c), [i3lock xcb.c](https://raw.githubusercontent.com/i3/i3lock/main/xcb.c) and [i3lock.c](https://raw.githubusercontent.com/i3/i3lock/main/i3lock.c), [slop mouse.cpp](https://raw.githubusercontent.com/naelstrof/slop/master/src/mouse.cpp), [scrot selection](https://raw.githubusercontent.com/resurrecting-open-source-projects/scrot/master/src/scrot_selection.c), slock (from the [khuedoan fork](https://raw.githubusercontent.com/khuedoan/slock/master/slock.c)).

**Specifications read in part:** [MIT-SHM](https://raw.githubusercontent.com/freedesktop-unofficial-mirror/xorg__proto__xextproto/master/specs/shm.xml), [Present](https://raw.githubusercontent.com/freedesktop-unofficial-mirror/xorg__proto__presentproto/master/presentproto.txt), [keysymdef.h](https://raw.githubusercontent.com/freedesktop-unofficial-mirror/xorg__proto__x11proto/master/keysymdef.h).

**Read through a page-summary tool:** [NVIDIA X options](https://http.download.nvidia.com/solaris/565.77/README/xconfigoptions.html).

**Not read:** core protocol text, XKB protocol text, XInput2 and XFixes texts, EWMH (host blocked), dmenu, st, maim. Request layouts came from memory plus server code; the server accepted every one marked [M].

**Experiments:** `/tmp/p0/rev3/window/t/`: `xw.py` (wire client), `sel.py` (strips and damage), `t1`, `t1b` and `t11` (protocol facts), `t2` and `t2g` (memory, speed), `t3` (flicker, motion), `t5` and `t5b` (grabs, locker), `t6`, `t6b` and `t6c` (keys), `t7` (hot-plug, DPI, cursors), `t8` and `t9` (compositors), `t10` (completion). Run with `run.sh`.
