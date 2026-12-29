# Flameshot `gui` overlay: behaviour specification

Source: commit 26f9fc30. File references are under `src/`. Short names:

| Short | File | Short | File |
|---|---|---|---|
| CW | widgets/capture/capturewidget.cpp | CTO | widgets/capture/capturetoolobjects.cpp |
| SW | widgets/capture/selectionwidget.cpp | CTB | widgets/capture/capturetoolbutton.cpp |
| BH | widgets/capture/buttonhandler.cpp | MM | widgets/capture/multimonitorcapturesession.cpp |
| CF | utils/confighandler.cpp | RH | utils/resizehandles.cpp |
| TT, TW | tools/text/texttool.cpp, textwidget.cpp | SP, UP | widgets/panel/sidepanelwidget.cpp, utilitypanel.cpp |

**[T]** = tested in the running stock build (Xvfb 1280x800 with openbox, or real Xorg with 1920x1080 + 1600x1200; scripts and pictures in `/tmp/p0/rev3/behaviour/`). No mark = read from source only. **[S4]** = measured by the earlier s4-tools report.
**Priority:** **M** must have for a first usable version, **L** later, **D** drop. The reason follows the letter.
"**Fix**" = stock is wrong; build the stated behaviour instead. All fixes are collected in section 10.
Units are logical pixels unless "device" is written. `W`, `H` = size of the overlay (one monitor).
`B` = button size = floor(2.2 x UI font line height) (utils/globalvalues.cpp:14). Here B = 33 [T]. Other sizes derive from it.

## 1 State machine
Three independent things decide the state: is a selection visible, is a tool button active, is an object selected. An active tool and a selected object exclude each other (CW:1587, 2077).

| State | Meaning |
|---|---|
| NONE | No selection, no tool, no object |
| SELECTING | Left button down, new rectangle being pulled |
| SELECTED | Selection visible, toolbar visible, no tool, no object |
| MOVING | Selection dragged by its inside |
| RESIZING(h) | Selection dragged by handle h: TL TR BL BR L T R B |
| TOOL | A drawing tool button is active, mouse up |
| DRAWING | Left button down with a tool |
| OBJ | An existing object is selected (no tool active) |
| OBJ-MOVE, OBJ-RESIZE(h) | Selected object being dragged, or one of its handles |
| TEXT | Text editor open |
| PICKER | Colour wheel visible |
| CLOSING | Overlay closes; export runs afterwards (CW:311) |

### 1a Mouse
| State | Event | Guard | Next | Effect | Source | Priority |
|---|---|---|---|---|---|---|
| any | left press | several monitors | same | This monitor is locked in, the other overlays close | CW:985, MM:136 | M: multi-monitor needs it |
| NONE, SELECTED | left press | outside selection and its handles | armed | Nothing visible yet; press point P is remembered | SW:172 | M: core |
| armed | first motion | any distance, **no threshold** | SELECTING | 1x1 rectangle at P appears; toolbar hides, help hides | SW:212-216, CW:1513 | M: core |
| SELECTING | motion | | same | Corner follows the mouse, may cross P in either axis | SW:231, 378 | M: core |
| SELECTING | left release | | SELECTED | Toolbar is placed and shown. With `-s`: CLOSING | SW:185, CW:1523 | M: core |
| SELECTED | click without motion, outside | no object hit | NONE | Selection disappears [T] | SW:188 | M: the way to start over |
| SELECTED | click without motion, inside | no object hit | SELECTED | Nothing [T] | SW:188 | M: core |
| SELECTED | left press + motion on a handle area | | RESIZING(h) | See 2b | SW:231-359 | M: core |
| SELECTED | left press + motion inside | no object hit | MOVING | Moves by the mouse delta, **not clamped** [T] | SW:360 | M: core |
| RESIZING, MOVING | left release | | SELECTED | Toolbar placed again | SW:194 | M: core |
| no tool | left press | within 8 px of a handle of the selected object | OBJ-RESIZE | Checked before everything else, also outside the selection | CW:1000-1012, 1931 | M: editing |
| no tool | left press | an object is hit (6b) | OBJ | Object selected; the same press can go on to drag it | CW:1042, 957 | M: editing |
| OBJ | left press | inside bounding box of the selected object | OBJ | Stays selected, even if another object lies on top there | CW:967 | M: editing |
| OBJ | left press inside selection | nothing hit | SELECTED | Object deselected | CW:969-972 | M: editing |
| OBJ | click on a selection handle or outside | nothing hit | SELECTED or NONE | Object deselected; a release outside also hides the selection | CW:1014, SW:188 | M: editing |
| OBJ | motion, left down | moved more than 3 (\|dx\|+\|dy\|) **from the first motion event**, not from the press | OBJ-MOVE | Object follows; no clamping | CW:1110-1140, 48 | M: editing |
| OBJ-RESIZE | motion | no threshold [T] | same | See 6c | CW:1099-1105 | M: editing |
| OBJ-MOVE, OBJ-RESIZE | left release | something moved | OBJ | One undo entry | CW:1180-1201 | M: editing |
| TOOL | left press | anywhere, also outside the selection or with none [T] | DRAWING | New object starts; selection cannot be moved while a tool is active | CW:920, 1983 | M: core |
| DRAWING | motion | | same | Second point follows; pencil appends the point. Ctrl: snaps (5c) | CW:1141-1150 | M: core |
| DRAWING | motion over the toolbar | toolbar is inside the selection | same | Toolbar hides while the pointer is over it | CW:1153-1161 | M: else it hides the work |
| DRAWING | left release | valid (both points differ; pencil 2+ points; counter always) | TOOL | Object added, one undo entry, tool stays active | CW:1188-1192 | M: core |
| DRAWING | left release | not valid | TOOL | Dropped silently | CW:1193 | M: core |
| DRAWING | motion with another button also down | | same | Motion ignored | CW:1092 | M: simple rule |
| any but text edit of an old object | right press | picker closed | PICKER | First tries to select the object under the mouse (only when no tool is active), then shows the wheel centred on the mouse | CW:1017-1022, 900 | M: only quick colour change |
| PICKER | motion | over a swatch | same | That swatch becomes the choice. Leaving it does **not** clear the choice | colorpicker.cpp:30 | M: core |
| PICKER | left click anywhere | | previous | Takes the **last hovered** swatch even if the click is elsewhere. Initial choice = swatch equal to the current colour, else number 1 | CW:1168-1179 | M: core |
| PICKER | same, on the rainbow swatch (number 0) | | previous | Colour unchanged, side panel opens [T] | CW:1176 | L: needs the panel |
| SELECTED | right **or middle** click outside the selection | | NONE | Selection vanishes, because release ignores which button it is [T]. **Fix** | SW:185-190 | D: bug |
| any | middle button | | same | No function of its own | CW:1017-1045 | D: nothing there |
| SELECTED | left double click inside | `copyOnDoubleClick`, no object | CLOSING | Copy [T]. Off by default | CW:1066 | L: off by default |
| OBJ (text) | left double click | selected object is text | TEXT | Edit again (section 7) | CW:1050 | M: fixing a typo |
| TOOL | second press of a double click | | same | **Swallowed**: Qt sends a double-click event, so no object starts [T]. **Fix** | CW:1047 | D: bug |
| any | wheel, one notch (\|delta\| at least 60) | | same | Tool size +1 or -1, never more per event. Bubble shows the size | CW:1281-1316 | M: main size control |
| any | wheel, small steps (touchpad) | last accepted more than 200 ms ago | same | Tool size +1 or -1 | CW:1303 | M: touchpads |
| TOOL (counter) | Ctrl + wheel | selection visible | same | Changes the **next** number, 1..999 | tools/circlecount/circlecounttool.cpp:241 | L: rare |

