# Codec-leak experiment: pilot results (2026-12-10)

Companion to [Codec_Leak_Experiment_Plan_Claude.md](Codec_Leak_Experiment_Plan_Claude.md), [Compression_and_ML_Literature_Claude.md](Compression_and_ML_Literature_Claude.md) and [CLAUDE.md](../CLAUDE.md). Written for: the owner and team deciding whether the Q2 to lossless JPEG 2000 pipeline, its chroma shift and downstream normalisation matter for machine learning. **This is a pilot: two slides, one scanner, simulated Q2, block-level intervals only.** **Evidence labels:** **[measured]** = from the logs named below; **[inference]** / **[hypothesis]** = interpretation.

## 1. What was run

- **Source:** the two uncompressed Huron MACROscan H&E TIFFs (S-BIAD3807 Slide10 and Slide2; licence not stated, do not redistribute tiles or models). Each: 12 densest tissue crops plus one glass crop of 4096 x 4096 px, from `choose_crops` of `tools/v1_analysis/encode_uncompressed_q2.py`.
- **Tiles:** 224 x 224 on a 16-px grid, 256 per crop (the region where the DICOM-pipeline model is valid), **tissue tiles** (more than 50 % tissue) only: **861 on Slide10 and 376 on Slide2** (the glass crops give none). Train on one slide, test on the other, both directions; bootstrap over 1024-px blocks (not over slides: between-slide variation is unmeasured).
- **Variants** (all from the same original pixels, `make_variants.py`): V0 original; V1 Philips Q2 (simulation, truncating inverse); V3 to V5 baseline JPEG 4:4:4 Q75, Q90, Q95; V6 JPEG Q90 4:2:0; V7, V8 JPEG 2000 9/7 at 12:1 and 8:1; **V9 DICOM-pipeline colour route without chroma shift, V10 with `--chroma-ll-shift 5,3`** (per-frame model of `strip_transcoder.cpp`, from `pipeline_added_error.py`); N1 to N3 colour cast (R x (1+g), B x (1-g), g = 1, 2, 4 %); N4 blur sigma 0.5; N5 noise sigma 1; N6 to N9 eosin / haematoxylin density +-15 % (colour deconvolution, applied as a delta). Identity control: the Q2 pixels survive lossless JPEG 2000 bit for bit **[measured]**.
- **Models:** DINOv2-base (frozen, CLS embedding; linear probe), a classical-statistics detector (5/3 detail statistics at four phases, JPEG block ratios, colour means; gradient boosting), and a 5-layer CNN from scratch (64-px crops, 2000 steps, 2 seeds). **No pathology-specific model** (UNI, Phikon-v2 need a licence; plan: repeat with one if a result is ambiguous). DINOv2 drifted least of the three models compared in the literature, so embedding drift here is the optimistic case.
- **Runs:** `run_all.sh` (raw, 15:04 to 16:05) and `run_norm.sh` (Macenko then Reinhard, 16:07 to 18:31). Scripts in `tools/codec_leak/` (copy of `~/source/dregula/codec_leak/`; data, venv and weights stay outside the repo). Results: `results_20261210_1503/` and `results_norm_20261210_1607/{macenko,reinhard}/` there. Environment: torch 2.15.0+cu132, scikit-learn 1.10.0, transformers 5.27.0, numpy 2.5.5, Pillow 13.0.0, RTX A2000 12 GB (`run_info.txt`).

## 2. Embedding drift (Test C) **[measured]**

Drift = mean (1 - cosine similarity) of the DINOv2 CLS embedding, original against variant, tissue tiles; the literature uses 0.01 as a sentinel (MDPI Electronics 15(18):4186, JPEG 2000, UNI and Phikon-v2 cross it at about 10:1).

| Variant | Slide10 drift | Slide2 drift | dE76 (Slide10) |
|---|---|---|---|
| Eosin +15 % / -15 % | 0.0006 / 0.0008 | 0.0002 / 0.0003 | 4.8 / 5.5 |
| Colour gain 1 % / 4 % | 0.0002 / 0.0055 | 0.0002 / 0.0032 | 1.4 / 5.9 |
| Noise sigma 1 | 0.0005 | 0.0003 | 0.8 |
| JPEG 2000 8:1 / 12:1 | 0.0008 / 0.0015 | 0.0005 / 0.0012 | 1.0 / 1.2 |
| Blur sigma 0.5 | 0.0031 | 0.0017 | 0.7 |
| **Philips Q2** | **0.0042** | **0.0027** | 1.8 |
| **Pipeline, chroma shift 5,3 (V10)** | **0.0047** | **0.0032** | 1.9 |
| **Pipeline, no shift (V9)** | **0.0051** | **0.0035** | 3.4 |
| JPEG Q90 4:4:4 | 0.0069 | 0.0045 | 1.8 |
| JPEG Q75 4:4:4 | 0.0135 | 0.0080 | 2.2 |
| JPEG Q90 4:2:0 | 0.0129 | 0.0099 | 2.3 |

