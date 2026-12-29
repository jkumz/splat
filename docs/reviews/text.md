# Text, counter digits and toolbar

[M] measured here, on Ubuntu 24.04 with HarfBuzz 8.3.0 and 460 font files. [S] read in source or a cited page. [E] estimate. Probes are in `/tmp/p0/rev3/text/`. "Private" means private dirty memory: pages only this process has and the system cannot drop.

## Decision

1. **Text tool: HarfBuzz alone, called from Blood, loaded only when the tool is first used.** No FreeType, no fontconfig, no C of our own. It costs about 170 kB, and nothing in sessions without text [M].
2. **Finding fonts: our own directory scan in Blood**, which reads a few kB per file.
3. **Digits, icons, tooltips, size readout and help: outlines stored in the program as constants**, about 17.5 kB, shared and read-only. No font is opened for the toolbar.
4. **The result is stored as outlines in font units.** Drawing, moving, recolouring, resizing, undo and export never call HarfBuzz.

Memory does not argue against HarfBuzz, and quality argues for it. Without shaping, 30% to 83% of common Thai words come out visibly wrong and 95% or more of Arabic ones [M].

## Options

"Added private" is the extra over the same program without text.

| Option | Added private | Our code | Quality | Risk |
|---|---|---|---|---|
| **A. HarfBuzz, loaded on demand** | 0 until used, then 152 kB, 16 kB for the first font, 4 to 24 kB per further font [M] | about 1,500 lines [E], of which about 160 are the library calls [M] | Correct for every script with a font | Needs HarfBuzz 7.0. Allocates during editing |
| B. HarfBuzz linked normally | The same 140 kB, but always, and 0.6 ms at start [M] | 40 lines fewer | Same | Program will not start if the library is missing |
| C. HarfBuzz, FreeType and fontconfig, as in `pkg/ui` | A, plus about 515 kB for fontconfig start and 80 kB for one match, fallback and family list [M]. FreeType took 976 kB for one CJK font [M] | about 1,300 [E] | Same, and follows the user's fontconfig aliases | Three libraries reading fonts instead of one |
| D. `pkg/text/font`, no shaping | 20 to 36 kB [M] | about 1,200 [E] | Right for Latin, Cyrillic, Greek, CJK. Wrong for Thai, Arabic, Hindi and more. No CFF fonts | Users see misspelled text |
| E. D plus our own CFF reader and general GSUB/GPOS | about 50 kB [E] | 4,000 to 5,000 [E] | Thai good. Arabic fair. Indic, Khmer, Myanmar still wrong | Large new parser of outside data |
| F. A full shaper in Blood | about 60 kB [E] | 9,000 or more [E] | Goal: same as HarfBuzz | Months. HarfBuzz's script rules alone are 9,738 lines including tables [M] |
| G. Only built-in outlines | 0, shared pages [M] | 300 [E] | Fixed English text and digits only | Cannot serve the text tool |

**Chosen: A for typed text, G for everything else.**

Why not D for simple scripts and HarfBuzz for the rest: two paths to test, D cannot open CFF fonts, and it saves about 140 kB, only while text is used.

## What was measured

### HarfBuzz from Blood
- `ws/lazy` opens `libharfbuzz.so.0` with `dlopen` and calls it through Blood's `@indirect` functions. It shapes Thai and collects outlines into a fixed array. The normally linked twin, `ws/hb`, does the same for Latin, Thai (two fonts), Arabic, Hindi and Chinese/Japanese. No C of ours in either.
- Private memory: 332 kB before, 484 kB loaded, 500 kB after shaping Thai.
- Loading also brings in FreeType, GLib, Graphite, PCRE and image libraries, because Ubuntu builds HarfBuzz that way. We call none of them. If no other program uses them, about 2 MB of clean library pages also belong to us; the system can drop those.
- One 17-glyph Thai line: 41 to 92 us the first time, about 10 us after. Editing can reshape everything on every key.
- Heap use per line: peak 8 to 31 kB. For 1,088 glyphs, 72 kB. The first use of a font makes 70 to 110 allocations.

