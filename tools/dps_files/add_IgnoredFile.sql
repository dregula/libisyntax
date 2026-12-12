/* add_IgnoredFile.sql  --  run once as a sysadmin on the local instance.
   Adds scan.IgnoredFile to DpsFiles: files that exist on Box but are known to
   be stray / not part of the production data, with notes on what they are.
   Idempotent. The two rows inserted below come from the owner's statement
   (2026-12-11) plus two checks made in the same session.                   */
SET NOCOUNT ON; SET XACT_ABORT ON; SET QUOTED_IDENTIFIER ON;
USE DpsFiles;
GO
IF OBJECT_ID(N'scan.IgnoredFile', N'U') IS NULL
CREATE TABLE scan.IgnoredFile
(
    root_label     varchar(64)    NOT NULL,          -- 'Bulk' (FSM1\Bulk) or 'Blk'
    rel_path       nvarchar(400)  NOT NULL,          -- below that root, '/' separators
    size_bytes     bigint         NULL,
    reason         nvarchar(200)  NOT NULL,          -- why it is ignored
    what_it_is     nvarchar(max)  NULL,              -- measured/observed description
    origin_note    nvarchar(max)  NULL,              -- who/where/when, as stated
    origin_source  varchar(20)    NOT NULL,          -- owner_statement | measured | hypothesis
    recorded_utc   datetime2(0)   NOT NULL CONSTRAINT DF_IgnoredFile_rec DEFAULT (SYSUTCDATETIME()),
    CONSTRAINT PK_IgnoredFile PRIMARY KEY (root_label, rel_path),
    CONSTRAINT CK_IgnoredFile_src CHECK (origin_source IN ('owner_statement','measured','hypothesis'))
);
GO
GRANT SELECT, INSERT ON scan.IgnoredFile TO dps_files_rw;   -- already covered by schema grants; explicit for clarity
IF USER_ID(N'dbhub_readonly') IS NOT NULL GRANT SELECT ON scan.IgnoredFile TO dbhub_readonly;
GO
IF NOT EXISTS (SELECT 1 FROM scan.IgnoredFile WHERE root_label='Blk' AND rel_path=N'000e89cb-9118-4586-b3a7-273dca4eafb7C.blk')
INSERT scan.IgnoredFile (root_label, rel_path, size_bytes, reason, what_it_is, origin_note, origin_source)
VALUES ('Blk', N'000e89cb-9118-4586-b3a7-273dca4eafb7C.blk', 3950856,
        N'Stray duplicate, not in DpsMaster',
        N'Byte-identical (cmp) to the real MACRO image 000e89cb-9118-4586-b3a7-273dca4eafb7.blk (raw 8-bit RGB, 1638 x 804 x 3). Name has an extra "C" before the extension.',
        N'Owner: probably created by the owner years ago; safe to ignore. Exact origin not recorded.',
        'owner_statement');
IF NOT EXISTS (SELECT 1 FROM scan.IgnoredFile WHERE root_label='Blk' AND rel_path=N'000e89cb-9118-4586-b3a7-273dca4eafb7C.png')
INSERT scan.IgnoredFile (root_label, rel_path, size_bytes, reason, what_it_is, origin_note, origin_source)
VALUES ('Blk', N'000e89cb-9118-4586-b3a7-273dca4eafb7C.png', 1031329,
        N'Stray derived file, not in DpsMaster',
        N'PNG, 1638 x 804, 8-bit RGB. Pixel-identical to the MACRO .blk read as row-major RGB (checked with numpy; BGR order does not match), i.e. a conversion of that blk.',
        N'Owner: probably created by the owner years ago; safe to ignore. Exact origin not recorded.',
        'owner_statement');
GO
SELECT root_label, rel_path, size_bytes, reason FROM scan.IgnoredFile ORDER BY root_label, rel_path;
GO
