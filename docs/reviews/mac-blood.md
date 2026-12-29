# macOS: the Blood side

[R] ran here on Linux, [S] read in source with file:line, [D] vendor source, documents or reports, [G] guess. Blood 0.0.26, paths under `/tmp/audit/src/blood`. **No Mac was used, so no Mach-O file has ever been started.** M1 to M9 in section 6 are the experiments for the Mac. Programs: `/tmp/p7/build/mac/probe` and `mac/parts`.

## Recommendations

1. **Build on Linux every day, build and run on the Mac for proof.** The whole present program and two AppKit test programs cross-build here to arm64 Mach-O with a valid ad hoc signature [R]. The Mac then needs nothing installed to run them [G, M1].
2. **Keep a reviewed list of allowed Apple symbols as our `.tbd` files.** lld accepts any name in the list. My generated list let `memfd_create` and `accept4` through; such a program links [R], and dyld would refuse it at start [G]. Do not copy Apple's SDK to Linux.
3. **Mark every foreign symbol with `@target(os: ...)`.** The compiler then refuses a build that can reach a Linux symbol on macOS [R]. This guard works without any symbol list.
4. **Two programs, shared packages.** Keep `apps/shot` for Linux, add `apps/shot_mac`. A `Dep` has no target field, and the two programs share logic, not system calls.
5. **Use `pkg/objc`, not `pkg/ui`.** `pkg/objc` is Blood only. `pkg/ui` is Objective-C and Metal in two files of over 7,000 lines each.
6. **Pull events, do not receive them.** Loop on `nextEventMatchingMask`. Callbacks from AppKit only post an event with a number. Blood has no global that a callback could change, and this keeps one loop as on Linux.
7. **Own `mmap` for every large buffer, `munmap` when done.** Freed large `malloc` blocks stay counted on macOS [S]. Never leave a capture in `Vec`.
8. **Keep the selector a child process.** AppKit, fonts and capture memory then end with it. This is the only sure way back to a small resident.
9. **One `kqueue` replaces `signalfd`, child signals and `poll`.** Feed it to the run loop through one `CFFileDescriptor`.
10. **CoreText replaces HarfBuzz and the font scan.** The outline callback has the same buffer shape as ours [R, compiles].
11. **Sign with one fixed certificate made on the Mac before the first real use.** With ad hoc signing the Screen Recording permission is lost at every rebuild [D, M7].
12. **A person must grant Screen Recording once.** No honest script can do it on a normal Mac. A hosted macOS 26 runner has it already granted [D].

## 1. Building

| Question | Answer |
| --- | --- |
| Target | `macos-arm64`, CPU apple-m1, lowest system 15.0 (`docs/blood-defaults.md:83`). `MACOSX_DEPLOYMENT_TARGET` may lower it to 14.4 [S] |
| Plain `blood build --target macos-arm64` on Linux | Compiles, then fails at the link: clang hands the options to GNU ld [R] |
| With a wrapper as `BLOOD_CC` | Links. The wrapper adds `-fuse-ld=ld64.lld -isysroot sdk -Wl,-platform_version,macos,15.0,26.0` [R] |
| SDK | None. One short text file per library names the symbols we use. Foundation's file must re-export `libobjc.A.dylib`, as Apple's does [R] |
| Signing | Blood signs every Apple image itself (`compiler/drive_core/toolchain/link_exec.blood:1087`, `link_apple.blood:905`). No `codesign` needed [S] |
| Is the signature right? | I recomputed every page hash: none wrong. Flags 0x20002, ad hoc and linker-signed; name = file name [R] |

| Built here [R] | Bytes |
| --- | --- |
| hello, only libSystem | 118,626 |
| probe: application, panel, view, delegate, event loop, block | 203,506 |
| parts: memory, kqueue, hotkey, ScreenCaptureKit, CoreText | 170,322 |
| ini, style / store, keymap, bus / raster, png, pin, type checks | 185 K / 235 K / 268 K |
| `shot` unchanged. It cannot start: symbols are missing on macOS | 1,148,913 |

- **On the Mac.** Running needs nothing extra [G, M1]. Building there needs Blood and Apple's Command Line Tools for the linker and SDK. Blood finds them by `SDKROOT`, `xcrun` and `xcode-select` [S]. Full Xcode is not needed.
- Files copied by `scp` get no quarantine mark, so Gatekeeper does not ask [D]. Files from a browser do.
- `--emit ir` works without a linker or SDK, and is a fast check of generated calls [R].
- The symbol list proves nothing about Apple's side. Only a start on the Mac does (M1), as dyld resolves all names there.

