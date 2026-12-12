#!/bin/bash
# Chain (all inputs read only): Tier-1 tuning batch -> omission-off batch -> end-to-end HTJ2K timing -> OpenJPH coefficient-patch test plan
# (byte identity, round trip, timing; htj2k_test_run.sh) -> REPORT.md.   Detached run (outside the Claude sandbox, which kills background jobs):
#   setsid nohup tools/transcode_tests/run_all_profiling.sh OUTDIR > /dev/null 2>&1 < /dev/null &
OUT=$1; T=$(cd "$(dirname "$0")" && pwd)
"$T/tier1_tune_batch.sh" "$OUT" > "$OUT/batch.out" 2>&1
"$T/omit_off_batch.sh" "$OUT" > "$OUT/omitoff.out" 2>&1
"$T/htj2k_pipeline_batch.sh" "$OUT" > "$OUT/htj2k_pipeline.out" 2>&1
"$T/htj2k_test_run.sh" "$OUT/htj2k" > "$OUT/htj2k.out" 2>&1
python3 -I "$T/profiling_report.py" "$OUT" > /dev/null 2>&1
echo ALL DONE $(date) > "$OUT/ALL_DONE"
