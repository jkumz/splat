# The resident: hotkey, starting the capture, supervising it

Marks: **[R]** I ran it here (Xvfb, glibc 2.39, kernel 6.18, Blood 0.0.26). **[S]** I read it in source. **[G]** from memory or a guess. "Chosen" marks my own limits. Real keyboards, GNOME Shell, Plasma 6 and a full XFCE session were not run. Mutter, KWin 5 with kglobalaccel5, xfwm4 and Openbox were.

## Decisions
1. **Hotkey:** core `GrabKey` on the root, owner events 0, both modes asynchronous. On **every** `KeyPress`: `UngrabKeyboard`, wait for a reply, then act.
2. **Repeats** need no timer and no release event: a repeat arrives as `KeyRelease` + `KeyPress` with the same key and time. A fresh press has no such release before it.
3. **`BadAccess` is not enough to find another owner.** GNOME's grabs are of another type and never collide with ours. Ask with an XInput2 grab as well.
4. **Start:** `posix_spawn` declared by us with raw pointers, on `/proc/self/exe`, arguments laid out once at start, signal mask emptied, all signals set to default, new session.
5. **Supervise:** one `signalfd` for `SIGCHLD`, `SIGTERM`, `SIGINT`, `SIGHUP`. No pidfd. The same signal reports a *stopped* child, which the child's own alarm cannot handle.
6. **One capture at a time:** an X selection as the lock, taken by the capture itself under a short `GrabServer`.
7. **One binary.** The large one costs 4 kB more private dirty memory than a tiny one when idle.

