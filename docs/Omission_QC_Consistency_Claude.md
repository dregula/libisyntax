# QC and tissue-mask consistency of tile omission (2026-12-10)

Tags: **[measured]** from the per-frame audit CSVs; **[assumption]**. Raw data and report: `$SOURCEROOT/c_decoder_output/omission_qc_20261210_183131/` (`qc_report.txt`, one CSV per slide, `RUN.txt`). Tools: `src/transcode/strip_transcoder_audit.cpp` (new audit copy of the transcoder; production untouched), `tools/transcode_tests/run_omission_qc.sh`, `tools/transcode_tests/omission_qc_consistency.py`. Build: `build-ssse3`, `isyntax_strip_audit`, commit dc31538 plus uncommitted audit copy.

## Question
Does replacing omittable glass frames (strict RGB range <= S = 16, layers 0 and 1) by flat mean-colour frames change simple slide-level QC decisions (tissue mask, blur QC), and how many non-omitted frames end up isolated among omitted ones?

## Method (a simulation, not a decode of transcoded DICOM)
- 20 slides (`1 3 4 5 2 6 7 8 11 12 13 PAS`, 4 H&E, 4 DAB UUID slides; no Wright-Giemsa cytology), every interior non-constant frame of layers 0 and 1 decoded to pixels.
- "Transcoded" slide = original with each omittable frame replaced by its flat mean colour; all other frames exact. Chroma shift, Q2 and the LL fill-colour offset are **not** part of this test.
- QC stand-ins (**not HistoQC**): tissue tile = more than theta of pixels with saturation (max-min) > 25 or gray < 190 (theta 0.01, 0.05, 0.20); blur QC = Laplacian variance of gray, "blurry" below the original slide's 10th percentile among tissue tiles; a flat tile has variance 0 and its tissue status comes from its fill colour.

## Results **[measured]**
- **Tissue tiles lost to omission (layer 0):** 14 to 15 of 469,318 tissue tiles (0.003 %), all in one DAB slide (`85cdb6df`). They are uniform grey tiles (gray about 190, std 3) sitting on the darkness threshold of the stand-in mask, a threshold artefact and not tissue. Layer 1: 0 of 122,145. Tissue pixel area lost: 0.000 % on 19 of 20 slides, 0.134 % on `85cdb6df`.
- **Blurry-tile share:** unchanged (0.00 percentage points) on most slide-layers; largest changes +1.19 pp (`12`), +0.18 pp (`5`), +0.01 pp (`3`), -0.13 pp (`85cdb6df`). Cause: omitted tiles whose own fill colour passes the tissue test (a tinted background) become flat "tissue" tiles with zero variance, so they count as blurry. This only appears where a slide's glass is tinted near the mask threshold, and is then a weakness of the tissue detector, not of omission.
- **Isolated kept tiles (the patchwork seen in difference maps):** layer 0: 13,022 of 733,211 kept tiles (1.8 %) have all 8 neighbours omitted or absent, and 12,920 of those (99 %) are glass-like (tissue fraction <= 0.01), i.e. dusty or noisier glass above the range threshold. Layer 1: 1,482 of 238,889 (0.6 %). Largest per slide: 1,737 (`23912d8e`, layer 0).
- Omitted share of tiles: 43.2 % (layer 0), 25.2 % (layer 1) over the 20 slides.

## Caveats
- Stand-in metrics with arbitrary thresholds; HistoQC and other QC suites use more features and low-resolution views (which are not affected by omission, since layers 2 and up are never omitted).
- Tile-level only. Embedding-level effects (foundation-model outputs for flat tiles) are not tested; see [Codec_Leak_Experiment_Plan_Claude.md](Codec_Leak_Experiment_Plan_Claude.md).
- 20 slides, one run each, layers 0 and 1 only.
