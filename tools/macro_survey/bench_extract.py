#!/usr/bin/env python3
"""Time two ways of extracting the MACROIMAGE from every top-level .isyntax in a folder.

  A) libisyntax : builddir/isyntax_example FILE macro OUT.jpg   (full isyntax_open: XML parse, seektable, ...)
  B) raw header : raw_macro.py FILE OUT.jpg                    (read XML only, base64-decode)
Per file the order is raw, lib, lib, raw (an A-B-B-A design) so that cold-cache (1st read from Box over
9p) and warm-cache (2nd read) are both measured for each method. The raw-method JPEG is kept in
OUTDIR/macro_raw/ (this is the set the stain survey uses, so all files get a macro even if libisyntax fails).
The libisyntax JPEG is compared byte-for-byte with the raw one and then deleted.
Resumable: files already in OUTDIR/timings.csv are skipped. Reads input only (never writes next to it).
Usage: bench_extract.py DPSBULK_DIR OUTDIR ISYNTAX_EXAMPLE_BINARY [LIB_TIMEOUT_S=300]
"""
import csv, glob, os, subprocess, sys, time, filecmp

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, 'raw_macro.py')
PY = sys.executable
import tempfile
SCRATCH = tempfile.mkdtemp(prefix='macro_bench_')   # local disk: keeps scratch files off Box/9p

def timed(cmd, timeout):
    t = time.perf_counter()
    try:
        r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout)
        ok = r.returncode == 0
    except subprocess.TimeoutExpired:
        ok = False
    return time.perf_counter() - t, ok

def main(src, out, exe, lib_timeout=300):
    os.makedirs(os.path.join(out, 'macro_raw'), exist_ok=True)
    tpath = os.path.join(out, 'timings.csv')
    done = set()
    if os.path.exists(tpath):
        rows = list(csv.DictReader(open(tpath)))
        keep = [r for r in rows if r['raw_ok'] == '1']          # redo rows whose raw extraction failed
        if len(keep) != len(rows):
            with open(tpath, 'w', newline='') as g:
                gw = csv.DictWriter(g, fieldnames=rows[0].keys()); gw.writeheader(); gw.writerows(keep)
        done = {r['file'] for r in keep}
    new = not os.path.exists(tpath)
    fh = open(tpath, 'a', newline=''); w = csv.writer(fh)
    cols = ['file', 'size_mb', 'raw_cold_s', 'lib_cold_s', 'lib_warm_s', 'raw_warm_s', 'raw_ok', 'lib_ok', 'jpeg_identical']
    if new: w.writerow(cols); fh.flush()
    files = sorted(glob.glob(os.path.join(src, '*.isyntax')))
    print('%d top-level .isyntax files in %s' % (len(files), src), flush=True)
    for i, f in enumerate(files, 1):
        name = os.path.basename(f)[:-8]
        if name in done: continue
        rawj = os.path.join(out, 'macro_raw', name + '.jpg')
        libj = os.path.join(SCRATCH, 'lib_scratch.jpg')
        if os.path.exists(libj): os.remove(libj)
        try:
            rc, rok = timed([PY, '-I', RAW, f, rawj], 600)
            if not rok or not os.path.exists(rawj) or os.path.getsize(rawj) == 0:   # Box cold-read stall: retry once
                rok = False
                rc2, rok = timed([PY, '-I', RAW, f, rawj], 600); rc += rc2
                rok = rok and os.path.exists(rawj) and os.path.getsize(rawj) > 0
            if not rok and os.path.exists(rawj): os.remove(rawj)
            lc, lok = timed([exe, f, 'macro', libj], lib_timeout)
            lw, lok2 = timed([exe, f, 'macro', libj], lib_timeout)
            rw, rok2 = timed([PY, '-I', RAW, f, os.path.join(SCRATCH, 'raw_warm.jpg')], 600)
            try:
                same = bool(lok2 and rok and filecmp.cmp(libj, rawj, shallow=False))
            except OSError:
                same = False
        except Exception as e:
            print('ERROR on %s: %r (continuing)' % (name[:8], e), flush=True)
            continue
        for p in (libj, os.path.join(SCRATCH, 'raw_warm.jpg')):
            if os.path.exists(p): os.remove(p)
        w.writerow([name, '%.0f' % (os.path.getsize(f) / 1e6), '%.3f' % rc, '%.3f' % lc, '%.3f' % lw, '%.3f' % rw,
                    int(rok and rok2), int(lok and lok2), int(bool(same))]); fh.flush()
        print('[%d/%d] %s raw %.2f/%.2f s  lib %.2f/%.2f s  lib_ok=%d identical=%d' % (i, len(files), name[:8], rc, rw, lc, lw, lok and lok2, bool(same)), flush=True)

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 300)
