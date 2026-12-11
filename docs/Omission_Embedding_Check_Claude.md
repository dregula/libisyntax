# Embedding-level check of tile omission (DINOv2-base, 2026-12-10)

Tags: **[measured]**, **[hypothesis]**. Data and report: `/home/regula/source/dregula/c_decoder_output/omission_embed_20261210_190939/` (`embed_report.txt`, sample JSON, 848 MB of dumped frames). Tools: `src/transcode/strip_transcoder_audit.cpp` (`--dump-list`), `tools/transcode_tests/omission_embed_sample.py`, `run_omission_embed_dump.sh`, `omission_embed_test.py` (run with the codec_leak venv and its local model cache, read-only; GPU RTX A2000). Follows [Omission_QC_Consistency_Claude.md](Omission_QC_Consistency_Claude.md); decisions in [Review_Decisions.md](Review_Decisions.md).

## Question
Does replacing omittable glass frames by flat colour move foundation-model embeddings far outside natural variation, and does it change what the embeddings reveal about the slide?

## Method
12 slides (4 H&E and 4 DAB UUID slides, `2`, `6`, `7`, `PAS`), layer 0, exact decoded frames, frozen DINOv2-base (CLS token and mean patch token, 224 px crops, cosine distance, as in `codec_leak/features.py`). Per slide: 120 omittable glass frames (OM) and the same frames flattened to their mean colour, 120 kept glass-like frames (KG, range above 16, tissue fraction 0.01 or less), and up to 120 tissue-edge pairs (kept tissue frame left, omittable frame right; patch straddles the boundary; original versus right half flattened; baselines = the same window shifted 32 and 64 px).

## Results **[measured]** (medians, cosine distance x 1000, CLS token; mean-patch token in the report)
- **Flat glass is far from natural glass.** Original versus flattened glass: 425 to 479 on every slide. Natural references: same-slide glass versus glass 34 to 160, between slides 97, kept noisy glass versus omittable glass 167 to 384. So a flat tile is 3 to 13 times the within-slide glass spread away and about 4.5 times the between-slide distance. 8 to 10 of 12 slides have 92 to 100 % of flat patches outside the 95 % cloud of the original glass (exceptions: slide `2` and, for the patch token, `1e54c5e4`, `53966165`, `64a65013`).
- **Tissue-edge patches (half flattened):** CLS distance 19 to 138 (median over slides about 45) against 41 to 371 for a 32-px shift of the window, ratio flattened/shift32 below 1 on 9 of 12 slides (0.05 to 0.86), above 1 on `64a65013` (2.1) and `6694a300` (2.7). The mean patch token is more sensitive: 167 to 257, 2.4 to 5.4 times the 32-px-shift distance on 11 of 12 slides. Pair counts are small on some slides (5, 19, 20 pairs for `1e54c5e4`, `68b89728`, `1ada7212`); on `1e54c5e4` the omitted neighbours were already pixel-constant and the distance is 0.
- **Slide identity is retained.** 1-NN slide-ID accuracy (12 classes, chance 8.3 %): original glass 41 % (CLS) / 35 % (patch token), flat patches 39 % / 38 %. A probe trained on original glass and applied to flat patches drops to 6 % / 17 %, because flat patches lie in a different region of embedding space. Omission neither removes nor adds slide information in the glass embeddings; the fill colour carries it.

## Reading
- **[hypothesis, supported]** Flat tiles are out-of-distribution for this encoder. They only matter if such tiles reach a model (tissue masks, patch grids that include glass). Real scanners already produce flat white padding, so a pipeline that filters background is unaffected; one that does not could see a small cluster of outlier embeddings in glass regions.
- Tissue-edge patches change moderately; the global token less than a 32-px re-framing of the patch on most slides, the averaged patch token more.
- The mitigation is at the user side (background filtering); no change to the omission rule is indicated by these data.

## Caveats
One encoder (DINOv2-base), 12 slides, layer 0 only, 224-px crops, one random sample (seed 12345), cosine distance scale not calibrated to any downstream task; no pathology-specific foundation model tested.
