# The pin window as a good X11 citizen

Marks: **[R]** ran here, **[S]** read in source or a specification, **[G]** guess.
Ran against openbox 3.6.1, xfwm4 4.18.0, mutter 46.2, kwin_x11 5.27.11, i3 4.23, awesome 4.3, bspwm 0.9.10 (stock configurations) and no window manager ("none"). Compositors: picom 10.2 and those of xfwm4, mutter, KWin.
KWin 6.2 was read, not run. Clients were raw Python on the wire. Input was fake (XTEST).

## Decisions

1. **Managed window**, not override-redirect. Type `DIALOG`, state `ABOVE`, no decorations through `_MOTIF_WM_HINTS`, static gravity, depth 24.
2. **Never take the focus on mapping.** Map with `WM_HINTS.input = 0`; set it to 1 about 300 ms after `MapNotify`. This differs from stock, whose kind of window took the focus on all seven window managers [R].
3. **Any button press on the pin calls `SetInputFocus`** with the time of that event. This gives keys everywhere, including bspwm and no window manager.
4. **Settle after mapping:** wait for quiet, compare place and size with what we wanted, ask again, at most 3 times. Accept what remains.
5. **Drag: move the window ourselves.** Do not use `_NET_WM_MOVERESIZE`. Send `_NET_MOVERESIZE_WINDOW` when it is in `_NET_SUPPORTED`, otherwise `ConfigureWindow`.
6. **Wheel: core buttons 4 and 5**, 3% a step as stock, but around the pointer. One request with all four numbers, one in flight.
7. **Opacity:** `_NET_WM_WINDOW_OPACITY` on our own window only. Range 0.1 to 1.0.
8. **Menu:** one override-redirect window of ours, with pointer and keyboard grabs, `owner_events` = 0.
9. **Border:** 2 px plain line around the picture, in the interface colour, contrast colour when the pointer is inside. No ARGB window, no blur.
10. `WM_DELETE_WINDOW` and `_NET_WM_PING`. No `WM_TAKE_FOCUS`, no `_NET_WM_SYNC_REQUEST`, no XInput2.

## 1. Kind of window

| Option | For | Against |
|---|---|---|
| **Managed, DIALOG + ABOVE** (stock) | Alt-Tab, taskbar, workspaces, user rules, the WM's own move keys. Above a newly mapped window on all seven [R] | Seven ways of placing and focusing; needs decisions 2 to 4 |
| Override-redirect | Exact place, no focus trouble, about 100 lines less [G]. Focus by click worked on all [R] | On top of everything, also fullscreen video [R]. No Alt-Tab, same place on every workspace. Can cover a screen locker that does not raise itself [G] |
| Both, chosen by desktop | | Two code paths to test |

Others: ksnip uses a managed frameless window (`Qt::CoverWindow`) [S]. Deepin uses override-redirect on X11 (`BypassWindowManagerHint`) [S]. dunst is override-redirect [S]. screenkey is managed, above, refuses focus [S]. nsxiv sets `USPosition` and only `WM_DELETE_WINDOW` [S]. Spectacle has no pin; it is an open request [S].

### Window type [R]

| Type | openbox | xfwm4 | mutter | KWin 5 | i3 | awesome | bspwm |
|---|---|---|---|---|---|---|---|
| **DIALOG** | good | good | good | good | floats | floats, 22 px title | floats |
| UTILITY | good | no taskbar | no taskbar, "demands attention" | good | floats | floats, no title | **tiled, 787x884** |
| SPLASH | good | no taskbar | no taskbar | **not on top** | floats | no title | **tiled** |
| NOTIFICATION | good | loses ABOVE | no taskbar | good | **tiled** | title | unmanaged |
| NORMAL | good | good | good | good | **tiled** | title | **tiled** |

