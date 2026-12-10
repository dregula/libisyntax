# Team montage: six methods on the uncompressed Huron tissue crops, one figure per slide.
#   .venv/bin/python3 -B -I tools/v1_analysis/team_montage.py <uncompressed.tif> <outdir> <label> [crop=4096] [ntissue=3]
# Rows: original pixels | baseline JPEG 4:4:4 Q80 | baseline JPEG 4:2:0 Q95 | JPEG 2000 lossy 8:1 | Philips Q2 | our pipeline (Q2 -> per-frame wavelet-domain YCoCg->YBR_RCT, chroma LL shift 5,3, lossless JPEG 2000, viewer inverse RCT).
# Columns: decoded 64x64 window (5x, nearest) | |error| x 8 | numbers (rms R/G/B, bias, max, exact fraction, H(E), Delta E76, bits/pixel) | signed-error histograms for R, G, B.
# Statistics and histograms pool all pixels of the frame-aligned 3840 x 3840 region of each tissue crop (the region the pipeline uses; all methods are evaluated on the same pixels; JPEG, JPEG 2000 and Q2 code the whole 4096 crop first).
# Bits/pixel: JPEG real bytes; JPEG 2000 8:1 = 3.0 by construction; Q2 = ZERO-ORDER ENTROPY of the quantized detail coefficients (not a coded size); pipeline = real OpenJPEG lossless size of the three planes of every 256-px frame.
# Writes team_montage_<label>.png and team_stats_<label>.csv (+ the pooled histograms). Read-only on the TIFF.
import sys, os, io, time, csv
import numpy as np, tifffile
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from scipy import ndimage as ndi
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pipeline_added_error as pae
from seam_test import enc_jpeg, enc_jp2, luma
from encode_uncompressed_q2 import rgb2ycocg, choose_crops, Q2, h0, de76_sample
from forward_encode_test import philips_forward, quant_deadzone
F = 256; XR = 20
def main():
    tif, outdir, label = sys.argv[1], sys.argv[2], sys.argv[3]; C = int(sys.argv[4]) if len(sys.argv) > 4 else 4096; nt = int(sys.argv[5]) if len(sys.argv) > 5 else 3
    S = 6; pad = (3 << S) - 3; os.makedirs(outdir, exist_ok=True); t0 = time.time()
    with tifffile.TiffFile(tif) as t: img = t.pages[0].asarray()
    crops, glass = choose_crops(img, C, nt); crops = [c for c in crops if c[0].startswith('tissue')]
    names = ['Original pixels', 'Baseline JPEG 4:4:4 Q80', 'Baseline JPEG 4:2:0 Q95', 'JPEG 2000 lossy 8:1', 'Philips Q2', 'Our pipeline\n(Q2 + JP2K lossless)']
    hist = {n: np.zeros((3, 2 * 255 + 1), dtype=np.int64) for n in names}; acc = {n: dict(bits=[], dem=[], dep=[], npx=0, sq=np.zeros(3), sm=np.zeros(3), mx=0, ex=0, bytes=0) for n in names}; win = {}
    for ci, (cname, y0, x0, frac) in enumerate(crops):
        rgb = img[y0:y0 + C, x0:x0 + C]; Hp = C + 2 * pad; lo0, hi = pae.region(Hp, pad, 0, 0); lo = lo0 + ((-(lo0 + 3)) % 32); n = ((hi - lo) // F) * F; off = lo - lo0
        orig = np.ascontiguousarray(rgb[off:off + n, off:off + n]).astype(np.int32); print('%s: region %d, t=%.0fs' % (cname, n, time.time() - t0), flush=True)
        planes = rgb2ycocg(rgb); outs = []; bits_q2 = 0.0
        for c in range(3):
            p = np.zeros((Hp, Hp), dtype=np.int32); p[pad:pad + C, pad:pad + C] = planes[c]; fw, LL = philips_forward(p, 0, 0, S); qf = {}
            for s in range(S):
                qq, dz = Q2[c].get(s, (0, 0)); arrs = [quant_deadzone(fw[s][b][0], qq, dz) if (qq or dz) else fw[s][b][0] for b in ('HL', 'LH', 'HH')]
                qf[s] = {b: (a, 0, 0) for b, a in zip(('HL', 'LH', 'HH'), arrs)}; pool = np.concatenate([a.ravel() for a in arrs]); bits_q2 += h0(pool) * pool.size
            outs.append(pae.decode_levels(qf, LL, Hp, Hp, S)[0][lo:lo + n, lo:lo + n]); del fw, qf
        Y, Co, Cg = outs; q2 = pae.sdk_rgb(Y, Co, Cg).astype(np.int32)
        pl = [np.zeros((n, n), dtype=np.int32) for _ in range(2)]; jb = 0
        for fy in range(0, n, F):
            for fx in range(0, n, F):
                sl = (slice(fy, fy + F), slice(fx, fx + F)); cb, cr = pae.convert_pyr(pae.full_pyramid(Co[sl], pae.D), pae.full_pyramid(Cg[sl], pae.D), True); pl[0][sl] = pae.inv_pix(cb); pl[1][sl] = pae.inv_pix(cr)
                jb += pae.jp2_bytes_planes((Y - 128)[sl], pl[0][sl] + 5, pl[1][sl] + 3)
        pipe = pae.to_rgb(Y - 128, pl[0] + 5, pl[1] + 3).astype(np.int32)
        ib = io.BytesIO(); from PIL import Image
        Image.fromarray(rgb).save(ib, 'JPEG', quality=80, subsampling=0, optimize=False); b80 = ib.tell(); ib = io.BytesIO(); Image.fromarray(rgb).save(ib, 'JPEG', quality=95, subsampling=2, optimize=False); b95 = ib.tell()
        d80 = enc_jpeg(rgb, 80, 0).astype(np.int32)[off:off + n, off:off + n]; d95 = enc_jpeg(rgb, 95, 2).astype(np.int32)[off:off + n, off:off + n]; dj2 = enc_jp2(rgb, 8).astype(np.int32)[off:off + n, off:off + n]
        dec = {names[0]: orig, names[1]: d80, names[2]: d95, names[3]: dj2, names[4]: q2, names[5]: pipe}
        bpp = {names[0]: 24.0, names[1]: 8.0 * b80 / (C * C), names[2]: 8.0 * b95 / (C * C), names[3]: 3.0, names[4]: bits_q2 / (C * C), names[5]: 8.0 * jb / (n * n)}
        for nm in names:
            E = dec[nm] - orig; a = acc[nm]; a['bits'].append(bpp[nm]); a['npx'] += n * n; a['sq'] += (E.astype(np.float64) ** 2).sum((0, 1)); a['sm'] += E.sum((0, 1)); a['mx'] = max(a['mx'], int(np.abs(E).max())); a['ex'] += int((E == 0).all(-1).sum())
            for k in range(3): hist[nm][k] += np.bincount((E[..., k] + 255).ravel(), minlength=511)
            dm, dp, _ = de76_sample(np.clip(dec[nm], 0, 255), orig); a['dem'].append(dm); a['dep'].append(dp)
        if ci == 0:
            Lo = luma(orig.astype(np.float64)); gm = np.hypot(ndi.sobel(Lo, 0), ndi.sobel(Lo, 1)); bs = gm[:n // 64 * 64, :n // 64 * 64].reshape(n // 64, 64, n // 64, 64).mean((1, 3)); by, bx = np.unravel_index(np.argmax(bs), bs.shape); wy, wx = by * 64, bx * 64
            win = {nm: dec[nm][wy:wy + 64, wx:wx + 64].copy() for nm in names}; win['_pos'] = (cname, y0 + off + wy, x0 + off + wx)
    # statistics from the pooled data
    stats = []
    for nm in names:
        a = acc[nm]; N = a['npx']; h = hist[nm]; rms = np.sqrt(a['sq'] / N); bias = a['sm'] / N
        Hc = [float(-(lambda p: (p[p > 0] * np.log2(p[p > 0])).sum())(h[k] / N)) for k in range(3)]
        stats.append(dict(method=nm, bits_per_pixel=float(np.mean(a['bits'])), rms_R=rms[0], rms_G=rms[1], rms_B=rms[2], bias_R=bias[0], bias_G=bias[1], bias_B=bias[2], maxabs=a['mx'], exact_all_channels=a['ex'] / N,
                          H_E_R=Hc[0], H_E_G=Hc[1], H_E_B=Hc[2], dE76_mean=float(np.mean(a['dem'])), dE76_p99=float(np.mean(a['dep'])), pixels=N))
    with open(os.path.join(outdir, 'team_stats_%s.csv' % label), 'w', newline='') as f: w = csv.DictWriter(f, fieldnames=list(stats[0].keys())); w.writeheader(); w.writerows(stats)
    with open(os.path.join(outdir, 'team_hist_%s.csv' % label), 'w', newline='') as f:
        w = csv.writer(f); w.writerow(['method', 'channel'] + list(range(-255, 256)))
        for nm in names:
            for k in range(3): w.writerow([nm, 'RGB'[k]] + hist[nm][k].tolist())
    # figure
    fig = plt.figure(figsize=(21, 3.1 * len(names) + 0.8)); gs = fig.add_gridspec(len(names), 6, width_ratios=[1.05, 1.05, 1.5, 1.35, 1.35, 1.35], wspace=0.22, hspace=0.38, top=0.95, bottom=0.04, left=0.02, right=0.99)
    xs = np.arange(-XR, XR + 1); ymax = max(h.max() for h in hist.values()) * 1.5; cols = ['#c0392b', '#1e8449', '#2457a6']
    for i, nm in enumerate(names):
        a = win[nm].astype(np.int32); e = np.clip(np.abs(a - win[names[0]]) * 8, 0, 255).astype(np.uint8)
        ax = fig.add_subplot(gs[i, 0]); ax.imshow(np.clip(a, 0, 255).astype(np.uint8), interpolation='nearest'); ax.set_xticks([]); ax.set_yticks([]); ax.set_title(nm, fontsize=10, loc='left', fontweight='bold')
        ax = fig.add_subplot(gs[i, 1]); ax.imshow(e, interpolation='nearest'); ax.set_xticks([]); ax.set_yticks([]); ax.set_title('|difference| x 8' if i else 'reference: no difference', fontsize=9, loc='left')
        s = stats[i]; ax = fig.add_subplot(gs[i, 2]); ax.axis('off')
        txt = ('bits/pixel  %.2f%s\nrms R/G/B  %.2f / %.2f / %.2f\nbias R/G/B %+.2f / %+.2f / %+.2f\nmax |error| %d\nexact (all 3)  %.1f %%\nH(E) R/G/B  %.2f / %.2f / %.2f bit\nDelta E76  mean %.2f, p99 %.2f'
               % (s['bits_per_pixel'], ' (entropy)' if i == 4 else (' (raw)' if i == 0 else ''), s['rms_R'], s['rms_G'], s['rms_B'], s['bias_R'], s['bias_G'], s['bias_B'], s['maxabs'], 100 * s['exact_all_channels'], s['H_E_R'], s['H_E_G'], s['H_E_B'], s['dE76_mean'], s['dE76_p99']))
        ax.text(0, 0.5, txt, va='center', ha='left', fontsize=9, family='monospace')
        for k in range(3):
            ax = fig.add_subplot(gs[i, 3 + k]); h = hist[nm][k]; vals = h[255 - XR:255 + XR + 1].astype(float); out = int(h.sum() - vals.sum())
            ax.bar(xs, np.where(vals > 0, vals, np.nan), width=0.9, color=cols[k]); ax.set_yscale('log'); ax.set_ylim(1, ymax); ax.set_xlim(-XR - 0.5, XR + 0.5); ax.tick_params(labelsize=7)
            ax.set_title('%s channel difference%s' % ('RGB'[k], ('  (%d px beyond +-%d)' % (out, XR)) if out else ''), fontsize=8, loc='left')
            if i == len(names) - 1: ax.set_xlabel('decoded minus original (levels)', fontsize=8)
            if k == 0: ax.set_ylabel('pixels (log)', fontsize=8)
    fig.suptitle('%s: %d tissue crops (%d px each, frame-aligned region), pooled | window: %s at row %d, col %d of the slide | left: pixels as output, then |difference| x 8' % (label, len(crops), n, *win['_pos']), fontsize=11, y=0.985)
    fig.savefig(os.path.join(outdir, 'team_montage_%s.png' % label), dpi=110, bbox_inches='tight'); print('done %.0fs' % (time.time() - t0))
if __name__ == '__main__': main()