### 1b Keys (defaults from CF:159-216; all can be changed in `[Shortcuts]`)
| Key | Effect | Notes | Source | Priority |
|---|---|---|---|---|
| Esc | First match wins: 1 tool active: deactivate it. 2 object selected: deselect. 3 side panel open: hide it. 4 text editor: remove. 5 colour wheel: hide. 6 close (cancel) | Not configurable. Selection stays on 1 to 5. One Esc never clears the selection, it closes | CW:666-694, 1900 | M: core |
| Enter, Return, keypad Enter | Accept | **Only if there is an output option** such as `-r -c -p`. In plain `gui` it does nothing [T] | CW:443-458, 1265 | M: core |
| Ctrl+C / Ctrl+S | Copy / save, then close | **Missing** when an output option other than `-g` alone is set, because those buttons are removed | CW:447-457 | M: core |
| Ctrl+Q | Close, cancelled, never asks | | exittool.cpp:42 | M: core |
| Ctrl+Backspace | Deactivate tool, deselect object, hide the selection. Objects stay | | CW:2224 | M: start over |
| Ctrl+A | Selection = whole monitor; settles at once (with `-s`: accepts) [T] | | CW:1788 | M: core |
| Arrows | Move selection by 1 px | **No larger step exists.** Also works with a tool active or an object selected; never moves the object [T] | SW:430-448 | M: exact placement |
| Shift + arrows | Move the right edge (Left, Right) or bottom edge (Up, Down) by 1 | Top left stays fixed [T] | SW:450-468 | M: exact size |
| Ctrl+Shift + arrows | Right, Up: grow 1 px on **both** sides (+2). Left, Down: shrink both (-2) | Up grows, Down shrinks [T] | SW:470-488 | L: rare |
| Letters | Toggle a tool (4a). Same key again: off | Also without a selection | CW:479-487, 1589 | M: core |
| Digits 0-9 | Type a tool size; `1` `2` = 12 | Digits add up until the bubble hides (600 ms after the last change) or the value leaves 1..50 | CW:1243-1258, 267 | L: wheel is enough |
| Space | Side panel on or off | | CW:2165 | L: with the panel |
| G | Colour grabber | | CW:559 | L: with the panel |
| Ctrl+Z, Ctrl+Shift+Z | Undo, redo | No Ctrl+Y | CF:169, 183 | M: core |
| Delete | Delete the selected object | Then nothing or the next layer is selected (6e) | CW:1903 | M: editing |
| Ctrl+Return | Commit the text being edited | | CW:1892 | M: text |

Rules for keyboard changes of the selection (SW:556-572): the result is cut to the monitor, then width and height are raised to at least 1; the toolbar hides and returns 400 ms after the last key. Moving against an edge therefore **shrinks** the selection: 200 wide at x=0, two times Left gives 198 [T]. **Fix:** stop at the edge.

Overlay shortcuts are plain letters, so they must not fire while the text editor, the hex colour field or a number field has the keyboard.

Quit question (`showQuitPrompt`, default off) appears only for Esc step 6 (CW:685). D: off by default.

