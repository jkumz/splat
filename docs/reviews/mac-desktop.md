# Background program, hotkey, clipboard, pins and the rest on macOS

Review for the macOS port. Capture and the selector's window are covered elsewhere. Target: macOS 26, Apple silicon, personal use, lowest physical footprint (`phys_footprint`, "Memory" in Activity Monitor).
Marks: **[S]** read in source, a header or Apple's documentation. **[D]** a developer's report. **[G]** guess. "Chosen" marks my own limits. **No Mac was used. No macOS number here is ours.** M1 to M12 are the experiments in section 9.
Headers are from the macOS 15.5 SDK, kernel source from `xnu` main. No 26 SDK was reachable. Links are at the end.

## Recommendations
1. **Three kinds of process, one binary, one bundle `Shot.app`:** a small hotkey holder all day, a capture that exits, one pin process while something is pinned. **No clipboard owner at all:** the system's pasteboard server keeps the bytes.
2. **Hotkey holder without AppKit:** `RegisterEventHotKey` from HIToolbox and its own event loop. No permission. My guess is 2 to 4 MB, against 10 to 16 MB for small AppKit programs [D]. Measure first (M1, M2).
3. **Also support zero processes:** a shortcut in Shortcuts.app that opens `Shot.app`. Same bundle, no extra code. The user chooses speed or 0 MB (M3).
4. **No menu bar icon by default.** There is no public way without AppKit. Offer it as `--tray`, with AppKit loaded only then.
5. **Clipboard:** Pasteboard Manager (C), `public.png` only, the finished bytes at once, no promise.
6. **Pins:** one process for all, a borderless non-activating `NSPanel` each, one IOSurface as the layer's contents, nothing drawn by a view. One picture per pin is the floor.
7. **The pin handover must change.** `shutdown(SHUT_RD)`, which PIN-1 rests on, does not make the other side's send fail on macOS [S]. Use a third message (section 6).
8. **Failures only:** a system dialog through `CFUserNotificationDisplayNotice`. No notification framework.
9. **Settings:** the same file, `~/.config/flameshot/flameshot.ini`. `Ctrl` in it means Command.
10. **Text:** CoreText. HarfBuzz is not a public part of macOS, and the system font is best reached by CoreText.
11. **Sign with one fixed certificate of your own**, not ad hoc. Otherwise each rebuild loses the Screen Recording permission.

## 1. The background program
### What a process costs
| Contents | Footprint | Mark |
| --- | --- | --- |
| Only libSystem | 1 to 1.5 MB | [G] |
| + CoreFoundation | 1.5 to 2.5 MB | [G] |
| + HIToolbox, hotkey registered, event loop | 2 to 4 MB | [G] |
| AppKit launcher in Objective-C with hotkeys, hidden window | 10 to 13 MiB on an M5 | [D: rayfast] |
| AppKit programs with a menu bar icon | 12, 12 and about 15 MB | [D: Snapped, CoreMeter, MenuBarPulse] |
| Stock Flameshot, 6 threads | 199 MB | the user's own reading |

I found no published number for AppKit with the icon and without it, or for a hotkey holder without AppKit. The gain of splitting is therefore a guess until M1.

**What counts** [S: `task.c:1226`]: written private pages, their compressed form, IOKit mappings, non-volatile purgeable memory and page tables. Clean file pages do not count, so our sealed files are free here too. Pages are 16 KiB: one byte costs 16 KiB, so small tables should share pages. **Hidden, not saved:** shared memory nobody has mapped, and what `pboard` and WindowServer hold. Report those too.

- `MallocSpaceEfficient=1` in the LaunchAgent's environment: about 1 MB in an AppKit program [D: rayfast].
- A window leaves about 10 MB of AppKit heap that never comes back [D: rayfast]. So never open one in the holder.
- `dlopen` HIToolbox by its path. The linker refuses it alone (`allowable-clients` in the `.tbd`) [S], and all of Carbon brings speech, printing and more [G].
- No libdispatch queues: they start threads. One thread, one run loop [G].
### Menu bar icon
- The only public interface is `NSStatusItem` in AppKit [S]. Undocumented ways exist or not, I found none that is described [G].
- On 26 the user must allow each program under System Settings, Menu Bar [D: Stats README]. Icons of programs that macOS could not match to a bundle disappeared in the betas; Apple suggested `NSApplicationMain` [D: forum 794920].
- **Not worth it as default:** it probably costs more than the rest of the holder together, to start what the key starts.
- With `--tray` the holder itself loads AppKit, `NSApplicationActivationPolicyAccessory`, a template image of 18 points. A separate icon process would add a second base cost. Reuse of that process for pins is possible but would keep the pins' heap all day.
### Start at login
| Way | For | Against |
| --- | --- | --- |
| **LaunchAgent plist in `~/Library/LaunchAgents`** | One file, a few lines, no code in the holder | Path is fixed. Shows under Login Items with a notice |
| `SMAppService` | Plist inside the bundle, survives moving it, clean switch in Settings | Needs a signed bundle [S: `SMAppService.h:49`] and one Objective-C call at set-up |

