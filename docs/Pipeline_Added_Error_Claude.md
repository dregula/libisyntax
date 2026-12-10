# Predicted error added by the iSyntax to DICOM JPEG 2000 pipeline (wavelet-domain colour conversion)

Tool: [tools/v1_analysis/pipeline_added_error.py](../tools/v1_analysis/pipeline_added_error.py) (new, read-only on the TIFFs; no decoder code). Builds on [Forward_Encoder_Test_Claude.md](Forward_Encoder_Test_Claude.md) and [Uncompressed_Source_Encode_Claude.md](Uncompressed_Source_Encode_Claude.md); the colour method is in [Color_Conversion_Claude.md](Color_Conversion_Claude.md) and the shift study on real slides in [Chroma_LL_Shift_Study_Claude.md](Chroma_LL_Shift_Study_Claude.md). Run 2026-12-09/10. Raw output: `../c_decoder_output/forward_encode_20261209/{pipe_s10,pipe_s2}/` (`report.txt`, `pipeline_errors.csv`).

**Evidence labels:** **verified** = measured in this simulation; **hypothesis** = untested explanation.

## What was simulated

Source: the uncompressed Huron slides (Slide10, Slide2), the same three tissue crops and one glass crop of 4096 x 4096 px as before.

1. Philips Q2 encode and iSyntax-style decode (as in Uncompressed_Source_Encode_Claude.md) gives the YCoCg planes `out_k` of every DICOM layer k.
2. **Reference "iSyntax / SDK" image:** the truncating YCoCg to RGB of `out_k`, clamped (the Philips SDK convention).
3. **Pipeline:** each 256 x 256 frame of `out_k`, on a grid that satisfies `(i0 + 3) % 32 == 0` (see the alignment rule in CLAUDE.md), is transformed with the standard JPEG 2000 5/3 (5 levels, mirror at the frame edges). Every band is converted in the wavelet domain exactly as `colour_convert` in `src/transcode/strip_transcoder.cpp`: `Cb = -qhalf(Co) - Cg`, `Cr = Cb + Co`, `Y' = Y`, DC shift -128 on the LL of Y', with `qhalf` truncating toward zero (`trunc`) or flooring (`floor`) and optional constants added to the LL of Cb and Cr. Lossless JPEG 2000 returns the converted planes exactly, so the planes are inverse-transformed directly. A viewer then applies the inverse RCT (`G = Y' - ((Cb + Cr) >> 2)`, `R = Cr + G`, `B = Cb + G`, plus 128) and clamps.
4. A constant added to the LL band is a constant added to every pixel of the frame (exact for the reversible 5/3), so the shifted variants are the unshifted one plus constants on the Cb and Cr planes.
5. **Added error** = pipeline RGB minus the iSyntax / SDK RGB of the same layer. **Total error** (layer 0 only) = pipeline RGB minus the original RGB.
6. **Coded size** = OpenJPEG lossless size of the unclamped planes (Y' - 128, Cb, Cr) per frame (5 levels, 64 x 64 code-blocks, one codestream per frame).

Variants: A truncating, no shift; B truncating, shift (6,4); C flooring, no shift; D truncating, shift (5,3); E truncating, shift = the negative rounded mean chroma bias of the unshifted variant per layer (measured on the tissue crops: layer 0 (5,3), layer 1 (5 or 6, 3), layer 2 (6,4), layer 3 (6, 3 or 4)).

## Result 1: the pipeline's total error at full resolution (layer 0, tissue, verified)

| | Slide10 | Slide2 |
|---|---|---|
| Q2 alone (iSyntax / SDK decode): rms R / G / B, Delta E76, H(E) per channel | 2.08 / 1.85 / 2.17, 1.58, 3.04 | 2.11 / 1.62 / 2.08, 1.46, 2.96 |
| Pipeline A, truncating, no shift | 2.26 / 3.27 / 3.70, **3.28**, 3.11 | 2.25 / 3.28 / 3.62, **3.44**, 3.04 |
| Pipeline B, shift (6,4) | 2.37 / 1.90 / 2.32, 1.69, 3.10 | 2.47 / 1.70 / 2.23, 1.57, 3.03 |
| Pipeline C, flooring, no shift | 2.24 / 3.23 / 3.65, 3.23, 3.11 | 2.22 / 3.05 / 3.40, 3.14, 3.04 |
| Pipeline D, shift (5,3) | 2.23 / 2.02 / 2.26, **1.69**, 3.11 | 2.30 / 1.87 / 2.16, **1.60**, 3.04 |
| Coded size, tissue / glass, bits per pixel (all variants) | 3.12 / 1.60 | 3.05 / 1.99 |
| Estimated whole slide (tissue fraction 10.0 % / 5.2 %) | 123 MB | 350 MB |

(The first lines of the first column differ slightly from the Q2 document because this simulation uses a 3840 x 3840 sub-region of each crop, a whole number of 256-px frames on the aligned grid.)

Reading: **with a good chroma LL shift the pipeline adds about 0.1 Delta E76 and 0.1 to 0.2 levels rms to what Q2 already removes (total Delta E76 about 1.6 to 1.7); without it the total Delta E76 doubles to 3.3 to 3.4**, almost entirely a bias (green +2.7, blue -2.9 levels on tissue, with Q2 alone showing -0.04, +0.25, -0.44). Truncating and flooring `qhalf` are equivalent here (3.28 and 3.23). The coded size does not depend on the variant.

## Result 2: the added error alone, against the iSyntax / SDK image, by layer (Delta E76, tissue | glass; verified)

| Layer | A no shift | B shift (6,4) | C floor, no shift | D shift (5,3) | E per-layer constants |
|---|---|---|---|---|---|
| **Slide10** 0 | 2.70 / 2.31 | 0.91 / 0.93 | 2.64 / 2.14 | **0.76 / 0.71** | 0.76 / 0.71 |
| 1 | 2.94 / 2.21 | 0.87 / 0.88 | 2.91 / 2.17 | 0.86 / 0.73 | 0.86 / 0.73 |
| 2 | 3.16 / 2.01 | **0.91 / 0.89** | 3.14 / 2.00 | 1.01 / 0.77 | 0.91 / 0.89 |
| 3 | 3.20 / 1.59 | **0.91 / 0.95** | 3.21 / 1.59 | 1.03 / 0.74 | 0.91 / 0.95 |
| **Slide2** 0 | 2.88 / 2.64 | 0.91 / 0.89 | 2.55 / 2.34 | **0.78 / 0.71** | 0.78 / 0.71 |
| 1 | 3.15 / 2.65 | 0.87 / 0.86 | 2.83 / 2.49 | 0.91 / 0.77 | 0.86 / 0.81 |
| 2 | 3.34 / 2.65 | **0.93 / 0.88** | 3.07 / 2.62 | 1.07 / 0.88 | 0.93 / 0.88 |
| 3 | 2.94 / 2.15 | **0.91 / 0.93** | 2.76 / 2.12 | 0.95 / 0.80 | 0.90 / 0.88 |

Layer 0, variant D, tissue: added rms 1.03 / 0.87 / 1.14 (Slide10) and 1.07 / 0.94 / 1.15 (Slide2) levels, added error entropy 1.85 bits per channel, 5 to 6 % of pixels exactly equal to the reference, mean added bias about +0.3 to +0.5 per channel (one crop checked per channel; the mean over crops was not tabulated).

1. **The added error is a small, nearly constant offset plus about one level of rounding noise** once the LL constants are set. A constant bias costs no coded bits and almost no information (the error entropy of the added error is 1.85 bits per channel).
2. **The best constants depend on the layer:** (5,3) at layer 0 (0.76) and (6,4) at layers 2 and 3 (0.91). **Hypothesis:** at layer 0 the two finest chroma scales are empty after Q2 (the quantizer zeroes them), so the conversion is exact there and the bias comes only from the unquantized scales 2 to 4; at deeper layers more levels carry quantization-free, dense chroma.
3. **Tissue and glass want slightly different constants** (D is best on glass at every layer, 0.7 to 0.9, B on tissue at layers 2 and 3).
4. **Check against measured data:** the same code reproduces what was measured on the real PAS slide against the Philips SDK TIFFs (layers 2, 3 and 5, variants A, B, C, D: Delta E76 3.23, 1.07, 3.04, 1.06; Shannon_Information_Metrics_Claude.md, section 7b). On the Huron crops at layers 2 and 3 the simulation gives A 3.0 to 3.3, B 0.9, C 2.8 to 3.2, D 1.0 to 1.1. The agreement within about 0.1 for B and D, and within 0.3 for A and C, supports using this simulation for layer 0, which the PAS measurement did not cover.

## Prediction for the production pipeline

- **Full resolution (layer 0):** the DICOM image will differ from what the Philips SDK shows by about 0.8 Delta E76 (rms about 1 level per channel, a +0.5 level bias) with `--chroma-ll-shift 5,3`, about 0.9 with 6,4, and **about 2.7 to 2.9 without any shift**. Against the original (unknowable for real Philips slides, simulated here from uncompressed sources) the total is about 1.6 to 1.7 Delta E76 with the shift, against about 1.5 for Q2 alone.
- **Coarser layers:** about 0.9 (6,4) to 1.0 (5,3); a single pair of constants costs at most about 0.15 Delta E76 against per-layer constants.
- **Coded size:** lossless JPEG 2000 costs about 3.0 to 3.1 bits per tissue pixel on these sources (1.6 to 2.0 on glass), independent of the shift and of floor against truncation.

## Limits

- The error is **a prediction on Huron sources, not a measurement on Philips slides**; the Philips finest-scale luma content is much sparser (Uncompressed_Source_Encode_Claude.md, result 3), which would make the conversion error at layer 0 smaller, if anything. The check against the real PAS data is for layers 2, 3 and 5 only.
- Frames are simulated on a 4096 px crop with its own mirror and zero-padding behaviour; real frames sit on the real image, but interior frames behave the same (the strip halo recomputation is exact, see CLAUDE.md).
- The clamp to 0..255 hides some error (up to about 3 % of tissue pixels leave the range); the Philips scalar build would wrap negative values instead.
- Layers above 3 were not simulated because a 4096 px crop gives fewer than one 256-px frame there.
- Delta E76 assumes sRGB; it uses a random sample of 1 million pixels per crop (a regular stride would be biased by the pixel phase).
- The shift constants for production should be chosen from real Philips tiles (as in the Chroma_LL_Shift_Study), not from this table; E shows that they need to be per layer.

## Rerun

```bash
.venv/bin/python3 -B -I tools/v1_analysis/pipeline_added_error.py <uncompressed.tif> <outdir> [crop=4096] [ntissue=3] [layers=0,1,2,3]
```

About 85 s per slide.
