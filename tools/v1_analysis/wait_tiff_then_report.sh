#!/usr/bin/env bash
# Wait until one of the given TIFF files is a complete, readable uncompressed BigTIFF (24108 x 23260 x 3), then write a tag report next to it and
# open it in SlideScape (Windows exe, as the slidescape() function in ~/.bashrc does). Meant to run unattended overnight (no prompts needed).
#   tools/v1_analysis/wait_tiff_then_report.sh <report_file> <tiff1> [<tiff2> ...]
# Read-only on the TIFFs. Stops the other downloads (pkill -x curl) once a valid file is found.
#   Environment: EXPECT_H, EXPECT_W (default 24108, 23260), MIN_BYTES (default 1682256240 = H*W*3), LAUNCH=0 to skip the SlideScape launch.
set -u
REPORT="${1:?report file}"; shift
EXPECT_H="${EXPECT_H:-24108}"; EXPECT_W="${EXPECT_W:-23260}"; MIN_BYTES="${MIN_BYTES:-1682256240}"; LAUNCH="${LAUNCH:-1}"; export EXPECT_H EXPECT_W
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; PY="$REPO/.venv/bin/python3"
check='
import os, sys, tifffile
try:
    with tifffile.TiffFile(sys.argv[1]) as t:
        p = t.pages[0]
        h, w = int(os.environ["EXPECT_H"]), int(os.environ["EXPECT_W"])
        ok = p.shape in ((h, w, 3), (w, h, 3)) and p.compression.name == "NONE"      # either orientation, in case the record lists width and height the other way round
        print("OK" if ok else "BAD shape %s comp %s" % (p.shape, p.compression.name))
except Exception as e:
    print("NOTYET", type(e).__name__)
'
echo "$(date -Is) watcher started for: $*" > "$REPORT.log"
while true; do
  for f in "$@"; do
    [ -f "$f" ] || continue
    [ "$(stat -c %s "$f")" -ge "$MIN_BYTES" ] || continue
    r="$("$PY" -I -c "$check" "$f" 2>&1 | tail -1)"
    if [ "$r" = "OK" ]; then
      echo "$(date -Is) valid file: $f ($(stat -c %s "$f") bytes)" >> "$REPORT.log"
      pkill -x curl 2>/dev/null
      "$PY" -I - "$f" > "$REPORT" 2>&1 <<'EOF'
import sys, tifffile
p = sys.argv[1]
with tifffile.TiffFile(p) as t:
    print('file', p); print('bigtiff', t.is_bigtiff, 'pages', len(t.pages), 'series', len(t.series))
    for i, pg in enumerate(t.pages[:8]):
        print(i, pg.shape, pg.dtype, 'compression', pg.compression.name, 'photometric', pg.photometric.name, 'planar', pg.planarconfig.name, 'tile', pg.tile, 'rowsperstrip', pg.rowsperstrip, 'bits', pg.bitspersample)
    pg = t.pages[0]
    for tg in pg.tags.values():
        v = str(tg.value)
        print('TAG', tg.name, v[:400])
    xr, yr = pg.tags.get('XResolution'), pg.tags.get('YResolution'); ru = pg.tags.get('ResolutionUnit')
    if xr is not None:
        n, d = xr.value; unit = ru.value.name if ru is not None else 'NONE'
        print('X resolution', n / d, unit)
        if unit == 'CENTIMETER': print('pixel size um (x) = %.4f' % (10000.0 / (n / d)))
        if unit == 'INCH': print('pixel size um (x) = %.4f' % (25400.0 / (n / d)))
    print('ICC profile tag present:', 'InterColorProfile' in pg.tags)
EOF
      echo "$(date -Is) tag report written to $REPORT" >> "$REPORT.log"
      EXE="/mnt/c/Program Files/slidescape/slidescape.exe"
      if [ "$LAUNCH" != "1" ]; then
        echo "$(date -Is) SlideScape launch skipped (LAUNCH=$LAUNCH)" >> "$REPORT.log"
      elif [ -x "$EXE" ]; then
        nohup "$EXE" "$(wslpath -w "$f")" > "$REPORT.slidescape.log" 2>&1 &
        echo "$(date -Is) launched SlideScape on $f (pid $!)" >> "$REPORT.log"
      else
        echo "$(date -Is) SlideScape exe not found" >> "$REPORT.log"
      fi
      exit 0
    fi
    echo "$(date -Is) $f: $r size $(stat -c %s "$f")" >> "$REPORT.log"
  done
  sleep 120
done
