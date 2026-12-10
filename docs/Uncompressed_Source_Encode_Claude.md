# What the Philips quantizer and deadzone discard from an unquantized source (stage 1)

Tool: [tools/v1_analysis/encode_uncompressed_q2.py](../tools/v1_analysis/encode_uncompressed_q2.py) (new, read-only on the TIFFs). Builds on [Forward_Encoder_Test_Claude.md](Forward_Encoder_Test_Claude.md) (the forward transform is confirmed against stored coefficients there) and fills the "unmeasurable" stage 1 of [Shannon_Information_Metrics_Claude.md](Shannon_Information_Metrics_Claude.md). Run 2026-12-09; NumPy only, no decoder build involved. Raw output: `../c_decoder_output/forward_encode_20261209/{s10,s2}/` (`report.txt`, `errors.csv`, `coefficients.csv`, `error_hist.csv`).

**Evidence labels:** **verified** = measured here; **from code** = Philips `.m` as summarised in [Philips_Compression_Code_Samples_Claude.md](Philips_Compression_Code_Samples_Claude.md); **hypothesis** = untested explanation.

## Sources and pipeline

- Two uncompressed H&E whole-slide TIFFs from BioImage Archive S-BIAD3807 (Huron MACROscan LE2.0 v1.5, 8-bit RGB, BigTIFF, no compression, no ICC profile, 0.225 um/pixel): **Slide10** (24,108 x 23,260 px, 1.87 GB) and **Slide2** (27,016 x 50,736 px, 6.08 x 11.42 mm, scanned 2025-03-07, 4.57 GB, all four pages' tile data verified to lie inside the file). Licence not stated on the record. Neither is a Philips scan: the numbers say what the Philips quantizer *would* discard from this kind of source, not what it discarded in any Philips file.
- Per crop of 4096 x 4096 px (three most tissue-rich crops plus one glass crop per slide; chosen by a luma threshold on a thumbnail, no manual selection): RGB to YCoCg with Philips `rgb2ycocg.m` rounding (`fix`, **from code**) -> zero padding `(3<<6)-3 = 189` px on every side -> Philips forward 5/3, 6 levels, valid coefficients only -> quantizer and deadzone -> iSyntax-style decoder (the inverse lifting with the decoder's edge handling, Y made absolute) -> truncating YCoCg-to-RGB inverse (the Philips SDK convention, Shannon doc section 7) -> clamp to 0..255.
- Variants: **none** (control), **Q1** (`[0 4;0 2]` / `[0 16;0 8]`), **Q2** (the real set of both example headers, `Quality=2`), **Q2 deadzone only** (all Q = 0), **Q2 quantizer only** (all deadzones = 0). The rule is `abs(c) <= dz -> 0`, then `fix(c / 2^Q) * 2^Q` (**from code**).
- **Control (verified):** the `none` variant returns every pixel of every crop exactly (0 errors, 0 clipped), including the image border. So the padding, the forward transform, the decoder-style inverse and the colour round trip are all consistent; every error below comes from the quantizer and deadzone alone.
- **Information discarded** is the zero-order quantity H(C) - H(Q(C)) = H(C | Q(C)) bits, computed exactly per (colour, scale) pool of coefficients (Q is a function of C). It ignores spatial context, so it is an upper-level bookkeeping number, not a coded size. All bits per pixel below are per image pixel, summed over the three colours.

## Result 1: pixel error of the real set (Q2), tissue crops (verified)

| | Slide10 | Slide2 |
|---|---|---|
| Pixels exactly equal in all three channels | 1.3 % | 1.3 % |
| Bias R / G / B (levels) | -0.03 / +0.26 / -0.44 | +0.04 / +0.30 / -0.46 |
| RMS error R / G / B (levels) | 2.06 / 1.83 / 2.14 | 2.10 / 1.61 / 2.07 |
| Largest error (levels) | 18 | 19 |
| Error entropy H(E), per channel / joint over R,G,B (bits) | 3.02 / 8.94 | 2.95 / 8.79 |
| Delta E76, mean / 99th percentile | 1.56 / 4.82 | 1.45 / 4.30 |
| Coefficient entropy before to after (bits/pixel) | 11.55 to 3.04 | 11.16 to 3.01 |
| Reconstructed RGB outside 0..255 before clamping | 2.8 % of pixels | 1.0 % |

Delta E76 uses an sRGB assumption (no ICC profile in the files) and a fixed random sample of 1 million pixels per crop (**a regular stride is biased:** the quantizer error depends on the pixel phase, and stride-4 grids starting at offsets 0, 1, 2, 3 gave mean Delta E 1.67, 1.36, 1.67, 1.72 on one crop against 1.69 for all pixels; the first version of this document used a stride-4 grid and was within about 0.05 of the corrected values). The error is spread over about +-4 levels (pooled over all four crops of each slide; see `error_hist.csv`; for R: -2 11 %, -1 18 %, 0 21 %, +1 19 to 20 %, +2 11 to 12 %; for G the peak is 26 % at 0; for B the distribution is skewed negative, -1 holds 23 %; only 0.5 to 3 % of pixels are off by 5 or more levels); **the joint entropy is close to three times the per-channel entropy, so the three channel errors are nearly independent.** Glass crops are gentler: Q2 on Slide10 glass gives rms 1.67 / 1.28 / 1.55, Delta E76 mean 1.03, coefficient entropy 8.91 to 1.53 bits/pixel; Slide2 glass 1.69 / 1.45 / 1.65, 1.13, 9.44 to 1.91.

## Result 2: where the loss comes from (verified)

| Tissue crops | Slide10: rms R/G/B, Delta E76 mean, entropy after | Slide2: same |
|---|---|---|
| Q1 | 1.84 / 1.45 / 1.87, 1.49, 4.61 | 1.81 / 1.23 / 1.74, 1.38, 4.59 |
| Q2 | 2.06 / 1.83 / 2.14, 1.56, 3.04 | 2.10 / 1.61 / 2.07, 1.45, 3.01 |
| Q2 deadzone only | 2.05 / 1.79 / 2.11, 1.55, 3.16 | 2.07 / 1.60 / 2.00, 1.44, 3.11 |
| Q2 quantizer only | 1.71 / 1.49 / 1.78, 1.31, 3.89 | 1.66 / 1.27 / 1.67, 1.18, 3.85 |

- **The deadzone does almost all of the work.** Deadzone alone reproduces Q2's error to within 0.02 levels rms and removes 8.4 of the 8.5 bits per pixel that Q2 removes; the quantizer alone removes 7.7 and gives a smaller error. The two do not add: Q2's error is the deadzone's, with a little more.
- **Q1 differs from Q2 only in the luma at scale 0 (Q2 adds Q = 1, deadzone 2 there)**: that single change moves the rms by about 0.2 to 0.4 levels and the coefficient entropy by 1.6 bits per pixel.

Per band, Q2, three tissue crops of Slide10 (Slide2 within about 0.4 bits):

| Colour, scale | Zero coefficients before to after | Discarded (bits/pixel) | Remaining (bits/pixel) |
|---|---|---|---|
| Y, 0 | 31 % to 77 % | 1.57 | 1.22 |
| Co, 0 | 32 % to 100 % | 2.70 | 0.00 |
| Cg, 0 | 33 % to 100 % | 2.78 | 0.01 |
| Co, 1 | 29 % to 98 % | 0.73 | 0.04 |
| Cg, 1 | 28 % to 97 % | 0.74 | 0.05 |
| all other scales (0,0) | unchanged | 0 | 0.4 to 0.8 per colour at scale 1 to 2, falling quickly |

Total discarded 8.5 of 11.55 bits per pixel (Slide2: 8.2 of 11.16). **Chroma scale 0 alone accounts for about 64 % of it, chroma scales 0 and 1 together for about 82 %, and the luma finest scale for the remaining 18 %.**

## Result 3: the real Philips files are much smoother at the finest luma scale (verified numbers, hypothesis for the cause)

After Q2, the Huron crops still have **about 23 % non-zero luma coefficients at scale 0**, whereas the real iSyntax files hold **1.45 % (`1.isyntax`) and 1.92 % (`10.isyntax`)** ([Forward_Encoder_Test_Claude.md](Forward_Encoder_Test_Claude.md)). The chroma agrees much better (finest scale 100 % zero in both; scale 1 non-zero about 0.5 to 2.6 % here, 1.1 to 3.2 % in the real files). **Hypothesis:** the Philips scan chain is smoother at the finest scale than the Huron images, through the optics and sensor, a pre-filter or denoise before the transform, or the different sampling (0.225 um here against 0.25 um). I cannot tell which from these data. A direct consequence: the 8.5 bits per pixel discarded here are probably an **overestimate** of what Philips' quantizer discards from its own scans, mostly in the luma.

## Limits

- Two slides, one scanner, 12 crops of 4096 px; a needle biopsy with poor fixation (the owner's description), so tissue statistics may be unrepresentative.
- The original Philips colour forward transform is **inferred** (`fix`), not observable.
- The clamp to 0..255 hides some error (up to 2.8 % of tissue pixels leave the range); the Philips scalar decoder build would wrap negative values instead (CLAUDE.md, build notes). I report the clamped result.
- The bias pattern (blue about -0.45, green about +0.3) is the same on both slides and with the deadzone alone; **hypothesis:** the truncation toward zero of small chroma coefficients combined with the asymmetric colour lifting. Not tested.
- Entropy numbers are zero-order, per pixel summed over colours; spatial context (Hulsken, EBCOT) would code fewer bits.

## Rerun

```bash
.venv/bin/python3 -B -I tools/v1_analysis/encode_uncompressed_q2.py <uncompressed.tif> <outdir> [crop=4096] [levels=6] [ntissue=3]
```

Each slide takes about 75 s. Charts are not produced yet; `error_hist.csv` holds the per-channel error counts for every variant.
