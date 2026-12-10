# JPEG 2000 comparison, "jaggies" metrics (blocking, edge-local error, spatial Delta E, 400 % montages), smoothing test and 256-px tile seams

Tools: [jp2k_baseline_test.py](../tools/v1_analysis/jp2k_baseline_test.py), [jaggies_metrics.py](../tools/v1_analysis/jaggies_metrics.py), [seam_test.py](../tools/v1_analysis/seam_test.py) (new, read-only on the TIFFs). Same Huron crops (3 tissue + 1 glass, 4096 x 4096) as [JPEG_Baseline_Comparison_Claude.md](JPEG_Baseline_Comparison_Claude.md). Run 2026-12-09. Raw output (CSV and reports): `../c_decoder_output/forward_encode_20261209/{jp2k_s10,jp2k_s2,jag_s10,jag_s2,jag_s10_blur1.0,seam_s10,seam_s2}/` (`report.txt`, `errors.csv` / `jaggies.csv` / `seams.csv`). **All montage PNGs are in the Box folder `iSyntax_DICOM_Conversion_2026/jaggies_montages_20261209/` (subfolders `jag_s10`, `jag_s2`, `jag_s10_blur1.0`, `seam_s10`, `seam_s2`; README.txt there lists the row order).**

**Evidence labels:** **verified** = measured here; **hypothesis** = untested. The metric definitions are mine (the cited literature measures are related, not reproduced).

## 1. JPEG 2000 on the uncompressed crops (OpenJPEG via Pillow, 9/7 + ICT, 6 resolutions, 64 x 64 code-blocks, one layer)

Pairs are Slide10 | Slide2, tissue mean of three crops.

| Codec | Tissue bits/pixel | RMS R / G / B (Slide10) | Delta E76 mean | Delta E76 p99 | Max error | Error entropy |
|---|---|---|---|---|---|---|
| JPEG 2000 lossless (5/3, RCT) | 10.74 \| 10.19 | 0 | 0 | 0 | 0 | 0 |
| JPEG 2000 lossy, rate 12:1 | 2.00 \| 2.00 | 1.96 / 1.59 / 2.05 | 1.30 \| 1.17 | 3.68 \| 3.17 | 15 \| 17 | 2.92 \| 2.82 |
| JPEG 2000 lossy, rate 8:1 | 3.00 \| 3.00 | 1.59 / 1.23 / 1.70 | 1.10 \| 0.98 | 3.06 \| 2.64 | 12 \| 10 | 2.61 \| 2.50 |
| JPEG 2000 lossy, PSNR target 42 dB | 1.44 \| 1.18 | 2.20 / 1.87 / 2.30 | 1.42 \| 1.36 | 3.96 \| 3.58 | 20 \| 23 | 3.12 \| 3.14 |
| JPEG 2000 lossy, PSNR target 46 dB | 3.15 \| 2.71 | 1.50 / 1.20 / 1.65 | 1.04 \| 1.03 | 2.74 \| 2.77 | 10 \| 11 | 2.57 \| 2.57 |
| *for reference:* JPEG Q90 4:4:4 | 1.94 \| 1.96 | 2.30 / 2.13 / 2.59 | 1.54 \| 1.41 | | 28 \| 29 | 3.25 \| 3.15 |
| *for reference:* JPEG Q95 4:4:4 | 3.14 \| 3.10 | 2.05 / 1.77 / 2.26 | 1.36 \| 1.24 | | | 3.05 \| 2.94 |

- **Verified:** at the same bits per pixel lossy JPEG 2000 has a lower error than baseline JPEG 4:4:4 (2.0 bits: Delta E76 1.30 against 1.54 for Q90; 3.0 bits: 1.10 against 1.36 for Q95) and about half the maximum error (15 against 28).
- **Lossless costs 10 to 11 bits per tissue pixel** because the uncompressed Huron data carry scanner noise, against 3.1 for our Q2 pipeline: Q2 removes the noise-like fine coefficients.
- **Whole-slide sizes are not reliable for lossy JPEG 2000 and are not tabulated.** Rate mode spends the same bits on glass (2.0 or 3.0 bits per pixel); PSNR mode spends almost none (0.00 and 0.58 bits per pixel on glass), because a noise level below the target is not coded. A production encoder would sit between the two.

## 2. Is "absent in Q90 and Q80" correct? No (verified on these crops)

