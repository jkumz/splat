# Annotation storage, undo and tile compositing

## Decision
- **Store** immutable annotation versions and a command log in append-only streams. Hold them in a fixed 4 MiB page pool and spill to encrypted, unnamed scratch files using `pread`/`pwrite`. Use `mmap` only for the start-up memory reservation.
- **Undo** swaps one version reference, then repaints only the affected 64 px tiles from the nearest checkpoint.
- **Drag** never blocks input. When exact pixels cannot be ready in one frame, show the last finished picture plus the object's outline, then catch up.
- **What does not fit:** exact pixels in one frame when 100,000 full-screen annotations sit above the edited one. No option below achieves that.

[M] is measured here in C, one thread. [A] is arithmetic. Blood speeds are unmeasured.

## Storage options
|Option|For|Against|
|---|---|---|
|Array in RAM|Simplest|Memory grows or count is limited. Does not fit|
|Sparse file, writable `mmap`|Little code|Full disk kills the process: signal 7 (SIGBUS) [M]. Mapped pages count as resident. No encryption point|
|`mmap` over preallocated blocks|Avoids that SIGBUS for reserved blocks on most file systems|Read errors and truncation still fault. Stalls cannot be scheduled|
|**`pread`/`pwrite` and a page pool**|Exact memory, ordinary error codes, can encrypt|We write eviction. Warm read of 64 MB: 8.9 ms, `mmap` 6.5 ms [M]|

GEGL only logs a failed swap write; we must stop instead.

## Undo and replay options
|Option|100,000 annotations at 4K|Verdict|
|---|---|---|
|Copy the list per edit (stock)|5 billion entries for 100,000 adds [A]|Does not fit|
|Save old tiles per edit (Krita, GIMP)|Undo is instant, but up to 3.3 TB if each covers the screen [A]. Cannot reorder or edit an old object|Does not fit|
|Log, replay from start|No pixel storage, 1 Gpx for 200x50 px objects|Slow undo of the top object|
|**Log and sparse checkpoints** (Drawpile)|At most 16 frames, 531 MB disk|Chosen|
|Merge layers above the object|Drag becomes one pass per run between pixelates: 16 ms full 4K [M]|Differs from exact replay by up to 3 of 255 levels [M]; 100 MB per run. Later, preview only|

Merging works because blending, marker and invert are each "multiply, then add" per channel. Pixelate is not, so it splits runs.

## Record format (little-endian)
**Slot, 32 bytes.** Slot order is stacking order. Box 4 x i16 = 8 (whole pixels, clipped to the monitor), version offset 8, object id 4, kind 1, flags 1 (live, reads below, opaque), reserved 2, paint cost 4, reserved 4.

**Version, 64 bytes, never changed.** Kind 1, flags 1, width 2, colour 4, object id 4, translation 2 x i32 = 8, two end points 4 x i32 = 16, payload offset 8, payload length 4, counter number 4, reserved 12.

**Command, 32 bytes.** Operation 1, flags 1, reserved 2, slot A 4, slot B 4, group id 4, old version 8, new version 8.

**Payload.** Text is a style header plus UTF-8. Strokes are 4 KiB chunks: 32-byte header (count, box) and up to 1,016 points of 2 x u16 in 1/8 px. Moving a stroke changes only the translation.

**Zone, 16 bytes.** Box 8, live count 4, paint cost 4. One per 64 slots, and one per 64 zones.

Disk is 128 bytes per annotation plus payload: 12.8 MB for 100,000. A 10,000-point stroke is 41 KB. Slot numbers allow 4.3 billion, so disk is the practical limit.

## Fixed memory, one 5K monitor
|Buffer|Bytes|
|---|---|
|Frozen picture, 5120 x 2880 x 4|58,982,400|
|Drawn tiles, reserved, touched on first use|58,982,400|
|Page pool, 256 x 16 KiB|4,194,304|
|Pool table 8,192; two encryption buffers 32,832; tile bitmaps 4,096|45,120|
|Checkpoint directory 230,400; page counts 57,600|288,000|
|Slot batch 16,384; pixelate edges 81,920; pixelate rows 65,536; text window 65,536|229,376|
|**Total**|**122,721,600 (117.0 MiB)**|

At 4K it is 71,112,000 bytes (67.8 MiB). The shape rasteriser and GPU textures are extra. Kernel page cache is not counted.

## Algorithms
`D` is the dirty tiles, `k` the lowest edited slot.

**Add.** Append version, command and slot; update two zones; paint onto the drawn tiles, copying each from the frozen picture on first touch. Cost: the object's pixels. After every 16 Mpx of painting, save the changed tiles as a checkpoint.

**Edit.** Append one version and one command on release, not per mouse move. Delete clears the live flag. Reorder swaps adjacent slots. Deleting a counter writes one command per renumbered counter in one group.

**Undo and redo.** Move the log cursor, restore the slot and refresh its zone: a fixed amount of work per command. Mark old and new boxes dirty. Repeated presses combine their damage. A new edit after undo truncates every stream at the cursor, because appends and undo both run in order.

**Repaint.**
1. Grow `D`: if a pixelate at or above the starting checkpoint touches `D`, add its box and 1 px edge. Repeat until stable.
2. Load `D` from the nearest checkpoint at or below `k`.
3. Paint live slots upward in order, clipped to `D`. Refresh `D` in each later checkpoint passed.
4. Publish only when finished.

A model matched full replay in all 45,000 random edits, including checkpoints; unselected tiles were filled with garbage [M]. Growth took at most 7 passes. Cost: slot scan plus pixels painted above the checkpoint.

