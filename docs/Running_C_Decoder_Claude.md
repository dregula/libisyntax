Moved out of [CLAUDE.md](../CLAUDE.md). All commands run from the repository root; `$SOURCEROOT` is defined in CLAUDE.md.

# Running the C decoder and storing its output for Claude

**Who runs what.** In some earlier sessions the permission system blocked Claude from executing compiled binaries (CLAUDE.md of 2026-11-24 recorded "blocked twice"). Whether it is blocked depends on the permission mode and settings in effect: on 2026-12-07 a session ran `isyntax_example` successfully. Try it; if the permission system blocks it, do not work around the block, ask the user to run it. When it is blocked, **you run the C decoder in a normal terminal, store the output in the folder below, and tell Claude the run folder**. Claude then reads the files (PNG, JPEG, logs, checksums) and compares them with the independent numpy reconstruction. Claude *can* run Python (`.venv/bin/python3 -I`, numpy 2.5) and the read-only tools in `tools/v1_analysis/`.

**Where the output goes** (outside the repository, next to the other example folders; override with `C_DECODER_OUTPUT`):

```
$SOURCEROOT/c_decoder_output/
  reference_numpy/                     Y.npy Co.npy Cg.npy  (int16 planes of the numpy reconstruction, ~3.2 GB; see step 1)
  <YYYYMMDD_HHMMSS>_<variant>_<file>/  one folder per run, never overwritten
      RUN.txt         date, variant, build flags, compiler, git commit, CPU flags, input name/size/sha256, every command, file list
      SHA256SUMS.txt  checksums of every file in the run folder
      levels.log      isyntax_example <file>  (metadata, level sizes, tile grid), with timing
      label.jpg macro.jpg  and their logs
      tile_L<level>_<x>_<y>.log  and  tiles/L<level>_x<x>_y<y>.png   (256x256 RGBA tiles)
      full_lzw.tif    only if FULL_TIFF=1 (isyntax-to-tiff, lossless, large)
```

**Step 1: one-time reference for comparison (about 3 minutes, about 15 GB RAM).** From the repository root:

```bash
mkdir -p ../c_decoder_output/reference_numpy
.venv/bin/python3 -I tools/v1_analysis/parse_v1.py ../iSyntax_DICOM_Conversion_2026/example_isyntax_files/1.isyntax ../c_decoder_output/reference_numpy/blocks.csv
SAVE_PLANES=1 .venv/bin/python3 -I tools/v1_analysis/reconstruct_np.py ../iSyntax_DICOM_Conversion_2026/example_isyntax_files/1.isyntax \
    ../c_decoder_output/reference_numpy/blocks.csv ../c_decoder_output/reference_numpy 32
```

(Claude can do this step itself.) The planes cover the valid region (25222 x 21126), i.e. padded coordinates minus the 189-pixel padding.

**Step 2: run the C decoder.** `tools/run_c_decoder.sh <variant> [isyntax_file]` builds the chosen variant, runs the example programs, and writes the run folder:

| variant | build | YCoCg->RGB path expected |
|---|---|---|
| `meson-default` | existing `./builddir` (`ninja -C builddir`) | scalar, truncating `/2` |
| `meson-ssse3` | `./build-ssse3` (`meson setup build-ssse3 -Dc_args=-mssse3`) | SIMD, floor `>>1` |
| `cmake-native` | `./cmake-build` (CMake, `-march=native`) | SIMD, floor `>>1` |

Recommended: run `meson-default` first (it is the build that already exists) and then `cmake-native`; the two should differ in about 64% of pixels, which tests the rounding finding.

```bash
cd $SOURCEROOT/libisyntax
tools/run_c_decoder.sh meson-default                 # default input: ../iSyntax_DICOM_Conversion_2026/example_isyntax_files/1.isyntax
tools/run_c_decoder.sh cmake-native
# optional: more tiles, or the full lossless TIFF (large and slow)
EXTRA_TILES="0 40 40;1 20 20" tools/run_c_decoder.sh meson-default
FULL_TIFF=1 tools/run_c_decoder.sh cmake-native
```