## 2 Selection geometry
### 2a Numbers
| Item | Value | Source | Priority |
|---|---|---|---|
| Stored form | Integer logical pixels, first and last pixel **both included**; width = last - first + 1 | SW:372-378 | M: core |
| Visible handle | Circle, diameter floor(floor(0.6 B)/2) = 9, centred on each corner and each side middle, filled `uiColor` | SW:36-46, 503 | M: core |
| Hit area, corners | Square, side floor(0.6 B) = 19, so 9 px either way, inside and outside | SW:43-45, 493 | M: core |
| Hit area, sides | The **whole side** between the corner squares, same 9 px either way, not only the visible dot | SW:498-501 | M: feels wrong otherwise |
| Test order | TL, TR, BL, BR, L, T, R, B, inside | SW:60-77 | M: small selections |
| Outline | 1 px, `uiColor`, drawn **on** the outermost selected pixels. Not exported | SW:390 | M: core |
| Outside | Black at alpha `contrastOpacity` (190), whole monitor when nothing is selected | CW:2281 | M: core |
| Smallest size | 1x1. No minimum to accept | SW:560 | M: core |
| Clamp, mouse | None in code. A drag can put edges off screen; the export and `-g` use the part on the monitor, the label shows the unclamped numbers, e.g. `200x150+-40+200` [T] | CW:1514, 792 | M: **Fix** clamp while moving, keep the size |
| Pointer shape | Diagonal, horizontal, vertical arrows over handles; arrow inside (open hand with the Move tool); closed hand while moving; cross elsewhere and with tools | SW:513, CW:1935 | M: shows what a press does |

**Off by one in stock [T].** Dragging from (100,100) to (300,250) gives 101..300 x 101..250 = 200x150. Dragging back from (300,250) to (100,100) gives 100..300 x 100..250 = 201x151. The cause is `QRect::normalized()` in SW:378. From corner (0,0) the first row and column can never be reached by dragging: 1279x799+1+1. **Fix:** selection = min..max of both points, inclusive, in every direction. M: users will hit this at the screen corner.

### 2b Modifiers while dragging (read at every motion, may change mid-drag)
| Modifier | Rule | Source | Priority |
|---|---|---|---|
| none | The dragged edge or corner goes to the mouse position itself, also if the press was 9 px beside it | SW:252-320 | M: core |
| crossing the opposite side | Rectangle flips and the drag goes on with the mirrored handle | SW:379, 92 | M: core |
| Shift | Opposite side moves by the same amount the other way. New selection: grows around the press point; (300,300) to (350,340) gives 101x81+250+260 [T] | SW:370-376 | L: rare |
| Ctrl | Keeps width/height as it was **at the press**. Corners: the side that is relatively longer rules. L or R side: bottom edge follows. T or B side: right edge follows | SW:232-357 | L: rare |
| Ctrl, new selection | Ratio is 1 (square) the first time, later the ratio of the **previous** selection. **Fix:** always square | SW:180-182 | L: rare |
| Shift + Ctrl | Both; ratio first, then mirrored | SW:369 | L: rare |

Ctrl examples from 200x150: BR by (100,11) gives 300x225; R by 100 gives 300x225; T by -100 gives 333x250 with the left side fixed [T].

### 2c Export crop
| Rule | Source | Priority |
|---|---|---|
| `d` = device pixels / logical pixels of the picture, may be a fraction | utils/screengrabber.cpp:801 | M |
| left = round(x*d), top = round(y*d), right = round((x+w)*d), bottom = round((y+h)*d); crop = left..right, top..bottom, end excluded. x, w after cutting to the monitor | utils/dprscaling.cpp:27, CW:1516 | M: no lost pixel, neighbours fit |
| round = half away from zero | same | M |
| Scale 1: 200x150+300+200 gives exactly pixels 300..499, 200..349 [T] | | M |
| Scale 1.5: drag (101,103)-(304,257) device gives 204x153 at (102,105); full screen gives 1280x800 [T] | | M |
| Nothing selected and copy, save or accept: the whole monitor [T] | tools/capturecontext.cpp:9 | M: quick full screenshot |
| Selection dismissed, then copy: stock exports the **old** rectangle although nothing is shown [T]. **Fix:** whole monitor | CW:1516, 2237 | M: silent wrong result |

A port that keeps the selection in device pixels avoids all rounding (choice; then handles and thresholds must be scaled by d).

### 2d Size label (`showSelectionGeometry`)
| Item | Rule | Source | Priority |
|---|---|---|---|
| Text | `WxH+X+Y` in device pixels: floor of each value x d. **Fix:** use the numbers of 2c | CW:797-802 | M: exact size is why people use it |
| Place | 0 off, 1 top left, 2 bottom left, 3 top right, **4 bottom right (default)**, 5 centre; inside the selection | CW:813-835, config/generalconf.h | M: only the default place |
| Look | Text box + 10 wide + 12 high, `uiColor` at alpha 200, text white or black by the contrast rule (4d) | CW:808, 837 | M |
| Time | Hides 3000 ms after the last change; 0 = stays | CW:566 | M |

