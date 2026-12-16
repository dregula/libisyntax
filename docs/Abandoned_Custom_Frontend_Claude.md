# Abandoned: custom C++/AVX iSyntax front-end (2026-12-01)

**Status: abandoned before any code was written.** Question raised: should the transcoding pipeline get a new front-end (custom C++/AVX code) that reads an iSyntax file and emits requested codeblocks, or should it keep the modified libisyntax code? Answer: keep libisyntax. All numbers below are **from the existing docs** (not re-measured in this session).

## Why it was dropped

| Point | Evidence |
|---|---|
| Front-end cost is tiny | Decode 30.9 us/block + 7.7 ms/MB, IDWT 3 ns/sample (C-measured, [Halo_Strategy_Comparison_Claude.md](Halo_Strategy_Comparison_Claude.md)). For `1.isyntax` (33,867 blocks, 88.9 MB): about 1.0 s + 0.7 s = 1.7 core-s. |
| Tier-1 dominates | Production cost about 1.5 core-s per MB of output ([DpsBulk_Top_Level_Batch_Results_Claude.md](DpsBulk_Top_Level_Batch_Results_Claude.md)); the six-layer pyramid of `1.isyntax` is about 200 MB, so about 300 core-s. The front-end is about 0.5 % of the total; a 4x faster one saves about 0.4 %. |
| AVX has little to work on | The costly step is the serial Huffman + zero-run decode (bit-reader dependency chain). The vectorisable parts (bit-spread, 4x4 reorder, sign-magnitude) are already SSE. The AVX2/AVX-512 recompile test showed no gain ([SIMD_and_Cloud_Estimates_Claude.md](SIMD_and_Cloud_Estimates_Claude.md)). |
| I/O is the other limit | Reading from Isilon/Box bounds throughput before decode speed matters. |
| Existing code already does it | `libisyntax_tile_read_coefficients` returns stored coefficients (no IDWT, colour conversion, cache or lock), thread-safe, checked against the independent Python decoder and on 12,288 tiles serial vs threaded. A rewrite would need the same verification plus v1/v2 handling for no measurable gain. |

## What could still pay off (not pursued)

- **I/O shape:** read only the chunks a strip needs (`readahead`/`io_uring`), skip the 8-neighbour loads that exist for the IDWT. Changes I/O volume and latency, not decode speed; a thin C++ layer over the existing decoder would do.
- **Decode-only jobs:** if a job ever only dumped coefficients, the front-end would be the whole cost. The transcoder does not do that.
- **Bigger lever outside the front-end:** Tier-1 (OpenJPEG EBCOT) is about 99 % of CPU time. HTJ2K lossless (DICOM transfer syntaxes 1.2.840.10008.1.2.4.201 / .202) typically makes block coding several times faster. Cost: viewer and validator compatibility (SlideScape, OmniHisto) must be checked. **Hypothesis here; measured later: Tier-1 is 61 % of CPU (not 99 %) and HTJ2K cuts total CPU to 0.66 x, see [Tier1_Tuning_and_HTJ2K_Profiling_Claude.md](Tier1_Tuning_and_HTJ2K_Profiling_Claude.md).**

## Open follow-up (optional)

Profile one real slide (`perf` on `isyntax_strip_transcode`, per-stage breakdown) to confirm the 0.5 % figure before closing the question for good.