### Pure-Blood font code in the Blood tree
| Piece | Useful? | Can we import it? |
|---|---|---|
| `pkg/text/font` | Outlines, metrics, cmap, `kern`, names. No GSUB, GPOS, CFF or variable fonts [S] | **Not from the 0.0.26 release.** It is in the source tree but not in the v0.0.26 tag; the lock command says "not found". Works as a copied folder |
| `ui.tokens` | Right-to-left ordering (`bidi.blood`) | Yes, from the 0.0.26 tag. No C linked, checked with `ldd` [M] |
| `std.text` | Grapheme steps, decomposition | Yes, in `std` |
| `vt` | More right-to-left code for terminals | Not needed |
| `ui` text and editing | Its edit steps are pure, but the package compiles C on Linux | Copy the idea, do not import |
| `svg` | Path parser. Buffers grow | Not needed at run time |
| `math/tex`, `vt/protocol/glyph`, `ui/terminal/glyph_raster` | Small readers, planned for removal in favour of `text/font` | No |

`text/font` is good at what it does. Its outlines matched HarfBuzz on **all 526,959 glyphs of 373 TrueType fonts**, by contour area [M]. 120 advance widths differed; the cause was not looked into. It is a useful second opinion in tests. But 87 of the 460 files are not TrueType outlines (86 CFF, one emoji), and those include the default sans font here, the default Thai font (Loma) and all CJK fonts.

### What breaks without shaping
Method: common words, glyphs by character code and advance width only, letter order reversed for right-to-left scripts. Kerning was turned off on both sides. "Wrong" is more than 2% of the ink different.

| Script | Words wrong | What the reader sees |
|---|---|---|
| Latin, Vietnamese (composed), Russian, Greek, Hebrew without vowel points, Japanese, Korean, Chinese | 0% | Fine. Only pair spacing is lost: 5 to 7% of Latin, Greek and Cyrillic words, and 32% of Hebrew ones |
| Vietnamese, decomposed input | 61% | Accents collide or shift |
| **Thai** | Noto Sans 30%, Loma 45%, Noto Looped 83% | See below |
| Arabic, Persian, Urdu | 97%, 95%, 96% | Letters do not join. Words are about a third wider |
| Hindi | 48% | Vowel sign i stands after its consonant. Conjuncts fall apart and show a visible virama |
| Bengali, Tamil | 81%, 93% | Same kinds of error; two-part vowels are not split around the consonant |

Not measured, but they need the same machinery [S]: Khmer, Myanmar, Lao, Sinhala, Malayalam, Telugu, Gurmukhi and Tibetan (stacks and reordering), and pointed Hebrew (point placement).

**Thai in detail** [M]:
- Counts are for Noto Sans Thai, in 3,000 dictionary words.
- *Upper vowel plus tone mark* (ที่, นี้): both sit at the same height. In Noto Sans the tone mark vanishes into the vowel, so ที่ reads as ที. 347 of 360 such words were wrong.
- *Tall consonants* (ป ฝ ฟ ฬ): marks hit the stem. 125 of 138.
- *Tone mark plus sara am* (น้ำ): the ring must come before the tone mark. HarfBuzz splits ำ into two and reorders. 46 of 46.
- *ญ and ฐ with a lower vowel*: the tail must disappear. It stays and overlaps.
- *Loma*: tone marks float too high when there is no upper vowel (เก้า, กุ้ง).
- Thai has no spaces between words, but stock never wraps text, so no word splitting is needed.

See `pic.png`: left is shaped, right is not.

### Finding fonts
- Reading only the table directory, `name` and `OS/2` of 460 files (488 faces, 265 families): **2 ms from cache, 55 ms after the files were pushed out of it**, 20 kB private [M, C probe]. A sleeping hard disk will be slower [E].
- HarfBuzz can do the same scan, with no parser of ours, in 13 ms. Asking it for weight and slant raised that to about 100 ms.
- The `OS/2` script bits claim too much but missed nothing here. 80 faces claimed Devanagari and 15 had it; 42 claimed Thai and 22 had it. Use the bits to skip fonts, then ask the font itself.