### 2e Command line options of `gui`
| Option | Behaviour | Source | Priority |
|---|---|---|---|
| `--region WxH+X+Y` | Start with this selection. **Device pixels, relative to the monitor**, not the desktop. Separators `x , .` or space also accepted; negative size is flipped | utils/valuehandler.cpp:523, CW:1542 | M: scripts |
| | The help text promises `all` and `screenN`; stock **rejects** them [T] | main.cpp:387 | D: never worked |
| | Not cut to the monitor until changed: `-g` prints `5000x5000+100+100`; a region fully off screen exports the whole monitor [T]. **Fix:** cut it; empty result = error | CW:1552 | M: wrong output |
| `--last-region` | Same with the saved rectangle (device pixels, `~/.cache/flameshot/flameshot/region.txt`, Qt binary form) | config/cacheutils.cpp:22 | L |
| | Written after every accepted capture (CW:325-331). At scale 1.5 it drifts by 1 to 2 px per use [T]. **Fix:** save the export rectangle | | L |
| `-s`, `--accept-on-select` | Accept at the first settled selection (release, Ctrl+A, 400 ms after an arrow key). A click without a drag does not count [T]. With no output option: opens the save dialog | main.cpp:536, CW:1526 | M: fast path |
| `-s` with `--region` or `--last-region` | Accepts at once, no interaction [T] | CW:1553 | M: scripts |
| `-c` | Copy, sent to the resident program over D-Bus; the answer is not checked | flameshotdaemon.cpp:159 | M: core |
| `-p PATH` | Save there. Existing name gets `_1`, `_2`; a folder gets `YYYY-MM-DD_HH-MM`; no extension means png [T] | filenamehandler.cpp:76-133 | M: core |
| `-r` | PNG on stdout | flameshot.cpp:521 | M: core |
| `-g` | Prints `WxH+X+Y` + newline. Ignored with `-r`. Alone it is not an output: Enter is missing, Ctrl+C or Ctrl+S copies or saves and also prints | flameshot.cpp:515, CW:443 | M: scripts |
| `--pin` | Pin | flameshot.cpp:543 | L: needs pins |
| `-d MS` | Waits, then takes the picture; 0 allowed [T] | flameshot.cpp:496 | M: menus |
| Order of outputs | geometry, raw, save, copy, pin | flameshot.cpp:515-549 | M |

| Exit code | When | Source |
|---|---|---|
| 0 | Accepted, copied, saved [T] | main.cpp:80 |
| 0 | **Also** a wrong option or value (message on stderr) [T], and a failed save [T]. **Fix:** 1 | main.cpp:471, 698; screenshotsaver.cpp:126 |
| 1 | Another `gui` is already open, silently [T] | main.cpp:489-493 |
| 2 | Cancelled by Esc, Ctrl+Q or the exit button; stderr `flameshot: info: Screenshot aborted.`, stdout empty [T] | main.cpp:84-92 |
| 143, 130 | SIGTERM [T], SIGINT | core/signaldaemon.cpp:49 |

Priority for exit codes: M, scripts depend on 0 and 2.

## 3 Several monitors on X11
| Rule | Source | Priority |
|---|---|---|
| One overlay window per monitor; the desktop is grabbed **once** before any window appears | MM:33-76 | M: core |
| One monitor is "armed": the one under the pointer, checked every 50 ms. Only it has shading, side button, help; the others show the untouched picture [T] | MM:89-97, CW:371 | M: shows where you work |
| Pointer between monitors: the last one stays armed. A shared border belongs to the monitor on whose pixels the pointer is | utils/monitorfocus.cpp:7-19, 50-70 | M |
| The first mouse press on any monitor locks it; the other overlays close, the real desktop is visible there [T] | MM:136-155 | M: core |
| Keyboard does not lock. Keys go to the armed monitor whichever window has focus [T: Ctrl+A on monitor 2]. A selection made by keys is left behind (hidden) when the pointer moves to another monitor | MM:120, 157 | M |
| Esc before locking closes all; one cancel, exit code 2 [T] | MM:205-218 | M |
| A selection cannot span monitors. Dragging over the border continues but only the part on the first monitor counts: 1800..2100 gives 119 wide [T] | CW:1514 | M: known limit |
| `--region` applies to each monitor separately. With `-s` **monitor 0 always wins**, wherever the pointer is [T]. **Fix:** monitor under the pointer | MM:50-55, CW:1553 | M |
| `-g`, and pin position, on a monitor not at (0,0): width and height are wrong, e.g. `-1720x150+2101+101` for 200x150 [T]. Pixels are right. **Fix:** WxH unchanged, X and Y in desktop device pixels | CW:333 | M: broken output |
| `monitorSelectionMode=0`: a picker with previews 400x250 first; arrows, Tab, 1-9, Enter, Space, Esc | screengrabber.cpp:308-331, 477-676 | D: default 1 is better |

## 4 Toolbar
### 4a Buttons, in default order
Order comes from the fixed list CTB:174-192, not from the config (CW:463). The config only decides which are visible; **hidden buttons keep their shortcuts** (CW:461).

