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

## Hard rules

- **Never write into `../DpsBulk`** (a symlink to the Box research collection; also denied in settings). Read only.
- **No CLAHE, sharpening or similar adjustment anywhere in the transcoding pipeline** (owner decision, see [Review_Decisions.md](docs/Review_Decisions.md)).
- **Cytology slides never get tile omission.** Cytology is a slide type, independent of stain; never infer it from stain.
- **Always record which build produced a decoder output** (Meson and CMake give different pixels, see below).
- Mark claims as **verified in code**, **from spec**, or **hypothesis**. Cite function names (or `file:line` plus commit) and the spec section.
- New analysis code goes in a **new example/tool file** (`tools/`), never into the decoder.

### Path convention

The parent folder of this repository (it holds `libisyntax/`, `iSyntax_DICOM_Conversion_2026/`, `example_FIC_files_truncated_of_B64/`, `example_ISYNTAX_files/`, `c_decoder_output/`, `third_party_documentation/`, and `DpsBulk`) is written as `$SOURCEROOT`. Each developer sets that environment variable outside the repository (it is deliberately not committed). Relative paths such as `../iSyntax_DICOM_Conversion_2026/example_isyntax_files/` also work from the repo root. `DpsBulk` and `iSyntax_DICOM_Conversion_2026` are symlinks to bind mounts under `/srv/box_view/` (`Bulk` read-only, `iSyntax_DICOM_Conversion_2026` writable); the rest of Box is deliberately unreachable and `/mnt/Box` no longer exists (see [docs/WSL_Box_Mounts_Claude.md](docs/WSL_Box_Mounts_Claude.md)). Box is a 9p/drvfs mount: **the first read of a file can stall for about 30 s**; time-outs there are not decoder failures.

### Companion material (outside this repo)

| Path | Contents |
|---|---|
| `../third_party_documentation/` | Philips iSyntax format PDF (+ markdown), Hulsken 2016 paper, patent US20180255321A1, webinar slides, earlier `*_Claude.md` notes. Check before re-deriving anything. |
| `../example_FIC_files_truncated_of_B64/` | `1.fic 2.fic 4.fic 9.fic 10.fic PAS.fic`: XML headers **without any base64** (no ICC profile, block tables, label/macro). Plain text, use `grep -a`. |
| `../iSyntax_DICOM_Conversion_2026/example_isyntax_files/` | `1.isyntax`: one complete real file (88.9 MB, data model v1, same scan as `1.fic`). |
| `../example_ISYNTAX_files/` (capitalised on purpose) | Local WSL copies of example `.isyntax` files per stain (a small local test set; Box access is not needed). Currently 49 files (79 GB): 20 H&E, 20 DAB, 8 Wright-Giemsa smears (cytology), and `1.isyntax` (PAS, v1); no special stains exist in DpsBulk. Only `1.isyntax` has been analysed. Full list: [docs/Example_ISYNTAX_Files_Claude.md](docs/Example_ISYNTAX_Files_Claude.md). |

## Key finding (summary): the library never uses Quantizer/Deadzone

The header parser stores nothing for them and the decoder has no dequantization step. Philips' encoder zeroes `abs(c) <= deadzone` and truncates the rest toward zero to a multiple of `2^Quantizer`, so the lowest `Quantizer` bitplanes are simply empty. Verified on the real file. Evidence, header nesting, the observed (Quantizer, Deadzone) pairs and open questions: [docs/Quantizer_Deadzone_Claude.md](docs/Quantizer_Deadzone_Claude.md). Read it before touching anything quantization-related.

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

Targets: `libisyntax` (shared lib), `isyntax_example` (tile/region dump, PNG, `label`/`macro` JPEG), `isyntax-to-tiff` (needs libtiff), `isyntax-dirwalk`, `thread_test`.

