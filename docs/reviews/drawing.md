# Drawing annotations and text

[M] is measured here with a C++ prototype, one thread, 2.3 GHz Xeon. [A] is arithmetic. [E] is an estimate.

## Decision
- **Shapes:** one exact-area rasteriser writes into one fixed 512 x 512 accumulation buffer. Every tool becomes polygon edges, streamed straight in. With no edge list, memory does not grow with stroke length.
- **Text:** a small addition to `pkg/ui`'s C text file returns shaped, positioned glyph *outlines*. We store them with the annotation and fill them with the same rasteriser. Drawing and export then need no font library.
- **Preview:** the window shows our CPU tiles as images. `pkg/ui` must not draw annotations itself: it blends in linear light and stock does not. A half-covered black edge on white is 128 in stock and about 188 in `pkg/ui` [A].

**What does not fit:** HarfBuzz, FreeType and Fontconfig allocate during text editing. So this breaks a strict "no allocation after start" during a text edit only. Drawing, undo and export stay allocation-free.

## Shape options
|Option|For|Against|
|---|---|---|
|**Dense accumulation per tile** (font-rs)|Constant memory, no sorting, no overflow path|Touches a 1 MiB buffer. Overlap is approximate, as in Qt|
|Reuse `pkg/svg`|Pure Blood, SIMD, tested|Grows `Vec`s. Tiles do not match a full draw (below)|
|Cell lists (FreeType, AGG)|Little memory for small shapes|FreeType re-renders smaller bands on overflow; AGG grows blocks|
|Distance formulas (Quilez)|Shortest code for boxes and lines|Not area: error up to 0.12 of full coverage [M]. Ellipses need iteration. A long pencil stroke costs points x pixels|
|4x supersampling (tiny-skia)|Simple overlap|Coarse edges, differs from stock|
|Sparse strips (vello_cpu)|Fast for large scenes|Variable strip storage, sorting|

`pkg/svg` was run at 1024 px whole and as four 512 px tiles. Differing pixels: ellipse 20, thin line 768, ellipse stroke 34, by at most 2 of 255 levels [M]. It rounds tile-relative positions and steps `x` row by row.

## Text options
|Option|For|Against|
|---|---|---|
|Read back a `pkg/ui` frame|No new C|Linux returns pixels only from a headless renderer. A 4K frame is 33,177,600 bytes. Wrong blending, no italic, ellipsis on overflow, glyph limits|
|CPU glyph bitmaps from `pkg/ui`|Already exists as an 8-bit atlas|Bitmap size grows with font size. Needs atlas lifetime rules|
|**Glyph outlines from `pkg/ui`**|Same shaping and fonts, about 21 points per Latin glyph [M], one rasteriser|New C function per system. No colour emoji|
|Pure Blood: `pkg/text/font`|No C, no allocation once warm|Loses scripts and fonts, below|

**What breaks without HarfBuzz.** Arabic, Indic, mark placement, ligatures. `pkg/text/font` reads neither GSUB nor GPOS, nor CFF outlines. Of 460 fonts here, 86 are CFF, including the default sans. 378 have GPOS but no old `kern` table, so pair spacing is lost too [M]. "AVAToWaTe office Yo." at 37 px is 380 px wide shaped and 411 px unshaped [M].

## What Blood has
|Part|Reuse|Allocates|
|---|---|---|
|`svg/raster.blood`|The ideas: difference buffer, zero-run skip, SIMD blend. Helpers are private, so copy with credit|Edge, active and curve `Vec`s; 1,048,576-edge cap|
|`svg/stroke.blood`|Join geometry as a reference|Point and outline `Vec`s, 262,144-point cap|
|`text/font`|Outlines, metrics, underline values. `outline_into` reaches zero allocations once warm (its own `@budget` test)|Scratch `Vec`s until warm|
|`ui/linux/text_linux.c`|Font lookup, shaping|Faces, shape cache, `realloc`|
|`ui/terminal/glyph_raster`, `image`, `pdf`, `bitmap`|Nothing useful; `bitmap` is integer sets|n/a|

## Rasteriser
1. Convert to device pixels in whole-picture coordinates. Round each vertex once to 1/256 px.
2. For each row an edge touches, compute both crossings from the edge's *original* end points with integer floor division. Do the same for column crossings within the row.
3. Per cell, with height `dy` and mean x offset `fx`: `a[c] += dy*(1-fx)`, `a[c+1] += dy*fx`. Use fixed point, and derive the second term as total minus first, so closed shapes cancel exactly.
4. Left of the tile, add all of `dy` to column 0. Right of it, stop.
5. Per row, take the running sum. Coverage is `min(1, |sum|)`. Fill solid runs directly; clear the used span.

