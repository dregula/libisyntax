# Granular error report: C-decoder tiles (scalar and SIMD builds) versus the Philips SDK's lossless LZW TIFF levels. READ-ONLY on all inputs.
#   .venv/bin/python3 -B -I tools/v1_analysis/stage_error_report.py --scalar-run <run folder, meson-default> --floor-run <run folder, meson-ssse3>
#                     --tiff-dir <dir with PAS_level{2,3,5}_LZW_cache1G_.tiff> --out <output dir> [--stem PAS]
# Run folders come from tools/v1_analysis/run_c_tiles.sh (tiles/L<level>_x<tx>_y<ty>.png, RUN.txt records the build).
# Comparisons (E = first minus second, per colour channel, in 8-bit levels):
#   scalar_vs_sdk  : scalar truncating '/2' build  - SDK TIFF
#   floor_vs_sdk   : SIMD floor '>>1' build        - SDK TIFF
#   floor_vs_scalar: the two builds against each other (no SDK involved)
# Metrics: share of identical pixels, signed error histogram (-3..+3 and tails), mean error (bias), max |E|, entropy of the error
# H(E) (empirical, bits per channel sample and bits per pixel for the joint RGB error), mutual information I(ref;ours) per channel,
# CIE76 delta E on the differing pixels, per tile share of identical pixels, split by level and tile class. See docs/Shannon_Information_Metrics_Claude.md.
# The tile offset inside the TIFF (the SDK crops the padding) is found per level by searching a window around 765/2^L - 0 and taking the modal best match.
import argparse, csv, glob, os, re, sys, time
import numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
CMP = [('scalar_vs_sdk', 'scalar', 'sdk'), ('floor_vs_sdk', 'floor', 'sdk'), ('floor_vs_scalar', 'floor', 'scalar')]
EST = {5: 23, 3: 96, 2: 191}            # padding estimate at level L (765 / 2^L); the real offset is searched around it
CH = 'RGB'; ED = np.arange(-3, 4)       # histogram bins -3..+3; tails kept separately

def entropy(counts):
    p = counts[counts > 0].astype(np.float64); p /= p.sum(); return float(-(p * np.log2(p)).sum())

def mutual_info(x, y):                  # x, y uint8 arrays
    j = np.bincount(x.astype(np.int64) * 256 + y, minlength=65536).astype(np.float64)
    return entropy(j.sum(1)) + entropy(j.sum(0)) - entropy(j)

def lab(rgb):                           # sRGB uint8 (n,3) -> CIELAB D65
    c = rgb.astype(np.float64) / 255.0; c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    M = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]])
    xyz = c @ M.T / np.array([0.95047, 1.0, 1.08883]); f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    return np.stack([116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])], 1)

def tile_class(sdk):                    # from the SDK tile itself
    rng = (sdk.reshape(-1, 3).max(1).astype(int) - sdk.reshape(-1, 3).min(1)).max()
    lo = sdk.reshape(-1, 3).min(1); tissue = float((lo < 200).mean())
    allrng = int((sdk.reshape(-1, 3).max(0).astype(int) - sdk.reshape(-1, 3).min(0)).max())
    return 'glass' if allrng <= 16 else ('tissue' if tissue > 0.5 else 'edge')

def tiles_of(run):
    d = {}
    for p in glob.glob(os.path.join(run, 'tiles', 'L*_x*_y*.png')):
        L, x, y = map(int, re.match(r'L(\d+)_x(\d+)_y(\d+)\.png', os.path.basename(p)).groups()); d[(L, x, y)] = p
    return d

def runinfo(run):
    t = open(os.path.join(run, 'RUN.txt')).read().split('\n'); return ' | '.join(l for l in t[:4] if l)

def load(p): return np.array(Image.open(p).convert('RGB'))

