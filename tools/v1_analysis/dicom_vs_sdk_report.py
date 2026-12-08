# Error report of our transcoded DICOM layers (OpenJPEG-decoded RGB) versus the Philips SDK's lossless LZW TIFF levels. READ-ONLY on all inputs.
#   .venv/bin/python3 -B -I tools/v1_analysis/dicom_vs_sdk_report.py --variant NAME=<dir with PAS_L<k>.dcm> [--variant ...] --tiff-dir <dir> --out <dir>
#        [--layers 2,3,5] [--max-frames 240] [--stem PAS]
# The DICOM is YBR_RCT, JPEG 2000 5/3; Pillow (OpenJPEG) applies the inverse RCT, so the decoded frames are RGB. SDK levels are libisyntax levels (layer k = SDK level k).
# Alignment: normalised template matching of one tissue frame inside the TIFF (skimage), verified on five other frames. Frames not fully inside the TIFF are skipped.
# Pixels with |E| >= 32 in any channel are counted as outliers (wrapped or clamped values: the SDK wraps negative inverse values, our decode saturates) and left out of the
# histograms, bias and entropy. E = decoded DICOM minus SDK, per colour channel. Metrics as in stage_error_report.py (see docs/Shannon_Information_Metrics_Claude.md).
import argparse, csv, io, os, sys, time
import numpy as np, pydicom
from PIL import Image
import multiprocessing as mp
Image.MAX_IMAGE_PIXELS = None
CH = 'RGB'; CLIP = 12; OUTL = 32

def entropy(c):
    p = c[c > 0].astype(np.float64); p /= p.sum(); return float(-(p * np.log2(p)).sum())

def lab(rgb):
    c = rgb.astype(np.float64) / 255.0; c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    M = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]])
    xyz = c @ M.T / np.array([0.95047, 1.0, 1.08883]); f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    return np.stack([116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])], 1)

G = {}   # fork-shared state

def frame_rgb(layer, variant, i):
    return np.array(Image.open(io.BytesIO(G['frames'][(variant, layer)][i])).convert('RGB')).astype(np.int16)

def one(args):
    layer, variant, i, ox, oy = args
    cols = G['cols'][layer]; fx, fy = i % cols, i // cols; T = G['tiff'][layer]
    x0 = fx * 256 + ox; y0 = fy * 256 + oy
    if x0 < 0 or y0 < 0 or x0 + 256 > T.shape[1] or y0 + 256 > T.shape[0]: return None
    sdk = T[y0:y0 + 256, x0:x0 + 256].astype(np.int16); dec = frame_rgb(layer, variant, i)
    if int(dec.min()) == int(dec.max()) and (dec == dec[0, 0]).all(): kind = 'const'
    else: kind = None
    e = dec - sdk; out = (np.abs(e) >= OUTL).any(-1); ok = ~out
    rng = int((sdk.reshape(-1, 3).max(0).astype(int) - sdk.reshape(-1, 3).min(0)).max()); lo = sdk.reshape(-1, 3).min(1)
    cls = 'glass' if rng <= 16 else ('tissue' if float((lo < 200).mean()) > 0.5 else 'edge')
    h = np.zeros((3, 2 * CLIP + 1), np.int64)
    for c in range(3): h[c] = np.bincount(np.clip(e[..., c][ok], -CLIP, CLIP) + CLIP, minlength=2 * CLIP + 1)
    ev = (np.clip(e[ok], -CLIP, CLIP) + CLIP).astype(np.int32); code = ev[:, 0] * 625 + ev[:, 1] * 25 + ev[:, 2]
    u, cnt = np.unique(code, return_counts=True)
    d = (e[ok] != 0).any(-1); dE_sum = dE_max = 0.0
    if d.any():
        a = lab(dec[ok][d]); b = lab(sdk[ok][d]); de = np.sqrt(((a - b) ** 2).sum(1)); dE_sum = float(de.sum()); dE_max = float(de.max())
    return dict(layer=layer, variant=variant, i=i, fx=fx, fy=fy, cls=cls, n=int(ok.sum()), outliers=int(out.sum()), ident=int((e[ok] == 0).all(-1).sum()), hist=h,
                esum=e[ok].sum(0).astype(np.float64), esq=(e[ok].astype(np.float64) ** 2).sum(0), joint=(u, cnt), dE_sum=dE_sum, dE_max=dE_max)

