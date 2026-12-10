# Shannon-like metrics for information loss along the iSyntax to display pipeline

Companion to [CLAUDE.md](../CLAUDE.md). Written 2026-12-07. Sections 1 to 6 are the framework; **section 7 holds the first measurements** (C decoder versus the Philips SDK TIFFs, stages 3 and 4 only). Stage 1, the original encode, remains an unmeasurable bound. It answers one question: at each stage from the scanner's RGB to the viewer's display, **is information lost, or is the output merely different?** PSNR-style numbers mix the two.

**Evidence labels:** **[verified]** = checked in code or on data in an earlier document (linked); **[derived]** = computed here from verified rules; **[hypothesis]** = assumption, untested; **[planned]** = to be measured.

## 1. Why not PSNR

PSNR summarises the error as one mean-squared number, which is meaningful when the error is small, random and uncorrelated. Our errors are not:
- The truncating versus floor YCoCg to RGB difference is a deterministic ±1 or ±2 that depends on the sign of Co (about 64% of tissue pixels differ, see [Wavelet_IDWT_Claude.md](Wavelet_IDWT_Claude.md) and [Color_Conversion_Claude.md](Color_Conversion_Claude.md) C1) **[verified]**.
- The wavelet-domain colour error is mostly a systematic shift (bias), which is why `--chroma-ll-shift` works ([Chroma_LL_Shift_Study_Claude.md](Chroma_LL_Shift_Study_Claude.md)) **[verified]**.
- Rounding and halo steps are bit-exact or exactly zero-error; PSNR is infinite there and says nothing about the stage.

## 2. The metrics

For a stage that maps X to Y:

| Metric | Definition | Use |
|---|---|---|
| Information lost by a deterministic map | `H(X) - H(Y)` bits per sample (because `Y = f(X)` gives `H(Y given X) = 0`) | Many-to-one stages (rounding, clamping, display). Needs X, so it cannot be applied to the original lossy encode. |
| Error entropy | `H(E)` where `E = output - reference`, bits per pixel | Side information needed to turn our output into the reference exactly. One number in bits per stage, comparable across stages. 0 bits = identical. |
| Mutual information | `I(X;Y)` per channel | Equals `H(X)` if nothing is lost. |
| Error histogram, bias, maximum | signed error per channel, mean error, max abs | Shows structure that a single number hides. Bias is correctable, spread is not. |
| Perceptual colour difference | CIE delta E on the RGB error | Already used for the chroma shift study (dE 2.96 to 0.82) **[verified]**. |

`H` is the empirical (histogram) entropy in bits per sample, per colour channel; report it per channel and per tile class (glass, tissue edge, tissue) rather than one global value.

## 3. Stage by stage

| Stage | Information lost? | Status |
|---|---|---|
| 1. Original lossy encode (quantizer and deadzone) | **Yes**, but the pre-quantization coefficients and the scanner's raw RGB are not available, so it can only be bounded (section 4) | bound **[derived]** |
| 2. Halo recomputation (strip window) | **No.** The windowed IDWT returns the iSyntax pixels bit for bit for Y, Co and Cg ([iSyntax_to_DICOM_WSI_Transcoding_Claude.md](iSyntax_to_DICOM_WSI_Transcoding_Claude.md), `strip_halo.py`, `windowed_idwt_halo.py`) | expected `H(E) = 0` **[verified]** for the tested frames |
| 3. Wavelet-domain colour transform (YCoCg to YBR_RCT) | **No.** `Cb = -q(Co) - Cg`, `Cr = Cb + Co` is invertible on integers (`Co = Cr - Cb`, `Cg = -q(Co) - Cb`). What changes is accuracy: the result is biased against the pixel-domain conversion (Color_Conversion C2) | measure bias, `H(E)` **[planned]** |
| 4. Viewer's YCoCg to RGB and display | Small rounding and clamping losses; the SDK and the scalar build use the truncating `/2` and no lower clamp, the SIMD path uses floor and saturates | `H(E)` for floor versus truncating **[planned]** |

A bijection preserves Shannon information but can still change the pixels. That is why stage 3 is judged by bias and error entropy, not by "information lost".

## 4. Bounding the original lossy encode (stage 1)

