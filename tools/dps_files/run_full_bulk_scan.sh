#!/bin/bash
# One-off overnight job (owner-authorised 2026-12-12): recursive walk of ../DpsBulk recording file names and
# sizes (stat only: NO file is opened, no iSyntax header read), loaded into DpsFiles and correlated with
# DpsMaster by bulk_filename and size. READ-ONLY on DpsBulk. Safe to re-run: a finished walk is not repeated.
#
#   export DBHUB_TOML=/mnt/c/Users/regula/.dbhub/dbhub.toml
#   nohup tools/dps_files/run_full_bulk_scan.sh > ~/dps_full_scan.log 2>&1 &
#
# Needs 127.0.0.1:1433, so it must run outside the Claude sandbox (started by the owner).
set -u
R=$(cd "$(dirname "$0")/../.." && pwd)
B=${SOURCEROOT:-$(dirname "$R")}
W=${DPS_WORKDIR:-$HOME/dps_full_scan_work}
TOML=${DBHUB_TOML:?set DBHUB_TOML to the dbhub.toml path}
mkdir -p "$W"
export SQLCMDPASSWORD=$(awk '/id = "dps_files"/{f=1} f&&/^password/{match($0,/"(.*)"/,m); print m[1]; exit}' "$TOML")
[ -n "$SQLCMDPASSWORD" ] || { echo "no dps_files password found in $TOML"; exit 1; }
SQLCMD=$(ls /opt/mssql-tools*/bin/sqlcmd | head -1)
echo "== start $(date -u +%FT%TZ) work=$W commit=$(git -C "$R" rev-parse HEAD)"
if [ ! -s "$W/scan_id.txt" ]; then
  echo "== phase 1: walk + load (stat only)"
  "$R/.venv/bin/python3" -I -u "$R/tools/dps_files/full_bulk_scan.py" "$B/DpsBulk" "$W" --git-commit "$(git -C "$R" rev-parse HEAD)" || { echo "walk FAILED"; exit 2; }
else
  echo "== phase 1 skipped: scan_id $(cat $W/scan_id.txt) already loaded"
fi
SCAN=$(cat "$W/scan_id.txt")
echo "== phase 2: correlate with DpsMaster, scan_id $SCAN"
$SQLCMD -S tcp:127.0.0.1,1433 -U dps_files_rw -d DpsFiles -C -I -b -v SCAN_ID=$SCAN -s $'\t' -W \
  -i "$R/tools/dps_files/summarize_full_scan.sql" || { echo "summary FAILED"; exit 4; }
echo "== done $(date -u +%FT%TZ)"; touch "$W/DONE"
