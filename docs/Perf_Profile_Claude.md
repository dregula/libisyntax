# perf profile of `isyntax_strip_transcode` (2026-12-10)

Tags: **[verified]** measured here. Build: `build-ssse3` (Meson, `-mssse3`, binary dated 2026-12-07 21:16), commit dc31538, Intel i9-13900 (16 cores / 32 threads, WSL2), production flags (`--threads N --dicom`, default omission S = 16 on layers 0-1, Tier-1 on, `trunc` colour). `perf record -e cpu-clock -F 999` (user-space software sampling; flat profile only, no call graph under WSL2). Script: `tools/transcode_tests/perf_profile.sh`; raw data: `$SOURCEROOT/c_decoder_output/perf_20261210_160052/`.

## 1. perf CPU share by function group (user CPU samples) **[verified]**

| Group | 1 / 1 thr | 1 / 16 thr | 5 / 1 thr | 5 / 16 thr |
|---|---|---|---|---|
| OpenJPEG (Tier-1 `cblk_encode_processor` 38 %, `enc_sigpass` 24 to 25 %, `mqc_byteout` 1 %, `tcd_copy_tile_data`) | 65.7 % | 62.3 % | 64.6 % | 64.1 % |
| Own transforms (`fetch`, `lift_cols/rows`, `mallat`, `fwd_cols`, `colour_convert`, per-sample lambda) | 17.7 % | 17.4 % | 17.8 % | 16.7 % |
| libc memory (`memset` 5 to 9 %, `memmove` 2 %, malloc) | 9.5 % | 13.7 % | 10.6 % | 12.8 % |
| Hulsken decode (`isyntax_hulsken_decompress`) | 5.8 % | 5.2 % | 5.3 % | 4.7 % |
| other | 1.2 % | 1.4 % | 1.5 % | 1.5 % |
| CPU seconds (samples / 999) | 33.5 | 59.5 | 238 | 345 |
| Wall | 34.0 s | 5.2 s | 1087 s | 27.3 s |

The shares are nearly identical across the two slides and thread counts.

## 2. The transcoder's own phase counters (thread-seconds) **[verified]**

| Phase | 1 / 1 thr | 1 / 16 thr | 5 / 1 thr | 5 / 16 thr |
|---|---|---|---|---|
| Tier-1 | 22.6 (72 %) | 38.5 (76 %) | 621.6 (64 %) | 229.1 (77 %) |
| Omission pixel test | 2.8 (9 %) | 5.7 (11 %) | 113.1 (12 %) | 25.3 (8 %) |
| Builder | 2.2 (7 %) | 4.1 (8 %) | 141.5 (15 %) | 35.2 (12 %) |
| Block decode | 2.9 (9 %) | 0.7 (1 %) | 76.4 (8 %) | 3.5 (1 %) |
| Pixel path | 0.8 (3 %) | 1.9 (4 %) | 19.4 (2 %) | 5.8 (2 %) |

## 3. Findings

1. **Tier-1 and OpenJPEG are about 62 to 66 % of CPU (perf), 64 to 77 % by phase counters**, on both a tissue-rich and a glass-heavy slide. This is above the batch figure (52 %) and below the "90 to 99 %" assumed in the HTJ2K and custom-front-end notes. Amdahl on 64 %: a 5x faster block coder gives about 1.9x, 10x gives about 2.4x.
2. **Own transforms plus memory traffic are about 28 to 31 %**, so wider SIMD alone is capped (consistent with the AVX2 recompile giving nothing). `memset`/`memmove` are 10 to 14 % and look like cheap wins (buffer zeroing and copying; not yet attributed to a caller because there is no call graph).
3. **Hulsken decode is about 5 %** of CPU (0.6 % in the batch counters measured differently), so the front-end is not the lever.
4. **Parallel efficiency at 16 threads is poor.** `1.isyntax`: CPU 33.5 s (1 thread) to 59.5 s (16 threads), +78 %, wall speed-up only 6.5x; Tier-1 thread-seconds grow 22.6 to 38.5 (1.7x for identical work), which looks like hyperthread sharing / memory-bandwidth contention (16 threads on 32 logical CPUs, perf itself adds some). `5.isyntax`: CPU 238 s to 345 s (+45 %). Busy fraction at 16 threads: about 61 % (file 1) and about 68 % (file 5) of wall x 16 by the phase counters. Scheduling and contention are therefore a larger lever than the instruction mix.
5. **The omission pixel test cannot be separated in the flat profile** (it shares `fetch`, `lift_*`, the lambda and `memset` with the builder); only the phase counters give it: 8 to 12 %, down from the 30 % of the batch (5.isyntax: the earlier shortcut and file-specific differences).

## 4. Caveats **[open]**

- **`5.isyntax`, 1 thread: wall 1087 s but only 238 CPU-seconds sampled.** The run mostly waited (I/O, page cache, or another process) so the 1-thread phase-counter seconds for file 5 (974 thread-s, wall inside each phase) are inflated about 4x and the perf CPU shares are the reliable column. Worth a rerun on an idle machine before quoting a 1-thread wall time.
- One run per cell; no repeats. perf samples user space only (kernel and I/O excluded).
- Production `EXTRA_ARGS` of `batch_dpsbulk.sh` are not recorded; the defaults (S = 16, layers 0-1) were used.
- Not measured: output writing to D:, scheduling between files, and the 30 % omission share seen in the batch.
