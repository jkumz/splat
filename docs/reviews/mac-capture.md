# Taking the picture and covering the screen on macOS

Review for the macOS port. Background program, hotkey, clipboard and pins are in `mac-desktop.md`, building in `mac-blood.md`.
Marks: **[S]** read in source, a header or Apple's documentation. **[D]** a developer's report. **[G]** guess. "Chosen" marks my own limits. **No Mac was used. No number here is mine.** C1 to C14 are the experiments in section 8.
Headers are from the macOS 15.5 SDK; no 26 SDK was reachable. Links are at the end. F is one frame at 4 bytes a pixel: 23.8 MB on a 14-inch MacBook Pro (3024x1964), 59.0 MB at 5120x2880.

## Recommendations
1. **Make the captured surface the window.** ScreenCaptureKit gives a `CMSampleBuffer` with an IOSurface. Put that IOSurface into `CALayer.contents`. Apple's header names IOSurface as a valid value [S: `CALayer.h:361`]. Chromium does the same for each frame [S]. One F in the whole system is the goal (C2).
2. **Capture with `SCScreenshotManager.captureSampleBufferWithFilter`** (macOS 14 and later), format `BGRA`, colour space not set. It is the only supported call whose pixels I can both show and read without a copy.
3. **Measure `CGDisplayCreateImage` against it once (C1).** Reports from 26.7.3 and 27.2.1 say it still works [D]. It is simpler and needs no completion blocks. Take it only if it saves 5 MB or more, all processes counted.
4. **Last resort: `/usr/sbin/screencapture`** as a child. Good for `shot full` and `shot screen`. For the selector it would need a PNG decoder.
5. **Never use** `CGWindowListCreateImage`, `CGDisplayStream`, the ScreenCaptureKit calls that take a rectangle, or SkyLight.
6. **Dimming is four `CALayer`s with a background colour.** They need no pixels. Border, handles, label and toolbar are small IOSurfaces painted by today's `overlay.paint`.
7. **One borderless non-activating `NSPanel` on the display under the pointer**, level 1000, no `drawRect:`, no Metal. Stock covers only that display too [S: `screengrabber.cpp:342-359`].
8. **Keep the display's own colour numbers and put its ICC profile into the PNG.** No conversion, no loss. My encoder has no `iCCP` chunk yet.
9. **Sign with one self-made certificate and ship `Shot.app`.** With ad hoc signing each rebuild loses the permission [S: TN3127]. A bare binary was not listed in the settings of 26.1 [D, Apple calls it a bug].
10. **The selector stays a process that ends.** AppKit, ScreenCaptureKit and the surface go with it. Measure the sum of Splat, WindowServer and `replayd`, never Splat alone: a held picture is charged to WindowServer [D].

## 1. Ways to get the pixels
| | `captureSampleBuffer` | `CGDisplayCreateImage` | `captureImageInRect`, `captureScreenshot(rect:)` | `CGWindowListCreateImage` | `CGDisplayStream` | `screencapture` |
| --- | --- | --- | --- | --- | --- | --- |
| Status | Current, from 14.0 [S] | Deprecated 14.4, obsolete 15.0 [S] | From 15.2 and 26.0 [S] | Deprecated 14.0, obsolete 15.0 [S] | Same [S] | Part of the system |
| Works on 26, 27 | Yes [D] | Yes on 26.7.3 and 27.2.1; `None` once on 26.6.2 [D] | With bugs, below | 30 s a call on 26.6.2 [D]; after a reboot 52 to 67 ms on 26.7.3, through the Python package `mss` [D] | Unknown | Yes, 0.14 s [D] |
| Result | IOSurface | `CGImage` | `CGImage` | `CGImage` | IOSurface | File |
| Read without a copy | **Yes**, lock the surface | No public way. Draw strips | As left | As left | Yes | Needs a decoder |
| Blocks | Two, on another thread | None | One | None | One | None |
| Extra process | `replayd` | WindowServer only [G] | `replayd` | WindowServer | WindowServer | One child, ends |
| Verdict | **Use** | **Measure** | No | No | No | **Fallback** |