Keys: `Label`, `ProgramArguments` (the file inside `Shot.app/Contents/MacOS`), `RunAtLoad` true, `KeepAlive` {`SuccessfulExit`: false}, `LimitLoadToSessionType` `Aqua`, **`ProcessType` `Interactive`**, **`AbandonProcessGroup` true**, `AssociatedBundleIdentifiers`.
- Without `ProcessType` launchd throttles CPU and disk [S: launchd.plist(5)]. The capture would inherit that [G].
- Without `AbandonProcessGroup` launchd kills the pins when the holder ends [S]. `POSIX_SPAWN_SETSID` (0x400 on macOS) should also separate them [G].
### Can launchd start the capture itself?
**No for a key.** launchd starts jobs on sockets, Mach messages, paths, times and events. Only two event streams exist, device matching and Darwin notifications [S: xpc_events(3)]. None carries keys. Something else must see the key and then call us, and that is Shortcuts (section 2).
Do not start captures as a launchd job: by default a job is not started more than once in 10 seconds [S]. A second press would wait. The holder must use `posix_spawn`.

## 2. Hotkey
| | `RegisterEventHotKey` | `CGEventTap` | Shortcuts.app | Service (Automator) with a key |
| --- | --- | --- | --- | --- |
| Permission | none [S: none documented; D] | Accessibility or Input Monitoring [S: `CGEvent.h:270`, `:399`] | none for opening an app [G] | none [G] |
| Our idle process | yes | yes, and it wakes for every key | **none** | **none** |
| Takes the key from programs | yes [G] | yes, if not listen-only | yes, some keys are reserved [S] | only if the program in front offers Services [G] |
| On 26 | works [D: go-macos/hotkey] | works [G] | works [G] | [G] |
| Delay | a few ms [G] | a few ms | unknown, M3 | unknown |

**Recommend the first, document the third.** Stock: `TAKE_SCREENSHOT` is `Ctrl+Shift+X` [S: `confighandler.cpp:207`], and Qt's Ctrl becomes `cmdKey` [S: `qhotkey_mac.cpp`], so **Command+Shift+X**.
### Without AppKit
- The functions are exported for arm64 [S: `HIToolbox.tbd`: `RegisterEventHotKey`, `InstallEventHandler`, `GetEventDispatcherTarget`, `RunApplicationEventLoop`, `RunCurrentEventLoop`]. The header still says `RunApplicationEventLoop` is "32-bit only", which contradicts the export list.
- carbonhotkey-rs offers exactly this for command-line tools: main thread, Carbon's own loop [D]. go-macos/hotkey says that an `NSApplication` must exist [D]. skhd uses `CFRunLoopRun` after `NSApplicationLoad` [S: `skhd.c:519`]. **So this is open: M2 decides.** If it needs AppKit, the holder costs about 10 MB and Shortcuts becomes more attractive.
### Order in the holder
1. Take the single-instance lock (section 6). Read `flameshot.ini`.
2. Open HIToolbox. Turn the letter into a key code with `TISCopyCurrentASCIICapableKeyboardLayoutInputSource` and `UCKeyTranslate`, as QHotkey does by hand [S]. Fall back to the fixed code of X (7).
3. `InstallEventHandler(GetEventDispatcherTarget(), ..., kEventHotKeyPressed)`, then `RegisterEventHotKey(7, cmdKey|shiftKey, id, target, kEventHotKeyExclusive, &ref)`.
4. Register for layout changes and repeat step 2 only if the code differs.
5. Add a `CFFileDescriptor` for one `kqueue` (child ends, signals) to the run loop. Run.
6. On the key: if a capture runs, do nothing; else `posix_spawn`.
### Pitfalls
- **A conflict is reported only between exclusive holders** [S: `CarbonEvents.h:15405`, `:15473`]. Without the flag two programs both get the key. If stock Flameshot still runs, one press opens two selectors.
- With the flag, `-9878` means taken. Say so and go on trying at the next start.
- System shortcuts are not reported by this call [D]. `CopySymbolicHotKeys` lists them [S]. Command+Shift+X is not one by default [G], but editors use it (extensions in VS Code, strikethrough) [G].
- Option or Option+Shift alone was refused in macOS 15.0 and 15.1, allowed again from 15.2 [D: Apple engineer, forum 763878].
- Blood has working code to copy: `pkg/ui/mac/shell_mac.m:1012-1027` (handler), `:4211-4234` (register), but it uses `GetApplicationEventTarget` inside AppKit.
### Shortcuts.app
Open the shortcut, info button, Add Keyboard Shortcut [S]. The Shortcuts app need not run [D: Apple forum]. Best action: **Open App** with `Shot.app`, whose start without arguments then means "capture". A "Run Shell Script" action may make Shortcuts, not us, the program that needs Screen Recording [G]; `open -a Shot` inside it avoids that.
So: `shot` in the bundle without arguments captures; the holder is `shot resident`, named in the plist.

