# Review decisions

Decision log for the iSyntax to DICOM transcoding work. Entries are the owner's decisions and visual findings, recorded as stated. Companion to [CLAUDE.md](../CLAUDE.md). Review material lives in `$SOURCEROOT/iSyntax_DICOM_Conversion_2026/`.

## 2026-12-03: A/B testing in SlideScape for registration and colour correction

**Decision.** Registration and colour-correction tests use the **Levels** widget of SlideScape v0.5. It loads two images, registers the tissue, and lets the reviewer toggle between them (A/B). SlideScape v0.5 can import DICOM, so the native `.isyntax` and the converted DICOM can be compared in the same viewer.

**Why.** The toggle makes small colour differences visible that side-by-side viewing and numeric statistics do not show.

**Findings (reviewer's visual comparison, level 0, `color_conversion_correction_review/`).**
- The v1 and v2 conversions of `1.isyntax` **align exactly** with each other at level 0.
- Native iSyntax against DICOM (wavelet-domain colour transcoding): the differences are minimal and visible only when toggling. The native image has slightly more saturated hematoxylin (blue) and slightly more saturated eosin (red).
- The **v2 correction is closest to the native iSyntax.**
- Not yet measured numerically; these are visual findings only.

**CLAHE and sharpening.** The owner expects pathologists to complain more about the missing CLAHE sharpening than about the small colour change. The Philips IMS web viewer offers it as a customisable setting.
- libisyntax applies neither CLAHE nor sharpening, so its output cannot match the Philips viewer pixel for pixel (see Third_Party_Documentation.md section 2.2).
- The header attributes for it (`DP_IMAGE_POST_PROCESSING`, `DP_SHARPNESS_GAIN_RGB24`, `DP_CLAHE_*`, 0x1014 to 0x1018) are not present in any sample FIC, so the per-slide values are unknown. Philips' reference code is reviewed in [CLAHE_Sharpening_Claude.md](CLAHE_Sharpening_Claude.md).
- Sectra: no CLAHE or sharpening is documented in the PACS 28.1 conformance statement or in FDA K193054. The only tonal control listed is gamma. Undocumented is not proof of absence, so test it in the viewer.
- **Decided: no CLAHE or other sharpening anywhere in the transcoding pipeline.** The adjustments are a personal preference and belong to the individual viewer, so the DICOM pixels stay unprocessed.

## 2026-12-03: other decisions from the same review

- **ICC profile.** The transcoder must embed the profiles from the FIC header (WSI profile on WSI levels, macro profile on the macro image only). The earlier DICOMs carry a generic 588-byte "sRGB built-in" profile instead. The six sample FICs have empty `DICOM_ICCPROFILE` elements, so only real `.isyntax` headers can supply the profile.
- **Tile omission (lossy), `single_tile_omission_analysis/`.**
  - Frames outside the scanned envelope stay pure white. Only glass inside the envelope takes the single fill colour.
  - Dust specks and water stains may be omitted.
  - A faint stained cell must not be omitted. The guard keeps a frame that has a compact blob of at least 30 eosin-like pixels (13 frames at that setting).
  - **Cytology slides and tissue smears never omit tiles.**
- **File locations.** Project markdown lives in `libisyntax/docs/` (except CLAUDE.md). Example data is in `iSyntax_DICOM_Conversion_2026/example_isyntax_files/`. The FIC samples are in `example_FIC_files_truncated_of_B64/` (no base64 elements). `../third_party_documentation/` stays outside the repository and is never tracked.

## 2026-12-10: decisions for the standard software v0.1 pipeline (stated by the owner; values taken from the measured studies)

- **Fixed chroma LL shift adopted.** The owner compared the original iSyntax with derived DICOM files in SlideScape (Levels view, switching rapidly between images; QuPath was less useful) and found the shifted output indistinguishable from the Philips Q2 to RGB output. Values (from [Pipeline_Added_Error_Claude.md](Pipeline_Added_Error_Claude.md) and [Chroma_LL_Shift_Study_Claude.md](Chroma_LL_Shift_Study_Claude.md)): **Cb +5, Cr +3 at layer 0** (`--chroma-ll-shift 5,3`) and **Cb +6, Cr +4 at layers 2 and 3** (`6,4`). Layers 1, 4 and 5 were not specified in those studies; **open**. The transcoder option today applies one constant to every layer, so per-layer values need a code change (not done).
- **Open caveat: special stains.** Only the PAS slide is neither H&E nor DAB, so the shift is untested on other stain colours. When the pipeline reaches the thousands of files under the top level of `../DpsBulk`, it must run the earlier special-stain classifier (`tools/macro_survey/classify_v2.py`, macro-image colour families) to flag candidate special stains **for the owner to confirm manually**. As special stains are confirmed, re-test the chroma LL corrections on them. In production the stain should come from metadata and label OCR (stopgap only: the macro colour survey).
- **Tile omission stays rigid.** Strict RGB range <= S = 16 on layers 0 and 1, with the full pixel-domain IDWT as the fallback whenever the coefficient prefilter is ambiguous. The wavelet-domain shortcuts measured in [Perf_Profile_Claude.md](Perf_Profile_Claude.md) gave small gains (an envelope reject rule fails the held-out test), so they are dropped for v0.1.
