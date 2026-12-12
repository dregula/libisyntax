/* =====================================================================
   create_DpsFiles.sql
   Scratch/record database for file-system observations (Box, DpsBulk,
   DpsDICOM ...) that are later combined with the read-only DpsMaster
   database on the SAME SQL Server instance.

   Run once as a sysadmin (SSMS, Azure Data Studio, or
     sqlcmd -S tcp:127.0.0.1,1433 -E -i create_DpsFiles.sql ).
   The script is idempotent: running it again changes nothing that exists.

   BEFORE RUNNING: set @RwPassword in section 2 (the script refuses to
   continue while it still holds the placeholder). Do not commit the
   password; keep it in your own secret store.

   Design rules
   - DpsMaster is never written to. Section 3 only adds a READ user there
     (and denies it master.Staff). Skip section 3 if you prefer to do that
     yourself.
   - Row id = master.Slide.slide_guid (the GUID in the file NAME is a
     different GUID). Each file maps to a slide_guid through
     master.SlideImage.bulk_filename (unique, 50,680 values); run
     EXEC scan.usp_ResolveSlideGuids @scan_id after loading a scan.
     image_role (SLIDE/MACRO/LABEL/THUMB) is stamped at the same time.
     rel_path here = path below FSM1\Bulk with '/' separators, e.g.
         FSM1\Bulk\5\abc.isyntax   <->   5/abc.isyntax
   - No patient, staff or accession data is copied into this database.
   - Observations are append-only: every scan adds rows, nothing is
     updated, so changes over time stay visible.
   ===================================================================== */

SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

/* ---------------------------------------------------------------------
   1. Database
   --------------------------------------------------------------------- */
IF DB_ID(N'DpsFiles') IS NULL
BEGIN
    CREATE DATABASE DpsFiles;
    PRINT 'Created database DpsFiles';
END
ELSE PRINT 'Database DpsFiles already exists';
GO
-- Scratch data that can be re-scanned: SIMPLE recovery keeps the log small.
ALTER DATABASE DpsFiles SET RECOVERY SIMPLE;
GO

/* ---------------------------------------------------------------------
   2. Read/write login for the scan loader (SQL authentication)
   --------------------------------------------------------------------- */
USE master;
GO
DECLARE @RwLogin    sysname       = N'dps_files_rw';
DECLARE @RwPassword nvarchar(128) = N'<<SET_A_STRONG_PASSWORD_HERE>>';   -- <== EDIT

IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name = @RwLogin)
BEGIN
    IF @RwPassword LIKE N'<<%'
        RAISERROR('Edit @RwPassword in section 2 first (login %s not created).', 16, 1, N'dps_files_rw');
    ELSE
    BEGIN
        DECLARE @sql nvarchar(max) =
            N'CREATE LOGIN ' + QUOTENAME(@RwLogin) +
            N' WITH PASSWORD = N''' + REPLACE(@RwPassword, N'''', N'''''') +
            N''', CHECK_POLICY = OFF, DEFAULT_DATABASE = DpsFiles;';
        EXEC (@sql);
        PRINT 'Created login dps_files_rw';
    END
END
ELSE PRINT 'Login dps_files_rw already exists';
GO

/* ---------------------------------------------------------------------
   3. Tables, constraints, indexes (database DpsFiles)
   --------------------------------------------------------------------- */
USE DpsFiles;
GO
IF SCHEMA_ID(N'scan') IS NULL EXEC (N'CREATE SCHEMA scan AUTHORIZATION dbo;');
GO

/* One row per scan run: what was scanned, with which tool, and how far
   down (max_depth 1 = top level of the root only; NULL = unlimited). */
IF OBJECT_ID(N'scan.ScanRun', N'U') IS NULL
CREATE TABLE scan.ScanRun
(
    scan_id      int IDENTITY(1,1) NOT NULL CONSTRAINT PK_ScanRun PRIMARY KEY,
    root_path    nvarchar(400)  NOT NULL,            -- e.g. /home/regula/source/dregula/DpsBulk
    root_label   varchar(64)    NOT NULL,            -- logical root, e.g. FSM1\Bulk
    max_depth    tinyint        NULL,                -- 1 = top level only, NULL = full tree
    tool         nvarchar(200)  NOT NULL,            -- script name
    git_commit   char(40)       NULL,                -- repo commit of the tool
    host         nvarchar(128)  NOT NULL CONSTRAINT DF_ScanRun_host DEFAULT (HOST_NAME()),
    started_utc  datetime2(0)   NOT NULL CONSTRAINT DF_ScanRun_start DEFAULT (SYSUTCDATETIME()),
    finished_utc datetime2(0)   NULL,
    notes        nvarchar(max)  NULL                 -- e.g. 'Box cold cache; 31 subfolders not entered'
);
GO

/* One row per file/folder seen in a scan. */
IF OBJECT_ID(N'scan.FileObservation', N'U') IS NULL
CREATE TABLE scan.FileObservation
(
    scan_id     int            NOT NULL,
    rel_path    nvarchar(400)  NOT NULL,             -- below root_label, '/' separators, as seen (case kept)
    entry_type  char(1)        NOT NULL,             -- F file, D directory, L symlink, O other
    size_bytes  bigint         NULL,                 -- NULL for directories
    mtime_utc   datetime2(0)   NULL,
    seen_utc    datetime2(0)   NOT NULL CONSTRAINT DF_FileObs_seen DEFAULT (SYSUTCDATETIME()),
    -- Row id from DpsMaster: master.Slide.slide_guid (NOT the GUID inside the file name).
    -- NULL until scan.usp_ResolveSlideGuids runs, or if the file is unknown to DpsMaster.
    slide_guid  uniqueidentifier NULL,
    image_role  varchar(10)    NULL,                 -- SLIDE | MACRO | LABEL | THUMB (from DpsMaster)
    -- Same spelling DpsMaster uses; persisted so it can be indexed and joined.
    bulk_filename AS (CAST(N'FSM1\Bulk\' + REPLACE(rel_path, N'/', N'\') AS nvarchar(450))) PERSISTED,
    depth       AS (CAST(LEN(rel_path) - LEN(REPLACE(rel_path, N'/', N'')) + 1 AS tinyint)) PERSISTED,
    CONSTRAINT PK_FileObservation PRIMARY KEY CLUSTERED (scan_id, rel_path),
    CONSTRAINT FK_FileObservation_ScanRun FOREIGN KEY (scan_id) REFERENCES scan.ScanRun(scan_id),
    CONSTRAINT CK_FileObservation_type CHECK (entry_type IN ('F','D','L','O'))
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_FileObservation_bulk_filename')
    CREATE INDEX IX_FileObservation_bulk_filename
        ON scan.FileObservation (bulk_filename) INCLUDE (scan_id, size_bytes, mtime_utc, entry_type);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_FileObservation_slide_guid')
    CREATE INDEX IX_FileObservation_slide_guid
        ON scan.FileObservation (slide_guid, image_role) INCLUDE (scan_id, size_bytes, mtime_utc);
GO

/* Facts derived from file contents (FIC header fields, data-model version,
   quantizer/deadzone, decoder output hashes ...). Key/value so new analyses
   need no schema change. 'evidence' follows the project convention. */
IF OBJECT_ID(N'scan.FileFact', N'U') IS NULL
CREATE TABLE scan.FileFact
(
    fact_id      bigint IDENTITY(1,1) NOT NULL CONSTRAINT PK_FileFact PRIMARY KEY,
    scan_id      int            NOT NULL,
    rel_path     nvarchar(400)  NOT NULL,
    slide_guid   uniqueidentifier NULL,              -- master.Slide.slide_guid when known
    fact_name    varchar(80)    NOT NULL,            -- e.g. data_model_version, quantizer
    fact_value   nvarchar(400)  NULL,
    evidence     varchar(20)    NOT NULL,            -- verified_in_code | from_spec | measured | hypothesis
    source       nvarchar(200)  NULL,                -- tool / function / spec section
    build_variant nvarchar(100) NULL,                -- e.g. meson-ssse3 (decoder output must name its build)
    recorded_utc datetime2(0)   NOT NULL CONSTRAINT DF_FileFact_rec DEFAULT (SYSUTCDATETIME()),
    CONSTRAINT FK_FileFact_ScanRun FOREIGN KEY (scan_id) REFERENCES scan.ScanRun(scan_id),
    CONSTRAINT CK_FileFact_evidence CHECK (evidence IN ('verified_in_code','from_spec','measured','hypothesis'))
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_FileFact_path')
    CREATE INDEX IX_FileFact_path ON scan.FileFact (rel_path, fact_name) INCLUDE (fact_value, scan_id);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_FileFact_slide_guid')
    CREATE INDEX IX_FileFact_slide_guid ON scan.FileFact (slide_guid, fact_name) INCLUDE (fact_value, scan_id);
GO

/* ---------------------------------------------------------------------
   4. Comparison against DpsMaster (reads master.SlideImage only)
   fn: for one scan, every file the scan saw OR every DpsMaster row that
   lies within the scan's depth, with in_db / on_disk flags.
   Caveat: db_only is meaningful only inside the scanned scope
   (a top-level scan cannot say a subfolder file is missing).
   --------------------------------------------------------------------- */
IF DB_ID(N'DpsMaster') IS NOT NULL
BEGIN
    EXEC (N'
    CREATE OR ALTER FUNCTION scan.fn_CompareToDpsMaster (@scan_id int)
    RETURNS TABLE
    AS RETURN
    (
        WITH s AS (SELECT max_depth FROM scan.ScanRun WHERE scan_id = @scan_id),
        disk AS (
            SELECT o.bulk_filename, o.rel_path, o.size_bytes, o.mtime_utc
            FROM scan.FileObservation o
            WHERE o.scan_id = @scan_id AND o.entry_type = ''F''
        ),
        db AS (
            SELECT si.slide_guid, si.image_role, si.bulk_filename, si.bulk_length_bytes,
                   LEN(si.bulk_filename) - LEN(REPLACE(si.bulk_filename, N''\'', N'''')) - 1 AS depth  -- minus the FSM1\ part
            FROM DpsMaster.master.SlideImage si
            WHERE si.bulk_filename LIKE N''FSM1\Bulk\%''
        )
        SELECT COALESCE(disk.rel_path, REPLACE(SUBSTRING(db.bulk_filename, 11, 450), N''\'', N''/'')) AS rel_path,
               CAST(CASE WHEN db.bulk_filename   IS NOT NULL THEN 1 ELSE 0 END AS bit) AS in_db,
               CAST(CASE WHEN disk.bulk_filename IS NOT NULL THEN 1 ELSE 0 END AS bit) AS on_disk,
               db.image_role, db.slide_guid,
               db.bulk_length_bytes AS db_size, disk.size_bytes AS disk_size,
               CASE WHEN db.bulk_length_bytes IS NOT NULL AND disk.size_bytes IS NOT NULL
                    THEN CAST(CASE WHEN db.bulk_length_bytes = disk.size_bytes THEN 1 ELSE 0 END AS bit) END AS size_match
        FROM disk
        FULL OUTER JOIN db
          ON db.bulk_filename COLLATE DATABASE_DEFAULT = disk.bulk_filename COLLATE DATABASE_DEFAULT
        CROSS JOIN s
        WHERE s.max_depth IS NULL
           OR disk.bulk_filename IS NOT NULL
           OR db.depth <= s.max_depth
    );');
    PRINT 'Created/updated scan.fn_CompareToDpsMaster';

    /* Stamp slide_guid / image_role (DpsMaster row ids) onto a scan's rows.
       Only fills NULLs, so observations stay otherwise append-only.
       Returns how many observed FILES DpsMaster does not know. */
    EXEC (N'
    CREATE OR ALTER PROCEDURE scan.usp_ResolveSlideGuids @scan_id int
    AS
    BEGIN
        SET NOCOUNT ON;
        UPDATE o SET o.slide_guid = si.slide_guid, o.image_role = si.image_role
        FROM scan.FileObservation o
        JOIN DpsMaster.master.SlideImage si
          ON si.bulk_filename COLLATE DATABASE_DEFAULT = o.bulk_filename COLLATE DATABASE_DEFAULT
        WHERE o.scan_id = @scan_id AND o.slide_guid IS NULL;

        UPDATE f SET f.slide_guid = o.slide_guid
        FROM scan.FileFact f
        JOIN scan.FileObservation o ON o.scan_id = f.scan_id AND o.rel_path = f.rel_path
        WHERE f.scan_id = @scan_id AND f.slide_guid IS NULL AND o.slide_guid IS NOT NULL;

        SELECT COUNT(*) AS files_unknown_to_dpsmaster
        FROM scan.FileObservation
        WHERE scan_id = @scan_id AND entry_type = ''F'' AND slide_guid IS NULL;
    END;');
    PRINT 'Created/updated scan.usp_ResolveSlideGuids';
END
ELSE PRINT 'DpsMaster not found on this instance: comparison function not created';
GO

/* ---------------------------------------------------------------------
   5. Users and permissions
   --------------------------------------------------------------------- */
-- 5a. DpsFiles: read/write user for the loader
IF EXISTS (SELECT 1 FROM sys.server_principals WHERE name = N'dps_files_rw')
BEGIN
    IF USER_ID(N'dps_files_rw') IS NULL CREATE USER dps_files_rw FOR LOGIN dps_files_rw;
    ALTER ROLE db_datareader ADD MEMBER dps_files_rw;
    ALTER ROLE db_datawriter ADD MEMBER dps_files_rw;
    GRANT SELECT ON SCHEMA::scan TO dps_files_rw;
    GRANT EXECUTE ON SCHEMA::scan TO dps_files_rw;
END
GO
-- 5b. DpsFiles: read-only access for the existing MCP login (so the read-only
--     DBHub source can query scans and run the comparison). Remove if unwanted.
IF EXISTS (SELECT 1 FROM sys.server_principals WHERE name = N'dbhub_readonly')
BEGIN
    IF USER_ID(N'dbhub_readonly') IS NULL CREATE USER dbhub_readonly FOR LOGIN dbhub_readonly;
    ALTER ROLE db_datareader ADD MEMBER dbhub_readonly;
END
GO
-- 5c. DpsMaster: READ-ONLY access for the loader login so cross-database
--     joins work. Adds a user to DpsMaster, writes no data. master.Staff
--     (real names) is explicitly denied.
IF DB_ID(N'DpsMaster') IS NOT NULL AND EXISTS (SELECT 1 FROM sys.server_principals WHERE name = N'dps_files_rw')
BEGIN
    EXEC (N'USE DpsMaster;
            IF USER_ID(N''dps_files_rw'') IS NULL CREATE USER dps_files_rw FOR LOGIN dps_files_rw;
            ALTER ROLE db_datareader ADD MEMBER dps_files_rw;
            DENY SELECT ON OBJECT::master.Staff TO dps_files_rw;');
END
GO
/* OPTIONAL (not run): enforce the same Staff rule on the MCP login.
   USE DpsMaster; DENY SELECT ON OBJECT::master.Staff TO dbhub_readonly;
*/

/* ---------------------------------------------------------------------
   6. Quick self-check
   --------------------------------------------------------------------- */
SELECT s.name AS schema_name, t.name AS table_name
FROM sys.tables t JOIN sys.schemas s ON s.schema_id = t.schema_id
ORDER BY s.name, t.name;
GO
