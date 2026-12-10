# Baseline JPEG (4:4:4 and 4:2:0) versus Philips Q2 and our JPEG 2000 pipeline: errors, entropy, file sizes

Tools: [tools/v1_analysis/jpeg_baseline_test.py](../tools/v1_analysis/jpeg_baseline_test.py), [encode_uncompressed_q2.py](../tools/v1_analysis/encode_uncompressed_q2.py) and [pipeline_added_error.py](../tools/v1_analysis/pipeline_added_error.py) (all new, read-only on the TIFFs). Same crops and the same error measures in all three, so the rows can be set beside each other. Details of the Q2 work: [Uncompressed_Source_Encode_Claude.md](Uncompressed_Source_Encode_Claude.md); of the pipeline prediction: [Pipeline_Added_Error_Claude.md](Pipeline_Added_Error_Claude.md). Run 2026-12-09/10. Raw output: `../c_decoder_output/forward_encode_20261209/{jpeg_s10,jpeg_s2,s10,s2,pipe_s10,pipe_s2}/`.

**Evidence labels:** **verified** = measured here; **estimate** = scaled from measured crops; **hypothesis** = untested.

## What was done

- **Sources:** the two uncompressed Huron H&E slides of BioImage Archive S-BIAD3807 (Slide10, 24,108 x 23,260 px; Slide2, 50,736 x 27,016 px; 0.225 um/pixel; licence not stated on the record). The three most tissue-rich 4096 x 4096 crops and one glass crop of each slide.
- **JPEG:** libjpeg through Pillow 13.0.0, baseline sequential DCT, **standard Huffman tables (no optimisation)**, JFIF YCbCr, quality 80, 90 and 95, chroma subsampling **4:4:4** and **4:2:0**, Pillow's decoder (fancy upsampling for 4:2:0). Sizes are the actual compressed byte counts of each 4096 x 4096 crop. Whether a given scanner uses these quantization tables and Q scale is unknown to me; "Q90" means libjpeg quality 90.
- **Philips Q2:** RGB to YCoCg, Philips forward 5/3 with zero padding, quantizer and deadzone Q2, then the iSyntax-style decode and the truncating Philips-SDK colour inverse. **Bits per pixel for this row is the zero-order entropy of the quantized coefficients, not a file size** (a Hulsken coder was not run; a real coder using spatial context would use fewer bits). It is the amount the quantized data holds, per pixel, summed over the three colours.
- **Our pipeline (Q2 to DICOM, JPEG 2000 lossless, wavelet-domain colour conversion):** every 256 x 256 frame of the Q2-decoded image goes through the standard JPEG 2000 5/3 (5 levels), the conversion YCoCg to YBR_RCT is applied band by band in the wavelet domain exactly as `src/transcode/strip_transcoder.cpp` does it, and the result is coded lossless by OpenJPEG (Pillow). **Bits per pixel here are real coded sizes.** "Unshifted" = no chroma LL constants; "shift 5,3" = the transcoder's `--chroma-ll-shift 5,3`. Error is measured at full resolution (DICOM layer 0) against the **original** RGB, so it is the total of Q2 and the pipeline.
- **Errors:** decoded RGB minus original RGB, over all pixels. Error entropy H(E) is the zero-order entropy of the error values, per channel. Delta E76 assumes sRGB (no ICC profile in the files) and uses a fixed random sample of 1 million pixels per crop (a regular stride was biased, see Uncompressed_Source_Encode_Claude.md).
- **Whole-slide size estimates:** measured bits per pixel of the tissue crops and the glass crop, weighted by the slide's tissue fraction (10.0 % for Slide10, 5.2 % for Slide2; pixels more than 25 luma levels below the glass level on a 16x thumbnail). **Estimate only:** tissue crops are the richest ones, the glass contains scanner noise, per-tile headers are not included. Treat the megabytes as good to about +-30 %; the bits per pixel are measured.

## Table for the team (tissue crops, mean of three)

Pairs are Slide10 | Slide2. RMS errors are for Slide10 (Slide2 within about 0.15 levels for R and B, up to 0.4 for G; full numbers in the CSV files).

| Codec | Tissue bits/pixel | RMS error R / G / B (levels) | Delta E76 mean | Error entropy per channel (bits) | Estimated whole slide, MB (raw: 1,682 / 4,112) |
|---|---|---|---|---|---|
| JPEG Q80, 4:4:4 | 1.16 / 1.20 | 2.63 / 2.47 / 2.99 | 1.75 / 1.64 | 3.45 / 3.39 | 31 / 89 |
| JPEG Q90, 4:4:4 | 1.94 / 1.96 | 2.30 / 2.13 / 2.59 | 1.54 / 1.41 | 3.25 / 3.15 | 69 / 190 |
| JPEG Q95, 4:4:4 | 3.14 / 3.10 | 2.05 / 1.77 / 2.26 | 1.36 / 1.24 | 3.05 / 2.94 | 126 / 342 |
| JPEG Q80, 4:2:0 | 0.85 / 0.88 | 3.01 / 2.64 / 3.56 | 2.11 / 1.97 | 3.62 / 3.57 | 21 / 63 |
| JPEG Q90, 4:2:0 | 1.39 / 1.41 | 2.70 / 2.33 / 3.16 | 1.92 / 1.80 | 3.45 / 3.39 | 47 / 132 |
| JPEG Q95, 4:2:0 | 2.29 / 2.27 | 2.43 / 1.97 / 2.78 | 1.73 / 1.62 | 3.27 / 3.19 | 87 / 238 |
| **Philips Q2, iSyntax decode** (Q2 alone) | **3.04 / 3.01** (zero-order entropy, not a coded size) | 2.06 / 1.83 / 2.14 | 1.56 / 1.45 | 3.02 / 2.95 | not computed |
| **Q2 to DICOM, JPEG 2000 lossless, unshifted** | **3.12 / 3.05** (coded) | 2.26 / 3.27 / 3.70 | 3.28 / 3.44 | 3.11 / 3.04 | 123 / 350 |
| **Q2 to DICOM, JPEG 2000 lossless, chroma LL shift 5,3** | **3.12 / 3.05** (coded) | 2.23 / 2.02 / 2.26 | 1.69 / 1.60 | 3.11 / 3.04 | 123 / 350 |