| # | Button (id) | Default | Shortcut | Kind | Action | Priority |
|---|---|---|---|---|---|---|
| 1 | Pencil (0) | on | P | tool | Freehand | M |
| 2 | Line (1) | on | D | tool | Line | M |
| 3 | Arrow (2) | on | A | tool | Arrow; head at the **press** point unless `reverseArrow` | M |
| 4 | Selection (3) | on | S | tool | Box outline | M |
| 5 | Rectangle (4) | on | R | tool | Filled box | M |
| 6 | Circle (5) | on | C | tool | Ellipse outline | M |
| 7 | Marker (6) | on | M | tool | Highlighter line | M |
| 8 | Text (18) | on | T | tool | Text | M |
| 9 | Circle counter (19) | on | none | tool | Numbered bubble, drag for a pointer | M |
| 10 | Pixelate (15) | on | B | tool | Hide content | M |
| 11 | Invert (22) | on | I | tool | Invert colours | M |
| 12 | Move (8) | on | Ctrl+M | tool | Selection can be moved and resized; objects cannot be hit | L: same as no tool |
| 13 | Undo (9) | on | Ctrl+Z | action | | M |
| 14 | Redo (16) | on | Ctrl+Shift+Z | action | | M |
| 15 | Copy (10) | on* | Ctrl+C | action | Copy and close | M |
| 16 | Save (11) | on* | Ctrl+S | action | Close, then save dialog | M |
| 17 | Exit (12) | on | Ctrl+Q | action | Cancel | M |
| 18 | Open with (14) | on* | Ctrl+O | action | Pick a program | D: large, rarely used |
| 19 | Pin (17) | on* | none | action | Pin and close | L: needs pins |
| 20, 21 | Size +, - (20, 21) | **off** | none | action | Size 1 up, down | L: off by default |
| 22 | Accept (23) | on** | Enter | action | Do the outputs asked for | M |

\* removed when an output option is given, except for `-g` alone. \** exists only then (CW:443-458). So plain `gui` shows 19 buttons, `gui -r` shows 16 [T]. Ids matter for the config key `buttons`. Priority reason for all M rows: the drawing code exists already, or the program is useless without them.

A press (not release) triggers a button; left = action, right on a tool = activate it and open the side panel, never deactivate (CTB:89, CW:518). Clicking the active tool again deactivates it. Any button first commits the text being edited (CW:1563).

### 4b Placement (BH:70-168)
`g` = floor(B/4) = 8 gap; `E` = B + g = 41 pitch. Placed when the selection settles; hidden while it changes.

1. `S` = selection cut to the monitor (BH:78).
2. A side is **blocked** if the points B + 2g = 49 px beyond **both** ends of that side are not both on the monitor (BH:249-283). Computed on `S` before step 3.
3. If `S` is narrower or lower than B, grow it to B, centred; if left (top) is blocked, grow only right (down) (BH:316).
4. If **all four** sides are blocked: go to 4c.
5. Per row: `r` = floor((S.w + g)/E). Per column: `c` = floor((S.h + g)/E). Extra = remaining - 2(r + c), at most 4, go to row ends: at most 2 per row, 1 if one of left/right is blocked, 0 if both; top gets its share first, then bottom (BH:93-109).
6. Fill in this order, skipping blocked sides, until no buttons remain:
   a. **Bottom**, left to right, r + extra buttons, top edge at S.bottom + g.
   b. **Right**, bottom to top, c buttons, left edge at S.right + g.
   c. **Top**, right to left, r + extra buttons, top edge at S.top - E.
   d. **Left**, top to bottom, c buttons, left edge at S.left - E.
   Rows and columns are centred on the side. A row with extra buttons shifts by E/2 away from a blocked left or right side (BH:347).
7. Buttons left: grow `S` by E on all sides, cut to the monitor, compute blocked sides again, go to 4 (BH:163-166, 285).

Centring for n buttons (BH:170): start offset = E*(n/2) - g/2 for even n, E*((n-1)/2) + B/2 for odd n; minus B when filling right to left or bottom to top. Priority M: this fills all space sensibly; any other layout is a visible change.

**4c Inside the selection** (BH:292): r = floor(S.w/E). If r is 0 the buttons stay where they were. Rows of r buttons, centred, first row with its top edge at S.bottom - E, further rows upward. Uses the original selection.

Checked results at 1280x800, B = 33 [T]: full screen: one centred row inside at the bottom. 200x150+101+101: 6 bottom, 3 right, 7 top, 3 left. 5x5: ring of 8, then a second ring. Selection in the bottom right corner: two rows above, two columns left.

### 4d Look
| Item | Rule | Source | Priority |
|---|---|---|---|
| Shape | Circle of diameter B; icon 0.6 B, white or black version | CTB:43-48, 75 | M |
| Colour | `uiColor` #740096; active tool `contrastUiColor` #270032 | CW:465, 1586 | M |
| **Contrast rule** | luma = 0.30 R + 0.59 G + 0.11 B (0..1). luma <= 0.5 is dark: white icon and text; else black | utils/colorutils.cpp:6 | M |
| Hover | Dark colour: each channel +30; light: -45; limited to 0..255 | colorutils.cpp:17 | M |
| Shadow | Black, blur 5, no offset | widgets/capture/capturebutton.cpp:35 | D: looks only |
| Appear | Grows from 0 to B in 80 ms | CTB:64 | D: looks only |
| Tooltip | Description + ` (shortcut)`; `Return` shown as `Enter` | CTB:50 | M: names the icons |

### 4e Colour wheel (widgets/colorpickerwidget.cpp)
| Item | Rule | Priority |
|---|---|---|
| Swatches | Circles, diameter floor(0.6 B) = 19, on a ring of radius 3n + B (n = 10: 63) (:121-146) | M |
| Order | Number 0 at the top, then counter-clockwise, 360/n degrees apart | M |
| Default list | rainbow (opens panel), dark red, red, yellow, green, dark green, cyan, blue, magenta, dark magenta (:150) | M |
| Choice | Ring 6 px larger in `uiColor`, alpha 155 (:48) | M |
| Hit area | Bounding square of the swatch (colorpicker.cpp:33) | M |
| Place | Centred on the mouse, not kept on screen. **Fix:** clamp to the monitor (CW:914) | M |
| Taken colour | Current colour + saved at once in `drawColor`; a selected object is recoloured, a text being typed too (CW:1725) | M |

