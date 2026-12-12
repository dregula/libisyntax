# DpsMaster, DPSCentral and DpsFiles: what they hold, how they link, how we record file scans (2026-12-11)

Tags: **[verified]** (measured here on the local SQL Server), **[hypothesis]**, **[open]**. Companion to [DpsBulk_Collection_Claude.md](DpsBulk_Collection_Claude.md) (the file collection) and [Ancillary_Images_Claude.md](Ancillary_Images_Claude.md) (LABEL/MACRO/THUMB images and the XML-type `.blk` files).

All counts below were read with the read-only login (`SELECT` only) on the owner's local instance. Structure and aggregate counts only: no patient, staff or login rows were read for this note.

## 1. Rules of engagement (owner decisions) **[verified: stated by the owner]**

- **Never read or use `DpsMaster.master.Staff`** (it holds real names), nor the staff-related views and tables derived from it, in any operation; also leave alone the DPSCentral identity/credential tables (`Identity`, `IdentityRole`, `IdentityMapping`, `LoginHistory`, `PasswordHistory`, `Session`, `TokenCache`, `UserDocument`). The foreign keys that point at Staff (`StaffRole`, `StudyAccessor`, `StudyReader`, column `staff_guid`) may be listed, nothing more.
- **Read only the top level of `../DpsBulk` and `../DpsBlk`** unless the owner names a file or folder. Exceptions granted so far: by name, `DpsBulk/5/fff48199-...isyntax` (to compare with a stray `.tis`); and **one task on 2026-12-12: a recursive walk of `../DpsBulk` recording file names, sizes and mtimes only, no file opened** (done, section 5). That walk is not a standing permission: the rule is top level only again, and nothing below the top level of `DpsBlk` has been listed.
- **DpsMaster and DPSCentral are read-only for us.** All our own records go to the separate `DpsFiles` database (section 6).
- The other databases on the instance (`DPS_Human_Histology_transcode`, `DpsPatientsDatabase`) are not accessible to our login and were not touched.

## 2. Access **[verified]**

- Local SQL Server at `127.0.0.1:1433`. **Use `127.0.0.1`, not `localhost`** (from WSL `localhost` timed out, `tcp:127.0.0.1` worked).
- DBHub MCP configuration: `dbhub.toml` on the Windows side (its path is kept out of the repo on purpose; credentials never go into the repo or into commands). Three sources: `dps_master_database` (DpsMaster, read-only), `dps_central_database` (DPSCentral, read-only), `dps_files` (DpsFiles, read/write). `max_rows` is 100,000 (the tool reports `truncated: true` when it caps). In the sessions so far the MCP tool only reached the DpsMaster source, but cross-database three-part names (`DPSCentral.dbo.Slide`, `DpsFiles.scan.FileFact`) work from it.
- The Bash sandbox has a private network, so connections to `127.0.0.1:1433` from the sandbox are refused. For `sqlcmd` runs, `dangerouslyDisableSandbox` is needed (one approval each time). `sqlcmd` is `/opt/mssql-tools*/bin/sqlcmd`.
- **`sqlcmd` must be called with `-I`** (QUOTED_IDENTIFIER ON) for loads into `DpsFiles`: without it the inserts fail on the indexed computed columns (error 1934). `-y` and `-W` are mutually exclusive.
- Box reads are slow and sometimes fail with `OSError: [Errno 5] Input/output error`; all our scripts retry with a back-off. Background jobs were lost when a session turn ended, so long Box reads were run in the foreground in chunks.

## 3. DpsMaster (schema `master`) **[verified]**

23 tables, 27 foreign keys, 4 views (`vw_Slide_Deidentified`, `vw_Slide_Identifiable`, `vw_Study_Accessors`, `vw_Study_Pathologists`; **not queried**).

```
Patient (1,187) -< Study (1,186) -< Slide (12,670) -+- SlideScan      1:1  -> Scanner (1), SoftwareStack (3)
                                                    +- SlideImage     1:4  (50,680) -> ImageRole (4), SopClass (1)
                                                    +- SlideCode      1:2  (25,340) -> Code (2)
                                                    +- SourceLineage  1:1
                                                    +- Specimen       1:1
                                                    +- SlideTag (1,752) >- Tag (74, self-referencing)
                                                    +- DicomInstance  (0 rows) -> InstanceRole (13)
Study -< StudyTag (4) >- Tag;   Study -< StudyAccessor / StudyReader >- Staff (not used), Staff -< StaffRole >- Role
```