def find_offset(T, L, tiles_scalar, n=12, win=30):
    """modal (dy, dx) of the best exact match of scalar tiles inside the TIFF level, searched in +-win px around the padding estimate."""
    votes = {}; est = EST[L]
    cand = [k for k in sorted(tiles_scalar) if k[0] == L]
    for (_, tx, ty) in cand[:: max(1, len(cand) // n)][:n]:
        P = load(tiles_scalar[(L, tx, ty)]); best = None
        for dy in range(-win, win + 1):
            for dx in range(-win, win + 1):
                y0 = ty * 256 - est + dy; x0 = tx * 256 - est + dx
                if y0 < 0 or x0 < 0 or y0 + 256 > T.shape[0] or x0 + 256 > T.shape[1]: continue
                s = float((T[y0:y0 + 256, x0:x0 + 256] == P).all(-1).mean())
                if best is None or s > best[0]: best = (s, dy, dx)
        if best and best[0] > 0.2: votes[(best[1], best[2])] = votes.get((best[1], best[2]), 0) + 1
    if not votes: raise SystemExit('no consistent tile offset found at level %d' % L)
    return max(votes, key=votes.get), votes

def bar_chart(path, title, series, labels, ylog=True, w=900, h=420):
    """series: list of (name, counts array); grouped bars over `labels`. matplotlib (Agg) from the repo .venv."""
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(w / 100, h / 100), dpi=110); n = len(series); x = np.arange(len(labels)); bw = 0.8 / n
    cols = ['#c82828', '#1e8c32', '#2846c8']
    for j, (nm, c) in enumerate(series): ax.bar(x + (j - (n - 1) / 2) * bw, np.asarray(c, float), bw, label=nm, color=cols[j % 3])
    if ylog: ax.set_yscale('log')
    ax.set_xticks(x); ax.set_xticklabels(labels); ax.set_title(title, fontsize=10); ax.legend(); ax.grid(axis='y', alpha=0.3)
    fig.tight_layout(); fig.savefig(path); plt.close(fig)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--scalar-run', required=True); ap.add_argument('--floor-run', required=True)
    ap.add_argument('--tiff-dir', required=True); ap.add_argument('--out', required=True); ap.add_argument('--stem', default='PAS')
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    ts, tf = tiles_of(a.scalar_run), tiles_of(a.floor_run); keys = sorted(set(ts) & set(tf))
    log = open(os.path.join(a.out, 'RUN_REPORT.txt'), 'w')
    def say(s): print(s, flush=True); log.write(s + '\n')
    say('stage_error_report.py, %s' % time.strftime('%Y-%m-%dT%H:%M:%S'))
    say('scalar build run: ' + runinfo(a.scalar_run)); say('floor  build run: ' + runinfo(a.floor_run)); say('tiff dir: %s stem %s' % (a.tiff_dir, a.stem))
    acc = {}      # (cmp, level, class) -> dict
    per_tile = []
    hist_all = {}  # (cmp, level) -> counts (3, 9) ; bins -3..3 plus < -3 and > 3
    for L in sorted({k[0] for k in keys}):
        f = os.path.join(a.tiff_dir, '%s_level%d_LZW_cache1G_.tiff' % (a.stem, L))
        if not os.path.exists(f): say('level %d: TIFF missing, skipped' % L); continue
        t0 = time.time(); T = np.array(Image.open(f).convert('RGB')); say('level %d: TIFF %dx%d loaded in %.0f s' % (L, T.shape[1], T.shape[0], time.time() - t0))
        (dy, dx), votes = find_offset(T, L, ts); say('level %d: offset (dy,dx) = (%+d,%+d) vs estimate -%d, votes %s' % (L, dy, dx, EST[L], votes))
        for (_, tx, ty) in [k for k in keys if k[0] == L]:
            y0 = ty * 256 - EST[L] + dy; x0 = tx * 256 - EST[L] + dx
            if y0 < 0 or x0 < 0 or y0 + 256 > T.shape[0] or x0 + 256 > T.shape[1]: continue
            img = {'sdk': T[y0:y0 + 256, x0:x0 + 256], 'scalar': load(ts[(L, tx, ty)]), 'floor': load(tf[(L, tx, ty)])}
            cls = tile_class(img['sdk']); chroma = float((np.abs(img['sdk'][..., 0].astype(int) - img['sdk'][..., 2]) > 0).mean())
            row = {'level': L, 'tx': tx, 'ty': ty, 'class': cls, 'chroma_active': round(chroma, 4)}
            for name, p, q in CMP:
                e = img[p].astype(np.int16) - img[q].astype(np.int16)
                row[name + '_identical'] = round(float((e == 0).all(-1).mean()), 5)
                for key in ((name, L, cls), (name, L, 'all'), (name, 0, cls), (name, 0, 'all')):
                    g = acc.setdefault(key, {'n': 0, 'ident': 0, 'sum': np.zeros(3), 'max': np.zeros(3), 'hist': np.zeros((3, 9), np.int64), 'dE_sum': 0.0, 'dE_max': 0.0, 'dE_n': 0,
                                             'mi_x': [[], [], []], 'tiles': 0, 'joint': {}})
                    g['n'] += e.shape[0] * e.shape[1]; g['tiles'] += 1; g['ident'] += int((e == 0).all(-1).sum()); g['sum'] += e.reshape(-1, 3).sum(0)
                    g['max'] = np.maximum(g['max'], np.abs(e).reshape(-1, 3).max(0))
                    for c in range(3):
                        ec = e[..., c].ravel(); idx = np.clip(ec, -4, 4) + 4          # 0 = '< -3' ... 8 = '> 3'
                        g['hist'][c] += np.bincount(idx, minlength=9)
                    jr = np.abs(e).reshape(-1, 3).max(1)                              # joint error vector entropy: keep a dict of vector counts (clipped to +-4)
                    ev = (np.clip(e.reshape(-1, 3), -4, 4) + 4).astype(np.int32); code = ev[:, 0] * 81 + ev[:, 1] * 9 + ev[:, 2]
                    for cval, cnt in zip(*np.unique(code, return_counts=True)): g['joint'][int(cval)] = g['joint'].get(int(cval), 0) + int(cnt)
                    diff = (e != 0).any(-1).ravel()
                    if diff.any():
                        A = lab(img[p].reshape(-1, 3)[diff]); Bq = lab(img[q].reshape(-1, 3)[diff]); de = np.sqrt(((A - Bq) ** 2).sum(1))
                        g['dE_sum'] += float(de.sum()); g['dE_max'] = max(g['dE_max'], float(de.max())); g['dE_n'] += int(diff.sum())
                    for c in range(3):                                                 # mutual information accumulates joint (ref, ours) counts per channel
                        jj = g.setdefault('mi', [np.zeros(65536, np.int64) for _ in range(3)])
                        jj[c] += np.bincount(img[q][..., c].ravel().astype(np.int64) * 256 + img[p][..., c].ravel(), minlength=65536)
            per_tile.append(row)
        del T
    # ---- outputs
    with open(os.path.join(a.out, 'per_tile.csv'), 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(per_tile[0].keys())); w.writeheader(); w.writerows(per_tile)
    rows = []
    for (name, L, cls), g in sorted(acc.items()):
        n = g['n']; jc = np.array(list(g['joint'].values()), np.int64)
        r = {'comparison': name, 'level': 'all' if L == 0 else L, 'class': cls, 'tiles': g['tiles'], 'pixels': n, 'identical_pixels_pct': round(100 * g['ident'] / n, 3),
             'H_joint_bits_per_pixel': round(entropy(jc), 4)}
        for c in range(3):
            h = g['hist'][c]; r['H_%s_bits' % CH[c]] = round(entropy(h), 4); r['bias_%s' % CH[c]] = round(g['sum'][c] / n, 4); r['maxabs_%s' % CH[c]] = int(g['max'][c])
            r['identical_%s_pct' % CH[c]] = round(100 * h[4] / n, 3)
            jm = g['mi'][c].astype(np.float64).reshape(256, 256); r['I_ref_ours_%s_bits' % CH[c]] = round(entropy(jm.sum(1)) + entropy(jm.sum(0)) - entropy(jm.ravel()), 4)
            r['H_ref_%s_bits' % CH[c]] = round(entropy(jm.sum(1)), 4)
        r['dE76_mean_all_px'] = round(g['dE_sum'] / n, 4); r['dE76_max'] = round(g['dE_max'], 2); r['dE76_mean_differing_px'] = round(g['dE_sum'] / max(g['dE_n'], 1), 4)
        rows.append(r)
    with open(os.path.join(a.out, 'summary.csv'), 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    labels = ['<-3'] + [('%+d' % v) for v in ED] + ['>+3']
    hrows = []
    for (name, L, cls), g in sorted(acc.items()):
        if cls != 'all': continue
        for c in range(3):
            hrows.append([name, 'all' if L == 0 else L, CH[c]] + [int(v) for v in g['hist'][c]])
        bar_chart(os.path.join(a.out, 'hist_%s_level_%s.png' % (name, 'all' if L == 0 else L)),
                  '%s, level %s: signed error per channel (all sampled pixels, log y)' % (name, 'all' if L == 0 else L),
                  [(CH[c], g['hist'][c]) for c in range(3)], labels)
    with open(os.path.join(a.out, 'error_hist.csv'), 'w', newline='') as fh:
        w = csv.writer(fh); w.writerow(['comparison', 'level', 'channel'] + labels); w.writerows(hrows)
    for name, _, _ in CMP:                                                                    # per-tile share of identical pixels
        v = np.array([r[name + '_identical'] for r in per_tile]) * 100
        bins = np.histogram(v, bins=[0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 99.999, 100.001])[0]
        bar_chart(os.path.join(a.out, 'tiles_identical_%s.png' % name), '%s: number of tiles by share of identical pixels (%%)' % name, [('tiles', bins)],
                  ['<10', '10', '20', '30', '40', '50', '60', '70', '80', '90', '100'], ylog=False)
    say('\nsummary (all levels, all classes):')
    for r in rows:
        if r['level'] == 'all' and r['class'] == 'all':
            say('  %-16s tiles %d  identical %.3f%%  H(E) %.3f bits/px  bias RGB (%+.3f %+.3f %+.3f)  max|E| (%d %d %d)  dE76 mean %.3f' % (
                r['comparison'], r['tiles'], r['identical_pixels_pct'], r['H_joint_bits_per_pixel'], r['bias_R'], r['bias_G'], r['bias_B'], r['maxabs_R'], r['maxabs_G'], r['maxabs_B'], r['dE76_mean_all_px']))
    say('wrote ' + a.out)

if __name__ == '__main__':
    main()