**"Obsolete" is a compiler rule.** The header macro stops C and Swift from compiling against SDK 15 [S: `CGDirectDisplay.h:383`]. The name is still in the 15.5 library list [S: `CoreGraphics.tbd:1549`]. Blood declares foreign functions itself, so nothing stops me. Look it up with `dlsym`, so a system without it gives a message and not a program that does not start.

### Memory
| Report | Numbers |
| --- | --- |
| 27.2.1, 2940x1912 (F = 21.4 MiB), change in WindowServer [D: interspace] | `CGDisplayCreateImage`: 1 MiB when dropped at once, 234 MiB with 10 held. Filtered `SCScreenshotManager`: 18 MiB dropped, 216 MiB held |
| 26.7.3, `captureImageInRect` [D: interspace] | Loses one image per call. WindowServer reached 40 GB, the program itself stayed under 100 MB |
| 27.0.1, `CGDisplayCreateImage` released once too little [D: Capso] | WindowServer 16 GB after 6 days, 3.2 GB after quitting |
| 27.0.1, requests started without waiting [D: HyperHDR] | WindowServer from 0.9 to 7.9 GB in 17 minutes, shown as "Owned physical footprint (unmapped)" |

- So both good calls cost about one F while held, and WindowServer carries it. Activity Monitor would make Splat look small. That is not a saving.
- The kernel adds I/O mappings to a program's own footprint [S: `task.c:1226-1233`]. Once I map the surface, F may be shown for Splat as well, though the memory exists once (C2).
- `IOSurfaceSetOwnershipIdentity` can move the charge to another process [S: `IOSurfaceRef.h:466`]. It hides memory and saves none. Do not use it.
- What ScreenCaptureKit adds to my own process is unknown (C1). Load it with `dlopen` in the selector only, never in the hotkey holder.
- `queueDepth` is 8 by default and "more frames uses more memory" [S: `SCStream.h:274`]. Whether a single screenshot follows it is unknown. Set 1 and test.
- `getShareableContent` lists all windows and programs. Ask with `onScreenWindowsOnly` and release the list at once. A cheaper source of the display object may be `getCurrentProcessShareableContent`, which needs no permission [S: `SCShareableContent.h:151`]. Whether its display then captures other programs is unknown (C1).

### Pitfalls
- **Ask one display at a time.** On four displays with 26.6.1, parallel requests took 4.2 s and one after another 1.4 s. The display under the pointer was ready after 0.2 s when it went first [D: macshot 348].
- **The completion block may never come.** Seen on 26.7.3 after an ad hoc rebuild with an unanswered permission. `CGWindowListCreateImage` then took 30 s. Both were normal after a reboot and a new grant [D: freefall]. Check the permission first and stop waiting after 5 s, as Qt does [S: `qcocoascreen.mm`].
- **The block runs on another thread.** Retain the surface, write its address to a pipe, return. Blood's once-block does this (`pkg/objc/README.md`, tested design in `mac-blood.md`). Do not touch AppKit there.
- **Rectangle calls on 27.0.1** gave the main display at 1x in the corner of a 2x picture. The call with a filter was right [D: macshot 499].
- `width` and `height` are pixels and default to 1920x1080 [S: `SCStream.h:206`]. Leaving them out gives a scaled picture without an error.
- The pointer is in the picture by default [S: `SCStream.h:249`]. Set `showsCursor` to NO.
- `initWithDisplay:excludingWindows:` contains desktop, Dock and menu bar. The "including" form leaves them out unless told [S: `SCStream.h:122`].
- Capture before my window exists. Pins belong to another process and stay in the picture, as on X11.
- Displays are captured one after another, so `full` is not one moment.

