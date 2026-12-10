# Stage-1 measurement: what do Philips' wavelet quantizer + deadzone discard from an UNQUANTIZED source? (read-only on the TIFF; writes the report files)
#   .venv/bin/python3 -B -I tools/v1_analysis/encode_uncompressed_q2.py <uncompressed.tif> <outdir> [crop=4096] [levels=6] [ntissue=3]
# Pipeline per crop (all in NumPy, no Hulsken coding, no iSyntax file; see docs/Forward_Encoder_Test_Claude.md and docs/Uncompressed_Source_Encode_Claude.md):
#   RGB -> YCoCg (Philips CompressionCodeSamples rgb2ycocg.m, fix() rounding) -> zero padding (3<<levels)-3 on every side ->
#   Philips forward 5/3 (valid coefficients only, vertical then horizontal; forward_encode_test.py) -> quantizer + deadzone variant ->
#   iSyntax-style decoder (inverse lifting with the decoder's edge handling, windowed_idwt_halo.lift_axis; Y made absolute) ->
#   YCoCg -> RGB with the truncating inverse (the Philips SDK convention, docs/Shannon_Information_Metrics_Claude.md section 7), clamp to 0..255.
# Variants: none (control, must be lossless), Q1, Q2 (the real set, Quality=2), Q2 deadzone only, Q2 quantizer only.
# Information discarded (zero order): per (colour, scale) pool of coefficients, H(C) - H(Q(C)) = H(C | Q(C)) bits per coefficient, exactly, because Q is a function of C.
import sys, os, time, csv, collections
import numpy as np, tifffile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from forward_encode_test import philips_forward, quant_deadzone
from windowed_idwt_halo import lift_axis, need

Q1 = {0: {}, 1: {0: (4, 16), 1: (2, 8)}, 2: {0: (4, 16), 1: (2, 8)}}                           # colour -> scale -> (Quantizer, Deadzone)
Q2 = {0: {0: (1, 2)}, 1: {0: (4, 16), 1: (2, 8)}, 2: {0: (4, 16), 1: (2, 8)}}
def only(P, which):
    return {c: {s: ((q if which == 'q' else 0), (dz if which == 'dz' else 0)) for s, (q, dz) in d.items()} for c, d in P.items()}
VARIANTS = collections.OrderedDict([('none', {0: {}, 1: {}, 2: {}}), ('Q1', Q1), ('Q2', Q2), ('Q2 deadzone only', only(Q2, 'dz')), ('Q2 quantizer only', only(Q2, 'q'))])

def fix2(a): return np.sign(a) * (np.abs(a) >> 1)                                                # truncation toward zero of a/2 (MATLAB fix)
def rgb2ycocg(rgb):
    R, G, B = (rgb[..., i].astype(np.int32) for i in range(3)); Co = R - B; tmp = B + fix2(Co); Cg = G - tmp; Y = tmp + fix2(Cg); return Y, Co, Cg
def ycocg2rgb(Y, Co, Cg):
    tmp = Y - fix2(Cg); G = Cg + tmp; B = tmp - fix2(Co); R = B + Co; return np.stack([R, G, B], -1)

def decode_like_isyntax(fw, LL, Hp, Wp, S, pad):
    """put the valid coefficients into iSyntax-sized arrays (zeros elsewhere, as in the file) and run the decoder's inverse (reconstruct_np.py)."""
    top = S - 1; cur = np.zeros((need(Hp, top), need(Wp, top)), dtype=np.int32); a = LL[0]; cur[:a.shape[0], :a.shape[1]] = a
    for s in range(top, -1, -1):
        n_r, n_c = need(Hp, s), need(Wp, s); bands = []
        for b in ('HL', 'LH', 'HH'):
            arr = fw[s][b][0]; z = np.zeros((n_r, n_c), dtype=np.int32); z[:arr.shape[0], :arr.shape[1]] = arr; bands.append(z)
        cur = cur[:n_r, :n_c]
        out = lift_axis(lift_axis(cur, bands[0], 1), lift_axis(bands[1], bands[2], 1), 0)
        nxt = np.zeros_like(out); nxt[1:, 1:] = out[:-1, :-1]; cur = nxt
        if s == 0: final = out
    pix = np.zeros((Hp, Wp), dtype=np.int32); pix[1:, 1:] = final[:Hp - 1, :Wp - 1]; return pix[pad:Hp - pad, pad:Wp - pad]

