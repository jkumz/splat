# Wayland: the wire client, keyboard, pointer and cursors

[R] ran here, [S] read in source or specification, [G] guess. Compositors: sway 1.9, labwc 0.7.1, mutter 46.2, weston 13, all headless. Capture, covering the screen, clipboard, hotkey and pins are in the other two reviews. Numbers marked "chosen" are my limits.

## Recommendations

1. **Write the messages by hand**, as in `x11`. One small function per request, fixed offsets per event. The protocol XML stays a test oracle that checks every opcode, size and version.
2. **Read the socket in batches with `recvmsg` into 4,096 bytes, and keep received files in a queue.** Files can come before their message. One table says which events carry a file; it must also cover objects we already destroyed.
3. **Never leave the socket unread for long.** sway 1.9 and labwc 0.7.1 kept only about 420 unread pointer movements, 0.4 s of a 1 kHz mouse, then dropped us [R]. Read during long work, and join movements.
4. **Ask a seat only for what it announced.** `get_touch` without a touch screen is a fatal error in sway and **crashed mutter 46.2, so the whole session** [R].
5. **Read the keymap with a small parser of our own**, straight from the file in 4 KiB pieces, into about 30 KiB of fixed tables. The prototype equals libxkbcommon for all 1,014 keymaps tried, in the text of three library versions [R].
6. **Keep the current typing rules** (`typed`, `dead_mark`, `dead_alone`). Do not load libxkbcommon: 0.6 MB private memory for one keymap, 0.7 MB with its compose table [R].
7. **Cursors: `cursor-shape-v1`, else pictures of our own through `wl_shm`.** GNOME has cursor-shape only since 48 [S], so Ubuntu 24.04 needs the pictures [R].
8. **Bind `wl_seat` at version 5 to 8.** Collect pointer events until `frame`. Add up `axis_value120`; use `axis` only where no steps came.
9. **Repeat keys ourselves, with one `sync` out at a time**, so a slow compositor cannot make a released key run on.
10. **Leave out** text-input-v3, touch and tablets in phase 6. Tablet pens are the first to add later.
11. A lost or silent compositor ends the selector with an error. There is no reconnecting.

## 1. The wire client

### Handwritten or generated

| Design | Size and safety | Fits us? |
| --- | --- | --- |
| Handwritten builders and readers | About 25 requests and 30 events. Constant memory. A wrong opcode or offset is possible, so test against the XML | **Yes.** Same shape as `x11` and `bus` |
| Tables from XML by a script | Correct by construction. Many interfaces in the XML are of no use to us. Needs a script, generated files and a generic reader | No. A reader must know the script, the table and the interpreter |
| Generated code, as others do | `wayland-scanner` gives 6,760 lines for wayland.xml, go-wayland's file has 6,960 [R] | No |

### Bytes