Definitions: see the header of `jaggies_metrics.py`. BR = blockiness ratio (1.00 = no more blocking than the original; the control at grid phase 3 should read 1.00; it reads 0.93 to 0.98 for JPEG, i.e. a systematic offset of up to 0.07 that I have not explained, so differences smaller than about 0.1 are not meaningful). Pairs are Slide10 | Slide2.

| Codec | Luma blocking BR | Chroma blocking (16 px grid) | Edge rms / non-edge rms | Luma error on edges p99, max | Spatial Delta E mean, p99 |
|---|---|---|---|---|---|
| JPEG Q80 4:4:4 | 1.48 \| 1.39 | 2.69 \| 2.61 | 3.45 / 2.66 \| 3.31 / 2.54 | 6.3, 16 \| 6.0, 19 | 0.63, 1.51 \| 0.64, 1.54 |
| JPEG Q90 4:4:4 | 1.27 \| 1.23 | 2.16 \| 2.13 | 2.92 / 2.31 \| 2.73 / 2.16 | 5.3, 13 \| 4.9, 14 | 0.42, 1.00 \| 0.42, 1.00 |
| JPEG Q95 4:4:4 | 1.11 \| 1.10 | 1.79 \| 1.77 | 2.47 / 2.01 \| 2.28 / 1.87 | 4.3, 9 \| 4.0, 7 | 0.29, 0.69 \| 0.30, 0.70 |
| JPEG Q80 4:2:0 | 1.47 \| 1.39 | 2.55 \| 2.48 | 4.28 / 3.02 \| 4.24 / 2.93 | 6.4, 16 \| 6.0, 19 | 1.10, 3.18 \| 1.09, 2.99 |
| JPEG Q90 4:2:0 | 1.27 \| 1.23 | 2.42 \| 2.28 | 3.72 / 2.69 \| 3.63 / 2.58 | 5.4, 12 \| 4.9, 14 | 0.84, 2.43 \| 0.83, 2.32 |
| JPEG Q95 4:2:0 | 1.11 \| 1.11 | 2.03 \| 1.96 | 3.15 / 2.37 \| 3.03 / 2.26 | 4.3, 9 \| 4.0, 7 | 0.64, 1.82 \| 0.63, 1.79 |
| JPEG 2000 lossy 12:1 | 1.00 \| 1.00 | 0.98 \| 0.98 | 2.04 / 1.87 \| 1.91 / 1.74 | 2.9, 7 \| 2.9, 7 | 0.35, 0.88 \| 0.34, 0.84 |
| JPEG 2000 lossy 8:1 | 1.00 \| 1.00 | 0.99 \| 0.99 | 1.60 / 1.52 \| 1.50 / 1.39 | 2.1, 4 \| 2.1, 4 | 0.27, 0.65 \| 0.23, 0.58 |
| Philips Q2 | 1.00 \| 1.00 | 0.95 \| 0.96 | 2.53 / 1.99 \| 2.42 / 1.91 | 3.2, 7 \| 3.2, 7 | 0.60, 1.58 \| 0.64, 1.67 |

1. **Block structure is measurable at every JPEG setting, including Q90 and Q95:** the luma gradient across 8-pixel block boundaries is 1.27 times (Q90) and 1.11 times (Q95) what the original shows, 1.4 to 1.5 times at Q80. Chroma blocking is about twice the original even at Q90 4:4:4. Blocking falls with quality but is not absent. **Whether it is visible to a pathologist is not answered by these numbers** (hypothesis: the Huron images are soft at 0.225 um per pixel and hide it; sharper slides may show more).
2. **Errors concentrate on edges:** JPEG error on edge pixels is 1.3 to 1.5 times that elsewhere (4:2:0: 1.4 to 1.5 times), against 1.09 times for JPEG 2000 and 1.2 for Q2. At Q80 up to 0.17 % of edge pixels are off by 8 levels or more in luma (none for JPEG 2000 or Q2).
3. **4:2:0 is the clear chroma problem:** spatial Delta E p99 is 2.4 to 3.2 for 4:2:0 at Q80 to Q90 against 1.0 to 1.5 for 4:4:4, and the montages show coloured fringes along nuclear edges in the error maps (green and red lines), not present for 4:4:4 or JPEG 2000.
4. **JPEG 2000 and Q2 show no blocking** (BR 1.00 both) and the smallest edge excess, as expected: neither has a block grid. Q2 has a visible loss of chroma detail (chroma16 reads 0.95, an index of blur not of blocking) and a larger spatial Delta E (0.60 to 0.64) than JPEG 2000 at the same rate, as the quantizer removes chroma fine scales.
5. **The montages** (`montage_window*_row*_col*.png`, left decoded at 5x nearest neighbour, right |error| x 8, rows: original, 6 JPEG variants, 2 JPEG 2000 variants, Q2) are the basis for a visual check by the team. In window 1 of Slide10 the 4:2:0 error maps show coloured lines at the nuclear edges; I did not see 8 x 8 tiles by eye at this zoom.

