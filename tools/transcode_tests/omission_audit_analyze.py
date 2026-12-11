# Analyse the per-frame omission audit CSVs written by isyntax_strip_audit --audit-log (see build_omission_audit.sh).
# Usage: python3 -I omission_audit_analyze.py AUDIT_DIR [S]    (needs numpy; use the repo .venv)
import sys, numpy as np
d = sys.argv[1]; S = int(sys.argv[2]) if len(sys.argv) > 2 else 16
rows = {}
for f in ('1', '3', '4', '5'):
    try: L = open(f'{d}/{f}.csv').read().splitlines()
    except OSError: continue
    hdr = L[0].split(','); a = []
    for ln in L[1:]:
        p = ln.split(','); a.append([float(x) for x in p[:-1]] + [float(x) for x in p[-1].split()])
    rows[f] = np.array(a)                       # columns: 0..30 named in hdr, then 15 mxs (c-major, j 0..4)
col = {n: i for i, n in enumerate(hdr[:-1])}; M0 = len(hdr) - 1
def mxs(A): return A[:, M0:M0 + 18].reshape(-1, 3, 6)[:, :, :5]     # per colour, scale offsets j=0..4 (the scale-5+ column is used in section 3)
def mx5(A): return A[:, M0:M0 + 18].reshape(-1, 3, 6)[:, :, 5]    # sum over scales j>=5 up to the top of per-scale max|H| (-1: frame touches an array edge)
print(f'S = {S}; frames = interior layer-0/1 frames that are not exactly constant and not over missing tiles\n')
print('1. Prefilter (max|H| <= 3S, existing) and wasted pixel decodes')
for f, A in rows.items():
    for k in (0, 1):
        B = A[A[:, 0] == k]; om = B[:, col['range']] <= S; pre = B[:, col['pre']] == 1
        zero_h = (mxs(B).reshape(len(B), -1).max(1) == 0)
        print(f'  file {f} layer {k}: frames {len(B):6d}  prefilter-passed {pre.sum():6d}  omittable {om.sum():6d}  passed-but-not-omittable {(pre & ~om).sum():6d} '
              f'(of which all-H-zero, range>S [masked/edge-of-data]: {(pre & ~om & zero_h).sum()})  false rejects {(~pre & om).sum()}')
# envelope of max|H| per (colour, scale) over all omittable frames
allom = np.concatenate([A[A[:, col['range']] <= S] for A in rows.values()])
env = mxs(allom).max(0)
print('\n2. Empirical per-(colour,scale) envelope of max|H| over ALL omittable frames (rows Y,Co,Cg; cols scale offset j=0..4):'); print(env.astype(int))
print('   Tighter reject rule = any (colour,scale) exceeds its envelope. Wasted decodes it would avoid (hypothesis: envelope fitted on the same data):')
for f, A in rows.items():
    pre = A[:, col['pre']] == 1; om = A[:, col['range']] <= S
    rej = (mxs(A) > env[None]).reshape(len(A), -1).any(1)
    wasted = pre & ~om
    print(f'  file {f}: wasted {wasted.sum()}, avoided by envelope {(wasted & rej).sum()} ({100*(wasted & rej).sum()/max(1,wasted.sum()):.0f} %), omittable frames wrongly rejected {(om & rej).sum()} (must be 0)')
print('\n3. Rigorous L-inf upper bound (accept without pixel decode): range_c <= LLrange_c + 2*sum_j 3*max|H|_{c,j};  RGB: R,G,B ranges <= rY + rCg/2 + rCo/2 (+2 rounding)')
for f, A in rows.items():
    om = A[:, col['range']] <= S; m = mxs(A)
    x5 = mx5(A); ok = (x5 >= 0).all(1) & (A[:, col['tN']] > 0)
    r = {c: A[:, col[n]] + 2 * 3 * (m[:, c].sum(1) + x5[:, c]) for c, n in enumerate(('trY', 'trCo', 'trCg'))}
    bnd = r[0] + r[1] / 2 + r[2] / 2 + 2; bnd[~ok] = 1e9
    # note column order of mxs is c=0 Y,1 Co,2 Cg
    print(f'  file {f}: omittable {om.sum()}; accepted by bound <= S: {(bnd <= S).sum()}; median bound/true range on omittable (non-edge): {np.median(bnd[om & ok]/np.maximum(1, A[om & ok, col["range"]])):.1f}')
print('\n4. Fill colour: top-LL mean (converted to RGB) minus true pixel mean, omittable frames, per colour')
for f, A in rows.items():
    for k in (0, 1):
        B = A[(A[:, 0] == k) & (A[:, col['range']] <= S) & (A[:, col['tN']] > 0)]
        if not len(B): continue
        D = np.stack([B[:, col['tR']] - B[:, col['pmR']], B[:, col['tG']] - B[:, col['pmG']], B[:, col['tB']] - B[:, col['pmB']]], 1)
        print(f'  file {f} layer {k}: n {len(B):6d}  mean diff R,G,B {D.mean(0).round(2)}  |d|<=1: {(np.abs(D) <= 1).all(1).mean()*100:5.1f} %  |d|<=2: {(np.abs(D) <= 2).all(1).mean()*100:5.1f} %  max |d| {np.abs(D).max():.1f}  p99 {np.percentile(np.abs(D), 99):.1f}')
print('\n4b. Same, after subtracting a constant per (file, layer, channel) = the median difference (what a calibrated offset could remove)')
for f, A in rows.items():
    for k in (0, 1):
        B = A[(A[:, 0] == k) & (A[:, col['range']] <= S) & (A[:, col['tN']] > 0)]
        if not len(B): continue
        D = np.stack([B[:, col['tR']] - B[:, col['pmR']], B[:, col['tG']] - B[:, col['pmG']], B[:, col['tB']] - B[:, col['pmB']]], 1)
        med = np.median(D, 0); R = D - med
        print(f'  file {f} layer {k}: median offset R,G,B {med.round(2)}  residual |d|<=1: {(np.abs(R) <= 1).all(1).mean()*100:5.1f} %  |d|<=2: {(np.abs(R) <= 2).all(1).mean()*100:5.1f} %  p99 {np.percentile(np.abs(R), 99):.1f}  max {np.abs(R).max():.1f}')
