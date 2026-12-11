# Sensor noise and the Q2 deadzone: glass-only blocks of 1.isyntax and PAS.isyntax (2026-12-10)

Companion to [CLAUDE.md](../CLAUDE.md) and [Quantizer_Deadzone_Claude.md](Quantizer_Deadzone_Claude.md). **Labels:** **[measured]** = from the tool output below; **[inference]** = derived with assumptions; **[hypothesis]**.

**Tools (new files, decoder untouched):** `tools/glass_noise/glass_coeff_stats.c` (public libisyntax API: stored level-0 H coefficients per tile as `|c|` histograms plus mean luma of the decoded tile; built against `build-ssse3`, so the luma uses the SIMD path, irrelevant for the coefficient counts) and `tools/glass_noise/analyze_glass_coeffs.py`. Raw CSVs: `$SOURCEROOT/c_decoder_output/glass_noise/` (`1_stride1.csv`: all 12,288 tiles; `PAS_stride2.csv`: every second tile in x and y, 49,152 rows). Glass = tile with blocks present and no pixel with luma < 210.

## Results (finest scale = level 0 H bands) **[measured]**

| | 1.isyntax | PAS.isyntax |
|---|---|---|
| Tiles / empty (all blocks empty) / glass / tissue | 12,288 / 4,350 / 4,558 / 2,398 | 49,152 / 18,752 / 14,517 / 9,907 |
| Y HH non-zero, glass | 0.45 % | 0.72 % |
| Y HL / LH non-zero, glass | 0.05 % / 0.06 % | 0.05 % / 0.08 % |
| Y HH non-zero, tissue | 1.29 % | 1.64 % |
| Y HL / LH non-zero, tissue | 6.3 % / 6.4 % | 9.6 % / 9.3 % |
| Chroma (Co, Cg) non-zero, glass | 0.00002 % | 0 |
| Chroma non-zero, tissue | 0.010 % | 0.004 % |
| Glass tiles, Y non-zero fraction p50 / p90 / p99 | 0.16 / 0.32 / 0.39 % | 0.27 / 0.39 / 0.47 % |

- All non-zero finest-scale Y values are even (Quantizer 1) and in glass HH are almost only 2 and 4: the noise tail just beyond the deadzone (|c| <= 2 zeroed, the rest truncated to even values).
- Glass HL and LH carry a few larger values (9 to 16 and more): edge-like structure (dust, stitching or illumination steps), not Gaussian noise.
- Slight spatial trend: 1.isyntax right column 0.30 % against 0.18 to 0.19 % elsewhere; PAS bottom row 0.29 to 0.31 % against 0.27 %.

## Inference: noise level **[inference, upper bound]**

If the glass Y HH non-zero fraction were pure Gaussian noise, P(|c| >= 3) = 0.45 % (1.isyntax) or 0.72 % (PAS) gives sigma(HH) about 0.9 stored-coefficient units. The 5/3 HH band has std 1.5 x sigma(Y) and Y = (R + 2G + B)/4 has std 0.61 x sigma(RGB) for independent channels, so per-channel noise at most about 1 level. It is an **upper** bound (dust and edges contribute non-zero values) and the interior of the noise distribution is invisible (the deadzone clips it). Huron MACROscan glass measured in the codec-leak experiment: HH std 1.8 to 2.0, per-channel pixel std 2.0 to 2.4 levels, about twice the Philips bound.

Photon shot noise at white (about 20,000 e- full well assumed, not a Philips figure) is about 2 levels; read noise below 0.1 level and thermal dark current far below 0.01 level for line-scan exposures. Temperature is not the dominant noise.

## Relation to the deadzone **[hypothesis]**

Y finest-scale deadzone 2 is about 2.2 to 2.8 sigma of the upper-bound noise: it removes about 99.3 to 99.5 % of glass coefficients, consistent with a deadzone set at the noise ceiling (cause: photon statistics, not heat). The chroma deadzone (16 at scale 0, 8 at scale 1) is 5 to 8 times the noise and removes all real finest-scale chroma detail (tissue Co HH std about 3 on Huron), so it is a perceptual choice, not a noise one.
