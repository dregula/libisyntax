Moved out of [CLAUDE.md](../CLAUDE.md). Function names are used instead of line numbers; any `isyntax.c:NNNN` citation refers to commit `92471db`.

# Wavelet / IDWT path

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
  - After the IDWT, the **Y channel is converted to an absolute value** (`signed_magnitude_to_absolute_value_16_block`). Co and Cg stay signed. Measured on the real file ([Example_iSyntax_File_Claude.md](Example_iSyntax_File_Claude.md) §9): Y never goes negative (range 48 to 257), so this step changes nothing on that slide.
  - The scalar `ycocg_to_rgb` uses `/2` (truncation) and clamps only at the top (`ATMOST(255, ...)`); the SIMD paths use `>>1` (floor) and saturate both ends. **Measured on the real file: 64.5% of pixels differ between the two roundings (R and B by 0-2 levels, G by 0-1)**, so which path runs decides most pixels. No pixel went below 0 on that slide, so the missing lower clamp did not matter there. See [Example_iSyntax_File_Claude.md](Example_iSyntax_File_Claude.md) §9.1.

## Build variants and the colour path

- **The two build systems select different code paths (measured, see Example_iSyntax_File_Claude.md §9.1 and `builddir/compile_commands.json`).** CMake adds `-march=native`, so on this machine (ssse3 + avx2) `__SSSE3__` is defined and the YCoCg->RGB conversion runs the **SIMD floor (`>>1`)** path. The Meson build adds **no `-march` flag on x86** (only on Apple Silicon): the existing `builddir/` was compiled with plain `-O3`, only `__SSE2__` is defined, and the conversion runs the **scalar truncating (`/2`)** path. The wavelet lifting is integer and bit-exact in every variant, but the two colour paths give different RGB for about 64% of the pixels of the real file (R and B by up to 2 levels, G by up to 1). **Always record which build produced a decoder output.** To get the SIMD path from Meson use `meson setup build-ssse3 -Dc_args=-mssse3`.
- CMake also changes `VREG_INT_COUNT` (AVX2/SSE lifting paths) and uses NEON on Apple Silicon.
