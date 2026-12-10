# "Jaggies" metrics: blocking, edge-local error, a crude S-CIELAB-like spatial Delta E, and 400 % visual montages, for several codecs on the uncompressed Huron crops.
#   .venv/bin/python3 -B -I tools/v1_analysis/jaggies_metrics.py <uncompressed.tif> <outdir> [crop=4096] [ntissue=3] [blur_sigma_px=0]
# Codecs: JPEG 4:4:4 / 4:2:0 at Q80, Q90, Q95 (libjpeg via Pillow, as jpeg_baseline_test.py); JPEG 2000 lossy 12:1 and 8:1 (OpenJPEG, 9/7 + ICT, as jp2k_baseline_test.py); Philips Q2 (as encode_uncompressed_q2.py).
# Metrics (per tissue crop, averaged in the summary):
#  1. blockiness ratio BR = [mean |step| across 8-px block boundaries / mean |step| elsewhere] of the decoded luma, divided by the same ratio of the ORIGINAL luma (1.00 = no blocking);
#     vertical and horizontal averaged. Control: the same ratio at grid phase 3 (should be 1.00). Chroma (B-Y) uses a 16-px grid (4:2:0 chroma blocks).
#  2. edge-local error: edge mask = the 5 % of pixels with the largest Sobel luma gradient of the original; reports the rms error (R,G,B pooled) on edge and non-edge pixels, the 99th
#     percentile and maximum of |luma error| on edges, and the share of edge pixels with |luma error| >= 8 levels.
#  3. spatial Delta E (S-CIELAB-like, crude): Lab channels low-passed with Gaussians sigma 0.6 / 1.2 / 2.4 px (L / a / b), then Delta E76 against the original, centre 2048 x 2048 (hypothesis-level constants,
#     NOT the published S-CIELAB filters; 1 pixel = 1 screen pixel assumed).
#  4. montages: the two 64 x 64 windows with the strongest edges of tissue crop 1, at 5x nearest-neighbour, one row per codec: decoded | |error| x 8 (written as montage_*.png).
# Read-only on the TIFF.
import sys, os, io, time, csv
import numpy as np, tifffile
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from encode_uncompressed_q2 import choose_crops, lab, rgb2ycocg, ycocg2rgb, decode_like_isyntax, Q2
from forward_encode_test import philips_forward, quant_deadzone
def luma(a): return 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]
def br(L, grid, phase):
    out = []
    for ax in (0, 1):
        g = np.abs(np.diff(L, axis=ax)); idx = np.arange(g.shape[ax]); b = (idx % grid) == (grid - 1 - 0 if phase == 0 else phase)
        gb = np.take(g, np.where(b)[0], axis=ax).mean(); go = np.take(g, np.where(~b)[0], axis=ax).mean(); out.append(gb / go)
    return float(np.mean(out))
def jpeg(rgb, q, ss): b = io.BytesIO(); Image.fromarray(rgb).save(b, 'JPEG', quality=q, subsampling=ss, optimize=False); b.seek(0); return np.asarray(Image.open(b).convert('RGB')).astype(np.int32), b.getbuffer().nbytes
def jp2(rgb, ratio):
    b = io.BytesIO(); Image.fromarray(rgb).save(b, 'JPEG2000', no_jp2=True, irreversible=True, quality_mode='rates', quality_layers=[ratio], mct=1, num_resolutions=6, codeblock_size=(64, 64)); n = b.tell(); b.seek(0)
    return np.asarray(Image.open(b).convert('RGB')).astype(np.int32), n