def entropy_counts(cnt):
    p = cnt[cnt > 0].astype(np.float64); p /= p.sum(); return float(-(p * np.log2(p)).sum())
def h0(a):
    _, cnt = np.unique(a, return_counts=True); return entropy_counts(cnt)
def lab(rgb):
    c = rgb.astype(np.float64) / 255.0; c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    M = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]])
    xyz = c @ M.T / np.array([0.95047, 1.0, 1.08883]); f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    return np.stack([116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])], 1)

def de76_sample(out, ref, n=1000000, seed=12345):
    """Delta E76 (sRGB assumption) on a fixed RANDOM sample of pixels. A regular stride is biased: the quantizer error depends on the pixel phase (and JPEG on the 8 x 8
    block phase), e.g. offsets 0,1,2,3 of a stride-4 grid gave mean Delta E 1.67, 1.36, 1.67, 1.72 on one crop against 1.69 for all pixels."""
    o = out.reshape(-1, 3); r = ref.reshape(-1, 3); idx = np.random.default_rng(seed).integers(0, o.shape[0], min(n, o.shape[0]))
    de = np.sqrt(((lab(o[idx]) - lab(r[idx].astype(np.int32))) ** 2).sum(1)); return float(de.mean()), float(np.percentile(de, 99)), float(de.max())

