# Choose frames to dump for the embedding-level omission check, from the per-frame audit CSVs.
# Usage: python3 -I omission_embed_sample.py CSV_DIR OUT_DIR [N_PER_GROUP]   (numpy; repo .venv)
# Per slide (layer 0): OM = omittable glass frames (range <= 16), KG = kept frames that are glass-like (tissue fraction <= 0.01, range > 16),
# PAIR = (kept tissue frame with tissue fraction > 0.3, right neighbour omittable); both frames of each pair are dumped.
import sys, os, json, numpy as np
cd, od = sys.argv[1], sys.argv[2]; N = int(sys.argv[3]) if len(sys.argv) > 3 else 120
SLIDES = ['1ada7212-4ee0-45f1-80e4-c57f997cd648', '23912d8e-8984-4b5f-9a93-a642ddb04578', '64a65013-7118-479f-bbf8-6b9d813b0d75', '6694a300-cc95-4eb5-80f3-6ace266a0185',
          '1e54c5e4-3cc4-42d4-a507-9db39011b7e5', '53966165-0503-4aaf-9903-bb1b59d1dd8f', '68b89728-0c29-44f0-b434-985f0e609fec', '85cdb6df-e2e7-44d9-bc32-1f3eecff80cd', '2', '6', '7', 'PAS']
rng = np.random.default_rng(12345); os.makedirs(od, exist_ok=True)
for s in SLIDES:
    L = open(f'{cd}/{s}.csv').read().splitlines(); h = L[0].split(',')[:-1]; c = {n: i for i, n in enumerate(h)}
    A = np.array([[float(x) for x in l.split(',')[:-1]] for l in L[1:]]); A = A[A[:, 0] == 0]
    ty, tx = A[:, c['ty']].astype(int), A[:, c['tx']].astype(int); f = np.maximum(A[:, c['qfA']], A[:, c['qfB']]); om = A[:, c['range']] <= 16
    idx = {(a, b): i for i, (a, b) in enumerate(zip(ty, tx))}
    OM = rng.permutation(np.where(om)[0])[:N]; KG = rng.permutation(np.where(~om & (f <= 0.01))[0])[:N]
    cand = [i for i in np.where(~om & (f > 0.3))[0] if idx.get((ty[i], tx[i] + 1)) is not None and om[idx[(ty[i], tx[i] + 1)]]]
    PA = [(int(i), idx[(ty[i], tx[i] + 1)]) for i in rng.permutation(cand)[:N]]
    sel = {'OM': [[int(ty[i]), int(tx[i]), float(A[i, c['pmR']]), float(A[i, c['pmG']]), float(A[i, c['pmB']])] for i in OM], 'KG': [[int(ty[i]), int(tx[i])] for i in KG],
           'PAIR': [[int(ty[a]), int(tx[a]), int(ty[b]), int(tx[b]), float(A[b, c['pmR']]), float(A[b, c['pmG']]), float(A[b, c['pmB']])] for a, b in PA]}
    json.dump(sel, open(f'{od}/{s}.json', 'w'))
    fr = {(int(ty[i]), int(tx[i])) for i in list(OM) + list(KG)} | {(int(ty[a]), int(tx[a])) for a, b in PA} | {(int(ty[b]), int(tx[b])) for a, b in PA}
    open(f'{od}/{s}.list', 'w').write(''.join(f'0 {a} {b}\n' for a, b in sorted(fr)))
    print(s[:12], 'OM', len(OM), 'KG', len(KG), 'PAIR', len(PA), 'frames', len(fr))