## 3. Clipboard
| | Pasteboard Manager (C) | `NSPasteboard` |
| --- | --- | --- |
| Framework | HIServices in ApplicationServices, no AppKit | AppKit |
| Same clipboard and type names | yes, compatible with Cocoa [S: `Pasteboard.h`] | yes |
| Privacy state | not in the header | `accessBehavior`, from 15.4 [S] |
| Fits | **writing** | reading text in the selector, where AppKit is loaded anyway |
### Order
1. Encode the PNG fully into memory. Only then touch the clipboard (CLIP-1).
2. `PasteboardCreate(kPasteboardClipboard)`, `PasteboardClear`, `PasteboardSynchronize`. The result must contain `kPasteboardClientIsOwner`.
3. `CFDataCreateWithBytesNoCopy` on our bytes, `PasteboardPutItemFlavor(item 1, "public.png", data, 0)`. Zero means success. `notPasteboardOwnerErr` means somebody copied in between: report "not copied".
4. `PasteboardSynchronize` again: not modified, still ours. Only then exit 0 (CLIP-2).
5. Exit. The clipboard is kept by the system and never released [S: `Pasteboard.h`, discussion].

- **Who holds the bytes:** `/usr/libexec/pboard` [D: Eclectic Light]. It costs the PNG's size there until the next copy. Report it (M5). Whether large data goes to a file there is unknown.
- **A promise** (stock's way, through Qt) keeps the owner alive with the picture. Releasing the reference calls all promises in [S]. A promise that is never kept blocked Slack, Chrome and others for 60 seconds at a time [D: Devolutions forum]. We never promise.
- **Size limit:** none documented. Keep ours: 64 MiB (`clip/message.blood:35`). Test 25 and 64 MB.
- **Types:** `public.png` only. Chrome reads PNG first, then any picture [S: `clipboard_mac.mm:639-667`]. Firefox accepts TIFF or PNG [S: `nsClipboard.mm:632`]. **I could not name a program that cannot read PNG.** The Pasteboard Manager has a flag for flavours that the system translates by itself [S], so TIFF may be offered to old programs for free (M5). An eager TIFF would cost the whole raw picture in `pboard`: 24 MB for a 14-inch screen.
- Copies may also appear in Spotlight's clipboard history on 26 and on other Apple devices. `org.nspasteboard.ConcealedType` seems to hide them from the history [D: forum 794798]. Not by default.
### Reading text (Command+V in the text tool)
The header says that programmatic reads of the general clipboard ask the user by default, and that reads which are "user originated and paste related" never ask [S: `NSPasteboard.h:57-68`]. In practice the question seems switched off on 26 unless a developer setting turns it on [D: comments at mjtsai.com]; a plain program on 27.3 got "Allow" unasked [D: MacPocket].
- Read only on Command+V, never at start, never to grey out a menu.
- Give the selector a real Edit menu entry with `paste:` and Command+V. That is the best chance to count as a paste [G].
- A refused read looks like an empty clipboard [D]. Show "Nothing to paste", never wait without a limit.

## 4. Pins
### The window
| Setting | Value | Why |
| --- | --- | --- |
| Class, style | `NSPanel` subclass, `Borderless` + `NonactivatingPanel` | Does not activate our program [S] |
| `canBecomeKeyWindow` | YES | Borderless windows refuse keys otherwise. Focus comes with a click |
| Show | `orderFrontRegardless`, never `makeKey` | PIN-4 |
| `level`, `hidesOnDeactivate` | `NSFloatingWindowLevel`, NO | On top while other programs are used |
| `collectionBehavior` | `CanJoinAllSpaces`, `FullScreenAuxiliary`, `Stationary` | All spaces and over full-screen programs. nanoyt uses the first two [D] |
| `hasShadow`, `animationBehavior`, `releasedWhenClosed` | NO, `None`, NO | Shadow costs WindowServer memory [G] |
| Activation policy | accessory | No Dock icon |

Blood has all of this running: `shell_mac.m:990-1003` (panel class) and `:2899-2926` (settings). Its shell also brings Metal; copy the calls, do not import `ui`.
- **Drag:** `performWindowDragWithEvent:` hands it to WindowServer. A mouse-up may never arrive [S], so keep no "dragging" state. Read the frame afterwards.
- **Zoom:** new window frame from the original size and a step counter, layer contents gravity `resize`. No new pixels. Take the sum of a trackpad gesture, apply once per frame. Core Animation's filter is simpler than ours: compare the look. `minificationFilter` `trilinear` makes smaller copies, which cost memory [G]. `antialiasingPinZoom=false` is filter `nearest`.
- **Turn:** a transform on the layer by 90 degrees, and width and height of the window swapped, in one `CATransaction` without animation. No new pixels.
- **Opacity:** `alphaValue`. **Line:** `borderWidth` of a second layer, no glow.
- **Points:** a pin shows captured pixels one to one if its size is pixels divided by the screen's scale. Moving to a screen of another scale needs a new size.
### Memory of one pin
| Way | Copies | Verdict |
| --- | --- | --- |
| View with `drawRect:` | Window buffers, plus about 40 MB of Core Animation's pool in one report [D: rayfast] | No |
| Layer with a `CGImage` | Core Animation makes its own copy when it commits [G] | No |
| **Layer with our IOSurface** | One, shared with WindowServer [G]. rayfast went from 84 to 14 MB this way, on a smaller window [D] | **Yes** |

- Pixels: width x height x 4. A full 14-inch screen is 23.8 MB, a 5K one 59 MB.
- **Can we drop our copy?** Probably only the mapping, not the memory: fill the surface, unlock it, release our reference. The layer keeps it, and the kernel charges the task that owns it, mapped or not [G]. `IOSurfaceSetOwnershipIdentity` can move the charge to another task [S: `IOSurfaceRef.h:466`]. That hides the memory and saves nothing, as does the `NoFootprint` flag. Do not use them.
- So unlike X11, a pin's process shows its picture. Promise: **at most one copy in the whole system.** M6 checks both sides.
- **One process for all pins:** each AppKit process has about 10 MB of base cost [D], so 5 pins alone would waste 40 MB. End the process with the last pin; that also returns the heap. The holder cannot own them: AppKit would stay all day.

## 5. Notifications
| Way | Cost | Needs | Fits |
| --- | --- | --- | --- |
| None on success | 0 | | **Yes.** Exit code, and the picture is there |
| `CFUserNotificationDisplayNotice` | nothing in us, returns at once [S] | No bundle, no permission found | **Failures.** Apple's own advice for an agent that cannot use the framework [D: forum 804854]. It is a dialog, not a banner |
| `UNUserNotificationCenter` | framework in the capture, permission question | Bundle. Without one it throws [S: comment in `desktop_mac.m:1252`] | Only if banners are wanted |
| `osascript -e 'display notification'` | a process for a moment | Comes from Script Editor, text must be escaped | No |

Stock shows banners through its icon [S: `systemnotification.cpp:63-75`]. `showDesktopNotification=false` turns ours off.

## 6. Between our programs
### What replaces what
| Linux today | macOS | Note |
| --- | --- | --- |
| Abstract socket name, display as meeting place | Lock file and socket in `confstr(_CS_DARWIN_USER_TEMP_DIR)`, a folder of the user alone | Bind under a random name, then write it into the locked file |
| Kernel frees the name | `F_OFD_SETLK` [S: `fcntl.h`, in the 15.5 SDK], or `flock`, in Blood already (`std/sys/fs.blood:766`) | Bytes: 0 holder, 1 selector, 2 pins |
| `SOCK_SEQPACKET` | **Not in the kernel for local sockets**, only STREAM and DGRAM [S: `uipc_proto.c:83-94`] | STREAM with one fixed-size message each way. DGRAM is limited to 2 KiB and shows no end of the peer |
| `sun_path` 108 | 104, with a length byte in front [S: `un.h:79`] | |
| `accept4`, `MSG_CMSG_CLOEXEC`, `dup3`, `pipe2` | Absent. `fcntl(FD_CLOEXEC)` right after; **`POSIX_SPAWN_CLOEXEC_DEFAULT` (0x4000) closes the gap for children** [S: `spawn.h:73`] | |
| `MSG_NOSIGNAL` | In the 15.5 header (0x80000) [S]. Safer: `SO_NOSIGPIPE`, or ignore the signal | |
| `SCM_RIGHTS` | Same. Files, sockets, pipes and `shm_open` objects may pass, a kqueue may not [S: `kern_descrip.c:390`] | `msghdr` and `cmsghdr` have other field sizes: `host/socket.blood:4-18` is Linux only |
| `SO_PEERCRED` | `LOCAL_PEERCRED` for the user, `LOCAL_PEERPID`, `LOCAL_PEERTOKEN` for the exact process [S: `un.h:88-93`] | User id is enough here |
| `memfd` | Unlinked file. `store/scratch.blood:77` works that way already | |
| | `shm_open`: names up to 31 bytes, one `ftruncate` only [S: `posix_shm.c:582`], not encrypted by us | Unmapped it is charged to nobody but still uses RAM. Avoid |
| `fallocate` | `fcntl(F_PREALLOCATE)`, then `ftruncate`; holes with `F_PUNCHHOLE` | |
| `/proc/self/exe` | `_NSGetExecutablePath`: `std.os.self_path()` does it (`std/sys/fs/os.blood:1096`, `:1122`) | A path, not the file: after an update the child is the new version. Send a version number |
| `signalfd` | `kqueue` with `EVFILT_SIGNAL` | Below |
| `prctl` against core files | `setrlimit(RLIMIT_CORE, 0)`; `ptrace(PT_DENY_ATTACH)` [G] | Release build without `get-task-allow` |
### Children and signals
- `EVFILT_PROC` with `NOTE_EXIT` and `NOTE_EXITSTATUS` reports the end of a child [S: `event.h:268-273`]. Then `waitpid`. A child that ended before the filter was added gives `ESRCH`: call `waitpid` once after adding.
- A **stopped** child is not reported by it [S: no such flag]. Watch `SIGCHLD` with `EVFILT_SIGNAL` too and call `waitpid(WUNTRACED|WNOHANG)`.
- **Trap:** Blood's watcher sets each watched signal to "ignore" on macOS [S: `std/sys/signals.blood:30`]. Ignoring `SIGCHLD` makes the system throw away exit codes [G, by POSIX]. Use the raw calls in `std/os/poll.blood:143-146` for it.
### Pin handover: the third message
On Linux a capture that gives up calls `shutdown(SHUT_RD)` (`host/socket.blood:167`), and the pin process then sees its send fail. On macOS the sender checks only its own side, and the receiver silently drops the bytes [S: `uipc_usrreq.c:616-640`, `uipc_socket2.c:987`]. The pin process would believe that its yes arrived: **a window and a saved file, or two windows.**
1. Capture writes sealed tiles to a file without a name, sends place, size, key and the descriptor.
2. Pin process checks, reads tile by tile into the IOSurface (16 KiB more, not a second picture), answers `R` (ready). Nothing is visible yet.
3. Capture answers `K` (keep) and closes. **The capture alone decides:** after `K` it exits 0, without `K` it tries elsewhere.
4. Pin process: on `K` show the window; if the connection ends without it, drop everything. **No time limit of its own here:** a `K` sent just then would be lost and the capture would still report success. One waiting picture at a time; the holder kills a stopped capture.

One gap stays: a pin process that dies between `K` and showing the window. As now, files asked for are written first. Change `tests/pin_model.py` before writing code; this order was not modelled yet.

**The clipboard needs no handover,** so holder, `shot hold`, `clip/owner.blood` and the passing at exit all drop out on macOS.

## 7. Settings
- Stock opens `QSettings(IniFormat, UserScope, "flameshot", "flameshot")` [S: `confighandler.cpp:222-226`, `main.cpp:226`]. On macOS Qt uses `$XDG_CONFIG_HOME` or `~/.config` [S: `qsettings.cpp:953-963`] and the same ini reader. So **path and format are the same**, and `ini` and `apps/shot/settings.blood:19` work unchanged.
- `XDG_CONFIG_HOME` set in a shell is not seen by a LaunchAgent. Holder and command line could read two files.
- New: `TAKE_SCREENSHOT` in `[Shortcuts]`. `Ctrl` is Command, `Meta` is Control, `Alt` is Option. Only a changed key is in the file. Also `useNativeFullscreen` exists here.
- Use an own bundle id. Stock has `org.flameshot.Flameshot` [S: `src/CMakeLists.txt:231`].

## 8. Text tool
| | CoreText | Own font reader and HarfBuzz |
| --- | --- | --- |
| On every Mac | yes | HarfBuzz must be installed or built in, 400 KB or more of C++ [G] |
| Memory | Unknown (M8). AppKit has it loaded already; the first font asks a font service [G] | 170 KB on Linux (`text.md`) |
| System font | `CTFontCreateUIFontForLanguage`, right size and weight | One variable file whose spacing rules Apple keeps to itself [G] |
| Missing letters, emoji | Built-in fallback per run | Our own list |
| Code | About 300 lines [G]; replaces `fonts.blood`, `harfbuzz.blood`, parts of `layout.blood` (1,444 lines in all) | exists |

**CoreText**, called only when the text tool is first used. Calls: `CTFontCreateUIFontForLanguage` or `CTFontCreateWithName`, `CTLineCreateWithAttributedString`, `CTLineGetGlyphRuns`, `CTRunGetGlyphs`, `CTRunGetPositions`, `CTFontCreatePathForGlyph`, `CGPathApply`. The outlines go into our own painter, so preview and saved picture stay equal.
- **An unknown family gives another font, not an error** [S: comment in `pkg/ui/mac/metal_mac.m:1053`]. Compare the family name afterwards.
- Take the font from each run: it can differ from the asked one. Emoji have no outline (NULL): skip them.

## 9. What to measure on a Mac
Always `footprint PID` after 60 s idle, 3 starts, and `sw_vers`. The probes are not compiled yet.

| ID | Question | Experiment |
| --- | --- | --- |
| M1 | Cost per framework | `p.c`: `int main(int n,char**v){for(int i=1;i<n;i++)if(!dlopen(v[i],2))puts(dlerror());pause();}` Run with nothing, then CoreFoundation, then `/System/Library/Frameworks/Carbon.framework/Frameworks/HIToolbox.framework/HIToolbox`, then AppKit. Then a 15-line `.m` with `[NSApp run]`, with and without one `NSStatusItem` |
| M2 | Hotkey without AppKit | `h.c`: the calls of section 2, step 3, `RunApplicationEventLoop()`, print each event. `cc h.c -framework Carbon`. Press in Finder, in a full-screen program, with a password field open, held for 2 s. Then `lsof -p PID \| grep -c AppKit` and `footprint`. Repeat with `CFRunLoopRun()`, then with `MallocSpaceEfficient=1` |
| M3 | Shortcuts | Shortcut "Open App" on a bundle that writes the time to a file. Film key and screen, 10 presses. `footprint` of all processes with Shortcuts in the name, before and after |
| M4 | LaunchAgent | Load the plist, log out and in. Does the key work? Kill the holder: is it back, do pins stay? Which name asks for Screen Recording? Does a `CFUserNotificationDisplayNotice` outlive the capture? |
| M5 | Clipboard | Copy 1, 25 and 64 MB, exit, `osascript -e 'clipboard info'`, `sudo footprint pboard` before, after, and after copying a word. Paste into Preview, Mail, Notes, Word, Chrome, Slack |
| M6 | Pin | One IOSurface of 3024x1964 in a panel. `footprint` and `vmmap -summary` of us, `sudo footprint WindowServer`, before and after releasing our reference, after 50 zooms, 4 turns, opacity 0.5. Expect one picture in all |
| M7 | Focus and spaces | Type in TextEdit while a pin opens. Click it, press Esc. Look on a full-screen space |
| M8 | CoreText | `footprint` before the first font, after Latin, Thai, emoji |
| M9 | Paste question | Command+V in the selector, with `accessBehavior` printed, with and without the Edit menu |
| M10 | Socket | `socketpair` STREAM, A calls `shutdown(0)`, B sends: is it a success? Repeat with `close` |
| M11 | Conflict | Two copies of `h.c`, exclusive and not. Then stock Flameshot and ours |
| M12 | Permission | Sign with the own certificate, allow, rebuild, sign, capture again |

**If only three are run:** M2, M1, M6. They decide the holder, the icon and the pins.
## Limits (chosen)
Clipboard 64 MiB. Pins 32, at most 256 MiB of pixels in all: above that save a file. Handover: the capture waits 2 s per step. Pasted text 4,096 bytes. One capture at a time.
## Test plan and bugs to plant
| Test | Bug |
| --- | --- |
| Two holders, two selectors, two pin programs started at once, 300 rounds, with kills | lock descriptor given to a child |
| Capture gives up at the moment of the answer, 6,000 rounds; model | the old `shutdown` instead of `K` |
| Message split into single bytes; descriptor missing; two descriptors | one `read` taken as one message |
| Child ends before it is watched; is stopped; is killed | no `waitpid` after adding the filter; `SIGCHLD` ignored |
| Copy, exit, paste, byte compare; copy by another program in between | exit before the second `PasteboardSynchronize`; error ignored |
| Pin opens while typing | `makeKeyAndOrderFront:` |
| 100 zooms and back, 4 turns: first frame again | steps from the shown size |
| 100 captures: footprint of holder; 1,000 pins: of the pin program; also `pboard` and WindowServer | a surface kept after closing; child not reaped |
| Settings with `Ctrl+Shift+X`, `Meta+F1`, junk, empty | Ctrl taken as Control |

`footprint`, sockets and children can be tested over ssh. The hotkey needs a person: synthetic keys may not trigger it on 26 [D: two reports]. Pins and focus need Accessibility rights for the test tool.
## Could not be checked
- Every number for a program without AppKit, and whether the hotkey works in one.
- Anything only in the 26 SDK, and what macOS 27 changes. One Apple forum thread is titled "Various menu bar NSStatusItem issues with macOS 27". If the Mac already runs 27, repeat M2 and M4 first.
- Who is charged for a pin's IOSurface, and whether WindowServer adds a copy.
- Which programs cannot read PNG. Which reads count as "paste".
- Whether `ProcessType` and permissions pass from the holder to the capture.
- Some GitHub pages with measurements could not be opened (fetch limit), among them pull requests of AgentTunnel, WordInk and doxncwfn/stats.
## Sources
- Headers: `raw.githubusercontent.com/alexey-lysiuk/macos-sdk`, `MacOSX15.5.sdk`, with man pages launchd.plist(5), xpc_events(3). Kernel: `github.com/apple-oss-distributions/xnu`, main; its `main` is newer than 15.5.
- Apple: [SMAppService](https://developer.apple.com/documentation/servicemanagement/smappservice), [access behaviour](https://developer.apple.com/documentation/appkit/nspasteboard/accessbehavior-swift.enum), [Shortcuts keys](https://support.apple.com/guide/shortcuts-mac/apd163eb9f95). Forum: [794920](https://developer.apple.com/forums/thread/794920), [763878](https://developer.apple.com/forums/thread/763878), [804854](https://developer.apple.com/forums/thread/804854), [794798](https://developer.apple.com/forums/thread/794798), [795739 on ad hoc signing](https://developer.apple.com/forums/thread/795739).
- Developers: [rayfast](https://github.com/adagradschool/rayfast), [Snapped](https://github.com/whoyoux/Snapped), [CoreMeter](https://github.com/cristeadevarat/CoreMeter), [MenuBarPulse](https://github.com/ht7850142/MenuBarPulse), [nanoyt](https://github.com/vietphuon/nanoyt), [go-macos/hotkey](https://pkg.go.dev/github.com/go-macos/hotkey), [carbonhotkey-rs](https://github.com/doom-fish/carbonhotkey-rs), [synthetic keys](https://nick-liu.com/posts/tahoe-hotkey-dead-end/), [clipboard question](https://mjtsai.com/blog/2025/05/12/pasteboard-privacy-preview-in-macos-15-4), [MacPocket](https://github.com/doancan/MacPocket/pull/310), [pboard](https://eclecticlight.co/2020/05/12/cut-copy-paste-inside-the-pasteboard-clipboard/), [60 s promises](https://forum.devolutions.net/topics/55568/rdm-mac-2026231-replaces-a-local-screenshot-png-with-an-unfulfillable-).
