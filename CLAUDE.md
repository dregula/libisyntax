# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Fork of `libisyntax` (https://github.com/dregula/libisyntax, upstream by Pieter Valkema), the core decoder behind the SlideScape whole-slide-image viewer. It reads Philips iSyntax files. In this fork the library is used as a **reference implementation for studying the iSyntax format**, not only as a decoder.

## Start-up reminder: Kakadu SDK (suspended work)

At the start of every session, **check whether the Kakadu demonstration SDK (linux-64bit) has been installed in the owner's WSL environment** (e.g. `ls ~/kakadu* /opt/kakadu* ~/source/*/kakadu* 2>/dev/null`, `which kdu_compress kdu_expand`, `find ~ /opt /usr/local -maxdepth 3 -iname 'kdu_*' 2>/dev/null | head`) and tell the owner the result. If it is there, resume the HTJ2K coefficient-input test described at the end of [docs/HTJ2K_Lossless_Estimate_Claude.md](docs/HTJ2K_Lossless_Estimate_Claude.md); if not, remind the owner it was requested on 2026-12-01 and carry on. Remove this section once the test is done or abandoned.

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
| `../iSyntax_DICOM_Conversion_2026/example_isyntax_files/` | Only two files, kept for the team to view: `1.isyntax` (88.9 MB, data model v1, same scan as `1.fic`) and `PAS.isyntax` (1.6 GB, a **different scan**, same as `PAS.fic`). Earlier notes also analysed `3` to `13.isyntax` (0.5 to 1.7 GB, 7 to 13 Gpx; they need the strip-wise script `reconstruct_strips.py`; `reconstruct_np.py` would need 200 GB or more); they are no longer in this folder. |
| `../iSyntax_DICOM_Conversion_2026/PAS_LZW_TIFF_samples/` | The Philips SDK's lossless LZW TIFF exports of `PAS.isyntax` (levels 2, 3, 5 usable; the level-1 files are truncated). Reference for the YCoCg to RGB convention, see [docs/Shannon_Information_Metrics_Claude.md](docs/Shannon_Information_Metrics_Claude.md) section 7. Results of our comparisons: `../c_decoder_output/archive_from_box_20261210/sdk_compare_PAS/` (removed from Box 2026-12-10); PAS DICOM variants: `../iSyntax_DICOM_Conversion_2026/PAS_chroma_correction_example/` (was `PAS_DICOM_variants`). |
| `../uncompressed_HE_samples/S-BIAD3807/` | One uncompressed H&E whole-slide TIFF from BioImage Archive S-BIAD3807 (Huron MACROscan, 8-bit RGB, BigTIFF, no compression, 23,260 x 24,108 px at 0.225 um/pixel, 5.2 x 5.4 mm, no ICC profile; 1.87 GB; licence not stated on the record: check before redistributing). A source with no prior wavelet or DCT quantization, for studying what the Philips quantizer discards. Needle biopsy (Slide10), poor fixation; whether the scanner applied lossy corrections is unknown. A larger slide from the same record (Slide2, 4.57 GB, 27,016 x 50,736 px, 0.225 um, 6.08 x 11.42 mm, scanned 2025-03-07, no ICC) is in `../uncompressed_HE_samples/S-BIAD3807_Slide2/` (complete, every page's tile data verified inside the file; tag report `tags_report_S-BIAD3807_Slide2.txt`; the watcher's own 'valid' message came too early, it only checks the header). Not DICOM, by design. |
| `../example_ISYNTAX_files/` (capitalised on purpose) | Local WSL copies of example `.isyntax` files per stain (a small local test set; Box access is not needed). Currently 62 files (91 GB): 20 H&E, 20 DAB, 8 Wright-Giemsa smears (cytology) under UUID names, plus the 14 earlier example files `1` to `13.isyntax` and `PAS.isyntax` (`1` and `PAS` are also on Box for the team; `2` to `13` live only here since 2026-12-09); no special stains exist in DpsBulk. Only `1.isyntax` and `PAS.isyntax` have been analysed in this fork (earlier notes covered `3` to `13`). Full list: [docs/Example_ISYNTAX_Files_Claude.md](docs/Example_ISYNTAX_Files_Claude.md). |

## Key finding (summary): the library never uses Quantizer/Deadzone

