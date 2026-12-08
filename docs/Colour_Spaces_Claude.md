# Colour spaces and colour handling in the iSyntax pipeline

Collects what the notes say about colour: the YCoCg(-R) transforms in Philips' MATLAB samples, how they differ, and where colour matching to the Philips viewer is (not) done. Split out of the former `Viewing_Code_Samples_Claude.md`; CLAHE and sharpening are in [CLAHE_Sharpening_Claude.md](CLAHE_Sharpening_Claude.md).

Companions: [Wavelet_IDWT_Claude.md](Wavelet_IDWT_Claude.md) (libisyntax YCoCg→RGB, scalar vs SIMD), [Philips_Compression_Code_Samples_Claude.md](Philips_Compression_Code_Samples_Claude.md) §6, [CLAUDE.md](../CLAUDE.md).

**Evidence labels:** **[M]** = read in Philips' `.m` files; **[doc]** = Philips PDFs; **[code]** = this repo's C; **[derived]** = computed by hand or short Python; **[inferred]** = untested deduction.

## 1. Three YCoCg implementations

| Where | Rounding | Note |
|---|---|---|
| libisyntax C, scalar path (Meson default) | truncating `/2` | **[code]** |
| libisyntax C, SSSE3 path (CMake `-march=native`) | floor `>>1` | **[code]**; about 64% of pixels of the real file differ by 0-2 levels between the two |
| Philips viewing `.m` (`rgb2ycocg.m`, `ycocg2rgb.m`) | `bitshift(x,-1)` on `int16` | **[M]** comment cites Malvar and Sullivan 2003 |
| Philips compression `.m` | `fix()` | **[M]** see Philips_Compression_Code_Samples_Claude.md §6 |

- The viewing `ycocg2rgb` asserts that its input is `int16` with three channels **[M]**.
- How `bitshift` treats negative `int16` in Octave or MATLAB is **unverified** (neither is installed). It decides whether the viewing transform rounds like the floor or the truncating C path.

## 2. Effect of changing luma only (CLAHE)

CLAHE modifies Y only and leaves Co and Cg unchanged. The YCoCg-R inverse is `tmp = Y − (Cg>>1); G = Cg + tmp; B = tmp − (Co>>1); R = B + Co`, so a new luma `Y'` adds **the same amount `Y' − Y`** to R, G and B **[derived]**, before saturation. The result is a luminance shift with chroma preserved ("hue and saturation unchanged", **[doc]**). The cast back to `uint8` saturates (clamps to 0..255), which is where out-of-range values are clipped **[M]**.

## 3. Colour matching to the Philips viewer

- libisyntax returns decoded YCoCg→RGB pixels with **no ICC transform and no display processing [code]**. See the stored-profile finding in the project memory (old DICOMs carry a generic sRGB profile, not the FIC scanner profile).
- The ICC profile is base64 in the XML header; the truncated sample FICs have it removed, so it can only be read from a complete file such as `1.isyntax`.
- Pixel-level agreement with the Philips viewer would need, beyond colour space handling, the CLAHE and sharpening stage (see CLAHE_Sharpening_Claude.md). Owner decision: **never add CLAHE or sharpening to the transcoding pipeline** ([Review_Decisions.md](Review_Decisions.md)).

## 4. Open questions

1. Exact semantics of `bitshift(·, −1)` on negative `int16` in Octave and MATLAB.
2. Which rounding the Philips viewer actually uses end to end (floor vs truncation), and whether it matches the SIMD or scalar C path.
3. Whether the FIC scanner ICC profile should be carried into DICOM output instead of generic sRGB (not decided in these notes).
