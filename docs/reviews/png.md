# PNG encode and decode with fixed memory

## Decision

**Encoder: write our own, an estimated 400 lines.** RGB8 rows, adaptive filters, short hash chains, lazy matching, dynamic Huffman, 32 KiB IDAT chunks. It needs 465,933 bytes.

**Decoder: write our own pull-style inflate and row unfilter.** It needs 238,480 bytes. It refuses Adam7, whose rows arrive out of order.

**Reuse from Blood:** CRC32, Adler32 and the row filter. None allocates. Nothing in Blood streams PNG rows within fixed memory.

A C prototype took 0.17 s on the 4K test; Pillow and ffmpeg decoded every test file exactly. The Blood version does not exist yet, so its speed is unproven.

## What Blood has (source 02c22f35)

| Code | Usable | Problem |
| --- | --- | --- |
| `std.hash.crc32_from`, `adler32_from` | Yes, both resumable | None. 24.9 MB took 2.6 ms and 2.4 ms |
| `image.png.filter_row_hint` | Yes, public, no allocation | Wants RGBA byte order and one output row. 24 ms at 4K |
| deflate's `reverse_bits`, `CL_ORDER`, `LENGTH_BASE`, `DIST_BASE` | Yes | None |
| `deflate_level_with_scratch_into` | No | Always sets the final-block bit, keeps no history between calls. Scratch grows on first use |
| `std.compress.gzip.Decoder` | No | Resumable, but expects gzip trailers, allocates lazily, has no reset |
| `png_unfilter_row` | Reference only | Private, works inside one large buffer |
| `image.png_encode`, `png_decode` | Test oracle only | Whole image in and out, all allocated |
| `pkg/zip`, `pkg/xz` | No | zip uses std's DEFLATE; xz is another format |

## Encoder options

Sizes are bytes, measured on filtered RGB rows. "Text" is the left half of the 4K picture. "Shot" is a 1080p capture found on this machine.

| Option | 4K | Text | Shot | Verdict |
| --- | --- | --- | --- | --- |
| Pillow level 6 (reference) | 4,241,588 | 469,363 | 1,070,669 | |
| **Hash chain, depth 16, lazy, minimum match 6, dynamic (C)** | 4,217,207 | 467,104 | 1,049,578 | Chosen |
| Single-entry hash, depth 1, minimum match 4 (C) | 4,286,571 | 500,361 | 1,164,539 | Little faster, worse size |
| Run-length only (distance 3), dynamic (C) | 6,062,412 | 1,506,886 | 1,121,752 | Loses repeated text and tiles |
| Fixed Huffman (zlib) | not run | 503,729 (dynamic: 443,340) | not run | 14% larger. Tiny blocks only |
| Stored | 24.9 MB | 12.4 MB | 6.2 MB | Only as per-block fallback |
| std level 2, separate 32 KiB pieces (Blood) | 4,338,356 | 532,092 | 1,119,023 | 30 ms, but needs a patched std |
| std level 6, whole buffer (Blood) | 4,172,596 | not run | not run | 110 ms, memory grows with image |

- fpng's own table shows files 25 to 33% larger than lodepng. fdeflate's ultra-fast mode only run-length codes zeros.
- QOI is not PNG; libdeflate needs whole buffers.
- Minimum match 6 is two RGB pixels. On a noisy picture, minimum 4 gave 14.17 MB against 13.39 MB.

**Fallback:** if our Blood encoder misses 0.5 s, vendor std's level 1/2 matcher (MIT) and add a "final" argument.

## Memory, bytes, for width up to 16,384

| Encoder buffer | Bytes |
| --- | --- |
| Window, 2 × 32,768 + 16 padding | 65,552 |
| Hash heads, 16,384 × u16 | 32,768 |
| Chain links, 32,768 × u16 | 65,536 |
| Tokens, 16,384 × u32 | 65,536 |
| Current and previous RGBA rows | 131,072 |
| Filtered row | 65,537 |
| IDAT chunk, 8 + 32,768 + 4 | 32,780 |
| Huffman counts, lengths, codes, sort space | 7,152 |
| **Total** | **465,933** |

Capping width at 8,192 saves 98,304. Halving tokens saves 32,768 and costs 0.2%.

| Decoder buffer | Bytes |
| --- | --- |
| File input | 32,768 |
| Window and output, 65,536 + 320 slack | 65,856 |
| Literal table, 1,332 × u32 (10-bit root) | 5,328 |
| Distance table, 400 × u32 (8-bit root) | 1,600 |
| Code-length table and lengths | 832 |
| One row, 16,384 × 8 bytes | 131,072 |
| Palette | 1,024 |
| **Total** | **238,480** |

zlib's `enough` program gave 1,332 and 400.

## Encoder algorithm

1. Write signature, IHDR (depth 8, colour 2, or 6 when the caller says alpha matters), then zlib bytes `78 01`.
2. Per row: swizzle to RGBA, then call `filter_row_hint` (smallest sum of absolute signed residuals). Use a zero row above row 0.
3. Update Adler over the filtered row and append it to the window in pieces.
4. When the window is full, compress to within 262 bytes of the end, then move the upper 32 KiB down. Subtract 32,768 from every head and link, clamping to "none".
5. At each position hash 6 bytes: `(load64 << 16) * 0x9E3779B185EBCA87 >> 50`. Follow at most 16 links within 32,768 bytes. Stop early at length 64. Maximum length is 258.
6. If the match is under 32, search the next position too: depth 9, or 5 from length 16. If longer, emit one literal and move on.
7. Insert every position a match covers.
8. After 256 misses in a row, emit `min(misses / 256, 8)` extra literals without searching. This cut noise from 0.56 s to 0.18 s at no size cost.
9. A block ends at 16,384 tokens. Take the smallest exact cost of dynamic, fixed and stored. Stored is allowed only if the block is at most 65,535 bytes and still in the window.
10. Limit codes to 15 bits, and code-length codes to 7. Always emit two codes when only one symbol is used.
11. Write bits straight into the IDAT buffer. At 32,768 bytes, write the chunk.
12. Finish with the last block, Adler, final IDAT, IEND. Handle partial writes and EINTR.

