#!/bin/bash
# Dump the sampled frames (raw RGB) with the audit copy of the transcoder. Usage: run_omission_embed_dump.sh CSV_DIR OUT_DIR
ROOT=/home/regula/source/dregula; CD=$1; OD=$2
cd $ROOT
for s in $(ls $OD/*.list | xargs -n1 basename | sed 's/.list//'); do
  mkdir -p $OD/frames_$s
  libisyntax/build-ssse3/isyntax_strip_audit example_ISYNTAX_files/$s.isyntax --threads 16 --no-encode --layers 0-0 --audit --audit-log /dev/null --dump-list $OD/$s.list $OD/frames_$s > $OD/dump_$s.log 2>&1
  echo "$s $(ls $OD/frames_$s | wc -l) frames dumped"
done
echo DUMP DONE
