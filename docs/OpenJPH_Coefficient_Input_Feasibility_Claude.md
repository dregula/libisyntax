# OpenJPH: can it accept raw wavelet coefficients? (2026-12-12)

Written for the project owner. Tags: **[verified in code]** (read in OpenJPH 0.26.0, `ext/openjph-0.26.0`, git-ignored clone of tag 0.26.0), **[hypothesis]** (reasoned, not built). Context: the production route feeds int32 coefficients to a patched OpenJPEG ([Pipeline_Plan_v2_Claude.md](Pipeline_Plan_v2_Claude.md), `patches/openjpeg-2.5.4-coefficient-input.patch`); the HTJ2K estimate is in [HTJ2K_Lossless_Estimate_Claude.md](HTJ2K_Lossless_Estimate_Claude.md). The public API has no coefficient entry point; this file asks whether a small patch could add one.

**STATUS 2026-12-16: RESUMED and DONE.** The patch was written and built (`patches/openjph-0.26.0-coefficient-input.patch`, `tools/transcode_tests/build_patched_openjph.sh`), the test plan was run (byte identity with the OpenJPH pixel route on all unclipped sampled frames, OpenJPEG decodes everything, timings), and a thread-safety bug of OpenJPH itself (lazy HT table initialisation) was fixed in the same patch. Results: [Tier1_Tuning_and_HTJ2K_Profiling_Claude.md](Tier1_Tuning_and_HTJ2K_Profiling_Claude.md). The owner reports a patched QuPath that reads the output. (Earlier status below.) **STATUS 2026-12-12: SUSPENDED by the owner.** MicroDICOM, QuPath and SlideScape cannot open our HTJ2K DICOM (`.202`, RPCL, made with the patch below; a round trip through OpenJPEG decodes it exactly). A separate project will patch QuPath. No HTJ2K analysis or profiling until the owner resumes it; the patch test plan below was not run (the batch stages are disabled).

## Verdict: yes, a small patch looks feasible (about 60 to 100 added lines, no changes to the block coder)

## Where the pieces are **[verified in code]**

Encode path in `src/core/codestream/`:

1. `codestream::exchange(line, comp)` -> `tile::push(line, comp)` (`ojph_tile.cpp`): level shift, and the reversible colour transform (RCT) when `employ_color_transform` is set. Result goes to `tile_comp::push_line()`.
2. `resolution::push_line()` (`ojph_resolution.cpp`): the streaming lifting DWT (`rev_vert_step`, `rev_horz_ana`). For each output row it calls `get_line()` on the bands and then `bands[k].push_line()`. Mapping: resolution 0 has only `bands[0]` (LL); for resolution > 0, `bands[1]` = HL, `bands[2]` = LH, `bands[3]` = HH, and the LL output goes to `child_res`.
3. `subband::push_line()` (`ojph_subband.cpp`): hands the band's one-row buffer `lines` to every code-block of the current block row (`codeblock::push`, which converts to sign-magnitude and tracks the maximum), and when a block row is complete calls `codeblock::encode` (HT cleanup pass, `encode_cb32`, `K_max - 1` missing MSBs).
4. `codestream::flush()` -> `tile::flush()` writes the precincts in the progression order from the already-coded code-blocks.

**The DWT is entirely in step 2; everything downstream of `subband::push_line()` knows nothing about it.** So coefficient input is "fill the band's `lines` buffer and call `push_line()`", skipping steps 1 and 2.

## Patch (design as written; implemented 2026-12-12, see the status line above)

- Add accessors: `tile_comp::get_resolution(r)` (the chain `res` -> `next_resolution()` already exists), `resolution::get_band(i)` (`bands` is private), and a `tile::push_band_line(comp, res, band, const si32* src)` that does `memcpy` into `band.get_line()->i32` and `band.push_line()`.
- Public call, for example `codestream::push_subband_line(comp, res, band, const si32* row)`, plus a `codestream::set_coefficient_input(true)` flag. Rows of one band must arrive top to bottom; **different bands and components are independent and may be fed one band at a time** (each band keeps its own `cur_line` and codeblock-row state; encoded blocks wait in the elastic buffer). **[hypothesis]**: no hidden ordering between bands; to be confirmed by the byte-identity test below.
- Keep `set_color_transform(true)`: it writes the MCT flag in the COD marker and gives the chroma bands their extra bit in the QCD exponents (`param_qcd::get_Kmax`), which is exactly what the DICOM YBR_RCT codestream needs. Only the transform itself is bypassed, as in the OpenJPEG patch.
- `resolution::push_line()` and the lifting buffers are never called, so their state is irrelevant (the lifting buffers are allocated and unused; trim later if the memory matters, 256-px frames make it negligible).

## Risks and open points

1. **Range** **[hypothesis]**: `K_max` per band comes from the QCD (reversible: bit depth + band gain + 1 for RCT chroma, plus guard bits). Our wavelet-domain colour coefficients are biased and may exceed what a true RCT of 8-bit data produces; `codeblock::encode` would then silently mis-code (same risk as in Pipeline_Plan_v2 section 2.1). Add a per-band max check against `K_max` in the patch (HT has no spare MSB: a value at or above `2^K_max` is an error).
2. **Int type**: the 32-bit path is used for 8-bit input (`precision == BUF32`); `tx_to_cb32` takes `si32` rows. Our frames are int32 already.
3. **Frame size / tiling**: one tile per frame (`set_tile_size = image size`), 5 decompositions, 64 x 64 blocks, as in the benchmark program.
4. **Marker details to match the current files**: progression order, TLM off, precinct sizes default, one quality layer (HT: one cleanup pass; the lossless `.201` syntax). Compare the headers with the OpenJPEG codestream.
5. **Licence/maintenance**: BSD-2, a patched copy in `ext/` like OpenJPEG; upstream may accept a generic "push subband line" API.
6. **Compatibility of HTJ2K itself** (viewers) is unchanged by this and still unverified.

## Test plan (run 2026-12-12 to 16)

1. Byte identity: for pixel frames, OpenJPH normal encode == OpenJPH coefficient-input encode of the forward-transformed coefficients (take the coefficients from the production `--dump` frames; the pixel input is the stock decode, as in `tools/transcode_tests/htj2k_compare.cpp`). This also proves the band order and Mallat-layout mapping (band `(res, HL/LH/HH)` from our `unmallat`).
2. Round trip: OpenJPH and OpenJPEG decode == pixels.
3. Time per frame against the patched OpenJPEG coefficient route (the real comparison: both skip the DWT).

## Effort

About a day: patch, a dozen lines in `htj2k_compare.cpp` for the third route, then the benchmark. The expected speed-up is the same Tier-1 factor measured by `htj2k_compare` (it includes a DWT on both sides of the pixel comparison, so the coefficient comparison will favour HT slightly less than the pixel one).
