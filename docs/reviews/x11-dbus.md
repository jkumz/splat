# X11 and D-Bus clients over raw sockets

"Measured" means run here in a private Xvfb and dbus-daemon, from Python without X or D-Bus libraries. "Chosen" marks my own limits.

## Decision

1. **X11: hand-written messages.** One small function per request, fixed offsets for replies, about 25 requests.
2. **D-Bus: hand-written messages over a small bounded codec.** Writers call `put_u32`, `put_string`, `open_array`. The reader is a bounds-checked cursor plus one iterative "skip a value of this signature" routine.
3. **Protocol XML is only a test oracle.**
4. No growing queues. A message that does not fit is drained and discarded.

## Options

| Design | X11 | D-Bus | What does not fit |
| --- | --- | --- | --- |
| Hand-written | **Chosen.** Smallest, constant memory. Wrong offsets need golden tests | Alone it breaks on `a{sv}`: unknown keys and variants must be skipped | Variants |
| Generated from XML at build | Correct offsets (x11rb does this), but needs an XML reader and generator | zbus offers one. Our interfaces are few and stable | Variants still need a codec |
| Dynamic codec | No gain: X11 data is not self-describing | sd-bus handles anything, but grows buffers with `realloc` | Fixed memory, unless bounded |
| Bounded codec plus hand-written calls | Not needed | **Chosen** | Messages above our limit |

## Blood: reuse and allocation

| Need | Status |
| --- | --- |
| Connect by path | `std.os.unix_connect` exists. It rejects NUL, so `unix:abstract=` bus addresses need our own `connect` declaration |
| Send file descriptors | `sendmsg`, `recvmsg` and header layouts exist in `std/os/net.blood` and `ktls.blood`, but are private and serve TLS. Declare our own |
| Waiting | `std.os.Libc.poll` with `PollBatch`: 16 descriptors, by value |
| Integers | `std.bytes.load_*` and `store_*_slice` work on slices |
| Child start | `run_bytes` captures into growing `Vec`s and waits: unsuitable. Call `ProcSys.spawn_attrs` with `argv` and `envp` built at start. Whether that call copies `Vec<str>` is **unchecked** |
| Child exit | `std.sys` signals (`signalfd`) |
| Buffers | One `Vec` at full capacity, made at start. Avoid building `str` over 23 bytes, which allocates (earlier audit, s8) |

`pkg/ui/linux` is no base: its D-Bus code calls libdbus, its X11 code calls xcb, and its clipboard owner sends text only, without INCR. Of the prototypes, `mini.c` returns empty success to unknown methods, and `hold.c` lacks INCR and uses `CurrentTime`. `steal.c` is a good clipboard-loss test.

## Messages

**X11, resident**
- Setup with MIT-MAGIC-COOKIE-1, `InternAtom`, `CreateWindow` (hidden), `ChangeWindowAttributes`, `GetInputFocus` (as a sync).
- Hotkey: `GetKeyboardMapping`, `GetModifierMapping`, `GrabKey`, `UngrabKey`. Events `KeyPress`, `MappingNotify`.
- Clipboard: `SetSelectionOwner`, `GetSelectionOwner`, `ChangeProperty`, `GetProperty`, `DeleteProperty`, `ConvertSelection`, `SendEvent`. Events `SelectionRequest`, `SelectionClear`, `SelectionNotify`, `PropertyNotify`, `DestroyNotify`.

Measured: Print appeared on **two** keycodes (107 and 218). Grab each one with every combination of Caps, Num and Scroll Lock: 16 grabs.

**X11, capture**
- `QueryExtension`; RandR `QueryVersion`, `GetMonitors` (active only).
- MIT-SHM `QueryVersion`, `AttachFd`, `GetImage`, `Detach`; core `GetImage` as fallback.
- XFixes `QueryVersion`, `GetCursorImage` (premultiplied ARGB).

`AttachFd` sends our memfd, so X11 never needs to receive a descriptor. Measured: a memfd sealed against resizing was accepted and matched core `GetImage` exactly at 3840x2160 (17 ms).

BIG-REQUESTS is unnecessary: requests fit the core 262,140-byte limit.

**D-Bus**
- Login: a zero byte, `AUTH EXTERNAL <hex uid>`, wait for `OK`, optional `NEGOTIATE_UNIX_FD`, `BEGIN`.
- Bus calls: `Hello`, `RequestName` (do not queue), `AddMatch`, `GetNameOwner`. Signals: `NameOwnerChanged`, `NameLost`.
- Every object answers `Peer.Ping`, `Peer.GetMachineId`, `Introspect`, `Properties.Get/GetAll/Set`. Anything else gets `UnknownMethod`.
- Own interface: `Capture`, plus the stock `captureScreen` name.
- Tray: call `RegisterStatusNotifierItem`. Answer `Activate`, `SecondaryActivate`, `ContextMenu`, `Scroll`; emit `NewIcon`, `NewStatus`. Icons are big-endian ARGB.
- Menu: `GetLayout`, `GetGroupProperties`, `GetProperty`, `Event`, `EventGroup`, `AboutToShow`, `AboutToShowGroup`; emit `LayoutUpdated`.
- Notifications: `Notify`; optionally `ActionInvoked` and `NotificationClosed`.
- Portal later: match `Response` on the predicted path **before** calling, then compare the returned handle. `Screenshot` returns a URI, not a descriptor. Capture may negotiate descriptors.