- **The two build systems give different pixels.** CMake (`-march=native`) defines `__SSSE3__` and runs the SIMD floor (`>>1`) YCoCg->RGB path; the Meson `builddir/` has no `-march` on x86 and runs the scalar truncating (`/2`) path. About 64% of the real file's pixels differ (by 0-2 levels). For the SIMD path from Meson: `meson setup build-ssse3 -Dc_args=-mssse3`. Details and measurements: [docs/Wavelet_IDWT_Claude.md](docs/Wavelet_IDWT_Claude.md).
- `.gitignore` excludes `*.json *.xml *.isyntax build/ builddir/ cmake-build*/ .claude/ reconfigure/ .idea/ release/` (plus `*.exe *.dll *.app/* *.desktop *.ini`). A `.json` or `.xml` file you add is silently ignored: use `git add -f` if it must be tracked.
- No real `.isyntax` test data is in the repo (`test/fetch.py` downloads it; `test/expected_output/` holds references). Read-only Python analysis tools for the one real v1 file are in `tools/v1_analysis/` (independent numpy reconstruction; needs the repo's `.venv`, Python 3.14 + numpy; run with `-I`).

## Running the C decoder

In some earlier sessions the permission system blocked Claude from executing compiled binaries; on 2026-12-07 a session ran `isyntax_example` fine. **Try it; if blocked, do not work around it: the user runs** `tools/run_c_decoder.sh <meson-default|meson-ssse3|cmake-native> [file]`, which stores output under `$SOURCEROOT/c_decoder_output/<timestamp>_<variant>_<file>/` (with `RUN.txt` recording build variant and flags), and tells Claude the run folder. Compare with the numpy reconstruction via `.venv/bin/python3 -I tools/v1_analysis/compare_c_tiles.py <run_folder> ../c_decoder_output/reference_numpy`. Never edit the input or the decoder to produce output. Full procedure and measured results: [docs/Running_C_Decoder_Claude.md](docs/Running_C_Decoder_Claude.md).

## Stain survey of DpsBulk (stopgap for choosing example files)

Goal: pick H&E, special-stain and DAB examples from the 400 top-level `../DpsBulk/*.isyntax` to copy into `../example_ISYNTAX_files`. Research slides carry no stain on the label; stain is a first-sort **colour family** of the macro image only (production will use metadata + label OCR). Tools in `tools/macro_survey/`: `raw_macro.py` (macro JPEG from the XML header only, byte-identical to libisyntax, reads about 1 MB), `bench_extract.py` (timing, resumable), `classify_macro.py` (v1: colour families and contact sheets, whole image), `classify_v2.py` (v2: looks only inside the red scan-area rectangles, masks pen ink, W-G smears by pink-film rule, H&E vs DAB by logistic regression; 95.7% leave-one-out against the owner's labels in `ground_truth.csv`, built by `ground_truth.py`), `copy_selection.py` (copy a chosen list from DpsBulk with size check and `MANIFEST.csv`), `run_overnight.sh` (runs the benchmark and v1; resumable). The collection has no special stains except W-G smears. Output: `$SOURCEROOT/iSyntax_DICOM_Conversion_2026/macro_stain_survey_full/` (`timings.csv`, `macro_raw/`, `colour_survey/`, `DONE`). Warm-cache raw extraction is about 2x faster than libisyntax; cold times are dominated by Box.

## Source map (`src/`)

**Line numbers.** This file refers to functions, not line numbers. `src/isyntax/*.c` and `isyntax.h` carry detailed explanatory comments (comments only; code identical to commit `92471db`, see the identity check under Conventions). The companion `docs/*.md` may still cite `isyntax.c:NNNN` from commit `92471db`: view those with `git show 92471db:src/isyntax/isyntax.c | sed -n 2551,2560p`. In the working tree search for the function name.

| File | Role |
|---|---|
| `libisyntax.h/.c` | Public C API: open, level/tile queries, `libisyntax_tile_read`, `read_region`, label/macro images, metadata getters, cache. |
| `isyntax/isyntax.h` | All core structs and the header enums. **Read first.** Format and geometry notes sit at its top. |
| `isyntax/isyntax.c` (3.7k lines) | XML header parsing, Hulsken decoder, IDWT tile driver, YCoCg→RGB, `isyntax_open`. |
| `isyntax/isyntax_dwt.c` | 5/3 inverse lifting, adapted from OpenJPEG (BSD-2). **`#include`d into `isyntax.c`**, not compiled separately. |
| `isyntax/isyntax_reader.c` | Cache-backed tile reading, used by `libisyntax.c`. |
| `isyntax/isyntax_streamer.c` | Legacy SlideScape threaded streaming. **Not in either build**; documentation of chunk and prefetch logic. |
| `platform/`, `utils/`, `third_party/` | Threads/work queue, arenas, SIMD intrinsics, block allocator; `yxml`, `stb_*`, `ltalloc`. |

## File format as implemented

```
XML header (FIC) | EOT "\r\n\x04" | [Seektable] | Codeblocks
```

- `isyntax_open` reads 1 MB chunks and scans for `\x04` to find the end of the XML (parsed incrementally with `yxml`).
- Data model version: `<100` is iSyntax v1 (block header table `UFS_IMAGE_BLOCK_HEADER_TABLE` 0x2014; the only layout Philips' samples understand). `>=100` is v2 (cluster header templates, table 0x201f, valid-data envelopes), documented only by this repo's C code and the sample FICs (all 100.4). The real file `1.isyntax` is v1 (5.0); its seektable and the v2 table of `1.fic` agree on all 33,867 blocks.
- Image types in one file: `MACROIMAGE`, `LABELIMAGE` (base64 JPEG in `PIM_DP_IMAGE_DATA`, group 0x301D element 0x1005) and `WSI` (wavelet pyramid).
- Dimensions are 5-D: `x, y, color(Y/Co/Cg), scale(0-8), waveletcoeff(LL/LH/HL/HH)`. A block header template gives `block_width/height` (128), `color`, `scale`, `waveletcoeff` (1 = LL; 3 = HL+LH+HH).
- `PER_LEVEL_PADDING = 3`; level-0 padding is `(3 << level_count) - 3` per side; image width is padded width minus 2×padding.
- **Codeblock** = one color × scale × tile position. `coefficient==1` carries 3 subbands (H); `coefficient==0` is LL, only at the top scales. Codeblocks are grouped in **chunks** of up to 3 scales (search "Example codeblock order"). Blocks of size ≤ 8 bytes are empty (zeros).
- Color is **YCoCg**; `UFS_IMAGE_BLOCK_COMPRESSION_METHOD` (0x200F): 16 → Hulsken compressor v1, 19 → v2.

## Decoder internals (read the doc before editing the function)

- **Hulsken decoding** (`isyntax_hulsken_decompress`): Huffman + zero-run RLE → bitplanes → bitmask → unpack → sign-magnitude to two's complement. Where quantization/deadzone become visible. See [docs/Hulsken_Decoder_Claude.md](docs/Hulsken_Decoder_Claude.md).
- **Wavelet / IDWT** (`isyntax_idwt`, `isyntax_idwt_tile_for_color_channel`): integer 5/3 lifting, always `cas = 1`, rows then columns, 8 neighbour tiles needed, scale 0 = full resolution. Quirks: Y is made absolute after the IDWT; scalar vs SIMD YCoCg rounding. See [docs/Wavelet_IDWT_Claude.md](docs/Wavelet_IDWT_Claude.md).

## Companion documents (all in [docs/](docs/); links inside point to `../CLAUDE.md`)

| Document | Read when |
|---|---|
| [Quantizer_Deadzone_Claude.md](docs/Quantizer_Deadzone_Claude.md) | anything about Quantizer/Deadzone, sample FIC headers |
| [Hulsken_Decoder_Claude.md](docs/Hulsken_Decoder_Claude.md) | touching or studying the codeblock decoder |
| [Wavelet_IDWT_Claude.md](docs/Wavelet_IDWT_Claude.md) | IDWT, colour conversion, Meson vs CMake pixel differences |
| [Running_C_Decoder_Claude.md](docs/Running_C_Decoder_Claude.md) | producing or comparing decoder output |
| [Example_iSyntax_File_Claude.md](docs/Example_iSyntax_File_Claude.md) | facts measured on the one real file (byte layout, bitplane statistics, numpy reconstruction) |
| [Example_ISYNTAX_Files_Claude.md](docs/Example_ISYNTAX_Files_Claude.md) | choosing a local test slide by stain (the 49 files in `../example_ISYNTAX_files`) |
| [Example_FIC_Files_Claude.md](docs/Example_FIC_Files_Claude.md) | the six sample headers, quantizer/deadzone evidence |
| [Philips_Compression_Code_Samples_Claude.md](docs/Philips_Compression_Code_Samples_Claude.md) | Philips' MATLAB encoder/decoder: bit-level reference for Hulsken, quantization, wavelet geometry |
| [Image_Format_Code_Samples_Claude.md](docs/Image_Format_Code_Samples_Claude.md) | Philips' reader samples (v1 layout only; the C block-ID logic is a port) |
| [CLAHE_Sharpening_Claude.md](docs/CLAHE_Sharpening_Claude.md) | Philips CLAHE/sharpening reference (display only; libisyntax does none of it) |
| [Colour_Spaces_Claude.md](docs/Colour_Spaces_Claude.md) | YCoCg variants (C scalar/SIMD, Philips `.m`), luma-only effect, colour matching |
| [Third_Party_Documentation.md](docs/Third_Party_Documentation.md) | specs/papers review; section 5 lists known issues in this code |
| [Review_Decisions.md](docs/Review_Decisions.md) | owner's decisions and visual review findings |

## Conventions

- C11, 4-space/tab mix as in the existing files. Keep upstream code style and the original copyright headers (Valkema, OpenJPEG BSD-2, stb, yxml).
- `isyntax_hulsken_decompress` has commented-out `dump_block` hooks you can mimic. Debug aids: `ISYNTAX_WANT_DEBUG_OUTPUT_PNG`, `DEBUG_OUTPUT_IDWT_STEPS_AS_PNG`.
- Source comments in `src/isyntax/` tag facts measured on the real file and never change behaviour. After adding comments, re-run the identity check: `git show HEAD:src/isyntax/isyntax.c | gcc -fpreprocessed -dD -E -P -x c - | sed '/^\s*$/d' | cmp - <(gcc -fpreprocessed -dD -E -P -x c src/isyntax/isyntax.c | sed '/^\s*$/d')` (comments-only changes print nothing).
