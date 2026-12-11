# Codec-leak experiment, Test C (scale of codec drift). Plan section 6.
#   ./venv/bin/python -I test_c.py [datadir=data]
# For every variant X: DINOv2 embedding drift (1 - cosine similarity of the CLS embedding of the same tile, V0 against X), mean over tissue tiles, bootstrap over 1024-px blocks,
# plus rms error and Delta E76 (sRGB assumption) from pixels on a fixed random sample of tiles. Output: results_test_c.csv and a table sorted by drift.
import sys, os, csv, glob, numpy as np
sys.path.insert(0, '/home/regula/source/dregula/libisyntax/tools/v1_analysis')
import encode_uncompressed_q2 as q2

TISSUE = 0.5; datadir = sys.argv[1] if len(sys.argv) > 1 else 'data'; SLIDES = sorted(os.listdir(datadir)); NPIX_TILES = 12
def crops(slide): return sorted(glob.glob(os.path.join(datadir, slide, 'crop*')))
def tissue(cdir):
    rows = list(csv.DictReader(open(os.path.join(cdir, 'tiles.csv')))); keep = [i for i, r in enumerate(rows) if float(r['tissue']) > TISSUE]; return rows, keep
def variants(): return sorted(os.path.basename(p)[len('feat_dino_'):-4] for p in glob.glob(os.path.join(datadir, SLIDES[0], 'crop0', 'feat_dino_*.npy')))
def boot(x, g, n=1000, seed=0):
    rng = np.random.default_rng(seed); ug = np.unique(g); mem = {u: np.where(g == u)[0] for u in ug}; out = []
    for _ in range(n): out.append(x[np.concatenate([mem[u] for u in rng.choice(ug, len(ug))])].mean())
    return np.percentile(out, [2.5, 97.5])
rows = []
for slide in SLIDES:
    base = {}; grp = []
    for cdir in crops(slide):
        r, keep = tissue(cdir); base[cdir] = np.load(os.path.join(cdir, 'feat_dino_V0_orig.npy'))[:, :768]
        grp += ['%s/%d/%d' % (os.path.basename(cdir), int(r[i]['y']) // 1024, int(r[i]['x']) // 1024) for i in keep]
    grp = np.array(grp)
    for v in variants():
        if v == 'V0_orig': continue
        d = []; rms2 = []; des = []
        for cdir in crops(slide):
            a = base[cdir]; b = np.load(os.path.join(cdir, 'feat_dino_%s.npy' % v))[:, :768]
            d.append(1 - (a * b).sum(1) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1)))
            r, keep = tissue(cdir)
            if not keep: continue
            sel = np.random.default_rng(7).choice(len(keep), min(NPIX_TILES, len(keep)), replace=False)
            o = np.load(os.path.join(cdir, 'V0_orig.npy'), mmap_mode='r'); x = np.load(os.path.join(cdir, v + '.npy'), mmap_mode='r')
            oo = np.stack([np.asarray(o[keep[i]]) for i in sel]); xx = np.stack([np.asarray(x[keep[i]]) for i in sel]); rms2.append(((xx.astype(np.float64) - oo) ** 2).mean()); des.append(q2.de76_sample(xx, oo, n=100000)[0])
        d = np.concatenate(d); ci = boot(d, grp)
        rows.append(dict(slide=slide, variant=v, drift=float(d.mean()), ci_lo=float(ci[0]), ci_hi=float(ci[1]), drift_p99=float(np.percentile(d, 99)), rms=float(np.sqrt(np.mean(rms2))), dE76=float(np.mean(des)), n_tiles=len(d)))
with open('results_test_c.csv', 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
for slide in SLIDES:
    print('\n== %s  (DINOv2-base, CLS; drift = mean 1 - cosine; sentinel in the literature 0.01)' % slide)
    print('%-22s %10s %-21s %9s %6s %6s' % ('variant', 'drift', '95% CI (blocks)', 'p99', 'rms', 'dE76'))
    for r in sorted((r for r in rows if r['slide'] == slide), key=lambda r: r['drift']):
        print('%-22s %10.5f [%.5f, %.5f] %9.5f %6.2f %6.2f' % (r['variant'], r['drift'], r['ci_lo'], r['ci_hi'], r['drift_p99'], r['rms'], r['dE76']))