## Corrections to earlier reviews
| Earlier | Now |
|---|---|
| x11-dbus: grab with every combination of Caps, Num and Scroll Lock, 16 grabs | Take the lock bits from `GetModifierMapping`. Here Scroll Lock has **no** modifier, so 4 combinations x 2 key codes = 8 grabs [R]. Do not assume `Mod5` for it: that is AltGr, so AltGr+Print would fire as well |
| x11-dbus: hotkey taken gives `BadAccess` | True for KDE, XFCE, Openbox. **False for GNOME** [R with Mutter's keys] |
| x11-dbus: does `spawn_attrs` copy `Vec<str>`? | Yes: two `malloc`s and two `free`s per start [R, S] |
| critique 20: starting may allocate | 0 `malloc` calls with our own declaration [R]. glibc still maps and unmaps a 36 KiB stack each time [R] |
| selector-window: "the resident must kill" a stopped child | It learns of it through `SIGCHLD` within 0.1 ms [R] |

## 1. Hotkey
### Which mechanism
| | Core `GrabKey` | XInput2 `XIGrabKeycode` | XRecord or XI2 raw events |
|---|---|---|---|
| Used by | sxhkd, xbindkeys, i3, KDE, XFCE, QHotkey, keybinder [S] | Mutter [S] | kglobalaccel 5 for releases, kglobalacceld 6.1 for presses too [S]. xfce for lone modifiers [S] |
| Takes the key from applications | Yes | Yes | **No**: the application gets it as well |
| Works with a menu open | No: 0 of 1 [R] | No [S, same grab slot] | Yes: 1 of 1 [R] |
| Wakes on ordinary typing | No: 0 for 20 letters [R] | No | **Yes: 20 for 20** [R] |
| Conflict shown | `BadAccess` against core grabs only | Status per combination, XI2 grabs only | Never |
| Code | 1 request | 2 more requests, variable-length events | More, and it sees everything typed |

**Recommend core.** Raw events would solve open menus, but the resident would wake for and read every key the user types. Menus stay a documented limit; `shot gui -d 3000` is the way round. Stock Flameshot has no X11 hotkey either: `GlobalShortcutFilter` uses the Windows call and `QHotkey` is set up under a "MacOS or Windows" comment [S: globalshortcutfilter.cpp, flameshot.cpp:118]. There the desktop runs `flameshot gui`.

### What the grab does
A passive grab turns into an active keyboard grab at the press and lasts until that key is released [S: `ActivatePassiveGrab`, exevents.c `ET_KeyRelease`].

| Fact | Evidence |
|---|---|
| Without `UngrabKeyboard`, `shot gui` got the input only after the key came up: 1,514 ms for a 1.5 s hold | [R] |
| With it: 9 to 11 ms after the press, for a short tap and for a 1.5 s hold alike (1280x800) | [R] |
| Each repeat activates the grab again. Ungrab only once: other clients refused 238 times of 561. Ungrab each time: 1 of 557 | [R] |
| Once the selector holds the keyboard, the hotkey no longer reaches the resident | [R] |
| The focused window gets `FocusOut` (mode Grab) at the press and `FocusIn` (mode Ungrab) after | [R] |

**Order:** `KeyPress`, `UngrabKeyboard` (time 0), any request with a reply, then start the child. KDE does the same and explains that flushing alone is not enough [S: `x11KeyPress`]. The reply matters because the child uses another connection.

**The picture and open menus.** Two cases:
- Menus that grab the keyboard (GTK, Qt, most others): the hotkey does not arrive at all. Nothing we do in order helps.
- Popups that close on focus loss (completion lists, some browser popups): the server sends `FocusOut` at the press itself, before we run. A program that ignores the "Grab" mode may close its popup [G]. We cannot prevent it; taking the picture early is the only help, and the child already takes it before grabbing.

### Repeats
The server writes a false `KeyRelease` before each repeated `KeyPress` for clients that did not ask for "detectable" repeat [S: events.c `TryClientEvents`]. Seen here even after we had let go of the grab: `Press` at 0.2 ms, then `Release`+`Press` pairs at 700.7, 740.8 ms ... [R]. So:
- keep the last `KeyRelease` (key, time). A `KeyPress` with both equal is a repeat: ungrab, and do nothing else;
- never switch on detectable auto-repeat. sxhkd does [S], and then needs another way;
- without this rule, a child that fails at once while the key is held would be restarted about 25 times a second.

QHotkey uses a 50 ms timer for this, KDE uses XRecord [S]. Neither is needed.

### Key codes, layouts, remapping
- `Print` is on codes 107 and 218. Code 107 also carries `Sys_Rq` (0xFF15) on its Alt level [R]. A grab of 107 with `Mod1` reports plain code 107 with state 8 [R]. So **match events by key code and modifiers, never by symbol**, and `Alt+Print` works.
- When Linux has Magic SysRq on, the kernel holds back Alt+SysRq and sends it again on release if no command key followed [S: sysrq.c `need_reinject`]. The press then arrives on release. Harmless.
- A second to fourth layout changes nothing: the grab matched in all groups [R]. The server compares `grab_mods`, which has no group bits [S: xkbUtils.c].
- For letters, choose key codes from the first layout that has the symbol at level 0. XFCE follows the active layout instead and regrabs on change [S]; i3 only for bindings that ask for it. Fixed codes are simpler and do not change under the user.
- A symbol found only on the Shift level (such as `percent`): add Shift, as KDE does [S].
- `MappingNotify` arrives on `xmodmap` (3 events for 3 changes) and `setxkbmap` (2) [R]. The old key keeps firing and the new one is dead until we grab again [R].
- **It also arrives when the user merely switches between two keyboards**: twice, at the first key from another device [R]. So read the map, compute the wanted grabs, and touch the server only if they differ. XFCE does this [S]; i3 regrabs always.
- Do not send `XkbUseExtension` in the resident: `MappingNotify` then stops [R]. The child may.
- After `MappingNotify` wait 100 ms (chosen) for more, then read once: the key map reply is 7 kB.

### Who owns the key already
| Desktop | Grab type | Our core grab | XI2 probe | Default keys |
|---|---|---|---|---|
| GNOME | XI2 [S] | **Succeeds, and takes the key away** [R, Mutter's Alt+Tab and Alt+F2] | Refused, 4 combinations [R] | Print, Alt+Print, Shift+Print [S] |
| KDE | Core, synchronous [S] | `BadAccess` [R] | No refusal | Print, Meta+Shift+S, Shift+Print, Meta+Print, Meta+Shift+Print, Meta+Ctrl+Print [S] |
| XFCE | Core [S] | `BadAccess` [R, xfwm4's keys] | No refusal | Print, Alt+Print, Shift+Print [S] |
| Openbox (this machine's setup) | Core | `BadAccess` on Print [R] | No refusal | |

Why: the server only compares grabs of the same type [S: grabs.c `GrabMatchesSecond`] and puts a new grab at the front of the list, so **the last one to grab wins** [S, R]. On GNOME we would take Print silently, and lose it silently whenever GNOME grabs again.

**Procedure at start and after each real key map change**
1. Send `XIPassiveGrabDevice` for the wanted combinations on device 3 (the main keyboard), read the refused ones, send `XIPassiveUngrabDevice`. No XInput: skip.
2. Any refusal: treat as taken. Do not grab.
3. Otherwise send the core grabs, then a request with a reply. Any `BadAccess`: ungrab **all** combinations. Refusals are usually partial: 4 of 8 when the other program ignores Scroll Lock [R].
4. Taken: stay resident without a hotkey, say so once, try again only on a config change or restart. Do not switch to another key by ourselves.

**Message** (one notification and one line on standard error): "Print is already used by the desktop. Free it there, or set another key: `hotkey = Ctrl+Print`." Add the place to free it, chosen from `XDG_CURRENT_DESKTOP`:
- GNOME: Settings, Keyboard, View and Customise Shortcuts, Screenshots.
- KDE: System Settings, Shortcuts, Spectacle.
- XFCE: Settings, Keyboard, Application Shortcuts.

The error does not say who holds the key. Name the desktop only as the likely owner.

**Default:** `Print`. `Ctrl+Print` is not a default screenshot key in the three lists above, so it is the one to suggest.

**Syntax:** `[Modifier+]*Key`, not case-sensitive. Modifiers `Ctrl`, `Shift`, `Alt`, `Super` (also `Meta`, `Win`). Keys: `A`-`Z`, `0`-`9`, `F1`-`F35`, `Print` (also `PrintScreen`), `Insert`, `Pause`, `Space`. Raw `code:107` as an escape. `none` turns it off. Find Alt and Super through `GetModifierMapping`. Refuse: no key, two keys, a letter or digit without Ctrl, Alt or Super (it would block typing), and more than 8 key codes (chosen).

## 2. Starting and supervising
### How to start
| | Allocation | Failure of `exec` | Verdict |
|---|---|---|---|
| `std.sys.ProcSys.spawn_attrs` (std/sys/process.blood:307) | 407 `malloc`s for 200 starts, against 7 for 0 [R]. Copy made by `__blood_argv_copy` (compiler/llvm/ffi/ccall.blood:126, llvm/runtime/libc.blood:301) | Returned at once | Works, but breaks the promise |
| **Own `posix_spawn` with raw pointers** | **0** [R]. 36 KiB mapped and unmapped | Returned at once: missing file gave 2, `ENOENT` [R] | **Take this** |
| `vfork` or `clone3` from Blood | 0 | By hand | No: returns twice into the same stack, which the compiler does not know about [G] |
| `fork` (std/sys/process/linux_chdir.blood:96) | Page tables copied | Through a pipe | More code, no gain |
| `pidfd_spawn` | as `posix_spawn` | Returned | glibc 2.39 or newer only |

glibc uses `CLONE_VM | CLONE_VFORK` [S: spawni.c, R: strace], so the size of the resident does not matter. One start with a trivial child to its exit took 0.9 ms, either way [R].

```blood
fn posix_spawn(@ptr mut pid: [i32], path: std.ffi.CStr, actions: u64, @ptr attrs: [u64],
    @ptr argv: [u64], @ptr envp: [u64]) -> i32 = "posix_spawn"     // compiled and run
```
Package: `ffi: Ffi { symbols: ["posix_spawn", "posix_spawnattr_*", "memcpy"] }`. `memcpy` with size 0 gives a buffer's address, as in `x11/wire.blood`.

**Trap, met here:** Blood frees a buffer after its last *visible* use, even while C or a table of addresses still points into it (docs/guide/ffi.md, "Buffers free after last use"). My probe's argument text was freed, the child got garbage, took another branch, and started itself without end until this machine could start no more processes. Two rules follow:
- hold every such buffer with `defer keep(v)` until the end of `main`, or store it in the resident's own state;
- the child command must be an exact match, and an unknown or missing argument must **never** mean "be the resident" or "start something". Test it.

`std.os.args()` does not include the program name [R].

### What the child inherits
| Item | Rule |
|---|---|
| Signal mask | **Must be emptied** (`SETSIGMASK`). `signalfd` needs signals blocked, and the block is inherited: a hung child with `SIGALRM` blocked was *not* ended by its alarm; with an empty mask it ended after 1.0 s [R] |
| Signal handling | `SETSIGDEF` for all but 32 and 33. An ignored signal stays ignored through `exec` otherwise |
| Session | `SETSID` (0x80), as sxhkd, i3 and xbindkeys do. All flags together: 0x8C |
| Descriptors | Everything close-on-exec: X, bus, `signalfd`, clipboard files. The incoming file is placed by one `adddup2` action. Build that action once: open each new file, then `dup3` it to one reserved number |
| Standard streams | 0 from `/dev/null`; 1 and 2 as we got them |
| Environment | The resident's `envp`, unchanged |
| Folder | `chdir` to HOME once at start; `posix_spawn` needs no action for it |
| Memory-killer score | Leave alone [G]: raising it for the child would lose drawings |

### Which file to run
| After an upgrade | `/proc/self/exe` | Path |
|---|---|---|
| File replaced | **old version runs** [R] | new version runs, with an old resident [R] |
| File removed | still runs [R] | `ENOENT` at once [R] |

**Take `/proc/self/exe`.** Resident and child then always speak the same version of the handover. Without `/proc`, use the path found at start. Cost: the process is called `exe` in `ps` [R]; the child can set its name with `prctl`. An `O_PATH` descriptor worked too [R] but gains nothing.

### Noticing the end
| | `signalfd` + `waitpid(WNOHANG)` | pidfd |
|---|---|---|
| In Blood | `signalfd` std/os/poll.blood:455, read :456; mask std/sys/process.blood:325; `waitpid` :261 | `pidfd_open` by raw `syscall`, private in std/sys/process/capture/exit_wait.blood:26; declare our own |
| Descriptors | One for ever, needed for `SIGTERM` anyway | One per start, which can fail **after** the child runs |
| Tells of a stopped child | **Yes** | No [R] |

Take `signalfd`. Signals merge, so on each wake call `waitpid(pid, WNOHANG | WUNTRACED)` until it gives 0. Killing by number is safe: a number is not reused before *we* reap it. Clear the pid in the same step that reaps. `std.os.poll_batch` (std/os.blood:247) returns a value of fixed size, no allocation. `std.sys.Signals` adds counts and thread tracking that one thread does not need.

### A child that hangs
| Hang | Ended by |
|---|---|
| Endless loop | Its own alarm, 20 s. It must cover the whole run: `stop_alarm` is called before the PNG is written (`apps/shot/main.blood:236`), so that part has **no** limit today. Set `alarm(60)` there (chosen) |
| Stopped (SIGSTOP) | Resident: on the stop report, `SIGKILL` after 2 s unless continued (chosen). `SIGKILL` ends a stopped process [R] |
| Forgotten | The selector's 5 minutes |
| Stuck in the kernel (dead network disk) | Nobody can. After `SIGKILL` and 5 s, keep waiting and refuse new captures with a message |

The resident needs **no** overall time limit: a person may draw for an hour, and a limit would destroy the work.

### Quitting
`SIGTERM` or a tray quit while a child runs: release the hotkey, send the child `SIGTERM`, wait 2 s, `SIGKILL`, exit (chosen). If the resident dies by itself, the child goes on. It must notice at accept time (`getppid` changed) and save to a file rather than lose the picture.

### The lock
Today a second `shot gui` waits 10.1 s and then fails with "another program holds the mouse or the keyboard" [R], or appears late with an old picture.

| | Freed on crash | Can get stuck | Scope | Verdict |
|---|---|---|---|---|
| **X selection** | With the connection: 0.6 ms after `SIGKILL` [R] | Only while the holder keeps the screen anyway | Exactly the display, however `DISPLAY` is written, any user | **Take** |
| `flock` in `XDG_RUNTIME_DIR` (std/sys/fs/os.blood:653) | When the last copy of the descriptor closes | Yes: a leaked descriptor kept it [R] | User. Needs the display in the name, and a rule for a missing directory or a cleaned-up file | Second choice |
| Abstract socket | Yes | Any user can take the name | Network namespace | No |
| D-Bus name | Yes | Bus may be absent | Session. The capture has no D-Bus code | No |
| POSIX or Qt shared memory (stock) | **No** by itself; stock attaches and detaches first to clean up [S: main.cpp:96] | Yes | User | No |

What we protect is the display's input, so the display should hold the lock. Steps, in the capture, before the picture: `CreateWindow`; `GrabServer`; `GetSelectionOwner(_SHOT_CAPTURE)`; if none, `SetSelectionOwner`; `UngrabServer`; `GetSelectionOwner` to confirm. The grab is needed, because setting an owner always succeeds: six clients at once gave a wrong number of winners in 10 of 12 rounds without it, 0 of 12 with it [R]. The server stands still for about 36 us [R].
- Taken: exit code 3, no message box. The resident goes back to ready; the command line says "a capture is already open".
- Only `gui` takes it. `full` and `screen` have no window and need no lock.
- Release by closing the connection, which already happens before the PNG is made. A command-line capture may then overlap with the encoding.

## 3. One binary or two
Idle in `poll`, after `sync` [R]:

| Program | Private dirty | Private clean | File size |
|---|---|---|---|
| C, dynamic | 108 kB | 8 | 16 kB |
| C, static | 68 | 596 | |
| Blood, only `poll` | **112** | 96 | 103 kB |
| Same, `-no-pie` | 112 | 144 | |
| Same, static | **72** | 940 | |
| Blood with the 110,616 bytes of buffers touched | **228** | 112 | 121 kB |
| **The real `shot`, waiting in `full -d`** | **116** | 684 | 923 kB |

All have 1 thread. Plus 36 to 48 kB of page tables, which `smaps` does not show.

- **Where the 112 kB are** [R]: libc's own data 24, loader 16, unnamed memory 32, stack 32, program 8. Relocations are 4 kB, so PIE costs nothing.
- **Not a problem:** the runtime's 202 KiB of free lists is not touched, and there are no worker threads, so no 16 MiB stacks or extra `malloc` arenas.
- **Private clean is not our memory.** It is file pages that only this process maps now; the kernel drops them when it needs room, and they turn into shared as soon as a second copy runs. Set the 1 MB target on **private dirty**.
- **Measuring trap:** a freshly built file is itself dirty in the page cache. The same program then showed 208 kB "private dirty" instead of 112 [R]. Always `sync` first.

**Recommend one dynamic PIE binary.** Two binaries save 4 kB and bring version mismatch, a search path and two packages. Static saves 40 kB but breaks `dlopen` for HarfBuzz (the linker warns [R]).

To stay low: branch to the resident before any capture code allocates; read config and `.Xauthority` through one buffer and call `std.mem.trim_heap()` once before the loop; use no `std.tasks`, `std.sys.Signals` or `Command`; keep strings under 256 bytes in C calls, because longer ones are copied by `malloc` (ccall.blood:147) [S]. Budget: 228 kB measured plus tray icons and D-Bus: 300 to 400 kB [G].

## 4. Model of the handover
I wrote and ran a small version: `/tmp/p4/keys/t/model.py`, 167 states, 477 steps, no violation, no stuck state. Six planted bugs were all found.

| Part | States |
|---|---|
| Resident | ready, running |
| Child | none, starting, selecting, encoding, stopped, ended well, ended badly |
| Lock | free, our child, command line |
| Command-line capture | none, starting, selecting |
| Clipboard | serving old, serving new; incoming file open or not; file complete or not |
| Pending press | yes, no |

**Steps:** press; start fails; child takes or misses the lock; cancel; accept; write part; write all; exit; reap; command line starts, locks, ends. **After every step:** child killed, child stopped. Add in the full version: resident told to quit, resident killed, `SelectionClear` from another program, a paste in progress while the new picture arrives, disk full, two exits merged into one signal.

**Presses while a child runs** (rule, chosen): a repeat is dropped. A fresh press in the first second is a double tap: dropped. A later one can only reach us when the selector has already let go, so the user wants another picture: set `pending`, and start when the child is reaped.

| ID | Always true | Planted bug that breaks it [R] |
|---|---|---|
| RES-1 | At most one selector per display | no lock |
| RES-2 | A selector holds the lock | no lock |
| RES-3 | Ready means: no child, no incoming file, no pending press | |
| RES-4 | From every state, the resident gets back to ready with no help from the user | do not kill a stopped child: 40 stuck states |
| RES-5 | A late press leads to a capture, also after a crash | forget `pending` |
| CLIP-1 | Something is served until the new picture is accepted | drop the old one at start |
| CLIP-2 | Only a complete picture is accepted | child exits 0 too early; exit code ignored |
| CLIP-3 | The old file closes only after its last running paste | (not in the small model) |

**Accepting** = the child ended with exit code 0 **and** the file ends in a complete PNG `IEND` chunk **and** we became selection owner. Until then the old file stays. Exit codes: 0 done, 1 error, 2 cancelled, 3 already open.

RES-4 assumes that a person ends an open selector, or its idle limit does.

## 5. Tests
| Test | Oracle, independent of our code |
|---|---|
| Print on both key codes, with each lock combination, in each of 4 layouts | Second X client sends through XTEST; count of started children read from `/proc` |
| `Ctrl+Shift+S`, `Alt+Print` | `xdotool key` |
| Key held 0.05 s and 3 s, child replaced by one that fails at once | Exactly 1 start |
| Selector owns the input within 100 ms while the key is still down | Second client's `GrabKeyboard` answers "already grabbed" |
| `xmodmap` moves Print, twice; `setxkbmap de`; keys from a second device | New key works, old one reaches a focused test window; `xtrace` or a fake server counts grabs: 0 when nothing changed |
| Taken by core grab (all, and only one combination), by Openbox, by an XI2 grab, by Mutter's Alt+Tab | Other owner still gets its key; no grab of ours is left; message appears once |
| Menu-like client holding both devices | No start, no crash, next press works |
| Child exits 0, 1, 2, 3; `SIGKILL`; `SIGSTOP`; endless loop; before, during and after the grab | Resident starts the next capture; no zombie in `/proc`; a third client can grab |
| Child writes half a PNG and exits 0; writes all and exits 1 | `xclip -o` still gives the old picture, byte for byte |
| Two captures at once: resident and command line, 50 rounds at random times | Never two full-screen windows in `QueryTree` |
| Binary replaced, then removed, while resident | Child prints its version |
| Inherited state | The child's `/proc/self/status` shows `SigBlk` and `SigIgn` 0; `/proc/self/fd` shows only 0 to 3 |
| 1,000 captures | `strace`: no `brk`; `mmap` only the start stack; `malloc` counted by preload; private dirty unchanged; same descriptors |
| Unknown first argument | Exit 1, no child. Run it under a time limit |
| Random presses, kills and pastes, 10,000 steps | The model of section 4 predicts the state after each |

Run each test on its own `Xvfb -displayfd`. Under Openbox, first remove its own Print key. Xvfb's repeat comes from the server, as on Xorg [G], so repeat behaviour should carry over.

## Uncertain
- GNOME Shell itself was not run. Its Print key goes through the same Mutter call [S], and Mutter's own keys behaved as described.
- kglobalacceld 6.1 reads presses through XRecord [S]. If it ever failed to grab Print but still had it registered, both programs might react. Not tested.
- Whether particular programs close popups on `FocusOut` with mode Grab: not measured.
- Suspend, hot-plugged keyboards and `SIGCHLD` under heavy load: not tested.

## Sources
**Source read in the relevant parts** (copies in `/tmp/p4/keys/src`): [sxhkd](https://github.com/baskerville/sxhkd) `grab.c`, `sxhkd.c`, `helpers.c`; xbindkeys 1.8.7 (Ubuntu source archive) `grab_key.c`, `xbindkeys.c`, `keys.c`; [i3](https://github.com/i3/i3) `bindings.c`, `handlers.c`, `startup.c`; [kglobalaccel 5.116](https://github.com/KDE/kglobalaccel) and [kglobalacceld 6.1](https://github.com/KDE/kglobalacceld) `kglobalaccel_x11.cpp`; [mutter 46](https://github.com/GNOME/mutter) `keybindings.c`; [gnome-shell](https://github.com/GNOME/gnome-shell) key schema; [libxfce4ui](https://github.com/xfce-mirror/libxfce4ui) `xfce-shortcuts-grabber.c` and default keys; [spectacle](https://github.com/KDE/spectacle) desktop file; [QHotkey](https://github.com/Skycoder42/QHotkey) `qhotkey_x11.cpp`; [keybinder](https://github.com/kupferlauncher/keybinder) `bind.c`; [Flameshot](https://github.com/flameshot-org/flameshot) `globalshortcutfilter.cpp`, `flameshot.cpp`, `main.cpp`; [xorg-server](https://github.com/XQuartz/xorg-server) `events.c`, `grabs.c`, `exevents.c`, `selection.c`, `xkbUtils.c`; Linux `drivers/tty/sysrq.c`; [glibc](https://github.com/bminor/glibc) `spawni.c`; Blood at `/tmp/audit/src/blood` (its commit is not exactly that of the 0.0.26 release).

**Fetched, only searched:** gnome-settings-daemon `gsd-media-keys-manager.c` (no Print key left in it), systemd `process-util.c` (uses `pidfd_spawn`, falls back to `posix_spawn`). **Not read:** core protocol, XInput2 and ICCCM texts.

**Probes** in `/tmp/p4/keys/t`, X ones run with `run.sh`: `k1.py` grabs, repeats, layouts; `k2.py` core against XI2; `k3.py` real window managers; `k4.py` menus and remapping; `k5.py` selection lock; `k6.py` real `shot gui`; `p1.c` signals, stop, upgrade, `flock`; `mem.py` memory; `cnt.c` `malloc` counter; `model.py`. Blood programs in `/tmp/p4/keys/blood`.
