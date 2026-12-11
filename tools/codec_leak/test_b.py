# Codec-leak experiment, Test B phase 1 (shortcut). Plan section 5.
#   ./venv/bin/python -I test_b.py classical|dino [datadir=data] [seeds=5]
# Task: haematoxylin density of the ORIGINAL tile (median split per slide), a label with no connection to the codec. Training tiles are rendered with the codec X when
# (label high) with probability rho and with the original V0 otherwise (rho = codec/label correlation). Test: aligned (rho 0.99), neutral (0.5), reversed (0.01), all-V0, all-X.
# A model that uses the codec instead of the stain loses accuracy on 'reversed'. Reliance = acc(aligned) - acc(reversed); CI by bootstrap over 1024-px blocks.
import sys, os, csv, glob, numpy as np
from skimage.color import rgb2hed
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline

TISSUE = 0.5; kind = sys.argv[1]; datadir = sys.argv[2] if len(sys.argv) > 2 else 'data'; nseed = int(sys.argv[3]) if len(sys.argv) > 3 else 5
SLIDES = sorted(os.listdir(datadir)); CODECS = ['V1_Q2', 'V9_pipe_noshift', 'V10_pipe_shift5_3', 'V4_jpeg90_444']; RHOS = [0.5, 0.9, 0.99]
def crops(slide): return sorted(glob.glob(os.path.join(datadir, slide, 'crop*')))
def haem(slide, variant):
    """per-tissue-tile mean haematoxylin density (skimage rgb2hed channel 0), computed from the pixels of `variant`."""
    out = []
    for cdir in crops(slide):
        rows = list(csv.DictReader(open(os.path.join(cdir, 'tiles.csv')))); keep = [i for i, r in enumerate(rows) if float(r['tissue']) > TISSUE]
        if not keep: continue
        a = np.load(os.path.join(cdir, variant + '.npy'), mmap_mode='r'); out += [float(rgb2hed(np.asarray(a[i]))[..., 0].mean()) for i in keep]
    return np.array(out)
def feats(slide, variant):
    X, G = [], []
    for cdir in crops(slide):
        rows = list(csv.DictReader(open(os.path.join(cdir, 'tiles.csv')))); keep = [i for i, r in enumerate(rows) if float(r['tissue']) > TISSUE]
        if not keep: continue
        X.append(np.load(os.path.join(cdir, 'feat_%s_%s.npy' % (kind, variant)))); G += ['%s/%d/%d' % (os.path.basename(cdir), int(rows[i]['y']) // 1024, int(rows[i]['x']) // 1024) for i in keep]
    return np.concatenate(X), np.array(G)
def model(seed): return HistGradientBoostingClassifier(max_iter=200, random_state=seed) if kind == 'classical' else make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=3000))
def render(F0, FX, y, rho, rng):
    """feature rows after choosing, per tile, the codec: matched with probability rho (high label -> X, low -> V0), else the opposite."""
    matched = rng.random(len(y)) < rho; useX = np.where(matched, y == 1, y == 0); return np.where(useX[:, None], FX, F0)
def boot_mean(x, g, n=1000, seed=0):
    rng = np.random.default_rng(seed); ug = np.unique(g); mem = {u: np.where(g == u)[0] for u in ug}
    return np.percentile([x[np.concatenate([mem[u] for u in rng.choice(ug, len(ug))])].mean() for _ in range(n)], [2.5, 97.5])
H = {s: haem(s, 'V0_orig') for s in SLIDES}; Y = {s: (H[s] > np.median(H[s])).astype(int) for s in SLIDES}
print('detector:', kind, '| label: haematoxylin density of the original tile, median split per slide | seeds', nseed)
print('label stability (fraction of tiles whose label would flip if computed from the codec output, same threshold):')
for X in CODECS:
    print('  %-20s' % X, '  '.join('%s %.3f' % (s[-8:], float(((haem(s, X) > np.median(H[s])).astype(int) != Y[s]).mean())) for s in SLIDES), flush=True)
rows = []
print('\n%-19s %-7s %5s | %7s %7s %8s %7s %7s | %-6s %-17s' % ('codec X', 'dir', 'rho', 'aligned', 'neutral', 'reversed', 'allV0', 'allX', 'gap', '95% CI (blocks)'))
for X in CODECS:
    for tr, te in ((SLIDES[1], SLIDES[0]), (SLIDES[0], SLIDES[1])):
        F0tr, _ = feats(tr, 'V0_orig'); FXtr, _ = feats(tr, X); F0te, gte = feats(te, 'V0_orig'); FXte, _ = feats(te, X); ytr, yte = Y[tr], Y[te]
        for rho in RHOS:
            ca = np.zeros(len(yte)); cr = np.zeros(len(yte)); cn = np.zeros(len(yte)); c0 = np.zeros(len(yte)); cx = np.zeros(len(yte))
            for seed in range(nseed):
                rng = np.random.default_rng(1000 * seed + int(rho * 100)); m = model(seed).fit(render(F0tr, FXtr, ytr, rho, rng), ytr)
                for rt, acc in ((0.99, ca), (0.01, cr), (0.5, cn)): acc += (m.predict(render(F0te, FXte, yte, rt, rng)) == yte) / nseed
                c0 += (m.predict(F0te) == yte) / nseed; cx += (m.predict(FXte) == yte) / nseed
            gap = ca - cr; ci = boot_mean(gap, gte); d = 'S2>S10' if te == SLIDES[0] else 'S10>S2'
            print('%-19s %-7s %5.2f | %7.3f %7.3f %8.3f %7.3f %7.3f | %+6.3f [%+.3f, %+.3f]' % (X, d, rho, ca.mean(), cn.mean(), cr.mean(), c0.mean(), cx.mean(), gap.mean(), ci[0], ci[1]), flush=True)
            rows.append(dict(detector=kind, codec=X, direction=d, rho=rho, acc_aligned=ca.mean(), acc_neutral=cn.mean(), acc_reversed=cr.mean(), acc_allV0=c0.mean(), acc_allX=cx.mean(), gap=gap.mean(), ci_lo=ci[0], ci_hi=ci[1]))
with open('results_test_b_%s.csv' % kind, 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