### Why not SkyLight, streams or `screencapture`
- **SkyLight:** WebKit's list of private calls has `CGSHWCaptureWindowList` [S]. It captures windows, not the composed display. It needs the same permission [G], has no header and can vanish. I found no report of lower memory.
- **`CGDisplayStream`** gives an IOSurface in display colours [S]. But Apple's 15 release notes name it, with `CGWindowListCreateImage`, as a cause of system alerts [S].
- **`screencapture`** is held to the permission of the program that starts it [D: Carbon]. `-D n` picks a display [D], `-x` turns the sound off [D]. Its own memory ends with it. A picture as PNG must then be decoded into a surface of my own: again F, plus a decoder (about 90 KB in `wayland-capture.md`). Compare the pixel values once (C11).
- **No capture until "accept"**, with a see-through window over the live desktop, would save F during selection. It loses the frozen picture: menus close and videos move on. Stock freezes. Not chosen.

## 2. Permission
| Question | Answer |
| --- | --- |
| Who is remembered? | The code's "designated requirement". Ad hoc code has one "tied to that specific version of the code" [S: TN3127] |
| Self-made certificate? | The requirement becomes identifier plus certificate, and survives rebuilds [D]. Apple recommends a stable identity for this [S: forum 730043] |
| Ad hoc with a hand-written requirement of only the identifier? | No. Any program with that name would then inherit the permission [D: screen-cap 146] |
| Bundle or bare file? | Bundle. On 26.1 a bare file could be allowed but was not listed, so it could not be revoked [D: forum 807898; an Apple engineer: "IMO this is a bug"]. Whether a later version lists it is unknown |
| Who asks when a child captures? | The "responsible" process, normally the program that started the chain [D: Qt blog]. From Terminal that is Terminal. From my holder it is my holder |
| What does that mean? | Start the holder with `open` or launchd. The selector is the same signed file and inherits (C9). `shot gui` typed in a terminal should ask the running holder, else Terminal needs the permission |
| Way around it | The private `responsibility_spawnattrs_setdisclaim` makes a child answer for itself. LLDB and Qt Creator use it [D: Qt blog]. Not needed with a holder |
| Repeated question | Monthly since 15 [D]. An entitlement avoids it, but Apple gives it to remote desktop programs only [S]. The dates are in `~/Library/Group Containers/group.com.apple.replayd/ScreenCaptureApprovals.plist` [D]. `shot` must never write there. The owner may |
| Does `CGDisplayCreateImage` avoid the question? | Unknown. The release notes do not name it (C10) |
| Asking | `CGPreflightScreenCaptureAccess`, then `CGRequestScreenCaptureAccess` [S]. If refused: say where the switch is, exit 1. Without permission a capture may show only the wallpaper and my own windows [S: comment in `qcocoascreen.mm`], so always check first |

Signing: Keychain Access, Certificate Assistant, "Self Signed Root", type "Code Signing", many years. Then `codesign --force --sign "Shot Local" --identifier local.shot Shot.app`, and `codesign -d -r- Shot.app` must show `certificate`, not `cdhash`. Blood itself signs ad hoc, so this is one more step after each build.

## 3. Covering the screen
### Memory of each design
| Design | Picture memory | Verdict |
| --- | --- | --- |
| **A. Captured IOSurface as contents, small layers on top** | F + 1 to 2 MB | **Chosen** |
| B. `CGImage` as contents | F, if Core Animation keeps the surface behind it [G]. Else 2F | Only with `CGDisplayCreateImage` |
| C. `drawRect:` in a view | F + 1 to 3F | Stock: Qt keeps 2 to 3 surfaces (`v3-darwin.md` 2.2) |
| D. `CAMetalLayer`, `pkg/ui` | F + 2 to 3F + Metal | No. It gave 126 to 135 MB on Linux at 4K |
| E. Three bytes a pixel in private memory, as on X11 | 0.75F + a shown surface F | No. The shown surface must exist anyway |