## Fixed sizes (all chosen)

| Buffer | Bytes | Reason |
| --- | --- | --- |
| X11 receive | 4,096 | Events are 32 bytes. Long replies are parsed as they stream: setup measured 2,596, key map 6,976 (possible maximum 252,992) |
| X11 send | 4,096 | 16 grabs are 256 bytes |
| `.Xauthority` read | 4,096 | Scanned entry by entry |
| D-Bus receive | 16,384 | One whole message |
| D-Bus send | 16,384 | 22 px and 44 px icons are 9,680, plus text |
| INCR chunk | 65,560 | 65,536 data plus 24 header |
| **Resident total** | **110,616** | Plus small tables: 4 transfers (refuse a fifth), 8 D-Bus calls, 32 X11 replies |
| Descriptor control buffer | 32 | Up to 4 descriptors |
| Monitors | 16 entries | Fail clearly above it |
| Cursor (capture) | 262,144 | 256x256; a larger cursor is omitted |
| Monitor pixels (capture) | width x height x 4 | 33,177,600 at 4K; checked multiplication |

Measured INCR to xclip, 25 MB, all byte-exact: 4 KiB chunks 0.90 s, 16 KiB 0.24 s, 64 KiB 0.08 s, 248 KiB 0.06 s.

The D-Bus standard allows 128 MiB messages, 64 MiB arrays, 255-byte signatures, and 32 array plus 32 struct levels. Our message limit is smaller.

## Loop

One `poll` over X11, D-Bus and `signalfd`. The timeout is the nearest deadline.

1. Flush pending output.
2. Read at most 32 messages per socket (chosen), so neither starves the other. Leave D-Bus input unread while its send buffer is occupied.
3. Read D-Bus in two exact steps: 16 header bytes, then that message's remainder. Descriptors then cannot be credited to the wrong message.
4. Turn each message into a small fixed event, then run the state code.
5. Advance each clipboard transfer by at most one chunk.

Match X11 replies by 16-bit sequence number, with a sync at least every 32,768 replyless requests.

**Clipboard.** The capture child writes the PNG to an unlinked file opened by the resident and inherited at spawn, so the resident needs no D-Bus descriptor passing. Prefer a disk directory: tmpfs would use RAM that the private figure hides.

1. Get a real server timestamp from a property change, take ownership, confirm it.
2. Offer `TARGETS`, `TIMESTAMP`, `MULTIPLE` (required), `image/png` and `SAVE_TARGETS`. Accept at most 8 `MULTIPLE` pairs.
3. Select property and destroy events on the requestor **before** writing the `INCR` property.
4. Sync to catch allocation errors, then send `SelectionNotify`.
5. On each delete event, `pread` a chunk, then write its header, so a shortened file cannot corrupt the stream. Finish with a zero-length chunk.

Before a normal exit, ask `CLIPBOARD_MANAGER` for `SAVE_TARGETS` and keep serving until it answers.

## Failures and timeouts (times chosen)

| Case | Response |
| --- | --- |
| X server gone | Exit non-zero; the session restarts us |
| D-Bus gone | Keep hotkey and clipboard. Reconnect after 1, 2, 4 … 60 s, then repeat name, matches and tray |
| Hotkey taken | `BadAccess` (measured). Release partial grabs, notify once, keep tray and D-Bus |
| Another program holds the keyboard | Hotkey does not arrive; document it |
| Name owned | `RequestName` returned 3 (measured): call `Capture` on the owner, exit |
| No tray host | `ServiceUnknown` (measured). Watch for the watcher's owner change, then register again |
| D-Bus call unanswered | 5 s; login 5 s. Notifications never block a capture |
| Ownership lost mid-transfer | Finish running transfers, accept no new ones, close the file |
| Requestor dies | `DestroyNotify` (measured) or `BadWindow`: free the slot |
| Requestor stalls | Drop after 10 s idle. Do **not** send the zero-length end: it would mark a truncated PNG as complete |
| Oversized D-Bus message | Count down and discard. Measured: 32 MB drained through 4 KiB reads in 0.07 s |
| Malformed framing | Close the connection |
| Monitor change during capture | `BadMatch`: reread monitors, retry once |
| Pixel format not 32-bit little-endian with 8-bit masks | Clear error |

## Hostile input

X.Org's 2013 advisory blames client libraries for trusting server sizes. D-Bus's 2022 flaws were bad signature nesting, array lengths not divisible by element size, and foreign byte order combined with descriptors.

