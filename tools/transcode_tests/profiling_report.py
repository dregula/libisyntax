#!/usr/bin/env python3
"""Summarise the logs of tier1_tune_batch.sh, omit_off_batch.sh and htj2k_pipeline_batch.sh into REPORT.md. Usage: profiling_report.py OUTDIR"""
import re, sys, glob, os
d = sys.argv[1]
def parse(p):
    t = open(p, errors='replace').read()
    m = re.search(r'wall ([\d.]+) s; thread-seconds: plan [\d.]+, block decode \(wall in phase\) ([\d.]+), builder ([\d.]+), pixel path ([\d.]+), omission pixel test ([\d.]+), fast path ([\d.]+), Tier-1 ([\d.]+)', t)
    b = re.search(r'coded bytes ([\d.]+) MB', t); f = re.search(r'frames (\d+) \(interior.*?omitted (\d+) .*?encoded (\d+)', t)
    rt = re.search(r'Tier-1 round trip: (\d+) checked, (\d+) bad', t)
    if not (m and b): return None
    w, dec, bu, px, om, fp, t1 = map(float, m.groups())
    return dict(wall=w, dec=dec, build=bu, pixel=px, omit=om, fast=fp, t1=t1, total=dec+bu+px+om+fp+t1, mb=float(b.group(1)), frames=int(f.group(1)) if f else 0, omitted=int(f.group(2)) if f else 0, rt=(rt.groups() if rt else None))
files = sorted({os.path.basename(p).split('_')[0] for p in glob.glob(d + '/*_base.log')}, key=lambda x: (not x.isdigit(), int(x) if x.isdigit() else 0, x))
cfgs = [('base', ''), ('bypass', ''), ('c128x32', ''), ('omitoff', ''), ('htj2k', ''), ('htj2k_omitoff', '')]
out = ['# Profiling report (generated)\n', 'Per file and configuration: wall s (16 threads) / Tier-1 thread-s / total thread-s (sum of phases) / coded MB. base = production (OpenJPEG EBCOT, 64x64, omission S=16); bypass = cblk_sty 1; c128x32 = 128x32 blocks; omitoff = no omission; htj2k = patched OpenJPH HTJ2K (RPCL, .202); htj2k_omitoff = HTJ2K with no omission (omission pixel test skipped).\n']
out.append('| file | ' + ' | '.join(c for c, _ in cfgs) + ' |'); out.append('|---|' + '---|' * len(cfgs))
agg = {c: [0, 0, 0, 0] for c, _ in cfgs}; rows = {}
for f in files:
    cells = []
    for c, _ in cfgs:
        p = f'{d}/{f}_{c}.log'; r = parse(p) if os.path.exists(p) else None; rows[(f, c)] = r
        if r:
            cells.append(f"{r['wall']:.0f} / {r['t1']:.0f} / {r['total']:.0f} / {r['mb']:.0f}")
            if rows.get((f, 'base')) and (c == 'base' or True):
                for i, k in enumerate(('wall', 't1', 'total', 'mb')): agg[c][i] += r[k]
        else: cells.append('-')
    out.append(f'| {f} | ' + ' | '.join(cells) + ' |')
b = agg['base']
out.append('\n## Totals over files with a base log, relative to base (only files where that configuration also ran count in its row; compare per file above when sets differ)\n')
out.append('| config | wall | Tier-1 thread-s | total thread-s | coded MB |'); out.append('|---|---|---|---|---|')
for c, _ in cfgs:
    a = agg[c]; ok = [f for f in files if rows.get((f, c)) and rows.get((f, 'base'))]
    if not ok: continue
    bb = [sum(rows[(f, 'base')][k] for f in ok) for k in ('wall', 't1', 'total', 'mb')]; aa = [sum(rows[(f, c)][k] for f in ok) for k in ('wall', 't1', 'total', 'mb')]
    out.append(f'| {c} ({len(ok)} files) | ' + ' | '.join(f'{x:.0f} ({x / y:.2f}x)' for x, y in zip(aa, bb)) + ' |')
out.append('\n## HTJ2K with and without omission (files where both ran; relative to htj2k with omission)\n')
ok = [f for f in files if rows.get((f, 'htj2k')) and rows.get((f, 'htj2k_omitoff'))]
if ok:
    out.append('| file | wall | Tier-1 | omission test thread-s | total thread-s | coded MB |'); out.append('|---|---|---|---|---|---|')
    for f in ok + ['ALL']:
        sel = ok if f == 'ALL' else [f]
        a = {k: sum(rows[(g, 'htj2k')][k] for g in sel) for k in ('wall', 't1', 'omit', 'total', 'mb')}; b = {k: sum(rows[(g, 'htj2k_omitoff')][k] for g in sel) for k in ('wall', 't1', 'omit', 'total', 'mb')}
        out.append(f'| {f} | ' + ' | '.join(f"{a[k]:.0f} -> {b[k]:.0f} ({b[k] / max(a[k], 1e-9):.2f}x)" for k in ('wall', 't1', 'omit', 'total', 'mb')) + ' |')
out.append('\n## Round-trip checks (HTJ2K)\n')
for f in files:
    for c in ('htj2k', 'htj2k_omitoff'):
        r = rows.get((f, c))
        if r: out.append(f'- {f} {c}: Tier-1 round trip checked/bad = {r["rt"]}')
open(d + '/REPORT.md', 'w').write('\n'.join(out) + '\n'); print('\n'.join(out))