### Layers, from bottom to top
All in the layer tree of one view that hosts its own root layer (`setLayer:` before `setWantsLayer:YES`). Apple warns against setting the contents of a layer that a view owns [S: `contents`].
1. **Picture.** `contents` = surface, `contentsGravity` = resize, `magnificationFilter` and `minificationFilter` = nearest, frame = whole display in points, black background below it.
2. **Drawn tiles.** Only where something is drawn, 256x256 pixels, 256 KB each.
3. **Dimming.** Four layers, black, alpha 65/256 (`DIM`, `overlay/paint.blood:11`). One while nothing is selected.
4. **Controls.** Border, 8 handles, label, toolbar, wheel, text caret. Opaque rectangles, each filled by `overlay.paint` from one arena.

Rules:
- Change everything in one `CATransaction` with `setDisableActions:YES`. Otherwise moves are animated over 0.25 s [G]. Blood does this at `pkg/ui/mac/shell_mac.m:3961`.
- **The same surface set twice does not update the screen** [D: forum 666954]. A changing control needs two surfaces in turn. Before writing check `IOSurfaceIsInUse` [S: `IOSurfaceRef.h`]. The third use waits for a free one, at most 250 ms.
- Coordinates: layers in points, `overlay` in pixels. Only the module that places layers divides by the scale. At scale 2 a border at an odd pixel is at half a point. That is allowed and exact [G, C4].
- `edgeAntialiasingMask` = 0 on all, no shadow, no corner radius, no `CAShapeLayer`, no mask: these may make the system allocate a full-size buffer [G].

### The window
| Property | Value | Why |
| --- | --- | --- |
| Class | `NSPanel`, borderless, non-activating, `canBecomeKeyWindow` = YES | Keys come without making Splat the active program. Blood: `shell_mac.m:990-1003`, `:2907-2925` |
| Level | 1000, screen saver [S: `CGWindowLevel.h:79`] | Menu bar 24, status 25, pop-ups 101. Stock gets only 8 through Qt [S: `qcocoawindow.mm:646`], below the menu bar |
| Spaces | `CanJoinAllSpaces`, `FullScreenAuxiliary`, `Stationary`, `IgnoresCycle` | Without the second it does not appear over a full-screen program, and no error says so [D: unwait] |
| Frame | `NSScreen.frame`, not `visibleFrame` | Covers menu bar and notch area. Override `constrainFrameRect:toScreen:` to return its input [S: `NSWindow.h:272`] |
| Notch | Keep toolbar and label out of `safeAreaInsets` [S: `NSScreen.h:60`] | The pixels exist in the picture but not on the panel [G] |
| Other | `opaque` YES, `hasShadow` NO, `animationBehavior` none, `hidesOnDeactivate` NO, `releasedWhenClosed` NO | A panel hides itself when its program is not active, unless told |
| Policy | Accessory, before the first window | No Dock icon |

- **Cost of AppKit:** small programs with a menu bar icon report 10 to 16 MB (`mac-desktop.md`), another one 13 MB [D: minitray]. A bare panel may be less (C3). There is no public way to a window without AppKit. A window made through private SkyLight calls would leave me without AppKit's text input [G]. Not chosen.
- **No `[NSApp run]`.** Pull with `nextEventMatchingMask`, as `shell_mac.m` does. No menu bar, no nib, no tabbing. Do not touch `NSWorkspace` or `NSOpenPanel`.
- **A hang covers the whole screen.** Keep X11's 20 s alarm (`ALIVE_SECONDS`, `apps/shot/selector.blood:5`). The window goes when the process dies.
- Leave when displays change, and when the machine sleeps or locks.

