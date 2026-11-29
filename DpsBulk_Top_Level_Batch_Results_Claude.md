# DpsBulk top-level batch: results (run 2026-11-27 21:51 to 2026-11-28 14:27; the 17 failures rerun 2026-11-28 evening, see section 7)

Companion to [DpsBulk_Collection_Claude.md](DpsBulk_Collection_Claude.md). Tags: **[verified]** (measured here), **[hypothesis]**, **[open]**. The owner ran `tools/transcode_tests/batch_dpsbulk.sh` (baseline build `build-ssse3`, 16 threads, default options: empty tiles white, label/macro skipped, orientation (0,-1,0,-1,0,0)) on the **top level of `DpsBulk` only**; no subdirectory was entered. Output: `/mnt/d/DpsDICOM/<guid>/<guid>_L<k>.dcm` plus a `DONE` marker. Per-file logs: `c_decoder_output/dpsbulk/logs/<guid>.log`; failures: `logs/failed.tsv`. (`batch.log` is empty because the owner redirected the console elsewhere.)

## 1. Outcome **[verified]**

| | Count |
|---|---|
| Top-level `.isyntax` files | 400 (505.7 GB) |
| Transcoded and copied (`DONE`) | **383** (493.3 GB input) |
| Failed | **17** (12.4 GB input), all the same error, none copied |
| Copy failures | 0 |
| Left-over work files in `c_decoder_output/dpsbulk/work/` | none |
| Not attempted | 1 `.tis` file (12.6 MB) and the 31 subdirectories |

Output: 914 GB for 493.3 GB of input, i.e. **1.85 x** (the planning figure was 2.3 x). D: now has 2.8 TB free of 3.9 TB.

Layers per slide (equals the "pyramid layers 0..K" line of each log for all 383): 8 layers on 5 slides, 9 on 26, 10 on 120, 11 on 232. So most production slides have 11 layers (scales 0 to 8 stored, two or three derived), more than the 9 to 10 expected earlier.

## 2. Checks in the run itself **[verified]**

All 383 logs report `0 mismatches` for the builder-versus-forward-transform check, the fast-path-versus-builder check, and `0 bad` for the Tier-1 round trip (the sampling is the default one, a small number of frames per file; with the default `--verify-every` the counts are mostly 0 checked, so this is a smoke test, not a proof). Peak process RSS: at most 1.41 GB.

Independent spot check on one mid-sized output (`8bd40456…`, 11 layers, 190 k x 101 k px): `dciodvfy` on layers 0 and 5 reports only the known warning about the lossy-compression method value `PHILIPS_DP_1_0`; wsidicom opens the folder but lists **7 of the 11 layers** as one pyramid (the deeper layers are dropped by wsidicom's 10 um origin tolerance: the open **origin-spread issue**, clamp option `--origin-clamp-um` on hold by the owner's decision). Only that one slide was spot-checked; no systematic validation of the other 382 was done.

## 3. Time and cost **[verified]**

