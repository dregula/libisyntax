#!/bin/bash
# Codec-leak experiment, Test D batch (written 2026-12-10): colour normalisation (Macenko, Reinhard) of every existing variant (V0-V10, N1-N9), then the same tests as run_all.sh.
# Waits for run_all.sh to finish (results_2026*/DONE) so that CPU, GPU and the shared results_test_*.csv names do not collide. A failing stage is logged and the next one still runs.
cd "$(dirname "$0")" || exit 1
export HF_HOME=$PWD/models HF_HUB_OFFLINE=1
PY="./venv/bin/python -W ignore -I"
until ls results_2026*/DONE > /dev/null 2>&1; do sleep 30; done
OUT=results_norm_$(date +%Y%m%d_%H%M); mkdir -p "$OUT"
stage() { name=$1; shift; echo "=== $(date +%T) START $name"; "$@" > "$OUT/$name.log" 2>&1; rc=$?; echo "=== $(date +%T) END   $name rc=$rc"; }
for m in macenko reinhard; do
  D=data_$m; mkdir -p "$OUT/$m"
  stage ${m}_normalize $PY normalize_variants.py $m data $D
  stage ${m}_features_dino $PY features.py dino $D &
  stage ${m}_features_classical $PY features.py classical $D
  wait
  stage ${m}_test_c $PY test_c.py $D
  stage ${m}_test_a_classical $PY test_a.py classical $D 3
  stage ${m}_test_a_dino $PY test_a.py dino $D 3
  stage ${m}_test_b_classical $PY test_b.py classical $D 5
  stage ${m}_test_b_dino $PY test_b.py dino $D 5
  stage ${m}_test_a_cnn $PY test_cnn.py $D 2000 2
  mv results_test_*.csv "$OUT/$m"/ 2>/dev/null
done
echo "=== $(date +%T) ALL DONE; results in $OUT" | tee "$OUT/DONE"
