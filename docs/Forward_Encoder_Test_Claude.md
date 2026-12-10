# Forward-encoder self-test on `1.isyntax` and `10.isyntax`

Tool: [tools/v1_analysis/forward_encode_test.py](../tools/v1_analysis/forward_encode_test.py) (new file, read-only on the input, decoder untouched). Companion to [Philips_Compression_Code_Samples_Claude.md](Philips_Compression_Code_Samples_Claude.md) (sections 3 and 5) and [Shannon_Information_Metrics_Claude.md](Shannon_Information_Metrics_Claude.md) (stage 1). Run 2026-12-09.

**Evidence labels:** **verified** = measured here on the real files; **from code** = read in the Philips `.m` files as summarised in the companion document; **hypothesis** = my explanation, not tested.

## What was tested

The Philips forward transform was re-implemented in NumPy exactly as the MATLAB samples describe it (**from code**): reversible 5/3 lifting, vertical first and then horizontal at every level, **no extension at any edge** (a coefficient exists only where its whole filter support lies inside the zero-padded image), H on odd and L on even positions of each level's input sequence, first valid H at padded position 1. No quantization is applied by the tool; it only compares.

Procedure, per colour (Y, Co, Cg, signed, before any colour conversion):

1. Decode a window of the level-0 pixel plane from the stored coefficients (the windowed IDWT of `windowed_idwt_halo.py`, exact against the full decode).
2. Run the forward transform on that window, all levels (6 for `1.isyntax`, 8 for `10.isyntax`).
3. Compare every valid coefficient of every level, bands HL, LH, HH and the top LL, with the coefficient **stored in the file**.
4. Check every stored value against the output set of Philips' quantizer (Q2 set, `Quality=2` in both headers).

Four 2048 x 2048 windows per file: the most textured tissue window (largest LL standard deviation), the flattest glass window, and the top-left and bottom-right corners of the padded image (these contain the real image boundary). About 12.5 million coefficients are compared per window and colour set.

Build: no decoder build is involved; the stored coefficients come from the independent Python Hulsken decoder (`hulsken_v1.py`), which is already checked against the C decoder.

## Results (verified)

| File | Window | Coefficients | Mismatches | Mismatches inside the real image |
|---|---|---|---|---|
| `1.isyntax` (6 levels) | tissue | 12,516,378 | 0 | 0 |
| | glass | 12,516,378 | 0 | 0 |
| | corner top-left | 12,516,378 | 116 | 0 |
| | corner bottom-right | 12,516,378 | 0 | 0 |
| `10.isyntax` (8 levels, 7.4 Gpx padded) | tissue | 12,515,898 | 0 | 0 |
| | glass | 12,515,898 | 0 | 0 |
| | corner top-left | 12,515,898 | 20 | 0 |
| | corner bottom-right | 12,515,898 | 0 | 0 |

1. **The forward transform reproduces the stored coefficients bit for bit** (max difference 0) in the tissue, glass and bottom-right windows, for all three colours and all levels, on both files. This confirms, on real data, the geometry (first valid H at 1, L at 2 and the per-level formulas), the integer rounding, the vertical-before-horizontal order, and the band naming (HL = horizontal high-pass of the vertical low-pass).
2. **The only mismatches are in the top-left corner, in luma, at the coarsest level, at the outermost valid positions, and all of them lie in the padding zone outside the real image** (the tool classifies each mismatching coefficient by its padded position; 0 inside the image). **Hypothesis:** the decoder's boundary handling at the array start (the zero row and column of the one-sample shift, plus end duplication in the lifting) makes the decoded plane differ from the encoder's there; those coefficients do not matter for the picture.
3. **Every stored value is in the output set of the Q2 quantizer** (0 violations in all windows): a multiple of `2^Q`, and zero or at least `((dz+1)>>Q)<<Q`.

### Corrections to my earlier assumption

The quantizer is **not idempotent**. In Y at scale 0 (Q = 1, deadzone 2) an input of 3 becomes 2 after truncation, and a second pass would then zero it because `abs(2) <= 2`. My first version of the test applied the quantizer again and reported thousands of "changes"; that was a wrong premise, not a data problem. The tool now tests the output set instead.

### How the stored values look (tissue and glass windows, H bands)

| Colour, scale | Quantizer (Q, dz) | Non-zero, `1.isyntax` / `10.isyntax` | Of the non-zero, at the smallest possible value |
|---|---|---|---|
| Y, 0 | (1, 2) | 1.45 % / 1.92 % | 18 % / 20 % |
| Co, 0 | (4, 16) | 0.00 % / 0.01 % | 95 % / 92 % |
| Co, 1 | (2, 8) | 1.08 % / 3.19 % | 39 % / 29 % |
| Cg, 0 | (4, 16) | 0.00 % / 0.00 % | 92 % / 100 % |
| Cg, 1 | (2, 8) | 0.43 % / 0.46 % | 39 % / 43 % |
| Y, 1 and Y, 2 | (0, 0) | 52 to 64 % | not applicable |
| Co/Cg, 2 | (0, 0) | 70 to 76 % | not applicable |

At the quantized scales the few surviving coefficients pile up at the smallest value the quantizer can output (for example 16 in chroma scale 0), a direct fingerprint of "deadzone then truncate" (compare Quantizer_Deadzone_Claude.md).

## Re-encoding the decoded image: a limitation (verified)

With the padding **forced to zero** (what an encoder would see when re-encoding the decoded real image) the corner windows show thousands of mismatches, many inside the real image (for example `1.isyntax` top-left 8,393 of 12.5 M, up to 285 levels off; `10.isyntax` top-left 5,911). They sit within about one padding width of the image edge. The reason (**hypothesis**): the decoder's reconstructed padding region is not zero (hundreds of thousands of non-zero pixels in the 2048 window), because the file stores only the valid coefficients, so zero padding plus the decoded real pixels is not the encoder's input. Consequence: **this self-test shows that the forward port is correct, but decoded Philips pixels cannot be re-encoded losslessly at the image border.** In the interior, away from the edge by more than the padding width, re-encoding is exact.

## What this does not show

- Nothing here measures the **loss** of the original encode: the test starts from already-quantized data, so by construction it finds no new quantization error. The measurement needs an unquantized source (the uncompressed H&E TIFFs in `../uncompressed_HE_samples/`); that step needs the scanner's forward colour transform (Philips `rgb2ycocg.m` uses `fix`; whether the scanner used it is **inferred**, not observable) and the zero padding of the whole image.
- Windows are 2048 x 2048 samples of two files, not a full-image check. Tissue, glass and both corners agree, but I have not decoded every coefficient.

## Rerun

```bash
.venv/bin/python3 -B -I tools/v1_analysis/forward_encode_test.py <file.isyntax> <blocks.csv> <outdir> [window=2048]
```

`blocks.csv` for `1.isyntax` is `../c_decoder_output/reference_numpy/blocks.csv`; for the others use `python3 -I tools/v1_analysis/parse_v1.py <file> <blocks.csv>`. Results of this run: `../c_decoder_output/forward_encode_20261209/{f1,f10}/` (`report.txt`, `bands.csv`).