**[derived]** from the encoder rule verified in Philips' `quantanddeadzone.m` ([Philips_Compression_Code_Samples_Claude.md](Philips_Compression_Code_Samples_Claude.md) section 3; [Quantizer_Deadzone_Claude.md](Quantizer_Deadzone_Claude.md)): coefficients with `abs(c) <= deadzone` become zero; the rest are truncated toward zero to a multiple of `2^Quantizer`.

Observed (Quantizer, Deadzone) pairs in the sample headers: Y = `(1,2) (0,0)`; Co and Cg = `(4,16) (2,8) (0,0)`, level 0 first. So only **Y scale 0 and chroma scales 0 and 1** are quantized; the rest are lossless in the coefficient domain.

Upper bound on information discarded per coefficient, assuming every value inside a cell is equally likely **[hypothesis]**:

| Band | Zeroed coefficient (`2*dz + 1` possible values) | Nonzero coefficient (low bits dropped) |
|---|---|---|
| Y scale 0 (Q=1, dz=2) | at most log2(5) = 2.32 bits | exactly 1 bit |
| Co, Cg scale 0 (Q=4, dz=16) | at most log2(33) = 5.04 bits | exactly 4 bits |
| Co, Cg scale 1 (Q=2, dz=8) | at most log2(17) = 4.09 bits | exactly 2 bits |

Real coefficients cluster around zero (roughly Laplacian), so the true loss is below this bound. Multiply by the coefficient counts of `1.isyntax` (the finest Y scale is only 1.55% nonzero, chroma 0.01%, see [Example_iSyntax_File_Claude.md](Example_iSyntax_File_Claude.md)) to get a maximum number of megabytes discarded, to compare with the 88.9 MB file **[planned]**. The worst-case error per coefficient is exactly the deadzone (zeroed) or `2^Q - 1` (truncated); propagating it through the 5/3 synthesis gives a pixel-domain bound **[planned]**.

The header's `LOSSY_IMAGE_COMPRESSION_RATIO = 15` is Philips' own figure for the whole encode.

## 5. What the SDK TIFFs do and do not give

The Philips SDK's LZW TIFFs are lossless exports of the already-decoded iSyntax data. They serve as the independent reference for stages 3 and 4 (which rounding the product uses). They say nothing about stage 1, because the scanner's raw RGB does not exist in them either.

## 6. The tool and its outputs

`tools/v1_analysis/stage_error_report.py` (new; analysis only; the decoder is not touched). Charts are drawn with matplotlib from the repo `.venv`. For each pair of images it reports:
- signed error histograms per colour channel (-3 to +3 plus a tail bin) and the share of exact matches;
- mean error (bias), maximum, `H(E)` in bits per pixel, and delta E;
- the distribution over tiles of the match fraction, by tile class;
- CSV plus PNG output for the team.

Comparisons run: (a) scalar `/2` build versus SDK TIFF; (b) floor `>>1` build versus SDK TIFF; (c) floor versus scalar. Not yet run: our DICOM (OpenJPEG decode) versus the scalar build, and the chroma-shift variants. Always record the build that produced each output (Meson versus CMake), per the repository rules.

## 7. Results: C decoder (both builds) versus the Philips SDK LZW TIFFs (PAS, 2026-12-07)

**[verified]** by `tools/v1_analysis/stage_error_report.py` (new, read-only). Data: `PAS.isyntax` (1.6 GB, a **different scan from `1.isyntax`**; an earlier version of this file wrongly called them the same scan) and the SDK TIFFs `PAS_level{2,3,5}_LZW_cache1G_.tiff` in `iSyntax_DICOM_Conversion_2026/PAS_LZW_TIFF_samples/`. Tiles were decoded by `tools/v1_analysis/run_c_tiles.sh` (label and macro never extracted) at git commit `e11e5e5`: **scalar `/2` build = `builddir/` (meson-default), floor `>>1` build = `build-ssse3/` (meson-ssse3)**. Run folders: `../c_decoder_output/20261207_205438_meson-default_PAS` and `..._205313_meson-ssse3_PAS`. Output (CSV and PNG): `c_decoder_output/archive_from_box_20261210/sdk_compare_PAS/20261207/` (removed from Box 2026-12-10) (`summary.csv`, `per_tile.csv`, `error_hist.csv`, `hist_*.png`, `tiles_identical_*.png`, `RUN_REPORT.txt`).

