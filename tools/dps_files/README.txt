# Tools for recording file-system observations in the database DpsFiles and comparing them with DpsMaster.
# Read-only on the Box trees (../DpsBulk, ../DpsBlk: TOP LEVEL ONLY unless told otherwise). No decoder changes.
# Background: docs/DPS_Databases_Claude.md and docs/Ancillary_Images_Claude.md. Python tools run with the repo .venv, option -I.
#
# Database setup (run once as sysadmin on the local SQL Server; edit @RwPassword first, never commit it):
#   create_DpsFiles.sql        database DpsFiles, login dps_files_rw, schema scan (ScanRun, FileObservation, FileFact),
#                              fn_CompareToDpsMaster, usp_ResolveSlideGuids, permissions (Staff table denied)
#   add_IgnoredFile.sql        scan.IgnoredFile plus the stray files identified by the owner
# Loading a scan (stat only, no file contents):
#   make_load_sql.py ROOT OUT.sql [--git-commit SHA] [--root-label Blk]   one directory level -> T-SQL
#                              run it with: sqlcmd -S tcp:127.0.0.1,1433 -U dps_files_rw -d DpsFiles -C -I -b -i OUT.sql   (-I is required)
# Ancillary images (LABEL / MACRO / THUMB blk versus the base64 JPEGs in the FIC header):
#   ancillary_images.py ISYNTAXDIR BLKDIR MAP.tsv OUT_PREFIX [--n N --seed S | --files ...]
#   run_ancillary_batches.sh FIRST LAST        batches of ten over remaining_files.txt, stops on the first anomaly, loads FileFact
#   ancillary_followup.py ...                  ICC profile, colour-correction test, thumbnail correlation (writes FileFact SQL)
#   montage.py / montage_icc.py                PNG montages (labels show identifying text: outputs go to generated/, git-ignored)
# XML-type .blk files (scanner metadata) versus .isyntax:
#   match_blk_xml_to_isyntax.py BLKDIR ISYNTAXDIR OUT.tsv    match on acquisition datetime + serial + rack + slot
# MAP.tsv (tab separated: isyntax_name, role LABEL|MACRO|THUMB, blk_rel_path, db_rows, db_cols, db_bytes) is exported from
# DpsFiles.scan.FileObservation (scan 1) joined with DpsMaster.master.SlideImage on slide_guid.
# Environment variables used by run_ancillary_batches.sh: DBHUB_TOML (dbhub.toml with the dps_files source), DPS_WORKDIR (TSV/SQL work folder).
