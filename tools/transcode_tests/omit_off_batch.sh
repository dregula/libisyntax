#!/bin/bash
# Cost of NOT omitting tiles: runs the tune binary with --omit -1 (no omission; constant frames still take the exact fast path) over the example files;
# compare with the default-omission logs of tier1_tune_batch.sh (<file>_base.log). Usage: omit_off_batch.sh OUTDIR [files...]
set -u
ROOT=$(cd "$(dirname "$0")/../../.." && pwd); BIN=$ROOT/libisyntax/build-ssse3/isyntax_strip_transcode_tune
OUT=$1; shift; FILES=${@:-PAS 1 2 3 4 5 6 7 8 9 10 11 12 13}; mkdir -p "$OUT"
for f in $FILES; do log=$OUT/${f}_omitoff.log; [ -s "$log" ] && grep -q SUMMARY "$log" && continue
  echo "== $f omit-off $(date +%T)"; "$BIN" "$ROOT/example_ISYNTAX_files/$f.isyntax" --threads 16 --omit -1 > "$log" 2>&1; done
echo "OMIT-OFF DONE $(date)" > "$OUT/DONE_OMITOFF"