### Security
- HarfBuzz is fuzzed by its own project, with shaping and drawing targets [S]. Our small run of 600 damaged fonts gave no crash in HarfBuzz or in `text/font`, and nothing took longer than 4 ms [M]. That is a smoke test, not proof.
- Two 2026 flaws (CVE-2026-113679, out-of-bounds write, and CVE-2026-113680, crash) are in HarfBuzz's experimental WebAssembly shaper, versions 8.0.0 to 14.6.0. Debian does not build it. **We ask for the shaper named `ot` only**, so neither it nor Graphite can be chosen by a font.
- CVE-2026-22693 is a crash when memory runs out, before 12.3.0. CVE-2023-25193 is slow input, up to 6.0.0, which we do not accept anyway.
- FreeType had CVE-2025-27363: memory overwrite in variable fonts, possible code execution, reported as possibly exploited. Not calling FreeType keeps us out of that code.
- Fonts come from system folders and the user's own folders. Whoever can write there can usually already run programs as the user. The leftover risk is a font downloaded and installed on purpose.

## Version one

**In:** multi-line typing, paste, family list, size, bold, italic, underline, strikeout, three alignments, re-edit, any script that has an installed outline font, mixed directions, fallback fonts, variable fonts (bold through the weight axis), slanted or thickened when no real face exists, counter digits 1 to 999, 40 icons, English tooltips and help.

**Out:**
| Left out | Consequence |
|---|---|
| Colour emoji | Shown in one colour if some font has an outline, else as a box, with a notice. Stock shows colour |
| Input methods | Already decided for X11 in phase 0. Chinese, Japanese and Korean can be pasted, not typed. **Thai typing needs none**: the keyboard layout sends the characters |
| Translated tooltips | Stock's Thai file has 439 of 634 texts. Later: shape them at build time with the same record format, so no run-time cost |
| Fontconfig rules and aliases | The user picks a real family. "Sans" uses our own preference list |
| Vertical text, justification, font feature switches | Stock has none either |
| Explicit direction control characters | Ignored. Normal mixed text works |
| Hinting | Outlines are unhinted, so small text looks slightly softer |

## Data layouts and limits

All limits are checked, and going over one gives a message, never a cut-off result without notice.

| Thing | Limit | Fixed bytes |
|---|---|---|
| Text being edited | 4,096 bytes UTF-8, 64 lines | 4,096 |
| Runs (one font, script and direction) | 256 x 24 | 6,144 |
| Glyphs per text | 4,096 x 16 | 65,536 |
| Outline points per text | 32,768 x 4 | 131,072 |
| Outline commands per text | 32,768 x 1 | 32,768 |
| Faces | 2,048 x 48 | 98,304 |
| Folder and file name pool | 256 KiB | 262,144 |
| Family name pool | 1,024 names, 64 bytes each | 65,536 |
| Font file header buffer | 16 KiB | 16,384 |
| Open fonts at once | 8, oldest closed first | 512 |
| Folders walked | 1,024, depth 8, with a fixed stack | 8,192 |
| **Total** | | **690,688 (675 KiB)** |

Reserve these without writing zeros, so unused parts take no memory. With the fonts here about 100 kB would be touched [E]. The 32,768 points are about 1,200 Thai or 1,700 Latin characters if none repeats [M, scaled].

**Face (48 bytes):** folder index u16, face number in the file u16, file name offset u32, family index u16, weight u16, flags u16 (italic, fixed width, variable, outlines present), spare u16, `OS/2` script bits 16, file size u64, change time u64. Size and time detect a replaced file.

**Run (24):** text start u32, text length u32, face u16, script u32, direction u8, line u8, first glyph u32, glyph count u16, spare 2.

**Glyph (16):** outline index u32, x i32, y i32 (font units, from the line start), cluster u32.

**Stored text payload**, in the existing 4,096-byte chunks:
1. Header: format version, UTF-8 length, style bits, size, alignment, family name, line count, glyph count, outline count.
2. The UTF-8 text, so re-editing works.
3. Per line: width, ascent, descent, underline and strikeout position and thickness.
4. Per run: units per em and slant or thickening used.
5. Glyphs, then each different outline once: commands (move, line, quadratic, cubic, close: one byte each) and points as two i16 in font units.

The header holds everything a repaint needs, so a missing font later changes nothing already drawn. Font units keep full accuracy at any size. A point outside i16 refuses that glyph and draws a box.

**Built-in constants** [M]: 40 icons 5,954 bytes; ASCII letters 10,053; ten bold digits 1,472. Same command and i16 format.

**Missing in the rasteriser:** `Tile.curve` is quadratic only, and `Tile.quad` is a four-sided shape. CFF fonts and 25 of Flameshot's 46 icon files need a cubic [M]: about 30 lines, same even splitting.

## Algorithm

