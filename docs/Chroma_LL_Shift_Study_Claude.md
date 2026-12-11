# `--chroma-ll-shift` study on ten production slides (2026-11-28)

Companion to [Color_Conversion_Claude.md](Color_Conversion_Claude.md) (sections C4 and C5). Tags: **[verified]** (measured here), **[hypothesis]**, **[open]**.

## 1. What was tested

New transcoder option `--chroma-ll-shift kb,kr` (`strip_transcoder.cpp`): after the wavelet-domain colour conversion of every **coded** frame, the integer `kb` is added to the LL band of Cb and `kr` to the LL band of Cr (64 samples each per 256-px frame; an exact shift of the whole decoded plane). Constant (omitted) frames are not touched. Default 0,0 (unchanged output). Tested value: **+5, +3** (the layer-0 bias measured earlier on `1.isyntax`, in-sample there; applied unchanged to all ten slides and all layers).

**Slides:** ten top-level `DpsBulk` files processed in the batch, chosen by size from a random sample of 56 (173 MB, 292, 389, 476, 663, 840, 1,038, 1,318, 1,660 and 1,885 MB; 8.74 GB in all; 10 to 11 pyramid layers). **All 60 sampled headers are the same scanner and settings** (`UFS Scanner`, serial FMT0180, software V1.6.6300, `Quality=2 | DWT=1 | Compressor=16`, acquired 2017-01/02), so this tests slide-to-slide variation (stain, tissue), **not** scanners or software versions **[open]**. List: `c_decoder_output/dpsbulk/chroma_ll_ten.tsv`.

**Runs:** each slide transcoded twice with the same binary (`build-ssse3`, 16 threads, machine otherwise idle; shift 0,0 and 5,3; order alternating; the first three slides ran four times, ABBA, for a noise estimate). Outputs were in `c_decoder_output/chroma_ll_study/<guid>/{base,shift}` (32 GB; the DICOM files were deleted from Box on 2026-12-10, only results.csv, report.txt and the small files are kept in `c_decoder_output/archive_from_box_20261210/chroma_ll_study_small_files/`) ( kept; can be deleted).

**Chroma measurement:** per slide and layer (0, 1, 2, 3, 5), 40 random coded frames (not constant, at least 20,000 pixels with luma < 215), decoded with OpenJPEG, against **reference pixels from the truncating libisyntax build** (`builddir/libisyntax.so`, SDK-style; `tools/transcode_tests/dump_regions.c`; the same build matched the independent numpy reconstruction in 100.00 % of pixels). Frame-to-reference alignment: the frame origin of the log plus an offset found by search (+-6 px, best of three frames), identical for all ten slides: layer 0 (0,0), layer 1 (-1,-1), layers 2 to 5 (-2,-2). Classes by reference luma: **tissue** < 215, **glass** >= 215 (scanned glass, not pure white), **white** = exactly (255,255,255) (empty-tile filler inside coded frames). Cb and Cr errors are (B - G) and (R - G) of the decoded minus the reference; colour difference is CIE76 dE on sRGB (D65). Pixels where the reference differs from the decoded by more than 40 in any channel were excluded and counted: they are the **reference's own artefact** (the truncating build has no lower clamp, so values below 0 wrap to 239 to 255, while the DICOM clamps to 0; verified on frames of `7c7f050a`: reference 255 where decoded 0). Tools: `chroma_ll_study_run.sh`, `chroma_ll_study_analyze.py`, `chroma_ll_study_report.py` (output `report.txt`, `results.csv` in `c_decoder_output/chroma_ll_study/`).

## 2. Chroma changes in tissue **[verified]**

Layer 0, per slide (40 frames each, 1.4 to 2.1 M tissue pixels; mean error, then RMS, then dE76, base -> shift):

