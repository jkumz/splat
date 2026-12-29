# Taking the picture and covering the screen on Wayland

Review for phase 6. The wire client, keyboard input, clipboard, hotkey and pins are covered elsewhere.
Marks: **[R]** ran here, **[S]** read in source or a specification, **[G]** guess. "Chosen" marks my own limits.
Ran headless, clients in raw Python on the wire: sway 1.9 and 1.11 (software renderer), KWin 5.27.11, GNOME Shell 46 and 50.1 (OpenGL on the CPU). Only the offered protocols were listed for labwc 0.9.3, KWin 6.6.4 and weston 14. Only read: Hyprland, niri, COSMIC, river, and the December 2026 main branches of the others. No GPU was available.

## Recommendations
1. **Make the captured file the window.** The compositor writes the picture into our memfd, and the same `wl_buffer` becomes the background of the covering surface. Nothing is copied. The screen then equalled the capture byte for byte: sway 1.11 at scales 1, 1.1, 1.25, 1.33, 1.5, 1.7 and 2, KWin 5.27 at five of these, GNOME 50 at 1.25 [R].
2. **Never keep a second full-size buffer.** Dimming is four subsurfaces that stretch a tiny buffer. Border, handles, label, toolbar and drawn tiles are small opaque subsurfaces, painted by today's `overlay.paint`. Expected at 4K: 33.2 MB of picture plus 1 to 2 MB, against 66 to 100 MB for full-size painting.
3. **Three capture paths, in this order:** the wlroots family and COSMIC by Wayland protocol, KDE by `ScreenShot2`, everything else by the portal's PNG.
4. **Two ways to cover:** `zwlr_layer_shell_v1` where offered, else one fullscreen `xdg_toplevel` per output. Only GNOME needs the second one.
5. **Place small surfaces only where a logical position is a whole pixel.** At scale 1.5 that is every 2 logical units (3 pixels). Otherwise the compositor blurs them: at 1.5 only 6 to 10 of 24 were exact without this rule, 24 of 24 with it [R].
6. **A selection stays on one monitor.** Scales may differ, so a selection across monitors has no true pixel size. Stock does the same.
7. **`shot full` streams rows** from the files of all monitors into the PNG encoder, with no joined picture in memory.
8. **PNG decoder:** needed for GNOME only. About 90 KB of fixed memory and 82 to 88 ms for a typical 4K picture [R, in C with zlib].
9. **Do not support:** ScreenCast with PipeWire, GNOME's private interface, dma-buf, `wlr-export-dmabuf`, HDR output, the interactive portal, weston.
10. Build it in this order: sway family, then KDE, then GNOME. The first step needs no D-Bus and no decoder.

## 1. Ways to get the pixels
### Who offers what
| Compositor | wlr-screencopy | ext-image-copy-capture | layer-shell | Our path |
| --- | --- | --- | --- | --- |
| sway | 1.9, 1.11 [R] | from 1.11 [R]; not in 1.10.1 [S] | yes [R] | Wayland |
| labwc | 0.9.3 [R] | from 0.9.0 [S], 0.9.3 [R] | yes [R] | Wayland |
| river | 0.3.0 to 0.4.0 [S] | in 0.4.0, not in 0.3.12 [S] | yes [S] | Wayland |
| Hyprland | 0.40 to 0.55 [S] | in 0.54, not in 0.53 [S] | yes [S] | Wayland |
| niri | 25.08 to 26.12 [S] | in 26.12, not in 26.04 [S] | yes [S] | Wayland |
| COSMIC | **no** [S] | **yes, the only one** [S] | yes [S] | Wayland |
| KWin | no: 6.6.4 [R], main [S] | no: 6.6.4 [R], main [S] | yes: 5.27, 6.6.4 [R] | `ScreenShot2` |
| GNOME | no: 46, 50 [R], main [S] | no: 46, 50 [R], main [S] | **no** [R] | portal |
| weston 14 | no [R] | no [R] | no [R] | none |

Both Wayland protocols are needed: COSMIC has only the new one, and sway up to 1.10, Hyprland up to 0.53 and niri up to 26.04 have only the old one. Prefer `ext` when both are there.