**On first use of the text tool**
1. `dlopen("libharfbuzz.so.0")`, then look up each function. If the library or one function (for example `hb_font_draw_glyph`, new in 7.0) is missing, disable the tool with a message that names it.
2. Walk the font folders with a stack: `$XDG_DATA_HOME/fonts`, `~/.fonts`, `/usr/local/share/fonts`, `/usr/share/fonts`, and `fonts` in each `$XDG_DATA_DIRS` entry. Skip folders already seen, by device and inode, so links cannot loop.
3. For `.ttf`, `.otf`, `.ttc` and `.otc`: read 4 KiB, the table list, `name` and `OS/2`. Check every offset against the file size. Skip bad files and count them. Do this in slices, so the first text box opens at once.
4. Sort families for the list. Use name 16, else name 1.

**On every change**
1. Check UTF-8 and limits. Split at newlines.
2. Per line, get direction levels from `ui.tokens`. Split into runs where level, script or font changes. The script comes from HarfBuzz's own Unicode functions; marks and punctuation take the script of the letter before them.
3. Choose a face per grapheme: the wanted family, else the last font that worked for this script, else faces whose script bit is set, else all faces. Prefer the same weight and slant, then "Sans". Confirm with the font's own character table for the whole grapheme. Remember the choice, also when nothing is found.
4. Choose the style: a real bold or italic face, else the weight axis, else thicken by 1/24 em [E] or slant by 0.2.
5. Shape each run with script, direction and the text around it, using the `ot` shaper only. Read glyphs and positions once, check counts, and copy them.
6. Collect each different glyph once through the draw callbacks into the point buffer. Callbacks check the limit and set a flag; they never stop the program.
7. Put runs in visual order, lines under each other. Align in the widest line's box, with stock's 5 px margin.
8. Draw with our tile: the same pixels as after commit. The caret comes from glyph clusters.

**On commit:** write the payload, close all fonts, keep the font list. **On repaint and export:** read the payload, scale, fill. No library call.

**Counter:** look up 1 to 3 digits, start at `t+15` px and scale down in one step until the width fits. Stock loops one pixel at a time; the result may differ by less than a pixel.

**Editing details**
- The caret moves by grapheme. Backspace should remove one *code point* in Thai, so a wrong tone mark can be fixed alone. Check this against stock.
- X11 may send old Thai key codes (`0x0DA1` to `0x0DF9`). Adding `0x60` gives the Unicode value. Arabic letters follow the same rule. Without this step Thai keyboards type nothing.

## Failure cases

| Case | What happens |
|---|---|
| HarfBuzz missing or older than 7.0 | Tool disabled with the reason. Everything else works, including digits and toolbar |
| No fonts at all | Same |
| Saved family was removed | Next in the preference list, and the panel shows the family really used |
| No font has the character | Box, and a notice naming the script |
| More than 2,048 faces | First 2,048 kept, with a notice. Folders are read in the order above, so the user's fonts come first |
| Font replaced while open | Package tools rename files, so the open one stays valid. Size and time are checked at each open |
| **Font file shortened while open** | The process is killed, because HarfBuzz maps the file. Rare. Accepted for version one |
| Out of memory in HarfBuzz | Check for its empty objects and `hb_buffer_allocation_successful`; keep the last good picture |

The memory rule: HarfBuzz allocates while text is edited. This exception is already recorded in `critique.md`, point 13. With 4,096 bytes of text it stays below about 100 kB above the loaded library plus open fonts [E].

## Licences

- **Icons:** the README in `data/img/material` and the main README both say Apache-2.0, Google's Material icons. Ship the licence text and say that we changed the format. Some icons (pixelate, for example) are Flameshot's own additions or edits, under the same folder statement.
- **Logo:** Free Art License 1.3, which is copyleft. Keep it as a separate file with its licence, not mixed into the icon table.
- **Letters and digits:** from Noto Sans, SIL Open Font License 1.1. Bundling with software is allowed, and the copyright line, licence notice and licence text must be included. Call our table by a neutral name. The licence FAQ treats a cut-down font as a modified version, so the table itself stays under that licence.
- **Material Symbols** is also Apache-2.0. Not needed.
- **HarfBuzz** is loaded from the system and not shipped.

## Tests

Tools for tests only: Python with uharfbuzz, freetype-py, fontTools.