def q2(rgb, S=6):
    pad = (3 << S) - 3; h, w, _ = rgb.shape; Hp, Wp = h + 2 * pad, w + 2 * pad; planes = rgb2ycocg(rgb); rec = []
    for c in range(3):
        p = np.zeros((Hp, Wp), dtype=np.int32); p[pad:pad + h, pad:pad + w] = planes[c]; fw, LL = philips_forward(p, 0, 0, S); qf = {}
        for s in range(S):
            qq, dz = Q2[c].get(s, (0, 0)); qf[s] = {b: ((quant_deadzone(fw[s][b][0], qq, dz) if (qq or dz) else fw[s][b][0]), 0, 0) for b in ('HL', 'LH', 'HH')}
        rec.append(decode_like_isyntax(qf, (LL[0], LL[1], LL[2]), Hp, Wp, S, pad))
    return np.clip(ycocg2rgb(np.abs(rec[0]), rec[1], rec[2]), 0, 255), None
def metrics(dec, ref, Lref, Bref16, Lbr, Mask, edge_sample_rng):
    Ld = luma(dec); r = {}
    r['BR_luma'] = br(Ld, 8, 0) / Lbr[0]; r['BR_luma_control_phase3'] = br(Ld, 8, 3) / Lbr[1]
    Cd = dec[..., 2] - Ld; r['BR_chroma16'] = br(Cd, 16, 0) / Bref16
    E = dec - ref; eR = (E ** 2).mean(-1)
    r['rms_edge'] = float(np.sqrt(eR[Mask].mean())); r['rms_nonedge'] = float(np.sqrt(eR[~Mask].mean()))
    le = np.abs(Ld - Lref)[Mask]; r['edge_luma_p99'] = float(np.percentile(le, 99)); r['edge_luma_max'] = float(le.max()); r['edge_share_ge8'] = float((le >= 8).mean())
    c = slice(1024, 3072); a = lab(dec[c, c].reshape(-1, 3)).reshape(2048, 2048, 3); b = lab(ref[c, c].reshape(-1, 3)).reshape(2048, 2048, 3)
    for k, s in enumerate((0.6, 1.2, 2.4)): a[..., k] = ndi.gaussian_filter(a[..., k], s); b[..., k] = ndi.gaussian_filter(b[..., k], s)
    de = np.sqrt(((a - b) ** 2).sum(-1)); r['sdE_mean'] = float(de.mean()); r['sdE_p99'] = float(np.percentile(de, 99)); return r
