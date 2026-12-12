#!/bin/bash
# End-to-end HTJ2K timing: isyntax_strip_transcode_htj2k --htj2k (no DICOM output) with --roundtrip sampling, per file; compare with <file>_base.log (EBCOT).
set -u
ROOT=$(cd "$(dirname "$0")/../../.." && pwd); BIN=$ROOT/libisyntax/build-ssse3/isyntax_strip_transcode_htj2k
OUT=$1; shift; FILES=${@:-1 5 PAS 10 3 8}; mkdir -p "$OUT"
for f in $FILES; do echo "== $f htj2k $(date +%T)"; "$BIN" "$ROOT/example_ISYNTAX_files/$f.isyntax" --htj2k --threads 16 --verify-every 200 --roundtrip > "$OUT/${f}_htj2k.log" 2>&1; done
