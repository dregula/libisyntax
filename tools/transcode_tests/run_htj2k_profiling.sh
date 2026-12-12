#!/bin/bash
# HTJ2K stages only (resumed 2026-12-12 after the owner's QuPath patch): end-to-end timing, then the OpenJPH coefficient-patch test plan, then REPORT.md.
# Detached: setsid nohup tools/transcode_tests/run_htj2k_profiling.sh OUTDIR > /dev/null 2>&1 < /dev/null &   (run outside the Claude sandbox)
OUT=$1; T=$(cd "$(dirname "$0")" && pwd)
"$T/htj2k_pipeline_batch.sh" "$OUT" > "$OUT/htj2k_pipeline.out" 2>&1
"$T/htj2k_test_run.sh" "$OUT/htj2k" > "$OUT/htj2k.out" 2>&1
python3 -I "$T/profiling_report.py" "$OUT" > /dev/null 2>&1
echo HTJ2K DONE $(date) > "$OUT/HTJ2K_DONE"
