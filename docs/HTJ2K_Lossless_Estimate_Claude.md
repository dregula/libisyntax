# HTJ2K lossless: estimated size bloat and speed-up (2026-12-01)

**Status 2026-12-16: SUPERSEDED by measurements, see [Tier1_Tuning_and_HTJ2K_Profiling_Claude.md](Tier1_Tuning_and_HTJ2K_Profiling_Claude.md) (OpenJPH 0.26.0 with a coefficient-input patch, six files: +10 to +12 % size as estimated, but only about 1.5 x less CPU and 1.3 x less wall time end to end, not 3 to 6 x, because Tier-1 is 61 % of production CPU, not 90 to 95 %; the 5 to 10 x Tier-1 speed-up itself was confirmed at 4 to 7 x per frame).** The text below is the original estimate, kept for the record. (Original status: estimate only, nothing measured.) Numbers combine this repo's measurements (cited below) with published HTJ2K behaviour. Context: [Abandoned_Custom_Frontend_Claude.md](Abandoned_Custom_Frontend_Claude.md) found the iSyntax front-end is about 0.5 % of pipeline CPU and Tier-1 (OpenJPEG EBCOT) dominates, so HTJ2K was named as the bigger lever. This file works that out. **OpenJPEG 2.5.4 (our encoder) decodes HT but cannot encode it.**

Transfer syntaxes: `.90` JPEG 2000 lossless (current), `1.2.840.10008.1.2.4.201` HTJ2K lossless (the comparison here), `.202` HTJ2K lossless RPCL, `.203` HTJ2K (lossy-capable).

## File size: about +10 to +20 % (central +15 %)

| | Now (EBCOT, `.90`) | HTJ2K lossless (`.201`), estimate |
|---|---|---|
| Six-layer pyramid, 256 px frames | about 204 MB | about 225 to 245 MB |
| 512 / 1024 px frames | 199 / 196 MB | about 220 to 235 MB |
| Layer 0 alone | 84.0 MB | about 92 to 100 MB |

Baselines are from Iteration 8h in [iSyntax_to_DICOM_WSI_Transcoding_Claude.md](iSyntax_to_DICOM_WSI_Transcoding_Claude.md).

- HT trades the adaptive MQ coder and multi-pass context modelling for a faster VLC plus raw-magnitude scheme. Lossless HT is typically 5 to 20 % larger.
- Our bits sit in the dense scales (Y scales 1-5, chroma scales 2-5; 51 to 69 % non-zero, 2.4 to 4 bits per coefficient), where HT's penalty is largest, so the estimate is upper-middle of the range.
- Quantizer/deadzone-emptied blocks (chroma 96 to 99 % all-zero) cost almost nothing in either codec and dilute the penalty only slightly. Omitted-glass constant frames are unchanged.

## Speed: about 3 to 6x end-to-end (Tier-1 itself 5 to 10x)

- Only Tier-1 changes. Kakadu's HT encoder is roughly 10x faster than its EBCOT; OpenJPH vs OpenJPEG is commonly 5 to 10x on lossless.
- Our input is already wavelet-domain (patched coefficient-input path, no DWT), so Tier-1 is a larger share of our total than in a normal encode.
- Assumed Tier-1 share of CPU: 90 to 95 % (rest: windowed IDWT ring, colour conversion, front-end about 0.5 %, DCMTK, I/O).

| Tier-1 speed-up | Tier-1 share 90 % | Tier-1 share 95 % |
|---|---|---|
| 5x | 3.6x | 4.2x |
| 8x | 4.7x | 5.9x |
| 10x | 5.3x | 6.9x |

- Current cost about 1.5 core-s per MB of output ([DpsBulk_Top_Level_Batch_Results_Claude.md](DpsBulk_Top_Level_Batch_Results_Claude.md)); predicted about 0.25 to 0.5 core-s per MB.
- 1.7M-file plan ([Local_Hardware_Plan_Claude.md](Local_Hardware_Plan_Claude.md)): roughly 5 to 10 days instead of 30 on the same hardware, or the same time on about a fifth of it. Output volume grows about 15 %, loading Isilon staging and the VNA C-STORE; I/O becomes the limiter sooner.

## Costs and risks

- **Encoder:** need OpenJPH (BSD-2, open) with a coefficient-input patch analogous to `patches/openjpeg-2.5.4-coefficient-input.patch`, or Kakadu (commercial). The patch is the main engineering cost.
- **Compatibility:** `.201` is newer; SlideScape, OmniHisto, QuPath, DCMTK and `dciodvfy` may not decode it. An undecodable file is unusable in that viewer. Viewers that do support HT decode faster.
- **Lossless-only syntax:** `.201` is lossless-only; the decision to always set the lossy tag is unchanged from `.90`.

## Next step proposed (not started)

Cheap measurement before committing: take a few tile sets from `$SOURCEROOT/transcoding_review/` (dense tissue, sparse chroma, glass), encode reversibly with `ojph_compress` and with OpenJPEG, and compare bytes and time. This needs no pipeline changes and would replace the ranges above with measured ratios. Then: check decoder support in the target viewers, then decide on the OpenJPH coefficient-input patch.

## Kakadu with wavelet-domain input (2026-12-01; not tested, from memory of the API)

**Status: SUSPENDED until the Kakadu demonstration SDK (linux-64bit) is installed in the owner's WSL environment (requested 2026-12-01).** Nothing below has been run.

**Idea (hypothesis).** Kakadu's `kdu_analysis` runs the forward DWT and feeds each subband's lines to a per-subband `kdu_encoder`, which is the public block coder (Tier-1 + Tier-2). So our stored 5/3 coefficients could be pushed straight into those encoders: open a `kdu_codestream` for encoding, walk tile → component → resolution → `access_subband()`, build a `kdu_encoder` per subband, call `push_line()`. Settings: `Cmodes=HT` (or `HTONLY`), `Creversible=yes`. This would replace the OpenJPEG coefficient-input patch with a supported API, no Kakadu patching.

**To verify with the SDK**
1. **MCT flag:** DICOM `.201` with YBR_RCT needs the MCT flag in the codestream, but our colour conversion is already done in the wavelet domain. Set the parameter (`Cycc` or similar), skip `kdu_multi_analysis`, and check how Kakadu derives the extra chroma bit of range.
2. **Subband ranges:** the reversible exponents and guard bits written to QCD must match the magnitude bit-depth of our coefficients; compare the headers with the OpenJPEG output.
3. **Line buffer width:** our coefficients are `i16`; check the 16-bit reversible path (`KDU_LINE_BUF16`) and possible overflow in the chroma bands.
4. **Frame-border halo:** unchanged (the strip transcoder recomputes the ring; Kakadu only receives the final subband lines).

**Licence:** Kakadu is commercial; about 1.7 M files need a proper licence, and the demo SDK is for evaluation only. OpenJPH remains the open alternative but needs its own coefficient-input patch.

**Planned first test once the SDK is installed:** a small program that takes one 256-px frame's coefficients from the strip transcoder, encodes with `Cmodes=HT`, and decodes with `kdu_expand` and OpenJPH; then record bytes and time against OpenJPEG (this also gives the real ratios the estimate above lacks).