### Several displays and scale
- Pointer: `CGEventCreate(NULL)` and `CGEventGetLocation`, then `CGGetDisplaysWithPoint`. The origin is top left there and bottom left in AppKit. Convert in one place.
- Size: `contentRect` times `pointPixelScale` of the filter [S, Chromium does it]. Compare with the surface's width and height, else stop. In a scaled mode ("4K looks like 1440p") this is points times 2, more than the panel has. Saved files have that size too, as in stock.
- `bytesPerRow` can exceed 4 x width. Always read `IOSurfaceGetBytesPerRow`.
- During a drag, events stay with my window when the pointer leaves it [G]. Clamp to the display.
- A click on another display goes to the program there and takes the keyboard from Splat. Take it back with `makeKeyWindow` when the pointer returns. Covering the other displays with plain dark windows would need no picture, but stock does not do it.
- `full`: with equal scales copy rows, else enlarge by whole pixels, black gaps. Stream rows, one surface at a time where the layout allows. Stock joins everything first: 185 MB for 57 MB of screens in one example (`v3-darwin.md` 2.5).

## 4. Colour
| Way | Saved file | On screen | Verdict |
| --- | --- | --- | --- |
| **Display numbers, display profile in `iCCP`** | Exact, wide colours kept | Same numbers in, same out | **Default** |
| Ask for sRGB (`colorSpaceName` = `kCGColorSpaceSRGB`) | Any viewer, P3 clipped, rounded | Converted twice: small shifts | Option `--srgb`, `full` over different displays |
| Display numbers, no profile | Looks dull or too strong elsewhere | Same | Never |

- The picture has the display's colour space unless I ask for another [S: `SCStream.h:284`].
- **Tag the surface as well**: property `IOSurfaceColorSpace`. If the capture has none, set it from `CGDisplayCopyColorSpace`. WebKit writes a property list there [S: `IOSurface.mm:1004`], Chromium a name or ICC data [S: `io_surface.cc:423`]. With the display's own profile the system then converts from a space to itself. Whether that is exact to the bit must be tested (C4).
- Profile for the file: `CGDisplayCopyColorSpace`, then `CGColorSpaceCopyICCData` [S], compressed, chunk `iCCP` before `IDAT`. A few KB [G]. Also for pins and the clipboard.
- Drawing colours are meant as sRGB. Convert each once with `CGColorCreateCopyByMatchingToColorSpace`, else red looks stronger than chosen on P3. The colour the user sees in my wheel must be the converted one.
- Custom profiles exist that do not survive conversion there and back. One tool had wrong colours on such a display [D: macshot changelog]. This is one more reason not to convert.
- **HDR:** capture is SDR by default [S: `SCStream.h:365`]. Bright HDR video looks flatter once frozen. `RGhA` needs twice the memory. Not supported. `wantsExtendedDynamicRangeContent` stays NO.

## 5. Reading rows, export, giving memory back
1. `IOSurfaceLock` with read-only and `IOSurfaceGetBaseAddress`. Use the same flag for lock and unlock [S: `IOSurfaceTypes.h`]. Locking for reading does not disturb the shown picture [G].
2. `core.Canvas` expects 3 bytes a pixel without gaps (`core/canvas.blood:300-329`). Add a source with 4 bytes and a row length. Only `unpack` changes.
3. Swap red and blue in this one function. Write PNG without alpha.
4. **Accept:** order the window out, set `contents` to nil, `CATransaction flush`, draw the last edits, write rows, release sample buffer and surface, exit.
5. `IOSurfaceSetPurgeable(Empty)` throws the pixels away at once [S: `IOSurfaceRef.h:414-428`]. Useful if the process must go on, for example while it waits for a pipe. It may be refused for a surface that another process made [G]. Exit is better.
6. With `CGDisplayCreateImage`: `CGDataProviderCopyData` makes a second F. Instead draw strips of 64 rows into a bitmap context of the same colour space, 0.8 MB at 3024 wide. Exactness to be tested.