The script writes level 0 tiles (35,35) (36,35) (35,36) (36,36) at a tissue edge, (60,40) tissue interior, (10,10) blank glass, (97,50) the edge of the scanned area, level 2 tile (15,9), level 3 tile (7,4), and **all 12 tiles of level 5** (the whole slide at 1/32 resolution, 4 x 3 tiles). Tile coordinates are `<level> <tile_x> <tile_y>` in that level's tile grid; level 0 is full resolution.

**Manual equivalent** (one tile; the example program is `builddir/isyntax_example`, or `./isyntax_example` for CMake):

```bash
builddir/isyntax_example FILE                              # metadata + levels
builddir/isyntax_example FILE <level> <tile_x> <tile_y> out.png
builddir/isyntax_example FILE label label.jpg              # and: macro macro.jpg
builddir/isyntax-to-tiff FILE out.tif --compression LZW    # lossless; JPEG is lossy, do not use it for comparisons
```

**Step 3: tell Claude the run folder**, e.g. "C decoder output is in $SOURCEROOT/c_decoder_output/20261125_101500_meson-default_1". Claude will run

```bash
.venv/bin/python3 -I tools/v1_analysis/compare_c_tiles.py <run_folder> ../c_decoder_output/reference_numpy
```

which, for every level 0 tile, finds the pixel offset between the C tile and the numpy planes, and reports the percentage of identical RGB pixels under the floor and truncating roundings. Expected: about 100% for the variant that matches the build's colour path (and about 35% for the other), with a best offset of (dx=-1, dy=-1) relative to the script's prediction. **Measured (run 20261125_141312_cmake-native, 7 level 0 tiles, all 100.00% identical under the floor path):** the real mapping is `valid column = 256*tx + j - 189` (padded column `256*tx + j`, no `+1`); the script's prediction `+ 1` was off by one and `compare_c_tiles.py` searches around it. The level 2, 3 and 5 tiles and the label/macro images are kept for later checks (level 5 shows the slide at 1/32 resolution; the macro image is the scanner thumbnail).

**Measured results (2026-11-25, both runs in `../c_decoder_output/`):** `20261125_141312_cmake-native_1` matches the numpy reconstruction 100.00% under the floor (`>>1`) path and `20261125_142012_meson-default_1` matches 100.00% under the truncating (`/2`) path, on all 7 level 0 tiles (best offset (-1,-1) in both). Comparing the two C runs directly, 62-68% of pixels differ in busy level 0 tiles (RGB difference 0 to 2), 29% in the tile at the edge of the scanned area, 2% in blank-glass level 5 tiles; this reproduces the 64.5% predicted from the numpy planes. So the two build systems really do give different pixels, and the finding in the Build notes is confirmed on C output. `20261125_142126_meson-ssse3_1` (Meson with `-mssse3`) also matches 100.00% under the floor path on all 7 level 0 tiles, and all its 21 tile PNGs plus label.jpg and macro.jpg are byte-identical to the cmake-native run: so the colour path is decided by `__SSSE3__` alone, and the other CMake/Meson differences (`-march=native`, AVX2 lifting) change no output byte. Only level 0 tiles were checked against numpy; level 2, 3, 5 and label/macro are kept but unchecked.

**Rules.** Keep every run folder (they are small without the TIFF). Never edit the input file or the decoder to produce output; if you change the code, say so in the message, because `RUN.txt` records the git commit and the number of dirty `src/` files. `RUN.txt` must stay with the images: the build variant is the key to interpreting any pixel difference. If a build step fails (for example `meson` or `libtiff` missing; the TIFF tool is only built when libtiff is found), the log is in the terminal; `isyntax_example` alone is enough for everything above.
