# Baseline JPEG (libjpeg via Pillow) on the same crops as encode_uncompressed_q2.py: 4:4:4 and 4:2:0 at several qualities.
#   .venv/bin/python3 -B -I tools/v1_analysis/jpeg_baseline_test.py <uncompressed.tif> <outdir> [crop=4096] [ntissue=3] [qualities=80,90,95]
# Per crop and variant: real compressed size (bytes, bits/pixel, ratio to 24-bit raw), RGB error against the original (exact fraction, bias, rms, max,
# error entropy per channel and joint, Delta E76 under an sRGB assumption, on a fixed random sample of 1 M pixels). Baseline sequential DCT, standard Huffman tables (no optimisation), JFIF YCbCr,
# Pillow's decoder (libjpeg-turbo, fancy upsampling for 4:2:0). Read-only on the TIFF; writes report.txt, errors.csv, error_hist.csv.
import sys, os, io, time, csv, collections
import numpy as np, tifffile
from PIL import Image
import PIL
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from encode_uncompressed_q2 import choose_crops, h0, lab, de76_sample

def main():
    tif, outdir = sys.argv[1], sys.argv[2]; C = int(sys.argv[3]) if len(sys.argv) > 3 else 4096; ntissue = int(sys.argv[4]) if len(sys.argv) > 4 else 3
    quals = [int(v) for v in sys.argv[5].split(',')] if len(sys.argv) > 5 else [80, 90, 95]
    os.makedirs(outdir, exist_ok=True); t0 = time.time(); log = open(os.path.join(outdir, 'report.txt'), 'w')
    def P(*a):
        s = ' '.join(str(x) for x in a); print(s, flush=True); log.write(s + '\n'); log.flush()
    with tifffile.TiffFile(tif) as t: img = t.pages[0].asarray()
    H, W, _ = img.shape; crops, glass = choose_crops(img, C, ntissue)
    sub = img[::16, ::16].astype(np.float32).mean(-1); tissue_frac = float((sub < glass - 25).mean())
    P('source', tif, img.shape, '| crop', C, '| Pillow', PIL.__version__, '| slide tissue fraction (luma < glass-25, 16x subsampled): %.3f' % tissue_frac, '| glass level %.1f' % glass)
    variants = [(q, ss) for ss in (0, 2) for q in quals]; ssn = {0: '4:4:4', 2: '4:2:0'}
    rows = []; hist = {v: np.zeros((3, 511), dtype=np.int64) for v in variants}
    for name, y0, x0, frac in crops:
        rgb = img[y0:y0 + C, x0:x0 + C]; npx = C * C; im = Image.fromarray(rgb); ref = rgb.astype(np.int32)
        P('\n== crop %-9s at row %d col %d (tissue fraction %.2f) t=%.0fs' % (name, y0, x0, frac, time.time() - t0))
        for q, ss in variants:
            buf = io.BytesIO(); im.save(buf, 'JPEG', quality=q, subsampling=ss, optimize=False, progressive=False); nbytes = buf.tell(); buf.seek(0)
            dec = np.asarray(Image.open(buf).convert('RGB')).astype(np.int32); E = dec - ref
            for k in range(3): hist[(q, ss)][k] += np.bincount((E[..., k] + 255).ravel(), minlength=511)
            hE = [h0(E[..., k]) for k in range(3)]; joint = h0(E[..., 0] + 511 * (E[..., 1] + 255) + 511 * 511 * (E[..., 2] + 255))
            dem, dep, dex = de76_sample(dec, ref)
            r = dict(crop=name, quality=q, subsampling=ssn[ss], bytes=nbytes, bits_per_pixel=8.0 * nbytes / npx, ratio_vs_raw=3.0 * npx / nbytes,
                     exact_all_channels=float((E == 0).all(-1).mean()), bias_R=float(E[..., 0].mean()), bias_G=float(E[..., 1].mean()), bias_B=float(E[..., 2].mean()),
                     rms_R=float(np.sqrt((E[..., 0] ** 2).mean())), rms_G=float(np.sqrt((E[..., 1] ** 2).mean())), rms_B=float(np.sqrt((E[..., 2] ** 2).mean())),
                     maxabs=int(np.abs(E).max()), H_E_per_channel_mean=float(np.mean(hE)), H_E_joint_bits_per_pixel=joint, dE76_mean=dem, dE76_p99=dep, dE76_max=dex)
            rows.append(r)
            P('  Q%-3d %s  %8.2f KB  %.3f b/px (1:%.1f) | exact %.3f | bias %+.2f %+.2f %+.2f | rms %.2f %.2f %.2f | max %d | H(E) %.2f b/ch, joint %.2f | dE76 mean %.2f p99 %.2f max %.1f'
              % (q, ssn[ss], nbytes / 1024, r['bits_per_pixel'], r['ratio_vs_raw'], r['exact_all_channels'], r['bias_R'], r['bias_G'], r['bias_B'], r['rms_R'], r['rms_G'], r['rms_B'], r['maxabs'], r['H_E_per_channel_mean'], joint, r['dE76_mean'], r['dE76_p99'], r['dE76_max']))
    with open(os.path.join(outdir, 'errors.csv'), 'w', newline='') as f: w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    with open(os.path.join(outdir, 'error_hist.csv'), 'w', newline='') as f:
        w = csv.writer(f); w.writerow(['quality', 'subsampling', 'channel'] + list(range(-255, 256)))
        for (q, ss) in variants:
            for k in range(3): w.writerow([q, ssn[ss], 'RGB'[k]] + hist[(q, ss)][k].tolist())
    # summary: tissue crops averaged, glass separately, and a rough whole-slide size estimate
    P('\n=== summary (tissue = mean of the %d tissue crops; whole-slide estimate = pixels * (f * tissue b/px + (1 - f) * glass b/px) / 8, f = %.3f)' % (ntissue, tissue_frac))
    for q, ss in variants:
        t = [r for r in rows if r['quality'] == q and r['subsampling'] == ssn[ss] and r['crop'].startswith('tissue')]; g = [r for r in rows if r['quality'] == q and r['subsampling'] == ssn[ss] and r['crop'] == 'glass']
        m = lambda k: sum(r[k] for r in t) / len(t)
        est = None
        if g: est = H * W * (tissue_frac * m('bits_per_pixel') + (1 - tissue_frac) * g[0]['bits_per_pixel']) / 8 / 1e6
        P('  Q%-3d %s tissue: %.3f b/px (1:%.1f) rms %.2f/%.2f/%.2f dE76 %.2f H(E) %.2f | glass: %s | slide estimate %s'
          % (q, ssn[ss], m('bits_per_pixel'), m('ratio_vs_raw'), m('rms_R'), m('rms_G'), m('rms_B'), m('dE76_mean'), m('H_E_per_channel_mean'),
             ('%.3f b/px, rms %.2f/%.2f/%.2f' % (g[0]['bits_per_pixel'], g[0]['rms_R'], g[0]['rms_G'], g[0]['rms_B'])) if g else 'none', ('%.0f MB (raw %.0f MB)' % (est, 3.0 * H * W / 1e6)) if est else 'n/a'))
    P('\ntotal %.0fs; outputs in %s' % (time.time() - t0, outdir))
if __name__ == '__main__': main()