## 6. Pointer, keyboard, text
- Mouse: `acceptsFirstMouse:` YES, and `NSTrackingArea` with moved, `ActiveAlways`, `InVisibleRect` (`shell_mac.m:1535`, `:1590`). With `ActiveAlways` no `cursorUpdate:` comes [S], so set the cursor on each move.
- **The cursor shape is ignored while another program is active** [D: SnapScreen 64 and others]. Three ways:
  1. The private connection property `SetsCursorInBackground`, looked up with `dlsym`, plus setting the cursor again on moves. Used by several tools [D]. **Try first (C6).**
  2. `[NSApp activate]`. Apple does not promise it works since 14 [S: `NSApplication.h:218`], and it takes the focus from the user's program.
  3. Nothing. An arrow is usable.
- Keys: read them from the event queue. I have no menu, so Cmd+C, Cmd+S and Cmd+Z come as plain key events. System shortcuts such as Cmd+Tab stay active.

| Text input | `NSTextInputClient` | `UCKeyTranslate` |
| --- | --- | --- |
| Dead keys, all layouts | Yes | Yes, with the state kept by me |
| Chinese, Japanese, Korean, emoji window, accent menu | Yes | No [G] |
| Apple's word | The way for own text views [S] | "Discouraged in applications" [S] |
| Code | About 10 methods on the view, working example `shell_mac.m:1759-2060` | One call and a layout query |
| Memory | More, unknown (C7) | Small |

**Choose `NSTextInputClient`.** Pass keys to `interpretKeyEvents:` only while the text tool writes. Also give `windowLevel` as 1000: the header offers it for windows above level 3 [S: `NSTextInputClient.h:92`]. Otherwise the list of candidates opens behind me. Marked text needs one new state in `overlay.Session`: text that is shown but not final. If C7 shows more than 5 MB, use `[NSEvent characters]` first and connect the client only when an input method is selected.

## 7. Call order and reuse
**Start:** `CGPreflightScreenCaptureAccess`. Pointer, display. `dlopen` ScreenCaptureKit. `getShareableContentExcludingDesktopWindows:NO onScreenWindowsOnly:YES`. Find the display by `displayID`. `SCContentFilter initWithDisplay:excludingWindows:@[]`. `SCStreamConfiguration`: width, height, `BGRA`, `showsCursor` NO, `queueDepth` 1, `captureResolution` best. `captureSampleBufferWithFilter`. In the block: `CMSampleBufferGetImageBuffer`, `CVPixelBufferGetIOSurface`, retain, signal. Release content, filter, configuration and sample buffer; keep only the surface.
**Check:** one plane, `BGRA`, expected size, row length at least 4 x width, allocation at least rows x row length.
**Cover:** `sharedApplication`, accessory, panel, view, layers, one transaction, `orderFrontRegardless`, `makeKeyWindow`, first cursor.
**End:** as in section 5.

| From Blood | Use |
| --- | --- |
| `pkg/objc`: `class_builder.blood:130-242`, `block.blood`, `retained.blood`, `cg.blood:13-31`, `objc.blood:72` | Yes: classes for panel and view, blocks, references, rectangles, autorelease pool |
| `pkg/ui/mac/shell_mac.m` | As a pattern only: panel, tracking, text input |
| `pkg/ui/mac/metal_mac.m:2070` (IOSurface as a texture) | No, Core Animation does it |

There is no capture, ScreenCaptureKit or permission code in Blood [S: searched].

## 8. Experiments on a Mac
`fp` means: `for p in "$PID" $(pgrep -x WindowServer) $(pgrep -x replayd); do sudo footprint $p | head -5; done`. Take it before, during and 5 s after. Run each 10 times. Record `sw_vers` first.