- Drift follows **texture loss** (blur, JPEG, Q2 sparsity), not colour: eosin +-15 % has dE76 about 5 yet drift under 0.001. The same eosin change gives dE76 about 0.5 on Slide2 (paler eosin): colour effects depend on the slide.
- Q2 and both pipeline variants stay below the 0.01 sentinel. The unshifted route drifts about 8 to 10 % more than the shifted one (small).
- Ranking by dE76 and by embedding drift disagree strongly: dE76 alone is a poor predictor of what a model sees.

## 3. Detectability (Test A) **[measured]**

AUC, train on one slide and test on the other (two directions as Slide2 to Slide10 / Slide10 to Slide2):

| Pair | Classical | DINOv2 probe | CNN |
|---|---|---|---|
| V0 vs Q2 | 1.000 / 1.000 | 0.856 / 0.914 | 0.997 / 1.000 |
| V0 vs V9 | 1.000 / 1.000 | 0.839 / 0.927 | 0.944 / 1.000 |
| V0 vs V10 | 1.000 / 1.000 | 0.863 / 0.918 | 1.000 / 1.000 |
| V0 vs JPEG Q90 4:4:4 | 1.000 / 1.000 | 0.849 / 0.974 | 1.000 / 1.000 |
| V0 vs eosin -15 % | 0.531 / 0.907 | 0.544 / 0.529 | not run |
| V0 vs noise sigma 1 | 0.955 / 0.998 | 0.543 / 0.562 | 0.877 / 1.000 |
| V1 vs V9 | 0.982 / 1.000 | 0.617 / 0.790 | 0.908 / 0.982 |
| V1 vs V10 | 0.999 / 1.000 | 0.563 / 0.625 | 0.893 / 0.999 |

Classical detection of the 1, 2 and 4 % colour casts is weak (0.51 to 0.76, both directions) and of the eosin change inconsistent between slides (0.53 and 0.91) because its colour features do not transfer between slides; see `test_a_classical.log`.

- A model can tell **every codec apart** almost perfectly, even noise of sigma 1 (CNN). Detectability alone says little about harm; Tests B and C carry the question.
- The pipeline colour route leaves a signature on top of Q2 that DINOv2 barely sees (0.56 to 0.79) but a CNN and the classical detector see (0.89 to 1.00).
- Controls: CNN shuffled labels 0.480 and 0.524; DINOv2 0.465 and 0.498; the classical shuffled control is noisy (AUC 0.53, seed standard deviation 0.13 to 0.28) and is a weak control.
- Training on Slide10 (more tiles) and testing on Slide2 usually detects better than the reverse.

## 4. Shortcut test (Test B, phase 1) **[measured]**

Label: haematoxylin density of the original tile (median split per slide), a label unrelated to the codec. Training tiles carry the codec with probability rho matched to the label. Reliance = accuracy on the aligned test set minus accuracy on the reversed test set. Two-direction averages, rho = 0.99:

| Codec | DINOv2 raw | DINOv2 Macenko | DINOv2 Reinhard | Classical raw | Macenko | Reinhard |
|---|---|---|---|---|---|---|
| Q2 | +0.27 | +0.08 | +0.17 | +0.08 | +0.59 | +0.41 |
| Pipeline no shift | +0.28 | +0.08 | +0.19 | +0.08 | +0.60 | +0.47 |
| Pipeline shift 5,3 | +0.27 | +0.09 | +0.18 | +0.22 | +0.46 | +0.46 |
| JPEG Q90 4:4:4 | +0.25 | +0.19 | +0.35 | +0.24 | +0.59 | +0.59 |

At rho = 0.5 the gaps are near zero (a few at +0.02 to +0.04). Intervals (block bootstrap) exclude zero for all rho = 0.99 entries. Label accuracy at rho = 0.5 is only 0.66 to 0.72 (DINOv2) and about 0.50 to 0.53 (classical raw): **a weak label makes any model more willing to use a correlated codec cue, so these gaps overstate real-task shortcut risk** **[inference]**. Haematoxylin-label flips under the codec (same threshold): raw 0.003 to 0.064; Macenko up to **0.31** on Slide2; Reinhard up to 0.11 on Slide2.

## 5. Test D: colour normalisation **[measured]**

