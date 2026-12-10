# Read-only analysis tools for iSyntax files with the v1 data model (UFS_IMAGE_BLOCK_HEADER_TABLE + seektable).
# They never modify the decoder or the input file. Pure Python 3, no third-party packages.
#   python3 -I parse_v1.py <file.isyntax> <blocks.csv>        # block table + seektable -> CSV (follows Philips extract_block_header.py)
#   python3 -I exhaustive.py <file.isyntax> <blocks.csv>      # decode every block, check Quantizer/Deadzone bit patterns
#   python3 -I hulsken_v1.py <file.isyntax> <blocks.csv> <per_group> <seed>   # per-group bitmask union on a sample
# hulsken_v1.py is an independent port of the compressor-v1 decoder (isyntax.c:2551, Philips hulskendecompress.m).
#   python3 -I layout.py <blocks.csv>                         # byte layout, chunk structure, in-chunk order
#   python3 -I compare_v1_v2.py <blocks.csv> <file.fic>        # compare v1 seektable with the v2 cluster table of the matching .fic
#   <venv>/python3 -I stream_stats.py <file.isyntax> <blocks.csv>   # Hulsken stream statistics (needs numpy)
#   <venv>/python3 -I reconstruct_np.py <file.isyntax> <blocks.csv> <outdir> [downsample] [cx cy cw ch]   # full independent reconstruction (needs numpy, ~15 GB RAM)
#   (set SAVE_PLANES=1 to also write the Y/Co/Cg planes as .npy files in <outdir>)
#   <venv>/python3 -B -I reconstruct_strips.py <file.isyntax> <blocks.csv> <outdir> [downsample=32]   # same findings in BOUNDED memory (full-width row bands, windowed top-down IDWT, cached block rows, fork pool of JOBS=12 workers; 2-3.5 GB for 7-13 Gpx files); env BAND_MB=64, VERIFY_PLANES=<dir with Y/Co/Cg.npy> for a bit-exact check; wall time ~2.5 min per Gpx
#   <venv>/python3 -B -I tier1_profile.py <file> <blocks.csv> <dir with tile_stats_F256_L*.csv> [out.csv] [frames/layer]   # single-core OpenJPEG Tier-1+2 timing on real 256-px frames, whole-pyramid core-seconds extrapolation
# --- DICOM-WSI transcoding exploration (see ../../docs/iSyntax_to_DICOM_WSI_Transcoding_Claude.md); all read-only, numpy needed unless noted ---
#   python3 -I halo_1d.py                                      # pure Python: width of the frame-edge halo, seamless vs mirrored 5/3 (1-D, synthetic)
#   <venv>/python3 -I frame_interior_test.py <file> <blocks.csv>   # real file: stored coefficients vs J2K per-frame forward transform (phase + interior-copy test)
#   <venv>/python3 -I strip_halo.py <file> <blocks.csv>        # strip halo recomputation, 3 channels, 5 frames (inputs sliced from a FULL decode)
#   <venv>/python3 -I windowed_idwt_halo.py <file> <blocks.csv>    # same, but strips come from a WINDOWED top-down IDWT; per DICOM layer 0..5; block/chunk footprint
#   python3 -I count_chunks.py <blocks.csv>                    # pure Python: chunks touched per scale-0 tile (conservative dependency closure)
#   python3 -I rct_ycocg_vs_rct.py                             # pure Python: YCoCg-R (fix / floor) vs DICOM YBR_RCT, rounding differences
#   python3 -I ll_probe.py <file> <blocks.csv>                 # pure Python: stitch the 12 top-level LL blocks per colour, rounding probe (inconclusive)
# count_chunks.py and ll_probe.py hard-code the geometry of 1.isyntax (origin 77715/20614, 6 levels, 128 x 96 tiles).
# Running any script that imports hulsken_v1 regenerates the tracked __pycache__/*.pyc; add -B (python3 -B -I ...) to avoid that (-I ignores PYTHONDONTWRITEBYTECODE).
#   <venv>/python3 -B -I dicom_tile_tests.py <file> <blocks.csv> [D=5] [sizes=256,512,1024]   # DICOM tile grids, absolute coordinates, per-tile tests (needs ~14 GB RAM, ~2 min per size set)
#   <venv>/python3 -B -I colour_ebcot_probe.py <file> <blocks.csv>    # wavelet-domain YCoCg->YBR_RCT error on real frames + per-scale sparsity/entropy of Y, Co, Cg, Cb, Cr (EBCOT-relevant)
#   <venv>/python3 -B -I colour_bias_by_levels.py <file> <blocks.csv> # how the wavelet-domain chroma error grows with the number of decomposition levels
#   <venv>/python3 -B -I colour_sparsity_cost.py <file> <blocks.csv>  # sparsity of Cb/Cr: wavelet-domain conversion vs exact pixel-domain conversion
#   <venv>/python3 -B -I colour_dc_fix.py <file> <blocks.csv>         # residual error after a constant correction of the LL band
#   <venv>/python3 -B -I midpoint_probe.py <file> <blocks.csv>        # pixel error if dropped (structurally zero) LSB planes meet a decoder with reconstruction r = 1/2; ring-free code-block shares
#   <venv>/python3 -B -I openjpeg_convention_check.py                      # (needs Pillow+OpenJPEG) does OpenJPEG's forward 5/3 match our NumPy convention? sparse-coefficient size test; mct check
#   <venv>/python3 -B -I openjpeg_ebcot_sizes.py <file> <blocks.csv> [2048]    # real EBCOT sizes of 3 colour routes x frame sizes 256..2048 on real regions, versus iSyntax bytes
#   <venv>/python3 -B -I openjpeg_empty_plane_cost.py <file> <blocks.csv>      # real cost of coding the always-zero low planes (upper bound of the saving from dropping them)
#   <venv>/python3 -B -I omission_size_estimate.py <file> <blocks.csv> [outdir] [sizes]   # per-tile stats + real OpenJPEG size of every tile of every layer (16 processes, about 4 minutes), writes tile_stats_F*_L*.csv
#   python3 -B -I omission_summary.py [dir]                                           # savings of omission strategies A / B(robust T) / strict S from those CSVs
#   <venv>/python3 -B -I omission_review_images.py <file> <blocks.csv> [dir] [F]      # PNGs for the visual review: masks, single-fill previews, diffs x16, full-resolution crops
#   <venv>/python3 -B -I rgb_route_probe.py <file> <blocks.csv> [A] [B] [C]   # DICOM Photometric Interpretation RGB (mct=0): wavelet-domain error (A), sparsity of R/G/B (B), OpenJPEG sizes versus YBR_RCT (C); needs blocks.csv from parse_v1.py
#   <venv>/python3 -B -I compare_sdk_tiff_tiles.py <c_decoder run folder> <iSyntax_test_materials> [PAS]   # C-decoder tile PNGs vs the Philips SDK LZW TIFF levels 2/3/5: which YCoCg->RGB inverse the SDK uses
#   <venv>/python3 -B -I speck_size_analysis.py <file> <blocks.csv> [stats_dir] [T=4] [F=256] [out.csv]   # size (px, um) of the specks inside tiles that the robust-range omission rule would delete
#   <venv>/python3 -B -I make_coeff_test_frames.py <file> <blocks.csv> <outdir>   # RGB + YBR_RCT coefficient (Mallat layout) test frames for the patched-OpenJPEG test, see tools/transcode_tests/
#   python3 -B -I halo_strategy_footprint.py <file> <blocks.csv> [F=256] [D=5] [h=4]   # index-only: blocks/bytes/transform work per frame for STRIP vs THIN (per-frame tasks, LRU cache sweep) vs RECRUIT (whole neighbour tiles); env UNION=1 adds the shared-strip lower bound (small files only)
#   python3 -B -I halo_strategy_costmodel.py <footprint.log> <file bytes> [coded_ratio]   # core-second model from those logs (constants measured with tools/transcode_tests/bench_decode.c, bench_idwt.c)
#   .venv/bin/python3 -B -I dump_frame_coeffs.py <file> <blocks.csv> <outdir> <floor|trunc> <layer> <ty> <tx> ...   # Python reference frames (colour-converted Mallat coefficients) for comparison with `isyntax_strip_transcode --dump`
#   tools/v1_analysis/run_c_tiles.sh <meson-default|meson-ssse3> <file.isyntax> <tile_list.txt> [jobs]   # C decoder tiles into ../c_decoder_output/<ts>_<variant>_<stem>/ (no label/macro); RUN.txt records the build
#   .venv/bin/python3 -B -I stage_error_report.py --scalar-run <run> --floor-run <run> --tiff-dir <PAS_LZW_TIFF_samples> --out <dir>   # error histograms, bias, error entropy, dE76 of both builds vs the Philips SDK LZW TIFFs; see docs/Shannon_Information_Metrics_Claude.md section 7
#   .venv/bin/python3 -B -I dicom_vs_sdk_report.py --variant NAME=<dir with PAS_L<k>.dcm> [--variant ...] --tiff-dir <PAS_LZW_TIFF_samples> --out <dir> [--layers 2,3,5]   # OpenJPEG-decoded DICOM frames vs the Philips SDK LZW TIFFs: error histograms, bias, error entropy, dE76; docs/Shannon_Information_Metrics_Claude.md section 7b
#   .venv/bin/python3 -B -I forward_encode_test.py <file.isyntax> <blocks.csv> <outdir> [window=2048]   # Philips forward 5/3 (valid coefficients only) on windows of decoded YCoCg planes vs the STORED coefficients + Q2 output-set check; see ../../docs/Forward_Encoder_Test_Claude.md
#   .venv/bin/python3 -B -I encode_uncompressed_q2.py <uncompressed.tif> <outdir> [crop=4096] [levels=6] [ntissue=3]   # RGB TIFF -> YCoCg -> Philips forward 5/3 -> Q1/Q2/deadzone-only/quantizer-only -> iSyntax-style decode -> RGB; error entropy, bias, dE76, information discarded per scale; see ../../docs/Uncompressed_Source_Encode_Claude.md
#   .venv/bin/python3 -B -I jpeg_baseline_test.py <uncompressed.tif> <outdir> [crop=4096] [ntissue=3] [qualities=80,90,95]   # baseline JPEG 4:4:4 and 4:2:0 (libjpeg via Pillow) on the same crops: real sizes, RGB error, error entropy, dE76; see ../../docs/JPEG_Baseline_Comparison_Claude.md
#   .venv/bin/python3 -B -I pipeline_added_error.py <uncompressed.tif> <outdir> [crop=4096] [ntissue=3] [layers=0,1,2,3]   # simulates Q2 -> per-frame JPEG 2000 5/3 with wavelet-domain YCoCg->YBR_RCT (variants A-E: truncating/floor, chroma LL shifts) -> viewer inverse; added error vs the SDK decode, total vs original, real OpenJPEG lossless size
#   .venv/bin/python3 -B -I jp2k_baseline_test.py <uncompressed.tif> <outdir> [crop=4096] [ntissue=3] [specs=12,8,d42,d46]   # JPEG 2000 lossless and lossy (rate or PSNR targets) via OpenJPEG on the same crops
#   .venv/bin/python3 -B -I jaggies_metrics.py <uncompressed.tif> <outdir> [crop=4096] [ntissue=3] [blur_sigma_px=0]   # blocking, edge-local error, crude spatial Delta E and 400 % montages for JPEG, JPEG 2000 and Q2
#   .venv/bin/python3 -B -I seam_test.py <uncompressed.tif> <outdir> [crop=4096] [ntissue=3]   # codes every 256x256 tile independently (JPEG, JPEG 2000, Q2 + pipeline) and measures seams at tile boundaries; seam montages
