Moved out of [CLAUDE.md](../CLAUDE.md). Function names are used instead of line numbers; any `isyntax.c:NNNN` citation refers to commit `92471db`.

# Key finding: the library never uses Quantizer/Deadzone

- the header parser in `isyntax_open` (the `case 0x1019`..`0x101C` branches) handles `DP_WAVELET_QUANTIZER_SETTINGS_PER_COLOR` (0x1019), `..._PER_LEVEL` (0x101A), `DP_WAVELET_QUANTIZER` (0x101B) and `DP_WAVELET_DEADZONE` (0x101C) as **empty `{} break;` stubs**. The values are not stored anywhere.
- The decode path has **no dequantization step**. Coefficients go: bitplanes → `i16` → signed-magnitude to two's-complement → IDWT, with no scale factor or deadzone reconstruction offset.
- **Resolved by Philips' own encoder** (`CompressionCodeSamples/quantanddeadzone.m`, see [Philips_Compression_Code_Samples_Claude.md](Philips_Compression_Code_Samples_Claude.md) section 3): the encoder zeroes coefficients with `abs(c) <= deadzone`, then truncates the rest toward zero to a multiple of `2^Quantizer`. Nothing is divided, so the decoder needs no dequantization. Effect on the bitplanes: the lowest `Quantizer` magnitude planes are always empty and never stored, and small values never occur. LL is never quantized, and neither are levels beyond the table.
- The spec's "greater or equal" deadzone wording is **wrong** (the code uses `<=`).
- `Quality=2` in the derivation string is Philips' "Q2" parameter set, and the sample FIC values are exactly that set. Column 1 of the Philips matrices is Y, column 2 is Co and Cg. Header level 0 is the first (finest) DWT level, i.e. scale 0 in this code.
- **Verified on real data** ([Example_iSyntax_File_Claude.md](Example_iSyntax_File_Claude.md)): in `iSyntax_DICOM_Conversion_2026/example_isyntax_files/1.isyntax` (88.9 MB, interface 5.0 = the v1 export of the same scan as `1.fic`), all 33,867 codeblocks decode, and **none** has a forced-clear mask bit set (v1 numbering: Y level 0 bit 1 clear; chroma level 0 bits 1-4; chroma level 1 bits 1-2). The smallest nonzero coefficient equals the deadzone (2, 16, 8).

## What the sample headers contain (all 6 files are identical here)

`DERIVATION_DESCRIPTION = "PHILIPS UFS V1.8.6614 | Quality=2 | DWT=1 | Compressor=16"`, `LOSSY_IMAGE_COMPRESSION_RATIO=15`, method `PHILIPS_DP_1_0`. Block compression method is 16, which means Hulsken **compressor v1**.

Nesting (inside the WSI `DPScannedImage`, after `DP_COLOR_MANAGEMENT`; there is no `DPImagePostProcessing` wrapper in these samples): `DP_WAVELET_QUANTIZER_SETTINGS_PER_COLOR[]` → `DP_WAVELET_QUANTIZER_SETTINGS_PER_LEVEL[]` → `{QUANTIZER, DEADZONE}`. Observed (Quantizer, Deadzone) pairs:

```
group A: (1,2) (0,0)
group B: (4,16) (2,8) (0,0)
```

Resolved by the spec (Tables 11-12): group A is **Y**, group B is **Co and Cg**; entries are per level, level 0 first; quantizer means "rounded to 2^Q" and deadzone means small coefficients are zeroed. Details, and block-size evidence that supports this, are in [Example_FIC_Files_Claude.md](Example_FIC_Files_Claude.md) section 6.

Still open:
- Group B (chroma) has 3 header entries but Philips' Q2 matrices have only 2 rows. The third `(0,0)` entry changes nothing in the data; why it is listed is unknown.
- `grep -a -A1 'Element="0x101[bc]"' *.fic` extracts the values.
