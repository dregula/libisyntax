#!/bin/bash
# Profile isyntax_strip_transcode with perf (software cpu-clock sampling, flat profile).
# Usage: perf_profile.sh [WAIT_PID]   (optionally waits for WAIT_PID to exit first)
# Inputs are read only; output goes to $SOURCEROOT/c_decoder_output/perf_<timestamp>/.
# Runs the production flags (--threads N, --dicom, default omission, Tier-1 on) of batch_dpsbulk.sh.
set -u
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)          # $SOURCEROOT
BIN=$ROOT/libisyntax/build-ssse3/isyntax_strip_transcode
IN=$ROOT/example_ISYNTAX_files
OUT=$ROOT/c_decoder_output/perf_$(date +%Y%m%d_%H%M%S)
mkdir -p "$OUT"
if [ -n "${1:-}" ]; then while kill -0 "$1" 2>/dev/null; do sleep 15; done; fi
{ echo "build: build-ssse3 (Meson -mssse3), binary $(stat -c '%y' "$BIN")";
  echo "commit: $(git -C "$ROOT/libisyntax" rev-parse --short HEAD)"; uname -r; nproc; date; } > "$OUT/RUN.txt"
for f in 1 5; do
  for t in 1 16; do
    tag=${f}_t$t
    d=$OUT/dicom_$tag; mkdir -p "$d"
    echo "== $tag $(date +%T)"
    perf record -e cpu-clock -F 999 -o "$OUT/$tag.perf.data" -- \
      "$BIN" "$IN/$f.isyntax" --threads $t --dicom "$d" > "$OUT/$tag.log" 2>&1
    perf report -i "$OUT/$tag.perf.data" --stdio --no-children --sort symbol 2>/dev/null \
      | grep -v '^#' | grep -v '^$' | head -60 > "$OUT/$tag.report.txt"
    perf report -i "$OUT/$tag.perf.data" --stdio --no-children --sort dso 2>/dev/null \
      | grep -v '^#' | grep -v '^$' | head -10 > "$OUT/$tag.dso.txt"
    rm -rf "$d"          # DICOM output not needed, only timing
  done
done
echo "PERF DONE $OUT"