def main():
    tif, outdir = sys.argv[1], sys.argv[2]; C = int(sys.argv[3]) if len(sys.argv) > 3 else 4096; nt = int(sys.argv[4]) if len(sys.argv) > 4 else 3
    blur = float(sys.argv[5]) if len(sys.argv) > 5 else 0.0     # optional: Gaussian smoothing (sigma px) applied to each crop BEFORE coding; the smoothed crop is also the reference
    os.makedirs(outdir, exist_ok=True); t0 = time.time(); log = open(os.path.join(outdir, 'report.txt'), 'w')
    def P(*a):
        s = ' '.join(str(x) for x in a); print(s, flush=True); log.write(s + '\n'); log.flush()
    with tifffile.TiffFile(tif) as t: img = t.pages[0].asarray()
    crops, glass = choose_crops(img, C, nt); crops = [c for c in crops if c[0].startswith('tissue')]
    codecs = [('JPEG Q80 4:4:4', lambda x: jpeg(x, 80, 0)), ('JPEG Q90 4:4:4', lambda x: jpeg(x, 90, 0)), ('JPEG Q95 4:4:4', lambda x: jpeg(x, 95, 0)),
              ('JPEG Q80 4:2:0', lambda x: jpeg(x, 80, 2)), ('JPEG Q90 4:2:0', lambda x: jpeg(x, 90, 2)), ('JPEG Q95 4:2:0', lambda x: jpeg(x, 95, 2)),
              ('JP2K lossy 12:1', lambda x: jp2(x, 12)), ('JP2K lossy 8:1', lambda x: jp2(x, 8)), ('Philips Q2', q2)]
    rows = []; mont = {}
    for ci, (name, y0, x0, frac) in enumerate(crops):
        rgb = img[y0:y0 + C, x0:x0 + C]
        if blur > 0: rgb = np.clip(np.rint(ndi.gaussian_filter(rgb.astype(np.float64), (blur, blur, 0))), 0, 255).astype(np.uint8)
        ref = rgb.astype(np.int32); Lref = luma(ref)
        gm = np.hypot(ndi.sobel(Lref, 0), ndi.sobel(Lref, 1)); Mask = gm >= np.percentile(gm, 95)
        Lbr = (br(Lref, 8, 0), br(Lref, 8, 3)); B16 = br(ref[..., 2] - Lref, 16, 0)
        P('\n== %s (row %d col %d)  t=%.0fs; original BR luma %.3f / control %.3f' % (name, y0, x0, time.time() - t0, *Lbr))
        if ci == 0:
            blk = gm[:C // 64 * 64, :C // 64 * 64].reshape(C // 64, 64, C // 64, 64).mean((1, 3)); top = np.dstack(np.unravel_index(np.argsort(blk.ravel())[::-1][:2], blk.shape))[0]; wins = [(int(a) * 64, int(b) * 64) for a, b in top]
            mont['orig'] = ref; mont['wins'] = wins
        for cn, fn in codecs:
            dec, nbytes = fn(rgb); dec = dec.astype(np.int32); r = metrics(dec, ref, Lref, B16, Lbr, Mask, None); r.update(crop=name, codec=cn, bits_per_pixel=(8.0 * nbytes / (C * C)) if nbytes else float('nan')); rows.append(r)
            if ci == 0: mont[cn] = dec
            P('  %-15s BR luma %.3f (ctrl %.3f) chroma16 %.3f | edge rms %.2f vs non-edge %.2f | edge luma p99 %.1f max %.0f, >=8: %.2f %% | S-dE mean %.2f p99 %.2f'
              % (cn, r['BR_luma'], r['BR_luma_control_phase3'], r['BR_chroma16'], r['rms_edge'], r['rms_nonedge'], r['edge_luma_p99'], r['edge_luma_max'], 100 * r['edge_share_ge8'], r['sdE_mean'], r['sdE_p99']))
    with open(os.path.join(outdir, 'jaggies.csv'), 'w', newline='') as f: w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    P('\n=== summary (mean over %d tissue crops)' % len(crops))
    for cn, _ in codecs:
        t = [r for r in rows if r['codec'] == cn]; m = lambda k: sum(r[k] for r in t) / len(t)
        P('  %-15s BR luma %.3f (ctrl %.3f) chroma16 %.3f | edge rms %.2f vs %.2f | edge luma p99 %.1f max %.0f >=8: %.2f %% | S-dE mean %.2f p99 %.2f'
          % (cn, m('BR_luma'), m('BR_luma_control_phase3'), m('BR_chroma16'), m('rms_edge'), m('rms_nonedge'), m('edge_luma_p99'), m('edge_luma_max'), 100 * m('edge_share_ge8'), m('sdE_mean'), m('sdE_p99')))
    for wi, (wy, wx) in enumerate(mont['wins']):
        sc = 5; tile = 64 * sc; names = ['orig'] + [c for c, _ in codecs]; cv = Image.new('RGB', (tile * 2, tile * len(names) + 0), 'white'); d = ImageDraw.Draw(cv)
        for i, n in enumerate(names):
            a = mont[n][wy:wy + 64, wx:wx + 64].astype(np.int32); e = np.clip(np.abs(a - mont['orig'][wy:wy + 64, wx:wx + 64]) * 8, 0, 255).astype(np.uint8)
            cv.paste(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).resize((tile, tile), Image.NEAREST), (0, i * tile)); cv.paste(Image.fromarray(e).resize((tile, tile), Image.NEAREST), (tile, i * tile))
            d.rectangle([0, i * tile, 150, i * tile + 12], fill='black'); d.text((2, i * tile), n + (' |err|x8' if False else ''), fill='white')
        cv.save(os.path.join(outdir, 'montage_window%d_row%d_col%d.png' % (wi + 1, wy, wx))); P('montage window %d at row %d col %d (left decoded, right |error| x 8)' % (wi + 1, wy, wx))
    P('total %.0fs' % (time.time() - t0))
if __name__ == '__main__': main()