def align(layer, variant, cols, rows):
    from skimage.feature import match_template
    T = G['tiff'][layer]; best = None
    cand = [(fx, fy) for fy in range(max(1, rows // 2 - 2), min(rows - 1, rows // 2 + 3)) for fx in range(max(1, cols // 2 - 2), min(cols - 1, cols // 2 + 3))]
    scored = []
    for fx, fy in cand:
        d = frame_rgb(layer, variant, fy * cols + fx); scored.append((float(d[..., 1].std()), fx, fy))
    scored.sort(reverse=True); res = []
    for _, fx, fy in scored[:6]:
        tpl = frame_rgb(layer, variant, fy * cols + fx)[..., 1].astype(np.float32)[16:240, 16:240]
        cx, cy = fx * 256, fy * 256; m = 300
        reg = G['tiff'][layer][max(0, cy - m):cy + 256 + m, max(0, cx - m):cx + 256 + m, 1].astype(np.float32)
        r = match_template(reg, tpl); py, px = np.unravel_index(np.argmax(r), r.shape)
        res.append((px + max(0, cx - m) - 16 - cx, py + max(0, cy - m) - 16 - cy, float(r.max())))
    offs = {}
    for ox, oy, s in res: offs[(ox, oy)] = offs.get((ox, oy), 0) + 1
    (ox, oy) = max(offs, key=offs.get); return ox, oy, offs, [round(s, 3) for _, _, s in res]

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--variant', action='append', required=True); ap.add_argument('--tiff-dir', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--layers', default='2,3,5'); ap.add_argument('--max-frames', type=int, default=240); ap.add_argument('--stem', default='PAS'); a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True); log = open(os.path.join(a.out, 'RUN_REPORT.txt'), 'w')
    def say(s): print(s, flush=True); log.write(s + '\n')
    say('dicom_vs_sdk_report.py %s' % time.strftime('%Y-%m-%dT%H:%M:%S'))
    variants = [v.split('=', 1) for v in a.variant]; layers = [int(x) for x in a.layers.split(',')]
    G['tiff'] = {}; G['frames'] = {}; G['cols'] = {}; rows_of = {}
    for L in layers:
        G['tiff'][L] = np.array(Image.open(os.path.join(a.tiff_dir, '%s_level%d_LZW_cache1G_.tiff' % (a.stem, L))).convert('RGB'))
        for name, d in variants:
            ds = pydicom.dcmread(os.path.join(d, '%s_L%d.dcm' % (a.stem, L))); nf = int(ds.NumberOfFrames)
            G['frames'][(name, L)] = list(pydicom.encaps.generate_frames(ds.PixelData, number_of_frames=nf)) if hasattr(pydicom.encaps, 'generate_frames') else list(pydicom.encaps.generate_pixel_data_frame(ds.PixelData, nf))
            G['cols'][L] = (int(ds.TotalPixelMatrixColumns) + 255) // 256; rows_of[L] = (int(ds.TotalPixelMatrixRows) + 255) // 256
        say('layer %d: TIFF %dx%d, DICOM %d x %d frames' % (L, G['tiff'][L].shape[1], G['tiff'][L].shape[0], G['cols'][L], rows_of[L]))
    results = {}; offs_of = {}
    for L in layers:
        ox, oy, votes, scores = align(L, variants[0][0], G['cols'][L], rows_of[L]); offs_of[L] = (ox, oy)
        say('layer %d: alignment (frame pixel 0 = TIFF fx*256%+d, fy*256%+d), votes %s, template scores %s' % (L, ox, oy, votes, scores))
    with mp.get_context('fork').Pool(8) as pool:
        for L in layers:
            ox, oy = offs_of[L]; nf = len(G['frames'][(variants[0][0], L)]); step = max(1, nf // a.max_frames); idx = list(range(0, nf, step))
            for name, _ in variants:
                r = [x for x in pool.map(one, [(L, name, i, ox, oy) for i in idx], chunksize=8) if x]; results[(name, L)] = r
                say('layer %d variant %s: %d of %d sampled frames inside the TIFF' % (L, name, len(r), len(idx)))
    labels = ['<-%d' % CLIP] + ['%+d' % v for v in range(-CLIP + 1, CLIP)] + ['>+%d' % CLIP]
    rows = []; pt = []
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    for name, _ in variants:
        for L in layers + [0]:
            for cls in ('all', 'glass', 'edge', 'tissue'):
                R = [x for l in (layers if L == 0 else [L]) for x in results.get((name, l), []) if cls == 'all' or x['cls'] == cls]
                if not R: continue
                n = sum(x['n'] for x in R); h = sum(x['hist'] for x in R); es = sum(x['esum'] for x in R); eq = sum(x['esq'] for x in R)
                joint = {}
                for x in R:
                    for c_, k_ in zip(*x['joint']): joint[int(c_)] = joint.get(int(c_), 0) + int(k_)
                rr = {'variant': name, 'layer': 'all' if L == 0 else L, 'class': cls, 'frames': len(R), 'pixels': n, 'outlier_pixels': sum(x['outliers'] for x in R),
                      'identical_pct': round(100 * sum(x['ident'] for x in R) / n, 3), 'H_joint_bits_per_pixel': round(entropy(np.array(list(joint.values()))), 3),
                      'dE76_mean': round(sum(x['dE_sum'] for x in R) / n, 3), 'dE76_max': round(max(x['dE_max'] for x in R), 1)}
                for c in range(3):
                    rr['bias_' + CH[c]] = round(float(es[c] / n), 3); rr['rms_' + CH[c]] = round(float(np.sqrt(eq[c] / n)), 3); rr['H_%s_bits' % CH[c]] = round(entropy(h[c]), 3)
                    rr['sd_' + CH[c]] = round(float(np.sqrt(max(eq[c] / n - (es[c] / n) ** 2, 0))), 3)
                rows.append(rr)
                if cls == 'all':
                    fig, ax = plt.subplots(figsize=(10, 4.2), dpi=110); x = np.arange(len(labels)); bw = 0.27
                    for c, col in enumerate(('#c82828', '#1e8c32', '#2846c8')): ax.bar(x + (c - 1) * bw, np.maximum(h[c], 0.5), bw, label=CH[c], color=col)
                    ax.set_yscale('log'); ax.set_xticks(x); ax.set_xticklabels(labels, fontsize=7); ax.legend(); ax.grid(axis='y', alpha=0.3)
                    ax.set_title('%s, layer %s: signed error (DICOM decode minus SDK), log y, outliers |E|>=%d excluded' % (name, 'all' if L == 0 else L, OUTL), fontsize=9)
                    fig.tight_layout(); fig.savefig(os.path.join(a.out, 'hist_%s_layer_%s.png' % (name, 'all' if L == 0 else L))); plt.close(fig)
                    with open(os.path.join(a.out, 'error_hist.csv'), 'a', newline='') as fh:
                        w = csv.writer(fh)
                        if fh.tell() == 0: w.writerow(['variant', 'layer', 'channel'] + labels)
                        for c in range(3): w.writerow([name, 'all' if L == 0 else L, CH[c]] + [int(v) for v in h[c]])
            for x in results.get((name, L), []) if L else []:
                pt.append({'variant': name, 'layer': L, 'fx': x['fx'], 'fy': x['fy'], 'class': x['cls'], 'pixels': x['n'], 'outliers': x['outliers'], 'identical_pct': round(100 * x['ident'] / max(x['n'], 1), 2),
                           'bias_R': round(x['esum'][0] / max(x['n'], 1), 3), 'bias_G': round(x['esum'][1] / max(x['n'], 1), 3), 'bias_B': round(x['esum'][2] / max(x['n'], 1), 3)})
    with open(os.path.join(a.out, 'summary.csv'), 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    with open(os.path.join(a.out, 'per_frame.csv'), 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(pt[0].keys())); w.writeheader(); w.writerows(pt)
    say('\nsummary (all layers, all classes):')
    for r in rows:
        if r['layer'] == 'all' and r['class'] == 'all':
            say('  %-24s frames %d identical %.2f%% H(E) %.2f bits/px bias (%+.2f %+.2f %+.2f) rms (%.2f %.2f %.2f) dE76 mean %.2f outliers %d of %d px' % (
                r['variant'], r['frames'], r['identical_pct'], r['H_joint_bits_per_pixel'], r['bias_R'], r['bias_G'], r['bias_B'], r['rms_R'], r['rms_G'], r['rms_B'], r['dE76_mean'], r['outlier_pixels'], r['pixels']))
    say('wrote ' + a.out)

if __name__ == '__main__':
    main()