Glass crops, same order of rows (coded or measured bits per pixel, Slide10 | Slide2): JPEG Q80 to Q95 4:4:4 0.37 to 1.65 | 0.48 to 1.93, 4:2:0 0.24 to 1.13 | 0.34 to 1.34; Q2 entropy 1.53 | 1.91; pipeline coded 1.60 | 1.99.

## Findings (verified unless marked)

1. **4:2:0 saves about 28 % of the bytes at the same quality** (tissue Q90: 1.94 to 1.39 bits per pixel on Slide10, 1.96 to 1.41 on Slide2; Q80 and Q95 about 27 %) and costs about 0.4 Delta E76 and 0.4 to 0.6 levels rms in R and B. The largest single errors on tissue also grow (Q90: 28 levels for 4:4:4 against 36 for 4:2:0 on Slide10, 29 against 39 on Slide2).
2. **At every setting the error is small but widespread:** on tissue only 0.6 to 1.4 % of pixels are exactly equal in all three channels (JPEG Q80 to Q95); about 1.3 % for Q2. JPEG has almost no bias on tissue (within 0.25 levels in every channel).
3. **Error entropy barely falls with JPEG quality** (3.45 to 3.05 bits per channel from Q80 to Q95) while the size nearly triples (1.16 to 3.14 bits per pixel). Q90 to Q95 buys about 0.2 levels rms and 0.2 Delta E76 for 60 % more bytes.
4. **Philips Q2 alone has about the error of JPEG Q90 to Q95 4:4:4** (rms 2.06 / 1.83 / 2.14, Delta E76 1.56 against 1.54 for Q90 and 1.36 for Q95 on Slide10), but with a different structure (Q2 removes whole fine-scale chroma bands and has a blue bias of -0.45; JPEG has almost none).
5. **Our pipeline, chroma LL shift 5,3, adds about 0.13 Delta E76 to Q2** (1.56 to 1.69 on Slide10, 1.45 to 1.60 on Slide2) and about 0.1 to 0.2 levels rms; it adds **no** coded bits beyond the 3.1 bits per pixel. **Without the shift the pipeline roughly doubles the Delta E76 (3.28 and 3.44)**, because the wavelet-domain conversion biases green by +2.7 and blue by -2.9 levels at layer 0. The shift constants matter more than any other choice here.
6. **Size:** lossless JPEG 2000 of the Q2 data costs 3.1 / 3.05 bits per pixel on tissue and about 1.6 / 2.0 on glass, i.e. an estimated 123 MB (Slide10) and 350 MB (Slide2) per slide at full resolution. That is the size of JPEG Q95 4:4:4 (126 / 342 MB) for an error close to JPEG Q90 4:4:4 (Delta E76 1.69 against 1.54). Whole-slide figures for the full DICOM pyramid are larger (the earlier estimate for the pyramid is about 2.6 times the single level; not recomputed here).
7. **Slide2 comes out 2.7 to 3.0 times larger than Slide10 at the same setting** because it has 2.4 times as many pixels and noisier glass.

## Limits

- The error figures describe each codec applied to **uncompressed Huron images**; they say nothing about JPEG applied by a scanner to its own raw sensor data. The Q2 simulation is not a Philips scan either (see Uncompressed_Source_Encode_Claude.md, result 3: Philips files keep far fewer finest-scale luma coefficients, so Q2 bits per pixel on real Philips scans will be lower).
- One libjpeg configuration (standard tables, no optimisation, no progressive mode); optimised tables would give somewhat smaller files (not measured). The 4:2:0 errors depend on Pillow's upsampler.
- The Q2 bits per pixel is a zero-order entropy; the pipeline's bits per pixel is an OpenJPEG lossless size of the three unclamped planes (three single-component streams minus two empty-frame headers; it agreed within 0.02 % with a true three-component stream on test data).
- Two slides, one scanner, a needle biopsy with poor fixation (the owner's description).

## Rerun

```bash
.venv/bin/python3 -B -I tools/v1_analysis/jpeg_baseline_test.py <uncompressed.tif> <outdir> [crop=4096] [ntissue=3] [qualities=80,90,95]
.venv/bin/python3 -B -I tools/v1_analysis/encode_uncompressed_q2.py <uncompressed.tif> <outdir> [crop=4096] [levels=6] [ntissue=3]
.venv/bin/python3 -B -I tools/v1_analysis/pipeline_added_error.py <uncompressed.tif> <outdir> [crop=4096] [ntissue=3] [layers=0,1,2,3]
```

About 35 to 85 s per slide each.
