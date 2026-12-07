# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Fork of `libisyntax` (https://github.com/dregula/libisyntax, upstream by Pieter Valkema), the core decoder behind the SlideScape whole-slide-image viewer. It reads Philips iSyntax files. In this fork the library is used as a **reference implementation for studying the iSyntax format**, not only as a decoder.

## Goals of this fork (read this first)

The owner wants to understand, at the bit level:

1. The iSyntax file format and its XML header (called the **FIC header** in this project).
2. The reversible 5/3 (LeGall) wavelet and the IDWT convolution.
3. Hulsken compression of wavelet coefficients (Huffman + zero-run RLE over bitplanes).
4. How the FIC header's **Quantizer** and **Deadzone** parameters show up in the coefficient bitplanes, before Hulsken compression.

Prefer explaining and annotating over refactoring. Do not change decoder behavior unless asked: the regression tests compare decoded pixels against known output.

### Path convention

The parent folder of this repository (the one that holds `libisyntax/`, `iSyntax_DICOM_Conversion_2026/` (review material for the team, including `example_isyntax_files/`), `example_FIC_files_truncated_of_B64/`, `c_decoder_output/` and `third_party_documentation/`) is written as `$SOURCEROOT` in this repository. Each developer sets that environment variable outside the repository (it is deliberately not committed). Relative paths such as `../iSyntax_DICOM_Conversion_2026/example_isyntax_files/` also work from the repo root.

### Companion material (outside this repo)

| Path | Contents |
|---|---|
| `../third_party_documentation/` | Specs and papers: Philips iSyntax format PDF (+ markdown conversion), Hulsken 2016 paper, Hulsken patent US20180255321A1, webinar slides, and earlier `*_Claude.md` notes (YCoCg-R→RCT, codeblock ordering, JPEG2000/DICOM/OME transcoding comparisons). Check these before re-deriving anything. |
| `../example_FIC_files_truncated_of_B64/` | Extracted XML headers: `1.fic 2.fic 4.fic 9.fic 10.fic PAS.fic`. **Truncated of all base64 elements** (so `DICOM_ICCPROFILE`, the block header tables and the label/macro data are empty here; the real `.isyntax` headers carry the ICC profiles). |
| `../iSyntax_DICOM_Conversion_2026/example_isyntax_files/` | `1.isyntax`: one complete real file (88.9 MB, data model v1, same scan as `1.fic`). |
| `../example_ISYNTAX_files/` (capitalised on purpose) | Local WSL copies of example `.isyntax` files, chosen per stain from the Box/DpsBulk collection so that `/mnt/Box` need not be mounted. Currently `1.isyntax`; H&E, PAS-type special stains and immunostain (DAB) examples are to be added. |

More specs and FIC samples are expected later. The `.fic` files are plain XML text, so use `grep -a`.

## Key finding: the library never uses Quantizer/Deadzone

- the header parser in `isyntax_open` (the `case 0x1019`..`0x101C` branches) handles `DP_WAVELET_QUANTIZER_SETTINGS_PER_COLOR` (0x1019), `..._PER_LEVEL` (0x101A), `DP_WAVELET_QUANTIZER` (0x101B) and `DP_WAVELET_DEADZONE` (0x101C) as **empty `{} break;` stubs**. The values are not stored anywhere.
- The decode path has **no dequantization step**. Coefficients go: bitplanes → `i16` → signed-magnitude to two's-complement → IDWT, with no scale factor or deadzone reconstruction offset.
- **Resolved by Philips' own encoder** (`CompressionCodeSamples/quantanddeadzone.m`, see [Philips_Compression_Code_Samples_Claude.md](docs/Philips_Compression_Code_Samples_Claude.md) section 3): the encoder zeroes coefficients with `abs(c) <= deadzone`, then truncates the rest toward zero to a multiple of `2^Quantizer`. Nothing is divided, so the decoder needs no dequantization. Effect on the bitplanes: the lowest `Quantizer` magnitude planes are always empty and never stored, and small values never occur. LL is never quantized, and neither are levels beyond the table.
- The spec's "greater or equal" deadzone wording is **wrong** (the code uses `<=`).
- `Quality=2` in the derivation string is Philips' "Q2" parameter set, and the sample FIC values are exactly that set. Column 1 of the Philips matrices is Y, column 2 is Co and Cg. Header level 0 is the first (finest) DWT level, i.e. scale 0 in this code.
- **Verified on real data** ([Example_iSyntax_File_Claude.md](docs/Example_iSyntax_File_Claude.md)): in `iSyntax_DICOM_Conversion_2026/example_isyntax_files/1.isyntax` (88.9 MB, interface 5.0 = the v1 export of the same scan as `1.fic`), all 33,867 codeblocks decode, and **none** has a forced-clear mask bit set (v1 numbering: Y level 0 bit 1 clear; chroma level 0 bits 1-4; chroma level 1 bits 1-2). The smallest nonzero coefficient equals the deadzone (2, 16, 8).

