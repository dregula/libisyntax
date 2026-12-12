#!/usr/bin/env python3
"""Recursive scan of ../DpsBulk into DpsFiles: file names, sizes and mtimes only (read-only on Box).

Authorised by the owner for ONE task (2026-12-12): traverse ALL subdirectories of DpsBulk
(the standing rule is top level only; this is not a licence to do it again).
NO file is opened: only directory listings and stat() are used. In particular no iSyntax
header is read. The correlation with DpsMaster is by name and size (summarize_full_scan.sql).

    full_bulk_scan.py ROOT WORK [--git-commit SHA]     (run with -I; DB password only via SQLCMDPASSWORD)

Writes WORK/walk_load.sql, WORK/walk.tsv, WORK/scan_id.txt; loads scan.ScanRun (max_depth NULL) and
scan.FileObservation, then runs scan.usp_ResolveSlideGuids.
"""
import argparse, datetime as dt, os, re, subprocess, sys, time

SQLCMD = next((p for p in ("/opt/mssql-tools18/bin/sqlcmd", "/opt/mssql-tools/bin/sqlcmd") if os.path.exists(p)), "sqlcmd")


def q(s):
    return "N'" + str(s).replace("'", "''") + "'"


def run_sql(path_or_text, text=False, variables=None):
    cmd = [SQLCMD, "-S", "tcp:127.0.0.1,1433", "-U", "dps_files_rw", "-d", "DpsFiles", "-C", "-l", "15", "-I", "-b"]
    for k, v in (variables or {}).items():
        cmd += ["-v", f"{k}={v}"]
    if text:
        cmd += ["-Q", path_or_text]
    else:
        cmd += ["-i", path_or_text]
    r = subprocess.run(cmd, capture_output=True, text=True, env=os.environ)  # SQLCMDPASSWORD is inherited
    if r.returncode != 0:
        raise RuntimeError(f"sqlcmd failed ({r.returncode}): {r.stdout[-400:]} {r.stderr[-400:]}")
    return r.stdout


# ---------------------------------------------------------------- walk
def walk(root, work, git_commit):
    root = os.path.abspath(root)
    rows, stack, errors = [], [""], []
    while stack:
        rel = stack.pop()
        d = os.path.join(root, rel) if rel else root
        for attempt in range(4):
            try:
                entries = sorted(os.scandir(d), key=lambda e: e.name)
                break
            except OSError as ex:
                print(f"  scandir {d}: {ex} (attempt {attempt + 1})", flush=True)
                time.sleep(5 * (attempt + 1))
        else:
            errors.append(rel)
            continue
        for e in entries:
            r = f"{rel}/{e.name}" if rel else e.name
            try:
                st = e.stat(follow_symlinks=False)
                if e.is_symlink():
                    typ, size = "O", None
                elif e.is_dir(follow_symlinks=False):
                    typ, size = "D", None
                    stack.append(r)
                elif e.is_file(follow_symlinks=False):
                    typ, size = "F", st.st_size
                else:
                    typ, size = "O", None
                m = dt.datetime.fromtimestamp(st.st_mtime, dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            except OSError as ex:
                print(f"  stat {r}: {ex}", flush=True)
                errors.append(r)
                continue
            rows.append((r, typ, size, m))
    rows.sort()
    n_f = sum(1 for r in rows if r[1] == "F"); n_d = sum(1 for r in rows if r[1] == "D")
    note = f"full recursive walk (names, sizes, mtimes; no file contents) authorised once by owner 2026-12-12; {n_f} files, {n_d} folders; {len(errors)} unreadable entries"
    out = ["SET NOCOUNT ON; SET XACT_ABORT ON;", "BEGIN TRAN;", "DECLARE @scan_id int;",
           "INSERT scan.ScanRun (root_path, root_label, max_depth, tool, git_commit, notes) VALUES ("
           f"{q(root)}, 'FSM1\\Bulk', NULL, N'tools/dps_files/full_bulk_scan.py walk', "
           f"{q(git_commit) if git_commit else 'NULL'}, {q(note)});",
           "SET @scan_id = SCOPE_IDENTITY();"]
    for i in range(0, len(rows), 100):
        vals = ",\n  ".join(f"(@scan_id, {q(n)}, '{t}', {'NULL' if s is None else s}, '{m}')" for n, t, s, m in rows[i:i + 100])
        out.append("INSERT scan.FileObservation (scan_id, rel_path, entry_type, size_bytes, mtime_utc) VALUES\n  " + vals + ";")
    out += ["UPDATE scan.ScanRun SET finished_utc = SYSUTCDATETIME() WHERE scan_id = @scan_id;", "COMMIT;",
            "PRINT CONCAT('SCAN_ID=', @scan_id);",
            "EXEC scan.usp_ResolveSlideGuids @scan_id;"]
    p = os.path.join(work, "walk_load.sql")
    open(p, "w", encoding="utf-8", newline="\n").write("\n".join(out))
    with open(os.path.join(work, "walk.tsv"), "w") as fh:
        for r in rows:
            fh.write(f"{r[0]}\t{r[1]}\t{'' if r[2] is None else r[2]}\n")
    print(f"walk: {len(rows)} entries ({n_f} files, {n_d} folders), {len(errors)} errors; loading", flush=True)
    outp = run_sql(p)
    m = re.search(r"SCAN_ID=(\d+)", outp)
    if not m:
        raise RuntimeError("no scan id in sqlcmd output: " + outp[-300:])
    open(os.path.join(work, "scan_id.txt"), "w").write(m.group(1))
    print("walk: loaded scan_id", m.group(1), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("work")
    ap.add_argument("--git-commit")
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    walk(a.root, a.work, a.git_commit)


if __name__ == "__main__":
    sys.exit(main())