Sample: 472 tiles of 256 x 256 (30.9 million pixels): level 5 (88 tiles, all inside the TIFF extent), levels 3 and 2 (192 tiles each, a regular 16 x 12 grid). Tile classes come from the SDK tile: glass (RGB range <= 16), tissue (more than half the pixels have min(R,G,B) < 200), edge (the rest): 60 glass, 273 edge, 139 tissue. The tile offset inside each TIFF was found by search; all 12 voting tiles per level agree: level 5 (0,0), level 3 (+1,+1), level 2 (0,0) relative to the padding estimate 765/2^L.

| Comparison (E = first minus second) | Identical pixels | H(E), joint RGB | Bias R, G, B | Max abs E |
|---|---|---|---|---|
| scalar `/2` build vs SDK | **100.000 %** (all 472 tiles, all levels, all classes) | **0 bits/pixel** | 0, 0, 0 | 0, 0, 0 |
| floor `>>1` build vs SDK | 28.66 % | **1.99 bits/pixel** (R 1.50, G 1.00, B 1.50 per channel) | +0.93, +0.47, +0.93 | 255 (wrapped pixels, below) |
| floor vs scalar | the same numbers as the row above, because the scalar build equals the SDK | | | |

- **The SDK's YCoCg to RGB inverse equals the scalar truncating build exactly**, now on 472 tiles and 30.9 million pixels instead of 22 tiles, at all three levels and in glass, edge and tissue tiles. This confirms Color_Conversion_Claude.md C1 on a much larger sample.
- **The floor build is never below the SDK, apart from the wrapped pixels.** The error histogram of floor minus SDK holds only 0, +1 and +2: R and B are 0 in 28.7 %, +1 in 49.7 % and +2 in 21.7 % of pixels; G is 0 in 52.6 % and +1 in 47.4 %. This one-sided shape is the rounding bias (mean +0.93 in R and B, +0.47 in G); dE76 averages 0.42 over all pixels.
- **Wrapped pixels:** 18 channel samples (R 9, G 8, B 1) have floor minus SDK below -3 (up to 255 in magnitude), in level 2 and level 5 tiles. These are pixels whose inverse is below 0: the SDK and the scalar build wrap them (uint8 cast), the SIMD build saturates to 0. Consistent with the earlier two-tile observation in Color_Conversion_Claude.md C1.
- **Per tile:** the share of identical floor pixels is 20 to 30 % in about 340 of the 472 tiles, 30 to 40 % in about 100 and 40 to 50 % in about 27 (`tiles_identical_floor_vs_sdk.png`; the x labels are the lower edge of each 10 % bin). Level 5 has more identical pixels (36.9 %) than levels 2 and 3 (26.1 % and 27.4 %).
- **Shannon reading:** about 2 bits per pixel of side information (a quarter of an 8-bit channel sample, 8 % of a 24-bit pixel) would be needed to turn the floor build's output into the SDK's. The mutual information between the SDK value and the floor value is 3.35 bits (R), 4.06 bits (G) and 3.03 bits (B), against reference marginal entropies of 4.82, 5.04 and 4.48 bits per sample, so the floor build loses about 1.5 bits (R, B) and 1.0 bit (G) of the reference per sample, the same as the per-channel H(E), as expected for a deterministic rounding difference. **No stage here is a true information loss**: the difference is a fixed convention, the bias is correctable (add the known rounding offset), and the scalar output is the SDK output.

### 7b. Our transcoded DICOM versus the SDK (stage 3 on PAS, 2026-12-07)