- **Patient data [verified]:** `patient_name` equals `patient_id` and the study `accession_number` for 1,186 of 1,187 rows (the 1,187th is a `FICTITIOUS PATIENT` row without a study). The names are de-identified strings: sample codes and project/assay labels; 132 of them contain letters but no digits, and a handful of those look like personal names (probably researchers or scanner staff, used as batch labels; the owner was told which). `birth_date` is the constant placeholder `1900-01-01` in all 1,186 non-null rows.
- **`ImageRole` [verified]:** `SLIDE` (PIMS "PATHOLOGY SLIDE", DICOM Image Type 3 `VOLUME`), `MACRO` (`OVERVIEW`), `LABEL` (`LABEL`), `THUMB` (`THUMBNAIL`). `InstanceRole`: `LABEL`, `OVERVIEW`, `THUMBNAIL`, `VOLUME_L0` to `VOLUME_L9` (a `resolution_level` 0 to 9 for the volume roles). `SopClass`: one class, Secondary Capture Image Storage (`1.2.840.10008.5.1.4.1.1.7`), used for all four roles.
- **No format or compression columns** exist in DpsMaster; the type of an ancillary image is known only from its role plus `pims_rows` and `pims_columns` (LABEL, MACRO, THUMB: raw RGB size = rows x cols x 3 for all 38,010 rows).
- **`SlideImage` dimensions of role SLIDE are not usable [verified, cause hypothesis]:** `pims_rows` is negative in 12,252 rows and `pims_columns` is `-1` in 12,307 (range -32,762 to 32,390). Looks like the scanner's 16-bit DICOM Rows/Columns overflowing a signed 16-bit (65,535 reads as -1). Use the iSyntax header instead (`UFS_IMAGE_DIMENSION_RANGE`).
- **File names [verified]:** every `SlideImage.bulk_filename` is `FSM1\Bulk\<guid>.<ext>` (50,680 distinct values, 4 per slide: `.isyntax` plus three `.blk`), 1,602 directly under `Bulk`, the rest in numbered subfolders (`FSM1\Bulk\5\...`). **The GUID in a file name is a different identifier from `slide_guid`**: no `bulk_filename` contains its slide's `slide_guid`, and `pims_sop_instance_uid` is a DICOM UID, not a GUID.
- **The first GUID column of a table is that table's own id only for the entity tables** (`Patient`, `Study`, `Slide`, `Tag`, `Role`, `Staff`); in the child tables it is the foreign key to the parent, and the row is identified by that GUID plus a second column (for example `image_role`).

## 4. DPSCentral (schema `dbo`) **[verified]**

The PIMS server's operational database: 24 tables, 20 foreign keys, no views or procedures. Core: `Slide` (12,674), `Study` (1,190), `Patient` (1,191), `Tag` (74), `SlideTag` (1,752), `StudyTag` (8). Lifecycle and audit: `SlideEvent` (11,984), `StudyEvent` (2,555). Users and sharing: `Identity`, `Role`, `IdentityRole`, `Accessor` (2,603), `UserDocument`, `SharedDocument` (1,603; types `ImageAnalysis`, `Bookmarks`, `ResearchBookmarks`, `ResearchImageAnalysis`, `Notification`). Plumbing: `LocalServer`, `LoginHistory`, `Session`, `TokenCache`, `BulkFile` (0 rows), `MSchange_tracking_history`. Every core row has `uid` (GUID), `objectOid` (int) and `localServer` (GUID).