### 4f Side panel (L as a whole: size and colour have quicker ways)
Opened by Space, by the "Tool Settings" tab at the middle of the left edge (can be dragged, `showSidePanelButton`), or a right click on a tool button. Width 1.5 x wheel width = 226, full height, left edge; slides in 300 ms (CW:1364-1410, UP:33). Position does not depend on the selection.

| From top to bottom | Range | Source | Priority |
|---|---|---|---|
| Options of the active tool: Text = font list, strike, underline, bold, italic, left, centre, right. Arrow = style Default or Curved. Others none | | textconfig.cpp:107, arrowtool.cpp:206 | L |
| Active tool size: number field and slider | 1..50 | SP:41-58 | L |
| Active colour bar; Grab Color button (also G); wheel; hex field | hex or colour name; invalid text is reset | SP:60-125 | L |
| Display grid + step | 5..50, step 5, default 10, not saved | SP:89-98 | L |
| Delete, up, down; layer list with `<Empty>` first | | UP:145-178 | L |
| Close | | UP:196 | L |

Colour grabber (widgets/panel/colorgrabwidget.cpp): hides the panel. Moving shows the colour live; left press opens a 165 px, 15x magnifier after 250 ms, release takes the colour; right click or Space toggles a 77 px, 11x magnifier; Enter takes; Esc restores the old colour. The sample comes from the **edited** picture. L.

## 5 Tool options
### 5a Sizes
| Tool | Config key | Default | Drawn as | Priority |
|---|---|---|---|---|
| Pencil, line, arrow, selection, circle, invert, **and "no tool"** | `drawThickness` | 3 | pen width = size | M |
| Rectangle (filled) | `drawRectangleSize` | 1 | corner radius = size; box grows by round(size/2 + 0.5) | M |
| Marker | `drawMarkerSize` | 5 | width = size + 14 | M |
| Text | `drawFontSize` | 8 | points = size + 8 (tools/text/texttool.cpp:9) | M |
| Counter | `drawCircleCounterSize` | 1 | radius = size + 15 | M |
| Pixelate | `drawPixelateSize` | 2 | cell about 2(size + 1) | M |

Source: CF:116-122, 371-407. Range 1..50 for all input (sidepanelwidget.h:19, CW:1221); the config checks only >= 1. **All sizes are written to the config at once at each change** and come back next run (CW:1695). The colour too. Grid, bold, italic, underline, strike and alignment are not kept; `fontFamily` and `arrowStyle` are.