### What the sample headers contain (all 6 files are identical here)

`DERIVATION_DESCRIPTION = "PHILIPS UFS V1.8.6614 | Quality=2 | DWT=1 | Compressor=16"`, `LOSSY_IMAGE_COMPRESSION_RATIO=15`, method `PHILIPS_DP_1_0`. Block compression method is 16, which means Hulsken **compressor v1**.

Nesting (inside the WSI `DPScannedImage`, after `DP_COLOR_MANAGEMENT`; there is no `DPImagePostProcessing` wrapper in these samples): `DP_WAVELET_QUANTIZER_SETTINGS_PER_COLOR[]` → `DP_WAVELET_QUANTIZER_SETTINGS_PER_LEVEL[]` → `{QUANTIZER, DEADZONE}`. Observed (Quantizer, Deadzone) pairs:

```
group A: (1,2) (0,0)
group B: (4,16) (2,8) (0,0)
```

Resolved by the spec (Tables 11-12): group A is **Y**, group B is **Co and Cg**; entries are per level, level 0 first; quantizer means "rounded to 2^Q" and deadzone means small coefficients are zeroed. Details, and block-size evidence that supports this, are in [Example_FIC_Files_Claude.md](docs/Example_FIC_Files_Claude.md) section 6.

Still open:
- Group B (chroma) has 3 header entries but Philips' Q2 matrices have only 2 rows. The third `(0,0)` entry changes nothing in the data; why it is listed is unknown.
- `grep -a -A1 'Element="0x101[bc]"' *.fic` extracts the values.

## Build / run

Two build systems (keep both working): CMake and Meson. Output binaries land in the repo root (CMake) or `builddir/` (Meson).

```bash
# Meson (a configured ./builddir exists)
meson setup builddir         # first time; add -Dtests=true for tests
ninja -C builddir
meson test -C builddir          # needs a test slide, see test/fetch.py
meson test -C builddir regression_example_tile_3_5_10_pixel_check   # single test
# Other test names: smoke_example_runs_no_args, smoke_example_runs_with_test_slide_showing_levels, smoke_thread_test
# The slide (testslide.isyntax, from Zenodo) is downloaded at build time by a custom_target when -Dtests=true.

# CMake
cmake -B cmake-build -DCMAKE_BUILD_TYPE=Release && cmake --build cmake-build
# Debug + sanitizers: -DCMAKE_BUILD_TYPE=Debug -DENABLE_MEMORY_CHECK=ON
```

Targets: `libisyntax` (shared lib), `isyntax_example` (tile/region dump, PNG), `isyntax-to-tiff` (needs libtiff), `isyntax-dirwalk`, `thread_test`.

