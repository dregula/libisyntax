# Analysis of glass_coeff_stats.c output: finest-scale stored coefficients of glass-only, tissue and empty tiles. Read-only.
#   .venv/bin/python3 -B -I tools/glass_noise/analyze_glass_coeffs.py <csv> [label]
import sys, numpy as np
a = np.loadtxt(sys.argv[1], delimiter=',', ndmin=2); label = sys.argv[2] if len(sys.argv) > 2 else sys.argv[1]
tx, ty, allz, meanY, flt = a[:, 0], a[:, 1], a[:, 2], a[:, 3], a[:, 4]; B = a[:, 5:].reshape(len(a), 3, 3, 7)      # tile, colour Y/Co/Cg, band HL/LH/HH, bins
NC = 128 * 128; cn = ['Y', 'Co', 'Cg']; bn = ['HL', 'LH', 'HH']; edges = ['1', '2', '3', '4', '5-8', '9-16', '>16']
nonempty = allz == 0; glass_thr = np.percentile(meanY[nonempty & (flt == 0)], 50) - 6 if (nonempty & (flt == 0)).any() else 235
cls = {'empty (all blocks empty)': allz == 1, 'glass (no pixel < 210, blocks present)': nonempty & (flt == 0) & (meanY >= glass_thr), 'tissue (> 50 % of pixels < 210)': nonempty & (flt > 0.5)}
print('== %s: %d tiles; nonempty %d; median glass luma %.1f' % (label, len(a), nonempty.sum(), np.median(meanY[nonempty & (flt == 0)]) if (nonempty & (flt == 0)).any() else float('nan')))
for name, m in cls.items():
    if m.sum() == 0: print('  %-42s 0 tiles' % name); continue
    tot = B[m].sum(0); n = m.sum() * NC            # (colour, band, bin) summed over the tiles
    print('  %-42s %d tiles' % (name, m.sum()))
    print('    nonzero fraction of coefficients, finest scale  ' + '   '.join('%s %s %.4f%%' % (cn[c], bn[b], 100 * tot[c, b].sum() / n) for c in range(3) for b in (2,) ))
    for c in range(1):
        for b in range(3): print('    Y %s: nonzero %.4f%%  by |c|: %s' % (bn[b], 100 * tot[c, b].sum() / n, '  '.join('%s:%d' % (e, v) for e, v in zip(edges, tot[c, b].astype(int)))))
    print('    chroma (Co,Cg all bands) nonzero %.5f%%' % (100 * tot[1:].sum() / (n * 6)))
# does the fraction of non-zero Y detail coefficients in glass vary across the slide (tile position)? 4 x 4 quadrants of the grid
m = cls['glass (no pixel < 210, blocks present)  '.strip()] if False else cls['glass (no pixel < 210, blocks present)']
if m.sum() > 100:
    ny = B[m][:, 0].sum((1, 2)) / (3 * NC); gx, gy = tx[m], ty[m]; qx = np.minimum(((gx - tx.min()) / (np.ptp(tx) + 1) * 4).astype(int), 3); qy = np.minimum(((gy - ty.min()) / (np.ptp(ty) + 1) * 4).astype(int), 3)
    print('  Y detail non-zero fraction (%%) in glass tiles by 4 x 4 grid position (row = y):')
    for r in range(4): print('    ' + '  '.join(('%6.3f' % (100 * ny[(qx == q) & (qy == r)].mean())) if ((qx == q) & (qy == r)).any() else '   n/a' for q in range(4)))
    print('  distribution over glass tiles of Y non-zero fraction (%%): p50 %.3f  p90 %.3f  p99 %.3f  max %.3f' % tuple(100 * np.percentile(ny, [50, 90, 99, 100])))
