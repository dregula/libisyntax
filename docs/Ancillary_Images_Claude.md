# Ancillary images: LABEL, MACRO, THUMBNAIL, the `.blk` files and the base64 images in the FIC header (2026-12-11)

Tags: **[verified]** (measured here), **[hypothesis]**, **[open]**. Companion to [DPS_Databases_Claude.md](DPS_Databases_Claude.md) (database side, rules of engagement, how findings are recorded) and [Color_Conversion_Claude.md](Color_Conversion_Claude.md) (C6: the embedded ICC profiles). Question asked by the owner: which source should the transcoded DICOM use for its LABEL, OVERVIEW (macro) and THUMBNAIL sub-instances: the `.blk` files or the base64 images in the iSyntax FIC/XML header?

Scope: the 400 top-level `.isyntax` files of `../DpsBulk` and the top level of `../DpsBlk` (nothing below them was read, except one file named by the owner, see section 8). Tools in `tools/dps_files/` (section 10). Per-file results are in the database `DpsFiles` (`scan.FileFact`, evidence `measured`).

## 1. Summary

| Question | Answer |
|---|---|
| What is a `.blk` of role LABEL, MACRO or THUMB? | **Headerless raw 8-bit RGB**, row-major, size = rows x cols x 3. Not BMP. [verified, all 38,010 database rows] |
| What is embedded in the iSyntax header? | LABEL and MACRO as **baseline JFIF JPEG, 4:2:0**, 50 to 56 KB each (400 of 400 files identical in format). **No thumbnail.** [verified] |
| Same size as the blk? | Yes: embedded JPEG and blk have identical dimensions in 400 of 400 (MACRO: 399 compared, one blk is in a subfolder). [verified] |
| Same pixels? | Nearly: the blk is the embedded JPEG decoded by another decoder (mean abs difference <= 0.1, max 3 levels). **Not colour corrected.** [verified; "other decoder" is an inference from the size of the difference] |
| LABEL height = MACRO short side? | Yes, for all 12,670 slides. LABEL and MACRO are two halves of one camera image. [verified] |
| What is the THUMBNAIL? | 256 px on the long side; it shows **only the scanned areas** (the red scan boxes of the macro) on white, not label and macro. [verified by eye on 6 slides; aspect compared on 5, hypothesis for the derivation] |
| Embedded ICC profiles? | MACRO and WSI have one each (separate XML attributes, not in the JPEG), LABEL none; they describe linear camera data and give an unusable image when applied. **Owner decision: do not include them.** |
| Recommendation | LABEL and OVERVIEW: the header JPEG unchanged, no ICC. THUMBNAIL: open (section 9). |

## 2. The `.blk` image files **[verified]**

- Database: `SlideImage` has 4 rows per slide (SLIDE, MACRO, LABEL, THUMB); the three non-SLIDE roles point at `FSM1\Bulk\<guid>.blk`. Sizes and dimensions (`bulk_length_bytes`, `pims_rows`, `pims_columns`) satisfy `bytes = rows x cols x 3` in 12,670 of 12,670 rows for each role. Dimension ranges: MACRO 1475 to 2218 wide, 778 to 916 high; LABEL 270 to 1004 wide, same height range; THUMB at most 256 x 256 (smallest 39 x 24).
- Content: the first bytes are pixel values (`file` reports "data"); the layout was decoded as row-major RGB and matches a PNG of the same image pixel for pixel (BGR order does not match).
- Names are GUIDs unrelated to the slide's `slide_guid` and to the `.isyntax` GUID (see the database note).

## 3. The images in the FIC/XML header **[verified]**

- The XML header runs to the first `0x04` byte. Header size over the 400 files: 1.1 to 78.0 MB (mostly the base64 `UFS_IMAGE_BLOCK_HEADER_TABLE`, about 11.2 MB of 11.5 MB in the one file examined for that), so reading a header can mean tens of MB on Box.
- Each `DataObject ObjectType="DPScannedImage"` block has `PIM_DP_IMAGE_TYPE` (`WSI`, `LABELIMAGE`, `MACROIMAGE`, in this order in all 400 files) and, for the last two, `PIM_DP_IMAGE_DATA` (group 0x301D, element 0x1005): base64 of a JPEG. `tools/macro_survey/raw_macro.py` reads the same attribute.
- JPEG properties (all 800 images): `ffd8ffe0` JFIF, baseline (not progressive), 4:2:0 subsampling, RGB, no ICC marker. Size 50 to 56 KB, against 2 to 4 MB raw for the blk (a factor of about 40 to 70).
- THUMBNAIL: **no** `THUMB` image exists in the header (`header_image_types` = `WSI,LABELIMAGE,MACROIMAGE` for 400 of 400).

## 4. Embedded JPEG versus blk, 400 files **[verified]**

Embedded JPEG decoded with Pillow to RGB versus the raw blk (same dimensions in all cases):

| Role | Files compared | Share of pixels exactly equal (min / mean) | Mean abs difference (worst file) | Max single difference |
|---|---|---|---|---|
| LABEL | 400 | 0.8825 / 0.9659 | 0.103 | 3 |
| MACRO | 399 (1 blk in subfolder `5`, not read) | 0.9291 / 0.9830 | 0.055 | 3 |