**Blend.** On opaque 8-bit sRGB values, without linearising: `d = mul(c,v) + mul(d,255-v)`, where `t=a*b+128; mul=(t+(t>>8))>>8`. The frozen picture is opaque, so premultiplied fringes cannot occur. Colour alpha multiplies `v` once.

**Bound.** Full coverage is 65,536 in `i32`. A point adds at most two layers, so a stroke may hold 16,383 points. Then start a new stroke. Use wrapping addition. (The prototype used twice this scale.)

## Per tool
`t` is thickness. Compute in logical pixels, then multiply by display scale.

|Tool|Algorithm|
|---|---|
|Pencil|Per segment, a quad: end points ± `n*t/2`, always the same orientation. Per joint, a bevel triangle on the outer side. Square caps extend `t/2`. Resolve once per stroke. Skip point chunks whose box misses the tile|
|Line|One quad with square caps|
|Arrow|`v = 18+4t`; if `len < v-2t`, `v = trunc(len+2t)`. Head: tip, and base centre at `len+2t-v` from the tail, half-width `5+t`. The shaft stops there; if short, its length is `t/4`. Curved: concave back of two quadratics, notch `min(0.45*base distance, half-width)`, flat cap, shaft 1 px into the head. Two fills, as in stock. The reverse setting swaps ends|
|Rectangle outline|Outer polygon grown by `t/2`, inner shrunk by `t/2` and reversed. Keep stock's +1 px width and height|
|Rounded rectangle|Radius `t`, capped at half the short side. Filled: box grown by `round(t/2+0.5)`, where `t/2` is integer division; `t<=1` grows by 1. Outline: inner radius `max(0,r-t/2)`|
|Ellipse|Stock's +1 px too. Eight cubics, each split evenly so chord error is below 0.03 px, then stroked as a closed polyline|
|Marker|Straight line in stock, `t+14` wide. `d' = d*(1-f+f*c/255)`, `f = 0.35*coverage`. One resolve per stroke, freehand or not, so self-overlap cannot darken|
|Inverter|`d' = 255-d` on whole pixels|
|Pixelate|Cells of about `2(t+1)` px. Cell noise is a hash of `(x, y, sample)`, through a 256-entry normal table: sampling spread `5t+1`, colour spread 0.1. Four border samples, blended half horizontal, half vertical, by position. Handle zero cells explicitly|
|Counter|Disc of radius `t+15`; optional disc 2 px larger beneath, with a 1 px contrast ring. If dragged outside, a four-point pointer. Bold digits at `t+15` px, shrunk until they fit|
|Text|Point size `t+8`. Split at newlines only. Align each line in the widest line's box, with stock's 5 px offset. Underline and strikeout are rectangles from font metrics|

**Text addition.** Input: UTF-8, family, size, weight, italic, scale. Output: glyph points, line metrics, or "too long". `pkg/ui` cannot request italic today. Ask Fontconfig for slant, then slant or embolden when no real face exists, as Qt does. The live text box must draw our tile too, with only the caret from `pkg/ui`, or text shifts on commit.

## Fixed buffers
|Buffer|Bytes|
|---|---|
|Accumulation, 512 x 514 x 4|1,052,672|
|Used span per row, 512 x 2 x 2|2,048|
|Output tile, 512 x 512 x 4|1,048,576|
|Outline staging, 65,536 points x 12, about 3,000 Latin glyphs|786,432|
|Normal table, 256 x 4|1,024|
|**Total**|**2,890,752 (2.76 MiB)**|

Curves split evenly, so need no stack. Points, stored outlines and pixelate borders use the store in `undo-tiles.md`. Its text record must add the outlines, or replay would need the font libraries.

## Cost at 4K
|Object|Time|
|---|---|
|Pencil, 5,000 points, 8 px|28 ms full replay; Qt 53 ms [M]|
|Ellipse outline, full screen|5 ms [M]|
|Filled full-screen rectangle|6.4 ms with solid runs, 44 ms without [M]|
|Glyph at 16 to 77 px|3 to 14 us [M]|
|Marker, whole screen|66 ms in scalar `double` [M]; integer SIMD should reach 5 to 15 ms [E]|
|Pixelate or invert, whole screen|5 to 20 ms [E]|

A drag redraws only touched tiles. 4K is 40 tiles; `pkg/ui` allows 256 images.

## Tile independence
Crossings depend only on whole-picture integers, never on the tile origin. Noise is addressed by cell, not drawn in sequence as stock does.

Three tilings (512 px, shifted 512 px, shifted 97 px) gave identical bytes for all 20 test shapes [M].

Pixelate reads its border from outside the tile. So first visit pixelates in stacking order and render each border strip with the same renderer. Lower pixelates already have theirs: a loop, not recursion.