- Widen lengths to 64 bits and compare with the bytes remaining.
- Reject any byte order except little-endian.
- Skip values iteratively with a fixed 64-entry stack.
- Receive descriptors close-on-exec. If control data is truncated, close them and the connection.
- Do not negotiate descriptors in the resident. Measured: the bus then refuses to deliver them.
- dbus-daemon disconnected the sender of all three malformed bodies tried, not us. Check anyway; dbus-broker was not run.
- Any same-user program can call `Capture`: ignore repeats while one runs, and accept no command or path.

## Tests

| Oracle | Proves |
| --- | --- |
| Raw Python X server and bus | Golden bytes, replies split anywhere, wrong sequence, silence, closure |
| xclip, plus a slow Python reader | INCR integrity at 0, 1, 65,535, 65,536, 65,537 bytes and 25 MB; stall; kill |
| `steal.c` | Loss during transfer |
| xdotool | Hotkey with each lock combination and both keycodes |
| Core `GetImage` or `xwd` | Shared-memory pixels |
| busctl | Calls (worked here), properties, introspection |
| dbus-monitor | Signals |
| Python fake watcher, menu host, notifier | Restart, late arrival, no reply |
| Mutation fuzzing of both readers | No crash, overread, allocation or endless loop |
| strace and a heap budget of 0 | No `mmap` or `brk` after start. The budget does not see C `malloc` (s8) |

## Uncertain

- No real tray host was tested. KDE, XFCE and GNOME's extension differ in object paths and menu calls. Hosts use `org.kde.*` names; the specification says `org.freedesktop.*`.
- Real Xorg, several monitors and 30-bit colour were not tested.
- Clipboard managers' handling of a large `image/png` is unknown.
- All numbers come from Python, not Blood. Blood's runtime alone keeps about 202 KiB of free lists per thread (s7), so probe 0.3 must confirm the 1 MB target.

## Sources

**Read (relevant parts):** [D-Bus spec](https://raw.githubusercontent.com/d-bus/dbus/master/doc/dbus-specification.xml), [session limits](https://raw.githubusercontent.com/freedesktop-unofficial-mirror/dbus__dbus/master/bus/session.conf.in), [ICCCM](https://raw.githubusercontent.com/freedesktop-unofficial-mirror/xorg__doc__xorg-docs/master/specs/ICCCM/icccm.xml), [BIG-REQUESTS](https://raw.githubusercontent.com/freedesktop-unofficial-mirror/xorg__proto__bigreqsproto/master/specs/bigreq.xml), [RandR](https://raw.githubusercontent.com/freedesktop-unofficial-mirror/xorg__proto__randrproto/master/randrproto.txt), [XFixes](https://raw.githubusercontent.com/freedesktop-unofficial-mirror/xorg__proto__fixesproto/master/fixesproto.txt), [MIT-SHM text](https://raw.githubusercontent.com/freedesktop-unofficial-mirror/xorg__proto__xextproto/master/specs/shm.xml) (predates `AttachFd`; I used the installed `shmproto.h`), [server SHM code](https://raw.githubusercontent.com/XQuartz/xorg-server/master/Xext/shm.c), [dbusmenu XML](https://raw.githubusercontent.com/iovxw/ksni/master/spec/DBusMenu.xml), [portal Request](https://raw.githubusercontent.com/flatpak/xdg-desktop-portal/main/data/org.freedesktop.portal.Request.xml), [sd-bus socket](https://raw.githubusercontent.com/systemd/systemd/main/src/libsystemd/sd-bus/bus-socket.c), [dbus-broker message](https://raw.githubusercontent.com/bus1/dbus-broker/main/src/dbus/message.h), [x11rb](https://raw.githubusercontent.com/psychon/x11rb/master/README.md) and [zbus](https://raw.githubusercontent.com/z-galaxy/zbus/main/README.md) READMEs.

**Read only as an automatic page summary:** [tray item](https://specifications.freedesktop.org/status-notifier-item/0.1/status-notifier-item.html), [tray icons](https://specifications.freedesktop.org/status-notifier-item/0.1/icon-pixmap.html), [tray watcher](https://wiki.freedesktop.org/www/Specifications/StatusNotifierItem/StatusNotifierWatcher/), [notifications](https://specifications.freedesktop.org/notification/1.2/protocol.html), [clipboard manager](https://www.freedesktop.org/specifications/clipboard-manager-spec/), [X.Org 2013 advisory](https://www.x.org/Development/Security/Advisory-2013-05-23/), [D-Bus 2022 advisory](https://openwall.com/lists/oss-security/2022/10/06/1).

**Seen only in search results:** nothing relied on. **Not read:** core X11 protocol text and EWMH. The experiment's core encodings came from memory and the server accepted them. EWMH concerns the selector window.

Experiments: `evidence/wire-x11.py`, `evidence/wire-dbus.py`.
