#!/bin/bash
# Wait for the codec-leak Test D batch (results_norm_*/DONE), then run the omission audit (with QC stand-in metrics) on 20 slides and the QC consistency analysis.
# Reads example_ISYNTAX_files only; writes to c_decoder_output/omission_qc_<timestamp>/.
ROOT=/home/regula/source/dregula
until ls $ROOT/codec_leak/results_norm_*/DONE > /dev/null 2>&1; do sleep 30; done
OUT=$ROOT/c_decoder_output/omission_qc_$(date +%Y%m%d_%H%M%S); mkdir -p $OUT
{ echo "build: build-ssse3 audit copy isyntax_strip_audit (strip_transcoder_audit.cpp), commit $(git -C $ROOT/libisyntax rev-parse --short HEAD) + uncommitted audit copy"; date; } > $OUT/RUN.txt
cd $ROOT
for f in 1 3 4 5 2 6 7 8 11 12 13 PAS 1ada7212-4ee0-45f1-80e4-c57f997cd648 23912d8e-8984-4b5f-9a93-a642ddb04578 64a65013-7118-479f-bbf8-6b9d813b0d75 6694a300-cc95-4eb5-80f3-6ace266a0185 1e54c5e4-3cc4-42d4-a507-9db39011b7e5 53966165-0503-4aaf-9903-bb1b59d1dd8f 68b89728-0c29-44f0-b434-985f0e609fec 85cdb6df-e2e7-44d9-bc32-1f3eecff80cd; do
  /usr/bin/time -f "$f wall %e s" libisyntax/build-ssse3/isyntax_strip_audit example_ISYNTAX_files/$f.isyntax --threads 16 --no-encode --layers 0-1 --audit --audit-log $OUT/$f.csv > $OUT/$f.log 2> $OUT/$f.time
done
libisyntax/.venv/bin/python3 -I libisyntax/tools/transcode_tests/omission_qc_consistency.py $OUT > $OUT/qc_report.txt 2>&1
echo "QC DONE $OUT"
