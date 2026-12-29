# Clipboard on X11: handover, storage, ownership, text, tests

Extends and corrects `x11-dbus.md`. Each claim is marked **[ran]** (done here on a private Xvfb), **[read]** (source or specification) or **[searched]** (issue text or page summary only). Limits marked *chosen* are mine. Python prototypes, not Blood.

## Decisions

1. **Handover:** our own `SOCK_SEQPACKET` protocol with one descriptor (`SCM_RIGHTS`) and one reply. A spawned capture inherits one end of a socket pair. A user-started capture connects to a socket file in `XDG_RUNTIME_DIR`. Everything after that is the same code.
2. **Fallback:** if there is no `OWNED` reply, the capture re-executes itself as a small holder that runs the resident's own clipboard code, and exits when it loses the clipboard. Copying therefore never depends on the resident.
3. **Storage:** an unlinked file in a disk directory, encrypted with the existing `store` pages and a fresh key per image. The key travels in the handover message.
4. **Offer only `image/png`** plus the protocol targets. Never offer text next to an image.
5. **Keep serving running transfers after losing ownership.** GNOME-family managers take ownership before they have the data.
6. **Text in:** one hidden window, 64 KiB limit, INCR supported. Drain unwanted data; never destroy the window halfway.

## 1. Handover

| Option | For | Against |
| --- | --- | --- |
| a. D-Bus method with `h` | Bus can start the resident; `GetConnectionUnixUser` exists | Resident must accept descriptors, which `x11-dbus.md` rejects as attack surface. Fails when the bus is down. A spawned capture would need a D-Bus client only for this |
| **b. Own socket + `SCM_RIGHTS`** | **Small fixed message, reply on the same channel, death shows as end-of-file, works without a bus** | Does not start the resident; a socket file can be stale |
| b2. Same, abstract name | No stale file | No file permissions, so another user can take the name first |
| c. Named file | Simple | Leaves files after a crash, path races, no natural reply |
| d. Capture stays as owner | Needs nobody | One more process while the image is on the clipboard. `xclip` held 24.8 MB private for a 24.9 MB PNG **[ran]** |
| e. Resident opens the file | Resident controls the file | Extra round trip before encoding; useless without a resident |

