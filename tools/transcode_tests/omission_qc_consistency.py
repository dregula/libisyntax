# QC / tissue-mask consistency of tile omission, from the per-frame audit CSVs (isyntax_strip_audit --audit --audit-log).
# Usage: python3 -I omission_qc_consistency.py AUDIT_DIR [S]   (numpy; repo .venv)
# The transcoded slide = the original with every omittable frame (strict RGB range <= S) replaced by its flat mean colour; all other frames are exact
# (chroma-shift and Q2 effects are not part of this test). QC stand-ins (NOT HistoQC): tissue tile = fraction of pixels with saturation > 25 or gray < 190 above theta;
# blur QC = Laplacian variance of gray on tissue tiles, "blurry" below the original slide's 10th percentile; flat omitted tiles get variance 0 and tissue fraction from their fill colour.
import sys, glob, os, numpy as np
d = sys.argv[1]; S = int(sys.argv[2]) if len(sys.argv) > 2 else 16
THETA = (0.01, 0.05, 0.20)
def load(path):
    L = open(path).read().splitlines(); hdr = L[0].split(',')[:-1]; col = {n: i for i, n in enumerate(hdr)}
    A = np.array([[float(x) for x in l.split(',')[:-1]] for l in L[1:]]); return A, col
def fill_tissue(R, G, B): g = 0.299 * R + 0.587 * G + 0.114 * B; return ((np.maximum(np.maximum(R, G), B) - np.minimum(np.minimum(R, G), B)) > 25) | (g < 190)
tot = {}
print(f'S = {S}. Per slide and layer: kept = not omitted. tissue-flips = omitted tiles that the original mask calls tissue (tissue tiles lost); blurry+ = change of the slide blurry-tile share (percentage points).')
print(f'{"slide":38s} {"k":>1s} {"tiles":>7s} {"omitted":>7s} {"tissue(.05)":>11s} {"flips .01/.05/.20":>18s} {"pix area lost %":>15s} {"blurry+ pp":>10s} {"kept":>6s} {"isolated":>8s} {"isol. glass":>11s}')
for p in sorted(glob.glob(f'{d}/*.csv')):
    n = os.path.basename(p)[:-4]
    try: A, col = load(p)
    except Exception: continue
    if len(A) == 0 or 'qvl' not in col: continue
    for k in (0, 1):
        B = A[A[:, 0] == k]
        if len(B) < 100: continue
        om = B[:, col['range']] <= S; ty = B[:, col['ty']].astype(int); tx = B[:, col['tx']].astype(int)
        f = np.maximum(B[:, col['qfA']], B[:, col['qfB']]); vl = B[:, col['qvl']]
        flat_tissue = fill_tissue(B[:, col['pmR']], B[:, col['pmG']], B[:, col['pmB']])          # does the flat fill itself look like tissue (1) or glass (0)
        row = []
        t_orig = {th: f > th for th in THETA}
        flips = []
        for th in THETA:
            after = np.where(om, flat_tissue.astype(float) > th, t_orig[th]); flips.append(int((t_orig[th] & ~after).sum()))
        t05 = t_orig[0.05]; tau = np.percentile(vl[t05], 10) if t05.sum() > 20 else np.nan
        b0 = (t05 & (vl < tau)).sum() / max(1, t05.sum())
        after05 = np.where(om, flat_tissue, t05); vl_after = np.where(om, 0.0, vl); b1 = (after05 & (vl_after < tau)).sum() / max(1, after05.sum())
        area_orig = (f * 1.0).sum(); area_lost = (f[om] * (~flat_tissue[om])).sum()
        # spatial: grid of kept tiles (frames not logged = constant/white/absent count as omitted)
        grid = np.zeros((ty.max() + 3, tx.max() + 3), bool); grid[ty + 1, tx + 1] = ~om                 # True = kept (encoded in full)
        iso = 0; isoglass = 0
        for y, x, kept_glass in zip(ty[~om], tx[~om], (f[~om] <= 0.01)):
            nb = grid[y:y + 3, x:x + 3].sum() - 1
            if nb == 0: iso += 1; isoglass += int(kept_glass)
        print(f'{n[:38]:38s} {k:1d} {len(B):7d} {om.sum():7d} {t05.sum():11d} {flips[0]:5d}/{flips[1]:5d}/{flips[2]:5d} {100*area_lost/max(1e-9,area_orig):15.3f} {100*(b1-b0):10.2f} {(~om).sum():6d} {iso:8d} {isoglass:11d}')
        for key, v in (('tiles', len(B)), ('omitted', om.sum()), ('tissue', t05.sum()), ('f1', flips[0]), ('f5', flips[1]), ('f20', flips[2]), ('kept', (~om).sum()), ('iso', iso), ('isoglass', isoglass)): tot[(k, key)] = tot.get((k, key), 0) + int(v)
for k in (0, 1):
    if (k, 'tiles') not in tot: continue
    g = lambda key: tot[(k, key)]
    print(f'\nTOTAL layer {k}: tiles {g("tiles")}, omitted {g("omitted")} ({100*g("omitted")/g("tiles"):.1f} %), original tissue tiles (theta .05) {g("tissue")}; tissue tiles flipped to non-tissue by omission: '
          f'{g("f1")} / {g("f5")} / {g("f20")} (theta .01 / .05 / .20); kept tiles {g("kept")}, of which isolated (all 8 neighbours omitted or absent) {g("iso")} ({100*g("iso")/max(1,g("kept")):.1f} %), isolated and glass-like {g("isoglass")}')
