#!/bin/bash
# HTJ2K with NO omission (--omit -1: the omission pixel test is skipped; constant frames still take the exact fast path), same files and flags as
# htj2k_pipeline_batch.sh, for comparison with <file>_htj2k.log and <file>_base.log. Then regenerates REPORT.md.
# Detached: setsid nohup tools/transcode_tests/htj2k_omitoff_batch.sh OUTDIR > /dev/null 2>&1 < /dev/null &   (outside the Claude sandbox)
set -u
ROOT=$(cd "$(dirname "$0")/../../.." && pwd); T=$(cd "$(dirname "$0")" && pwd); BIN=$ROOT/libisyntax/build-ssse3/isyntax_strip_transcode_htj2k
OUT=$1; shift; FILES=${@:-1 5 PAS 10 3 8}; mkdir -p "$OUT"
for f in $FILES; do echo "== $f htj2k omit-off $(date +%T)"; "$BIN" "$ROOT/example_ISYNTAX_files/$f.isyntax" --htj2k --omit -1 --threads 16 --verify-every 200 --roundtrip > "$OUT/${f}_htj2k_omitoff.log" 2>&1; done
python3 -I "$T/profiling_report.py" "$OUT" > /dev/null 2>&1
echo "HTJ2K OMIT-OFF DONE $(date)" > "$OUT/HTJ2K_OMITOFF_DONE"