Stock Flameshot uses (a) without descriptors: it sends the whole picture as a byte array, serialised by Qt, and drops the reply to `sessionBus.call` **[read: `flameshotdaemon.cpp`]**. Then it reports success even if nothing was copied. Reports match: "won't copy if started from CLI" when no daemon runs ([3328](https://github.com/flameshot-org/flameshot/issues/3328), [2496](https://github.com/flameshot-org/flameshot/issues/2496)), and "notification says copied, but it hasn't been" ([4565](https://github.com/flameshot-org/flameshot/issues/4565)) **[searched; the cause is my inference]**.

### Protocol

Request, one packet with exactly one descriptor: magic, version, kind (PNG or text), byte length, 32-byte key. Reply, one packet: `OWNED` or a refusal code.

1. The capture writes and closes its picture first, then connects. It waits at most 2 s (*chosen*).
2. The resident checks the peer's uid with `SO_PEERCRED`, exact message length, no `MSG_CTRUNC`, one descriptor, regular file, length between 1 and 64 MiB (*chosen*), stored file size equal to what the length implies.
3. It takes the clipboard, confirms with `GetSelectionOwner`, then answers `OWNED`.
4. The capture reports success only after `OWNED`. On refusal, end-of-file or timeout it becomes the holder.

**Finding the resident of the same display.** A resident on `:0` must not take a capture made on `:1` (Xephyr, `ssh -X`, a second seat), and `DISPLAY` can be spelled in several ways. So let the display answer, like the lock in `resident.md`: the resident owns the selection `_SHOT_RESIDENT` and stores its socket path as a property on the owner window. The capture asks for the owner, reads at most 108 bytes, and connects. This also makes a stale socket unreachable. Not prototyped.

**Difference from `resident.md`.** Section 4 there accepts a picture when the child exits with 0 and the file ends in `IEND`, using a file the resident opened. A command-line capture is not its child, so that rule cannot cover both cases. Here the request message means "complete" and the length and tags prove it. The exit code is then only for reaping. CLIP-1 to CLIP-3 stay valid; the small model needs the new messages.

### Failures

| Case | Result |
| --- | --- |
| Resident dies before or after `SetSelectionOwner`, without replying | Capture sees end-of-file in about 1 ms and falls back. Same for spawned and path cases **[ran]** |
| Capture times out, but the resident takes ownership later | Both hold the same image. The later one wins, the holder gets `SelectionClear` and exits. Harmless |
| Capture dies after sending | Message stays readable after the peer closed **[ran]**. Take ownership anyway: the user pressed copy |
| Resident dies after `OWNED` | Clipboard is lost unless a manager copied it. Accept; it equals any crashed owner |
| Socket file without a listener | `ECONNREFUSED` **[ran]**: fall back. Use a random socket name per start and remove it on exit |
| No `XDG_RUNTIME_DIR` | No socket; always fall back |
| Too many descriptors sent | With room for one, `MSG_CTRUNC` was set **and two descriptors still arrived**, because control space is padded **[ran]**. Close every received descriptor, not just the first |
| File shortened by the sender | `pread` returns 0 past the end **[ran]**. Never `mmap` it (SIGBUS). Abort without the zero-length end |
| File changed by the sender | The page's authentication tag fails: abort the same way |

- The descriptor shares its offset with the sender **[ran]**, so use only `pread`.
- On a socket pair made before the fork, `SO_PEERCRED` shows the resident's own pid, not the child's **[ran]**. Use it for the uid only.
- Same-user programs can replace the clipboard anyway, so uid is enough. The checks protect the resident from crashing, not the user from himself.
- A sealed memfd blocks shrinking (`EPERM` **[ran]**) but keeps the image in RAM. Encryption tags give the same protection on disk, so sealing is not needed.
- The resident handles one handover at a time, with 1 s to deliver the message (*chosen*). It never blocks: accept and read are ordinary poll events.

**Activation.** Do not start a resident just to copy. The holder costs little and ends itself. Re-execute rather than only fork: a fork keeps the capture's 25 to 35 MB (figures from `phase-3.md`). `wl-copy` uses the same pattern: it writes to a temporary file, unlinks it and serves from it **[read: `wl-copy.c`]**.

## 2. Where the PNG lives

| Place | RAM | Notes |
| --- | --- | --- |
| **Disk directory** | Page cache only, reclaimable | Recommended |
| tmpfs, memfd | Whole image, swappable, **not visible as private memory** | Would hide up to 25 MB from our own 1 MB figure |

Measured with 24.9 MB on ext4 **[ran]**: write 7 ms, read from cache 3 ms, `fsync` 10 ms, read after dropping the cache 16 ms with a worst 64 KiB chunk of 0.3 ms. A spinning disk was not tested. Do not call `fsync`: nobody needs the file after a crash.

**Finding the directory.** Try in order, skipping any that `fstatfs` calls tmpfs (`0x01021994`) or ramfs (`0x858458f6`):

1. `XDG_CACHE_HOME`, else `~/.cache`. It inherits an encrypted home.
2. `/var/tmp`. systemd describes it as the place for larger files "backed by physical storage if available" **[read: `fs-util.c`]**.
3. If both fail, `TMPDIR` or `/tmp`, even on tmpfs. A working copy is better than an error.

Fall through on `ENOSPC`, `EDQUOT`, `EROFS` and `EACCES`. `shot` currently opens its drawing pages in `TMPDIR` or `/tmp` (`apps/shot/main.blood:225`), which is RAM on many systems. It should use the same function.

**Creating it.** `O_TMPFILE` is supported by ext2/3/4, UDF, Minix, tmpfs, XFS, Btrfs, F2FS and ubifs **[read: man-pages `open.2`]**. overlayfs has it in current source; NFS has none **[read: kernel]**. The existing `store.open_scratch` (exclusive create, then unlink) works everywhere and leaves at most an empty file. Keep that one path. On NFS an unlinked open file becomes a `.nfs...` file until close.

**Encryption: yes.** Its value is limited: other local copies are plain. Klipper with "Save images", and CopyQ, write clipboard images to disk **[read]**. It still pays off, for three reasons:
- `store` already exists, so there is little new code.
- "Nothing readable remains on disk" then holds for the whole program.
- The tags detect a file that was changed or cut short.

One INCR chunk is four 16 KiB pages. `openssl speed` gave about 15 GB/s here for AES-256-GCM **[ran]**; Blood's speed is unmeasured. The resident needs two 16 KiB page buffers more, or decrypts straight into the send buffer. Keep the key in one `mlock`ed page and wipe it when the image is replaced.

## 3. Owning the selection

### Taking it
- Use a server timestamp from our own zero-length property append, as ICCCM asks, never `CurrentTime` **[read]**.
- **Use a strictly newer timestamp for every image.** CopyQ skips an update when `TIMESTAMP` and text are unchanged **[read]**; two images have the same (empty) text.
- Refuse requests older than our ownership. Always accept time 0: xclip, Qt (sometimes), GTK 4 and Chrome send it **[ran]**.

### Answering
- `TARGETS`: `TARGETS`, `TIMESTAMP`, `MULTIPLE`, `SAVE_TARGETS`, `image/png`. Type `ATOM`, format 32.
- `TIMESTAMP`: type `INTEGER`. `MULTIPLE`: process in order and write `None` for each failed pair. A request with property `None` uses the target as property name.
- Refuse a request *for* `SAVE_TARGETS`; Chromium does the same **[read]**.
- Up to 65,536 bytes: one property. Above: INCR in 65,536-byte chunks.

### INCR rules

1. **Key a transfer by (window, property).** One window may run several: GTK 4 uses one window with a different property per read **[ran]**, and `MULTIPLE` does so too.
2. **A new request on the same key replaces the old transfer.** greenclip needs this: it polls every 0.5 s and never acknowledges INCR **[read]**. Without replacement it would fill all slots.
3. **Ignore stale deletions.** Every event carries the sequence number of our last request the server had processed. Accept a delete event only if that number is not older than our last write to that property. A planted late deletion was told apart correctly **[ran]**. This also covers Qt, which deletes the property before asking **[read]**.
4. Add `PropertyChange` and `StructureNotify` to the mask we already have on that window. clipmenu uses the **root window** as requestor **[read]**, so replacing the mask could lose our own root events. Clear it after the window's last transfer.
5. On `DestroyNotify` or `BadWindow` free the slot at once; window numbers are reused.
6. After losing ownership, finish running transfers from the old file. Hold at most two files: current and previous. A third image drops the oldest transfers.
7. Stalled for 10 s: free the slot, send no zero-length end. A truncated PNG must not look complete.
8. Slots hold no data, so use 8 instead of 4 (*chosen*). CopyQ, clipman and a browser can overlap.

**Rule 6 is required, not polite [ran].** The GNOME-derived manager took ownership 1 ms after our reply, with 65,536 of 24.9 MB sent. When the owner continued, xclip later read the exact PNG from the manager. When the owner dropped its transfers, `SAVE_TARGETS` never completed.

### Who asks for what

| Program | Images asked | Gives up after | Evidence |
| --- | --- | --- | --- |
| xclip 0.13 | what you name | never | 25 MB exact **[ran]** |
| Qt 5.15, Qt 6 | `image/png` here; any image type | **5 s for the whole INCR transfer** | 25 MB in 0.09 s; 17 chunks at 0.4 s failed at 5.2 s **[ran, Qt 5]**; same code in Qt 6 **[read]** |
| GTK 3 | png, then jpeg, gif, bmp | 30 s idle | 25 MB in 0.11 s; the slow case passed in 7.2 s **[ran]** |
| GTK 4 | `image/png` here | none found | stalled transfer was still waiting after 7 s **[ran]** |
| Chrome 159 | `image/png` | 5 s without progress; up to 60 s for the first answer if we stay owner | 25 MB pasted in 256 ms **[ran]** |
| Chromium up to 146 at least, so older Electron | `image/png` | **1 s without progress** | **[read: tags 100, 120, 140, 142 to 146]** |
| arboard (Rust programs) | `image/png` | 4 s for the first answer, then **10 ms between chunks** | **[read]** |
| Firefox | `image/png`, through GTK 3 requests | GTK's | **[read]**; not run |
| mutter (GNOME) | see below | none seen | **[read]** |
| Wine | `image/bmp` or `PIXMAP` for bitmaps, `image/png` as "PNG" | not checked | **[read]** |
| xrdp | **`image/bmp` only** | not checked | **[read]** |

No size limit appears in Chromium's requestor, Qt or GTK. mutter stops at 200 MB for images and 4 MB for text.

Consequences:
- Answer promptly. Encoding on demand is what makes others fail; our PNG is finished before we own the clipboard.
- arboard's 10 ms means one loop turn must never hold back a chunk. Serve clipboard events before tray or menu work, and do no blocking D-Bus call.
- Chrome hides our failure: a stalled or late answer produced a normal paste event with a **0-byte PNG** after 5 s **[ran]**.
- Chrome 159 sent about 15 `TARGETS` requests for one paste **[ran]**.

### Clipboard managers

| Manager | Behaviour with a PNG | Effect on us |
| --- | --- | --- |
| mutter's built-in | Copies the one "best" type at every change; replaces the owner only when it disappears. **Text ranks above PNG** **[read]** | Offering text too would make GNOME keep only the text after we exit |
| csd-clipboard; MATE's (same GNOME origin) | Acts only on `SAVE_TARGETS`; uses `MULTIPLE` with INCR | Works **[ran: Cinnamon 6.0]** |
| Klipper | Reads on change if there is text, URL or image. Images are saved only if enabled (default off). Refills an empty clipboard | **[read]**; not run |
| xfce4-clipman 1.6.5 | Read our PNG once; does not take ownership | **[ran]** |
| CopyQ 7.1 | Read the full 25 MB **five times** in 1.1 s | Works **[ran]**; keep it cheap |
| parcellite 1.2.1 | Asks `TARGETS` every 0.5 s for ever; never takes the PNG | **[ran]** Our idle CPU cannot be zero beside it |
| parcellite, clipit | If `TARGETS` gets no answer, they put their last text back over us **[read]** | Never leave `TARGETS` unanswered |
| clipit with "synchronize" | Overwrites the clipboard when the mouse selection changes **[read]** | Not ours to fix |
| clipmenu | Text only; by default takes no ownership **[read]** | None |
| greenclip | Discards INCR entirely ("use too much CPU") **[read]** | Only images up to 64 KiB reach its history. Accept |

None needs `text/uri-list` for images.

**Not offering BMP** loses paste into Wine programs that want bitmaps, and through xrdp. Offering it means a second file of about 25 MB at 4K, written on every copy, because the resident cannot decode. Leave it out, document it, and revisit on a real request.

**Leaving.** On a normal quit, if `CLIPBOARD_MANAGER` has an owner, ask it for `SAVE_TARGETS` with `image/png` as the list, and keep serving until it answers or 5 s pass (*chosen*; GTK waits 10 s, arboard 100 ms **[read]**). 25 MB took 32 ms **[ran]**. If it has none, start the holder instead of losing the image. At logout skip both.

### Stock Flameshot

- On X11 it calls `setPixmap` **[read]**. Qt 5 then offered `image/png`, bmp, cur, ico, jpeg, jpg, pbm, pgm, ppm, xbm, xpm, `application/x-qt-image`, `BITMAP` and `PIXMAP` **[ran]**. Each is encoded when asked for: PNG took 0.77 s for a 4K noise image **[ran]**.
- With its JPG option, only `image/jpeg` is offered **[read]**. One user found that `image/png` then returned nothing ([1840](https://github.com/flameshot-org/flameshot/issues/1840)).
- 149 issues have "clipboard" in the title **[ran: search API]**. I read about 20 issue bodies, not the comments. Themes:
  - lost when no daemon runs, or on early exit ([557](https://github.com/flameshot-org/flameshot/issues/557));
  - desktop frozen 10 to 15 s, or a minute, after copying ([170](https://github.com/flameshot-org/flameshot/issues/170), [1179](https://github.com/flameshot-org/flameshot/issues/1179), [896](https://github.com/flameshot-org/flameshot/issues/896)). In 896, sending the notification before copying avoided it, which suggests that a blocking D-Bus call kept the owner from answering;
  - pasting fails only in Chrome and Discord ([3880](https://github.com/flameshot-org/flameshot/issues/3880), [1864](https://github.com/flameshot-org/flameshot/issues/1864)). Slow on-demand encoding against Chromium's 1 s limit would fit; unproven;
  - many Wayland reports, which this design does not address.

## 4. Text

**Copying out** (path, geometry). Same owner and handover, kind "text", at most 64 KiB, held in a fixed buffer instead of a file. Offer `UTF8_STRING`, `text/plain;charset=utf-8`, `text/plain`. Offer `STRING` only for pure ASCII, since it means Latin-1. "Copy path" replaces an image; never offer both.

**Pasting in.** The text tool runs in the capture process, so its own X11 connection asks:

1. Create one hidden window at start, listening for property changes. Send `ConvertSelection` with the key event's time and a property of ours.
2. Ask `UTF8_STRING`; if refused, `text/plain;charset=utf-8`, then `STRING` converted from Latin-1. No `TARGETS` round trip is needed.
3. Read type and size first (`GetProperty`, length 0), then in 4 KiB slices. **A single property can be huge:** Qt sent 16,777,184 bytes in one, xclip 1,048,575 **[ran]**.
4. Support INCR for short text as well: xsel used it at 60,000 bytes, in 4,000-byte chunks **[ran]**.
5. The `INCR` property may be **empty**: xclip 0.13 gives no size **[ran]**. Treat a size as a hint only.
6. Over 64 KiB: insert nothing and show a short message. Never insert a cut text silently.
7. **Drain what you do not want** by deleting the property without reading it. xclip, Qt and GTK 3 all ran to their normal end **[ran]**. After a reader destroyed its window midway, xclip did not answer the next reader for 8 s; Qt and GTK 3 did **[ran]**. That reader may have got the same window number again.
8. Limits (*chosen*): 2 s for the first answer, 2 s between chunks, 5 s in total. Afterwards keep draining in the background, use another property for the next paste, and ignore answers for the old one. Chromium alternates two properties for this reason **[read]**.
9. Never block. Typing, Escape and repaint continue while waiting; Escape cancels the paste.
10. Check UTF-8 across chunk borders, turn CRLF into LF, drop NUL and other control characters except tab and newline.

**Pasting our own data.** The capture and the resident use different connections, so the normal path works. If one process is both owner and reader, answer from memory after comparing `GetSelectionOwner` with our window. Waiting for ourselves in a blocking loop would hang.

## 5. Test plan

All of these ran headless here. Packages were unpacked with `dpkg -x` into `/tmp/p4/clip/root`, not installed.

| Oracle | Proves |
| --- | --- |
| `xclip -o` compared by bytes | INCR at 0, 1, 65,535, 65,536, 65,537 bytes and 25 MB |
| PyQt5 and GTK 3 (`/usr/bin/python3.12`) | Real toolkits decode the image; Qt's 5 s limit |
| GTK 4 (`GI_TYPELIB_PATH` to unpacked files) | Several properties on one window |
| Chrome 159 through DevTools with the `paste` editing command | A web page receives a PNG of the right size, not 0 bytes |
| csd-clipboard | `MULTIPLE`, INCR after `SelectionClear`, `SAVE_TARGETS`; then kill the resident and read with xclip |
| CopyQ, clipman, parcellite under `dbus-run-session` | Repeated reads, polling, nobody steals |
| Python raw requestor | Stall, kill, stale delete, same key twice, 9 transfers at once, root window as requestor, `MULTIPLE` with unknown targets, property `None`, old timestamp |
| Fault points around `SetSelectionOwner` | Exactly one owner after resident or capture dies; the exact PNG stays readable |
| Raw socket client | Wrong length, no or 3 descriptors, pipe, directory, shortened file, changed byte, silent peer; two residents on two displays |
| Text owners: xclip, xsel, PyQt5, GTK 3 | 0 bytes, 65,536, 65,537, 24 MB, a character split between chunks, owner that stops |
| Allocation counter, `smaps_rollup` and `Shmem` | No growth during 8 transfers; the file is not on tmpfs |
| `strings` on the raw file through `/proc/<pid>/fd` | No PNG header readable |

Most important checks: *success is reported only when `GetSelectionOwner` agrees*, and *every paste is either byte-exact or a clean failure*.

**Not available here:** greenclip is not in this Ubuntu's packages, Firefox is only a snap stub. Klipper and mutter need their desktops. An old Electron would test the 1 s limit; otherwise simulate it.

## Changes to `x11-dbus.md`

- "The resident opens the file and the child inherits it" becomes the handover above, for both start cases.
- "Do not negotiate descriptors in the resident" stays true for D-Bus.
- "Finish running transfers" after losing ownership is now proven necessary.
- 4 transfers become 8, keyed by window and property, with the sequence check.
- "Clipboard managers' handling of a large `image/png` is unknown" is answered above for four of them.

## Uncertain

- Real Xorg with a desktop, Klipper, mutter, Firefox, Wine and xrdp were read, not run. XFCE's settings daemon was not found and not read.
- gsd-clipboard itself could not be downloaded. MATE's and Cinnamon's copies stand in for it.
- xsel once refused a request sent right after its start; later requests worked. Not investigated.
- The exact Chromium version that moved from 1 s to 5 s is somewhere after 146. Which Electron versions people run is unknown.
- arboard's 10 ms limit is read only. Verify it with a small Rust or Python copy of its loop.

## Sources

**Read (relevant parts):** [xclip](https://raw.githubusercontent.com/astrand/xclip/master/xclib.c), [xsel](https://raw.githubusercontent.com/kfish/xsel/master/xsel.c), [Qt 6 clipboard](https://raw.githubusercontent.com/qt/qtbase/dev/src/plugins/platforms/xcb/qxcbclipboard.cpp), [Qt 5.15](https://raw.githubusercontent.com/qt/qtbase/5.15/src/plugins/platforms/xcb/qxcbclipboard.cpp), [Qt MIME](https://raw.githubusercontent.com/qt/qtbase/dev/src/plugins/platforms/xcb/qxcbmime.cpp), [GTK 3 selection](https://raw.githubusercontent.com/GNOME/gtk/gtk-3-24/gtk/gtkselection.c), [GTK 3 clipboard](https://raw.githubusercontent.com/GNOME/gtk/gtk-3-24/gtk/gtkclipboard.c), [GTK 4 input](https://raw.githubusercontent.com/GNOME/gtk/main/gdk/x11/gdkselectioninputstream-x11.c), [Chromium requester](https://raw.githubusercontent.com/chromium/chromium/main/ui/base/x/selection_requester.cc), [Chromium 140](https://raw.githubusercontent.com/chromium/chromium/140.0.7339.80/ui/base/x/selection_requestor.cc), [Chromium owner](https://raw.githubusercontent.com/chromium/chromium/main/ui/base/x/selection_owner.cc), [Firefox](https://raw.githubusercontent.com/mozilla-firefox/firefox/main/widget/gtk/nsClipboard.cpp), [arboard](https://raw.githubusercontent.com/1Password/arboard/master/src/platform/linux/x11.rs), [mutter manager](https://raw.githubusercontent.com/GNOME/mutter/main/src/core/meta-clipboard-manager.c), [mutter X11](https://raw.githubusercontent.com/GNOME/mutter/main/src/x11/meta-x11-selection.c), [MATE manager](https://raw.githubusercontent.com/mate-desktop/mate-settings-daemon/master/plugins/clipboard/msd-clipboard-manager.c), [Klipper](https://github.com/KDE/plasma-workspace/tree/master/klipper), [clipman](https://raw.githubusercontent.com/xfce-mirror/xfce4-clipman-plugin/master/panel-plugin/collector.c), [ClipIt](https://raw.githubusercontent.com/CristianHenzel/ClipIt/master/src/main.c), [parcellite](https://github.com/rickyrockrat/parcellite), [CopyQ](https://github.com/hluk/CopyQ/blob/master/src/platform/x11/x11platformclipboard.cpp), [clipmenu](https://raw.githubusercontent.com/cdown/clipmenu/develop/src/clipmenud.c), [greenclip](https://github.com/erebe/greenclip/blob/master/src/Clipboard.hs), [Wine](https://raw.githubusercontent.com/wine-mirror/wine/master/dlls/winex11.drv/clipboard.c), [xrdp](https://raw.githubusercontent.com/neutrinolabs/xrdp/devel/sesman/chansrv/clipboard.c), [wl-copy](https://raw.githubusercontent.com/bugaevc/wl-clipboard/master/src/wl-copy.c), [Flameshot](https://github.com/flameshot-org/flameshot/blob/master/src/utils/screenshotsaver.cpp), [ICCCM](https://raw.githubusercontent.com/freedesktop-unofficial-mirror/xorg__doc__xorg-docs/master/specs/ICCCM/icccm.xml), [open(2)](https://raw.githubusercontent.com/mkerrisk/man-pages/master/man2/open.2), [systemd](https://raw.githubusercontent.com/systemd/systemd/main/src/basic/fs-util.c).

Experiments: `/tmp/p4/clip/exp` (`own.py` owner, `ask.py` reader, `hand.py` handover, `fd.py` descriptors and files, `seq.py` stale delete, `chrome.js`). Sources: `/tmp/p4/clip/src`. Both are temporary.