Default pixelate reads only its 1 px edge. If damage misses the edge, everything under the box is hidden and can be skipped.

**Checkpoints.** Keep 16, spaced at doubling distances from the top. Undoing past one doubles the gap, so replay writes a new midpoint.

**Drag.** Run the same repaint in slices of at most 4 ms. Finish the current repaint, then take the newest position; restarting on each move could starve.

**Pick.** Scan zones from the top, then boxes, then exact shape distance: radius 3, then 5, with 5 more for text. Strokes test chunk boxes first. No pixel buffer.

**Export.** Clear handles, wait for repainting to finish, then stream rows, choosing drawn or frozen per tile. No replay, no extra frame.

## Times at 4K
|Case|Work|Time|
|---|---|---|
|Find slots for a region, 100,000 slots|flat scan|0.28 ms [M]|
|Same, 1 million|flat; with 32-slot zones|5.4 ms; 0.65 ms [M]|
|Undo top object|up to 16 Mpx, plus tile loads|about 11 ms [A]|
|Undo or drag the bottom of 100,000 objects of 200x50 px, quarter-screen pixelate on top|270 Mpx|136 ms per repaint [M], pixelate excluded|
|Same, all 100,000 full-screen|829 Gpx|about 9.4 minutes [A]|

Blending ran at 1.47 Gpx/s vectorised and 0.24 Gpx/s in a version the compiler did not vectorise [M], so vector blending is required. An opaque full-tile object lets replay start there, which rescues many stacked cases.

## Failure handling
- **Scratch location.** Use the user's cache directory, then `/var/tmp`. Reject tmpfs, because it is RAM.
- **Linux.** Open with `O_TMPFILE | O_EXCL`. If unsupported, create exclusively and unlink at once.
- **macOS.** Create and unlink before writing. A crash between those calls leaves an empty file.
- **Residue.** Unlinking frees blocks but does not erase them. Encrypt every page with AES-GCM from Blood `std.crypto`, using a random key held only in RAM and a never-repeated write counter as nonce. Each page gains 32 bytes. Disable core dumps. System swap remains outside our control.
- **Small sessions** normally stay in the pool and touch no disk.
- **Full disk.** Reserve 4 MiB steps before accepting a stroke or object, using Blood's `std.os.preallocate`. The underlying call returned "no space" cleanly [M]. On failure, drop checkpoints, then refuse new annotations with a visible message. End a stroke at its last saved chunk. Keep eight pool pages for undo, so undo and export still work.
- **Read or authentication error.** Stop editing and say so. Offer export of the last finished picture; never paint guessed data.

## Tests
1. A simple in-memory list with full replay from the frozen picture, written separately, compared byte for byte after each command.
2. Undo all equals the frozen picture; redo all restores the last one.
3. Brute-force distance to every object checks picking.
4. Fault injection at every read, write and reservation: short write, no space, bad page.
5. Kill at every step; search the directory and raw loop-device image for marker text.
6. Count allocations and resident memory at 10, 100,000 and 1 million annotations. Both must stay flat.
7. Hash the frozen picture before and after.

## Sources
**Read directly (relevant parts):** [Krita memento manager](https://raw.githubusercontent.com/KDE/krita/master/libs/image/tiles3/kis_memento_manager.cc), [Krita swap store](https://raw.githubusercontent.com/KDE/krita/master/libs/image/tiles3/swap/kis_swapped_data_store.cpp), [GEGL swap](https://raw.githubusercontent.com/GNOME/gegl/master/gegl/buffer/gegl-tile-backend-swap.c), [GEGL tile](https://raw.githubusercontent.com/GNOME/gegl/master/gegl/buffer/gegl-tile.c), [Drawpile history](https://raw.githubusercontent.com/drawpile/Drawpile/main/src/drawdance/libengine/dpengine/canvas_history.c), [ext4 orphans](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/filesystems/ext4/orphan.rst), [tmpfs](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/filesystems/tmpfs.rst); Flameshot and Blood source.

**Read through a page-summary tool:** [MMAP in a DBMS](https://www.pdl.cmu.edu/ftp/Database/p13-crotty.pdf), [open(2)](https://www.man7.org/linux//man-pages/man2/open.2.html), [fallocate(2)](https://www.man7.org/linux/man-pages/man2/fallocate.2.html), [mmap(2)](https://manpages.debian.org/trixie/manpages-dev/mmap.2.en.html), [macOS fcntl(2)](https://leancrew.com/all-this/man/man2/fcntl.html), [Drawpile overview](https://github-wiki-see.page/m/drawpile/Drawpile/wiki/How-Drawpile-works), [Krita transactions](https://community.kde.org/Krita/Transactions_Design), [GIMP undo](https://developer.gimp.org/core/specifications/undo/), [rr](https://ar5iv.labs.arxiv.org/html/1705.05937) (partly), [BRIN](https://www.postgresql.org/docs/current/brin.html), the model for zones.

**Search results only:** [MyPaint commands](https://sources.debian.org/src/mypaint/2.0.1-14/lib/command.py) and [Porter-Duff](https://graphics.pixar.com/library/Compositing/paper.pdf); both fetches failed.

## Uncertain
- Blood's blend, AES-GCM and scan speeds.
- The test model used rectangles and a simplified pixelate.
- 64-slot zones were not timed; 32 and 128 were.
- Copy-on-write file systems such as Btrfs may still run out of space when rewriting reserved blocks.
- macOS is untested.
- GPU upload cost with 512 px screen tiles.