Macenko (2009, fixed default reference stain matrix, concentration scaling) and Reinhard (2001, Lab mean and standard deviation, target = Slide10 tissue statistics) fitted per crop (3584 x 3584 mosaic, 4x subsampled) and per variant (as a real pipeline would see each slide), applied to the tissue tiles. One-crop smoke test (40 tiles): eosin +-15 % dE76 5.65 and 4.97 fall to 0.86 and 0.86 (Macenko), 0.87 and 0.77 (Reinhard); Macenko raised the Q2 dE76 from 1.94 to 2.53, Reinhard left it at 2.03; Macenko maps to its fixed reference appearance (normalised original against raw original dE76 28).

| | Raw | Macenko | Reinhard |
|---|---|---|---|
| Q2 drift (Slide10 / Slide2) | 0.0042 / 0.0027 | 0.0116 / 0.0086 | 0.0046 / 0.0024 |
| V9 vs V10 drift (Slide10) | 0.0051 vs 0.0047 | 0.0128 vs 0.0122 | 0.0050 vs 0.0050 |
| DINOv2 detects Q2 (AUC, mean of directions) | 0.885 | 0.701 | 0.849 |
| DINOv2 detects V9 / V10 | 0.883 / 0.890 | 0.719 / 0.713 | 0.877 / 0.877 |
| DINOv2 detects JPEG Q90 4:4:4 | 0.912 | 0.921 | 0.928 |
| DINOv2 detects colour gain 2 % | 0.713 | 0.572 | 0.530 |
| DINOv2 V1 vs V9 | 0.704 | 0.518 | 0.621 |
| CNN detects Q2 | 0.999 | 0.918 | 1.000 |
| CNN V1 vs V10 | 0.946 | 0.486 | 1.000 |
| CNN colour gain 2 % | 0.999 | 0.564 | 0.422 |

**Conclusions:**
1. **Colour effects are removed, texture effects survive.** Eosin and colour-gain variants become undetectable by DINOv2 (AUC 0.49 to 0.57), and with Reinhard the shifted and unshifted pipeline variants are indistinguishable in embedding drift (0.0050 vs 0.0050; 0.0030 vs 0.0030 on Slide2). JPEG detectability is unchanged. **For a workflow that normalises with Reinhard-type methods the chroma-shift choice is irrelevant** (supporting the earlier hypothesis); without normalisation it is a small effect (section 2).
2. **Macenko amplifies codec differences** (drift 2 to 3 times, above 0.01) and is unstable on the pale Slide2 (wide intervals; label flips up to 31 %) **[hypothesis: the stain vectors are re-estimated separately for each variant from percentile extremes]**. Reinhard keeps drift and label stability close to raw.
3. **Normalisation does not neutralise the codec as a shortcut.** Under Reinhard the CNN still detects Q2 and the pipeline route at 1.000, and separates V1 from V9 and V10 at 1.000 (raw 0.95), so the route leaves a texture-level fingerprint beyond colour **[hypothesis]**. The DINOv2 shortcut gap falls (Q2 +0.27 to +0.08 with Macenko and +0.17 with Reinhard; JPEG +0.25 to +0.19 and rises to +0.35) and the classical-feature gap rises to +0.4 to +0.6 after either normaliser.
4. The 2 % colour-gain CNN AUC of 0.42 under Reinhard (below chance) is probably a test artefact of a 1 to 2 % residual shift in the opposite direction **[hypothesis]**.

## 6. Limitations and what would change the picture

- **Two slides, one scanner, simulated Q2:** no slide-level uncertainty (intervals are over blocks), the Philips input is not real, and Slide2 behaves differently (paler). The weak pseudo-label inflates shortcut gaps. Tissue-tile counts are small (861 and 376).
- **DINOv2 is the optimistic embedding model.** If a licensed pathology model is cheap to run and a result is ambiguous, repeat Tests A to C with it (owner's instruction).
- **Not done:** NCT-CRC real-label phase 2; CNN eosin pairs; a normaliser fitted per slide or with a data-derived reference; the 20 local H&E iSyntax slides (real Q2, real pipeline) for drift between decoder output and transcoded variants; a rerun with uncompressed data from other scanners (requested from Leica/Aperio and Pramana, see the start-up reminder in [CLAUDE.md](../CLAUDE.md)).
- Double-lossy check (Q2 then baseline JPEG, 276 tissue tiles, not part of the batch): rms 2.71 at Q95 4:4:4 against 2.19 for either alone, below the quadrature sum 3.09; the coarser step dominates (Q75: 3.40 against 3.21); files 3 to 9 % smaller. Not an argument for double compression: the size saving is small next to the added error.
- Sensor noise (separate document): [Glass_Noise_Q2_Claude.md](Glass_Noise_Q2_Claude.md).