**[verified]** by `tools/v1_analysis/dicom_vs_sdk_report.py` (new, read-only). Four DICOM variants of `PAS.isyntax`, layers 2 to 5 only (the SDK TIFFs cover levels 2, 3, 5), made with `build-ssse3/isyntax_strip_transcode` at commit `e11e5e5` plus the uncommitted tools of this session, patched OpenJPEG 2.5.4 built into `ext/`, `--threads 8`, `--colour trunc` (the default and the decided convention, Pipeline_Plan_v2 2.2) except variant C. **The build directory (`builddir` versus `build-ssse3`) cannot change these files**: the transcoder reads raw coefficients and converts colour itself in the wavelet domain, so it never calls the library's YCoCg to RGB conversion.
- **A:** `--chroma-ll-shift 0,0` (base): `../c_decoder_output/dicom_out/PAS_A_trunc_noshift/PAS_L{2,3,4,5}.dcm`, 873.31 MB of codestreams, 18.9 s wall.
- **B:** `--chroma-ll-shift 6,4` (the study's **hypothesised** constants for layers 2 and up, applied to all four layers; the study's decision on the correction is still open): `.../PAS_B_trunc_shift6-4/`, 873.37 MB (+0.007 %), 21.7 s wall.
- **C:** `--colour floor --chroma-ll-shift 0,0` (the contrast: floor halving in the wavelet domain): `.../PAS_C_floor_noshift/`, 868.28 MB (-0.6 %), 19.2 s wall.
- **D:** `--chroma-ll-shift 5,3` (the study's layer-0 pair, used as a second point): `.../PAS_D_trunc_shift5-3/`, 873.36 MB, 22.5 s wall.
A copy of all four sets (`PAS_L2` to `PAS_L5.dcm` and `run.log` each, about 0.83 GB per variant) is in the shared folder `iSyntax_DICOM_Conversion_2026/PAS_chroma_correction_example/<variant>/ (renamed 2026-12-10 from PAS_DICOM_variants)`. The transcoder takes one shift pair per run, and layers 0 and 1 have no SDK reference here, so the study's per-layer constants (5,3), (6,3), (6,4) reduce, for layers 2 and up, to the two pairs B and D.
Each frame is decoded with OpenJPEG (Pillow), which applies the inverse RCT, and compared with the SDK TIFF. Alignment by template matching is exact (score 1.00 on six frames per layer; frame pixel 0 sits at TIFF x, y = fx*256 - 193 (layer 2), - 97 (layer 3), - 25 (layer 5)). 547 evenly spaced frames per variant (232, 227 and 88 inside the TIFF at layers 2, 3, 5; 35.8 million pixels; 68 glass, 291 edge, 188 tissue). 14 pixels (|E| >= 32, the SDK's wrapped values) are left out.

| Variant | Identical pixels | H(E), joint RGB | Bias R, G, B | sd R, G, B | dE76 mean (max) |
|---|---|---|---|---|---|
| A, no shift | 0.01 % | 5.99 bits/pixel | -0.37, +2.89, -2.56 | 1.07, 0.85, 1.25 | 3.23 (9.7) |
| B, shift (6,4) | 1.89 % | 5.99 bits/pixel | +1.12, +0.39, +0.94 | 1.07, 0.85, 1.25 | 1.07 (5.8) |
| C, floor halving, no shift | 0.02 % | 5.87 bits/pixel | -0.22, +2.74, -2.41 | 1.05, 0.79, 1.19 | 3.04 |
| D, shift (5,3) | 1.82 % | 5.99 bits/pixel | +0.62, +0.89, +0.44 | 1.07, 0.85, 1.25 | 1.06 |

Per tile class (Cb = mean B-G error, Cr = mean R-G error, dE76 mean): glass A (-4.75, -2.82, 2.79), B (+1.25, +1.18, 1.14), D (+0.25, +0.18, 0.94); edge A (-5.19, -3.10, 3.06), B (+0.81, +0.90, 1.09), D (-0.19, -0.10, 1.01); tissue A (-6.12, -3.69, 3.66), B (-0.11, +0.31, 1.02), D (-1.11, -0.69, 1.18); C: glass (-4.59, -2.65, 2.69), tissue (-5.68, -3.25, 3.38).

- **The wavelet-domain route is near-lossless against the SDK, not exact.** Almost no pixel is identical, and the error is spread over about +-3 levels (histograms `hist_*_layer_*.png`). This is the jitter of the study (sd about 1 level per channel), not a convention difference: it needs about **6 bits/pixel** of side information to repair, three times the 2 bits of the floor-versus-scalar rounding in section 7.
- **The shift only moves the bias.** H(E) and the standard deviations are identical in A and B, because a constant shift translates the error distribution and the entropy of a distribution does not change under translation. The correction removes a known offset (dE76 3.23 to 1.07, max 9.7 to 5.8); it does not reduce the information needed to restore the SDK pixels exactly. This is the clearest example of why bias and error entropy must be reported separately.
- **Tissue versus glass:** the base bias is not constant. Tissue (n = 188 frames): Cb error (B-G) -6.1, Cr error (R-G) -3.7, matching the study's layer-2-and-up values (-6.1, -3.6); glass (68 frames): Cb -4.8 and Cr -2.8. With (6,4), tissue is left at Cb -0.1, Cr +0.3 (dE 1.02) and glass is over-corrected to Cb +1.2, Cr +1.2 (dE 1.14); with (5,3) the order reverses: glass and edge are nearly exact (Cb +0.25 and -0.19) and tissue is under-corrected (Cb -1.1, Cr -0.7, dE 1.18). The overall R and B bias of about +1 level in variant B is this glass over-correction plus the luma effect of a chroma shift (G falls by (kb+kr)/4 = 2.5 levels, R rises by kr minus that, B by kb minus that). A single pair cannot fit both classes. **[derived]** from the table above.
- **Both pairs sit at the jitter floor.** B and D give the same overall dE76 (1.07 and 1.06) even though their chroma biases differ by about 1 level, because the remaining spread (sd 0.85 to 1.25 levels per channel) alone puts dE76 near 1. Further tuning of the constants cannot lower dE much below 1; only the jitter itself (the rounding noise of the wavelet-domain conversion) could, and that is the 6 bits/pixel above.
- **Floor halving in the wavelet domain (C) is slightly closer to the SDK than truncation (A):** mean dE 3.04 versus 3.23, tissue Cb bias -5.68 versus -6.12, error entropy 5.87 versus 5.99 bits/pixel, and 0.6 % smaller files. This does not contradict the SDK finding of section 7: the truncating halving is the SDK's pixel-domain inverse, but in the wavelet domain neither rounding reproduces that pixel result, and floor happens to drift less. **[verified]** as a measurement; the reason is **[hypothesis]**: not investigated.
- **Strictly no information is lost** by the wavelet-domain colour step (the transform is invertible on integers), but the decoded RGB cannot match the SDK exactly because the stock decoder undoes the transform after the IDWT, in a different order of rounding from the one that produced the iSyntax pixels.

**Not yet measured:** stage 2 (halo) on PAS (it is verified bit-exact on `1.isyntax` frames; this comparison includes its result but cannot separate it from the colour step), the stage 1 bound of section 4 times the real coefficient counts, levels 0 and 1 (the level-1 SDK TIFFs are truncated, and the level-0 software TIFF is subsampled and lossy), per-class or per-frame shift constants, and whether floor halving (C) should replace truncation in the wavelet domain. The tile samples are regular, not random; layer 2 covers about 3 % of its frames.

## 8. Status and rerun

- The SDK TIFFs and `PAS.isyntax` are in `iSyntax_DICOM_Conversion_2026/` (placed there by the owner on 2026-12-07; only `1.isyntax` and `PAS.isyntax` are in the shared example folder, on purpose).
- Rerun: `tools/v1_analysis/run_c_tiles.sh meson-default <PAS.isyntax> <tile list>` and the same with `meson-ssse3`, then `.venv/bin/python3 -B -I tools/v1_analysis/stage_error_report.py --scalar-run ... --floor-run ... --tiff-dir ... --out ...`.
- Earlier tool: `tools/v1_analysis/compare_sdk_tiff_tiles.py` (22 tiles); the new tool supersedes it for statistics.
- DICOM comparison rerun: build as in `tools/transcode_tests/build_patched_openjpeg.sh` then `build_strip_transcoder.sh`; `build-ssse3/isyntax_strip_transcode <PAS.isyntax> --layers 2-5 --threads 8 --chroma-ll-shift KB,KR --dicom <dir>`; then `.venv/bin/python3 -B -I tools/v1_analysis/dicom_vs_sdk_report.py --variant NAME=<dir> ... --tiff-dir ... --out ...`. Output of 2026-12-07: `iSyntax_DICOM_Conversion_2026/sdk_compare_PAS/20261207_dicom/`.