## Closeness to stock
Against Qt 6.4.2, out of 255 [M]:
|Shape|Largest|Mean over painted|
|---|---|---|
|Pencil and lines, 3 px and up|7|below 0.7|
|Filled rounded rectangle; marker|5; 2|below 0.1|
|Disc, radius 25|26|0.5|
|Large ellipse outline|45|1.3 to 6.7|
|Pencil, 1 px|158|14|

Qt is less accurate on curves. Against 16 x 16 sampling, a disc was off by 7 for us and 35 for Qt. Our four-cubic ring was off by 25; eight cubics should fix most of it, untested. Qt draws 1 px pens by a separate path; accept that difference.

## Tests with independent oracles
1. **Truth:** 16 x 16 point sampling with inside tests that share no rasteriser code. Limit: 8 levels.
2. **Stock:** recorded Qt images. Limit: largest 48; mean 2, or 8 for ellipse outlines. Exceptions: 1 px strokes, small thick ellipses.
3. **Glyphs:** the same outline enlarged 16 times by FreeType and averaged. Ours was within 16 levels, FreeType's own bitmap within 50 [M].
4. **Tiles:** random scenes, offsets and tile order, byte-equal.
5. **Pixelate secrecy:** change interior pixels; output must not change.
6. **Limits:** point caps, off-screen shapes, zero length, reversed boxes. The buffer is all zero after each resolve.
7. **Preview equals export:** headless readback of our tiles against the exported file.
8. **Allocation:** `@budget(max_heap_allocs: 0)` on tile drawing.

## Uncertain
- Blood speed; font library memory per edit.
- Hinting. Qt's offscreen default was none; vertical hinting differed by up to 148 levels, mean 15 [M]. Desktops choose by setting: follow Fontconfig.
- Small thick ellipses: 28 pixels were 32 to 114 levels wrong, where the inner edge folds [M].
- Edge pixels where strands cross are slightly too dark, as in stock.
- macOS needs a CoreText outline function; untried.
- No colour emoji; `pkg/ui` on Linux skips them too.

## Sources
**Read, relevant parts:** [FreeType smooth rasteriser](https://raw.githubusercontent.com/freetype/freetype/master/src/smooth/ftgrays.c), [stb_truetype](https://raw.githubusercontent.com/nothings/stb/master/stb_truetype.h), [font-rs raster](https://raw.githubusercontent.com/raphlinus/font-rs/master/src/raster.rs), [tiny-skia README](https://raw.githubusercontent.com/linebender/tiny-skia/main/README.md) and [anti-aliasing](https://raw.githubusercontent.com/linebender/tiny-skia/main/src/scan/path_aa.rs), [HarfBuzz manual](https://raw.githubusercontent.com/harfbuzz/harfbuzz/main/docs/usermanual-what-is-harfbuzz.xml), Qt 6.4 [blending](https://raw.githubusercontent.com/qt/qtbase/6.4/src/gui/painting/qdrawhelper.cpp), [multiply](https://raw.githubusercontent.com/qt/qtbase/6.4/src/gui/painting/qcompositionfunctions.cpp) and [fonts](https://raw.githubusercontent.com/qt/qtbase/6.4/src/gui/text/freetype/qfontengine_ft.cpp).

**Read through a page summariser:** [font-rs article](https://medium.com/@raphlinus/75ae5270c445), [Quilez 2D distances](https://iquilezles.org/articles/distfunctions2d), [ellipse distance](https://iquilezles.org/articles/ellipsedist), [Levien and Uguray, stroke expansion](https://ar5iv.labs.arxiv.org/html/2405.00127) (first five sixths), [Nehab 2020 project page](https://w3.impa.br/~diego/projects/Neh20/index.html), [AGG header](https://pdfium.googlesource.com/pdfium/+/refs/heads/main/third_party/agg23/agg_rasterizer_scanline_aa.h), [vello_cpu README](https://docs.rs/crate/vello_cpu/0.1.0/source/README.md), [sparse strips slides](https://docs.google.com/presentation/d/1f_vKBJMaD68ifBO2j83lBly9Zdk-2bsvj_DIHXxvcuk/htmlpresent), [FreeType on gamma and hinting](https://freetype.org/freetype2/docs/hinting/text-rendering-general.html), [Smith on premultiplied alpha](https://www.cs.princeton.edu/courses/archive/fall00/cs426/papers/smith95c.pdf).

**Seen only in search results:** [Nehab paper](https://api.crossref.org/works/10.1145%2F3386569.3392392), [Kilgard, polar stroking](https://arxiv.org/abs/2007.00308). **Not read:** the sparse strips thesis, Barrett's rasteriser article.
