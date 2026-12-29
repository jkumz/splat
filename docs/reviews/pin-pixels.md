# Pins: where the pixels live, and how they are scaled and turned

Marks: [R] run here, [S] read in source, [A] arithmetic, [G] guess. Machine: 2.3 GHz Xeon, one thread. Servers: Xvfb and Xorg 21.1.12 with the dummy driver. Compositors: picom 10.2 (`xrender`, `glx` in software) and xcompmgr 1.1.8. The scaler is a C prototype; Blood speeds are unmeasured. MiB = 1,048,576 bytes.

## Decisions
1. **The original lives in an encrypted, unlinked page file**, 4 bytes a pixel, one 64x64 tile per 16 KiB page. No copy in our memory, none in the X server.
2. **Window: depth 24, no background, no backing store, bit gravity NorthWest.** A 32-bit window costs a full extra picture without a compositor. So the glow must be opaque pixels, or be dropped.
3. **On an expose, repaint only the damaged part from the file**, in blocks of 128x64 output pixels. One code path with and without a compositor.
4. **We scale ourselves, always from the original.** Integer weights, on sRGB values as stock does. Scale of 3/4 and more: Catmull-Rom. Below 3/4: area average. `antialiasingPinZoom=false`: nearest pixel.
5. **Zoom is a whole number `n`:** size = original x (100 + 3n) / 100. Nothing accumulates, so nothing drifts.
6. **Rotation is two bits, applied when reading.** The file is never rewritten.
7. **Merge wheel ticks before resizing.** Each resize makes the server allocate a new picture under a compositor, and glibc may keep the old ones (section 1, "The trap").
8. **Do not unmap covered pins.** When the window manager unmaps a pin, its server memory goes by itself.
9. **Limits:** longest side 16,384; area at most the larger of the original and twice the largest monitor; 32 pins.

About 0.3 MiB of buffers serve all pins together, if one process shows them all.

## Memory budget
|What|1920x1080 at 100%|3840x2160 at 100%|Kind|
|---|---|---|---|
|Our buffers, shared by all pins (table below)|0.29 MiB|0.29 MiB|private or shared strips [A]|
|Resident program as it is today|0.41 to 0.43 MiB|same|private [S: phase 4 results]|
|X server, no compositor|**0.0**|**0.0**|[R]|
|X server, with compositor: the window's own pixmap|**7.9**|**31.7**|unavoidable while mapped [R]|
|Compositor process|0.0|0.0|[R] software picom and xcompmgr only|
|Page cache of the file|8.0|31.9|reclaimable, can be dropped [R]|
|**Total that cannot be reclaimed, no compositor**|**0.7**|**0.7**|[A]|
|**The same with a compositor**|**8.6**|**32.4**|[A]|

The server part follows the **zoomed** size: a 4K pin at 200% would need 127 MiB [A], so limit 9 stops it at 63 MiB. During a resize the old and the new pixmap exist together. Compositors also have their own screen buffers, which a pin only touches.

|Buffer|Bytes|
|---|---|
|Sums for one block, 128 x 64 x 4 channels x 4|131,072|
|Two shared strips of one block each|65,536|
|One sealed and one plain page|32,800|
|Weights, both axes, at most 16,384 + 256 entries of 2 bytes each|66,560|
|One scaled row, and the spans|about 3,300|
|**Total**|**about 299,000**|

The weights reach that size only for a 16,384 px original shrunk to 100 px. At 4K they need about 17 KB.

## 1. Where the original lives
|Option|Our private memory|X server, no compositor / with|Page cache|Cost of an expose|Verdict|
|---|---|---|---|---|---|
|RAM|7.9 (4K: 31.6) MiB|0 / 7.9|0|copy only|No: always resident|
|Background pixmap, our copy freed|0|**7.9 / 15.8** [R]|0|none, server repaints|No: doubles the cost under a compositor|
|Backing store `Always`|0|7.9 [R] / not run|0|none while mapped|No: the same picture under another name. Lost on unmap|
|PNG decoded on demand|32 KiB window plus rows|0 / 7.9|0.3 to 6 MiB|decode from the top: 16 ms, 4K 61 ms [R]. Turned by 90 degrees: the whole picture per band|No|
|Losslessly packed tiles|a table of offsets|0 / 7.9|about 1/9 for text [R], full size for noise|small|Not now. Saves only reclaimable memory and disk writes|
|**Encrypted tiles, 4 bytes**|0|**0 / 7.9**|8.0 (4K: 31.9) MiB|1.9 ms, 4K 8.1 ms for all of it [R]|**Chosen**|
|Encrypted, 3 bytes|0|0 / 7.9|25% less|the same|A 64x64 tile no longer fills a page|

