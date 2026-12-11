# Codec-leak experiment: plan (written 2026-12-10, before any run)

Companion to [Compression_and_ML_Literature_Claude.md](Compression_and_ML_Literature_Claude.md) and [CLAUDE.md](../CLAUDE.md). Code and data live **outside the repo** in `~/source/dregula/codec_leak/` (venv, cached model weights, results); any reusable script that is worth keeping goes to `tools/codec_leak/` in this repo. Nothing in the decoder changes. **Evidence labels:** **[verified]** = shown by an existing document, **[hypothesis]** = to be tested here, **[planned]** = to be built.

## 1. Questions

1. **Detectability (Test A).** Can a model tell an original tile from the same tile after Philips Q2, baseline JPEG or JPEG 2000?
2. **Exploitability (Test B).** If codec and label are correlated in the training data, does a model learn the codec instead of the label, and fail when the correlation is broken?
3. **Scale (Test C).** How large is the embedding drift of each codec compared with small colour, blur and noise perturbations that stand in for natural (scanner, stain) variation? This is the cheap version of the comparison the colleagues declined.

Why it matters: our transcoding step is lossless JPEG 2000 and adds no fingerprint **[verified]**. The fingerprint is Philips' Q2 quantizer and deadzone: stored coefficients all lie in the Q2 output set and the finest Y scale is only 1.5 to 1.9 % non-zero against 23 % for an unquantized source ([Forward_Encoder_Test_Claude.md](Forward_Encoder_Test_Claude.md), [Uncompressed_Source_Encode_Claude.md](Uncompressed_Source_Encode_Claude.md)). A classical wavelet-domain detector can therefore find Q2 data trivially **[hypothesis, from the first document]**. Detectability is expected. **Exploitability is the real question**, and it matters when iSyntax-derived data is pooled with data from other scanners or other codecs.

## 2. Data

- Sources: the two uncompressed Huron H&E TIFFs (`../uncompressed_HE_samples/S-BIAD3807/` Slide10, `.../S-BIAD3807_Slide2/` Slide2; one scanner, 0.225 um/pixel, no prior wavelet or DCT quantization). Licence not stated on the record: do not redistribute tiles or models trained on them.
- Crops: 4096 px crops chosen by `choose_crops` in `tools/v1_analysis/encode_uncompressed_q2.py` (tissue and glass), as in the earlier JPEG and JPEG 2000 comparisons. Variants are made on the whole crop, then tiles are cut: the codec sees the same context as in a real slide. Number of crops per slide: to be set after timing one Q2 crop **[planned]**.
- Tiles: 224 x 224 (DINOv2 patch 14 x 16), cut on a 16-pixel grid so that the 8x8 JPEG grid and 16-pixel chroma blocks align with tile edges; tiles at least 64 px from the crop border (the Q2 simulation pads with zeros). A second pass with a random sub-grid offset checks that JPEG block phase does not drive the result. Tissue tiles are reported separately from glass tiles.
- Split: train on Slide2, test on Slide10 (never random tiles: neighbours overlap). Within a slide, spatial blocks of 1024 px are the unit for bootstrap and cross-validation.

## 3. Variants (all from the same original pixels)

| Id | Variant | Source of the code |
|---|---|---|
| V0 | original | control |
| V1 | Philips Q2 (quantizer plus deadzone, truncating inverse, as in the stage-1 study) | import `philips_forward`, `quant_deadzone`, `decode_like_isyntax`, `rgb2ycocg`, `ycocg2rgb` from `encode_uncompressed_q2.py` **[planned: new wrapper file; the Q2 loop sits inside `main()` there]** |
| V2 | V1 then lossless JPEG 2000 (5/3, RCT) | `jp2k_baseline_test.py` encoder settings. Pixels identical to V1: **identity control**, must be indistinguishable from V1 |
| V3-V5 | baseline JPEG 4:4:4 at Q75, Q90, Q95 | `jpeg_baseline_test.py` (Pillow, libjpeg-turbo) |
| V6 | baseline JPEG 4:2:0 at Q90 | same |
| V7-V8 | lossy JPEG 2000 9/7 at 12:1 and 8:1 | `jp2k_baseline_test.py` |
| V9 | **DICOM pipeline colour route, no chroma shift**: Q2 pixels, then per 256-px frame (D = 5) standard 5/3 forward of Co and Cg, wavelet-domain Cb and Cr (truncating halves), inverse RCT, as the transcoder does | `pipeline_added_error.py` (`decode_levels`, `convert_pyr`, `inv_pix`, `to_rgb`, `region`), variant A there; **[built]** in `make_variants.py` |
| V10 | same with `--chroma-ll-shift 5,3` (constants +5 on Cb, +3 on Cr, layer 0) | variant D there; **[built]** |
| N1-N3 | colour-cast stand-ins on V0: R x (1+g), B x (1-g), g = 1 %, 2 %, 4 % (synthetic, brightness-dependent) | **[built]** |
| N4, N5 | Gaussian blur sigma 0.5 px; additive Gaussian noise sigma 1 level | **[built]** |
| N6-N9 | **stain-density stand-ins**: eosin and haematoxylin optical density scaled by 0.85 and 1.15 through colour deconvolution (`skimage` `rgb2hed`), applied as a delta so that nothing else changes | **[built]**. Closer to real stain variation than N1-N3 |

