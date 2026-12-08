# Shannon-like metrics for information loss along the iSyntax to display pipeline

Companion to [CLAUDE.md](../CLAUDE.md). Written 2026-12-07 as a framework and a plan: **nothing in this file has been measured yet** (see section 7). It answers one question: at each stage from the scanner's RGB to the viewer's display, **is information lost, or is the output merely different?** PSNR-style numbers mix the two.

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

## 6. Planned tool and outputs

New file `tools/v1_analysis/stage_error_report.py` (analysis only; the decoder is not touched). For each pair of images it reports:
- signed error histograms per colour channel (-3 to +3 plus a tail bin) and the share of exact matches;
- mean error (bias), maximum, `H(E)` in bits per pixel, and delta E;
- the distribution over tiles of the match fraction, by tile class;
- CSV plus PNG output for the team.

Comparisons: (a) scalar `/2` build versus SDK TIFF; (b) floor `>>1` build versus SDK TIFF; (c) our DICOM `1_L0.dcm` (OpenJPEG decode) versus the scalar build; (d) optionally the chroma-shift variants. Always record the build that produced each output (Meson versus CMake), per the repository rules.

## 7. Status and prerequisites

- **Not yet run.** The SDK TIFFs `PAS_level{2,3,5}_LZW_cache1G_.tiff` and the earlier `*_PAS` decoder runs are not on this machine. The owner plans to place the TIFFs, and `PAS.isyntax` if found, under `iSyntax_DICOM_Conversion_2026/` and then ask for the analysis (2026-12-07).
- `1.isyntax` is the same scan as PAS (v1); the C decoder must be rerun for both builds to produce the comparison tiles (`tools/run_c_decoder.sh`, [Running_C_Decoder_Claude.md](Running_C_Decoder_Claude.md)).
- Existing comparison tool: `tools/v1_analysis/compare_sdk_tiff_tiles.py` (reports the identical-pixel share and a per-channel difference histogram per tile); the new tool extends it.