Compression was measured on a repetitive text page; real screenshots will pack less well.

**Measuring.** Each case ran in a fresh server, from `smaps_rollup`. Do not trust `XResQueryClientPixmapBytes` for this: it divides a pixmap by its reference count. It reported 2.6 MiB for a redirected 7.9 MiB window and 4.0 for a background pixmap of 7.9 [R]. `xres.c` and `resource.c` show why [S].

**Backing store** is automatic redirection in this server [S: compinit.c].

**A 32-bit window** has another visual than its parent, so the server redirects it always [S: compImplicitRedirect]. 1920x1080 cost 7.9 MiB with no compositor running, on both servers [R]. Stock asks for one (`WA_TranslucentBackground`) for its shadow.

**Exposes.**
|Event|No compositor|picom|
|---|---|---|
|A 400x300 window dragged over an 800x600 pin in 8 px steps|101 exposes, 0.5 pictures in total, at most 2,400 px each [R]|none [R]|
|Covered completely, then uncovered|one full expose [R]|none [R]|
|Mapped again|one full expose [R]|one full expose [R]|

So the case where exposes are common is also the case where each is tiny. A background pixmap buys nothing worth 8 MiB.

**Bit gravity on a 3% resize.**
|Gravity|To repaint when growing, no compositor|What shows before the repaint, with a compositor|
|---|---|---|
|Forget (the default)|everything|the desktop beneath: old picture gone, a flash [R]|
|**NorthWest**|only the new edge|the old picture [R]|

With either, we must repaint everything after a zoom, because every pixel changes. NorthWest is for the flash. Under a reparenting window manager the frame has its own gravity, which we do not control [G].

**Page cache.** `POSIX_FADV_DONTNEED` leaves dirty pages in the cache, so call `fdatasync` first (2 to 4 ms). After both, 0 MiB stayed cached. Reading 4K back from disk took 23 ms cold, 5.6 ms warm [R]. Do both once a pin has been idle for 2 s. The file must not be on tmpfs, as in `undo-tiles.md`.

**Filling the file.** The editor's picture can be read by spans (`Canvas.read_span`), so write tile by tile. Rows would need a band of 64 rows: 983,040 bytes at 4K [A]. Writing took 6 ms, 4K about 20 ms [R].

### The trap: zooming under a compositor
|7.9 MiB pin, default malloc in the server|Peak|After|After closing the pin|
|---|---|---|---|
|No zoom|7.9|7.9|0.0|
|10 ticks up and back|24.9|24.9|**24.9**|
|Up to 199% and back|59.7|59.7|**59.7**|
|The same two, with `MALLOC_MMAP_THRESHOLD_=131072`|13.4; 46.2|7.9; 7.8|0.0; -0.1|

[R], the same with picom and xcompmgr, after touching the compositor's own buffers first. glibc raises its `mmap` limit when a large block is freed, up to 32 MiB, so later pixmaps come from the heap and leave holes. The memory is reused, but not returned until the server ends. Any resized window does this, stock included. We cannot set the server's malloc. One resize per burst of ticks helps: 18.4 instead of 24.9 MiB with one per 5 ticks [R, without the priming step]. Servers that keep pixmaps on the GPU (glamor) behave differently; not measured.