**Common tile set.** The pipeline model only covers 3840 x 3840 of each 4096 crop (frame origin rule `(i0 + 3) % 2^D == 0`, offset 1 px), so all variants use the same 256 tiles per crop (16 x 16) that lie inside that region. V9 and V10 are made from the same Q2 pixels as V1, so V1, V9 and V10 differ only by the colour route. Tile edges (224 px) do not align with the 256-px frame grid, so some tiles straddle frame seams: any frame-seam signature is part of what Test A can find.

**First check (crop 0 of Slide10, 189 of 256 tiles with more than 50 % tissue, 2026-12-10)** **[verified]**: V1 unchanged by the code change; V9 against V1 dE76 2.78 and V10 against V1 0.77, matching the earlier 2.7 to 3.3 and 0.8 to 1.0 ([Pipeline_Added_Error_Claude.md](Pipeline_Added_Error_Claude.md)). Eosin density +-15 % changes **green** by about -9.7 / +10.6 levels but red by only about 1.3 and blue 1.9 (dE76 5.1 to 5.8 against the original), more than any codec here (Q2 2.0 against the original). Eosin looks red-pink because it absorbs green, so its variation appears in the green channel, not the red one. Haematoxylin +-15 % is smaller (dE76 0.4). The 15 % is a placeholder for modest variation, not a measured value.

Provenance recorded per run: package versions, seeds, crop coordinates, encoder settings. The Q2 variant is a NumPy simulation of Philips' encoder (forward transform verified bit for bit against real files); it is not the scanner's own input and not a real iSyntax decode, so no C build applies.

## 4. Test A: detectability

- Detectors, in increasing sophistication:
  1. **Classical statistics** as the upper bound: fraction of zero finest-scale wavelet coefficients and membership in the Q2 output set (for V1/V2); 8x8 boundary gradient ratio (for JPEG, as in [Jaggies_Metrics_Claude.md](Jaggies_Metrics_Claude.md)).
  2. **Small CNN from scratch** on 64 x 64 random crops (stride-1 first layers so that high frequencies are not discarded).
  3. **Frozen DINOv2-base embeddings plus logistic regression** (CLS and mean patch tokens). Open model, weights cached in `models/`, offline.
