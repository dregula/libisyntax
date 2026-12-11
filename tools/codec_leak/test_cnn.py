# Codec-leak experiment, Test A with a small CNN trained from scratch (plan section 4, detector 2).
#   ./venv/bin/python -I test_cnn.py [datadir=data] [steps=2000] [seeds=2]
# Pair (A, B): the same tile in both classes, random 64 x 64 crop at the same position in both, no early downsampling. Train on one slide, test on the other (both directions);
# test score = mean logit over 9 fixed crops per tile; AUC with bootstrap over 1024-px blocks. Control: shuffled training labels.
import sys, os, csv, glob, time, numpy as np, torch, torch.nn as nn
from sklearn.metrics import roc_auc_score

TISSUE = 0.5; datadir = sys.argv[1] if len(sys.argv) > 1 else 'data'; STEPS = int(sys.argv[2]) if len(sys.argv) > 2 else 2000; NSEED = int(sys.argv[3]) if len(sys.argv) > 3 else 2
SLIDES = sorted(os.listdir(datadir)); dev = 'cuda'; CROP = 64
PAIRS = [('V0_orig', v) for v in ['V1_Q2', 'V9_pipe_noshift', 'V10_pipe_shift5_3', 'V4_jpeg90_444', 'V6_jpeg90_420', 'V7_j2k_12to1', 'N2_gain2pct', 'N5_noise1']] + [('V1_Q2', 'V9_pipe_noshift'), ('V1_Q2', 'V10_pipe_shift5_3')]
def crops(slide): return sorted(glob.glob(os.path.join(datadir, slide, 'crop*')))
def load(slide, variant):
    X, G = [], []
    for cdir in crops(slide):
        rows = list(csv.DictReader(open(os.path.join(cdir, 'tiles.csv')))); keep = [i for i, r in enumerate(rows) if float(r['tissue']) > TISSUE]
        if not keep: continue
        a = np.load(os.path.join(cdir, variant + '.npy'), mmap_mode='r'); X.append(np.stack([np.asarray(a[i]) for i in keep])); G += ['%s/%d/%d' % (os.path.basename(cdir), int(rows[i]['y']) // 1024, int(rows[i]['x']) // 1024) for i in keep]
    return torch.from_numpy(np.concatenate(X)).to(dev).permute(0, 3, 1, 2).contiguous(), np.array(G)       # uint8, (N, 3, 224, 224), on the GPU
def block(i, o, s): return [nn.Conv2d(i, o, 3, s, 1, bias=False), nn.BatchNorm2d(o), nn.ReLU(inplace=True)]
def net(): return nn.Sequential(*block(3, 32, 1), *block(32, 32, 1), *block(32, 64, 2), *block(64, 64, 1), *block(64, 128, 2), *block(128, 128, 2), nn.AdaptiveAvgPool2d(1), nn.Flatten(), nn.Linear(128, 1)).to(dev)
def prep(x): return x.float() / 255.0 - 0.5
def train(TA, TB, seed, shuffle):
    torch.manual_seed(seed); m = net(); opt = torch.optim.AdamW(m.parameters(), 2e-3, weight_decay=1e-4); sched = torch.optim.lr_scheduler.OneCycleLR(opt, 4e-3, total_steps=STEPS); n = TA.shape[0]; g = torch.Generator(device='cpu').manual_seed(seed)
    for step in range(STEPS):
        i = torch.randint(0, n, (64,), generator=g).to(dev); y0, x0 = [int(v) for v in torch.randint(0, 224 - CROP + 1, (2,), generator=g)]
        a = TA[i][:, :, y0:y0 + CROP, x0:x0 + CROP]; b = TB[i][:, :, y0:y0 + CROP, x0:x0 + CROP]; x = prep(torch.cat([a, b])); y = torch.cat([torch.zeros(64), torch.ones(64)]).to(dev)
        if shuffle: y = y[torch.randperm(128, generator=g).to(dev)]
        loss = nn.functional.binary_cross_entropy_with_logits(m(x).squeeze(1), y); opt.zero_grad(); loss.backward(); opt.step(); sched.step()
    return m
@torch.no_grad()
def score(m, T):
    m.eval(); out = torch.zeros(T.shape[0], device=dev); pos = [0, 80, 160]
    for y0 in pos:
        for x0 in pos:
            for s in range(0, T.shape[0], 256): out[s:s + 256] += m(prep(T[s:s + 256, :, y0:y0 + CROP, x0:x0 + CROP])).squeeze(1) / 9
    return out.cpu().numpy()
def boot(y, s, g, n=1000):
    rng = np.random.default_rng(0); ug = np.unique(g); mem = {u: np.where(g == u)[0] for u in ug}; out = []
    for _ in range(n):
        idx = np.concatenate([mem[u] for u in rng.choice(ug, len(ug))]); yy = y[idx]
        if yy.min() != yy.max(): out.append(roc_auc_score(yy, s[idx]))
    return np.percentile(out, [2.5, 97.5])
rows = []; cache = {}
def get(slide, v):
    if (slide, v) not in cache:
        if len(cache) > 8: cache.clear()
        cache[(slide, v)] = load(slide, v)
    return cache[(slide, v)]
print('CNN detector | steps', STEPS, '| seeds', NSEED, '| train/test on different slides')
print('%-36s %-7s %6s  %-17s' % ('pair', 'dir', 'AUC', '95% CI (blocks)'), flush=True)
for item in PAIRS + [('V0_orig', 'V1_Q2', 'shuf')]:
    A, B = item[0], item[1]; shuf = len(item) == 3
    for tr, te in ((SLIDES[1], SLIDES[0]), (SLIDES[0], SLIDES[1])):
        t0 = time.time(); TA, _ = get(tr, A); TB, _ = get(tr, B); EA, g = get(te, A); EB, _ = get(te, B); sc = np.zeros(2 * len(g))
        for seed in range(NSEED):
            m = train(TA, TB, seed, shuf); sc += np.r_[score(m, EA), score(m, EB)] / NSEED
        ye = np.r_[np.zeros(len(g)), np.ones(len(g))]; auc = roc_auc_score(ye, sc); ci = boot(ye, sc, np.r_[g, g]); d = 'S2>S10' if te == SLIDES[0] else 'S10>S2'
        print('%-36s %-7s %6.3f  [%.3f, %.3f]   (%.0fs)' % (('%s vs %s%s' % (A, B, ' [SHUFFLED]' if shuf else ''))[:36], d, auc, ci[0], ci[1], time.time() - t0), flush=True)
        rows.append(dict(A=A, B=B, shuffled=shuf, direction=d, auc=auc, ci_lo=ci[0], ci_hi=ci[1]))
with open('results_test_cnn.csv', 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