## 2. Scaling
### Who does it
|Option|Server memory|Quality|Time|Verdict|
|---|---|---|---|---|
|XRender transform and `bilinear`|the original as a pixmap: +7.9, 4K +31.6 MiB|Fine near 100%. Skips pixels when shrinking: SSIM 0.847 at 25%|5 ms, 4K 20 ms [R]|No|
|XRender `good` or `best`|same|the same bilinear in glamor [S]; same speed here [R]|same|No|
|XRender `convolution`|same|needs a kernel per size; glamor falls back to the CPU [S]|3x3 at 50%: 20 ms, 4K 78 ms [R]|No|
|**Our blocks**|0|below|below|**Chosen**|

### Which filter
The reference is the same page (text of 11 to 24 px in dark and light, frames, 1 px lines) drawn at 8 times the size and averaged down to the target. It does not depend on the filters tested, but averaging favours area filters a little when shrinking. Numbers are PSNR in dB, then SSIM [R].

|Filter|25%|50%|70%|85%|97%|103%|150%|200%|
|---|---|---|---|---|---|---|---|---|
|Nearest|15.9 .644|17.4 .792|20.5 .882|21.3 .923|20.9 .917|20.9 .919|20.1 .916|22.9 .944|
|XRender bilinear|22.2 .847|61.7 1.0|30.3 .985|29.7 .984|28.0 .976|27.5 .974|23.8 .952|21.5 .927|
|Qt smooth (stock)|58.0 1.0|60.7 1.0|31.1 .986|29.2 .982|27.9 .976|27.5 .974|23.8 .952|21.5 .928|
|Tent (Pillow bilinear)|30.0 .957|27.8 .959|27.9 .967|28.0 .976|27.8 .975|27.5 .974|23.8 .952|21.5 .927|
|Catmull-Rom (Pillow bicubic)|32.1 .974|31.7 .984|30.0 .976|30.8 .988|29.4 .983|28.8 .982|25.8 .970|23.6 .952|
|Lanczos 3|30.7 .966|30.6 .979|27.9 .952|29.6 .982|29.8 .984|29.1 .982|26.4 .971|24.0 .953|
|Catmull-Rom, linear light|22.9 .889|23.4 .929|23.6 .935|24.5 .959|25.3 .965|25.3 .965|23.3 .949|21.3 .923|

- **Where to switch.** In 3% steps, area wins up to 70% (31.1 to 30.0 dB) and Catmull-Rom from 76% (30.8 to 30.3) [R]. At the switch the two differ by about 35 dB, a small jump.
- **Lanczos** gains at most 0.6 dB over Catmull-Rom above 85%, is worse below, and needs 6 taps instead of 4.
- **Halo.** Catmull-Rom overshoots by up to 10 levels on a step of 140 and 16 on a step of 210 [R]. Area never does. Mitchell and Netravali report that moderate ringing can look sharper, and that Keys and Park preferred Catmull-Rom. They themselves recommend a softer cubic.
- **Linear light is wrong for text.** At 50%, dark text loses 20% of its weight and light text gains 46%; on sRGB values both stay within 4% [R]. Fonts were drawn with sRGB blending in the first place.
- If only one filter is wanted, take area with bilinear above 100%. That is stock's look, 1 to 2 dB below Catmull-Rom from 85% up.

### What others do
|Program|Filter|
|---|---|
|Qt smooth|Imlib2's method: area when shrinking, bilinear when enlarging, sRGB [S]|
|nsxiv, feh|Imlib2 with anti-aliasing on [S], so the same family|
|Chromium `image_operations`|`GOOD` and `BETTER` Hamming, `BEST` Lanczos 3 [S]|
|mpv|Lanczos up, wider filter down, linear light when shrinking [S]. Made for video, not text|
|pixman in the server|`good` and `best` give no prefilter through XRender [R]|

### The scaler
1. Per block and axis, compute the source span and weights in 14-bit integers. Correct the largest weight so that they sum to exactly 16,384. Then flat areas and 100% are exact.
2. For each tile under the block: decrypt, scale each row across to 6 extra bits, and add it, times its vertical weight, into the 32-bit sums of the rows it touches.
3. Round, clamp, send the block as one strip.

Adding tiles into sums means no source rows are kept, so memory does not depend on zoom, size or rotation. The order of tiles does not matter either.

