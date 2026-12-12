#!/bin/bash
# HTJ2K (OpenJPH) vs OpenJPEG test: dump a regular sample of Tier-1 input frames (layers 0..2) from each file, then run htj2k_compare on them.
# Usage: htj2k_test_run.sh OUTDIR [files...]   (default: 1 PAS 5).  Run when no other timing job is active (single-thread timings).
# Needs: build-ssse3/isyntax_strip_transcode_tune, build-ssse3/htj2k_compare (build_htj2k_compare.sh). Inputs read only.
set -u
ROOT=$(cd "$(dirname "$0")/../../.." && pwd); B=$ROOT/libisyntax/build-ssse3
OUT=$1; shift; FILES=${@:-1 PAS 5}; mkdir -p "$OUT"
for f in $FILES; do
  d=$OUT/frames_$f; mkdir -p "$d"
  args=$(python3 -I - <<'PY'
import sys
a=[]
for k,stride,lim in ((0,17,420),(1,9,210),(2,6,105)):
    for ty in range(0,lim,stride):
        for tx in range(0,lim,stride): a.append(f"--dump {k} {ty} {tx} DIR")
print(" ".join(a))
PY
)
  args=${args//DIR/$d}
  $B/isyntax_strip_transcode_tune $ROOT/example_ISYNTAX_files/$f.isyntax --threads 16 --layers 0-2 $args > "$OUT/dump_$f.log" 2>&1
  echo "$f: $(ls $d | wc -l) frames dumped"
  $B/htj2k_compare "$OUT/htj2k_$f.csv" $d/*.coef | tee "$OUT/htj2k_$f.txt"
done
