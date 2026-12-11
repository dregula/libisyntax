# TILED_FULL versus TILED_SPARSE: why we write full-tiled DICOM and what it costs (2026-12-10)

Written for: anyone (Radiology-IT, VNA administrators, collaborators) who asks "why not sparse tiling?" or "what does full tiling cost in storage?". Tags: **[verified in code]**, **[measured]** (from transcoder logs), **[assumption]**, **[from spec]**, **[literature]**.

## Bottom line

**Full tiling (TILED_FULL) has an insignificant effect on VNA storage size.** Over 7 measured runs, the constant-colour frames that fill omitted glass and non-scanned tiles are **about 1.8 % of the coded bytes (2.0 % with DICOM per-frame overhead)**; typical slides 0.4 to 4 %. The one outlier (a near-empty slide, 96 % constant frames) costs about 16 %, which is only about 35 MB. A sparse file would also add per-frame position metadata for every frame that is present, which offsets part of that saving (**[assumption]**, not measured). In return, full tiling is the most widely supported layout.

## What the pipeline does now

- Every DICOM layer is written as `TILED_FULL` (with the two Dimension Index pointers). **[verified in code]** `strip_transcoder.cpp`, `dicom_layer_writer.cpp`; see [Strip_Window_Cpp_Implementation_Claude.md](Strip_Window_Cpp_Implementation_Claude.md) sections 2 and 4.
- **Omitted glass frames** (layers 0 and 1; strict RGB range <= S = 16) are written as **real constant-colour frames**, not left absent. **Frames over non-scanned (non-existent) iSyntax tiles** are written as constant white frames. **[verified in code]** (`const_codestream`; `st.white`, `st.omitted`).
- A constant frame is a JPEG 2000 codestream with a constant LL band and all detail bands zero. White measured 166 bytes ([Strip_Window_Cpp_Implementation_Claude.md](Strip_Window_Cpp_Implementation_Claude.md)); we use 170 bytes for coloured ones **[assumption]**. The size does not depend on the colour, so the choice of fill colour (including a future LL-derived fill colour) costs nothing in storage.
- The coded-bytes totals reported by the transcoder already include these frames, so the sizes quoted elsewhere are for full-tiled files.

## Measured cost of full tiling

Cost = (constant frames x per-frame bytes) / coded size. Constant frames = omitted + non-existent-tile frames, from the transcoder SUMMARY lines. Script: [tools/transcode_tests/full_vs_sparse_cost.py](../tools/transcode_tests/full_vs_sparse_cost.py) (assumptions C = 170 bytes, DICOM overhead 24 bytes per frame: 8-byte fragment item header plus 16 bytes in the Extended Offset Table). **[measured]** counts; per-frame sizes **[assumption]**.

| Slide | Frames (6+ layers) | Constant frames | Coded size | Cost: codestreams | Cost: with DICOM overhead |
|---|---|---|---|---|---|
| `247acee2` | 224,559 | 56 % | 3,005 MB | 0.71 % | 0.81 % |
| `6c9531b2` | 130,893 | 51 % | 1,758 MB | 0.64 % | 0.73 % |
| `3a5159cf` | 229,009 | 73 % | 1,162 MB | 2.43 % | 2.77 % |
| `5824cc85` | 164,109 | 81 % | 608 MB | 3.71 % | 4.23 % |
| `5.isyntax` | 167,147 | 79 % | 947 MB | 2.37 % | 2.70 % |
| `1.isyntax` | 11,227 | 34 % | 175 MB | 0.37 % | 0.42 % |
| `35112618` (near-empty slide) | 213,215 | 96 % | 228 MB | 15.2 % | 17.3 % |
| **All 7** | | | 7,883 MB | **1.79 %** | **2.04 %** |

Why a high share of frames is a small share of bytes: tissue frames cost tens of kilobytes each, constant frames about 0.2 kB.

## What sparse tiling would save, and what it would cost

- **Saves:** the constant-frame bytes above, because TILED_SPARSE lists frame positions explicitly and absent frames are simply not stored. **[from spec]** DICOM PS3.3 C.8.12.4; Supplement 145 introduced sparse tiling and the Recommended Absent Pixel CIELab Value (0048,0015) for the colour a viewer should show for missing frames.
- **Costs:** per-frame position metadata (Plane Position (Slide) in the Per-Frame Functional Groups) for every frame that is present, **[assumption]** roughly 100 bytes or more per frame, not measured. On typical slides this offsets a large part of the saving.
- **Viewer and server risk:** **[literature]** an older paper reports Orthanc's WSI viewer could not display TILED_SPARSE files ([dicom_wsi paper](https://www.sciencedirect.com/science/article/pii/S2153353922001432)); some scanners declare TILED_SPARSE even for complete grids and do not guarantee raster frame order, so readers must parse the position map ([opentile-go notes](https://github.com/WSILabs/opentile-go/blob/main/docs/formats/dicom.md)); NiiVue reads (0048,0015) ([PR #733](https://github.com/niivue/mono/pull/733)). **Not found:** whether wsidicom or highdicom honour (0048,0015). Full tiling avoids all of these questions (frame index is computable from row and column).
- Servers can also index and cache TILED_FULL more simply (**[literature]**, [IntuitionLabs overview](https://intuitionlabs.ai/articles/dicom-whole-slide-imaging-integration-architecture), summary only).

## Caveats

- Seven runs, five of them the chroma-study slides; not the whole DpsBulk collection. The cost depends on the fraction of the slide that is glass and on the slide's size.
- C = 170 bytes (coloured constants), the 24-byte DICOM overhead, and the sparse per-frame metadata figure are assumptions. Counting the constant frames in a few real DICOM files, and writing one sparse file, would replace them with measurements.
- Not decided here: the Recommended Absent Pixel value is irrelevant for TILED_FULL; it only matters if the pipeline ever moves to sparse tiling.
- Related: omission rule and its measurements in [Perf_Profile_Claude.md](Perf_Profile_Claude.md); prior art on omitting tiles in [Compression_and_ML_Literature_Claude.md](Compression_and_ML_Literature_Claude.md) section 6; decisions in [Review_Decisions.md](Review_Decisions.md).