**Checked [R]:** at most 0.53 of 255 levels from Pillow in floating point, at ten scales from 17% to 301%. The area filter is within 3 levels of Qt when shrinking; up to 7 when enlarging, where Qt has fewer bits. The same bytes for four block sizes. Identity at 100%. Pillow's own 8-bit bicubic is up to 21 levels off, because it clamps between the passes, so **do not use it as the oracle**.

**Time for a full repaint [R]:**
|Case|Sums 128 KiB (chosen)|256 KiB|512 KiB|
|---|---|---|---|
|1080p to 97%, Catmull-Rom|23.7 ms|22.0|19.8|
|4K to 97%, Catmull-Rom|99.2 ms|89.2|81.5|
|4K to 50%, area|52.2 ms|46.4|43.7|
|1080p to 200%, Catmull-Rom|73.2 ms|74.4|59.4|

This excludes sending to X. Decryption is under a fifth of it, although small blocks decrypt each tile about 3 times. At 4K a tick is about 6 frames of 60 Hz. So look for newer ticks between blocks, drop the unfinished size, and start again with the newest. Never let a restart starve: finish at least one repaint every 200 ms.

## 3. Rotation
|Layout|Read for one 90 degree repaint|Time|Buffer|
|---|---|---|---|
|Rows, bands of 32|1080p: 30,420 pages; 4K: 243,000|69 ms; 972 ms [R]|135; 270 KiB|
|Rows, bands of 64|1080p: 15,210|38 ms [R]|270 KiB|
|Rewrite the file when turning|every page once, plus a second file for a while|not run|a band|
|**Square tiles, turned when read**|each tile once: 510; 2,040|5.9 ms; 24.2 ms [R]|none extra|

- Turning a tile maps it onto another tile-shaped place, so it goes straight into the strip. Upright took 1.9 and 8.1 ms [R]; the difference is the loop that copies.
- For a zoomed and turned pin, turn the block back into source coordinates, swap the axes' weights, and turn the pixels when adding.
- Edge tiles: the last column and row are padded. After turning they lie at the left or top. This is the likely bug.
- Save and copy read the tiles turned but not scaled, as stock does [S: `m_pixmap` is turned, only the label is scaled].

## 4. Limits
|Limit|Value|Why|
|---|---|---|
|Longest side|16,384|A 16384x1000 window was shown by picom. At 32767x1000 the screen stayed black. Above 32,767 the window got no pixmap of its own [R]. The X server refuses such pixmaps [S]|
|Area|larger of the original and 2 x the largest monitor|At most 63 MiB in the server for a 4K monitor [A]. Stock has no real limit|
|Smallest|longest side 100|Stock bounds both sides to 100 and then keeps the aspect ratio [S]. A side may not become 0: 3000x20 at the minimum is 100x1|
|Pins|32|One descriptor and one small record each. Under a compositor the pictures are the real cost|

- **Differences from stock [S].** On X11 stock only ever adds 0.03 to its factor, because the branch that commits it is never reached. So steps are 3% of the original, as chosen here. But its factor runs on past the limits, and the wheel then seems dead on the way back. We clamp `n`.
- Stock enlarges a pin smaller than 100 px at the first tick. We let small originals keep 100% and grow from there.
- The area limit is ours and should be told to the user.

## 5. Covered, or on another desktop
|Situation|Server memory|What we learn|
|---|---|---|
|No compositor, any state|0|VisibilityNotify 2 when fully covered [R]|
|Compositor, covered|kept|**Nothing**: no VisibilityNotify at all [R]. The server treats a redirected window as visible|
|openbox and picom, other desktop|6.8 falls to 1.1 MiB for a 5.5 MiB pin [R]|frame unmapped; on return Visibility and a full expose|
|KWin, other desktop|kept by default: the window stays mapped for previews [S]|not run|
|KWin, minimised|unmapped by default [S]|not run|
|GNOME (mutter)|probably kept mapped [G]|not run|
|Named pixmap held by a compositor|lives until the compositor frees it, also after unmapping [S: compositeproto]|-|

- Unmapping ourselves when covered is wrong: we would not know when the cover goes, and an unmapped window is withdrawn from the window manager.
- After unmap: stop painting, drop the page cache, and do nothing until the next expose. No code is needed beyond "paint only what was exposed".
- With VisibilityNotify 2 and no compositor, skip repaints; the later expose covers them.