The header parser stores nothing for them and the decoder has no dequantization step. Philips' encoder zeroes `abs(c) <= deadzone` and truncates the rest toward zero to a multiple of `2^Quantizer`, so the lowest `Quantizer` bitplanes are simply empty. Verified on the real file. Evidence, header nesting, the observed (Quantizer, Deadzone) pairs and open questions: [docs/Quantizer_Deadzone_Claude.md](docs/Quantizer_Deadzone_Claude.md). Read it before touching anything quantization-related.

## Build / run

Two build systems (keep both working): CMake and Meson. Output binaries land in the repo root (CMake) or `builddir/` (Meson).

**Baseline build (decided 2026-11-26): Linux + Meson with `-mssse3`, directory `build-ssse3/`.** Use it for running and testing, and say so when reporting output; it selects the SIMD floor (`>>1`) colour path and matches the cmake-native output byte for byte (see the notes below). Create and build it with `meson setup build-ssse3 -Dc_args=-mssse3 && ninja -C build-ssse3`. `builddir/` (plain `-O3`, scalar `/2` colour path) is only for comparing the two rounding paths.

```bash
# Meson (a configured ./builddir exists)
meson setup builddir         # first time; add -Dtests=true for tests
ninja -C builddir
meson test -C builddir          # needs a test slide, see test/fetch.py
meson test -C builddir smoke_example_runs_no_args   # single test by name (names are in meson.build: `smoke_example_runs_with_test_slide_showing_levels` and `regression_example_tile_3_5_10_pixel_check` need the test slide; `smoke_thread_test` is skipped on macOS)

# CMake
cmake -B cmake-build -DCMAKE_BUILD_TYPE=Release && cmake --build cmake-build
# Debug + sanitizers: -DCMAKE_BUILD_TYPE=Debug -DENABLE_MEMORY_CHECK=ON
```

Targets: `libisyntax` (shared lib), `isyntax_example` (tile/region dump, PNG), `isyntax_coefficients` (fork addition, stored coefficients; built by both CMake and Meson), `isyntax-to-tiff` (needs libtiff), `isyntax-dirwalk`, `thread_test`. The C++ transcoder `isyntax_strip_transcode` is not a Meson/CMake target: it is built by `tools/transcode_tests/build_strip_transcoder.sh` (see the Source map).