| Slide | Cb mean | Cr mean | RMS Cb | RMS Cr | dE mean | dE 99th pct | dE > 2.3 |
|---|---|---|---|---|---|---|---|
| 35112618 | -5.04 -> -0.04 | -3.00 -> +0.00 | 5.25 -> 1.46 | 3.25 -> 1.26 | 3.00 -> 0.84 | 4.9 -> 2.3 | 79 % -> 0.8 % |
| 7438041f | -5.05 -> -0.05 | -3.00 -> -0.01 | 5.26 -> 1.46 | 3.26 -> 1.26 | 2.91 -> 0.80 | 4.7 -> 2.2 | 76 % -> 0.7 % |
| 5824cc85 | -5.16 -> -0.16 | -3.06 -> -0.07 | 5.37 -> 1.51 | 3.32 -> 1.28 | 3.05 -> 0.76 | 4.9 -> 2.3 | 84 % -> 1.3 % |
| 7c7f050a | -5.05 -> -0.05 | -3.03 -> -0.03 | 5.25 -> 1.43 | 3.28 -> 1.24 | 3.07 -> 0.84 | 5.0 -> 2.3 | 82 % -> 0.9 % |
| 3a5159cf | -5.00 -> +0.00 | -3.02 -> -0.02 | 5.20 -> 1.43 | 3.27 -> 1.24 | 3.08 -> 0.83 | 5.0 -> 2.3 | 83 % -> 1.1 % |
| 1c7fffbd | -4.96 -> +0.04 | -2.96 -> +0.04 | 5.17 -> 1.46 | 3.22 -> 1.26 | 2.97 -> 0.83 | 4.9 -> 2.3 | 79 % -> 1.0 % |
| 6c9531b2 | -5.12 -> -0.12 | -3.08 -> -0.09 | 5.33 -> 1.47 | 3.33 -> 1.27 | 2.99 -> 0.83 | 4.8 -> 2.2 | 79 % -> 0.8 % |
| 862d339d | -5.03 -> -0.03 | -3.00 -> +0.00 | 5.23 -> 1.45 | 3.25 -> 1.24 | 3.01 -> 0.83 | 4.9 -> 2.3 | 81 % -> 0.9 % |
| 247acee2 | -5.13 -> -0.13 | -3.11 -> -0.11 | 5.34 -> 1.47 | 3.36 -> 1.27 | 2.94 -> 0.81 | 4.7 -> 2.2 | 78 % -> 0.6 % |
| 0a7e4abb | -5.00 -> +0.00 | -2.98 -> +0.02 | 5.20 -> 1.44 | 3.23 -> 1.25 | 3.04 -> 0.83 | 5.0 -> 2.3 | 81 % -> 1.0 % |

**The bias is the same on all ten slides:** per-slide mean Cb -4.96 to -5.16 and Cr -2.96 to -3.11 on layer 0; the frame-to-frame sd of the frame means is 0.12 to 0.29. So the fixed constants (+5, +3) work on every slide tested: mean dE 3.01 -> 0.82 (worst slide 0.84), nothing above dE 5 (before: 0.3 to 1.1 % of pixels), Y' identical in base and shift output in 100.00 % of unclamped pixels on every slide and layer.

**The bias depends on the layer** (mean over slides, tissue; range of the per-slide means in brackets):

| Layer | Frames | Base Cb | Base Cr | dE base | Shift Cb | Shift Cr | RMS Cb / Cr after | dE after (worst slide) | dE > 2.3 after | best integer constants |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 382 | -5.05 [-5.16, -4.96] | -3.02 | 3.01 | -0.05 | -0.03 | 1.46 / 1.26 | 0.82 (0.84) | 0.9 % | 5, 3 |
| 1 | 386 | -5.61 [-5.74, -5.43] | -3.36 | 3.33 | -0.61 | -0.36 | 1.71 / 1.43 | 0.96 (0.98) | 2.2 % | 6, 3 |
| 2 | 370 | -6.10 [-6.20, -6.00] | -3.64 | 3.62 | -1.11 | -0.64 | 2.08 / 1.66 | 1.14 (1.19) | 6.1 % | 6, 4 |
| 3 | 342 | -6.10 [-6.23, -5.89] | -3.63 | 3.62 | -1.10 | -0.64 | 2.08 / 1.65 | 1.14 (1.18) | 6.1 % | 6, 4 |
| 5 | 167 | -6.10 [-6.23, -5.93] | -3.63 | 3.60 | -1.10 | -0.63 | 2.07 / 1.63 | 1.13 (1.18) | 5.7 % | 6, 4 |

This is the theory of C5: layers 0 and 1 have quantized, sparse chroma details; from layer 2 the details are dense and the rounding bias is larger (-6.1, -3.6), and it is constant from layer 2 up. With (+5, +3) on every layer the residual is Cb -1.1 and Cr -0.6 on layers >= 2, dE 1.14, still below the usual just-noticeable 2.3 for 94 % of pixels. Per-layer constants (0: 5,3; 1: 6,3; >= 2: 6,4) would leave about +-0.4 on all layers, i.e. dE near 0.83 (**not run [hypothesis]**).