## Tests
|Test|Mistake it catches|
|---|---|
|Compare with Pillow in floating point (`F` images), every `n` from the minimum to 40, both filters, odd sizes, tolerance 1|wrong weights, rounding, half-pixel shift|
|Noise picture; any exposed rectangle must equal the same part of a full repaint|block or tile edges, wrong clipping|
|Size and pixels after 1,000 random ticks and turns equal those of a direct jump|drift|
|Four turns give the first bytes; each turn equals `numpy.rot90`; sizes 1x1, 63x65, 64x64, 129x100|padding at the wrong side|
|Flat colour stays exact at every scale; 100% is byte exact|weights that do not sum to one|
|`smaps_rollup` of a fresh server: 0 MiB added with no compositor, one picture with picom|background, backing store or a 32-bit visual by mistake|
|Zoom up and back 10 times under picom, server memory must not grow after the first round|resizing per tick, leaked names|
|Drag another window over the pin with no compositor; compare the screen with the expected picture|lost exposes|
|Look at the window right after a resize|flash from Forget gravity|
|Change one byte of the file, or cut it short|must fail visibly, never paint guessed pixels|
|Search the raw disk for pixels of the picture|unencrypted page|
|Send 200 ticks at once, and a tick during each block|starvation, stale size at the end|

## Unknown
- Xorg with real GPU drivers (glamor): no `/dev/dri` here. Pixmaps then live in GPU or system memory that `smaps` may not show; padding and reuse are unknown.
- KWin and mutter were read or guessed, not run. Whether they copy window textures decides if "compositor +0" holds there.
- Blood's speed for the two inner loops. AES is measured at 32 MiB in 6.7 ms [S: critique.md].
- Whether 100 ms of blocks filling in at 4K looks bad. If so, use `_NET_WM_SYNC_REQUEST`, or show nearest pixels first.
- Whether users miss stock's soft shadow. A soft edge needs a 32-bit window, 8 MiB more without a compositor.
- Monitors with 10 bits per colour (depth 30).

## Sources
**Source read:** Flameshot `pinwidget.cpp`; X server [compalloc.c, compwindow.c, compinit.c](https://github.com/XQuartz/xorg-server/tree/master/composite), [xres.c](https://github.com/XQuartz/xorg-server/blob/master/Xext/xres.c), [resource.c, window.c, dispatch.c](https://github.com/XQuartz/xorg-server/tree/master/dix), [glamor](https://github.com/XQuartz/xorg-server/tree/master/glamor) (a mirror's main branch, not exactly 21.1.12); [qimagescale.cpp](https://github.com/qt/qtbase/blob/6.8/src/gui/painting/qimagescale.cpp); [nsxiv image.c](https://github.com/nsxiv/nsxiv/blob/master/image.c); [feh winwidget.c](https://github.com/derf/feh/blob/master/src/winwidget.c); [Chromium image_operations.cc](https://github.com/chromium/chromium/blob/main/skia/ext/image_operations.cc); [mpv options](https://github.com/mpv-player/mpv/blob/master/DOCS/man/options.rst); [KWin x11window.cpp](https://github.com/KDE/kwin/blob/Plasma/6.2/src/x11window.cpp).

**Read through a page-summary tool:** [Mitchell and Netravali, Reconstruction Filters in Computer Graphics](https://cs.utexas.edu/~fussell/courses/cs384g-fall2011/lectures/mitchell/Mitchell.pdf), [Composite protocol](https://xorg.freedesktop.org/archive/X11R7.7/doc/compositeproto/compositeproto.txt), [ImageMagick forum on linear light when enlarging](https://magick.imagemagick.org/viewtopic.php?p=89501) (opinions differ).

**Experiments** are in `/tmp/p5/pixels/w`: `mem2.py` and `argb.py` (memory), `ev.py` (exposes), `zoom3.py` (the trap), `qual.py` and `cross.py` (filters), `scale.c` and `cmpr.py` (scaler), `rot.c`, `xr.py`, `huge2.py`, `desk.py`, `cache.c`.
