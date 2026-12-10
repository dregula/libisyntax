# JPEG 2000 (OpenJPEG via Pillow) on the same crops as jpeg_baseline_test.py: lossless (5/3, RCT) and lossy (9/7, ICT) at fixed compression ratios.
#   .venv/bin/python3 -B -I tools/v1_analysis/jp2k_baseline_test.py <uncompressed.tif> <outdir> [crop=4096] [ntissue=3] [specs=12,8]  (plain number = compression ratio, dNN = PSNR target in dB, e.g. 12,8,d42,d46)
# Ratios are raw-24-bit : coded size (12:1 = 2.0 bits/pixel, about JPEG Q90 4:4:4; 8:1 = 3.0 bits/pixel, about JPEG Q95 4:4:4). One codestream per crop, 6 resolutions, 64x64 code-blocks, single layer.
# Same error measures as jpeg_baseline_test.py (exact fraction, bias, rms, max, error entropy, Delta E76 on the fixed random 1 M sample). Read-only on the TIFF.
import sys, os, io, time, csv
import numpy as np, tifffile
from PIL import Image
import PIL
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from encode_uncompressed_q2 import choose_crops, h0, de76_sample
def enc(im, mode, ratio):
    b = io.BytesIO(); kw = dict(no_jp2=True, num_resolutions=6, codeblock_size=(64, 64), mct=1)
    if mode == 'lossless': im.save(b, 'JPEG2000', irreversible=False, **kw)
    elif mode == 'lossy-dB': im.save(b, 'JPEG2000', irreversible=True, quality_mode='dB', quality_layers=[ratio], **kw)
    else: im.save(b, 'JPEG2000', irreversible=True, quality_mode='rates', quality_layers=[ratio], **kw)
    return b
def main():
    tif, outdir = sys.argv[1], sys.argv[2]; C = int(sys.argv[3]) if len(sys.argv) > 3 else 4096; ntissue = int(sys.argv[4]) if len(sys.argv) > 4 else 3
    specs = sys.argv[5].split(',') if len(sys.argv) > 5 else ['12', '8']
    os.makedirs(outdir, exist_ok=True); t0 = time.time(); log = open(os.path.join(outdir, 'report.txt'), 'w')
    def P(*a):
        s = ' '.join(str(x) for x in a); print(s, flush=True); log.write(s + '\n'); log.flush()
    with tifffile.TiffFile(tif) as t: img = t.pages[0].asarray()
    H, W, _ = img.shape; crops, glass = choose_crops(img, C, ntissue)
    sub = img[::16, ::16].astype(np.float32).mean(-1); tf = float((sub < glass - 25).mean())
    P('source', tif, img.shape, '| crop', C, '| Pillow', PIL.__version__, '| tissue fraction %.3f' % tf)
    variants = [('lossless', 0)] + [(('lossy-dB', float(v[1:])) if v[0] == 'd' else ('lossy', float(v))) for v in specs]; rows = []
    for name, y0, x0, frac in crops:
        rgb = img[y0:y0 + C, x0:x0 + C]; npx = C * C; im = Image.fromarray(rgb); ref = rgb.astype(np.int32)
        P('\n== crop %-9s at row %d col %d (tissue fraction %.2f) t=%.0fs' % (name, y0, x0, frac, time.time() - t0))
        for mode, ratio in variants:
            b = enc(im, mode, ratio); nbytes = b.tell(); b.seek(0)
            dec = np.asarray(Image.open(b).convert('RGB')).astype(np.int32); E = dec - ref
            hE = [h0(E[..., k]) for k in range(3)]; dem, dep, dex = de76_sample(dec, ref)
            r = dict(crop=name, mode=mode, ratio=ratio, bytes=nbytes, bits_per_pixel=8.0 * nbytes / npx, exact_all_channels=float((E == 0).all(-1).mean()),
                     bias_R=float(E[..., 0].mean()), bias_G=float(E[..., 1].mean()), bias_B=float(E[..., 2].mean()),
                     rms_R=float(np.sqrt((E[..., 0] ** 2).mean())), rms_G=float(np.sqrt((E[..., 1] ** 2).mean())), rms_B=float(np.sqrt((E[..., 2] ** 2).mean())),
                     maxabs=int(np.abs(E).max()), H_E_per_channel_mean=float(np.mean(hE)), dE76_mean=dem, dE76_p99=dep, dE76_max=dex)
            rows.append(r)
            P('  %-8s %5s  %.3f b/px (1:%.1f) | exact %.3f | bias %+.2f %+.2f %+.2f | rms %.2f %.2f %.2f | max %d | H(E) %.2f | dE76 mean %.2f p99 %.2f max %.1f'
              % (mode, ('%g' % ratio) if mode != 'lossless' else '-', r['bits_per_pixel'], 3.0 * npx / nbytes, r['exact_all_channels'], r['bias_R'], r['bias_G'], r['bias_B'], r['rms_R'], r['rms_G'], r['rms_B'], r['maxabs'], r['H_E_per_channel_mean'], dem, dep, dex))
    with open(os.path.join(outdir, 'errors.csv'), 'w', newline='') as f: w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    P('\n=== summary (tissue = mean of %d crops; slide estimate with tissue fraction %.3f)' % (ntissue, tf))
    for mode, ratio in variants:
        t = [r for r in rows if r['mode'] == mode and r['ratio'] == ratio and r['crop'].startswith('tissue')]; g = [r for r in rows if r['mode'] == mode and r['ratio'] == ratio and r['crop'] == 'glass']
        m = lambda k: sum(r[k] for r in t) / len(t); est = H * W * (tf * m('bits_per_pixel') + (1 - tf) * g[0]['bits_per_pixel']) / 8 / 1e6 if g else float('nan')
        P('  %-8s %5s tissue: %.3f b/px rms %.2f/%.2f/%.2f max %.0f dE76 %.2f p99 %.2f H(E) %.2f | glass %.3f b/px | slide estimate %.0f MB'
          % (mode, ('%g' % ratio) if mode != 'lossless' else '-', m('bits_per_pixel'), m('rms_R'), m('rms_G'), m('rms_B'), m('maxabs'), m('dE76_mean'), m('dE76_p99'), m('H_E_per_channel_mean'), g[0]['bits_per_pixel'] if g else float('nan'), est))
    P('\ntotal %.0fs' % (time.time() - t0))
if __name__ == '__main__': main()