All numbers are little-endian 32-bit words on our targets (the protocol uses the host's order) [S].

```
word 0  object id
word 1  size << 16 | opcode        size counts these 8 bytes too, and is a multiple of 4
int uint object new_id  1 word     fixed   1 word, signed 24.8
string  length with the final 0, bytes, 0, padding to 4      a null string has length 0
array   length in bytes, bytes, padding to 4                 fd  no bytes, only SCM_RIGHTS
bind    name, string interface, version, new id              the only new_id with a string
```

Requests (R) and events (E) by number, printed from the XML by `opcodes.py` [R]:

| Interface | Numbers |
| --- | --- |
| `wl_display` = object 1 | R 0 sync(new), 1 get_registry(new). E 0 error(object, code, string), 1 delete_id(id) |
| `wl_registry` | R 0 bind. E 0 global(name, string, version), 1 global_remove(name) |
| `wl_callback` | E 0 done(word). The object is gone afterwards |
| `wl_compositor` | R 0 create_surface(new), 1 create_region(new) |
| `wl_surface` | R 0 destroy, 1 attach(buffer, x, y), 3 frame(new), 5 set_input_region, 6 commit, 8 set_buffer_scale, 9 damage_buffer(x, y, w, h). E 0 enter, 1 leave, 2 and 3 since version 6 |
| `wl_shm` / pool / buffer | R 0 create_pool(new, file, size) / 0 create_buffer(new, offset, w, h, stride, format), 1 destroy / 0 destroy. E buffer 0 release |
| `wl_seat` | R 0 get_pointer, 1 get_keyboard, 2 get_touch, 3 release. E 0 capabilities (1 pointer, 2 keyboard, 4 touch), 1 name |
| `wl_keyboard` | R 0 release. E 0 keymap(format, **file**, size), 1 enter(serial, surface, array), 2 leave(serial, surface), 3 key(serial, time, key, state), 4 modifiers(serial, pressed, latched, locked, group), 5 repeat_info(rate, delay) |
| `wl_pointer` | R 0 set_cursor(serial, surface, x, y), 1 release. E 0 enter(serial, surface, x, y), 1 leave(serial, surface), 2 motion(time, x, y), 3 button(serial, time, button, state), 4 axis(time, axis, value), 5 frame, 6 axis_source, 7 axis_stop(time, axis), 8 axis_discrete(axis, steps), 9 axis_value120(axis, value) |
| `wp_cursor_shape_manager_v1` / device | R 1 get_pointer(new, pointer) / 0 destroy, 1 set_shape(serial, shape) |
| `xdg_wm_base` | R 3 pong(serial). E 0 ping(serial) |

### Files in SCM_RIGHTS

- The files of one `sendmsg` arrive with the **first byte** of its data [R]. libwayland puts up to 28 files on the first piece of its buffer, whatever message they belong to [S]. So a file can come before its message, never after it.
- One `recvmsg` never mixes the files of two sends: it stops before the second [R]. So 28 is the most per read, and the control buffer needs 16 + 28 × 4 = 128 bytes. With too little room the kernel drops the rest and sets `MSG_CTRUNC` (8) [R].
- Only `wl_keyboard.keymap` and the `send` events of clipboard sources bring us files, among all interfaces we may use [R, from the XML]. Not used: dmabuf feedback, drm-lease, colour management.
- **A destroyed keyboard can still get a keymap.** libwayland remembers for each dead object which events have files, and closes them [S]. Without this, the next keymap would read a wrong file.
- Rule: queue of 56 files (chosen). Before a read, 28 places must be free, else the connection is broken. Receive with `MSG_CMSG_CLOEXEC`. After every complete message check that a message with a file found one.

### Object numbers

- We choose 1 to 0xFEFFFFFF, the server 0xFF000000 and up [S]. The server demands that a new number is at most one above the highest used. A gap kills the connection **without an error message** [R].
- After a destructor the number stays reserved until `delete_id`. sway and mutter accepted immediate reuse [R], but late events for the old object would then hit the new one. Always wait.
- Table: 256 entries of kind and state (free, live, dead), chosen. Take the lowest free one. A second table of 32 entries for server objects (clipboard offers). No room is an error, not growth.
- An event for a dead object is skipped, with its files closed. For a number never used it means nonsense: end. A **null surface** in `enter` or `leave` is normal after we destroyed the surface.

### Reading and writing

- One `poll` over all descriptors. `recvmsg` with `MSG_DONTWAIT`. Handle all complete messages, move the rest to the front of the buffer. A partial message is less than 4,096 bytes, so there is always room.
- Refuse a size below 8, not divisible by 4, or above 4,096. libwayland cannot build a longer message [S]. Check every field against the size, and strings for their final 0.
- Collect requests in 4,096 bytes and send once per turn. Small writes are costly: a stopped sway took only 3,336 bytes in 12-byte writes, while 4 KiB writes got 180,224 bytes into a socket pair [R].
- `EAGAIN` on send: poll for writing **and reading**, at most 5 s (chosen), then give up. A compositor waiting for us to read would otherwise wait for ever.
- A request with a file: flush first, then send this message alone with its file. If `sendmsg` took only a part, send the rest **without** the file.
- **`EPIPE` or `ECONNRESET` on send is not the end.** Read what is left first; the reason is in there. This is what libwayland does [S], and the probes needed it [R].

### Starting and versions

`WAYLAND_SOCKET` (a number; make it close-on-exec), else `WAYLAND_DISPLAY`, absolute or below `XDG_RUNTIME_DIR`, at most 107 bytes [S]. Check with `SO_PEERCRED` that the other side is our user.

| Interface | Bind | At least | Seen: sway, labwc, mutter 46, weston 13 [R] |
| --- | --- | --- | --- |
| `wl_compositor` | 4 to 6 | 4 (`damage_buffer`) | 6, 5, 6, 5 |
| `wl_shm` | 1 | 1 | 1, 1, 1, 1 |
| `wl_output` | 2 to 4 | 2 (`scale`, `done`) | 4, 4, 4, 4 |
| `wl_seat` | 5 to 8 | 5 (`frame`) | 8, 8, 8, none headless |
| `wp_cursor_shape_manager_v1` | 1 | optional | 1, 1, none, none |
| `xdg_wm_base` | 1 to 2 | with xdg windows | 2, 2, 6, 5 |

Bind min(offered, ours). A higher version, version 0, a wrong name or a wrong interface are fatal, each with a clear text [R]. Seat 9 and 10 bring nothing we need; 10 moves key repeat to the compositor [G]. Allow 128 globals (seen 44 at most), skip unknown ones, and keep `global_remove` for outputs and seats.

**Start sequence, two round trips until every surface may draw:**

1. `get_registry`, `sync`. The answer was 844 to 2,044 bytes.
2. Bind everything. Create one surface per output with its role, commit without a buffer, `sync`. Outputs, seat capabilities and `configure` arrive. Two configures per surface came; answer the last. Measured from connecting: 0.27 ms on sway with two outputs [R].
3. In one write: `ack_configure`, pool and buffer, attach, damage, commit, `get_pointer` and `get_keyboard` for announced capabilities. Then keymap, repeat_info, enter and modifiers arrive.

### Bugs of others

| Client | Bug | Our guard |
| --- | --- | --- |
| go-wayland [S] | Room for one file; a file is taken by whichever message is read; a short read is an error; events of a removed object end the client | Queue, whole-message buffer, dead state |
| wayland-rs [S] | No retry on `EINTR` until 0.3.3. Its own backend buffers without limit since 0.3.12. Files leaked after sending in early versions | Loop on `EINTR`; fixed buffer with a deadline |
| wayland-rs [S] | Requests could name a destroyed object until 0.3.15 | Assert that an object is live before naming it |
| libwayland [S] | An unread client is dropped at 4,096 bytes on the server. Newer sway, mutter and KWin raise this; sway and mutter to 1 MiB | Read in time |
| foot's notes on sway [S] | `leave` and keys without an `enter`; `leave` with a null surface | Accept in any order |

zig-wayland was not reachable from here. smithay's client side is wayland-rs. sway's own clients and most single-header ones use libwayland. `pkg/ui` of Blood does too, with libxkbcommon, so it is no base [S].

## 2. Keyboard

### What the compositor sends

- Key codes are Linux codes; **add 8** for the keymap.
- The file was 64 kB (mutter, sealed memfd, readable and writable) and 66 kB (sway, a deleted file in /dev/shm, **not** sealed against shrinking) [R]. So use `pread`: mapping an unsealed file can end us with SIGBUS, and `pread` on a pipe fails instead of waiting. The size includes a final 0.
- The keymap may come before `enter` and again at any time. sway sends another one whenever another keyboard types [S]. wtype brought a keymap of 24 kB with letters on codes 1 and up [R]. **Never read shortcuts from raw codes**, except as below.
- `enter` lists keys that are already down. They must neither type nor act: a key held at the start would otherwise act at once. With wtype the first letter came this way, followed by its release [R].
- `modifiers` follows `enter` and gives masks and a group. Bits 0 to 7 are the real modifiers. Higher bits are virtual ones in the order of `virtual_modifiers`; no compositor here sent them, but the prototype handles them [R].
- Format 0, a broken keymap, or none after 1 s: close the file, type nothing, but let raw code 1 (Escape) cancel and 28 (Enter) accept. The user must always get out.

### Options for symbols

| Option | Private memory | Tradeoff | Fits? |
| --- | --- | --- | --- |
| Parser of the compiled text | 30 KiB fixed | About 450 lines in Python [R]. Only one writer exists in practice, libxkbcommon | **Yes** |
| libxkbcommon, loaded when typing starts | 430 to 560 kB per keymap plus 120 kB for compose; 0.6 to 1.1 ms to parse, 1.6 to 5.7 ms for compose [R] | Exact by definition, but shortcuts need symbols from the first key, so it loads always. C allocations we cannot bound | No. It is the test oracle |
| text-input-v3 for typed text | Small | Gives nothing without an input method. Shortcuts still need keys | Not instead |

### The keymap's text

libxkbcommon 1.0.3, 1.6.0 and 1.13.3 compiled the 590 layouts and variants of `base.lst`, its 208 options and random mixes of two to four layouts: 1,014 keymaps each. Three did not compile, `custom` among them. Sizes: 61.9 to 90.6 kB (1.0.3 and 1.6), 30.3 to 49.9 kB (1.13) [R].

```
xkb_keymap { xkb_keycodes "n" { minimum = 8; <AE01> = 10; indicator 1 = "Caps Lock"; alias <A> = <B>; };
 xkb_types "n" { virtual_modifiers NumLock,Alt,ScrollLock=0x8000;
   type "T" { modifiers= Shift+LevelThree; map[Shift]= 2; preserve[Shift]= Shift; level_name[1]= "B"; }; };
 xkb_compatibility "n" { interpret.repeat= False; interpret Num_Lock+AnyOf(all) { virtualModifier= NumLock;
   useModMapMods=level1; repeat= True; action= LockMods(modifiers=NumLock); }; indicator "x" { ... }; };
 xkb_symbols "n" { name[Group1]="German"; key <AC01> { [ a, A, ae, AE ] };
   key <RTSH> { type= "TWO_LEVEL", repeat= No, virtualMods= Alt, groupsClamp,
     symbols[Group1]= [ a, A ], actions[Group1]= [ NoAction(), SetMods(modifiers=Shift) ] };
   modifier_map Shift { <LFSH>, <RTSH> }; }; };
```

What differs between versions: 1.13 writes `symbols[1]` for `symbols[Group1]`, key symbols as numbers (`0x1008ff14`), values for virtual modifiers (`=0x8000`), and leaves out unused types. Names change too (`guillemotleft`, `guillemetleft`). Accept both. 64 of 140 sampled keymaps fail if numbers are not read [R].

**The parser must do** (all found by comparing or in the source):

1. Read key names and codes. Skip aliases, indicators, names and actions by counting brackets.
2. Keep types with masks over real and virtual modifiers. Virtual ones get their meaning only at the end, from `modifier_map`.
3. Keep every `interpret`, in order. The first that fits decides, also if it sets nothing. They give keys their virtual modifiers and the repeat flag. A key that none fits repeats. `level1` rules count only for the first level.
4. Skip those rules for keys with `actions`; use `virtualMods` instead. **A key with no symbol can carry them** (Neo layout): my first version dropped such keys, and 71 keymaps were wrong.
5. Guess missing types from symbols as libxkbcommon does: ONE_LEVEL, TWO_LEVEL, ALPHABETIC, KEYPAD and the four FOUR_LEVEL ones. This needs "is lower" and "is upper", which `x11.keys` already has in `upper`.
6. A type entry whose modifiers stand for nothing never matches.
7. Question: fold the group into the keymap's groups, then into the key's (wrap, clamp or redirect), mask, find the entry, take the level. Caps Lock makes a capital only if the type did not use it, with `preserve`.
8. Several symbols on one level never occur in the 3,042 files. Take the first; libxkbcommon's one-symbol call gives none.

**Result:** 0 differences for every key code, 256 modifier states and up to 5 groups: 354 million states per library version. The same for 1.13 with virtual modifier bits set: 708 million. With only codes to 255 and the small name table: 0 differences for the kept symbols with 1.6 and 1.13 [R]. The oracle for all three texts was libxkbcommon 1.6. Upper and lower case came from libxkbcommon as well, so the case rules in Blood need their own test.

### Fixed memory

Codes above 255 can go, as X11 cannot reach them either. Only the rare dollar and euro keys (442, 443) type anything there [R].

| Table | Limit | Seen, small / all codes | Bytes |
| --- | --- | --- | --- |
| Key names, by code | 256 | 246 / 509 | 1,024 (32-bit hash) |
| Virtual modifiers | 24 | 9 | 192 |
| Types | 48 | 24 | 576 |
| Type entries | 384 | 152 | 3,456 |
| Interprets | 192 | 128 | 1,920 |
| Rows (key and group) | 1,024 | 409 / 599 | 4,096 |
| Symbols | 4,096 | 1,388 / 1,578 | 16,384 |
| Keys | 256 | 256 | 2,816 |
| **Tables** | | | **30,464** |

This is about today's X11 key map. The text needs a read buffer of 4,096 and a word of 64 bytes, on the stack or shared. Other limits: text 1 MiB, 4 groups, 64 levels, bracket depth 8. Over a limit is an error, never a cut.

Symbol names: 2,638 known, no two share an FNV-1a hash of 32 bits. The 1,840 that type, wait, move or set modifiers take 14,720 bytes of constant data as hash and symbol [R]. `names_reduced.py` builds the list. Unknown names give no symbol. `U20AC` and `0x...` are read as numbers.

**Shape in Blood:** one package `keys` with `typed`, `letters` and the case rule, moved out of `x11`. The parser offers the same `symbol` and `symbol_in` as `x11.KeyMap`, so `key_of` and `typed_by` stay as they are. The shortcut fallback over groups works unchanged.

### Repeat

- `repeat_info(rate per second, delay ms)`: 25 and 600 on sway and labwc, 33 and 500 on mutter [R]. Rate 0 means never; it can change at any time. Refuse negative values. Limits (chosen): rate at most 100, delay 100 to 5,000 ms.
- The last pressed key that repeats starts the clock. Its release, `leave`, a new keymap or a lost keyboard stop it. Release of another key does not. A pressed modifier does not stop it, but the next repeat uses the new state.
- Before each repeat read all waiting events. Send `sync` with a repeat and allow the next only after its answer. A late clock gives one repeat, not many [G: my design; not run].

### Input methods and touch

text-input-v3 needs enable, content type, cursor place, commit counting, preedit drawing and deleting around the cursor: 8 requests and 6 events for the text object. sway and mutter offer it, weston 13 only version 1 [R]. Without it, layouts and dead keys work (the Compose key does not, as in X11); Chinese, Japanese and Korean input does not, the same as our X11 version. Not worth it now. Pasting covers the need.

Touch is not turned into pointer events [G]. A pen moves the pointer in sway for clients without the tablet protocol [G], without pressure. Leave both out and say so in the README.

## 3. Pointer

Seen in order [R], one line per `frame`:

```
enter(serial, surface, x, y)         motion(time, x, y)         button(serial, time, 272, 1)   273 right, 274 middle
wheel    axis_source(0) axis_value120(0, 120) axis(time, 0, 15.0)      mutter: axis 10.0, then an empty frame
finger   axis_source(1) axis(time, 0, 3.0)
finger up  axis_source(1) axis_stop(time, 0)                           mutter: sometimes only the source
```

- Collect into one record and act at `frame`. Empty frames are normal. Positive is down; X11 button 4 is a step of -1.
- Wheel: add value120 per axis and act on each full 120, keep the rest, clear it when the direction turns. Seats 5 to 7 send `axis_discrete`, whole steps, instead. Finger: act on each 15 units (chosen) and clear at `axis_stop`. **Do not use both** for the same frame.
- **While a button is down all motion goes to the first surface**, also over another output: x was 2,500 on a surface 1,280 wide [R]. Add the output's place to get desktop coordinates. `leave` and `enter` come only after the **last** button is up. So drags over several monitors work without a grab, and coordinates may lie outside the surface.
- Two outputs can have different scales. Convert through the output of the surface, not of the pointer. Fixed values have 8 bits of fraction; keep them until after scaling.
- `leave` during a drag (compositor took the grab): finish or cancel the drag, never wait for the release.

### Cursors

| | cursor-shape-v1 (**first**) | Own pictures by `wl_shm` (**fallback**) | Theme files of the user (no) |
| --- | --- | --- | --- |
| Cost | 2 requests, no memory | 9 shapes; one of 64×64 is 16 KiB | A reader for a file format and theme paths |
| Look | The user's theme, right size and scale | Ours | The user's |
| Where | sway 1.9, labwc 0.7.1, KWin 6 [G], GNOME 48 | Everywhere, worked with sway [R] | Everywhere |

Shapes for our nine: crosshair 8, default 1, move 13, ew_resize 26, ns_resize 27, nwse_resize 29 (top left, bottom right), nesw_resize 28 (top right, bottom left). `text` is 9.

Rules: use the serial of the latest **enter**. A stale serial is ignored, an unknown shape is fatal [R]. Set the cursor again after every enter, or it stays undefined. Own pictures: two buffers of 64×64 (32 KiB), drawn with `raster` when the shape changes, the hot spot in surface units; reuse a buffer only after `release`.

## 4. When the compositor misbehaves

| Case | Seen | Do |
| --- | --- | --- |
| It dies | Read gives 0, write gives `EPIPE` [R] | Exit with an error. The kernel frees windows and grabs |
| `wl_display.error` | Text such as `invalid version for global wl_seat (42): have 8, wanted 9` [R] | Print object kind, code and at most 200 bytes, letters below 32 replaced. Exit |
| It hangs | Connecting still works, the registry never answers [R] | 5 s at the start. Later: 10 s without the answer to a `sync` that we need |
| Nonsense | | Any broken rule ends the connection |
| We hang | sway keeps its own shortcuts [S], but our window covers all | Keep `alarm` from the X11 version |
| We are slow | Dropped after about 420 events [R] | Read at least each 100 ms: between strips, PNG rows and while fonts are found |

**Ping:** answer `xdg_wm_base.ping(serial)` with `pong` at once, also during long work. mutter sent one with the first pointer movement [R] and calls a window dead after 5 s, wlroots after 10 s [S]. Layer-shell windows get none; with only those, do not bind `xdg_wm_base` at all.

Keep one stage for reading: it answers pings, joins movements of the same pointer and puts at most 256 events (chosen) in a ring. When the ring is full, stop with an error: a lost release is worse than an end.

## 5. Buffers

| What | Bytes |
| --- | --- |
| Receive, send | 4,096 + 4,096 |
| Control data, file queue | 128 + 224 |
| Objects | 256 × 2 + 32 × 2 |
| Event ring | 256 × 24 = 6,144 |
| Key tables | 30,464 |
| Cursor pictures, only without cursor-shape | 32,768 shared |
| **Sum without pictures** | **45,728**, against 74,752 in X11 (32,768 of them events) |

## 6. Test plan

| Oracle | Proves |
| --- | --- |
| Fake compositor in Python (raw socket) | Every split of the bytes, files early, many and unwanted, silence, closing, wrong sizes, unknown objects, dead objects, full socket |
| Protocol XML | Each opcode, argument order and version. The program lists them, a script compares |
| libxkbcommon by `src/oracle.c` | The Blood parser over all 3,042 keymaps, and `hand/` for rare forms |
| Real sway, labwc, mutter | Virtual pointer and keyboard for input, exports compared as in `selector_test.py`. mutter by its RemoteDesktop D-Bus calls, as in `probe/mutter.py` |
| wtype with random text | The typed string, compared with the sent one, except the first letter |
| Changed keymaps (`fuzz.py`) | Ends, never crashes. It found an endless loop on a byte above 127 and one unchecked word. After the fixes, 25,629 inputs in four runs had no crash [R] |

**Bugs to plant in the client:** take a file at its arrival; do not close files of dead objects; reuse a number before `delete_id`; skip a number; resend the file after a partial write; stop at `EPIPE` without reading; read one message per poll; ignore a null surface check; act on axis before `frame`; count value120 and axis; use the serial of a button for the cursor; type the keys of `enter`; repeat after `leave`; `get_touch` always.

**Bugs planted in the keymap prototype:** 15. Real keymaps found 12. Three (clamped groups, explicit modifier values, entries without meaning) never occur there and needed the handmade maps in `hand/`, which find them [R]. Keep both sets. `hand/many.xkb` differs on purpose: several symbols on one level.

## Files

All in `/tmp/p6/wire`: `keymap_proto.py` (parser), `keymap_compare.py` (comparison; `SMALL=1` for the small tables, `VBITS=1` for virtual bits), `src/oracle.c`, `src/dump.c`, `src/mem.c`, `names.tsv`, `names_reduced.py`, `mutants.py`, `fuzz.py`, `opcodes.py`, `wl.py` (raw client), `probe/`, `comp.sh`. They are not in the repository; copy the first five and `hand/` if the parser is built.

## Not checked

- Nothing was built in Blood. Time and size of the parser there are guesses: below 1 ms, 500 lines.
- Compositors with the 1 MiB buffer, KWin, Hyprland, COSMIC, niri and river, real keyboards, wheels, pens and screens with fractional scale.
- Files ahead of their message were seen with the kernel and in libwayland's source, not from a running compositor.
- gitlab.freedesktop.org, codeberg.org and invent.kde.org were blocked. Sources came from Ubuntu's archive and GitHub, so bug trackers there were not read.