| | Do | Read and decide |
| --- | --- | --- |
| C1 | One small program, one capture, then `sleep 60`, `fp`. Modes: sample buffer; the same with the current-process list; with `queueDepth` 1 and 8; `CGDisplayCreateImage`. Also after `dlopen` only | My own MB of each framework; time; nil or not. Picks the capture call |
| C2 | C1's surface as `contents` of a full-size layer; `fp`; then lock and read all rows; `fp`; `vmmap -summary $PID \| grep -i iosurface` | One F in total? Does mapping add F to Splat? |
| C3 | Empty borderless panel with a black layer, 60 s, `fp`; the same with `sharedApplication` only | Least cost of AppKit and of a window |
| C4 | Show noise and a ramp of all 256 values per colour, cover, capture again, compare bytes. Surface tagged, not tagged. Built-in display, external display, scaled mode, sizes with odd pixels | 0 differences in the selection. Else try the other tagging |
| C5 | Same with dimming; drag for 60 s, `fp` and `sudo powermetrics --samplers tasks -n 1` | Dimmed value within 1; no growth |
| C6 | Start from the hotkey while Safari is active; move over handles; with and without the private property | Cursor shape; keys arrive; Safari keeps its focus after closing |
| C7 | Text tool with ABC, dead key Option+E then E, German, Pinyin, Ctrl+Cmd+Space; `fp` before and after | Text right; list above my window; MB |
| C8 | Full-screen Safari, second Space, Mission Control, notch machine | Covers menu bar and notch area, nothing slides |
| C9 | Sign, allow, capture from holder, from Terminal, by launchd; rebuild, sign, repeat; then the same ad hoc | Who is listed in Settings; when it asks again |
| C10 | Two users of the permission: one build with each capture call, 5 weeks | Which one brings the monthly question |
| C11 | `screencapture -x -D 1 a.png` against my file: `sips -g profile -g pixelWidth`, compare pixel values | Same numbers and same profile name? |
| C12 | 100 captures with accept, cancel and `kill -9` | WindowServer and `replayd` back to the start within 1 F |
| C13 | Refuse the permission; leave the question open; revoke while the selector is open | Message within 5 s, never a hang, never a wallpaper-only file |
| C14 | Play HDR video, capture, compare by eye and with `screencapture` | Decide whether HDR needs a note |

**If only four are run:** C1, C2, C3 and C4.

## 9. Limits (chosen)
| Thing | Limit |
| --- | --- |
| Displays; side of one display; side of the joined picture | 16; 16,384; 32,768 |
| All pictures together | 512 MiB, checked before the request |
| Row length | 4 x width to 4 x width + 4,096 |
| Layers | 32 controls and dimming, 1,024 tiles |
| Arena for controls | 2 MiB, two surfaces each |
| Waiting: display list, capture, free surface | 5 s, 5 s, 250 ms |
| Requests in flight; retries | 1; 1, only if the display size changed |
| ICC profile | 1 MiB, else sRGB with a note |
| Marked text | 256 bytes |

## 10. Test plan with bugs to plant
| Check | How | Bugs to plant |
| --- | --- | --- |
| Capture exact | Own noise window in a known colour space, compare file and window | Red and blue swapped; row length ignored; width in points |
| Cover exact | C4 as a test | Linear filter; layer half a pixel off; wrong profile on the surface |
| Drag | Random events, recapture, against `overlay.paint` | Same surface set twice; write while in use; actions not disabled |
| Profile | Read `iCCP` with Pillow, compare with the display's | Chunk after `IDAT`; profile of the wrong display |
| Drawing colour | `#FF0000` on a P3 display, convert the file to sRGB, expect red within 1 | No conversion; converted twice |
| Two displays, one left of the main one, one at 1x | Exports and places | Bottom-left and top-left mixed; negative place lost |
| Leaks | C12, `leaks $PID` | One release too few of surface, image or list |
| Hanging answers | Fake capture layer: block never comes, comes late, twice, with an error, with another format | Wait without limit; free the late surface twice |
| Permission | C13 | Capture without checking; exit code 0 on refusal |
| Freeze | Endless loop with the cover open | No alarm |

Kernel and `overlay` logic can be tested on Linux with a fake surface. The rest needs a Mac with a person who allowed the program once.