- **The two build systems give different pixels.** CMake (`-march=native`) defines `__SSSE3__` and runs the SIMD floor (`>>1`) YCoCg->RGB path; the Meson `builddir/` has no `-march` on x86 and runs the scalar truncating (`/2`) path. About 64% of the real file's pixels differ (by 0-2 levels). For the SIMD path from Meson: `meson setup build-ssse3 -Dc_args=-mssse3`. Details and measurements: [docs/Wavelet_IDWT_Claude.md](docs/Wavelet_IDWT_Claude.md).
- `.gitignore` excludes `*.json *.xml *.isyntax build/ builddir/ cmake-build*/ .claude/ reconfigure/ .idea/ release/` (plus `*.exe *.dll *.app/* *.desktop *.ini`). A `.json` or `.xml` file you add is silently ignored: use `git add -f` if it must be tracked.
- No real `.isyntax` test data is in the repo (`test/fetch.py` downloads it; `test/expected_output/` holds references). Read-only Python analysis tools for the one real v1 file are in `tools/v1_analysis/` (independent numpy reconstruction; needs the repo's `.venv`, Python 3.14 + numpy; run with `-I`). For the large v1 files use `reconstruct_strips.py` (bounded memory, about 2 to 3.5 GB); the transcoding experiments are listed in `tools/v1_analysis/README.txt`.

## Running the C decoder

In some earlier sessions the permission system blocked Claude from executing compiled binaries; on 2026-12-07 a session ran `isyntax_example` fine. **Try it; if blocked, do not work around it: the user runs** `tools/run_c_decoder.sh <meson-default|meson-ssse3|cmake-native> [file]`, which stores output under `$SOURCEROOT/c_decoder_output/<timestamp>_<variant>_<file>/` (with `RUN.txt` recording build variant and flags), and tells Claude the run folder. Compare with the numpy reconstruction via `.venv/bin/python3 -I tools/v1_analysis/compare_c_tiles.py <run_folder> ../c_decoder_output/reference_numpy`. Never edit the input or the decoder to produce output. Full procedure and measured results: [docs/Running_C_Decoder_Claude.md](docs/Running_C_Decoder_Claude.md).

## Stain survey of DpsBulk (stopgap for choosing example files)

Goal: pick H&E, special-stain and DAB examples from the 400 top-level `../DpsBulk/*.isyntax` to copy into `../example_ISYNTAX_files`. Research slides carry no stain on the label; stain is a first-sort **colour family** of the macro image only (production will use metadata + label OCR). Tools in `tools/macro_survey/`: `raw_macro.py` (macro JPEG from the XML header only, byte-identical to libisyntax, reads about 1 MB), `bench_extract.py` (timing, resumable), `classify_macro.py` (v1: colour families and contact sheets, whole image), `classify_v2.py` (v2: looks only inside the red scan-area rectangles, masks pen ink, W-G smears by pink-film rule, H&E vs DAB by logistic regression; 95.7% leave-one-out against the owner's labels in `ground_truth.csv`, built by `ground_truth.py`), `copy_selection.py` (copy a chosen list from DpsBulk with size check and `MANIFEST.csv`), `run_overnight.sh` (runs the benchmark and v1; resumable). The collection has no special stains except W-G smears. Output: `$SOURCEROOT/iSyntax_DICOM_Conversion_2026/macro_stain_survey_full/` (`timings.csv`, `macro_raw/`, `colour_survey/`, `DONE`). Warm-cache raw extraction is about 2x faster than libisyntax; cold times are dominated by Box.

## Source map (`src/`)

**Line numbers.** This file refers to functions, not line numbers. `src/isyntax/*.c` and `isyntax.h` carry detailed explanatory comments (comments only; code identical to commit `92471db`, see the identity check under Conventions). The companion `docs/*.md` may still cite `isyntax.c:NNNN` from commit `92471db`: view those with `git show 92471db:src/isyntax/isyntax.c | sed -n 2551,2560p`. In the working tree search for the function name.

| File | Role |
|---|---|
| `libisyntax.h/.c` | Public C API: open, level/tile queries, `libisyntax_tile_read`, `read_region`, label/macro images, metadata getters, cache. **Added in this fork:** `libisyntax_tile_read_coefficients` (stored H coefficients at any level, LL at the coarsest level; no IDWT, no colour conversion, no cache, no lock; thread-safe, each caller thread needs `libisyntax_thread_init`), implemented by `isyntax_read_tile_coefficients` in `isyntax_reader.c`; example `src/examples/isyntax_coefficients.c` (**run 2026-11-26 on `build-ssse3`**: output identical to the independent Python decoder on 3 tiles of `1.isyntax` at levels 0, 2 and 4; serial and 8 to 16 thread reads identical on 12,288 tiles of `1.isyntax` and `5.isyntax`). Purely additive: existing code paths are unchanged, so the comments-only identity check no longer holds for `isyntax_reader.c`. |
| `transcode/strip_transcoder.cpp`, `transcode/dicom_layer_writer.{h,cpp}` | **Added in this fork (new files, decoder untouched).** C++ strip-window transcoder: per layer and frame (256 px, D = 5) exact JPEG 2000 5/3 coefficients from the stored iSyntax coefficients (interior copy + ring recomputed by a windowed IDWT), wavelet-domain colour conversion, omission of near-constant glass frames (written as tiny constant-colour frames), constant-frame shortcut, Tier-1 through the patched OpenJPEG (`ext/`), and one DICOM file per layer (DCMTK metadata, hand-written encapsulated Pixel Data + Extended Offset Table). Uses only the public `libisyntax.h` API. Build: `tools/transcode_tests/build_strip_transcoder.sh` (needs `ninja -C build-ssse3`, the patched OpenJPEG and `libdcmtk-dev`); run `build-ssse3/isyntax_strip_transcode FILE [--dicom OUTDIR] ...` (see `docs/Strip_Window_Cpp_Implementation_Claude.md`). Label and macro images are always skipped until the owner says otherwise. |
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

## DICOM WSI transcoding exploration (summary; details in [docs/iSyntax_to_DICOM_WSI_Transcoding_Claude.md](docs/iSyntax_to_DICOM_WSI_Transcoding_Claude.md); colour in [docs/Color_Conversion_Claude.md](docs/Color_Conversion_Claude.md))

Goal: transcode v1 iSyntax to DICOM WSI (YBR_RCT, JPEG 2000 lossless 5/3, sparse tiles, one SOP Instance per resolution layer, each layer self-contained) in the wavelet domain. Findings, all on `1.isyntax` and read-only (tools in `tools/v1_analysis/`):

- **Neither format stores overlap.** iSyntax is one seamless transform; a JPEG 2000 frame mirrors at its own edges. Interior coefficients are identical; only about 2 coefficients per edge, per level, per band differ (about 2 % of detail coefficients for a 256-px frame, 0.9 % for 512 px). **Verified.**
- **Alignment is required.** iSyntax `out_s[i]` sits at padded position 2^s (i+3) - 2, i.e. the J2K grid shifted by +2. The frame origin must satisfy `(i0+3) % 2^D == 0` (layer 0: valid x, y = 1 mod 2^D); a one-pixel shift breaks 38-99 % of coefficients. **Derived, verified.**
- **DICOM layer k = the decoder's pixel plane `out_k`;** its frames use iSyntax scales k and coarser as H bands. Levels beyond the top stored scale (5) are a plain local forward transform, so no layer reads another layer's output. **Verified for layers 0-5.**
- **Strip halo recomputation is exact:** copy interior H coefficients, recompute a ring of depth 2 (use 4 for margin) from mirror-extension strips, and a standard J2K inverse returns the iSyntax pixels bit for bit, for Y, Co and Cg, ten frames (`strip_halo.py`, `windowed_idwt_halo.py`).
- **A windowed top-down IDWT is enough:** it never reconstructs the whole image, only rectangles around the frame edges. (The scripts also run a full decode, but only as ground truth.) One 256-px layer-0 frame needs about 22 codeblocks per colour from 5 chunks, about 1 MB; the earlier conservative closure estimate (8-37 chunks, 3.2 MB median) was an upper bound.
- **Colour (measured, docs/Color_Conversion_Claude.md C2; RGB target in C3):** Y' = Y, Cb = -Co/2 - Cg, Cr = Co/2 - Cg. The Philips SDK's RGB output (PAS TIFF levels 2, 3, 5) equals the truncating `/2` build in 100 % of 22 tiles and the floor build in 25-37 %, so the product's inverse is truncating (and has no lower clamp); the scanner's forward is then taken to be `fix` (inferred, not observable). Y' = Y is wrong by -1 in ~64 % of tissue pixels, Cb and Cr are exact. **Wavelet-domain conversion is biased, not ±1:** the error grows about -0.6 (Cb) and -0.4 (Cr) per decomposition level (D = 5: Cb mean -4.9, RGB off by up to 6-7 in ~100 % of pixels); a per-tile LL constant removes the mean but leaves std 1.3 (near-lossless at best). **Exact pixel-domain chroma destroys sparsity:** Cb level-1 detail coefficients go from 0.12 % to 63 % non-zero (0.02 to 1.4 bits/coefficient). Fidelity target is an open decision.
- **Chunks:** "chunk" is libisyntax's word; Philips says "cluster" (Hulsken 2016: for scanner streaming, tiles for viewer random access). A chunk is a storage unit, not a decode unit.
- **Tiles at 256, 512 and 1024 (`dicom_tile_tests.py`):** block-header coordinates are absolute level-0 positions (unit 0.25 um, origin x 77715, y 20614 units), sample i of layer k is at `ox + 2^k (i+3) - 2`, layer spacing 0.25 um x 2^k, tile origin `i0 = i_base + nF` with `(i_base+3) % 2^D == 0`. Per-tile exactness, standalone decode and 2x2 stitching pass for all three sizes and layers 0-5; the cross-layer offset check is exact. Blank (omittable) tiles exist only at layer 0 with F = 256 (457 of 8217) and 512 (49 of 2100), all pure white (255,0,0) and all in the right (about 421 px) and bottom (about 677 px) margin bands, i.e. synthetic filler; the 'blank glass' test regions are scanned glass (Y about 230) inside the envelope, where the exact colour route costs 3-4x. Edge tiles use black filler. PS3.3 was read (see the companion file, section 8b): regular tiling with a constant offset, overhanging frames with padding, absent tiles and the Recommended Absent Pixel CIELab Value, one pyramid per Series sharing a Frame of Reference, and YBR_RCT equations are all compatible with this plan; PS3.5 was read too (section 8c): `.90` lossless-only, raw codestream (no JP2 header), SGcod = 1 requires YBR_RCT, each frame encoded separately, decomposition levels and internal tiling unconstrained; **still open:** whether a frame may span several fragments, T.800 conventions checked only against my own NumPy transforms (no real codec yet), corner versus centre for the offsets, and the mapping of the iSyntax axes and origin to the slide system (Image Orientation (Slide)).
- **Quantizer/deadzone vs EBCOT (companion file 8e):** they empty out the finest scale (Y 1.55 % non-zero, chroma 0.01 %; chroma 96-99 % all-zero 64x64 blocks) and scale 1 of chroma; Y scales 1-5 and chroma scales 2-5 are unquantized and dense (51-69 % non-zero, 2.4-4 bits/coefficient) and hold nearly all bits. Zero-order total about 83 MB versus the 88.9 MB file; Cb+Cr cost about 10 % more than Co+Cg. T.800 Annex E (read): for truncated planes the reconstruction is q +- r 2^(Mb-Nb) with r chosen by the decoder (r = 0 is legal, r = 1/2 common, OpenJPEG effectively fixed at 1/2), so empty LSB planes can be dropped exactly only with an r = 0 decoder, only in code-blocks that do not touch a frame border (halo coefficients are arbitrary), and the gain is at most a few percent (companion file 8f); a stock decoder would be off by up to 4 RGB levels on 1024-px frames. 
- **Real EBCOT sizes (OpenJPEG 2.5.4 via Pillow 13.0, companion file 8g):** OpenJPEG's forward 5/3 matches our NumPy conventions (sparse-coefficient size test). On 2048x2048 real regions the wavelet-domain route codes to 0.87-0.99x of the iSyntax bytes (larger frames better: tissue 0.99x at 256 px, 0.93x at 1024, 0.92x at 2048); the exact pixel-domain route is 2.1-3.2x (floor) or 2.6-4.0x (fix); 32x32 code-blocks +3-4 %. The empty LSB planes cost at most 0.6-1.2 % of the stream, so dropping them is not worth it. A full six-layer DICOM pyramid is estimated at about 2.6x the iSyntax size (each layer carries the bits of scales k and coarser).
- **Omitting tiles (companion file 8h; every tile of every layer encoded with OpenJPEG; PNGs and per-tile CSVs in `$SOURCEROOT/transcoding_review/`):** the whole six-layer pyramid is about 204 / 199 / 196 MB for 256 / 512 / 1024 px frames (layer 0 alone 84.0 MB vs 88.9 MB iSyntax). Omitting only the exact-filler tiles saves almost nothing (0.08 MB at 256 px; a filler tile is about 170 bytes). Omitting near-constant scanned glass saves 23 % (robust range <= 4) to 34 % (<= 8) of the pyramid at 256 px frames (16-26 % at 512, 11-17 % at 1024), but is lossy and the robust rule also deletes dust specks (worst pixel up to 167 levels off); a strict no-speck rule (max-min <= 16) saves 13 %. One fill colour about RGB (228, 230, 233) fits the glass, not the white filler bands.
- **Not done:** real tile-by-tile pipeline output (DICOM file writing), the iSyntax-to-slide axis mapping, further sparse-frame rules, a real JPEG 2000 codestream (OpenJPEG), per-layer geometry metadata. See the companion file, section 8.

## Companion documents: transcoding and production (added on this branch)

- [docs/iSyntax_to_DICOM_WSI_Transcoding_Claude.md](docs/iSyntax_to_DICOM_WSI_Transcoding_Claude.md): wavelet-domain transcoding to DICOM WSI: halo geometry, strip algorithm, windowed IDWT, read footprint, spec reading, EBCOT sizes, tile omission, open items.
- [docs/Color_Conversion_Claude.md](docs/Color_Conversion_Claude.md): colour conversion for the DICOM transcoding (split out of the transcoding document): YCoCg-R to YBR_RCT (C1, C2: wavelet-domain bias versus exact but dense pixel domain) and to RGB (C3).
- [docs/Pipeline_Plan_v2_Claude.md](docs/Pipeline_Plan_v2_Claude.md): plan for the complete C++ iSyntax-to-DICOM pipeline (v2 supersedes v1: decisions 256 px / S = 16 / exact route / white absent frames / lossy tag always set, and the built OpenJPEG coefficient-input patch). Versioned: each iteration is a new `docs/Pipeline_Plan_v<N>_Claude.md`; use the highest N.
- OpenJPEG coefficient-input patch: `patches/openjpeg-2.5.4-coefficient-input.patch`, built and tested with `tools/transcode_tests/build_patched_openjpeg.sh` and `ext/test-bin/coeff_input_test` (`ext/` is git-ignored).
- [docs/SlideScape_Display_Pipeline_Claude.md](docs/SlideScape_Display_Pipeline_Claude.md): source review of the SlideScape viewer: no CLAHE or sharpening (the three CLAHE header elements are discarded), nearest-neighbour magnification, and a measurement that the transcoded DICOM keeps the iSyntax luma detail exactly (the viewer difference is display filtering).
- [docs/Strip_Window_Cpp_Implementation_Claude.md](docs/Strip_Window_Cpp_Implementation_Claude.md): the C++ strip-window transcoder and DICOM layer writer: design, verification (bit-exact against Python, Tier-1 round trip, omission audit), results on files 1, 5 and 3, the six DICOM files for `1.isyntax`, thread-pool race found and fixed, open items (slide orientation, validators, OmniHisto behaviour).
- [docs/Halo_Strategy_Comparison_Claude.md](docs/Halo_Strategy_Comparison_Claude.md): strip (sliding window, shared IDWT cells) versus independent per-frame tasks (THIN) versus recruiting whole neighbour tiles for the halo (RECRUIT), simulated over every frame of files 1, 5 and 4, with C-measured decode (30.9 us/block + 7.7 ms/MB) and IDWT (3 ns/sample) constants and a fleet estimate for a million files (strip best; Tier-1 dominates).
- [docs/DpsBulk_Collection_Claude.md](docs/DpsBulk_Collection_Claude.md) and [docs/DpsBulk_Top_Level_Batch_Results_Claude.md](docs/DpsBulk_Top_Level_Batch_Results_Claude.md): the production collection (census, read/write throughput, capacity), the top-level batch of 400 files to `D:\DpsDICOM` (all done, 936 GB, about 1.5 core-s/MB) and the 17 edge-case failures.
- [docs/Edge_Fix_Trials_Claude.md](docs/Edge_Fix_Trials_Claude.md): `--edge-fix zero|mirror|replicate` for padded sizes that end at a tile edge (identical output), trial files and how to view them.
- [docs/Chroma_LL_Shift_Study_Claude.md](docs/Chroma_LL_Shift_Study_Claude.md): the `--chroma-ll-shift` option on ten production slides (chroma error, file size, time; the bias depends on the layer).
- [docs/SIMD_and_Cloud_Estimates_Claude.md](docs/SIMD_and_Cloud_Estimates_Claude.md): CPU time breakdown, the AVX2/AVX-512 recompile test (no gain), guessed SIMD/SVE2 speed-ups and the AWS c7a cost per slide.
- [docs/Local_Hardware_Plan_Claude.md](docs/Local_Hardware_Plan_Claude.md): hardware, cost and VNA/C-STORE plan for transcoding 1.7 million files in 30 days on local servers (Isilon input, staged output); all estimates, no measurements.
- [docs/Abandoned_Custom_Frontend_Claude.md](docs/Abandoned_Custom_Frontend_Claude.md): abandoned idea (2026-12-01): a custom C++/AVX iSyntax front-end instead of modified libisyntax; front-end is about 0.5 % of pipeline CPU (Tier-1 dominates), so keep libisyntax; HTJ2K noted as the bigger lever (untested).
- [docs/HTJ2K_Lossless_Estimate_Claude.md](docs/HTJ2K_Lossless_Estimate_Claude.md): estimate (not measured) of switching to HTJ2K lossless (`.201`): about +15 % DICOM size, about 3 to 6x faster end-to-end; needs OpenJPH/Kakadu (OpenJPEG cannot encode HT) and viewer compatibility checks; proposed OpenJPH vs OpenJPEG test. Ends with a **suspended** section on feeding stored coefficients to Kakadu's `kdu_encoder` (waiting for the demo SDK).
- [docs/Forward_Encoder_Test_Claude.md](docs/Forward_Encoder_Test_Claude.md): self-test of the Philips forward 5/3 (zero padding, valid coefficients only) on `1.isyntax` and `10.isyntax`: forward of decoded planes equals the stored coefficients bit for bit (0 mismatches in tissue, glass and bottom-right windows; only padding-zone mismatches at the top-left corner), stored values all lie in the Q2 quantizer output set, and the quantizer is not idempotent. Re-encoding decoded pixels with zero padding is not lossless at the image border. Does not measure the loss of the original encode (needs an unquantized source).
- [docs/Uncompressed_Source_Encode_Claude.md](docs/Uncompressed_Source_Encode_Claude.md): stage-1 measurement: unquantized Huron H&E TIFFs (S-BIAD3807 Slide10 and Slide2) pushed through the Philips forward 5/3 with Q1, Q2, deadzone-only and quantizer-only, then an iSyntax-style decode. Control is exactly lossless; Q2 gives about 2 levels rms, Delta E76 1.5 and 2.8 to 3.0 bits/channel error entropy on tissue; the deadzone causes nearly all of it; 8.5 of 11.6 zero-order bits/pixel discarded, 82 % from chroma scales 0 and 1 (64 % from chroma scale 0); the real Philips files keep far fewer finest-scale luma coefficients (1.5 to 1.9 % non-zero against 23 %).
- [docs/JPEG_Baseline_Comparison_Claude.md](docs/JPEG_Baseline_Comparison_Claude.md): baseline JPEG 4:4:4 and 4:2:0 (Q80/90/95, libjpeg via Pillow) on the same uncompressed Huron crops: real compressed sizes, error entropy, rms, Delta E76 and estimated whole-slide sizes in a team table; 4:2:0 saves about 28 % of the bytes for about +0.35 Delta E76; Philips Q2 has about the error of JPEG Q90 to Q95 4:4:4 (the Q2 size is only a zero-order entropy, not a coded size).
- [docs/Pipeline_Added_Error_Claude.md](docs/Pipeline_Added_Error_Claude.md): simulated error added by the Q2 to DICOM JPEG 2000 pipeline with wavelet-domain colour conversion, on the uncompressed Huron slides: without a chroma LL shift Delta E76 about 2.7 to 3.3 added (green +2.7, blue -2.9 bias), with `--chroma-ll-shift 5,3` (layer 0) or 6,4 (layers 2 and 3) about 0.8 to 1.0; coded size about 3.1 bits per tissue pixel; checked against the PAS SDK measurements at layers 2 and 3.
- [docs/Jaggies_Metrics_Claude.md](docs/Jaggies_Metrics_Claude.md): JPEG 2000 lossless/lossy on the uncompressed Huron crops, and blocking, edge-local error, spatial Delta E and montage metrics: baseline JPEG still shows block structure at Q90 and Q95 (luma boundary gradient 1.27 and 1.11 times the original; chroma about 2x), 4:2:0 adds chroma fringes at edges, JPEG 2000 and Q2 show none. A 1 px smoothing halves the edge error; independently coded 256 px lossy JPEG 2000 tiles show seams (boundary error +20-25 %), our lossless frames do not (but show a 0.8-level chroma step between frames).
- [docs/Multi_File_Strip_Analysis_Claude.md](docs/Multi_File_Strip_Analysis_Claude.md): the strip-wise (bounded-memory) reconstruction, verified bit-exact on `1.isyntax`, and its results on six v1 files up to 12.8 Gpx (memory trend 1.8 to 3.4 GB versus 16.9 GB for the whole-image script on the smallest file), the quantizer/deadzone check on all six, per-slide colour-rounding findings, a Python-port fix (zero-run symbol absent from the Huffman tree) and the single-core OpenJPEG Tier-1 timing.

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
| [Shannon_Information_Metrics_Claude.md](docs/Shannon_Information_Metrics_Claude.md) | information loss per pipeline stage (encode, halo, colour transform, display), error-entropy metrics, plan for the SDK TIFF histograms |
| [Review_Decisions.md](docs/Review_Decisions.md) | owner's decisions and visual review findings |

## Conventions

- C11, 4-space/tab mix as in the existing files. Keep upstream code style and the original copyright headers (Valkema, OpenJPEG BSD-2, stb, yxml).
- `isyntax_hulsken_decompress` has commented-out `dump_block` hooks you can mimic. Debug aids: `ISYNTAX_WANT_DEBUG_OUTPUT_PNG`, `DEBUG_OUTPUT_IDWT_STEPS_AS_PNG`.
- Source comments in `src/isyntax/` tag facts measured on the real file and never change behaviour. After adding comments, re-run the identity check: `git show HEAD:src/isyntax/isyntax.c | gcc -fpreprocessed -dD -E -P -x c - | sed '/^\s*$/d' | cmp - <(gcc -fpreprocessed -dD -E -P -x c src/isyntax/isyntax.c | sed '/^\s*$/d')` (comments-only changes print nothing).