Mean RGB shift in tissue (R, G, B): base (-0.50, +2.53, -2.53) -> (+0.50, +0.53, +0.47) on layer 0; base (-0.72, +2.93, -3.18) -> (+0.28, +0.92, -0.18) on layer 2.

**Other pixel classes in coded frames** (pixel-weighted over slides):
- **Glass** (scanned, noisy): the same bias, the same fix: layer 0 Cb -4.78 -> +0.22, Cr -2.81 -> +0.18, dE 2.76 -> 0.78; layer 1 3.08 -> 0.87; layers 2 and 3 about 3.3 -> 1.0.
- **White filler** (exactly 255,255,255 in the reference; few pixels, because filler frames are mostly written as constant frames and are not touched): without the shift these pixels are nearly white already (dE 0.16 on layer 1); the shift tints them: layer 1 G -1.51, share of pixels not pure white 18 % -> 92 %, dE 0.16 -> 1.01; layer 2 G -0.86 (dE 0.34 -> 0.58); layer 3 G -0.68 (0.63 -> 0.47). Layer 0 has only 210 such pixels. **The predicted tint exists but is small (about 1 level of G on a tiny area, only inside coded frames that mix tissue and filler).**
- **Reference wrap artefact:** 669,972 tissue pixels (1.0 %) were excluded as wrapped values of the reference, in seven of ten slides, almost all in `5824cc85` (302,926 pixels on layer 0, about 18 % of its sampled tissue pixels; dark stain or marker). On those pixels the DICOM (clamped) and the truncating build disagree by up to 255; this is independent of the shift.

## 3. File size **[verified]**

| Slide | Base | Shift | Change | Largest per-layer change |
|---|---|---|---|---|
| 35112618 | 233.3 MB | 233.3 MB | +7,148 B (+0.003 %) | +0.37 % (layer 8, a few KB) |
| 7438041f | 480.8 MB | 480.7 MB | -85,020 B (-0.018 %) | +0.12 % (layer 8) |
| 5824cc85 | 612.1 MB | 612.0 MB | -122,170 B (-0.020 %) | +0.10 % (layer 8) |
| 7c7f050a | 828.0 MB | 827.9 MB | -61,222 B (-0.007 %) | +0.12 % (layer 8) |
| 3a5159cf | 1,167.5 MB | 1,167.2 MB | -371,388 B (-0.032 %) | +0.04 % (layer 8) |
| 1c7fffbd | 1,391.5 MB | 1,391.2 MB | -271,708 B (-0.020 %) | +0.02 % (layer 9) |
| 6c9531b2 | 1,761.0 MB | 1,760.9 MB | -145,364 B (-0.008 %) | +0.02 % (layer 9) |
| 862d339d | 2,574.4 MB | 2,574.1 MB | -274,226 B (-0.011 %) | +0.07 % (layer 10) |
| 247acee2 | 3,010.7 MB | 3,010.6 MB | -78,314 B (-0.003 %) | +0.08 % (layer 10) |
| 0a7e4abb | 3,617.4 MB | 3,616.7 MB | -658,866 B (-0.018 %) | +0.04 % (layer 10) |
| **Total** | **15,676.6 MB** | **15,674.6 MB** | **-2,061,130 B (-0.013 %)** | |

**No measurable size cost** (the sign is mostly negative: a smaller LL magnitude codes in marginally fewer bytes; the largest per-layer change is on the smallest top layers, a few KB).

## 4. Transcoding time **[verified]**

Wall seconds, two runs of each variant (first three slides: four runs in ABBA order), 16 threads:

| Slide | Base wall | Shift wall | Ratio shift / base | Thread-seconds |
|---|---|---|---|---|
| 35112618 | 15.4, 14.4 | 14.2, 14.4 | 0.960 | 155 -> 152 |
| 7438041f | 32.5, 32.8 | 32.6, 32.6 | 0.998 | 369 -> 366 |
| 5824cc85 | 43.5, 43.7 | 43.7, 43.4 | 0.999 | 503 -> 503 |
| 7c7f050a | 51.4 | 52.7 | 1.025 | 601 -> 618 |
| 3a5159cf | 85.1 | 83.4 | 0.980 | 1,002 -> 982 |
| 1c7fffbd | 89.7 | 89.8 | 1.001 | 1,070 -> 1,072 |
| 6c9531b2 | 99.9 | 100.9 | 1.010 | 1,205 -> 1,213 |
| 862d339d | 134.6 | 135.1 | 1.004 | 1,635 -> 1,635 |
| 247acee2 | 142.5 | 145.3 | 1.020 | 1,746 -> 1,792 |
| 0a7e4abb | 203.6 | 208.1 | 1.022 | 2,506 -> 2,528 |
| **Sum** | **898 s** | **906 s** | **1.009** (per-slide mean 1.002, range 0.960 to 1.025) | **10,791 -> 10,861 (+0.65 %)** |

