# Held-out test of the per-(colour, scale) max|H| envelope reject rule for the omission test.
# Usage: python3 -I omission_envelope_test.py AUDIT_DIR [S]   (numpy; use the repo .venv)
# Fit set: files 1 3 4 5 (envelope = largest max|H| per colour and scale offset j=0..4 seen in ANY omittable frame, strict range <= S).
# Test set: every other CSV in AUDIT_DIR. A rule is safe only if it wrongly rejects 0 omittable frames.
# Rule A (existing): prefilter max|H| <= 3S over all colours/scales.  Rule B: A and every (colour,scale) max|H| <= envelope + margin.
import sys, glob, os, numpy as np
d = sys.argv[1]; S = int(sys.argv[2]) if len(sys.argv) > 2 else 16
FIT = ['1', '3', '4', '5']
def load(path):
    L = open(path).read().splitlines(); hdr = L[0].split(',')[:-1]; col = {n: i for i, n in enumerate(hdr)}; M0 = len(hdr)
    A = np.array([[float(x) for x in l.split(',')[:-1]] + [float(x) for x in l.split(',')[-1].split()] for l in L[1:]])
    return A, col, A[:, M0:M0 + 18].reshape(-1, 3, 6)[:, :, :5]
D = {}
for p in sorted(glob.glob(f'{d}/*.csv')):
    n = os.path.basename(p)[:-4]
    try: A, col, m = load(p)
    except Exception as e: print('skip', n, e); continue
    if len(A) == 0: print('empty', n); continue
    D[n] = (A, col, m)
env = np.max([m[A[:, col['range']] <= S].max(0) for n, (A, col, m) in D.items() if n in FIT], axis=0)
print(f'S = {S}. Envelope fitted on {FIT} (rows Y, Co, Cg; columns scale offset j = 0..4):'); print(env.astype(int))
def evaluate(n, margin):
    A, col, m = D[n]; om = A[:, col['range']] <= S; pre = A[:, col['pre']] == 1; rej = (m > env[None] + margin).reshape(len(A), -1).any(1)
    passB = pre & ~rej; wasted = pre & ~om
    return dict(frames=len(A), omittable=int(om.sum()), decodesA=int(pre.sum()), decodesB=int(passB.sum()), wasted=int(wasted.sum()), avoided=int((wasted & rej).sum()), wrong=int((om & rej).sum()),
                maxover=int(max(0, (m[om] - env[None]).max())))
for margin in (0, 2, 4, 8, 20):
    print(f'\n=== margin +{margin} on every envelope entry ===')
    print(f'{"file":40s} {"frames":>7s} {"omittable":>9s} {"decodes A":>9s} {"decodes B":>9s} {"saved %":>7s} {"wrong rej":>9s} {"max H over env":>14s}')
    tot = dict(decodesA=0, decodesB=0, wrong=0, omittable=0)
    for n in D:
        r = evaluate(n, margin); tag = 'fit ' if n in FIT else 'test'
        print(f'{tag} {n[:36]:36s} {r["frames"]:7d} {r["omittable"]:9d} {r["decodesA"]:9d} {r["decodesB"]:9d} {100*(1-r["decodesB"]/max(1,r["decodesA"])):7.1f} {r["wrong"]:9d} {r["maxover"]:14d}')
        if n not in FIT:
            for k in tot: tot[k] += r[k]
    print(f'TEST TOTAL: omittable {tot["omittable"]}, pixel decodes {tot["decodesA"]} -> {tot["decodesB"]} ({100*(1-tot["decodesB"]/max(1,tot["decodesA"])):.1f} % fewer), omittable frames wrongly rejected: {tot["wrong"]}')
