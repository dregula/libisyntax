#!/usr/bin/env python3
"""Summarise timings.csv from bench_extract.py."""
import csv, sys, statistics as st
R = list(csv.DictReader(open(sys.argv[1])))
f = lambda k, rows=R: [float(r[k]) for r in rows]
def line(n, v): return '%-22s n=%3d  mean %7.2f  median %7.2f  max %7.2f s' % (n, len(v), st.mean(v), st.median(v), max(v)) if v else n + ' none'
print('files timed: %d   raw ok: %d   libisyntax ok: %d   JPEG byte-identical: %d' % (len(R), sum(int(r['raw_ok']) for r in R), sum(int(r['lib_ok']) for r in R), sum(int(r['jpeg_identical']) for r in R)))
for k in ('raw_cold_s', 'raw_warm_s', 'lib_cold_s', 'lib_warm_s'): print(line(k, f(k)))
ok = [r for r in R if int(r['lib_ok'])]
if ok:
    print('speed-up raw vs lib, cold (median of per-file ratios): %.1fx' % st.median(float(r['lib_cold_s']) / max(float(r['raw_cold_s']), 1e-6) for r in ok))
    print('speed-up raw vs lib, warm (median of per-file ratios): %.1fx' % st.median(float(r['lib_warm_s']) / max(float(r['raw_warm_s']), 1e-6) for r in ok))
print('libisyntax failures: ' + ', '.join(r['file'][:8] for r in R if not int(r['lib_ok'])))
print('raw failures: ' + ', '.join(r['file'][:8] for r in R if not int(r['raw_ok'])))
