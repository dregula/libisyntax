#!/bin/bash
# Tier-1 tuning batch: runs isyntax_strip_transcode_tune (no DICOM output, Tier-1 on) over the example files with several
# code-block / cblk_sty settings and stores one log per (file, config). Read only on inputs. Build: OUT=isyntax_strip_transcode_tune tools/transcode_tests/build_strip_transcoder.sh
# Usage: tier1_tune_batch.sh OUTDIR [files...]   (default: PAS 1..13)
set -u
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
BIN=$ROOT/libisyntax/build-ssse3/isyntax_strip_transcode_tune
OUT=$1; shift; mkdir -p "$OUT"
FILES=${@:-PAS 1 2 3 4 5 6 7 8 9 10 11 12 13}
{ echo "binary $(stat -c '%y' $BIN)"; git -C $ROOT/libisyntax rev-parse --short HEAD; nproc; date; } > "$OUT/RUN.txt"
declare -A CFG=( [base]="" [bypass]="--cblk-sty 1" [c128x32]="--cblk 128,32" )
for f in $FILES; do for c in base bypass c128x32; do
  log=$OUT/${f}_$c.log; [ -s "$log" ] && grep -q SUMMARY "$log" && continue
  echo "== $f $c $(date +%T)"
  "$BIN" "$ROOT/example_ISYNTAX_files/$f.isyntax" --threads 16 ${CFG[$c]} > "$log" 2>&1
done; done
echo "BATCH DONE $(date)" | tee "$OUT/DONE"