- Summed transcoder wall time (from the logs): 46,914 s = 13.0 h; mean 122 s per file; slowest file 388 s.
- Elapsed from first to last `DONE`: 16.6 h (includes staging the next input from Box, copying to D:, and any pause; the owner's console log would say).
- Effective cost: 13.0 h x 16 threads / 493.3 GB = **about 1.5 core-seconds per MB** of input (upper bound: includes threads idle at each file's start and end). The earlier measured figures were 1.1 to 1.4.
- Overall throughput: 8.3 MB/s of input (about 15 MB/s of output) over the elapsed time, far below the Box read link (about 100 MB/s) and the D: write rate (110 MB/s). **The CPUs bind, not the I/O.**

## 4. The 17 failures **[verified]** cause; **[hypothesis]** fix

Every failure is the same abort: `FATAL: tile grid smaller than the coefficient array` (`strip_transcoder.cpp:370`, the check `need(padded size, s) > tiles x 128`). Nothing was written for them. They are v1 files like the rest (`PHILIPS UFS V1.6.6300 | Quality=2 | DWT=1 | Compressor=16`, 0.25 um), with 6 to 9 levels and 883 Mpx to 19.2 Gpx; sizes 25 MB to 2.7 GB.

**Cause:** in every one, a padded dimension is an exact multiple of the tile size (examples: 27648 x 32768, 31744 x 49152, 196608 x 68608; 17 of 17), so the stored coefficient grid ends exactly at the padded image edge. The transcoder's windowed IDWT needs 2 coefficients beyond that edge (`need() = ceil(n / 2^(s+1)) + 2`), and the check rejects the file instead of handling coefficients that do not exist. The rate is 4.3 % of files (3.0 % of bytes).

**Fixes tried (2026-11-28): see [Edge_Fix_Trials_Claude.md](Edge_Fix_Trials_Claude.md)** (`--edge-fix zero|mirror|replicate`: byte-identical output on two of the files; the 17 are not yet rerun). Original proposal: treat coefficients beyond the stored grid as missing (zero, as `libisyntax_tile_read_coefficients` already does for non-existent tiles) and drop the check, or extend with the whole-image mirror rule at the true image border. This needs a verification of exactness on such a file against the decoder, because the extension at the image edge decides the border frames. The list is in `logs/failed.tsv`; the same 17 files will recur in every other directory at about the same rate, so the fix is worth doing before the other 31 directories (see below).

## 5. What the subdirectories would need **[hypothesis]** (extrapolation from this run)

The 31 subdirectories hold about 18.3 TB (census: 12,673 files, 18.79 TB in total). At 1.85 x the output is about **34 TB** (the plan said 38 to 43), and at 0.0264 h per GB (13.0 h per 493 GB) the transcoding is about **20 days of wall time on this 16-core machine** (about 25 days with the observed overhead). D: has 2.8 TB free, so the work has to run in batches of about 2 TB of output (about 1.1 TB of input, about 1.3 days each) with the output moved off between batches, or on more machines. Nothing in the batch script limits this except the free space on D:.

## 6. Open items

1. ~~The 17 failed files~~ done, see section 7.
2. Validation of the other 382 outputs (dciodvfy sample, wsidicom, a viewer review of a few slides including one with 11 layers).
3. Decide the staging and capacity plan before entering any subdirectory (the owner's rule: top level only until told otherwise).
4. Still open from earlier: white versus black for non-scanned regions, origin clamp (on hold), the Extended Offset Table length convention, label and macro images (skipped).

## 7. Update: the 17 failures rerun with `--edge-fix zero` (2026-11-28 evening) **[verified]**

Fix and trials: [Edge_Fix_Trials_Claude.md](Edge_Fix_Trials_Claude.md) (`zero`, `mirror`, `replicate` gave byte-identical files on two of the failed slides, so `zero` was chosen). The owner approved the rerun; `batch_dpsbulk.sh` now takes `EXTRA_ARGS` (here `--edge-fix zero`), and a rerun skips folders that already have `DONE`.

- **All 17 now have `DONE`: the top level is complete, 400 of 400 `.isyntax` files** (the `.tis` file and the 31 subdirectories remain untouched). No failures, no copy errors, `failed.tsv` empty; the first-run list is kept as `logs/failed_first_run.tsv`.
- The 17 reruns: 17 transcoder runs, summed wall 1,276 s; layers per slide 8 (1 slide), 9 (3), 10 (8), 11 (5); sampled exactness checks 0 mismatches, 0 bad (the default sampling checks few or no frames, as in section 2). The last file (`fb83a66c…`, 2.7 GB, 195,077 x 100,869 px, 11 layers, 300 s wall) is the only one reported with **missing columns** (the right edge: 2 columns per scale; the other 16 were not inspected by column or row, the trial file `3ef7d5ea…` had missing rows). dciodvfy gives only the known `PHILIPS_DP_1_0` warning; wsidicom lists 7 of the 11 layers (the known origin-spread issue).
- The edge fix is evidenced by byte-identity of the three fills on two slides with **missing rows**; for missing **columns** I rely on the same argument (the missing coefficients lie beyond the image, in non-existent tiles overwritten white) and did not run the three-fill comparison on `fb83a66c…` **[hypothesis]**.
- **Final totals for the top level:** 400 slides, 505.7 GB of input, 936 GB of DICOM on D: (1.85 x), 2.8 TB free of 3.9 TB. `_edge_fix_trials/` (1.2 GB) is still on D: for review and is not part of the totals.