def choose_crops(img, C, ntissue):
    H, W, _ = img.shape; sub = img[::16, ::16].astype(np.float32).mean(-1); glass = np.percentile(sub, 90); thr = glass - 25; rows = []
    for y in range(0, H - C + 1, C):
        for x in range(0, W - C + 1, C):
            s = sub[y // 16:(y + C) // 16, x // 16:(x + C) // 16]; rows.append((float((s < thr).mean()), y, x))
    rows.sort(reverse=True); picks = [('tissue %d' % (i + 1), r[1], r[2], r[0]) for i, r in enumerate(rows[:ntissue])]
    low = [r for r in rows if r[0] < 0.01]
    if low: picks.append(('glass', low[-1][1], low[-1][2], low[-1][0]))
    return picks, glass

def main():
    tif, outdir = sys.argv[1], sys.argv[2]; C = int(sys.argv[3]) if len(sys.argv) > 3 else 4096; S = int(sys.argv[4]) if len(sys.argv) > 4 else 6
    ntissue = int(sys.argv[5]) if len(sys.argv) > 5 else 3; os.makedirs(outdir, exist_ok=True); t0 = time.time(); pad = (3 << S) - 3
    log = open(os.path.join(outdir, 'report.txt'), 'w')
    def P(*a):
        s = ' '.join(str(x) for x in a); print(s, flush=True); log.write(s + '\n'); log.flush()
    with tifffile.TiffFile(tif) as t: img = t.pages[0].asarray()
    P('source', tif, img.shape, img.dtype, '| crop', C, '| levels', S, '| pad', pad, '| load %.0fs' % (time.time() - t0))
    crops, glass = choose_crops(img, C, ntissue); P('glass level (90th percentile of luma, 16x subsampled): %.1f' % glass)
    coef_rows = []; err_rows = []; hist = {v: np.zeros((3, 511), dtype=np.int64) for v in VARIANTS}; tot = collections.defaultdict(collections.Counter)
    for name, y0, x0, frac in crops:
        rgb = img[y0:y0 + C, x0:x0 + C]; h, w = C, C; Hp, Wp = h + 2 * pad, w + 2 * pad; npx = h * w
        P('\n== crop %-9s at row %d col %d (tissue fraction %.2f)  t=%.0fs' % (name, y0, x0, frac, time.time() - t0))
        planes = rgb2ycocg(rgb); fws = []
        for c in range(3):
            padded = np.zeros((Hp, Wp), dtype=np.int32); padded[pad:pad + h, pad:pad + w] = planes[c]
            fw, LL = philips_forward(padded, 0, 0, S); fws.append((fw, LL)); del padded
        for vname, par in VARIANTS.items():
            rec = []; bitsC = bitsQ = 0.0; nz_c = nz_q = ncoef = 0
            for c in range(3):
                fw, (LLa, ly, lx) = fws[c]; q_fw = {}
                for s in range(S):
                    q_fw[s] = {}; q, dz = par[c].get(s, (0, 0)); pool_c = []; pool_q = []
                    for b in ('HL', 'LH', 'HH'):
                        arr = fw[s][b][0]; qa = quant_deadzone(arr, q, dz) if (q or dz) else arr; q_fw[s][b] = (qa, 0, 0); pool_c.append(arr.ravel()); pool_q.append(qa.ravel())
                    pc = np.concatenate(pool_c); pq = np.concatenate(pool_q)
                    hc, hq = h0(pc), h0(pq); coef_rows.append(dict(crop=name, variant=vname, colour=('Y', 'Co', 'Cg')[c], scale=s, q=q, dz=dz, n=pc.size,
                        zero_before=float((pc == 0).mean()), zero_after=float((pq == 0).mean()), H0_before=hc, H0_after=hq, discarded_bits=(hc - hq) * pc.size,
                        remaining_bits=hq * pc.size, mean_abs_change=float(np.abs(pc - pq).mean())))
                    bitsC += hc * pc.size; bitsQ += hq * pc.size; ncoef += pc.size
                rec.append(decode_like_isyntax(q_fw, (LLa, ly, lx), Hp, Wp, S, pad))
            Yr = np.abs(rec[0]); out = ycocg2rgb(Yr, rec[1], rec[2]); clipped = int(((out < 0) | (out > 255)).any(-1).sum()); out = np.clip(out, 0, 255)
            E = out - rgb.astype(np.int32); ex = float((E == 0).all(-1).mean())
            for k in range(3): hist[vname][k] += np.bincount((E[..., k] + 255).ravel(), minlength=511)
            hE = [h0(E[..., k]) for k in range(3)]; jointE = h0((E[..., 0] + 511 * (E[..., 1] + 255) + 511 * 511 * (E[..., 2] + 255)))
            dem, dep, dex = de76_sample(out, rgb)
            Yerr = rec[0] - planes[0]
            err_rows.append(dict(crop=name, variant=vname, pixels=npx, exact_all_channels=ex, bias_R=float(E[..., 0].mean()), bias_G=float(E[..., 1].mean()), bias_B=float(E[..., 2].mean()),
                rms_R=float(np.sqrt((E[..., 0] ** 2).mean())), rms_G=float(np.sqrt((E[..., 1] ** 2).mean())), rms_B=float(np.sqrt((E[..., 2] ** 2).mean())),
                maxabs=int(np.abs(E).max()), H_E_per_channel_mean=float(np.mean(hE)), H_E_joint_bits_per_pixel=jointE, dE76_mean=dem, dE76_p99=dep,
                dE76_max=dex, clipped_pixels=clipped, Y_rms=float(np.sqrt((Yerr.astype(np.float64) ** 2).mean())), coef_bits_before_per_px=bitsC / npx, coef_bits_after_per_px=bitsQ / npx))
            r = err_rows[-1]
            P('  %-18s exact %.4f | bias R/G/B %+.3f %+.3f %+.3f | rms %.3f %.3f %.3f | max %d | H(E) %.3f b/ch, joint %.3f b/px | dE76 mean %.3f p99 %.2f max %.1f | coef H0 %.3f -> %.3f b/px (%.3f discarded) | clipped %d'
              % (vname, ex, r['bias_R'], r['bias_G'], r['bias_B'], r['rms_R'], r['rms_G'], r['rms_B'], r['maxabs'], r['H_E_per_channel_mean'], jointE, r['dE76_mean'], r['dE76_p99'], r['dE76_max'],
                 bitsC / npx, bitsQ / npx, (bitsC - bitsQ) / npx, clipped))
        del fws, planes
    for fn, rows in (('coefficients.csv', coef_rows), ('errors.csv', err_rows)):
        with open(os.path.join(outdir, fn), 'w', newline='') as f: w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    with open(os.path.join(outdir, 'error_hist.csv'), 'w', newline='') as f:
        w = csv.writer(f); w.writerow(['variant', 'channel'] + list(range(-255, 256)))
        for v in VARIANTS:
            for k in range(3): w.writerow([v, 'RGB'[k]] + hist[v][k].tolist())
    P('\n=== error histograms pooled over all crops (counts of pixels per channel error; central values)')
    for v in VARIANTS:
        for k in range(3):
            hh = hist[v][k]; n = hh.sum(); P('  %-18s %s: ' % (v, 'RGB'[k]) + ' '.join('%+d:%.4f' % (e, hh[e + 255] / n) for e in range(-4, 5)) + ' | outside +-4: %.5f' % (1 - hh[251:260].sum() / n))
    P('\ntotal %.0fs; outputs in %s' % (time.time() - t0, outdir))
if __name__ == '__main__': main()
