/* Correlate scan $(SCAN_ID) (names and sizes of the full DpsBulk tree) with DpsMaster.master.SlideImage and
   record one scan.FileFact 'bulk_db_check' per file or DB row:
     ok                      on disk, in DpsMaster, size equal
     size_differs db=N disk=M
     not_in_db               on disk (a file), no DpsMaster bulk_filename
     db_only                 DpsMaster .isyntax row, not on disk (anywhere in the tree)
     not_expected_in_bulk_tree  DpsMaster .blk row: its file is in DpsBlk, not DpsBulk (not checked here)
   Run: sqlcmd -S tcp:127.0.0.1,1433 -U dps_files_rw -d DpsFiles -C -I -b -v SCAN_ID=4 -i summarize_full_scan.sql */
SET NOCOUNT ON; SET XACT_ABORT ON;
DECLARE @scan_id int = $(SCAN_ID);
BEGIN TRAN;
DELETE scan.FileFact WHERE scan_id = @scan_id AND fact_name = N'bulk_db_check';
INSERT scan.FileFact (scan_id, rel_path, slide_guid, fact_name, fact_value, evidence, source)
SELECT @scan_id, c.rel_path, c.slide_guid, N'bulk_db_check',
       CASE WHEN c.in_db = 1 AND c.on_disk = 1 AND c.size_match = 1 THEN N'ok'
            WHEN c.in_db = 1 AND c.on_disk = 1 THEN CONCAT(N'size_differs db=', c.db_size, N' disk=', c.disk_size)
            WHEN c.on_disk = 1 THEN N'not_in_db'
            WHEN c.rel_path LIKE N'%.blk' THEN N'not_expected_in_bulk_tree (blk files are in DpsBlk)'
            ELSE N'db_only' END,
       'measured', N'scan.fn_CompareToDpsMaster (name + size) via tools/dps_files/summarize_full_scan.sql'
FROM scan.fn_CompareToDpsMaster(@scan_id) c
WHERE c.on_disk = 1 OR c.in_db = 1;
COMMIT;

PRINT '--- tree summary (entries)';
SELECT entry_type, CASE WHEN rel_path LIKE N'%.isyntax' THEN N'.isyntax' ELSE N'other' END AS kind, COUNT(*) n,
       SUM(size_bytes) / 1e12 AS TB
FROM scan.FileObservation WHERE scan_id = @scan_id GROUP BY entry_type, CASE WHEN rel_path LIKE N'%.isyntax' THEN N'.isyntax' ELSE N'other' END;
PRINT '--- by depth (files)';
SELECT depth, COUNT(*) n FROM scan.FileObservation WHERE scan_id = @scan_id AND entry_type = 'F' GROUP BY depth ORDER BY depth;
PRINT '--- bulk_db_check';
SELECT LEFT(fact_value, 14) AS verdict, COUNT(*) n FROM scan.FileFact
WHERE scan_id = @scan_id AND fact_name = N'bulk_db_check' GROUP BY LEFT(fact_value, 14) ORDER BY n DESC;
PRINT '--- exceptions (up to 50)';
SELECT TOP 50 rel_path, fact_value FROM scan.FileFact
WHERE scan_id = @scan_id AND fact_name = N'bulk_db_check' AND fact_value <> N'ok' ORDER BY fact_value, rel_path;
PRINT '--- DpsMaster slides with no .isyntax on disk (by slide) / slides with 2+ files';
SELECT COUNT(*) AS slides_with_db_only FROM scan.FileFact WHERE scan_id = @scan_id AND fact_name = N'bulk_db_check' AND fact_value = N'db_only';