## Decoder options

| Option | Verdict |
| --- | --- |
| **Own pull inflate** | Chosen. It pulls bytes across IDAT boundaries, so it never pauses inside a symbol |
| gzip `Decoder` behind a fake header (not tried) | Allocates lazily; cannot cleanly report the end |
| `image.png_decode` | 32 ms at 4K, but memory grows with the image |

Decode until 65,536 bytes are held; one match may enter the slack. Drain to the unfilter, then move the last 32 KiB down. Unfilter over the single row: the old byte is "up", the new byte one pixel back is "left", one saved pixel is "up-left". A row may split anywhere.

Support colour types 0, 2, 3, 4 and 6 at all legal depths, plus tRNS. Reduce 16-bit samples to the high byte, but compare tRNS before reducing.

## Limits and hostile input

- Open non-blocking, require a regular file, never `mmap`: a file truncated under a map kills the process.
- Refuse width or height of 0 or over 16,384, and pixel counts over the caller's reserved image. Use 64-bit arithmetic.
- `expected = height × (1 + row bytes)` is the only output bound. More is Malformed; less is Truncated.
- Check every chunk length against 2^31−1 and the bytes left in the file. Zero-length IDATs are legal. Cap files at 1 GiB.
- Require IHDR first, once, 13 bytes; PLTE before IDAT; consecutive IDATs; no duplicate PLTE or tRNS. Unknown critical chunk: Unsupported. Skip ancillary chunks without decompressing them.
- Check CRC on critical chunks and tRNS. IDAT CRC comes after its rows, so **rows are provisional until `finish` succeeds**.
- zlib: method 8, window code at most 7, header divisible by 31, no dictionary. Verify Adler. Ignore IDAT bytes after it, as the spec advises.
- DEFLATE errors: block type 3, stored length mismatch, more than 286 literal or 30 distance codes, oversubscribed codes, incomplete codes (except a single one-bit distance code, or none if unused), missing symbol 256, repeat with no previous length, repeat past the end, symbols 286/287 or 30/31, distance beyond bytes produced.
- Filter byte over 4: Malformed. Palette index past PLTE: opaque black, as the third edition requires.

libpng's 2025 and 2026 security fixes cluster in palettes, interlacing, format conversion and tRNS/PLTE lifetime, not inflate. So the palette always has 256 entries and conversions write one bounded row.

## Tests

1. Encoder output decoded by libpng, Wuffs and lodepng, pixels compared.
2. Decoder against libpng on PngSuite, including its corrupt files. Interlaced ones must return Unsupported.
3. Widths 1 to 40 and 16,384; flat, noise and text; rows crossing window edges.
4. Same file with IDAT split at every byte, and with short reads.
5. Truncate at every byte; flip every bit of small files. The result must be a named error, or match libpng.
6. Hand-built DEFLATE streams for each error above, compared with zlib.
7. Allocation counter must stay at zero after start.
8. Size gate: at most 3% above libpng level 6 on the corpus. Time gate: 0.5 s at 4K.

The prototype passed sanitizer runs from 1 to 16,384 pixels wide.

## Uncertain

- The 4K picture is synthetic and about 3 MB of its size is random noise. Collect real screenshots.
- I could not reproduce 3.7 MB. Pillow level 6 gives 4,241,588.
- Low-colour pictures lose: on a flat map, filter 0 gave 155,654, we gave 230,627, Pillow 225,134.
- I did not establish whether portals save 16-bit or interlaced files.
- Colour profiles are ignored. RGBA output was not measured.
- Timings come from one shared 2.3 GHz Xeon and vary by about 30%. Without AVX2 the prototype took 0.34 s.

## Sources

**Read (relevant parts):**
- [PNG third edition, editors' source](https://raw.githubusercontent.com/w3c/png/main/index.html): sections 10 to 13
- [libpng filter code](https://raw.githubusercontent.com/pnggroup/libpng/libpng16/pngwutil.c), [libpng CHANGES](https://raw.githubusercontent.com/pnggroup/libpng/libpng16/CHANGES)
- [libdeflate compressor](https://raw.githubusercontent.com/ebiggers/libdeflate/master/lib/deflate_compress.c), [hash table matcher](https://raw.githubusercontent.com/ebiggers/libdeflate/master/lib/ht_matchfinder.h)
- [zlib-ng levels](https://raw.githubusercontent.com/zlib-ng/zlib-ng/develop/deflate.c), [zlib enough.c](https://raw.githubusercontent.com/madler/zlib/master/examples/enough.c)
- [fpng](https://github.com/richgel999/fpng), [fdeflate](https://github.com/image-rs/fdeflate) READMEs; [QOI](https://github.com/phoboslab/qoi) format notes

**Read only as extracts from a fetch tool:** [RFC 1950](https://rfc-editor.org/rfc/rfc1950.html), [RFC 1951](https://rfc-editor.org/rfc/rfc1951), [OptiPNG on filtering](https://optipng.sourceforge.net/pngtech/better-filtering.html), [libpng advisory, November 2025](https://openwall.com/lists/oss-security/2025/11/22/1), [zlib CVE-2018-25032 thread](https://www.openwall.com/lists/oss-security/2022/03/26/1)

**Seen only in search results:** [CVE-2022-37434](https://osv.dev/vulnerability/CVE-2022-37434), [PngSuite](https://libpng.org/pub/png/pngsuite.html)
