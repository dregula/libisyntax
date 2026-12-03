# Edge-fix trials for the 17 aborted DpsBulk files (2026-11-28)

Companion to [DpsBulk_Top_Level_Batch_Results_Claude.md](DpsBulk_Top_Level_Batch_Results_Claude.md) section 4. Tags: **[verified]** (measured here), **[hypothesis]**, **[open]**.

## 1. The problem

17 of the 400 top-level files aborted with "tile grid smaller than the coefficient array". In each, the padded image height or width is an exact multiple of the tile size, so the stored coefficient grid ends exactly at the padded edge, and the strip transcoder (which reads a coefficient array 2 entries longer, `need() = ceil(n / 2^(s+1)) + 2`) finds 2 rows or columns per scale that **do not exist in the file**. On the trial file `3ef7d5ea-a6dd-4f93-a3ba-6a04f3e5bfff.isyntax` (padded 43008 x 32768, 7 levels) it is the bottom edge: at every scale 0 to 6 the array has 2 rows more than the stored grid (for example scale 6: 258 rows against 256). Dimensions of all 17: `c_decoder_output/dpsbulk/edge_fix/failed_dims.txt`.

## 2. The proposed fixes (new option `--edge-fix`, default: refuse the file as before)

The missing coefficients (H bands at every scale, and LL at the top scale) are filled as follows:

| `--edge-fix` | Rule for a missing index m at or beyond the stored size G | Reasoning |
|---|---|---|
| `zero` | 0 | What libisyntax does for coefficients of non-existent tiles (black block) and what SlideScape therefore shows. |
| `mirror` | coefficient at 2G-1-m (reflect about the grid edge) | Whole-signal symmetric extension, the J2K convention at an image border. |
| `replicate` | coefficient at G-1 (repeat the last stored value) | Edge clamping. |
| `poison` | constant 1000 | **Control only, not a fix**: shows whether anything in the output depends on the missing coefficients. |

Code: `src/transcode/strip_transcoder.cpp` (`g_edgefix`, `fetch`, `Planner::touch`; the planner also loads the last stored block for mirror/replicate). The default behaviour for all other files is unchanged.

## 3. Results on `3ef7d5ea…` (25 MB, 9 layers) and `acf61b2a-c707-4e0c-ba5d-e54120586858` (215 MB, 11 layers)

- **[verified] `zero`, `mirror` and `replicate` produce byte-identical DICOM files** in every layer, on both slides (`cmp` of all 9 + 11 layer files).
- **Why:** the missing coefficients only influence output rows beyond the end of the image. For `3ef7d5ea…` the three rules differ in the plane of the top stored scale only in rows 512 to 515, which lie in a tile that does not exist in the file; non-existent tiles are overwritten with white (the empty-tile rule) before anything is encoded, so the choice vanishes.
- **[verified] The control `poison` differs only in layer 8** (the derived top layer, one frame): 5,945 of the 21,504 matrix pixels differ, by about 1 level (the changed rows 510 to 511 lie in an existing tile and reach the valid area through the 5-level wavelet-domain colour rounding of the frame). Layers 0 to 7 are identical. So the valid image does not depend on the 2 missing coefficients, apart from this ±1 rounding spill-over that a physically sensible fill (zero, mirror, replicate) does not trigger.
- **[verified] Exactness checks on the fixed run** (zero and mirror, `--verify-every 10`): 25 frames compared against the libisyntax decoder, 0 mismatches; omission audit 2,135 omittable frames, 0 rejected; LP check layer 5 to 6: 0 of 979,587 samples differ.
- dciodvfy: only the known warning (`PHILIPS_DP_1_0`); wsidicom lists 7 of 9 layers as one pyramid (the known origin-spread issue, clamp on hold).

**Recommendation [hypothesis]:** use `zero` (simplest, decoder-consistent) for the remaining 15 files and the other directories; the evidence above is for the bottom edge of two files only. **Update 2026-11-28 evening:** the owner approved `zero`; all 17 failed files were rerun with `--edge-fix zero` and completed (see [DpsBulk_Top_Level_Batch_Results_Claude.md](DpsBulk_Top_Level_Batch_Results_Claude.md) section 7). One of them (`fb83a66c…`) has missing columns (right edge) rather than rows; the three-fill comparison was not repeated for columns.

## 4. Where the files are

`/mnt/d/DpsDICOM/_edge_fix_trials/` (Windows: `D:\DpsDICOM\_edge_fix_trials\`):

```
3ef7d5ea-a6dd-4f93-a3ba-6a04f3e5bfff\
    original\3ef7d5ea-a6dd-4f93-a3ba-6a04f3e5bfff.isyntax     (copy of the 25 MB source, for SlideScape)
    zero\  mirror\  replicate\  poison\      (9 DICOM files each: ..._L0.dcm to ..._L8.dcm)
    SHA256SUMS.txt
acf61b2a-c707-4e0c-ba5d-e54120586858\
    zero\  mirror\  replicate\                (11 DICOM files each; the original stays in DpsBulk)
    SHA256SUMS.txt
```

Logs: `c_decoder_output/dpsbulk/edge_fix/`. The `_edge_fix_trials` folder is not a normal batch output (no `DONE` marker); delete it when the review is finished.

## 5. How to view them against the original

1. **Original in SlideScape** (Windows PowerShell or Run):
   `"C:\Program Files\slidescape\slidescape-0.47\slidescape.exe" "D:\DpsDICOM\_edge_fix_trials\3ef7d5ea-a6dd-4f93-a3ba-6a04f3e5bfff\original\3ef7d5ea-a6dd-4f93-a3ba-6a04f3e5bfff.isyntax"`
2. **A fixed DICOM series in QuPath 0.7.0:** start `C:\Users\regula\AppData\Local\QuPath-0.7.0\QuPath-0.7.0.exe`, then File > Open and choose `D:\DpsDICOM\_edge_fix_trials\3ef7d5ea-a6dd-4f93-a3ba-6a04f3e5bfff\zero\3ef7d5ea-a6dd-4f93-a3ba-6a04f3e5bfff_L0.dcm` (Bio-Formats; whether QuPath assembles the other layers from the folder was not confirmed earlier). Repeat for `mirror` (should look and measure the same) and `poison` if wanted.
3. **OmniHisto:** start the app, then open the **folder** `D:\DpsDICOM\_edge_fix_trials\3ef7d5ea-a6dd-4f93-a3ba-6a04f3e5bfff\zero` from inside the app (it does not open a series from a file argument).
4. **What to look at:** the **bottom edge of the slide** (the edge that had the missing rows), at the deepest layers (zoomed out fully) and at full resolution along the lower border of the scanned area. Expected: the same picture in SlideScape and in `zero`, `mirror` and `replicate`; the non-scanned area below and to the right shows white (empty-tile colour, still an open issue, QuPath's own background may look black). `poison` should look the same too (differences are about 1 level, only in the smallest overview layer).
5. **Byte comparison** (WSL): `cd /mnt/d/DpsDICOM/_edge_fix_trials/3ef7d5ea-a6dd-4f93-a3ba-6a04f3e5bfff && for f in zero/*.dcm; do b=$(basename $f); cmp $f mirror/$b && cmp $f replicate/$b && echo "$b identical"; done`. Windows: `certutil -hashfile <file> SHA256` and compare with `SHA256SUMS.txt`.