- Pairs: V0 against each variant, V1 against V2 (identity control), and **V1 against V9 and V10** (does the pipeline's colour route, with and without the chroma shift, leave a signature on top of Q2? V9 is the biased case, V10 the corrected one).
- Metrics: AUC and balanced accuracy on the held-out slide, 95 % bootstrap interval over 1024 px blocks, 3 training seeds.
- Controls that must pass before any result is believed: V1 against V2 at AUC 0.5 within the interval; V0 against a second copy of V0 at 0.5; shuffled labels at 0.5.
- Expectation **[hypothesis]**: classical detector near 1.0 for Q2 and JPEG; CNN high; DINOv2 probe lower, and lowest for mild settings.

## 5. Test B: shortcut

- **Phase 1 (no external labels):** pseudo-label = median split of mean haematoxylin optical density (`skimage.color.rgb2hed`) of the **original** tile. Check first that the label is stable under each variant (fraction of tiles whose label would flip); if it flips often, choose another label, because Q2 chroma bias would otherwise confound the test.
- Training sets pair label and codec with correlation rho of 0.5 (control), 0.9 and 0.99, e.g. high-H tiles come from V1, low-H tiles from V0. Test sets: aligned (same pairing), neutral (rho 0.5) and **reversed** (rho 0.01), on the held-out slide.
- Models: frozen DINOv2-base plus logistic regression; ResNet-18 (ImageNet weights) fine-tuned end to end.
- Metric: shortcut reliance = accuracy(aligned) minus accuracy(reversed), with the bootstrap interval. rho = 0.5 must give about zero gap.
- **Phase 2 (real labels):** NCT-CRC-HE-100K (training) and CRC-VAL-HE-7K (test), 9 tissue classes, uncompressed TIFF, colour-normalised (a caveat). Download size to be checked. The same pairing of class and codec as in phase 1.

## 6. Test C: scale of codec drift

Embedding drift = mean (1 - cosine similarity) between DINOv2 embeddings of V0 and each variant (the metric of the MDPI paper). Report for V1 to V8 and N1 to N4, tissue-weighted, plus the nearest-neighbour agreement. Output: "Q2 is equivalent to a colour gain of x %". Limits: perturbations here are synthetic, not real scanner variation.

## 7. Decision rules and ambiguity

- **Detectable:** lower bootstrap bound of AUC above 0.55. **Exploitable:** gap above 5 accuracy points with an interval excluding 0 at rho 0.9 or 0.99, and a gap near 0 at rho 0.5.
- **Owner's instruction: if results are ambiguous** (intervals straddle the thresholds, classical detector finds a signal but DINOv2 sees none, or seeds disagree), **repeat Tests A to C with a licensed pathology model** (UNI, Phikon-v2; Hugging Face account and licence acceptance by the owner). DINOv2 is the optimistic case: in the MDPI paper its embeddings drifted about an order of magnitude less than UNI and Phikon-v2 at 40:1 JPEG 2000.
- Not a clinical conclusion: single scanner, two slides, poor fixation on Slide10 (see [CLAUDE.md](../CLAUDE.md)); say so in any report.

## 8. Compute and order of work

| Step | Where |
|---|---|
| Environment, DINOv2-base cached | done 2026-12-10: `~/source/dregula/codec_leak/venv` (Python 3.14.4, torch 2.15.0+cu132, RTX A2000 12 GB works) |
| Time one Q2 crop, fix crop count, write `make_variants.py` | WSL, CPU (32 cores) |
| Controls first, then Test A with classical and DINOv2 detectors | A2000 |
| Test B phase 1, Test C | A2000 |
| Repeated seeds, ResNet fine-tuning, NCT-CRC phase 2, licensed models if needed | RTX 3090 at home (24 GB VRAM) if the A2000 is too slow; Huron files must be copied there (licence) |

Storage: raw uint8 tiles are about 150 KB each; roughly 20 variants of a few thousand tiles fit comfortably in the 848 GB free; store as PNG or `.npy` memmaps under `~/source/dregula/codec_leak/data/`.

## 9. Risks

JPEG block phase and tile alignment (second offset pass); Q2 simulation border zero padding (64 px margin); pseudo-label depending on colour (label stability check); tile overlap leaking between train and test (slide-level split); a CNN that fits slide identity rather than codec (train on one slide, test on the other, and keep V0 tiles from both slides in both classes); Huron data is one scanner, so findings are not scanner-general.

## 10. Status and Test D (added 2026-12-10, after the pilot)

**Status:** Tests A (classical, DINOv2, CNN), B phase 1 (classical, DINOv2) and C were run on both slides, plus Test D; results in [Codec_Leak_Results_Claude.md](Codec_Leak_Results_Claude.md). Scripts: `tools/codec_leak/` (copy of `~/source/dregula/codec_leak/`). Not done: Test B phase 2 (NCT-CRC real labels), a licensed pathology model, uncompressed data from other scanners (requested), the 20 local H&E iSyntax slides.

**Test D (colour normalisation; requested by the owner after the first results):** every existing variant (V0 to V10, N1 to N9) is normalised with Macenko (fixed reference stain matrix) and with Reinhard (target = Slide10 tissue Lab statistics), fitted per crop and per variant on the mosaic of the crop's tiles and applied to tissue tiles (`normalize_variants.py`, output `data_macenko/`, `data_reinhard/` with identical layout), then Tests A to C and the CNN rerun unchanged (`run_norm.sh`). Questions: does normalisation remove colour effects (eosin, the pipeline's chroma bias) while texture effects survive; does it hide or amplify the codec; does it change shortcut reliance.