## 2. Objective-C from Blood

All of these are in `probe` or `parts`, pass `blood check` and link [R]. Behaviour is for M2 to M5.

```
@derive(Copy) @repr(transparent) pub struct Object { priv raw: u64 }     // our handle, not owned
@derive(Copy) @repr(C) pub struct Rect { pub x: f64, pub y: f64, pub width: f64, pub height: f64 }

@target(os: "macos")
pub extern service Kit {
    @objc_class("NSPanel") fn panel_class() -> objc.ObjcClass              // class
    @objc("alloc") fn alloc(c: objc.ObjcClass) -> Object                   // message
    @objc("initWithContentRect:styleMask:backing:defer:")                  // struct by value
    fn init_panel(o: Object, move at: Rect, style: u64, backing: u64, wait: bool) -> Object
    @objc("frame") fn frame(of: Object) -> Rect                            // struct result
    fn bounds(display: u32) -> Rect = "CGDisplayBounds"                    // C function
    @c_symbol("NSDefaultRunLoopMode") fn mode() -> std.ffi.Ptr<Object>     // constant: .read()
    @objc_block("once") fn on_content(f: (u64, u64) -> ()) -> objc.OnceBlock<fn(u64, u64) -> ()>
    @c_symbol("probe_action")                                              // address of our export
    fn action_call() -> std.ffi.CFn<fn(std.ffi.Ptr<u8>, objc.ObjcSel, Object) -> ()>
}
@c_fn("probe_action")
pub fn on_action(_this: std.ffi.Ptr<u8>, _name: objc.ObjcSel, sender: Object) { /* post an event */ }
```

| Need | How | Type string |
| --- | --- | --- |
| New class | `objc.allocate_class`, `add_method`, `register_class` (`pkg/objc/class_builder.blood`). Uses an arena and `std.Unsafe`, once at start | |
| Panel that takes keys | Subclass, `canBecomeKeyWindow` answers true | `B@:` |
| Target and action, delegate | One plain class for both. Its methods post `NSEvent` type 15 with the sender's `tag` in `data1` | `v@:@` |
| View | `drawRect:` works, struct by value | `v@:{CGRect={CGPoint=dd}{CGSize=dd}}` |
| Autorelease | `objc.with_autorelease_pool() { ... }` around each turn of the loop | |
| Exceptions | `objc.try_c_fn`. An exception through Blood frames skips `defer`. Treat it as a crash; do not plan on it [S] | |

- **Struct passing is right.** `Rect` goes in four floating registers, `Point` in two, and a returned `CGRect` comes the same way. The IR has the same types as clang's for `arm64-apple` [R]. There is no `objc_msgSend_stret` on arm64 [S].
- **A capturing closure works only as a block.** Everything else is a `@c_fn` with the C name. A function type with a struct needs `move Rect` in it [R].
- **Blocks can run on another thread.** ScreenCaptureKit's does. Captures must be copyable. A "once" block called twice stops the program (`docs/guide/ffi.md`) [S]. In `parts` the block retains the object and writes its address to a pipe; the main loop reads it.
- **Main thread.** Blood's `main` runs on the real main thread and starts no other [S]. Keep all AppKit calls there. `pkg/objc/main_thread.blood` has a queue helper; we do not need it.
- `provide` for a foreign service belongs in `main` and in each `@c_fn`. Other functions say `needs { Kit }`.
- Ownership is by hand. `alloc`, `new`, `copy` and `Create` give one reference for us to release. Keep one small wrapper per kind with a `release`, or use `pkg/objc/retained.blood`.

### What pkg/ui teaches (`pkg/ui/mac/shell_mac.m`)

| Lines | Lesson |
| --- | --- |
| 990-1005 | Panel subclass so a borderless window can take keys |
| 2727-2745 | Order at start: `sharedApplication`, policy, delegate, menus, `finishLaunching` |
| 2905-2926 | Overlay: borderless, non-activating, status level, all spaces, over full screen, no shadow, no animation, cannot hide |
| 2948-2953 | `releasedWhenClosed` off, mouse movement on |
| 3468-3480 | Its own `nextEvent` pump instead of `[NSApp run]` |
| 3950-3970 | Remove the view on close, or CoreAnimation keeps the last surface |
| 4165-4236 | Hotkey with Carbon `RegisterEventHotKey` |

