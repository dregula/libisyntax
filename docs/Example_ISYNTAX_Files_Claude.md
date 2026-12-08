# Local example `.isyntax` files (`../example_ISYNTAX_files/`)

Summary of the local WSL test set as of 2026-12-07. The folder name is capitalised on purpose. It is a **copy** of selected slides from `../DpsBulk` (read-only Box collection), chosen with the macro-image stain survey (see "Stain survey of DpsBulk" in [../CLAUDE.md](../CLAUDE.md)). The files are not in this repository (`*.isyntax` is gitignored).

**Provenance of the stain labels.** Research slides carry no stain on the label. The labels below come from the owner's ground-truth labelling and the colour-family classifier in `tools/macro_survey/` (`classify_v2.py`, 95.7% leave-one-out against the owner's labels). Production will use metadata and label OCR instead (**hypothesis** for how; not implemented). The stain is **not** read from the iSyntax header here.

## Contents

| Group | Files | Total size |
|---|---|---|
| H&E | 20 | 33.5 GB |
| DAB immunostain | 20 | 25.0 GB |
| Wright-Giemsa smear (cytology) | 8 | 25.6 GB |
| PAS (deidentified, v1 data model) | 1 (`1.isyntax`) | 0.09 GB |
| **Total** | **49** | about 79 GB on disk |

Plus `MANIFEST.csv` (columns `file,stain,size_bytes,copied_ok`, written by `tools/macro_survey/copy_selection.py`). All 49 rows have `copied_ok = 1` (size check against DpsBulk passed).

Notes:

- **Cytology.** The 8 Wright-Giemsa smears are cytology slides: never apply tile omission to them (hard rule in CLAUDE.md; cytology is a slide type, never inferred from stain).
- **No special stains** other than the W-G smears are in the DpsBulk collection, so the "special stain" group stays empty.
- **`1.isyntax`** is the only file with documented facts (data model v1, 88.9 MB, same scan as `1.fic`): see [Example_iSyntax_File_Claude.md](Example_iSyntax_File_Claude.md). **Nothing else in this folder has been analysed yet**; their data model version and Quantizer/Deadzone values are unknown (**hypothesis:** v2, like the sample FICs, but not checked).
- Files are named by UUID (original DpsBulk names). `1.isyntax` was renamed.
- The Box copies were made on the writable mount; the first read of a file from Box can stall for about 30 s, local reads cannot.

## File list

Sorted by group, then name. Sizes are `size_bytes` from `MANIFEST.csv` in decimal GB.

