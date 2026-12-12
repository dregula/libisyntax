#!/usr/bin/env bash
# Needs the patched OpenJPH (ext/openjph-0.26.0 + patches/openjph-0.26.0-coefficient-input.patch, built by build_patched_openjph.sh), NOT the system libopenjph.
# Build tools/transcode_tests/htj2k_compare.cpp -> build-ssse3/htj2k_compare (patched OpenJPEG from ext/, system libopenjph-dev).
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; SRC="$REPO/ext/openjpeg-2.5.4"; BLD="$REPO/ext/openjpeg-build"
g++ -std=c++17 -O2 -Wall -pthread -o "$REPO/build-ssse3/htj2k_compare" "$REPO/tools/transcode_tests/htj2k_compare.cpp" \
    -I"$REPO/ext/openjph-0.26.0/src/core" -I"$SRC/src/lib/openjp2" -I"$BLD/src/lib/openjp2" "$BLD/bin/libopenjp2.a" "$REPO/ext/openjph-build/src/core/libopenjph.a" -lm
echo "built $REPO/build-ssse3/htj2k_compare"