Nothing there can be reused as code.

## 3. The runtime on macOS

| Item | What happens |
| --- | --- |
| Before `main` | A constructor sets a thread key, six signal handlers and a 64 KiB signal stack that is only mapped. No thread [S] |
| Main stack | The normal one from the system, 8 MiB reserved, used pages counted [S, size D] |
| Arena | First use takes 1 MiB with `posix_memalign` (`std/rt/arena.blood:31,395-425`); pages count when touched [S] |
| Small objects | 16 KiB slabs from 1 MiB `mmap` chunks, keeps up to 4 MiB (`std/rt/slab.blood:22-60`) [S] |
| All else | `malloc`. Blocks freed there stay dirty in the cache (`std/rt/buf.blood:3093-3103`) [S] |
| `std.mem.trim_heap` | Calls `malloc_zone_pressure_relief(NULL, 0)` (`std/mem.blood:83-90`, `std/rt/libc.blood:900-975`) [S]. How much comes back: M3 |

**Giving memory back.** What counts is `phys_footprint`, the number in Activity Monitor. `proc_pid_rusage(pid, 4)`, word 9, reads it without tools [S, D].

| Call | Effect on footprint |
| --- | --- |
| `munmap` | Falls at once. Use this [D, M3] |
| `madvise(7)`, MADV_FREE_REUSABLE | Falls, mapping stays. Blood's own slabs use it (`slab.blood:52-59`). For a buffer used again soon |
| `madvise(5)`, MADV_FREE | Pages stay counted until the system is short. Do not use |
| `vm_deallocate` | Same as `munmap` for our memory. Not needed |

Pages are 16 KiB. Strips must be a multiple of that, or neighbours keep pages alive. Blood gives no public slice over foreign memory, so copy strips with `memcpy` between a map and a fixed buffer. `parts` does so [R, compiles].

**In `std.os` on macOS.** `FdAtSys` has open, openat, read, pread, write, pwrite, lseek, stat (`std/os/fd.blood:31-59`). `poll` exists. `KqueueSys` exists (`std/os/poll.blood:141`). `getdents64` answers ENOSYS (`fd.blood:90-92`), so `typeset/fonts.blood:151` would find no font. Flags and errno are per target when we use the std names. Our own literals are not.

## 4. Our files

### Portable or not

| Package, lines | State | Work |
| --- | --- | --- |
| png 1023, raster 1042, outline 128, ini 264, core 1603, overlay 2439, pin 477 | **As is.** Checks cross-build unchanged [R] | 0 |
| store 411 | As is; quota error 69 is already handled. No `O_TMPFILE` or `memfd` may be asked for | about 10 |
| typeset 1444 | Keep `layout`, `typing`. `harfbuzz` and `fonts` (745) are Linux only | 400 new |
| keys 2109 | Keep the rules for typed letters. The keymap reader is not needed: `NSEvent.characters` gives text | 60 new |
| host 547 | Same functions, second body, table below | 350 new |
| x11 2311, bus 743, clip 623 | Linux only | see new parts |
| apps/shot 4953 | `pinned`, `target`, `settings`, `writing`, `options` nearly free. `selector`, `packing`, `pins`, `copying` mix logic with X11 | 600 moved |

New for macOS [G]: window and input 700, capture 300, pasteboard 120, menu bar, menus, notice and hotkey 350, pin windows 400, start and wiring 300. With the rows above about 3,000 lines.

### System calls and constants