Reading: if the blk were the scanner's original pre-compression image, the difference would be JPEG quantisation noise (a mean of 1 to 3 levels); a mean of 0.01 to 0.1 means the blk **is the embedded JPEG decoded** (differences from decoder rounding and chroma upsampling). THUMB blk are not comparable (nothing embedded); the one slide whose MACRO and THUMB blk lie in a subfolder is `903a38c1-...` (not read).

## 5. Geometry and what the THUMBNAIL shows **[verified unless marked]**

- **LABEL height equals MACRO height for all 12,670 slides** (the macro is always landscape, so it is also the macro's short side). LABEL width + MACRO width is between 2200 and 2600 px for all of them: LABEL and MACRO are two parts of one slide-wide camera image, split at the label edge.
- **THUMBNAIL:** long side 256 (397 of the 400 top-level slides at exactly 256, three at 254); over all 12,670 database rows the long side is 252 to 256, 12,290 are landscape and 380 portrait or square. **It is not a reduction of label + macro**: normalised cross-correlation of the thumbnail against the LABEL|MACRO image over 1.0 to 14 camera pixels per thumbnail pixel peaked at only 0.45 to 0.72 (5 files, no convincing alignment). **Its aspect follows the slide's scan extent** from `UFS_IMAGE_DIMENSION_RANGE` of the header (thumbnail aspect versus extent aspect: 1.219 versus 1.211, 0.957 versus 0.958, and 2.51 / 3.01 / 2.75 versus 2.41 / 2.83 / 2.60 in the other three; the larger ratios plausibly from padding in the extent) **[hypothesis for the exact derivation: a downsample of the scanned tissue areas]**.
- **Visual check:** `tools/dps_files/montage.py` draws LABEL | MACRO | THUMBNAIL for random slides (seed 7, six slides): the thumbnail shows exactly the regions inside the red rectangles of the macro, placed as on the slide, on a white background, including tiny boxes around specks. The owner judged this too small and abstract to be a navigation icon (open decision, section 9).
- **Labels can carry identifying text** (handwriting, printed lines, possibly institution names). Keep montages local and do not transcribe them; the generated PNGs are git-ignored.

## 6. Embedded ICC profiles and colour correction **[verified, 5 files; see also Color_Conversion C6]**

- **Where:** separate XML attribute `DICOM_ICCPROFILE` in the `WSI` block (19,964 bytes, description `colortargetLNCR`) and in the `MACROIMAGE` block (19,760 bytes, `colortargetSNCR`); the `LABELIMAGE` block has none. Both are ICC v2.2, class `scnr`, RGB to XYZ. The five files examined carry byte-identical profiles.
- **The blk is not colour corrected:** blk versus the JPEG as decoded: mean abs difference 0.01 (MACRO) and 0.02 to 0.03 (LABEL); blk versus the JPEG converted through its ICC to sRGB: 44 to 47 levels (MACRO).
- **The macro profile is not usable as a display transform.** Parsed: a matrix profile with all three TRC curves gamma **1.0** (linear), extreme primaries (rXYZ = 1.77, 0.58, -0.09; negative cross terms), a `targ`/`DevD`/`CIED` block holding an ArgyllCMS calibration-chart description and patch device/CIE tables. Applied to the stored JPEG (Pillow/littleCMS, to sRGB; the rendering intent changes nothing) it adds about 45 levels to every channel, clips every grey from 160 up to white, and erases the tissue (montage `tools/dps_files/montage_macro_icc.png` rendering). With the curves patched to gamma 2.2 (an experiment, third column of `montage_macro_icc_experiment.png`) the tissue returns but is oversaturated pink. The as-stored JPEG looks correct.
- **Interpretation [hypothesis]:** the profile is a scanner calibration artefact for linear camera data (the owner recalls UFS scanners being calibrated with a colour-patch slide), not a rendering profile for the gamma-encoded JPEG. The owner reports that applying the WSI ICC to WSI tiles in the earlier analysis also gave an unreadable result (not re-checked here).
- **Owner decision (2026-12-11): do not include either ICC profile in the DICOM output.**

## 7. The XML-type `.blk` files (scanner metadata) **[verified unless marked]**

- **What:** 401 of the 1,603 top-level `.blk` in DpsBlk are not images but XML (`<?xml ...` then a `PersistentDataObject` DOCTYPE, CRLF, about 80 to 86 KB): Philips PIMS persistent-object metadata with `DICOM_*` and `PIIM_DP_*` attributes (acquisition datetime, manufacturer, device serial, software versions, calibration date, rack and slot numbers, operator and calibration status, pixel spacing, lossy-compression fields, pixel-data representation sequence, audit-trail parameters) and the scanner's temporary file names (`X:\TempBulkData\<timestamp>.isyntax`, `X:\Bulkdata\PatientsRepository\TempBulk\<guid>.jpg` for label and macro).
- **Pairing with the `.isyntax` files: by content, not by name.** The GUID file names do not match any iSyntax name, the scanner temp name is not in any iSyntax header, and none of the 401 GUIDs occurs in DpsMaster or DPSCentral (113 columns searched, [DPS_Databases_Claude.md](DPS_Databases_Claude.md) section 5). Matching on (acquisition datetime, device serial, scanner rack, scanner slot): **each of the 400 top-level `.isyntax` matches exactly one XML file (400 of 400), and all 400 pairs agree with DpsMaster's `SlideScan` values.** The 401st XML has the acquisition time and rack/slot of the database slide `febac29d-...` (the slide whose iSyntax is not at the top level of `Bulk`). Recorded in `DpsFiles` as `companion_xml_blk` (scan 1) and `companion_isyntax` (scan 2).
- **Purpose [hypothesis, the owner's guess, not tested]:** an intermediate written by the scanner before the data are handed to the DICOM C-STORE stage of the PACS ingest pipeline, and left on disk. The evidence only shows that it is the per-slide scanner acquisition metadata and that it is not referenced by the databases.

## 8. Stray files **[verified; origins from the owner]** (recorded in `DpsFiles.scan.IgnoredFile`)

- `DpsBlk/000e89cb-...eafb7C.blk` (3,950,856 bytes): byte-identical to the real MACRO blk `000e89cb-...eafb7.blk` with an extra `C` in the name; `...C.png` (1,031,329 bytes): a 1638 x 804 PNG pixel-identical to that blk as row-major RGB. The owner thinks these are theirs from years ago; safe to ignore.
- `DpsBulk/fff48199-...tis` (12,583,712 bytes = 12 MiB + 800, modified 2017-04-06): the owner says `.tis` files appear while a slide is open in the client web viewer and normally disappear later, and suspected a FIC-like header possibly with the seektable. **The content does not support that for this file:** no XML, no `DICOM_` text, no JPEG markers; binary, about 2.4 MB of its 12.58 MB non-zero with no zero run of 4 KiB or longer; it starts with little-endian integer fields (the first 64-bit words include 124928, 45056, 128, 128, 3, perhaps geometry and block size; **not decoded**). Its GUID is that of `FSM1\Bulk\5\fff48199-...isyntax` (782,239,036 bytes; XML header 11,469,862 bytes, of which 11,216,591 are the base64 block-header table; the owner allowed reading this one file). Five 64-byte windows of the `.tis` (offsets 0, 64, 4096, 8192, 1 MiB) are **not** found in the first 24 MB of that `.isyntax` nor in its decoded base64 payloads, so it is not a plain copy of the header or seektable.

## 9. Recommendation and open decisions

**For the transcoded DICOM (recommended, owner to confirm):**

| Sub-instance | Source | Why |
|---|---|---|
| LABEL | the base64 JPEG from the header, **passed through unchanged** (JPEG Baseline, no ICC) | the blk holds the same pixels (decoded) and is 40 to 70 times larger; re-encoding would add a generation loss; the header needs no second file tree |
| OVERVIEW (macro) | same, from the `MACROIMAGE` block, **no ICC attached** | as above; the ICC is not a valid display transform (section 6; a viewer would show a washed-out image) |
| THUMBNAIL | **open** | not in the header; the Philips blk is the only Philips-made one (needs the DpsBlk tree and the DpsMaster mapping); a thumbnail generated from the lowest level of the transcoded WSI needs no extra file. The owner finds the Philips thumbnail (scanned areas only) too abstract to navigate by and would combine LABEL and MACRO and resize to 256 (about 256 x 85); **to be discussed with the team** |

Standing owner rules that still apply: label and macro images are skipped by the pipeline until the owner says otherwise (CLAUDE.md, Strip_Window_Cpp_Implementation); label images may show identifying text, which is a de-identification question.

**Open:** ICC checked on 5 files only (not all 400); thumbnail derivation not pixel-tested against the WSI; the 903a38c1 slide's MACRO/THUMB blk (subfolder) not compared; the numbered subfolders of `DpsBlk` not scanned (those of `DpsBulk` were walked for names and sizes only, 2026-12-12).

## 10. Tools (all read-only on Box, new files under `tools/dps_files/`; see its README.txt)

`ancillary_images.py` (embedded JPEG versus blk, writes a TSV and a `FileFact` SQL file), `run_ancillary_batches.sh` (batches of ten with an anomaly stop and a load into `DpsFiles`), `ancillary_followup.py` (ICC, colour test, thumbnail correlation), `match_blk_xml_to_isyntax.py` (XML-type blk to iSyntax), `montage.py` and `montage_icc.py` (the montages), `make_load_sql.py` (a top-level scan as SQL). Inputs they expect: a TSV exported from `DpsFiles`/`DpsMaster` mapping each iSyntax to its three blk names and dimensions (columns `isyntax, role, blk_rel_path, rows, cols, bytes`; the query joins `scan.FileObservation` of scan 1 with `master.SlideImage` on `slide_guid`). Random draws use a fixed seed (20261211 for the 5-file check, 7 for the montages) so they can be repeated.