The run-to-run difference of the **same** variant is 1.7 % on average (6.7 % at most), so **the shift costs no measurable time**; by construction it is 128 integer additions per coded frame.

## 5. Conclusions and caveats

1. A fixed LL shift removes the mean chroma bias on all ten slides (dE 3.0 -> 0.8 on layer 0) at no size or time cost, and leaves Y' untouched. The residual error (RMS Cb 1.5, Cr 1.3) is fine-scale jitter and the file stays marked lossy.
2. The constants must depend on the layer: use about (5, 3) on layer 0, (6, 3) on layer 1 and (6, 4) from layer 2 (**[hypothesis]**: per-layer constants not yet implemented or run). One pair (5, 3) leaves dE 1.0 to 1.2 on layers >= 1.
3. All ten slides share one scanner and software version; the constants must be re-measured for other devices, software versions and `Quality` settings before use on the other 31 directories **[open]**. A cheap check: the same study on a few files per directory.
4. The shift slightly tints filler pixels inside coded frames (G about -1) and should not be applied to frames that are mostly filler; constant frames are already excluded. A per-frame rule (skip when the share of non-zero details is very small) is not implemented.
5. Not yet an applied default: the option is off unless given. Applying it would change every output file, so the existing 400-slide output on D: would have to be regenerated (about 16 hours on this machine) if the owner decides to adopt it.

## 6. Reproduce

```bash
ninja -C build-ssse3 && tools/transcode_tests/build_strip_transcoder.sh
gcc -O2 -Isrc -o $TMPDIR/dump_regions tools/transcode_tests/dump_regions.c -Lbuilddir -lisyntax -Wl,-rpath,$PWD/builddir   # builddir = truncating build
tools/transcode_tests/chroma_ll_study_run.sh ../c_decoder_output/dpsbulk/chroma_ll_ten.tsv                                 # stage 1 (about 34 min)
.venv/bin/python3 -I tools/transcode_tests/chroma_ll_study_analyze.py ../c_decoder_output/dpsbulk/chroma_ll_ten.tsv ../c_decoder_output/chroma_ll_study/results.csv 3   # stage 2 (about 3 min)
.venv/bin/python3 -I tools/transcode_tests/chroma_ll_study_report.py                                                       # stage 3
```

## 7. Owner's visual check and decision status (2026-11-28, evening)

The owner compared one `base/` against `shift/` output in QuPath (slide `0a7e4abb…`, the largest of the ten, an **immunoperoxidase slide with mostly DAB-type, light blue-purple background**, not H&E) and reports that **the difference is subtle, if even detectable**. This fits the measured mean dE76 of about 3 before the shift (just above the usual just-noticeable 2.3) and 0.8 after it, and it means the one slide viewed says little about stains with stronger chroma.

**Update 2026-12-10: adopted for the standard v0.1 pipeline** after the owner compared original and derived files in SlideScape (see [Review_Decisions.md](Review_Decisions.md), values Cb,Cr = 5,3 at layer 0 and 6,4 at layers 2 and 3; special stains still to be re-tested). The text below is the status as of 2026-11-28. **Decision (then): open.** `--chroma-ll-shift` stays off (default 0,0) and no output on D: is regenerated. Before deciding, the owner wants to look at **other base/shift comparisons**, ideally slides with different stains (H&E, strong eosin/hematoxylin, other IHC chromogens) in QuPath and, if possible, side by side with SlideScape. The paired files are ready in `c_decoder_output/chroma_ll_study/<guid>/{base,shift}` (ten slides, 32 GB; `0a7e4abb…` is the one already viewed; `35112618…` and `7438041f…` are the smallest). Measured numbers to keep in mind when judging: layer-0 tissue dE 3.0 -> 0.8, layers >= 2 about 1.1 with (+5, +3); per-layer constants (5,3), (6,3), (6,4) would be better but are not implemented; all ten slides came from one scanner and software version.