### 5b How a size changes
| Input | Rule | Source | Priority |
|---|---|---|---|
| Wheel, digits, buttons, panel | Change the size of the active tool; with an object selected, that object; with neither, `drawThickness` | CW:1218, 1685 | M |
| Digits | `0` gives 1; `6` `0` gives 50; both start a new number [T] | CW:1250-1255 | L |
| Bubble | Circle of diameter 1.5 B, top left at (12,12) of the monitor, size as text, `uiColor` alpha 180, 600 ms; also hides when the mouse enters it | CW:1234, notifierbox.cpp:18 | M: the only feedback |
| Mouse preview (tool active, button up) | Dot of the size and colour at the pointer (pencil size + 2; marker its real width and 0.35 opacity; counter bubble with the next number at 0.35; none for text, pixelate, invert); hidden over buttons and panel | CW:877; tools/*/ | M: shows size and colour |
| Selecting an object | The displayed size becomes the object's size and stock **saves it as `drawThickness`**: selecting a marker of size 5 turns the pencil size from 5 into 19 [T]. **Fix:** never save on select | CW:970-975, 1695 | M: corrupts settings |

### 5c Ctrl while drawing (tools/abstracttwopointtool.cpp:136)
| Tool | Effect | Priority |
|---|---|---|
| Line, arrow, marker | Nearest of 8 directions (45 degrees); horizontal or vertical keeps that coordinate, diagonal uses the mean of \|dx\| and \|dy\| | M: straight lines |
| Selection, rectangle, circle | Square, side = mean of \|dx\| and \|dy\| | M |
| Pencil, pixelate, invert, counter, text | None | M |

Ctrl switches off grid snapping (CW:1143) and in stock works only while a selection is visible (CW:1260). **Fix:** always. Shift does nothing while drawing.

## 6 Objects
### 6a Identity
Objects form a list, oldest first, drawn in that order; marker, pixelate and invert act on what lies below (CW:2056). Everything is redrawn from the untouched picture. M: the port's core does this.

### 6b Hit test (CTO:64-140), only with no tool button active
| Step | Rule | Priority |
|---|---|---|
| 1 | From top object to bottom: is any drawn pixel of the object within a **square** of 3 px around the click (7x7)? Text: 8 px | M |
| 2 | Nothing found: again with 5 px; text is skipped | M |
| 3 | What counts is the drawn shape: the inside of an outline box or circle is **not** a hit; for filled boxes, pixelate and invert the whole box is | M: behaves as people expect |
| Guard | On the selection's own handle areas no object can be hit (CW:964) | M: handles stay reachable |

The picture is not needed for this; a distance test against the outline (half width + 3, then + 5) gives nearly the same answer. Stock wrongly hits the top object within 3 px of the monitor edge [S4].

### 6c Handles of a selected object
| Object | Handles | Priority |
|---|---|---|
| Selection, rectangle, circle, pixelate, invert, pencil | 8: corners and side middles of the box of its **points** (not of the thick outline) | M |
| Line, arrow, marker | 2: both ends | M |
| Counter | 1: tip of the pointer, only if there is one; plus frame | M |
| Text | None, only a frame (3 px black, 1 px white dotted). Size by wheel | M |

- Look: circle radius 5, fill #1E6FE8, white edge 1.5 (tools/capturetool.h:202).
- Hit: distance <= 8; corners before sides; of two ends the nearer, the end point if equal (RH:101, 135; CW:1931).
- Drag: the edge goes to the mouse position; crossing flips; opposite edges never meet, they stay 1 px apart (RH:29-58, 123). Pencil points are scaled (RH:172). Ctrl has no effect, grid does (CW:1102).

### 6d Move, delete, restyle
| Action | Rule | Source | Priority |
|---|---|---|---|
| Move | Mouse drag only, no keys, no clamping | CW:1110 | M |
| Move + grid | Not snapped | CW:1138 | L |
| Delete | Delete key or panel. Counter: later numbers go down by one, next number too | CW:1797-1826 | M |
| Colour | Right click on the object, then pick | CW:900 | M |
| Size | Wheel or digits while selected | CW:1708 | M |
| Duplicate, multi-select | Do not exist | | D |

### 6e Layers and undo
| Rule | Source | Priority |
|---|---|---|
| Panel: up = one step **earlier** in the drawing order (further back), down = later (in front) | CW:1768-1785 | L |
| After Delete the panel keeps the row number, so the next object may become selected, else the last | UP:259-272 | M: **Fix** select nothing, simpler |
| One undo entry per: new object, move, handle drag, delete, recolour, reorder, finished text edit, and per **run** of size changes (closed when the object is deselected) | CW:950, 1172, 1713, 1759 | M |
| Undo and redo keep the selected row if it still exists: undo of a move leaves the object selected [T]; undo of a delete does not select it [T] | UP:202-216 | M |
| Selection rectangle, tool, colour and size settings are not part of undo | CW:952 | M |
| `undoLimit` 0..999, default 100 (0 = no limit) | CW:87 | M: port has its own store |
| After undo or redo next counter = largest number in use + 1 | CW:2130 | M |
| Stock defects: undo of a size change does nothing [S4]; redo of a recolour [T] and of a reorder [S4] does nothing. **Fix:** all undoable and redoable | CW:1712, 1172, 1770 | M |

## 7 Text tool
| Step | Rule | Source | Priority |
|---|---|---|---|
| Start | Press with the Text tool opens an editor with its top left corner at the mouse; dragging moves it; release fixes the place | CW:1629, TT:246-261 | M |
| Editor | Transparent, shows real font, size and colour; at least 6 x 2.5 lines of the UI font; grows with the text, never wraps | TW:52-105 | M |
| Newline | Enter. No Enter-to-finish [T] | TW:41 | M |
| Commit | Esc [T]; Ctrl+Return [T]; a press anywhere outside the editor; any tool button. Tool stays active after the first three | TW:43, CW:1035, 924, 1563 | M |
| | The press that commits does **not** open a new editor; the next one does | CW:924 | M |
| Cancel | There is none: Esc keeps the text. Empty text adds nothing [T] | CW:613 | M |
| Keys in the editor | Letters, digits, Space, arrows, Ctrl+Backspace, Ctrl+Z and Ctrl+C act on the text, not on the overlay [T] | TW:21-39 | M: else typing changes tools |
| Ctrl+S, Ctrl+Q in the editor | Expected to stay global (the editor does not use them); **not tested** | Qt shortcut rules | M |
| Wheel | Over the overlay: changes font size live | CW:1704 | M |
| Edit again | Tool off, click the text (selects), double click: editor opens with all text marked [T]; the drawn text is hidden meanwhile | CW:1047-1065, TT:109 | M |
| Finish edit | As above; one undo entry if the text differs, ignoring case; deselects the object [T] | TT:360 | M: **Fix** compare exactly |
| Edited to empty | Object stays, invisible, still in the list. **Fix:** delete it | CW:699 | M |
| Placement of final text | Top left of the glyph box = editor position; no visible jump on commit [T] | TT:215-221 | M |
| Colour wheel | Right click outside the editor while typing new text; blocked while editing old text | CW:1018 | L |
| Style | Family, bold, italic, underline, strike, alignment only in the side panel | TT:134 | L |
| Input methods, clipboard paste | Come free with Qt; the port must decide on both | | L |

## 8 Other things on screen
| Item | Behaviour | Source | Priority |
|---|---|---|---|
| Help box | Before the first selection, centred on the monitor, `showHelp` on by default; goes at the first selection change and comes back when the selection is dismissed. Lines: Mouse, Accept or Save + Copy keys, Mouse Wheel, Right Click, side panel key, Esc. Rounded 5 px, `uiColor`, edge and text by the contrast rule | CW:576, overlaymessage.cpp | M: first-time users; the text must match the port |
| Magnifier | Default **off**. 17x17 px at 10x = 170 px, circle or square, 16 px right and below the pointer, flips near the right and bottom edge; cross in `uiColor` alpha 130; hidden while a tool is active. Wrong pixels above scale 1 (constant 1 in magnifierwidget.h:24) | magnifierwidget.cpp:49-179 | L: off by default |
| Grid | Dots every step px, only inside the selection, `uiColor` alpha 100, aligned to the desktop origin, not exported; drawing snaps to the nearest step (403 to 400, 507 to 510) [T]. Selection never snaps | CW:851, 2107 | L: rare |
| Crosshair guides | **Do not exist.** Only the pointer is a cross | CW:1957 | D: not in stock |
| Lost focus text | Bottom right, white, no box: "Flameshot has lost focus. Keyboard shortcuts won't work until you click somewhere." Hidden while the pointer is on it. With two monitors stock also shows it on the unarmed one [T] | CW:886, 2265 | D: the port grabs the keyboard |
| Config error text | Same place | CW:891 | L |
| Update box | Top centre | CW:1478 | D: no update check |
| Desktop notifications | After closing: "Capture saved as PATH", "Capture saved to clipboard.", "Screenshot aborted." (`showAbortNotification`) | screenshotsaver.cpp:123, 262, main.cpp:84 | L: not part of the overlay |

## 9 Config keys the overlay reads (`flameshot.ini`, `[General]`, CF:72-157)
| Key | Type, range | Default | Priority |
|---|---|---|---|
| uiColor, contrastUiColor | colour | #740096, #270032 | M |
| contrastOpacity | 0..255 | 190 | M |
| drawColor | colour | red | M |
| drawThickness, drawFontSize, drawCircleCounterSize, drawPixelateSize, drawRectangleSize, drawMarkerSize | int >= 1 | 3, 8, 1, 2, 1, 5 | M |
| buttons | list of ids, Qt binary form | all except 20, 21 | L: awkward format |
| showHelp | bool | true | M |
| showSelectionGeometry | 0..5: 0 off, 1 top left, 2 bottom left, 3 top right, 4 bottom right, 5 centre | 4 | M: 0 and 4 |
| showSelectionGeometryHideTime | ms >= 0, 0 = never | 3000 | M |
| undoLimit | 0..999 | 100 | L: own store |
| userColors | 3..17 colours, one may be `picker` | 10 colours of 4e | L |
| predefinedColorPaletteLarge | bool; 17 colours instead of 10 | false | D |
| copyOnDoubleClick, saveLastRegion | bool | false | L |
| fontFamily | string, empty = system font | empty | M |
| reverseArrow, arrowStyle | bool, 0..1 | false, 0 | L |
| drawCircleCounterOutline | bool | true | M |
| insecurePixelate | bool | false | D: leaks hidden content |
| showMagnifier, squareMagnifier | bool | false | L |
| showSidePanelButton | bool | true | L |
| showQuitPrompt | bool | false | D |
| monitorSelectionMode | 0..1 | 1 | D: always 1 |
| allowMultipleGuiInstances | bool | false | D: one at a time |
| savePath, savePathFixed, saveAsFileExtension, jpegQuality, saveAfterCopy, copyPathAfterSave, useJpgForClipboard | output side, see s5 | | L |
| `[Shortcuts]` TYPE_* | key text | section 1b, 4a | L: fixed keys first |

One bad value makes stock use defaults for **every** key (CF:537-554). M: fall back only for the bad key.

## 10 Stock bugs, do not copy
| # | Bug | Evidence | Build instead |
|---|---|---|---|
| 1 | Accept exports the handles of a selected object. Copy, save and pin clear them first | [T] accepttool.cpp:49, copytool.cpp:44 | Never draw handles into the picture |
| 2 | A click on the canvas builds and keeps one full picture per object | [S4] CTO:109 | Geometric test (6b) |
| 3 | Dragging down or right loses the first row or column; the corner (0,0) cannot be reached | [T] SW:378 | Inclusive min..max |
| 4 | `-g` prints wrong width and height on the second monitor | [T] CW:333 | Move, do not resize |
| 5 | With an object selected, a press outside the selection and a drag starts the new selection at an **old** press point: drag from (1000,650) gave 401,341 as corner | [T] SW:159-215 | Always use this press |
| 6 | Dismissed selection is still exported | [T] CW:1516 | 2c |
| 7 | Selecting an object overwrites the saved pencil size | [T] CW:973 | 5b |
| 8 | Second of two quick clicks draws nothing: 4 counter clicks gave 3 bubbles | [T] CW:1047 | Every press counts |
| 9 | Right or middle click outside hides the selection | [T] SW:188 | Left only |
| 10 | Arrow key at the monitor edge shrinks the selection | [T] SW:559 | Stop |
| 11 | Undo of size, redo of colour and of order do nothing | [T], [S4] | 6e |
| 12 | `--region -s` always uses monitor 0; region off screen exports everything | [T] | 2e, 3 |
| 13 | Wrong options and failed saves exit with 0 | [T] | Exit 1 |
| 14 | Saved region drifts at fractional scale | [T] CW:325 | Save the export rectangle |
| 15 | `-p FOLDER` with a dot in the folder name takes the rest of the name as file type; saving fails | [T] filenamehandler.cpp:76 | Suffix only from file names |
| 16 | After one arrow key a 400 ms timer runs for the life of the process | s3 report, SW:558 | One-shot timer |
| 17 | Save dialog opens after the overlay is gone; cancelling it loses the edits, exit code 0 (source only) | CW:311-335, screenshotsaver.cpp:386 | Keep the session until the file is written |

## 11 Not tested
Real scale factors from a desktop (only `QT_SCALE_FACTOR`), monitors with different scales, window managers other than openbox, touchpads, Wayland, a running resident program with `-c`, side panel reordering, colour grabber, Ctrl+wheel.
