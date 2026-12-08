#!/usr/bin/env bash
# Overnight job: (1) time libisyntax vs raw-header macro extraction on all top-level DpsBulk .isyntax files,
# (2) colour-family survey of the raw-extracted macros of ALL of them.  Reads DpsBulk only; writes only to OUT.
# Resumable: re-running with the same OUT continues where it stopped.
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"          # = $SOURCEROOT
REPO="$ROOT/libisyntax"
SRC="${SRC:-$ROOT/DpsBulk}"
OUT="${OUT:-$ROOT/iSyntax_DICOM_Conversion_2026/macro_stain_survey_full}"
EXE="${EXE:-$REPO/builddir/isyntax_example}"
PY="$REPO/.venv/bin/python3"
mkdir -p "$OUT"
{
echo "start $(date -Is)  host $(hostname)  src $SRC  out $OUT"
echo "exe $EXE ($(stat -c %y "$EXE"))  git $(git -C "$REPO" rev-parse --short HEAD)"
echo "n_isyntax=$(ls "$SRC"/*.isyntax | wc -l)"
"$PY" -I "$REPO/tools/macro_survey/bench_extract.py" "$SRC" "$OUT" "$EXE" 300
echo "benchmark finished $(date -Is)"
"$PY" -I "$REPO/tools/macro_survey/classify_macro.py" "$OUT/macro_raw" "$OUT/colour_survey"
echo "survey finished $(date -Is)"
"$PY" -I "$REPO/tools/macro_survey/summarize_bench.py" "$OUT/timings.csv" > "$OUT/timing_summary.txt" 2>&1
cat "$OUT/timing_summary.txt"
echo "ALL DONE $(date -Is)"
} 2>&1 | tee -a "$OUT/run.log"
touch "$OUT/DONE"
