# Critique of the four reviews

Checked against source, prototypes and new probes in `/tmp/p0/critic`. Timings are C on one shared Xeon unless marked Blood.

## Findings

| # | Review: claim | Verdict | Evidence | Required change | Severity |
|---|---|---|---|---|---|
| 1 | x11: clipboard PNG goes in an unlinked disk file | Wrong under the disk rule | undo-tiles says unlinking does not erase blocks; this PNG is plaintext | Use the encrypted page format | Must fix |
| 2 | undo: after a read error, "export the last finished picture" | Wrong | Repaint overwrites the drawn frame; nothing holds the old one | Block export while a tile is unfinished. Never offer the frozen picture instead: it shows redacted content | Must fix |
| 3 | undo: a text payload is style plus UTF-8 | Contradicts drawing | Replay would need the font libraries | Store UTF-8, outlines and line metrics | Must fix |
| 4 | drawing: glyph outlines need a new C function | Wrong | A Blood probe got them through `hb_font_draw_glyph` and a Blood callback: 11 lines for "A", same as C | Call HarfBuzz from Blood; no own C. Outlines are unhinted | Must fix |
| 5 | drawing: pixelate output never depends on the interior | Wrong if stock is copied | At a screen edge stock reads the box's own first row (`pixelatetool.cpp:121-137`) | Skip that side; if none is left, use grey | Must fix (security) |
| 6 | All: nobody converts captured pixels | Missing step | X11 gives BGRX; `pkg/ui` wants straight-alpha RGBA. The fourth byte held arbitrary values here | Convert once in place, alpha 255 | Must fix |
| 7 | undo: two frames per monitor | Incomplete | `pkg/ui` adds a third copy as textures, plus window buffers, and a new texture per update (`wgpu_linux.c:996`). On integrated GPUs that is system RAM | Say "two CPU frames"; report GPU memory separately | Must fix (wording) |
| 8 | undo: checkpoints make undo fast | Partly | Without any, 100,000 objects of 200x50: 2 ms for a 256x128 change, 26 ms for 1024x576, 599 ms full screen | Leave out of version 1 | High |
| 9 | undo: 45,000 edits matched; growth took at most 7 passes | Confirmed, but synthetic | Rerun: 0 mismatches. A chain of 59 pixelates took 31 passes | Bound by tile count; test chains | Medium |
| 10 | undo: points are u16 in 1/8 px | Wrong range | Ends at 8,191.9 px; png allows 16,384. No negative positions | i16 in 1/2 px | High |
| 11 | undo: strokes only ever translate | Wrong | Stock also stretches strokes by handles (`abstractpathtool.cpp:179`) | Store a target box in the unused end-point fields | High |
| 12 | drawing: a stroke holds 16,383 points, then a new one starts | Bound confirmed | Fits i32; a full scribble in one tile redraws in 9.9 ms. Splitting makes two undo steps, and a dark seam with transparent colours | One undo group; accept the seam | Medium |
| 13 | drawing: render pixelate borders first; undo: paint in slot order | Two algorithms | The damaged area already includes borders | Use slot order; drop the border pass | High |
| 14 | png: 4,217,207 bytes, 0.17 s | Size confirmed, Blood speed unproven | Rerun: same bytes, 0.12 s. The 4K image is synthetic; only one real screenshot was used | Collect real captures before fixing the 3% gate | Medium |
| 15 | png: lazy matching is worth it | Confirmed | Without it, `map` is 4.3% above Pillow, against 2.4% | Keep | Low |
| 16 | undo: AES-GCM speed unknown | Settled | Blood sealed 32 MiB in 6.7 ms. `open` appends to a buffer | Reserve that buffer at start | Low |
| 17 | x11: sealed memfd capture equals core `GetImage` at 4K | Confirmed on Xvfb only | Rerun: equal, 16 ms | Use this memfd as the frozen picture | High |
| 18 | x11: failure table | Incomplete | No case for a child dying mid-PNG, a cancelled capture, or a new copy during a transfer | Design point 4 | Must fix |
| 19 | drawing: marker cannot darken itself | Confirmed per stroke | Two overlapping markers do darken, as in stock | Say so | Low |
| 20 | x11: starting the child does not allocate | Unproven | The review left the `Vec<str>` copy unchecked | Measure in probe 0.3 | Medium |

The byte totals in all four memory tables add up.

## Combined design

1. The resident owns hotkey, D-Bus, tray and clipboard. The capture process owns pixels, `pkg/ui`, fonts and encoding.
2. X11 writes into one memfd per monitor. Detach, then convert to opaque RGBA in place. That is the frozen picture.
3. All scratch data on disk uses one encrypted 16 KiB page format with a key held only in RAM.
4. The resident opens the clipboard file. It replaces the old clipboard only after the child sends key and length and exits 0. Allow two files: serving and incoming.
5. Records follow undo-tiles, with findings 3, 10 and 11 applied.
6. Text keeps UTF-8 and outlines. Ten bold digit outlines, made at start, serve every counter, so renumbering needs no font call.
7. Damage uses 64 px tiles; drawing and upload use 512 px tiles, so a small change re-uploads one whole 512 px tile.
8. Repaint goes slot by slot, then tile by tile, clipped to damage. Pixelate copies its borders first, then paints.
9. Undo and drag share one sliced repaint that never blocks input. Upload only when finished.
10. An object being drawn is composed into the 512 px output tile, never into the drawn frame.
11. Export waits for repaint, then streams rows.
12. Drawn tiles take memory only when touched, so a light session stays near one CPU frame.
13. Font libraries may allocate during text editing: a recorded exception.

**Fixed memory, one 4K monitor, version 1**

| Buffer | Bytes |
|---|---|
| Frozen picture | 33,177,600 |
| Drawn tiles (upper bound) | 33,177,600 |
| Page pool | 4,194,304 |
| Pool table, encryption buffers, tile bitmaps | 45,120 |
| Slot batch, pixelate and text buffers | 229,376 |
| Rasteriser, output tile, outline staging | 2,890,752 |
| PNG encoder | 465,933 |
| X11 buffers and cursor | 270,336 |
| **Capture process, our code** | **74,451,021 (71.0 MiB)** |

- Not included: at least 33,177,600 bytes of textures, window buffers, and `pkg/ui` itself. An earlier software-GPU test measured 126 to 135 MB for a 4K window.
- The resident needs 110,616 bytes plus 32,832 for encrypted pages: 143,448.

## Version 1

| Part | Needed? | Reason |
|---|---|---|
| Encrypted scratch pages | Keep | The disk rule requires it once anything touches disk |
| Page pool with spill | Keep | Unlimited annotations in fixed memory need it. About 31,000 simple annotations fit before spilling, so force spill in tests |
| Damage growth | Keep | Without it, edits near a pixelate leave wrong pixels. Sampling the frozen picture instead could leak what another pixelate hides |
| 16 checkpoints | Leave out | Replay from the frozen picture is always correct. One function returns the start slot, so adding them later changes no records. Saves up to 531 MB of disk |
| Zones | Leave out | A flat scan of 100,000 slots took 0.28 ms |
| PNG decoder | Leave out | Only the portal needs it |
| Clipboard-manager handover | Leave out | Matters only when the resident exits |

**Limit:** no reviewed design meets "no slowdown" literally. Without checkpoints, undoing a full-screen object over 100,000 others takes about 0.6 s; with 16, editing the bottom one is still slow. Version 1 can promise non-blocking input and exact final pixels. Measure completion time at 1,000 and 100,000 annotations.