## 3. Metrics from the literature (my recollection, not a review) and what is covered

Wang, Bovik and Evans blind blockiness (2002) and GBIM (Wu and Yuen) are of the kind used in item 1 (my BR is a simplified boundary-to-interior gradient ratio, normalised by the original). Ringing/blur: Marziliano et al. (2002/2004). Perceptual: S-CIELAB (Zhang and Wandell, 1997), SSIM, LPIPS. No validated pathology-specific "jaggies" metric is known to me; reader studies are the usual evidence. **Not done:** ringing/mosquito-noise metric, SSIM/LPIPS, the published S-CIELAB filters (mine are Gaussians with sigma 0.6 / 1.2 / 2.4 px, a hypothesis-level stand-in), the pipeline variant D (Q2 plus wavelet-domain conversion; it adds a near-uniform bias and no spatial structure, so I expect the Q2 row, but that is untested), blind tests on real Philips tiles, and a reader study.

## 4. Does a smoothing filter at the scanner change the edge error? Yes (verified, Slide10 only)

"Edge" in section 2 means image-content edges (the 5 % of pixels with the largest Sobel luma gradient of the reference: nuclear outlines, fibres), not tile or frame edges. The test: each tissue crop was Gaussian-smoothed (sigma 1.0 px) **before** coding, and the smoothed crop was the reference (`jaggies_metrics.py ... 4096 3 1.0`; output `jag_s10_blur1.0/`). Tissue means, unsmoothed -> smoothed:

| Codec | Edge rms | Edge luma p99 / max | Luma blocking BR | Spatial Delta E mean |
|---|---|---|---|---|
| JPEG Q90 4:4:4 | 2.92 -> 1.47 | 5.3 / 13 -> 2.3 / 5 | 1.27 -> 1.27 | 0.42 -> 0.34 |
| JPEG Q90 4:2:0 | 3.72 -> 2.22 | 5.4 / 12 -> 2.3 / 5 | 1.27 -> 1.27 | 0.84 -> 0.71 |
| JPEG 2000 12:1 | 2.04 -> 0.64 | 2.9 / 7 -> 1.0 / 2 | 1.00 -> 1.00 | 0.35 -> 0.13 |
| Philips Q2 | 2.53 -> 1.60 | 3.2 / 7 -> 2.6 / 5 | 1.00 -> 0.98 | 0.60 -> 0.46 |

- **Confirmed:** the edge error roughly halves (JPEG) or falls by two thirds (JPEG 2000) with 1 px smoothing; the largest edge errors fall from 12 to 16 levels to 5 to 7. Any smoothing, sharpening or denoising in the scanner, or optics that are softer than the Huron's, changes this metric strongly, so absolute values are not transferable to Philips slides.
- **Not changed:** the blocking ratio is normalised by the original's own gradients and stays at 1.27 (Q90): the block structure is still there, only its absolute amplitude is smaller (I did not measure the amplitude). Chroma blocking was also unchanged (2.16 -> 2.27).
- Philips Q2 changes least because its error is mainly the removed fine-scale chroma and luma, not edge ringing.
- The Huron's own optics and any processing it applies are unknown; I did not test sharpening (unsharp mask would raise the edge error).

## 5. Tile seams at 256 x 256 (verified, both slides; `seam_test.py`, output `seam_s10/`, `seam_s2/`)

Each 256 x 256 tile of the uncompressed region (3840 x 3840, on the frame grid the transcoder needs) is coded independently. Slide10 | Slide2, mean of three tissue crops. "Seam gradient ratio" = the luma step across a tile boundary relative to steps elsewhere, divided by the same ratio in the original (1.00 = no seam; control line at an interior position in brackets). "Boundary error ratio" = rms error in the pixel column next to a boundary divided by the error in tile interiors.