Notes:
- **The two build systems select different code paths (measured, see docs/Example_iSyntax_File_Claude.md §9.1 and `builddir/compile_commands.json`).** CMake adds `-march=native`, so on this machine (ssse3 + avx2) `__SSSE3__` is defined and the YCoCg->RGB conversion runs the **SIMD floor (`>>1`)** path. The Meson build adds **no `-march` flag on x86** (only on Apple Silicon): the existing `builddir/` was compiled with plain `-O3`, only `__SSE2__` is defined, and the conversion runs the **scalar truncating (`/2`)** path. The wavelet lifting is integer and bit-exact in every variant, but the two colour paths give different RGB for about 64% of the pixels of the real file (R and B by up to 2 levels, G by up to 1). **Always record which build produced a decoder output.** To get the SIMD path from Meson use `meson setup build-ssse3 -Dc_args=-mssse3`.
- CMake also changes `VREG_INT_COUNT` (AVX2/SSE lifting paths) and uses NEON on Apple Silicon.
- `.gitignore` excludes `*.json *.xml *.isyntax build/ builddir/ cmake-build*/ .claude/ reconfigure/ .idea/ release/` (plus `*.exe *.dll *.app/* *.desktop *.ini`). A `.json` or `.xml` file you add will be silently ignored, so use `git add -f` if it must be tracked.
- There is no real `.isyntax` test data in the repo. `test/fetch.py` downloads it and `test/expected_output/` holds the references. One real file is available outside the repo: `$SOURCEROOT/iSyntax_DICOM_Conversion_2026/example_isyntax_files/1.isyntax` (v1 data model, same scan as `1.fic`). Read-only Python analysis tools for such files are in `tools/v1_analysis/` (plus `tools/run_c_decoder.sh`, see "Running the C decoder" below); they include an independent numpy reconstruction of the full image (needs the repo's `.venv`, Python 3.14 + numpy).

## Running the C decoder

Claude's sessions cannot execute compiled binaries: **the user runs the C decoder in a terminal** (`tools/run_c_decoder.sh <meson-default|meson-ssse3|cmake-native> [file]`), stores output under `$SOURCEROOT/c_decoder_output/<timestamp>_<variant>_<file>/` (with `RUN.txt` recording build variant and flags), and tells Claude the run folder. Claude then compares it with the numpy reconstruction via `.venv/bin/python3 -I tools/v1_analysis/compare_c_tiles.py <run_folder> ../c_decoder_output/reference_numpy`. Never edit the input or the decoder to produce output. Full procedure, tile list and measured results: [docs/Running_C_Decoder_Claude.md](docs/Running_C_Decoder_Claude.md).

## Source map (`src/`)

**Line numbers.** This file refers to functions, not line numbers. `src/isyntax/*.c` and `isyntax.h` carry detailed explanatory comments (comments only; code identical to commit `92471db`, see the identity check under Conventions). The companion `docs/*.md` files may still cite `isyntax.c:NNNN` from commit `92471db`: view those with `git show 92471db:src/isyntax/isyntax.c | sed -n 2551,2560p`. In the working tree search for the function name (the Hulsken description sits above `isyntax_hulsken_decompress`, format and geometry notes at the top of `isyntax.h`).

| File | Role |
|---|---|
| `libisyntax.h/.c` | Public C API: open, level/tile queries, `libisyntax_tile_read`, `read_region`, label/macro images, metadata getters, cache. |
| `isyntax/isyntax.h` | All core structs and the header enums. **Read first.** |
| `isyntax/isyntax.c` (3.7k lines) | XML header parsing, Hulsken decoder, IDWT tile driver, YCoCg→RGB, `isyntax_open`. |
| `isyntax/isyntax_dwt.c` | 5/3 inverse lifting, adapted from OpenJPEG (BSD-2). **`#include`d into `isyntax.c`**, not compiled separately. |
| `isyntax/isyntax_reader.c` | Cache-backed tile reading, used by `libisyntax.c`. |
| `isyntax/isyntax_streamer.c` | Legacy SlideScape threaded streaming. **Not in either build**. Useful as documentation of chunk and prefetch logic. |
| `platform/`, `utils/`, `third_party/` | Threads/work queue, arenas, SIMD intrinsics, block allocator; `yxml` (XML), `stb_*`, `ltalloc`. |

## File format as implemented

```
XML header (FIC) | EOT "\r\n\x04" | [Seektable] | Codeblocks
```

- `isyntax_open` reads 1 MB chunks and scans for `\x04` to find the end of the XML. The XML is parsed incrementally with `yxml`.
- Data model version: `<100` is iSyntax v1 (block header table, `UFS_IMAGE_BLOCK_HEADER_TABLE` 0x2014, base64 DICOM-tagged records; this is the only layout Philips' Python/MATLAB samples understand). `>=100` is v2 (cluster header templates, cluster header table 0x201f, valid-data envelopes), which is documented only by this repo's C code and the sample FICs. All six sample FICs are 100.4. The one real file, `iSyntax_DICOM_Conversion_2026/example_isyntax_files/1.isyntax`, is v1 (5.0); its seektable and the v2 table of `1.fic` agree on all 33,867 blocks.
- Image types in one file: `MACROIMAGE`, `LABELIMAGE` (base64 JPEG) and `WSI` (wavelet pyramid).
- Dimensions are 5-D: `x, y, color(Y/Co/Cg), scale(0-8), waveletcoeff(LL/LH/HL/HH)`. A block header template gives a codeblock's `block_width/height` (128), `color`, `scale`, and `waveletcoeff` (1 = LL; 3 = HL+LH+HH).
- `PER_LEVEL_PADDING = 3`. Level-0 padding is `(3 << level_count) - 3` per side. Image width is padded width minus 2×padding (`isyntax_open`, the `level_count` / `max_scale` assignment).
- **Codeblock** = one color × scale × tile position. A `coefficient==1` block carries 3 subbands (H); `coefficient==0` is the LL block, which exists only at the top scales. Codeblocks are grouped in **chunks** spanning up to 3 scales (e.g. levels 6,7,8). See the example codeblock-order table (search "Example codeblock order"). Blocks of size ≤ 8 bytes are empty and decode to zeros.
- Color is **YCoCg** (Y, Co, Cg). Reconstruction is `ycocg_to_rgb` (scalar) and its SIMD counterparts.
- `UFS_IMAGE_BLOCK_COMPRESSION_METHOD` (0x200F): 16 → compressor v1, 19 → v2 (`isyntax_open`, `case 0x200F`).

## Hulsken decoder: `isyntax_hulsken_decompress`

Per-codeblock pipeline, all little-endian and LSB-first:

1. **Header**
   - v1: `u32 serialized_length`, `u8 zerorun_symbol`, `u8 zero_counter_bits`.
   - v2: 1 or 3 `u16` **bitmasks** (one per coefficient), then the same two bytes, then a **bitplane seektable** (`log2(len)+5` bits per pointer). The serialized length is derived as `popcount(masks) × w·h/8`.
2. **Huffman table**: serialized tree, where bit 0 = descend and bit 1 = leaf followed by an 8-bit symbol. Codes are read LSB-first. Decoding uses an 11-bit fast table plus a slow path for longer codes.
3. **Huffman + zero-run RLE** decode to a byte buffer that is the concatenation of **bitplanes** (`w·h/8` bytes each, 1 bit per coefficient).
   - The `zerorun_symbol` is followed by a `zero_counter_bits` counter.
   - Counter 0 means an escaped literal symbol.
   - Consecutive zero-run symbols concatenate their counters into a wider count.
   - v2 stores count−1.
4. **Bitmask**: bit `i` says whether bitplane `i` of that coefficient is present at all. Absent planes are all-zero and are not stored. In v1 the masks are at the end of the decompressed data when planes are missing. In v2 they are in the header.
   - v1 plane order per coefficient: `bit0 = sign`, then LSB→MSB (`shift = i-1`).
   - v2 plane order: sign, then MSB→LSB, interleaved across the coefficients (`shift = 15-i`).
5. **Unpack** bitplanes into `u16` words (SIMD bit-spread, the `0x8040201008040201` multiply in `isyntax_hulsken_decompress`), reorder 16 consecutive values into 4×4 areas then raster rows (the "Reshuffle 4x2 snake-order" loop). Each bitplane byte is one 4×2 area (the webinar's "symbol"), so 16 consecutive values (two bytes) form a 4×4 area. The "snake" order is not visible in the code, which copies rows without reversing them. See docs/Third_Party_Documentation.md section 2.4, then convert **sign-magnitude → two's complement** (bit 15 = sign).

Output is `coeff_count × w × h` `i16` values. In `coeff_h`, order is HL, LH, HH (offsets 0, +stride, +2·stride).

**This stage (4, plus the sign-magnitude form) is where quantization and deadzone must be visible**: which bitplanes are present, and how sparse the high planes are.

## Wavelet / IDWT path

- `icoeff_t` is `i16` (`DWT_COEFF_BITS 16`). Lifting is integer reversible 5/3, as in JPEG 2000:
  `s[n] = even − ((d[n-1]+d[n]+2) >> 2)`, then `odd' = d[n] + ((s[n]+s[n+1]) >> 1)`.
  Boundary cases use symmetric extension (see `isyntax_dwt.c` `cas0/cas1`).
- iSyntax always uses `cas = 1`: the low band is at odd positions, which differs from the usual JPEG 2000 tile layout. SIMD processes 8 columns (SSE2) or 16 (AVX2) at once for 16-bit.
- `isyntax_idwt` takes a `2Q×2Q` buffer laid out as `LL | HL / LH | HH`. It runs rows first, then columns.
- `isyntax_idwt_tile_for_color_channel` builds that buffer for one tile and one color:
  - Quadrant size is `block + 4 + 4` (`ISYNTAX_IDWT_PAD_L/R`). Margins are copied from the **8 neighboring tiles**, which is why neighbor tiles must be loaded.
  - Missing H coefficients are filled with a zero "black" block. Missing LL is filled with a constant.
  - The valid output starts at pixel `ISYNTAX_IDWT_FIRST_VALID_PIXEL = 7`. The result is a `2·block` tile (256 px for 128 blocks).
  - Each IDWT output is split into 4 child tiles (search `child_top_right`). These become the **LL input of the next finer scale**. Scale 0 is full resolution and the pyramid is built top-down from `max_scale`.
- Quirks to keep in mind:
  - After the IDWT, the **Y channel is converted to an absolute value** (`signed_magnitude_to_absolute_value_16_block`). Co and Cg stay signed. Measured on the real file ([Example_iSyntax_File_Claude.md](docs/Example_iSyntax_File_Claude.md) §9): Y never goes negative (range 48 to 257), so this step changes nothing on that slide.
  - The scalar `ycocg_to_rgb` uses `/2` (truncation) and clamps only at the top (`ATMOST(255, ...)`); the SIMD paths use `>>1` (floor) and saturate both ends. **Measured on the real file: 64.5% of pixels differ between the two roundings (R and B by 0-2 levels, G by 0-1)**, so which path runs decides most pixels. No pixel went below 0 on that slide, so the missing lower clamp did not matter there. See [Example_iSyntax_File_Claude.md](docs/Example_iSyntax_File_Claude.md) §9.1.

## Companion documents

All project markdown except this file lives in [docs/](docs/) (including `docs/README.md`, the upstream README). Relative links inside `docs/` point to `../CLAUDE.md`.

- [Example_iSyntax_File_Claude.md](docs/Example_iSyntax_File_Claude.md): analysis of the one real file: byte layout and chunk order, bitplane statistics, the Quantizer/Deadzone check on every codeblock, and an independent full-image reconstruction (clean, no tile seams).
- [Example_FIC_Files_Claude.md](docs/Example_FIC_Files_Claude.md): analysis of the six sample headers, including quantizer/deadzone evidence.
- [Philips_Compression_Code_Samples_Claude.md](docs/Philips_Compression_Code_Samples_Claude.md): review of Philips' MATLAB encoder/decoder (`/mnt/d/Whole_Slide/iSyntax_Reference_Implementation/CompressionCodeSamples`, outside the repo; all three Philips sample folders are now reviewed). It is the bit-level reference for Hulsken, quantization and the wavelet geometry.
- [Image_Format_Code_Samples_Claude.md](docs/Image_Format_Code_Samples_Claude.md): review of Philips' Python and MATLAB for reading the file (`/mnt/d/Whole_Slide/iSyntax_Reference_Implementation/ImageFormatCodeSamples`). It covers the v1 layout only and cannot read the v2 sample headers past the metadata step. The C code's block-ID logic is a port of it.
- [Viewing_Code_Samples_Claude.md](docs/Viewing_Code_Samples_Claude.md): review of Philips' CLAHE and sharpening reference (display post-processing; not decoding). libisyntax does none of it. All its constants are hard-coded: 40 px regions, 256 bins, clip limit 7 per bin, sharpening gain 2.0 halved per level.
- [Third_Party_Documentation.md](docs/Third_Party_Documentation.md): review of the Philips specs, papers and earlier AI notes, with discrepancies and gaps. Read its section 5 for known issues in this code (swapped arguments in `isyntax_is_parent_tile_missing`, scalar YCoCg path rounding and clamping).
- [Review_Decisions.md](docs/Review_Decisions.md): the owner's decisions and visual review findings (SlideScape A/B testing, ICC profiles, tile omission; decided: no CLAHE or sharpening anywhere in the transcoding pipeline).

## Conventions

- C11, 4-space/tab mix as in the existing files. Keep upstream code style and the original copyright headers (Valkema, OpenJPEG BSD-2, stb, yxml).
- When adding analysis code (dump bitplanes, histogram bitmasks, print FIC quantizer values), put it in a **new example/tool file** and leave the decoder untouched. `isyntax_hulsken_decompress` has commented-out `dump_block` hooks you can mimic.
- Debug aids already present: `ISYNTAX_WANT_DEBUG_OUTPUT_PNG` (writes IDWT steps as PNG) and `DEBUG_OUTPUT_IDWT_STEPS_AS_PNG`.
- Mark claims as **verified in code**, **from spec**, or **hypothesis**. Cite `file:line` and the spec section.
- Source comments in `src/isyntax/` follow the same rule: facts measured on the real file are tagged as such, and nothing in them changes behaviour. When you add comments, re-run the identity check: `git show HEAD:src/isyntax/isyntax.c | gcc -fpreprocessed -dD -E -P -x c - | sed '/^\s*$/d' | cmp - <(gcc -fpreprocessed -dD -E -P -x c src/isyntax/isyntax.c | sed '/^\s*$/d')` (comments-only changes print nothing).