| # | File | Stain | Size (GB) |
|---|---|---|---|
| 1 | `1ada7212-4ee0-45f1-80e4-c57f997cd648.isyntax` | H&E | 0.39 |
| 2 | `23912d8e-8984-4b5f-9a93-a642ddb04578.isyntax` | H&E | 1.37 |
| 3 | `36df9217-ee0c-47b7-bf5f-be54062cc387.isyntax` | H&E | 2.74 |
| 4 | `60b81d4b-673d-4aaa-99c1-65d3b17eb265.isyntax` | H&E | 2.10 |
| 5 | `64a65013-7118-479f-bbf8-6b9d813b0d75.isyntax` | H&E | 1.23 |
| 6 | `6694a300-cc95-4eb5-80f3-6ace266a0185.isyntax` | H&E | 0.95 |
| 7 | `84590e73-8a44-4e6c-8327-93d7f0941023.isyntax` | H&E | 1.81 |
| 8 | `8c36b425-ba84-451e-8d93-6de3cb653b17.isyntax` | H&E | 3.11 |
| 9 | `a4d8e486-47a7-4c17-adb2-5b19682343ca.isyntax` | H&E | 1.65 |
| 10 | `b24911dc-cbb0-46cc-8e63-c9569d9c2162.isyntax` | H&E | 2.57 |
| 11 | `b3c89e08-6271-4f72-bd37-fd32f522cb62.isyntax` | H&E | 2.34 |
| 12 | `c1a793de-2aab-4598-ac8d-845a76206ef6.isyntax` | H&E | 0.12 |
| 13 | `d046a18c-a399-47f5-86c9-955a453bdc04.isyntax` | H&E | 2.43 |
| 14 | `d3bbf1dd-e0a1-4f41-8396-133ae5d59bf0.isyntax` | H&E | 0.52 |
| 15 | `dade07b6-99cd-4c5c-a5aa-298642e3bebe.isyntax` | H&E | 2.20 |
| 16 | `e1b1041b-1f37-406f-af43-640b9f19fbd6.isyntax` | H&E | 0.25 |
| 17 | `e798e291-2ac9-4c18-9081-52dcb63f18b9.isyntax` | H&E | 1.47 |
| 18 | `e8c039ce-63ea-4db9-9252-bca996e72c81.isyntax` | H&E | 1.95 |
| 19 | `ec0610e3-1b3e-4259-82e8-da6267d4c64d.isyntax` | H&E | 3.55 |
| 20 | `f222930c-383b-446e-a279-9e50d3cc0fcc.isyntax` | H&E | 0.74 |
| 21 | `0a7e4abb-a9c6-4fde-ab67-f606435facc0.isyntax` | DAB immunostain | 1.89 |
| 22 | `1e54c5e4-3cc4-42d4-a507-9db39011b7e5.isyntax` | DAB immunostain | 0.33 |
| 23 | `32fb3983-8cc9-4008-be96-2172d8740c2e.isyntax` | DAB immunostain | 2.27 |
| 24 | `3ef7d5ea-a6dd-4f93-a3ba-6a04f3e5bfff.isyntax` | DAB immunostain | 0.03 |
| 25 | `4dd011e4-f7e3-48fd-8f87-58ca36347bbc.isyntax` | DAB immunostain | 2.16 |
| 26 | `53966165-0503-4aaf-9903-bb1b59d1dd8f.isyntax` | DAB immunostain | 0.48 |
| 27 | `68b89728-0c29-44f0-b434-985f0e609fec.isyntax` | DAB immunostain | 0.72 |
| 28 | `74a64da2-e722-4f6b-be5d-05dcc1736a15.isyntax` | DAB immunostain | 1.73 |
| 29 | `85cdb6df-e2e7-44d9-bc32-1f3eecff80cd.isyntax` | DAB immunostain | 0.61 |
| 30 | `862d339d-bf43-403b-b7cc-c1e856787912.isyntax` | DAB immunostain | 1.32 |
| 31 | `93eb78f3-6de5-45b7-86fa-a8010b0b992e.isyntax` | DAB immunostain | 0.42 |
| 32 | `a0baa3a8-efd1-4cde-8886-2ad34a0276f1.isyntax` | DAB immunostain | 3.47 |
| 33 | `a51355ae-1e54-4ce8-aae0-894ac66fb8fc.isyntax` | DAB immunostain | 0.26 |
| 34 | `a80e581b-d0ec-4284-85d9-45fb0f2deeb1.isyntax` | DAB immunostain | 1.52 |
| 35 | `bb569901-9e60-4030-9b1d-19cbd7ec8cfd.isyntax` | DAB immunostain | 0.16 |
| 36 | `bd88b240-6e18-4249-ac6a-f7b51befb54b.isyntax` | DAB immunostain | 0.88 |
| 37 | `c1f4d528-753d-4485-8c68-1e37eb2302a9.isyntax` | DAB immunostain | 0.52 |
| 38 | `e9624b1c-12d9-4f48-9f0b-79d513fe4b70.isyntax` | DAB immunostain | 2.38 |
| 39 | `ef9d1c81-26ed-47b8-a0f0-9b8ab5afef7a.isyntax` | DAB immunostain | 1.19 |
| 40 | `fb83a66c-6fa3-4eb3-a7df-6c1d0b2e6d62.isyntax` | DAB immunostain | 2.70 |
| 41 | `2fa1bc32-d927-41c2-9fff-e23f3650c14b.isyntax` | Wright-Giemsa smear (cytology) | 4.56 |
| 42 | `52819961-b5a3-449c-9280-9d3d4dae7604.isyntax` | Wright-Giemsa smear (cytology) | 2.16 |
| 43 | `80b7c069-6092-42d9-80f5-76c6af48c82a.isyntax` | Wright-Giemsa smear (cytology) | 4.19 |
| 44 | `8520bf5f-e8e3-4e9f-808e-62689787ea9c.isyntax` | Wright-Giemsa smear (cytology) | 2.56 |
| 45 | `8f15493f-1f89-46e2-8605-811446ca0f37.isyntax` | Wright-Giemsa smear (cytology) | 4.28 |
| 46 | `b7a9f110-c2a6-4bf2-bb88-bf9bbd1f2157.isyntax` | Wright-Giemsa smear (cytology) | 2.03 |
| 47 | `dbe6b1c5-c614-4f78-a1c4-caad7810502c.isyntax` | Wright-Giemsa smear (cytology) | 2.11 |
| 48 | `eeb5a66c-ade5-4490-8272-e981c9adfcce.isyntax` | Wright-Giemsa smear (cytology) | 3.73 |
| 49 | `1.isyntax` | PAS (deidentified, v1 data model) | 0.09 |
