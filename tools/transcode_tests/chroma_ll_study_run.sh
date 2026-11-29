#!/bin/bash
# Stage 1 of the --chroma-ll-shift study: for each slide of LIST (name<TAB>size) stage the input from DpsBulk (top level only),
# transcode it twice with the baseline binary (shift 0,0 and 5,3; the order alternates per slide, the first 3 slides run an extra reversed pair
# for a timing-noise estimate), keep logs and the DICOM files under OUT/<guid>/{base,shift}. Run alone on the machine (timing).
set -u
ROOT=/home/regula/source/dregula; SRC=$ROOT/DpsBulk; OUT=$ROOT/c_decoder_output/chroma_ll_study; BIN=$ROOT/libisyntax/build-ssse3/isyntax_strip_transcode
KB=${KB:-5}; KR=${KR:-3}; LIST=$1; mkdir -p $OUT; i=0
while IFS=$'\t' read n sz; do
  g=${n%.isyntax}; d=$OUT/$g; mkdir -p $d/base $d/shift; cp "$SRC/$n" $d/$n.part && mv $d/$n.part $d/$n
  if [ $((i%2)) = 0 ]; then order="base shift"; else order="shift base"; fi
  [ $i -lt 3 ] && order="$order $(echo $order | awk '{print $2, $1}')"      # ABBA / BAAB for the first three
  r=0
  for v in $order; do
    r=$((r+1)); if [ $v = base ]; then args="--chroma-ll-shift 0,0"; else args="--chroma-ll-shift $KB,$KR"; fi
    if [ $r -le 2 ]; then od=$d/$v; else od=$d/rep_$v; mkdir -p $od; fi
    $BIN $d/$n --threads 16 $args --dicom $od > $d/$v.run$r.log 2>&1 || echo "FAIL $g $v"
    echo "$(date +%T) $g $v run$r $(grep -h '^  wall' $d/$v.run$r.log | cut -c1-40)"
  done
  rm -f $d/$n; i=$((i+1))
done < $LIST
echo "stage 1 finished"
