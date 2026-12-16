# Tier-1 tuning, omission cost and HTJ2K (OpenJPH): measured profiling (2026-12-12 to 2026-12-16)

Written for the project owner. Tags: **[measured]** (logs in `tuning_runs_20261212/`, local only), **[verified in code]**, **[hypothesis]**, **[open]**. Replaces the estimates in [HTJ2K_Lossless_Estimate_Claude.md](HTJ2K_Lossless_Estimate_Claude.md) and the Tier-1 guesses in [SIMD_and_Cloud_Estimates_Claude.md](SIMD_and_Cloud_Estimates_Claude.md) section 3. Related: [Strip_Window_Cpp_Implementation_Claude.md](Strip_Window_Cpp_Implementation_Claude.md) (the transcoder), [OpenJPH_Coefficient_Input_Feasibility_Claude.md](OpenJPH_Coefficient_Input_Feasibility_Claude.md) (the patch), [TILED_FULL_vs_SPARSE_Claude.md](TILED_FULL_vs_SPARSE_Claude.md) and [Omission_QC_Consistency_Claude.md](Omission_QC_Consistency_Claude.md) (omission).

## 1. What was run

Build: Linux, Meson-built `libisyntax` in `build-ssse3/` (`-mssse3`, SIMD floor colour path), transcoder rebuilt with the experiment flags (commit `9ed48e9` and later). 16 threads on a 16-thread WSL2 machine, no DICOM output (Tier-1 on, coded bytes counted), `--threads 16`. Inputs read only: the 14 example files of `../example_ISYNTAX_files` (`1` to `13` and `PAS`, 89 MB to 1.7 GB). Scripts: `tools/transcode_tests/tier1_tune_batch.sh`, `omit_off_batch.sh`, `htj2k_pipeline_batch.sh`, `htj2k_omitoff_batch.sh`, `htj2k_test_run.sh`, `profiling_report.py`. Logs and the generated table: `tuning_runs_20261212/` (`REPORT.md`, `<file>_<config>.log`, `htj2k/htj2k_<file>.{csv,txt}`), **local only** (the folder is git-ignored by the owner's `tuning_runs*/` rule; the per-file table is reproduced in the appendix below, regenerate it with `tools/transcode_tests/profiling_report.py tuning_runs_20261212`).

| Config | What it changes | Files |
|---|---|---|
| `base` | production: OpenJPEG EBCOT via the coefficient-input patch, 64x64 code-blocks, omission S = 16 on layers 0 and 1 | 14 |
| `bypass` | `--cblk-sty 1`: selective arithmetic-coding bypass ("lazy") | 14 |
| `c128x32` | `--cblk 128,32` | 14 |
| `omitoff` | `--omit -1`: no omission, omission pixel test skipped, exact-constant frames still take the fast path | 14 |
| `htj2k` | `--htj2k`: HTJ2K lossless, RPCL, transfer syntax `.202`, patched OpenJPH coefficient input | 6 (`1 3 5 8 10 PAS`) |
| `htj2k_omitoff` | `--htj2k --omit -1` | 6 |

The HTJ2K and no-omission runs sample the Tier-1 round trip (stock OpenJPEG decode of our own coefficients): `--roundtrip --verify-every 200`, **0 bad frames in 1,966 (htj2k) and 2,672 (htj2k_omitoff) sampled frames** **[measured]**. The base, bypass, c128x32 and omitoff runs did not sample it.

## 2. Where the time goes (thread-seconds by phase) **[measured]**

Phase thread-seconds are wall time inside each phase summed over threads, so they are inflated when 16 threads share cores (SMT, memory); read ratios, not absolutes.

| Config (files) | Wall s | Tier-1 | Omission test | Builder | Pixel path | Total thread-s |
|---|---|---|---|---|---|---|
| base (14) | 1126 | 8,540 (61 %) | 2,962 (21 %) | 1,752 (12 %) | 762 (5 %) | 14,105 |
| base (6 files) | 455 | 3,415 (60 %) | 1,212 (21 %) | 737 (13 %) | 302 (5 %) | 5,701 |
| htj2k (6) | 350 | 1,050 (28 %) | 1,277 (34 %) | 1,059 (28 %) | 324 (9 %) | 3,750 |
| htj2k_omitoff (6) | 310 | 1,299 (37 %) | 0 | 2,101 (60 %) | 77 (2 %) | 3,514 |
| omitoff, EBCOT (14) | 1136 | 10,373 (70 %) | 0 | 4,085 (28 %) | 241 (2 %) | 14,791 |

Tier-1 is 61 % of the CPU in production (not the 90 to 95 % assumed by the HTJ2K estimate, and not "not the bottleneck" as the hypothesis in [Multi_File_Strip_Analysis_Claude.md](Multi_File_Strip_Analysis_Claude.md) section 4 said). The omission pixel test is a fifth.

## 3. Tier-1 settings with OpenJPEG EBCOT (14 files, relative to base) **[measured]**

| Config | Wall | Tier-1 thread-s | Total thread-s | Coded size |
|---|---|---|---|---|
| bypass | 0.97 x | 0.93 x | 0.96 x | **1.05 x** |
| c128x32 | 1.01 x | 1.02 x | 1.02 x | 1.00 x |
| omitoff | 1.01 x | 1.21 x | 1.05 x | **1.12 x** |

- **BYPASS** (T.800 selective arithmetic-coding bypass: from the fifth bit-plane down, the significance and refinement passes are written raw instead of through the MQ coder; the encoder still forms contexts for the cleanup passes, hence the small gain). 7 % less Tier-1 time for 5 % bigger files: not worth it for storage. On `1.isyntax` a 32x32 block size was also tried (smoke test only): 2.4 % larger and 13 % slower, so it was dropped from the batch.
- **128x32 blocks**: no gain.
- **No omission, EBCOT**: wall time unchanged, 5 % more CPU, 12 % more bytes. Omission (S = 16) is therefore roughly time-neutral and saves 12 % of the bytes; its real cost is the pixel test (21 % of CPU), which is the next thing to make cheaper (section 6).

## 4. HTJ2K (OpenJPH 0.26.0 with the coefficient-input patch) **[measured]**

Relative to base on the same six files:

| Config | Wall | Tier-1 | Total thread-s | Coded size |
|---|---|---|---|---|
| htj2k | 0.77 x | 0.31 x | 0.66 x | 1.11 x (+9.7 % to +12 % per file) |
| htj2k_omitoff | 0.68 x | 0.38 x | 0.62 x | 1.24 x |

- The block coder is 4 to 7 times cheaper (single-thread microbenchmark, `tools/transcode_tests/htj2k_compare.cpp`, sampled frames of `1`, `5`, `PAS`: HT 4.2 x, 5.1 x, 6.4 x faster than the OpenJPEG coefficient route), as estimated. **The end-to-end gain is only about 1.5 x in CPU and 1.3 x in wall time**, because after the switch Tier-1 is 28 % of the work (omission test 34 %, builder 28 %). The earlier estimate of 3 to 6 x assumed Tier-1 was 90 to 95 %.
- Size is +10 to +12 % (estimate was +10 to +20 %).
- In OpenJPH the coefficient route and the pixel route cost the same per frame (PAS: 0.8 ms either way; the DWT is cheap), so the patch matters for bit-exactness with the wavelet-domain colour conversion, not for speed.
- Byte identity (patch test plan, step 1): for every frame whose decoded pixels reproduce the coefficients (unclipped), the coefficient-input codestream is byte for byte the stock OpenJPH pixel-route codestream (0 differences in 34 + 1,015 + 219 frames of `1`, `PAS`, `5`); all codestreams decode with OpenJPEG 2.5.4 to the same pixels (0 failures). Many frames (57 % of those sampled from `1`, 3 % of `PAS`) are "clipped": decoding our coefficients clamps pixels outside 0..255, a consequence of the wavelet-domain colour conversion (Color_Conversion_Claude.md), not of HTJ2K; for these only the coefficient route is exact.

## 5. Omission with HTJ2K (6 files, with omission -> without) **[measured]**

| | Wall | Tier-1 | Omission test | Total thread-s | Coded MB |
|---|---|---|---|---|---|
| all six | 350 -> 310 s (0.89 x) | 1,050 -> 1,299 (1.24 x) | 1,277 -> 0 | 3,750 -> 3,514 (0.94 x) | 11,115 -> 12,451 (**1.12 x**) |

Per file (total thread-s, bytes): `1` 0.90 x, 1.16 x; `3` 0.89 x, 1.11 x; `5` 0.97 x, 1.16 x; `8` 0.86 x, 1.06 x; `10` 0.92 x, 1.06 x; `PAS` 1.02 x, 1.20 x (a loss in CPU). Removing the test saves 1,277 thread-s, but about 70 % comes back as extra builder and Tier-1 work for the previously omitted glass frames. **Skipping omission is a small time gain for 12 % more storage and is not recommended.**

## 6. Two bugs found on the way **[verified]**

1. **OpenJPH 0.26.0 HT encoder table initialisation races** (`initialize_block_encoder_tables`, lazy `static bool`, no lock): when several threads created their first codestream at once, one thread's `memset` zeroed tables others were reading, giving malformed HT code-blocks (OpenJPEG: "Malformed HT codeblock", OpenJPH: "Error decoding a codeblock"). Nondeterministic: 1 frame failed in a first run, 4 in another, none in the third, always among the first frames. Fixed with `std::call_once` in `patches/openjph-0.26.0-coefficient-input.patch`; four runs after the fix were byte-identical and all 11,227 frames of `1.isyntax` decoded and equalled the EBCOT frames pixel for pixel. The first review files for the viewers (2026-12-12) contained one such frame.
2. Sampling the round trip every 200 frames missed that bug: a full decode of the output is the real check.

## 7. Viewer status (owner's reports) **[open]**

MicroDICOM, QuPath and SlideScape could not open the first HTJ2K files (QuPath froze on layer 0). The owner now reports a patched QuPath that reads them (QuPath's bundled OpenJPEG; BioFormats disabled for `.dcm`). OpenJPEG 2.5.x decodes HT but has no HT encoder (upstream issue #1487 open, no PR), so OpenJPH stays the encoder. wsidicom 0.37 and `dciodvfy` do not know the HTJ2K transfer syntaxes. Review files: `/mnt/d/DpsDICOM/htj2k_review/1/` (`1.isyntax`, transfer syntax `.202`, RPCL; the `.201` variant is `--htj2k-plain`). The PS3.5 constraints of `.202` beyond the progression order were not checked **[open]**.

## 8. Conclusions and next steps

1. Keep EBCOT `.90` as the production codec until the viewer question is settled; keep omission on.
2. HTJ2K is worth about 1.5 x in CPU (1.3 x in wall) for +10 to +12 % in bytes; on the 1.7 million-file plan that is a modest change, not the 3 to 6 x of the estimate. **[hypothesis]** Making the omission pixel test cheap (decide from stored coefficients before any pixel decode; the prefilter already rejects most tissue frames) would help both codecs: it is 21 % of base CPU and 34 % of HTJ2K CPU.
3. Not measured: HTJ2K decode speed in the viewers; HTJ2K with the 128x32 or other block sizes; the Kakadu HTJ2K route (SDK not installed; the check at each session start continues); the effect of file size on cloud cost (SIMD_and_Cloud_Estimates).
4. Cleanup: `tuning_runs_20261212/htj2k/frames_*` (1.1 GB of dumped coefficient frames) can be deleted.

## Appendix: per-file results

Cells: wall s / Tier-1 thread-s / total thread-s / coded MB (16 threads).

| file | base | bypass | c128x32 | omitoff | htj2k | htj2k_omitoff |
|---|---|---|---|---|---|---|
| 1 | 9 / 57 / 108 / 175 | 9 / 52 / 104 / 182 | 10 / 56 / 109 / 176 | 10 / 76 / 115 / 204 | 8 / 20 / 77 / 195 | 7 / 25 / 69 / 227 |
| 2 | 90 / 626 / 1114 / 1780 | 87 / 585 / 1078 / 1868 | 87 / 602 / 1083 / 1786 | 88 / 746 / 1121 / 1949 | - | - |
| 3 | 53 / 353 / 640 / 1047 | 51 / 334 / 620 / 1086 | 52 / 355 / 637 / 1051 | 55 / 458 / 680 / 1162 | 41 / 117 / 445 / 1170 | 36 / 145 / 397 / 1298 |
| 4 | 62 / 394 / 748 / 1243 | 62 / 377 / 738 / 1303 | 70 / 456 / 833 / 1248 | 67 / 550 / 828 / 1472 | - | - |
| 5 | 46 / 322 / 558 / 947 | 44 / 294 / 532 / 979 | 46 / 320 / 559 / 949 | 45 / 394 / 576 / 1094 | 34 / 93 / 355 / 1048 | 31 / 123 / 344 / 1213 |
| 6 | 108 / 861 / 1367 / 2562 | 104 / 797 / 1306 / 2660 | 109 / 866 / 1373 / 2570 | 104 / 982 / 1372 / 2843 | - | - |
| 7 | 89 / 735 / 1144 / 2156 | 85 / 679 / 1082 / 2285 | 85 / 701 / 1092 / 2162 | 84 / 806 / 1117 / 2372 | - | - |
| 8 | 85 / 607 / 1063 / 1677 | 82 / 568 / 1025 / 1725 | 87 / 622 / 1082 / 1683 | 76 / 659 / 983 / 1781 | 67 / 208 / 735 / 1854 | 56 / 234 / 633 / 1970 |
| 9 | 124 / 1123 / 1604 / 3516 | 120 / 1070 / 1555 / 3817 | 132 / 1227 / 1728 / 3527 | 122 / 1259 / 1654 / 3807 | - | - |
| 10 | 131 / 1093 / 1680 / 3186 | 126 / 1011 / 1607 / 3276 | 131 / 1093 / 1680 / 3196 | 139 / 1301 / 1833 / 3377 | 100 / 334 / 1069 / 3501 | 86 / 365 / 984 / 3715 |
| 11 | 59 / 437 / 729 / 1307 | 56 / 403 / 694 / 1374 | 59 / 439 / 731 / 1311 | 62 / 557 / 797 / 1446 | - | - |
| 12 | 53 / 365 / 661 / 1074 | 51 / 338 / 636 / 1123 | 59 / 425 / 730 / 1077 | 57 / 493 / 738 / 1253 | - | - |
| 13 | 84 / 585 / 1037 / 1715 | 81 / 545 / 997 / 1825 | 83 / 592 / 1036 / 1720 | 85 / 739 / 1088 / 1951 | - | - |
| PAS | 131 / 983 / 1652 / 3008 | 127 / 924 / 1593 / 3183 | 131 / 980 / 1663 / 3019 | 142 / 1350 / 1887 / 3612 | 99 / 278 / 1069 / 3348 | 95 / 406 / 1086 / 4027 |