1. **Shaping:** 3,000 words for each of 15 scripts and fonts. Glyph numbers, positions and outline points equal uharfbuzz *using the same library version*. This tests our splitting and copying, not HarfBuzz.
2. **Picture:** our fill against FreeType at 16 times the size, averaged. Limit 16 of 255, as in `drawing.md`.
3. **Outlines, second opinion:** `text/font` areas against ours for every TrueType glyph.
4. **Thai list by eye:** ที่ นี้ น้ำ ปู่ ปี่ ฟ้า ญู ฐุ กุ้ง เก้า in four Thai fonts. A Thai reader should look once.
5. **Mixed text:** Thai, Arabic, digits and Latin on one line; compare the order with an independent bidi tool.
6. **Font list:** families equal `fc-list` for the same folders. Damaged, empty, looping, unreadable and 3,000-file folders.
7. **Damaged fonts:** 100,000 changed files through the scanner and the shaper, with a time limit.
8. **Limits:** one more than each limit gives the message and no change.
9. **Replay:** a saved text draws the same bytes with all fonts and HarfBuzz removed.
10. **Memory:** private memory back within 32 kB after ten edits in ten fonts. No heap allocation in repaint, export and toolbar.
11. **Constants:** the build tool rewrites the tables and the result must equal the committed file. Icons compared with a separate SVG renderer.

## Open risks

- **Old systems.** Ubuntu 22.04 has HarfBuzz 2.7.4 and Debian 12 has 6.0.0: both too old. Ubuntu 24.04 (8.3.0) and Debian 13 (10.2.0) work. Supporting 6.0 needs an older drawing call as a second path; not measured.
- **`@indirect` has no type check.** A wrong signature corrupts memory. Keep all of them in one file, tested against the header.
- Stock's look depends on Qt's font choice for "Sans" and on its hinting. Our default may be a different font.
- Whether right-to-left text flips left alignment in stock was not checked.
- Unshaped percentages depend on the word lists (wordfreq, PyThaiNLP) and one font per script, except Thai.
- The Blood scanner, fallback order and editor are estimates, not built. The probes cover the library calls, outlines and the scan in C.
- `Private` numbers are from one machine; other systems build HarfBuzz with fewer or more companions.
- macOS needs another way. HarfBuzz is not part of it; CoreText is.
- `text/font` should reach a later Blood release. Until then tests need a copied folder.

## Corrections to earlier notes

- `drawing.md` planned a new C function. `critique.md` point 4 already replaced it, and this review confirms it for whole lines in five scripts.
- `drawing.md` planned on fontconfig and FreeType. Neither is needed.
- Curves: only quadratic ones exist in `raster/` today, not cubic.

## Sources

**Read in source:** Blood `pkg/text/font`, `pkg/ui/linux/text_linux.c`, `pkg/ui/tokens/bidi.blood`, `docs/guide/ffi.md` and `packages.md`; Flameshot `src/tools/text`, `src/tools/circlecount`, `data/img`; HarfBuzz 8.3.0 (`hb-ot-shaper-thai.cc`, `hb-font.cc`, `hb-limits.hh`, fuzzers, [archive](https://github.com/harfbuzz/harfbuzz/archive/refs/tags/8.3.0.tar.gz)); X11 `keysymdef.h`.

**Read through a page summariser:** [Microsoft on Thai fonts](https://learn.microsoft.com/en-us/typography/script-development/thai), [OFL FAQ](https://openfontlicense.org/ofl-faq/), [Material Symbols guide](https://developers.google.com/fonts/docs/material_symbols), [Debian HarfBuzz versions and flaws](https://security-tracker.debian.org/tracker/source-package/harfbuzz), [CVE-2026-113679](https://security-tracker.debian.org/tracker/CVE-2026-113679) and [Red Hat's note](https://access.redhat.com/security/cve/CVE-2026-113679), [CVE-2026-113680](https://app.opencve.io/cve/CVE-2026-113680), [CVE-2026-22693](https://security-tracker.debian.org/tracker/CVE-2026-22693), [CVE-2025-27363](https://security-tracker.debian.org/tracker/CVE-2025-27363), [Ubuntu 22.04 package](https://packages.ubuntu.com/jammy-updates/libharfbuzz0b).

**Could not be read:** the NVD pages (empty here), and the Unicode human-rights texts planned as word source (host blocked).
