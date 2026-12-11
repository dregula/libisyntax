# Codec-leak experiment, Test A (detectability). Plan: libisyntax/docs/Codec_Leak_Experiment_Plan_Claude.md section 4.
#   ./venv/bin/python -I test_a.py classical|dino [datadir=data] [seeds=3]
# For each variant pair (A, B) the SAME tiles appear in both classes, so image content cannot separate them; only the codec can. Train on one slide, test on the other
# (both directions). Bootstrap over 1024-px blocks of the test slide (resampling groups, not tiles). Controls: shuffled training labels, and the pair V0 against V0.
import sys, os, csv, glob, json, numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.metrics import roc_auc_score

TISSUE = 0.5
kind = sys.argv[1]; datadir = sys.argv[2] if len(sys.argv) > 2 else 'data'; nseed = int(sys.argv[3]) if len(sys.argv) > 3 else 3
SLIDES = sorted(os.listdir(datadir))
def load(slide, variant):
    X, G = [], []
    for cdir in sorted(glob.glob(os.path.join(datadir, slide, 'crop*'))):
        rows = list(csv.DictReader(open(os.path.join(cdir, 'tiles.csv')))); keep = [i for i, r in enumerate(rows) if float(r['tissue']) > TISSUE]
        f = np.load(os.path.join(cdir, 'feat_%s_%s.npy' % (kind, variant))); assert len(f) == len(keep)
        X.append(f); G += ['%s/%d/%d' % (os.path.basename(cdir), int(rows[i]['y']) // 1024, int(rows[i]['x']) // 1024) for i in keep]
    return np.concatenate(X), np.array(G)
def model(seed):
    return HistGradientBoostingClassifier(max_iter=200, random_state=seed) if kind == 'classical' else make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=3000))
def boot_auc(y, s, g, n=1000, seed=0):
    rng = np.random.default_rng(seed); ug = np.unique(g); members = {u: np.where(g == u)[0] for u in ug}; out = []
    for _ in range(n):
        idx = np.concatenate([members[u] for u in rng.choice(ug, len(ug))]); yy = y[idx]
        if yy.min() != yy.max(): out.append(roc_auc_score(yy, s[idx]))
    return np.percentile(out, [2.5, 97.5])
def run(tr, te, A, B, shuffle=False):
    XA, _ = load(tr, A); XB, _ = load(tr, B); Xt = np.concatenate([XA, XB]); yt = np.r_[np.zeros(len(XA)), np.ones(len(XB))]
    TA, g = load(te, A); TB, _ = load(te, B); Xe = np.concatenate([TA, TB]); ye = np.r_[np.zeros(len(TA)), np.ones(len(TB))]; ge = np.r_[g, g]; aucs = []; sc = np.zeros(len(ye))
    for seed in range(nseed):
        yy = np.random.default_rng(100 + seed).permutation(yt) if shuffle else yt; m = model(seed).fit(Xt, yy); s = m.predict_proba(Xe)[:, 1]; aucs.append(roc_auc_score(ye, s)); sc += s / nseed
    ci = boot_auc(ye, sc, ge); acc = 0.5 * (float((sc[ye == 0] < 0.5).mean()) + float((sc[ye == 1] >= 0.5).mean())); return float(np.mean(aucs)), float(np.std(aucs)), ci, acc
variants = sorted(os.path.basename(p)[len('feat_%s_' % kind):-4] for p in glob.glob(os.path.join(datadir, SLIDES[0], 'crop0', 'feat_%s_*.npy' % kind)))
pairs = [('V0_orig', v) for v in variants if v != 'V0_orig'] + [('V1_Q2', 'V9_pipe_noshift'), ('V1_Q2', 'V10_pipe_shift5_3'), ('V9_pipe_noshift', 'V10_pipe_shift5_3')]
rows = []
print('detector:', kind, '| slides', SLIDES, '| seeds', nseed)
print('%-34s %-8s %6s %6s  %-15s %7s' % ('pair (A vs B)', 'direction', 'AUC', 'sd', '95% CI (blocks)', 'bal.acc'))
for item in pairs + [('V0_orig', 'V1_Q2', True)]:
    A, B = item[0], item[1]; shuf = len(item) == 3
    for tr, te in ((SLIDES[1], SLIDES[0]), (SLIDES[0], SLIDES[1])):
        auc, sd, ci, acc = run(tr, te, A, B, shuf); name = '%s vs %s%s' % (A, B, ' [SHUFFLED]' if shuf else '')
        print('%-34s %-8s %6.3f %6.3f  [%.3f, %.3f] %7.3f' % (name[:34], 'S2>S10' if te == SLIDES[0] else 'S10>S2', auc, sd, ci[0], ci[1], acc), flush=True)
        rows.append(dict(detector=kind, A=A, B=B, shuffled=shuf, train=tr, test=te, auc=auc, sd=sd, ci_lo=ci[0], ci_hi=ci[1], bal_acc=acc))
with open('results_test_a_%s.csv' % kind, 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