### Compared
| | Wayland protocols | KWin `ScreenShot2` | Portal Screenshot | Portal ScreenCast |
| --- | --- | --- | --- | --- |
| Asks the user | No. Hyprland only if `ecosystem:enforce_permissions` is on, and it is off by default [S]. Hidden from sandboxed programs on niri and COSMIC [S] | Never asks, refuses instead (see below) | Once, then remembered | Yes; can be remembered with a token [S] |
| Pixels | Raw, one output, native size | Raw, one output, native size | PNG of all outputs | Video frames |
| Who allocates | **We do** (memfd) | KWin, then it writes to our descriptor | The desktop | PipeWire |
| Cursor | Our choice | Our choice, off by default | KDE paints it in, GNOME does not [S] | Choice |
| Time at 4K | 15 to 25 ms [R] | 200 to 320 ms, software GL [R] | 0.5 to 0.7 s plain desktop, 1.6 to 2.2 s noise, plus 0.1 to 0.3 s decoding [R] | not measured |
| Our memory at 4K | 33.2 MB | 33.2 MB | 33.2 MB + 90 KB | 33.2 MB or more |
| Compositor, for a moment | 0 beyond our own file, software renderer [R] | about 33 MB [R] | 67 to 93 MB, and a PNG of up to 28 MB [R] | several frames [G] |
| Fits | **Yes, best** | **Yes** | **Yes, last resort** | No: a second large protocol, for one picture |

### Details that decide code
**Formats.** The compositor chooses, we adapt. sway gave XRGB8888 [R]. Hyprland sends ARGB8888, or 10-bit when its 8-bit option is off [S]. COSMIC may offer only ABGR8888 and XBGR8888 [S]. wlroots passes on what the graphics driver prefers, which may be 24-bit or 10-bit [S].
- Read these: XRGB, ARGB, XBGR and ABGR with 8 bits. Turn one down with a clear message if nothing else is offered. Add 10-bit and 24-bit formats when a real machine shows one.
- Attach the same bytes with the X variant of the format. Then a wrong alpha value cannot make the cover see-through.
- Export needs RGB rows, so the red and blue swap belongs in the one function that reads picture rows.

**Rotation.** Captures by Wayland protocol are not turned: a monitor turned by 90 degrees gives a 1920x1080 picture of a 1080x1920 screen [R, sway 1.9 and 1.11, both protocols]. KWin and the portal return upright pictures [S]. Keep the file as it is, call `set_buffer_transform` with the output's transform, and turn only in the row reader. This was exact on sway 1.11 and upside down on 1.9 with the software renderer [R]; I did not look for the cause in its source.

**One moment.** Each output is a request of its own. Send all of them before waiting. They may still differ by a frame, unlike on X11.

**KWin permission.**
- 5.27 to 6.7: only programs whose installed `.desktop` file has `X-KDE-DBUS-Restricted-Interfaces=org.kde.KWin.ScreenShot2` and whose `Exec` is the same file as our binary [S]. Without it: `Error.NoAuthorized` [R]. With it: worked, no question asked [R, 5.27].
- 6.8.0 and later: this check is gone from the source [S].
- `Exec` is compared as a resolved path, so an interpreter or a wrapper script breaks it [S].
- From 6.7, windows of the calling process are left out unless `hide-caller-windows` is false [S]. Pins have another process, so they stay visible, as on X11.
- KWin's main branch has a new `ScreenShot3` that returns a memfd [S]. It would remove one copy. It is in no release up to 6.8.4, so leave it out.
- KWin 6.6.4 does not offer the service without OpenGL [R].

**Portal permission.** The first call shows "Allow Applications to Take Screenshots?" [R]. The answer is stored per application, and a refusal as well: later calls then fail at once with code 2 [S]. Programs started without an application ID share one entry with an empty name, so allowing us allows all of those [R]. A newer interface, `org.freedesktop.host.portal.Registry`, sets our own ID, but needs an installed `.desktop` file: it answered "App info not found" without one [R].

**Portal files.** GNOME writes `Screenshot.png`, then `Screenshot-1.png`, into the pictures folder or the home folder [R]. KDE writes `Screenshot_<date>.png` into the pictures folder [S]. The wlr portal always uses `/tmp/out.png`, which another user could have placed there [S]. We must delete the file. GNOME also flashes and plays a sound [S].

**GNOME's private interface** `org.gnome.Shell.Screenshot` answers only to the owners of two bus names, one for media keys and one for the portal [S]. Taking such a name would be a trick against the user's protection. Not used.

