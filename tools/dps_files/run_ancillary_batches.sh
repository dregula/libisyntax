#!/bin/bash
# Run ancillary_images.py in batches over the top-level .isyntax files, load facts into DpsFiles
# after each batch, and STOP on the first anomaly. Read-only on Box. Usage:
#   run_ancillary_batches.sh FIRST_BATCH LAST_BATCH   (batches of 10, 1-based, from the remaining-files list)
set -u
R=$(cd "$(dirname "$0")/../.." && pwd); B=${SOURCEROOT:-$(dirname "$R")}; D=${DPS_WORKDIR:-${TMPDIR:-/tmp}/dps_cmp}; TOML=${DBHUB_TOML:?set DBHUB_TOML to the dbhub.toml path}
PW=$(awk '/id = "dps_files"/{f=1} f&&/^password/{match($0,/"(.*)"/,m); print m[1]; exit}' "$TOML")
for ((b=$1; b<=$2; b++)); do
  files=$(sed -n "$(( (b-1)*10+1 )),$(( b*10 ))p" $D/remaining_files.txt | tr '\n' ' ')
  [ -z "$files" ] && { echo "batch $b: no files left"; break; }
  t0=$(date +%s)
  $R/.venv/bin/python3 -I -u $R/tools/dps_files/ancillary_images.py $B/DpsBulk $B/DpsBlk $D/isyntax_blk_map.tsv $D/anc_b$b --files $files 2>&1 | grep -v attempt | grep -E 'Traceback|Error|wrote' 
  [ -s $D/anc_b$b.tsv ] || { echo "batch $b: NO OUTPUT, stopping"; exit 2; }
  python3 -I - $D/anc_b$b.tsv <<'PY' || { echo "ANOMALY in batch $b: stopping before loading"; exit 3; }
import sys,re
bad=[]
for l in list(open(sys.argv[1]))[1:]:
    p=l.rstrip("\n").split("\t"); fn,role,blk,dims,nb,fmt,st,det=(p+[""]*8)[:8]
    if role in("LABEL","MACRO"):
        if not fmt.startswith("JPEG"): bad.append((fn,role,"embedded not JPEG: "+fmt[:40]))
        if st=="blk_not_read_subfolder": continue
        if st!="same_size": bad.append((fn,role,st+" "+det))
        else:
            m=re.search(r"mean_abs=([\d.]+) max=(\d+)",det)
            if float(m.group(1))>0.2 or int(m.group(2))>8: bad.append((fn,role,det))
    elif role=="THUMB" and not fmt.startswith("not embedded"): bad.append((fn,role,"thumb embedded? "+fmt[:40]))
    elif role=="-" or st=="HEADER_UNREADABLE": bad.append((fn,role,"header unreadable"))
for b in bad: print("  !",*b)
sys.exit(1 if bad else 0)
PY
  /opt/mssql-tools*/bin/sqlcmd -S tcp:127.0.0.1,1433 -U dps_files_rw -P "$PW" -d DpsFiles -C -l 10 -I -b -i $D/anc_b${b}_facts.sql >/dev/null 2>$D/anc_b${b}_sqlerr.txt || { echo "batch $b: SQL load failed"; head -3 $D/anc_b${b}_sqlerr.txt; exit 4; }
  echo "batch $b ok: $(echo $files | wc -w) files, $(( $(date +%s)-t0 )) s"
done
