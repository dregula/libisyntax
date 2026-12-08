#!/usr/bin/env bash
# Decode a list of tiles with the C decoder (isyntax_example) into a self-describing run folder. Read-only on the input.
# Unlike tools/run_c_decoder.sh it never extracts the label or macro image (they may carry patient information).
#   tools/v1_analysis/run_c_tiles.sh <meson-default|meson-ssse3> <file.isyntax> <tile_list.txt> [jobs=4]
#   tile_list.txt: one "level tile_x tile_y" per line.
# Output: $C_DECODER_OUTPUT (default ../c_decoder_output)/<timestamp>_<variant>_<file stem>/{RUN.txt,tiles/L<l>_x<x>_y<y>.png}
# Variants: meson-default = ./builddir (scalar truncating /2 YCoCg->RGB); meson-ssse3 = ./build-ssse3 (SIMD floor >>1).
set -euo pipefail
VARIANT="${1:?variant}"; FILE="$(readlink -f "${2:?file}")"; LIST="${3:?tile list}"; JOBS="${4:-4}"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OUTROOT="$(readlink -m "${C_DECODER_OUTPUT:-$REPO/../c_decoder_output}")"
case "$VARIANT" in
  meson-default) BUILD="$REPO/builddir";    FLAGS="meson release (-O3), no -march/-mssse3"; EXPECT="scalar truncating /2" ;;
  meson-ssse3)   BUILD="$REPO/build-ssse3"; FLAGS="meson release (-O3) -mssse3";            EXPECT="SIMD floor >>1" ;;
  *) echo "unknown variant $VARIANT" >&2; exit 1 ;;
esac
ninja -C "$BUILD" isyntax_example >/dev/null
EXAMPLE="$BUILD/isyntax_example"
RUN="$OUTROOT/$(date +%Y%m%d_%H%M%S)_${VARIANT}_$(basename "$FILE" .isyntax)"
mkdir -p "$RUN/tiles"
{
  echo "date:            $(date -Is)"
  echo "variant:         $VARIANT ($EXPECT)"
  echo "build flags:     $FLAGS"
  echo "git commit:      $(git -C "$REPO" rev-parse --short HEAD) (dirty src files: $(git -C "$REPO" status --short src | wc -l))"
  echo "input:           $FILE"
  echo "input size:      $(stat -c %s "$FILE") bytes, mtime $(stat -c %y "$FILE")"
  echo "example binary:  $EXAMPLE"
  echo "tile list:       $LIST ($(wc -l < "$LIST") tiles); label and macro deliberately not extracted"
} > "$RUN/RUN.txt"
export EXAMPLE FILE RUN
xargs -P "$JOBS" -L 1 bash -c '"$EXAMPLE" "$FILE" "$0" "$1" "$2" "$RUN/tiles/L$0_x$1_y$2.png" >/dev/null 2>&1 || echo "failed: $0 $1 $2" >> "$RUN/failed.txt"' < "$LIST"
echo "tiles written: $(ls "$RUN/tiles" | wc -l); failed: $( [ -f "$RUN/failed.txt" ] && wc -l < "$RUN/failed.txt" || echo 0 )" | tee -a "$RUN/RUN.txt"
echo "run folder: $RUN"