| Linux, where | macOS |
| --- | --- |
| `SOCK_SEQPACKET`, `host/socket.blood` | Unix sockets have only stream and datagram [D]. Stream with a 4-byte length |
| Abstract name | A socket file in `confstr(_CS_DARWIN_USER_TEMP_DIR)`, plus `flock` on a second file to know who is first. Unlink stale files only under the lock |
| `sockaddr_un` | Length byte, family byte, path of 104 bytes. `$TMPDIR` is long, so check the length |
| `msghdr`, 56 bytes | 48 bytes: `iovlen` and `controllen` are 32-bit |
| `cmsghdr`, 16 bytes, file at 16 | 12 bytes, file at 12, length 16. `SOL_SOCKET` is 0xffff |
| `accept4`, `dup3`, `SOCK_CLOEXEC`, `MSG_CMSG_CLOEXEC` | `accept`, `dup2`, then `fcntl(FD_CLOEXEC)`. Safe: one thread, and we alone spawn |
| `MSG_DONTWAIT` 0x40, `MSG_TRUNC` 0x20, `MSG_CTRUNC` 8 | 0x80, 0x10, 0x20 |
| `MSG_NOSIGNAL` | `setsockopt(SO_NOSIGPIPE)`, 0x1022. The std constant is 0 here (`std/os/net.blood:216`); new Apple headers have 0x80000, from which version is unknown |
| `SO_PEERCRED`, `SO_RCVTIMEO` 20, `SO_SNDTIMEO` 21 | `getpeereid`, 0x1006, 0x1005 |
| `memfd_create` | Not needed: the capture is an IOSurface. A scratch file, unlinked at once, for the rest. `shm_open` objects have no `pread` [D] |
| `fstatfs` for tmpfs, `fallocate` | Answer "not tmpfs"; `fcntl(F_PREALLOCATE)` 42 with a 32-byte struct, then `ftruncate` |
| `signalfd`, `sigprocmask` | `kqueue` EVFILT_SIGNAL (-6) with the signal ignored by `signal()` |
| SIGCHLD 17, wait for a child | EVFILT_PROC (-5) with NOTE_EXIT, then `waitpid`. SIGCHLD is 20. Do not ignore it, or `waitpid` finds no child |
| `WCONTINUED` 8, status 0xFFFF | 0x10, status 0x137F |
| `posix_spawn` objects of 336, 80, 128 bytes | One pointer each, and a 32-bit signal set. `init` allocates: do it once |
| Spawn flags `SETSID` 0x80 | 0x400. 0x80 means start suspended, so the old value hangs the child |
| Closing all other files | `POSIX_SPAWN_CLOEXEC_DEFAULT` 0x4000 |
| `prctl(PR_SET_DUMPABLE)` | `setrlimit(RLIMIT_CORE, 0)`. Debugging needs a prompt anyway |
| `/proc/self/exe`, `/proc/self/environ` | `_NSGetExecutablePath`, `_NSGetEnviron` (`apps/shot/copying.blood:162`) |
| `XDG_RUNTIME_DIR`, `~/.cache`, `~/.config` | User temp directory, `~/Library/Caches`, and `~/.config/flameshot` for the settings, as Flameshot does [G] |
| `/tmp/.X11-unix`, D-Bus | Gone |

Values marked by number were read in Apple's public xnu headers [D].

### The parts that change shape

- **Main loop.** Events come from `nextEventMatchingMask`. The kqueue is wrapped in `CFFileDescriptor`; its callback posts event type 15 with a number and must be armed again after each call. There is no `poll` in the main process.
- **Hotkey callback.** `parts` writes one word into a pipe there. Posting an event is the same work and needs no pipe.
- **Drawing.** Put an IOSurface into `layer.contents` instead of using `drawRect:`. AppKit then keeps no second copy. Write strips under `IOSurfaceLock` with `memcpy`. The strip painter in `overlay` stays as it is.

### Packages

```
shared     png raster outline ini core overlay pin store typeset/layout
new shared select    selector loop, obey, paint, look_again; behind: screens, show(strip), point, next
           flow      what the resident does with a finished picture; behind: copy, save, pin, tell
linux      x11 way bus clip host_linux text_linux      apps/shot
mac        mac (window, capture, pasteboard, menu) host_mac text_mac      apps/shot_mac
```

- **`select` is the same cut that phase 6 needs for Wayland.** Do it once, there, with three users in mind. This is the most useful early step and needs no Mac.
- The pixel helpers `x11.put32`, `get32` and `to_rgba` are used by pin code. Move them to `core`.
- A branch on `std.os.target()` folds and the unused symbol leaves the binary [R]. Two functions of one name for two targets are an error [R]. So use a branch for a constant and a package for a system.
- Foreign libraries can be given per target (`Ffi.macos`, `Ffi.linux`), packages cannot (`docs/guide/packages.md`) [S].

## 5. Tests

| Where | What |
| --- | --- |
| Linux, native | All present checks, `select` and `flow` with a fake system, scratch and lock logic |
| Linux, cross | Build of both programs, symbol list, `@target` guard, page hashes, struct sizes and IR against clang |
| Mac, plain ssh | All portable checks, M1, M3, sockets, kqueue, children, CoreText outlines |
| Mac, logged-in desktop | Windows, capture, hotkey, menu bar, pasteboard, footprint |

