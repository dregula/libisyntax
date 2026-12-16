# SIMD options (AVX2, AVX-512, SVE2) and AWS cost estimate for the iSyntax-to-DICOM transcoder (2026-11-28)

Companion to [DpsBulk_Top_Level_Batch_Results_Claude.md](DpsBulk_Top_Level_Batch_Results_Claude.md). Tags: **[verified]** (measured here), **[hypothesis]** (guess). AWS prices are third-party aggregator figures, not checked against AWS.

## 1. Where the CPU time goes **[verified]**

Thread-seconds summed over the 383 batch logs (583,625 s, 1.18 busy thread-s/MB; the elapsed cost was 1.5 because the transcoder is 78 % busy inside its wall time and the batch is 61 % busy overall, the copy to D: running between files):

| Phase | Share |
|---|---|
| Tier-1 (OpenJPEG block coder, patched coefficient-input mode) | 52 % |
| Omission pixel test (layers 0 and 1) | 30 % |
| Builder (frame coefficients) | 11 % |
| Pixel path | 6 % |
| Hulsken block decode | 0.6 % |

gprof on `1.isyntax` (tissue-rich, 1 thread): `opj_t1_cblk_encode_processor` 46 %, `opj_t1_enc_sigpass` 28 %, `opj_mqc_byteout` 1.5 % (Tier-1 about 74 %); own code: `fetch` 5.7 %, `unmallat` 4.9 %, `lift_cols` 3.6 %, `lift_rows` 2.4 %, `fwd_cols` 2.0 %, `mallat` 1.4 %, `colour_convert` 1.2 %. So own code is 25 % on tissue-rich slides and 47 % on glass-rich ones.

## 2. Measurement: recompiling with wider vectors **[verified]**

`5.isyntax`, 16 threads, three builds of `strip_transcoder.cpp` (the OpenJPEG library and libisyntax unchanged), identical coded bytes (946.65 MB) in all:

| Build | Wall (two runs) | Own-code phases (builder + pixel + omission test) |
|---|---|---|
| `-mssse3` (baseline) | 40.5, 40.9 s | 220 s |
| `-march=x86-64-v3` (AVX2) | 40.7, 40.5 s | 219 s |
| `-march=x86-64-v4 -mprefer-vector-width=512` (AVX-512) | 41.0, 41.5 s | 221 s |

**A recompile gives nothing.** GCC already vectorises the lifting loops with SSE (4 x int32), and the rest of the own-code time is copying, reordering and per-sample scalar code that wider registers do not speed up. Gains need rewritten kernels.

## 3. Guessed speed-ups from code changes **[hypothesis]**

| Change | Applies to | Guess, whole pipeline |
|---|---|---|
| Hand-written AVX2 kernels for `fetch`/`mallat`/`unmallat` (block copies), lifting (int16 where exact, as the decoder does), colour conversion, range test; remove the per-sample lambdas in `lp_down` | own code (25 to 47 %), 2 to 2.5 x faster | **1.15 x (tissue) to 1.35 x (glass-rich)** |
| AVX-512 on top | same | +3 to 5 % on Intel (Sapphire Rapids); about 0 on Zen 4 (256-bit units, double-pumped); AVX-512 gave no gain in the test above |
| SVE2 / NEON on Graviton | same | Graviton4 (c8g) SVE2 vectors are 128 bits wide, the same as NEON and SSE, so SVE2 over a plain NEON port gains only 1.0 to 1.15 x (predicated tails, better int16 operations); Graviton3 (c7g) has 256-bit SVE but not SVE2. Against hand-tuned AVX2 the SIMD part would be about 1.5 x slower per core; Tier-1 is scalar and about equal |
| Tier-1 speed-up (SIMD context formation as in Kakadu-style coders, or tuning OpenJPEG's sigpass/cleanup) | Tier-1 (52 to 74 %) | 1.3 to 1.5 x on that part, **1.15 to 1.2 x** total; large engineering effort, and the MQ coder itself stays serial |
| HTJ2K (DICOM HTJ2K Lossless transfer syntax) instead of J2K lossless | Tier-1 | block coder 3 to 10 x cheaper, but changes the agreed transfer syntax (`.90`) and viewer support is unverified; not part of the plan |
| Keep all cores busy: overlap the copy to the output disk, run two files at once, or several processes per instance | scheduling, no SIMD | **up to 1.3 x (78 % to 100 % inside the transcoder) and up to 1.6 x overall (61 % to 100 %)**; the cheapest gain |

**Measured 2026-12-12 to 12-16 ([Tier1_Tuning_and_HTJ2K_Profiling_Claude.md](Tier1_Tuning_and_HTJ2K_Profiling_Claude.md)):** Tier-1 tuning with OpenJPEG gave nothing worthwhile (BYPASS: Tier-1 0.93 x for +5 % bytes; 128x32 blocks: no change); HTJ2K gave Tier-1 0.31 x, total CPU 0.66 x, wall 0.77 x, +11 % bytes; skipping omission with HTJ2K: another 0.94 x CPU for +12 % bytes (not recommended). The omission pixel test (21 % of base CPU, 34 % of HTJ2K CPU) is now the largest single target.

Combined realistic x86 gain (AVX2 kernels 1.25 x, scheduling 1.3 x, Tier-1 tuning 1.1 x): about **1.8 x**, i.e. from 1.5 to about 0.8 core-seconds per MB equivalent.

## 4. AWS recommendation and cost per slide **[hypothesis]**

- **Instance:** spot `c7a.4xlarge` to `c7a.16xlarge` (AMD Zen 4, 1 vCPU = 1 physical core, 2 GiB per vCPU), several processes per instance of at most 16 threads each. On-demand $0.0513 per vCPU-hour in us-east-1 ($0.821/h for 16 vCPU, $3.28/h for 64); 1-year savings plan about 28 to 34 % less. Intel c7i has hyperthreaded vCPUs (15 to 30 % worse per unit of work); Graviton needs an untested ARM port (about 20 % cheaper per vCPU).
- **Per-vCPU rate:** 1.0 to 1.5 vCPU-s/MB, central 1.2 (unmeasured; Zen 4 core is about 0.9 of this desktop core and a vCPU is a whole core, against 0.6 of a core per hyperthread here). Hold it by scaling with processes, not threads per file (serial parts per file; mean file 122 s at 16 threads). Peak memory 1.4 GB per process; I/O is about 55 MB/s read and 100 MB/s write per 64-vCPU instance.
- **Cost per mean slide (1.48 GB):** 0.49 vCPU-h: on-demand **about $0.025** (range $0.021 to $0.032), 1-year plan about $0.018, spot about $0.010 (spot typically 50 to 70 % off). With the 1.8 x software gain, about $0.014 on-demand or $0.006 on spot.
- **Whole collection** (12,673 files, 18.8 TB, about 6,300 vCPU-h): about $320 on-demand (range $270 to $400), about $130 on spot; 10 instances of 64 vCPU finish in about 10 h (this machine: about 20 days).
- **Larger costs:** bringing about 34 TB of DICOM back out of AWS is roughly $3,000 (about $0.09/GB, unchecked), S3 storage of the output about $800 per month, upload of 18.8 TB at 100 MB/s about 2.2 days.

## 5. Open

Profile the glass-rich slides (the omission test) before writing kernels; measure one `c7a.4xlarge` for 30 minutes (about $0.40) to replace the per-vCPU guess; a Graviton port is only worth trying after the AVX2 kernels exist.
