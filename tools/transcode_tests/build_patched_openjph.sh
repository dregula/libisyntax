#!/usr/bin/env bash
# Clone OpenJPH 0.26.0 into ext/ (git-ignored), apply patches/openjph-0.26.0-coefficient-input.patch, build a static library in ext/openjph-build.
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; cd "$REPO/ext"
[ -d openjph-0.26.0 ] || git clone --depth 1 --branch 0.26.0 https://github.com/aous72/OpenJPH.git openjph-0.26.0
(cd openjph-0.26.0 && { git apply --check "$REPO/patches/openjph-0.26.0-coefficient-input.patch" 2>/dev/null && git apply "$REPO/patches/openjph-0.26.0-coefficient-input.patch" || echo "patch already applied or not applicable"; })
mkdir -p openjph-build && cd openjph-build
cmake ../openjph-0.26.0 -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DOJPH_BUILD_EXECUTABLES=OFF -DOJPH_BUILD_TESTS=OFF > cmake.log
make -j"${JOBS:-4}"