**Reaching the desktop from ssh.** Install a LaunchAgent and start it with `launchctl kickstart gui/$(id -u)/NAME`. It runs in the desktop session with its own name for permissions. A program started straight from ssh asks in the name of the ssh service [D, M7].

**Without a person clicking**

- *Input.* The test posts `NSEvent`s into its own process with `postEvent:atStart:`. No permission needed. It checks our loop, not the system's delivery. `CGEventPost` checks delivery and the hotkey too, but needs Accessibility.
- *Pixels of ours.* Read the IOSurface back and compare with `overlay` output. Exact, no permission.
- *Pixels on screen.* `screencapture -x -t png f.png`, then compare inside one flat colour patch. The file is in the display's colour space, so allow a tolerance.
- *Footprint.* `footprint -p PID`, `vmmap -summary PID`, and our own word 9 printed at each step. Limits belong in the test, as on Linux.
- *Leaks and threads.* `leaks PID`; `ps -M PID` lists threads. Expect AppKit to add some.
- *Permission.* `CGPreflightScreenCaptureAccess` asks nothing and shows nothing. The test prints it and stops with its own exit code when it is false.

**The one grant.** Screen Recording is stored for a signature. An ad hoc file is known by its hash, so each build is a new program [D]. A self-made certificate in the login keychain and `codesign -s NAME` keep one identity; set it up once, grant once. `tccutil reset ScreenCapture ID` tests refusal. macOS 15 and later also asks again from time to time [D].

**A Mac without a person.** GitHub's `macos-26` arm64 runner has Screen Recording set for `/bin/bash` and its agent, and the repeated question switched off in its setup script [D, `actions/runner-images`, `configure-tccdb-macos.sh`]. It can test capture and windows on every push. It is virtual, with one plain display: no notch, no second screen, and its footprint is not proof for a real Mac [G]. Our repository has no remote today, so this is the owner's choice.

## 6. Experiments for the Mac

Copy first: `scp /tmp/p7/build/out/{hello,probe,parts} mac:/tmp/`. Run in a terminal on the desktop unless marked ssh. Only with the owner's agreement.

| | Run | Shows |
| --- | --- | --- |
| M1 | ssh: `/tmp/hello; echo $?`, `codesign -vv /tmp/hello`, `xcode-select -p` | A Linux build starts, signature accepted, tools there or not |
| M2 | `/tmp/probe`, click the panel, press a key | The panel, key input, the end of the loop. It covers the main screen and does not make itself key, so have `pkill -x probe` ready over ssh |
| M3 | ssh: `/tmp/parts 2>&1 \| head -20` | Footprint after map, touch, `madvise(7)`, `munmap`, `Vec`, `trim_heap` |
| M4 | `/tmp/parts` | kqueue made and signals added, hotkey registration codes (0 is good), outline words. It does not wait for a hotkey press |
| M5 | `/tmp/parts` with and without permission | Completion block on another thread, content or error. If it hangs, the block never came; stop it with Ctrl-C |
| M6 | `footprint -p $(pgrep -x probe)`, `ps -M` while M2 is open | The least cost of AppKit with one full-screen window |
| M7 | Grant, run `parts`, rebuild with one changed string, run again. Then the same with the certificate | Whether permission survives a build |
| M8 | Build `probe` on the Mac with its own SDK, compare `dyld_info -imports` | Our symbol list is right |
| M9 | `parts` by ssh and by LaunchAgent | Who is asked for permission |

**M2 and M6 decide most.** If the bare AppKit process is already large, the resident must be a program without AppKit windows that starts children. Measure before designing it.

## Files

`/tmp/p7/build`: `cc/clang` (link wrapper), `stubs.py`, `sdk/` (own symbol lists), `sig.py` (page hashes), `abi.c`, `mac/` (both programs), `tgt/`, `tgt2/` (`@target`), `web/` (Apple's open headers, runner scripts), `out/` (binaries).

## Not checked

- Anything that has to run on macOS. All footprint numbers are missing.
- Whether macOS 26 accepts lld's output in every detail. The signature is right by my check, not by Apple's.
- Notarizing, a Developer ID and app bundles. A menu bar program may need a bundle for notices [G].
- Intel Macs, and systems older than 15.