- DIALOG is the only type that is right everywhere. On awesome the default rules add a title bar although we ask for none.
- The list `DIALOG, UTILITY` removes that title bar and still floats on i3 and bspwm [R]. It has more side effects to think about. Keep plain DIALOG; try the list only if awesome users complain.
- i3 floats DIALOG and UTILITY (`manage.c:457`) [S]. bspwm floats and **centres** DIALOG (`rule.c:228`) [S].

### Decorations, desktops, taskbar
- `_MOTIF_WM_HINTS` = `2,0,0,0,0`. It removed the frame on openbox, xfwm4, mutter, KWin and the title on i3 [R]. bspwm keeps its own 2 px border [R].
- Leaving out the maximise function in that hint changed nothing on KWin [R]. Do not bother.
- One desktop, as stock. "Sticky" works if ever wanted: set the state **and** `_NET_WM_DESKTOP` = 0xFFFFFFFF [R]; i3 also needs one of them to float and stick [S].
- Do not set `SKIP_TASKBAR`. The taskbar and Alt-Tab are the only way to a pin without the mouse.
- A fullscreen window covers the pin on openbox, KWin, i3 and awesome, not on mutter, xfwm4 and bspwm [R]. Accept it.
- Without a window manager nothing keeps the pin on top [R]. Do not raise it again and again; two such programs would fight.
- Set `WM_CLASS`, `WM_NAME` and `_NET_WM_NAME` ("flameshot-pin", which users' rules may match), `_NET_WM_PID`, `WM_CLIENT_MACHINE`.

### Focus when it appears [R]
A program had the focus and a key was typed after the pin was mapped.

| Method | Focus kept on | Trouble |
|---|---|---|
| Nothing (as stock) | none | All take it with DIALOG. Stock itself was not run, only a window with its properties |
| `_NET_WM_USER_TIME` = 0 | openbox, xfwm4, mutter, KWin, i3 | **awesome and bspwm take it.** mutter and KWin add `DEMANDS_ATTENTION`: a flashing entry or a message |
| `input` = 0 + `WM_TAKE_FOCUS` | all but awesome | Extra messages; on awesome the typed key was lost |
| `input` = 0 for ever | all | A taskbar or Alt-Tab cannot activate it (only i3 can) |
| **`input` = 0, then 1** | all | At 0 ms after mapping, awesome took the focus in 1 of 6 tries. At 50 and 300 ms, 0 of 6 on every one |

With `input` back at 1, activation by a taskbar message worked on all except bspwm [R].
The whole recipe (0, then 1, then `SetInputFocus` on press) passed 21 of 21 rounds on seven window managers: typing stayed in the program, a click gave the pin keys, a click on the program gave them back, and closing the pin returned the focus [R].

### Place
Position flags: `USPosition | USSize | PSize | PWinGravity`, gravity Static (10). Without a position the pin is centred or put elsewhere on most [R].

| WM | Error after mapping | After settling |
|---|---|---|
| openbox, xfwm4, mutter, KWin | 0,0 in the middle of the screen | 0,0 |
| i3 | +2,+18 | 0,0 after 1 request |
| awesome | hundreds of px (its own placement) | 0,0 after 1 request with static gravity, 2 with north-west |
| bspwm | centred | 0,0 after 2: it adds its 2 px border |
| openbox, KWin, picture over two monitors | pushed onto one | 0,0 after 1 |
| mutter, partly outside the desktop | pushed inside | **stays pushed inside** |

Real Xorg with 1920x1080 beside 1600x1200 gave exact places on the second monitor and across both, except on xfwm4 (see Unknown) [R].

**Settle, exactly:** after `MapNotify` read events until 80 ms pass without one (limit 400 ms). Get size and `TranslateCoordinates`. If wrong, ask for the wanted place. If still wrong by the same kind of error, subtract the error and ask again. Keep that offset: on bspwm the drag needs it too [R].

**A picture as large as a monitor:** KWin marks it maximised, and then ignores **every** later move and resize [R]. If the state contains `MAXIMIZED_*`, send `_NET_WM_STATE` remove for both, then ask for the place again. This fixed it for a picture of exactly that size [R]; with our 4 px of border on top it is not tested.

## 2. Moving

| Option | For | Against |
|---|---|---|
| `_NET_WM_MOVERESIZE` (stock) | Snapping, moving to another workspace at the edge, one message | Not in awesome 4.3 and bspwm, so the other way is needed as well. Stuck grabs, see below. KWin's snapping in a corner **resized the pin to 800x450** [R] |
| **Move it ourselves** | One path everywhere, exact, cannot get stuck, no ungrab. ksnip and Deepin do this [S] | No snapping. Mutter does not let us leave the desktop |
| Both, by name of the WM | Best on each | Name lists rot |

**The race** [R]. The button is released, then our message arrives:

| | openbox | xfwm4 | i3 | KWin | mutter |
|---|---|---|---|---|---|
| Pin follows the pointer with no button held | yes | yes | yes | yes | no |
| Stuck, release at once after the message | 12/12 | 12/12 | 12/12 | 12/12 | 0/12 |
| Stuck, release 1 ms after it | 0 | 0 | 0 | 1/12 | 0 |
| `_NET_WM_MOVERESIZE_CANCEL` frees it | yes | **pointer still grabbed** | **ignored** | yes | not needed |

- Mutter asks the server for the button state after grabbing [S]. Its fix from 2013 describes this very race. GTK sends CANCEL [S]. Qt 6.6 sends the message at once on press [S], so stock has the race on a quick click.
- Forgetting `UngrabPointer` before the message broke the drag on every one that supports it, and left KWin in a broken state [R].

**Our own move:**
1. On press of button 1: `SetInputFocus`; remember pointer (root) and window place. The automatic grab of the press delivers all motion.
2. Read all waiting motion, use the newest, ask for `place + pointer - start + offset`.
3. End on release, or on motion whose state has no button 1.

| Request | openbox | xfwm4 | mutter | KWin | i3 | awesome, bspwm, none |
|---|---|---|---|---|---|---|
| `ConfigureWindow`, partly off the desktop | ok, 18 to 32 px stay visible | ok, 29 px stay visible | clamped | **clamped** | ok | ok |
| `_NET_MOVERESIZE_WINDOW`, same | same | same | clamped | **exact** | ok | not supported |

- KWin skips its clamp for that message (`x11window.cpp:4129`, 6.2) [S]. First number: `10 | 0xF00 | 1<<12`.
- 30 and 60 step drags ended exactly right on all [R].
- **Cost accepted:** on mutter, and probably Cinnamon [G], a dragged pin stops at the desktop edge. The user can still use the WM's own move (Super or Alt + drag).

## 3. Keyboard and closing

| Option | Result |
|---|---|
| Wait for the WM to focus on click | Works with `input` = 1 on all but bspwm when the hint changed after mapping [R] |
| **`SetInputFocus(pin, RevertToParent, press time)`** | Works on all, and with none [R] |
| `XGrabKey` or grabbing the keyboard | Steals keys from the program in use. No |

- Ignore a `BadMatch` from `SetInputFocus`: the window may just have been unmapped.
- Esc and the configured shortcut close. 0 to 9 set opacity. Use the existing key map code. On French keyboards digits need Shift; stock has the same rule [G].
- All seven sent `WM_DELETE_WINDOW` when asked to close [R]. openbox, xfwm4 and KWin also sent `_NET_WM_PING` [R]: answer by sending the same event back to the root with `window` set to the root [S]. A pin that lists PING but does not answer may be offered for killing, so file dialogs, PNG writing and clipboard work must not block its loop.
- If `_NET_SUPPORTING_WM_CHECK` is missing, nothing changes except that there is no close button. Esc, click and drag still work [R].

## 4. Opacity [R]
Black pin on white, 0.5 gives grey 127 or 128:

| | Property on our window | Notes |
|---|---|---|
| xfwm4, mutter, KWin compositors | works | before mapping, changed live, removed = opaque |
| picom + openbox, i3, awesome, bspwm, none | works | openbox and awesome copy it to the frame themselves |
| No compositor | no effect | Do nothing, as stock |

- One CARDINAL, 32 bits, `round(opacity * 0xFFFFFFFF)`. Qt does the same [S]. Never touch the frame.
- Stock's menu goes down to 0.0, which leaves an invisible window that still takes clicks [S]. Stop at 0.1, as the keys do.
- `_NET_WM_CM_S0` without an owner means no compositor. The two menu entries could then be grey; optional.

## 5. Wheel and resizing

| Option | For | Against |
|---|---|---|
| **Core buttons 4 and 5** | Already in our event code. The server turns smooth scrolling into these, one per full step [S: `emulate_scroll_button_events`] | No fine steps on touchpads |
| XInput2 valuators | Smooth, pinch possible | New extension, device tracking. Stock takes a full 3% for **every** tiny event, so it zooms wildly on touchpads [S] |

- Stock on X11 adds 3% of the original size per event and never commits (`scrollEvent`, no-phase branch) [S]. It keeps the top-left corner fixed. We zoom around the pointer, as Deepin does [S].
- Keep the scale as a number and the pointer's place as a fraction of the picture. Compute place and size from those each time. After 15 steps in and 30 out, place and size were as computed on all but bspwm (its 2 px) [R].
- Ignore 6 and 7. Add up all waiting wheel presses, then send one request.
- **Place and size in one request.** Two requests show a jump.
- **Pacing.** 400 requests at once were all worked off, in 9 to 93 ms [R]: no harm, but wasted copies. Waiting for the matching `ConfigureNotify` cost 0.1 to 0.4 ms a step, awesome 2.1 ms and 7 ms at worst [R]. If nothing comes in 50 ms, go on: a refused or unchanged request may send no event.
- **The answer decides the size.** Mutter cut 2400x1350 at -300,-200 to 1600x900 at 0,0 [R]; tiling and user rules do the same. Always draw for the size we **got**: same scale, cropped, never stretched.
- Read the size from every `ConfigureNotify`. Its place is relative to the frame unless the event is synthetic [S]. Use `TranslateCoordinates` at the start of a drag or zoom instead.
- **No flash:** background `None`, bit gravity north-west, repaint after `ConfigureNotify`. With a background colour and default gravity the colour was seen in 4 of 1,666 samples (openbox) and 22 of 1,680 (KWin); with `None`, 0 on openbox, xfwm4, mutter and KWin [R].
- `_NET_WM_SYNC_REQUEST` only paces resizes made by the window manager. A pin has no resize handles. Leave it out.

## 6. Menu

| Option | For | Against |
|---|---|---|
| **Own popup, one flat list** | Stock look and all 7 entries. Text and strips already exist | Grab rules, about 200 lines [G] |
| Keys only (C, S, R, L, +, -) | Almost no code | Nobody finds them. Good as an addition |
| Buttons inside the pin | No grabs | A pin may be 100 px wide |
| Close on right click | Tiny | Loses copy, save, rotate |
| Menu through D-Bus | We have menu code for the tray | No desktop opens such a menu for a window [G] |

**Behaviour, same on all eight set-ups [R]:** mapping the popup while the button is still down and then grabbing succeeded at once; the release and outside clicks came to the menu; the program below saw neither clicks nor keys; the menu was above the pin; the focus did not move.

Rules:
1. On press of button 3: focus the pin, map the popup (`POPUP_MENU` type, `WM_TRANSIENT_FOR`), then `GrabPointer` and `GrabKeyboard` with the press time. Before mapping, grabs fail with status 3 [R].
2. **`owner_events` = 0 for the keyboard.** With 1 on i3 the keys went to the pin instead of the menu, because i3 had focused it [R].
3. Pointer grab refused: close the menu. Keyboard refused (status 1 while another program holds it [R]): go on with the mouse.
4. A release within 4 px of the press and 300 ms opens the menu and does nothing more. A later release over an entry chooses it.
5. Up, Down, Enter, Esc. A press outside closes and is not passed on.
6. Place it at the pointer. If it does not fit the **monitor under the pointer**, flip to the left or upwards, then clamp.
7. While it is open the screen cannot be locked (known from the selector). Close it after 60 s without input, and on `VisibilityNotify` fully obscured.
8. Ungrab both, sync, destroy, **then** run the action.

## 7. Border

| Option | Cost | Result |
|---|---|---|
| Stock glow: ARGB window, 7 px, blur 14 | Own colormap, blur, alpha in every strip | Without a compositor the see-through margin is **black** [R]. 7 px outside the desktop is refused at corners by mutter [R] |
| **2 px line outside the picture** | Four fills | Seen on any background, works without a compositor |
| 2 px line over the picture | Same | Exact place at edges, but hides picture |
| X11 border attribute | Zero drawing | Tiling WMs set their own [S]; not dependable |
| Leave it to the compositor's shadow | Zero | Often off for undecorated windows [G] |

- Window = picture + 4 px each way, placed at captured place - 2, so the picture covers exactly what was captured. At a corner mutter moves it by 2 px. Accept.
- If one colour is not enough, use 1 px interface colour outside and 1 px light inside. Decide on screenshots.
- Depth 24 with the root's visual keeps the strips and `ShmPutImage` as they are.

## Limits to set

| Limit | Value |
|---|---|
| Pins at once | 16 [G]; refuse with a message |
| Smallest picture side when zooming | 100 px, as stock. A picture captured smaller stays as it is until zoomed |
| Largest window | 16,384 px a side and 33 million pixels: a compositor holds 4 bytes for each |
| Scale | 0.05 to 20 |
| Settle requests; quiet; total | 3; 80 ms; 1.5 s |
| Input hint back to 1 | 300 ms after `MapNotify` |
| Wait for `ConfigureNotify` | 50 ms |
| Opacity | 0.1 to 1.0 |
| Menu entries; idle | 7; 60 s |

## Tests that would catch mistakes
Each on openbox, i3 and "none"; KWin, mutter, xfwm4, awesome and bspwm at least before a release.

1. Type a key 100 ms after pinning: the other program gets it, and no `DEMANDS_ATTENTION` is set.
2. Click the pin, press 5: opacity property is 0x80000000. Press Esc: window gone, focus back.
3. Pin at a known place; read the screen: the picture's pixels equal the captured ones at the same place. Also on monitor 2, across both, and at 0,0.
4. Pin of a whole monitor, then drag by 100,80: it moves (fails on KWin without the maximised rule).
5. Press and release without moving, then move the pointer 300 px: the pin stays, and `GrabPointer` by another client succeeds.
6. Drag in 30 steps with a tail beyond the edge: end place exact, except the listed clamps.
7. 15 wheel steps in, 15 out: same place and size within 1 px. The picture point under the pointer moves at most 1 px.
8. Fake a WM that grants half the size asked for: drawn cropped, no stretch, no endless requests. Fake one that never answers: the loop goes on.
9. Sample the pin's centre while zooming: only picture colours.
10. Right click at each screen corner: menu fully on that monitor. Keys work on **i3**. Click outside: the program below sees nothing.
11. Hold the keyboard from another client, open the menu: the mouse still works.
12. `_NET_CLOSE_WINDOW` closes one pin only. A PING gets its answer while a save dialog is open.
13. Kill the window manager and start another while a pin is shown: still there, still movable.

## Unknown
- **Real hardware.** Fake input only. No touchpad, touch, GPU or real monitor was used.
- **xfwm4 with two monitors.** In my Xorg rig it saw only the first (`_NET_DESKTOP_GEOMETRY` 1920x1080), and pinned windows at x = 1891. Its own drag had the same limit, so I blame the rig, but the second monitor is untested there.
- KWin 6 (read only), Cinnamon (muffin), MATE (marco), Enlightenment, dwm, fluxbox: not run. User configurations of i3 and awesome can change everything.
- awesome's next version supports `_NET_WM_MOVERESIZE` (merged change 3859) [S]. This does not affect us.
- Settings for "focus follows mouse": not tested. The pin may then take the focus when it appears under the pointer.
- Test 13 (WM restart) was not run. The settle step would be needed again after a new WM adopts the window [G].
- Mixed scaling: the pin shows physical pixels 1:1. Stock divides by the device ratio.
- GNOME 50 has removed its X11 session and Plasma 6.8 plans to (headlines only, not read in full). XFCE, Cinnamon, MATE and tiling WMs will matter more over time.

## Sources
- Window managers, tagged source from GitHub: [mutter 46.0](https://raw.githubusercontent.com/GNOME/mutter/46.0/src/x11/window-x11.c) and `core/constraints.c`; [KWin 6.2](https://raw.githubusercontent.com/KDE/kwin/Plasma/6.2/src/x11window.cpp); [xfwm4 4.18.0](https://raw.githubusercontent.com/xfce-mirror/xfwm4/xfwm4-4.18.0/src/placement.c) and `netwm.c`, `focus.c`; [i3 4.23](https://raw.githubusercontent.com/i3/i3/4.23/src/manage.c) and `handlers.c`; [bspwm 0.9.10](https://raw.githubusercontent.com/baskerville/bspwm/0.9.10/src/rule.c) and `events.c`; [awesome 4.3](https://raw.githubusercontent.com/awesomeWM/awesome/v4.3/awesomerc.lua) and `ewmh.c`; [openbox](https://raw.githubusercontent.com/Mikachu/openbox/master/openbox/event.c).
- Programs: Flameshot `src/tools/pin/pinwidget.cpp`; ksnip 1.10.1 `PinWindow.cpp` (Ubuntu source); [Deepin](https://raw.githubusercontent.com/linuxdeepin/deepin-screen-recorder/master/src/pin_screenshots/mainwindow.cpp); [dunst](https://raw.githubusercontent.com/dunst-project/dunst/master/src/x11/x.c); [nsxiv](https://raw.githubusercontent.com/nsxiv/nsxiv/master/window.c); [screenkey](https://raw.githubusercontent.com/wavexx/screenkey/master/Screenkey/screenkey.py); [Qt 6.6](https://raw.githubusercontent.com/qt/qtbase/6.6/src/plugins/platforms/xcb/qxcbwindow.cpp) and `qxcbconnection_xi2.cpp`; [X server](https://raw.githubusercontent.com/XQuartz/xorg-server/master/dix/getevents.c).
- Read through a page-summary tool: [EWMH 1.5](https://specifications.freedesktop.org/wm/1.5/ar01s04.html), [mutter's race fix](https://lists.gnome.org/archives/commits-list/2013-May/msg04055.html), [GTK bug 669208](https://bugzilla.gnome.org/show_bug.cgi?id=669208), [awesome 3859](https://www.github.com/awesomeWM/awesome/pull/3859), [Spectacle request](https://bugs.kde.org/show_bug.cgi?id=469378), [PixPin controls](https://pixpin.com/docs/pin/base-use). Snipaste's own notes were not read; PixPin is a similar tool.
- Experiments: `/tmp/p5/window/t/`. `rig.sh WM N script` (Xvfb), `xrig.sh` (Xorg, two monitors). `a` types, `b`, `b3`, `f` focus, `c`, `c2`, `z` drag and race, `d`, `g`, `h`, `k` edges and sizes, `e` opacity, `m` menu, `n` whole recipe, `o` override-redirect, `s` flash.