**It also carries the DICOM UIDs, but so does DpsMaster** (the owner's first guess was that only Central has them): `Slide.instanceUid`, `Slide.sopInstanceUid`, `Study.instanceUid`. What only Central has: archive/retrieve/backup state flags, `priorityLevel`, `wsiCount`, last-modified dates, tag colour/owner, event logs, users and sharing. What only Master has: acquisition metadata (scanner, software stack, acquisition time, pixel spacing, lossy method), every image with file name, size and dimensions, specimen, coded values, DICOM instance roles, source lineage.

### Link between the two (read-only joins, counts) **[verified]**

| DPSCentral | DpsMaster | Matches |
|---|---|---|
| `Slide.uid` | `Slide.slide_guid` | 12,670 of 12,670 |
| `Slide.objectOid` | `SourceLineage.central_slide_object_oid` | 12,670 |
| `Slide.instanceUid` | `Slide.series_instance_uid` | 12,670 |
| `Slide.sopInstanceUid` | `SlideImage.pims_sop_instance_uid` (role SLIDE) | 12,670 |
| `Slide.containerIdentifier` | `Slide.container_identifier` | 12,670 |
| `Study.uid`, `instanceUid`, `accessionNumber` | `study_guid`, `study_instance_uid`, `accession_number` | 1,186 each |
| `Study.objectOid` | `SourceLineage.pdb_study_oid` | 1,186 (`pdb_examination_oid` matches only 983: coincidental overlap of two integer spaces) |
| `Patient.uid`, `id` | `patient_guid`, `patient_id` | 1,187 (1,186 via `objectOid` = `pdb_patient_oid`) |
| `Tag.uid` | `Tag.tag_guid` | 74 |
| (`SlideTag.slide`, `tag`) | `SlideTag` | 1,752 |

Slide-to-study and study-to-patient links agree in both databases; the recycle-bin, archived and deleting flags differ in 0 of 12,670 slides. **Central has 4 more slides, studies and patients than Master**: the 4 studies have no accession number, state `NoIdentificationException`, one slide each, and are in the recycle bin. **[hypothesis]** failed registrations that Master's export left out.

## 5. File system versus the databases **[verified]**

### 5a. Full tree of `../DpsBulk` (scan 4, 2026-12-12; names, sizes and mtimes only, no file opened)

Job `tools/dps_files/run_full_bulk_scan.sh` (walk 1.5 min including the load; 0 unreadable entries), correlated with DpsMaster by `bulk_filename` and size (`summarize_full_scan.sql`, one `FileFact` `bulk_db_check` per entry):

- **12,705 entries: 12,674 files and 31 folders, all folders directly under the root (the tree is two levels deep).** Files: 12,673 `.isyntax` (**18.794 TB**) and one `.tis`. 401 files at the top level, 12,273 in the 31 numbered folders (316 to 478 files each, except folder `51` with 137).
- **12,669 `.isyntax` files agree with DpsMaster in name and size** (the size equals `bulk_length_bytes` in every one: 0 size differences). The filename and the file size are the only links between a file and the databases (the header holds no SOP Instance UID in the three headers examined; the all-400 check was not completed).
- **Not in DpsMaster:** 4 `.isyntax` in folder `51` (`f1e83b66-...`, `4fc651e7-...`, `1601c80c-...`, `2d0f477d-...`; no `slide_guid`) and the stray `.tis` (`fff48199-...tis`, top level; same GUID as an `.isyntax` in folder `5`, see [Ancillary_Images_Claude.md](Ancillary_Images_Claude.md)). Folder `51` is the last and smallest, 137 files, 4 of them unregistered **[hypothesis: files copied after the database export]**.
- **In DpsMaster but on disk nowhere in the tree:** exactly 1, `febac29d-...isyntax` (`slide_guid` 2F03164A-..., 555,818,444 bytes, scanned 2017-02-02). So it is not in a numbered folder either; it is missing from the Box copy **[open: where is the file?]**. 12,670 database slides = 12,669 found + 1 missing.
- **The 38,010 `.blk` rows** that DpsMaster also files under `FSM1\Bulk\` are not in this tree (they are in `DpsBlk`); they are recorded as `not_expected_in_bulk_tree`, not as missing. (The first run of the summary labelled them `db_only`; corrected in DpsFiles and in the SQL.) Every `bulk_filename` under `FSM1\Bulk\` is either `.isyntax` or `.blk`.
- Counts 12,673 on disk = 12,669 matched + 4 unregistered; 12,670 in database = 12,669 + 1 missing.

### 5b. Top levels of both trees (scans 1 and 2)

- **`../DpsBulk` top level:** 400 `.isyntax` (all GUID names), 31 numbered folders, one stray `.tis`. All 400 names are in `SlideImage` and **all 400 sizes equal `bulk_length_bytes`**. One database slide directly under `Bulk` has no file there (`febac29d-...isyntax`, 555,818,444 bytes, scanned 2017-02-02; not flagged recycle/archived/deleting): it may be in a numbered folder or missing from Box **[open]**.
- **`../DpsBlk` top level** (a symlink to `/srv/box_view/Blk/`): 1,603 `.blk`, 32 numbered folders and one `.png`. 1,201 `.blk` match the database by GUID file name and size (401 LABEL, 400 MACRO, 400 THUMB), 0 database top-level `.blk` rows are missing on disk; 402 `.blk` are not in the database (401 XML-type metadata files and one stray copy, see [Ancillary_Images_Claude.md](Ancillary_Images_Claude.md)).
- **The 401 XML-type `.blk` GUIDs appear nowhere in the databases:** searched as GUID equality and as substring in every GUID and text column of both databases (113 columns: 59 DpsMaster, 54 DPSCentral; all three databases are case-insensitive, `SQL_Latin1_General_CP1_CI_AS`), 0 hits. Not searched: the restricted tables of section 1, the DpsMaster views, binary columns, and `DPSCentral.SharedDocument.value` (up to 700 KB per row; checked only for the text `.blk`, 0 hits) **[open]**.

## 6. DpsFiles: our scratch database for file observations **[verified]**

Created with `tools/dps_files/create_DpsFiles.sql` (idempotent; run once as sysadmin on the local instance; **set `@RwPassword` before running**, the script refuses the placeholder; the password is never committed). `tools/dps_files/add_IgnoredFile.sql` adds `scan.IgnoredFile`. Schema `scan`:

| Object | Purpose |
|---|---|
| `ScanRun` | one row per scan: root, label (`FSM1\Bulk` or `Blk`), `max_depth` (1 = top level only), tool, repo commit, host, times, notes |
| `FileObservation` | one row per entry seen: `rel_path`, type (F/D/L/O), size, mtime, plus `slide_guid` and `image_role` stamped from DpsMaster; persisted computed `bulk_filename` (the `FSM1\Bulk\...` spelling DpsMaster uses) and `depth`. Append-only |
| `FileFact` | key/value facts about a file (`fact_name`, `fact_value`, `evidence` in `verified_in_code`, `from_spec`, `measured`, `hypothesis`, `source`, `build_variant`) |
| `IgnoredFile` | files known to be stray, with reason, measured description and origin note (`origin_source` `owner_statement`, `measured` or `hypothesis`) |
| `fn_CompareToDpsMaster(@scan_id)` | full outer join of a scan against `SlideImage`; only counts database rows within the scan's depth as missing |
| `usp_ResolveSlideGuids @scan_id` | fills `slide_guid` and `image_role` (and `FileFact.slide_guid`) from DpsMaster by `bulk_filename`; only fills NULLs |

- **Row id** is DpsMaster's GUIDs (`slide_guid` for slides), not integer row numbers (DpsMaster has none). A cross-database foreign key cannot be enforced; the link is by convention.
- **Permissions:** `dps_files_rw` reads and writes `DpsFiles` and can only read DpsMaster, with `DENY SELECT` on `master.Staff`; `dbhub_readonly` can read `DpsFiles`.
- **Scans recorded:** scan 4 = full recursive walk of DpsBulk (see 5a; `max_depth` NULL; 12,705 entries; facts `bulk_db_check` for 12,669 ok + 38,010 not_expected_in_bulk_tree + 4 + 1 `.tis` not_in_db + 1 db_only; loaded by `tools/dps_files/full_bulk_scan.py`, summarised by `summarize_full_scan.sql`). Scan 3 was consumed by a rolled-back write test (no row). Scan 1 = top level of DpsBulk (432 entries: 401 files, 31 folders; 400 `.isyntax` resolved to a `slide_guid`); scan 2 = top level of DpsBlk (1,636 entries: 1,604 files, 32 folders; 1,201 known to DpsMaster, 403 unknown = 401 XML + 2 stray). Loaded from SQL generated by `tools/dps_files/make_load_sql.py` (stat only, no content; `--root-label Blk` for the second scan).
- **Facts recorded (scan 1, 400 files unless noted):** `embedded_label_format`, `embedded_macro_format`, `embedded_thumb_format`, `blk_{label,macro,thumb}_vs_embedded`, `header_image_types`, `xml_header_bytes`, `companion_xml_blk`; for 5 files also `header_blocks`, `icc_*`, `colour_*`, `thumb_vs_camera`. Scan 2: `companion_isyntax` and `xml_blk_match_method` for the 401 XML files. `IgnoredFile`: the stray `...C.blk` and `...C.png` in DpsBlk and the stray `.tis` in DpsBulk.
- **Querying a scan:** `SELECT * FROM DpsFiles.scan.fn_CompareToDpsMaster(1)`; join to any DpsMaster table through `slide_guid`.

## 7. Open items

- Scan the numbered subfolders of `DpsBlk` (needs the owner's go-ahead). The `DpsBulk` tree was scanned for names and sizes on 2026-12-12 (5a); its iSyntax headers below the top level have not been read.
- Find `febac29d-...isyntax`: it is in DpsMaster but in no folder of `DpsBulk` (5a); ask who exported the Box copy.
- Decide what to do with the 4 unregistered `.isyntax` in folder `51`.
- Search `SharedDocument.value` for the XML-type GUIDs if it matters.
- The meaning of the four extra Central slides/studies **[hypothesis]** above.
- Tools in `tools/dps_files/` are described in [tools/dps_files/README.txt](../tools/dps_files/README.txt).