| Codec, every tile coded alone | Boundary error ratio (d = 0) | Seam gradient ratio (control) | Mean-error step across boundary, luma / chroma (interior values) |
|---|---|---|---|
| JPEG Q90 4:4:4 | 1.00 \| 1.01 | 1.22 \| 1.19 (0.97) | 0.03 / 0.08 (0.03 / 0.08) |
| JPEG Q90 4:2:0 | 1.06 \| 1.06 | 1.23 \| 1.19 (0.96) | 0.04 / 0.17 (0.04 / 0.19) |
| JPEG 2000 lossy 12:1 | **1.20 \| 1.22** | **1.22 \| 1.22** (1.00) | 0.05 / 0.09 (0.04 / 0.08) |
| JPEG 2000 lossy 8:1 | **1.22 \| 1.25** | **1.08 \| 1.07** (1.00) | 0.04 / 0.07 (0.03 / 0.06) |
| Q2 + our pipeline (variant D) | 1.00 \| 0.99 | 1.01 \| 1.01 (1.00) | 0.13 / **0.80** (0.05 / 0.20) \| 0.13 / **0.78** (0.05 / 0.20) |
| *control:* JPEG 2000 12:1, one stream | 1.01 \| 1.01 | 1.00 \| 1.00 | 0.04 / 0.07 |
| *control:* Q2 alone, no tiles | 0.98 \| 0.97 | 1.01 \| 1.00 | 0.04 / 0.09 |

1. **Independently coded lossy JPEG 2000 tiles do have seams:** the error in the pixels next to a boundary is 20 to 25 % larger than inside, and the luma step across a boundary is 22 % (12:1) or 8 % (8:1) above the original's. The control (same codec, one stream) shows none.
2. **JPEG's "seam" is not a tile effect.** 256 is a multiple of 8 and 16, so the tile boundary coincides with a block boundary and the 1.2 ratio is the ordinary blocking of section 2 (the 8-pixel control phase also reads high there); the boundary error ratio is 1.00 (4:4:4).
3. **Our lossless pipeline (frames) shows no gradient seam (1.01) and no excess error at the boundary,** as expected for lossless coding of a conversion that is exact in the interior. **It does show a small chroma step between neighbouring frames:** the mean chroma error differs by about 0.8 levels (rms over boundary segments) across a frame boundary, against 0.2 inside frames; luma 0.13 against 0.05. **Hypothesis:** each frame's wavelet-domain conversion accumulates a slightly different bias (it depends on the frame's content and mirror edges), and the single chroma LL shift cancels only the average. It is under 1 level, far below the 20 to 25 % error excess of tiled lossy JPEG 2000 in terms of steps, but it is a real, regular pattern on a 256 px grid, so whether it is visible in flat regions (for example glass, large uniform stroma) should be looked at on real Philips tiles. Per-frame shift constants (computed from the frame's own bias) would remove it; not tried.
4. **Montages** (`seam_montage_corner*_row*_col*.png`; windows are 64 x 64 px centred on a tile corner, red ticks in the margins mark the boundary, left decoded, right |error| x 8): in the one I opened (Slide10, corner at region row 2048, col 1792) I see no discontinuity by eye in any row. The 20 to 25 % boundary error excess of tiled JPEG 2000 is not visible at this zoom either.

Limits: seam statistics use the Huron source (soft optics, so edge steps are small); one lossy tile setting per rate; the montage windows were chosen for edge content at corners, not for flat areas, which is where a chroma step would show.

## Rerun

```bash
.venv/bin/python3 -B -I tools/v1_analysis/jp2k_baseline_test.py <uncompressed.tif> <outdir> [crop=4096] [ntissue=3] [specs=12,8,d42,d46]
.venv/bin/python3 -B -I tools/v1_analysis/jaggies_metrics.py <uncompressed.tif> <outdir> [crop=4096] [ntissue=3] [blur_sigma_px=0]
.venv/bin/python3 -B -I tools/v1_analysis/seam_test.py <uncompressed.tif> <outdir> [crop=4096] [ntissue=3]
```

About 90 s, 8.5 min (jaggies; 100 s when run alone) and 70 s per slide.