**Stock Flameshot** calls the portal on every Wayland desktop, with `interactive` false and 15 s of patience, loads the whole PNG, deletes the file, then opens one fullscreen window per monitor and closes the others when editing starts [S]. For sway and Hyprland its manual asks for window rules [S]. Our Wayland path needs neither portal nor rules there. Stock passes `wayland:` as parent window and says GNOME refuses an empty one. An empty one worked on 46 and 50 [R].

### Decoding the PNG as a stream
| Part | Bytes |
| --- | --- |
| Inflate window and tables (zlib's own figure) | 39,928 [R] |
| Two rows at 3840 RGBA | 30,722 |
| Input | 16,384 |
| **Total** | **87,034** |

- Each finished row goes straight into the memfd as BGRX. No whole picture exists twice.
- Rows grow with the desktop: reserve two rows of 32,768 pixels (262 KB) in this path only, touched as far as needed.
- GNOME 46 and 50 write 8-bit RGBA without interlacing [R], COSMIC 8-bit RGBA [S]. Support 8-bit RGB and RGBA without interlacing and refuse the rest.
- Check: signature, IHDR first, chunk length against the file size, CRC, Adler-32, window distance, filter 0 to 4, and that the data ends exactly with the last row.
- About 400 lines of Blood [G]. The test partner is the project's own encoder plus Pillow.

## 2. Covering the screen
### Memory of each design
One output. The compositor's texture (8.3 or 33.2 MB) comes on top for every design when it draws with OpenGL [R: KWin +32 MB, GNOME +32 MB]; with the software renderer it is 0, because it reads our file directly [R].

| Design | Client 1080p | Client 4K | Verdict |
| --- | --- | --- | --- |
| **A. Capture file as background, small subsurfaces on top** | 8.3 + 1 to 2 MB | 33.2 + 1 to 2 MB | **Chosen** |
| B. Capture file, plus one full-size painted buffer | 16.6 MB | 66.4 MB | We may only paint after `release`, which can stay away as long as the buffer is shown |
| C. Capture file, plus two painted buffers | 24.9 MB | 99.5 MB | The usual toolkit way. Too much |
| D. Three bytes a pixel in private memory, plus two buffers | 22.8 MB | 91.2 MB | X11's store does not help here |
| E. As A, picture packed to 24 bits in the same file | 6.2 + 1 to 2 MB | 24.9 + 1 to 2 MB | Later step. KWin 6.6.4 offers `RG24` and `BG24`; sway (software) and GNOME 50 do not [R] |
| F. Small strips, as on X11 | - | - | Impossible: a commit replaces the whole buffer |
| G. Punch holes in our file after `release` | - | - | Not allowed: a shown buffer may be read again, and we need the pixels for the export |

Private memory of the finished program at 4K should be near 36 MB, against 25.6 MB on X11 [G]. The difference is the fourth byte per pixel.

### How design A looks
From bottom to top, all subsurfaces synchronised, so one commit of the parent shows everything together:
1. **Background:** the captured buffer, never changed.
2. **Drawn tiles:** only where something is drawn, opaque, 256 KB each at 256 x 256. The canvas itself uses 512, which would waste more here.
3. **Dimming:** four rectangles around the selection, one over everything when there is none. All share one 3x3 buffer of see-through black (alpha for `DIM` = 65/256), stretched by `wp_viewport`.
4. **Controls:** 4 border lines, 8 handles, label, buttons, magnifier, wheel. Each is an opaque rectangle filled by `overlay.paint` from one shared arena.

| Question | Answer |
| --- | --- |
| Is it exact? | Selection area equal to the capture on sway 1.11, KWin 5.27, GNOME 46 and 50. Dimming to half within 0.5 of the calculated value [R]. In three of four GNOME runs 0.1 to 0.2% of the samples differed elsewhere; a notification banner that came and went explains it, seen in a picture but not traced for each run |
| Cost of a drag | 180 bytes a frame for the dimming. Server time a frame at 4K: 7 to 8 ms sway software, 21 ms KWin and 85 ms GNOME, both with OpenGL on the CPU [R]. A GPU should be far faster [G] |
| Tiles all over the screen | 134 tiles were shown after 11 to 99 ms [R]. Dragging then: sway and GNOME nearly unchanged, KWin 5.27 121 ms a frame [R]. Join neighbouring tiles into larger rectangles if this matters on a GPU |
| Worst case | Drawings on the whole screen need up to another 33.2 MB. On X11 the drawn tiles have the same bound |
| Tests | The dimmed area may differ by 1 from `overlay.paint`. SEL-1 must allow that outside the selection, and nothing inside |

The canvas tiles could later live in the shared file themselves, so a tile is not stored twice. They must not be painted while attached and unreleased, so do this only if measurements ask for it.

### Layer-shell or fullscreen window
| | `zwlr_layer_shell_v1`, layer overlay | `xdg_toplevel.set_fullscreen(output)` |
| --- | --- | --- |
| Where | sway, labwc, river, Hyprland, niri, COSMIC, KWin | Everywhere, needed on GNOME |
| Above panels | Yes | Yes on GNOME; a notification banner still showed on top [R] |
| Keyboard | `exclusive`: all keys come to us while the surface is up [R, sway] | Only while focused. Desktop shortcuts stay active |
| Tiling, window rules | Not affected | Tiling desktops may resize or animate it |
| Animation | None on sway, maybe on Hyprland [G] | GNOME grows a new window from almost nothing [S] |

### Input on several outputs
- During a drag the pointer stays with the surface where the button went down. Coordinates simply go past its edge: x = 2300 on a 1920 wide monitor [R, sway 1.9 and 1.11]. Clamp them to that monitor.
- With `exclusive` on every surface, the keyboard moves to whichever surface the pointer enters or uses: `leave`, then `enter` [R]. Treat the keyboard as ours while any of our surfaces has it. Do not cancel on one `leave`.
- `exclusive` on one surface only: it kept the keyboard while the pointer was on the other monitor [R]. This is simpler. Use it, on the first output.
- Wayland tells the pointer's place only on `enter`. Show toolbar and help after the first `enter`.

### Scale
- **`wl_output.scale` is rounded up:** 2 for a real 1.5 [R]. Compute `round(mode * 120 / logical) / 120`, with width and height swapped for turned outputs. It gave the true value for all scales tried.
- `preferred_scale` was still 120 at the first configure on KWin 5.27 with scale 1.5 [R]. Do not wait for it, and do not need it.
- **Logical sizes are rounded.** At scale 1.1 sway configured 3490, which is 3839 pixels, on a 3840 pixel output. Stretching the whole picture onto it changed 99.9% of the samples. With `wp_viewport.set_source(0, 0, 3490 * 1.1, 1963 * 1.1)` it was exact again [R]. The last column stays hidden, as for every fullscreen program at this scale. The export has it.
- **Grid for small surfaces:** `120 / gcd(scale * 120, 120)` logical units. It is 1 at whole scales, 2 at 1.5, 4 at 1.25, 3 at 1.33, 10 at 1.1 and 1.7, at worst 120. Round rectangles outward to this grid and let `overlay.paint` fill the extra pixels.
- `overlay` keeps working in picture pixels. Only the module that places surfaces knows logical units.

## 3. Several outputs
- **Places** come from `zxdg_output_v1.logical_position` and `logical_size`. `wl_output.geometry` said 0,0 for three outputs at different places on sway 1.11 [R]. Places can be negative [R].
- **Name** comes from `wl_output.name` (version 4). KWin's `CaptureScreen` takes exactly this name [R].
- **Order** of outputs is not stable: the same settings listed HEADLESS-1 first on 1.9 and last on 1.11 [R]. Sort by place, then name.
- **`shot full` and `--screen`:** a monitor on its own is always saved in its native pixels.
- **All scales equal:** canvas = logical box times scale, rows copied, exact.
- **Scales differ:** canvas = logical box times the largest scale; smaller monitors are enlarged. GNOME [R] and KWin [S] do the same. Repeat pixels when the ratio is whole, else mix neighbours. Fill gaps with opaque black as on X11.
- **GNOME with different scales loses pixels before we get them:** a 4K monitor at 2 next to a 1080p monitor at 1 gave one picture of 7680x2160 (66 MB). The 1080p part was enlarged and smoothed, so its original pixels are gone [R]. No portal option avoids it. Print a note.
- **One joined picture, one file, several buffers:** give each output `create_buffer(offset, width, height, full stride)` in the same file. Two outputs were exact this way [R]. libwayland refuses a buffer unless `offset + stride * height` fits in the pool, also when the last row would fit: make the file one row longer. That row costs no memory because it is never touched [R].

## 4. Fallback order
```
if ext_image_copy_capture_manager_v1 and ext_output_image_capture_source_manager_v1 -> ext
else if zwlr_screencopy_manager_v1                                                  -> wlr
else if the bus has org.kde.KWin.ScreenShot2 and it does not answer NoAuthorized    -> KWin
else if the bus has org.freedesktop.portal.Desktop with Screenshot                  -> portal PNG
else say which protocol is missing, exit 1
```
Choose by what is offered, never by `XDG_CURRENT_DESKTOP`. A `failed` frame is an error after one retry, not a reason to try the portal: on wlroots desktops the portal only starts `grim`, which uses the same protocol [S].

## Requests and their order
**Start.** `get_registry`, `sync`. Bind `wl_compositor` 4, `wl_subcompositor` 1, `wl_shm` 1, `wp_viewporter` 1, `wl_output` 4, `zxdg_output_manager_v1` 3, `zwlr_layer_shell_v1` 4 or `xdg_wm_base` 2, `wl_seat`. `sync`.

**ext**, for each output: `source_manager.create_source(output)`, `manager.create_session(source, options 0)`. Wait for `done`. Make memfd, pool and buffer of exactly `buffer_size`. `session.create_frame`, `frame.attach_buffer`, `frame.damage_buffer(0, 0, w, h)`, `frame.capture`. Wait for `ready` or `failed`. Destroy frame, session and source. **Keep the buffer.**

**wlr**, for each output: `capture_output(cursor 0, output)`. Wait for `buffer` and `buffer_done`. Use their format, size and stride. `frame.copy(buffer)`. Read `flags` (bit 0: upside down), wait for `ready` or `failed`. Destroy the frame, keep the buffer.

**KWin**, for each output: `CaptureScreen(name, {native-resolution: true, include-cursor: false, hide-caller-windows: false}, pipe)`. The answer holds width, height, stride, format and scale; the pixels come through the descriptor afterwards. Read from the pipe straight into the mapped memfd until exactly `stride * height` bytes and the end. Passing the memfd itself also worked and saves this copy [R], but nothing then says when KWin has finished or failed. Formats are numbers from `QImage`: 4, 5 and 6 are BGRX in memory; 5.27 sent 5 [R], 6.6 sends 6 [S].

**Portal:** `AddMatch` for the `Response` signal on the request path made from our bus name and token, **then** `Screenshot("", {handle_token, interactive: false})`. If the returned path differs, listen there too. Code 0 has `uri`: decode `%xx`, accept only `file:///`, open with `O_NOFOLLOW`, check that it is a regular file of ours, unlink it, then decode.

**Cover**, for each output:
1. `create_surface`, `get_viewport`, `get_layer_surface(surface, output, overlay, "shot")`, `set_size(0, 0)`, `set_anchor(15)`, `set_exclusive_zone(-1)`, `set_keyboard_interactivity`, `commit` **without a buffer**.
2. On `configure`: `ack_configure`, `set_buffer_transform`, `set_source`, `set_destination(configured size)`, `attach`, `damage_buffer`. Make the dimming subsurfaces with their buffers and commit each. Then commit the parent, so the first frame is already complete.
3. Later changes: change and commit the subsurfaces, then the parent once. At most one frame in flight.
4. End: destroy subsurfaces, then the role object, then the surface; `sync`. Then export from the file.

## Pitfalls
- **A covered surface gets no frame callback.** With 135 opaque tiles over the whole background, sway and GNOME sent none within 5 s; with one tile left out it came [R]. Hang the callback on a surface that is certainly visible, and go on after 250 ms without it.
- **`release` is not a promise.** GNOME 50 released a buffer that was still shown; sway 1.9, 1.11 and KWin 5.27 did not within 0.5 s [R]. Never wait for it with a buffer that is still shown. Small surfaces need two slots, and a third use waits.
- **Sealing.** A file sealed against writing is refused as a pool: "Failed to create memory mapping" [R]. After the capture, `F_SEAL_FUTURE_WRITE` with `F_SEAL_SHRINK` and `F_SEAL_GROW` works, and the cover still shows [R]. It stops new writers, not the compositor. X11's full seal is not possible.
- **Seal against shrinking early**, so that no fault of ours can crash the compositor.
- **Stretched tiny buffers fade at their edges** with the software renderer at fractional scales. A 3x3 buffer with `set_source(1, 1, 1, 1)` fixes sway 1.11 [R]. sway 1.9 drew wrong dimming at 1.25, 1.33 and 1.5, and at 1.5 no variant helped; only its software renderer was tested [R].
- KWin 5.27 has no `wp_single_pixel_buffer` [R]. The 3x3 buffer works everywhere, so do not use that protocol.
- `ext` waits for a change of the screen from the second frame of a session on [S]. Use a new session for each picture.
- A monitor may change between capture and cover. If size or transform differ, start again once.
- `closed` on a layer surface or a lost output: leave, as with "Covered" on X11.
- Capture before mapping anything of ours, and on GNOME not within 200 ms after closing: the closing animation may still show our window [G].

## Limits to set (chosen)
| Thing | Limit |
| --- | --- |
| Outputs | 16 |
| Side of one output, of the joined picture | 16,384 and 32,768 pixels |
| All pictures together | 512 MiB, checked before the file is made |
| Stride | at least 4 x width, at most 4 x width + 4,096, multiple of 4 |
| Formats, constraint events kept | 32 formats, 256 events |
| Subsurfaces per output | 32 controls and dimming, 256 tiles |
| Arena for small surfaces | 2 MiB, grows by tiles of 256 KB |
| Waiting: capture, configure, frame, KWin pipe, portal | 5 s, 2 s, 250 ms, 10 s, 60 s (a person must read the question) |
| Portal address | 4,096 bytes |
| Retries after `failed` | 1 |

## Test plan
sway, KWin 5.27 and GNOME Shell all run headless, so each check below can be automatic. GNOME needs a second private bus as system bus, `XDG_SESSION_TYPE=wayland` for the portal, the overview closed, and the permission stored beforehand.

| Check | How | Bugs to plant |
| --- | --- | --- |
| Capture is exact | Fullscreen noise from a separate program, compare every byte, also against `grim` | Swap red and blue; ignore stride; take the size from logical units |
| Cover is exact | Capture again with our cover up, at 1, 1.1, 1.25, 1.33, 1.5, 1.7, 2 | Leave out `set_source`; use `wl_output.scale`; skip the grid |
| Turned outputs | All 8 transforms, screen and export | Swap 90 and 270; forget to swap width and height |
| Several outputs | Three, one negative, one turned, one fractional | Use `wl_output.geometry`; file without the extra row |
| Drag | Virtual pointer and keyboard on sway; screen against `overlay.paint`, 1 allowed when dimmed | Commit the parent before a subsurface; write into a slot not yet released |
| Nothing waits for ever | Cover the background fully; a fake compositor that never sends `ready`, `configure`, `release` | Wait on the parent's frame callback |
| Hostile answers | Fake compositor: size 0, huge size, wrong stride, unknown format, `failed`, `stopped` | Drop each limit |
| PNG decoder | Own encoder and Pillow at all levels and filters; cut and flipped files | Wrong Paeth tie; window distance off by one; no CRC check |
| Portal | Fake portal: answer before the call returns, refusal, silence, link instead of file, `%20`, `/etc/passwd` | Subscribe after the call; follow links; delete before opening |
| Memory | `smaps_rollup` of client and compositor over 100 captures | Keep the pool of an old capture |

## What I could not check
- **Any GPU.** Upload time, texture memory on a card, 10-bit or 24-bit capture formats, tearing and multi-GPU machines are unknown.
- **KWin 6 capture and cover:** without a graphics device, 6.6.4 offers no `ScreenShot2`. Its rules above are from source. The cover ran only on 5.27.
- Hyprland (did not start here), niri, COSMIC and river: source only. COSMIC matters most, because it is the only one that depends on `ext` alone.
- HDR: KWin 6 renders screenshots to 8 bits [S]; what wlroots hands out for an HDR monitor is unknown.
- Clicking "Allow" or "Deny" in the portal: I saw the question and stored the answer by hand.
- The KDE, wlr, Hyprland and COSMIC portals: source only.
- Whether GNOME gives a new fullscreen window the keyboard when a shortcut starts us. If not, the selector opens without keys.
- Design A was tried with a Python probe, not with the real `overlay.paint`. The arena size and the 36 MB total are calculated.