## 11. What I could not check
- **Everything that needs a Mac.** The most important unknowns: who is charged for the surface, what ScreenCaptureKit adds to my process, and whether an untouched picture is shown bit for bit.
- The 26 SDK. New there: `SCScreenshotConfiguration` with a `fileURL`, so the system can write the file itself [S]. It might make `full` nearly free of memory. Try after C1.
- macOS 27, which is already out. Reports differ from 26 in places. If the Mac runs 27, run C1 and C9 first.
- The one `None` from `CGDisplayCreateImage` on 26.6.2: the state of the permission was not given.
- Several developer pages were blocked by a rate limit. The cursor property rests on two read pages, and no page that I read names a macOS version for it.
- Whether the capture's alpha is always 255. The black background covers a wrong one on screen, and the export ignores it.

## Sources
- Headers: `raw.githubusercontent.com/alexey-lysiuk/macos-sdk`, `MacOSX15.5.sdk` (line numbers for `CALayer.h`, `SC*.h`, `CGDirectDisplay.h`, `IOSurfaceRef.h:466`, `NSTextInputClient.h`, `NSApplication.h`, `NSScreen.h`); `phracker/MacOSX-SDKs`, 11.3 (`CGWindowLevel.h`, `NSWindow.h`, `IOSurfaceRef.h:414`, `IOSurfaceTypes.h`). Kernel: `apple-oss-distributions/xnu`, `osfmk/kern/task.c`.
- Apple: [15 release notes](https://developer.apple.com/documentation/macos-release-notes/macos-15-release-notes), [SCScreenshotManager](https://developer.apple.com/documentation/screencapturekit/scscreenshotmanager), [SCScreenshotConfiguration](https://developer.apple.com/documentation/screencapturekit/scscreenshotconfiguration), [contents](https://developer.apple.com/documentation/quartzcore/calayer/contents), [TN3127](https://developer.apple.com/documentation/technotes/tn3127-inside-code-signing-requirements), [entitlement](https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.developer.persistent-content-capture), [UCKeyTranslate](https://developer.apple.com/documentation/coreservices/1390584-uckeytranslate), forum [807898](https://developer.apple.com/forums/thread/807898), [730043](https://developer.apple.com/forums/thread/730043), [666954](https://developer.apple.com/forums/thread/666954).
- Source: Chromium `ca_renderer_layer_tree.mm:1433`, `screen_capture_kit_device_mac.mm:453`, `io_surface.cc`; WebKit `IOSurface.mm`, `CoreGraphicsSPI.h:521`; Qt `qcocoascreen.mm` (dev), `qcocoawindow.mm` (6.12.1).
- Reports: [interspace 9](https://github.com/cnrad/interspace/pull/9), [Capso 350](https://github.com/lzhgus/Capso/issues/350), [HyperHDR 1637](https://github.com/awawa-dev/HyperHDR/pull/1637), [1640](https://github.com/awawa-dev/HyperHDR/pull/1640), [macshot 348](https://github.com/sw33tLie/macshot/issues/348), [499](https://github.com/sw33tLie/macshot/issues/499), [30 s calls](https://github.com/microsoft/amplifier-bundle-computer-use/issues/12), [freefall 1234](https://github.com/walidboulanouar/freefall/issues/1234), [SnapScreen 64](https://github.com/thedanielyuan/SnapScreen/pull/64), [sidevoice 141](https://github.com/sidevoice/sidevoice-desktop/pull/141), [Carbon](https://github.com/mstallone/retinashot), [minitray](https://github.com/ervareza/minitray), [screen-cap 146](https://github.com/ContractorKeith/screen-cap/issues/146), [cdhash](https://nick-liu.com/posts/tcc-cdhash-trap/), [Qt blog](https://www.qt.io/blog/the-curious-case-of-the-responsible-process), [monthly question](https://tidbits.com/2024/08/19/apple-reduces-excessive-sequoia-permission-requests-shifts-to-monthly/), [its file](https://lapcatsoftware.com/articles/2024/8/10.html), [overlay](https://unwait.ai/blog/macos-overlay-that-never-steals-focus).
