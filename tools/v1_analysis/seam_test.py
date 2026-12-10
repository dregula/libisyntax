# Tile-seam test: are there visible or measurable discontinuities at 256 x 256 tile/frame boundaries when each tile is coded independently?
#   .venv/bin/python3 -B -I tools/v1_analysis/seam_test.py <uncompressed.tif> <outdir> [crop=4096] [ntissue=3]
# Region: the largest whole number of 256-px frames of DICOM layer 0 that fits inside each tissue crop, on the frame grid the transcoder needs ((i0+3) % 32 == 0), so the Q2 pipeline rows use
# exactly the pipeline_added_error.py frames. Every codec row below codes each 256 x 256 tile as its OWN stream (JPEG: separate files; JPEG 2000: separate codestreams, mirror at tile edges):
#   JPEG Q90 4:4:4, Q90 4:2:0 (tile size is a multiple of 8 and 16, so the block grid is unaffected), JPEG 2000 lossy 12:1 and 8:1, Q2 + our pipeline (variant D, chroma LL shift 5,3, per-frame wavelet-domain conversion),
#   and controls: JPEG 2000 12:1 coded as ONE stream over the whole region, and Q2 alone (iSyntax decode, no tiles).
# Measures (reference = the uncompressed region): (1) rms error by distance to the nearest tile boundary, relative to the interior (>= 16 px); (2) tile-boundary gradient ratio of the decoded luma, divided
# by the original's (1.00 = no seam), with a control line at phase 100; (3) tile-to-tile step of the mean luma error across a boundary (8-px bands each side), rms over boundary segments, against the same quantity
# on interior lines (phase 128), and the same for chroma (B minus luma). Montage: 64 x 64 windows centred on tile corners with strong edges, 5x nearest, red ticks mark the boundaries.
import sys, os, io, time, csv
import numpy as np, tifffile
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pipeline_added_error as pae
from encode_uncompressed_q2 import rgb2ycocg, choose_crops, Q2
from forward_encode_test import philips_forward, quant_deadzone
F = 256
def luma(a): return 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]
def enc_jpeg(t, q, ss): b = io.BytesIO(); Image.fromarray(t).save(b, 'JPEG', quality=q, subsampling=ss, optimize=False); b.seek(0); return np.asarray(Image.open(b).convert('RGB'))
def enc_jp2(t, ratio): b = io.BytesIO(); Image.fromarray(t).save(b, 'JPEG2000', no_jp2=True, irreversible=True, quality_mode='rates', quality_layers=[ratio], mct=1, num_resolutions=6, codeblock_size=(64, 64)); b.seek(0); return np.asarray(Image.open(b).convert('RGB'))
def tiled(img, fn):
    out = np.zeros(img.shape, dtype=np.int32); n = img.shape[0]
    for y in range(0, n, F):
        for x in range(0, n, F): out[y:y + F, x:x + F] = fn(np.ascontiguousarray(img[y:y + F, x:x + F]))
    return out
def grad_ratio(L, phase):
    r = []
    for ax in (0, 1):
        g = np.abs(np.diff(L, axis=ax)); idx = np.arange(g.shape[ax]); b = (idx % F) == phase
        gb = np.take(g, np.where(b)[0], axis=ax).mean(); go = np.take(g, np.where(~b)[0], axis=ax).mean(); r.append(gb / go)
    return float(np.mean(r))
def dc_step(Ee, phase):
    """rms over segments of [mean error in the 8 px after a line] - [mean error in the 8 px before it]; lines at multiples of F plus phase (phase 0 = tile boundary, 128 = tile interior)."""
    n = Ee.shape[0]; st = []
    for k in range(1, n // F):
        b = k * F + (phase if phase < F // 2 else phase - F)
        for fy in range(0, n, F):
            st.append(Ee[fy:fy + F, b:b + 8].mean() - Ee[fy:fy + F, b - 8:b].mean()); st.append(Ee[b:b + 8, fy:fy + F].mean() - Ee[b - 8:b, fy:fy + F].mean())
    return float(np.sqrt(np.mean(np.square(st))))
def seam_metrics(dec, orig):
    n = orig.shape[0]; E = dec - orig.astype(np.int32); Ld = luma(dec); Lo = luma(orig.astype(np.float64)); t = np.arange(n) % F; dd = np.minimum(t, F - 1 - t); dm = np.minimum(dd[:, None], dd[None, :])
    e2 = (E ** 2).mean(-1); inter = np.sqrt(e2[dm >= 16].mean()); r = dict(rms_interior=float(inter))
    for nm, sel in (('d0', dm == 0), ('d1_3', (dm >= 1) & (dm <= 3)), ('d4_7', (dm >= 4) & (dm <= 7)), ('d8_15', (dm >= 8) & (dm <= 15))): r['rms_ratio_' + nm] = float(np.sqrt(e2[sel].mean()) / inter)
    r['grad_ratio_seam'] = grad_ratio(Ld, F - 1) / grad_ratio(Lo, F - 1); r['grad_ratio_control_p100'] = grad_ratio(Ld, 100) / grad_ratio(Lo, 100)
    El = Ld - Lo; Ec = (dec[..., 2] - Ld) - (orig[..., 2] - Lo)
    r['dc_step_luma_seam'] = dc_step(El, 0); r['dc_step_luma_interior'] = dc_step(El, 128); r['dc_step_chroma_seam'] = dc_step(Ec, 0); r['dc_step_chroma_interior'] = dc_step(Ec, 128); return r
def main():
    tif, outdir = sys.argv[1], sys.argv[2]; C = int(sys.argv[3]) if len(sys.argv) > 3 else 4096; nt = int(sys.argv[4]) if len(sys.argv) > 4 else 3
    S = 6; pad = (3 << S) - 3; os.makedirs(outdir, exist_ok=True); t0 = time.time(); log = open(os.path.join(outdir, 'report.txt'), 'w')
    def P(*a):
        s = ' '.join(str(x) for x in a); print(s, flush=True); log.write(s + '\n'); log.flush()
    with tifffile.TiffFile(tif) as t: img = t.pages[0].asarray()
    crops, glass = choose_crops(img, C, nt); crops = [c for c in crops if c[0].startswith('tissue')]; rows = []; mont = {}
    for ci, (name, y0, x0, frac) in enumerate(crops):
        rgb = img[y0:y0 + C, x0:x0 + C]; Hp = C + 2 * pad
        lo0, hi = pae.region(Hp, pad, 0, 0); lo = lo0 + ((-(lo0 + 3)) % 32); n = ((hi - lo) // F) * F; off = lo - lo0; orig = np.ascontiguousarray(rgb[off:off + n, off:off + n])
        P('\n== %s (row %d col %d): region %d x %d = %d frames, offset %d; t=%.0fs' % (name, y0, x0, n, n, (n // F) ** 2, off, time.time() - t0))
        planes = rgb2ycocg(rgb); outs = []
        for c in range(3):
            p = np.zeros((Hp, Hp), dtype=np.int32); p[pad:pad + C, pad:pad + C] = planes[c]; fw, LL = philips_forward(p, 0, 0, S)
            q = {s: {b: (quant_deadzone(fw[s][b][0], *Q2[c].get(s, (0, 0))) if Q2[c].get(s) else fw[s][b][0], 0, 0) for b in ('HL', 'LH', 'HH')} for s in range(S)}
            outs.append(pae.decode_levels(q, LL, Hp, Hp, S)[0][lo:lo + n, lo:lo + n]); del fw, q
        Y, Co, Cg = outs; q2only = pae.sdk_rgb(Y, Co, Cg).astype(np.int32)
        pl = [np.zeros((n, n), dtype=np.int32) for _ in range(2)]
        for fy in range(0, n, F):
            for fx in range(0, n, F):
                sl = (slice(fy, fy + F), slice(fx, fx + F)); cb, cr = pae.convert_pyr(pae.full_pyramid(Co[sl], pae.D), pae.full_pyramid(Cg[sl], pae.D), True); pl[0][sl] = pae.inv_pix(cb); pl[1][sl] = pae.inv_pix(cr)
        pipe = pae.to_rgb(Y - 128, pl[0] + 5, pl[1] + 3).astype(np.int32)
        dec = {'JPEG Q90 4:4:4 tiled': tiled(orig, lambda t: enc_jpeg(t, 90, 0)), 'JPEG Q90 4:2:0 tiled': tiled(orig, lambda t: enc_jpeg(t, 90, 2)), 'JPEG2000 12:1 tiled': tiled(orig, lambda t: enc_jp2(t, 12)),
               'JPEG2000 8:1 tiled': tiled(orig, lambda t: enc_jp2(t, 8)), 'JPEG2000 12:1 whole (control)': enc_jp2(orig, 12).astype(np.int32), 'Q2 + pipeline D (tiled)': pipe, 'Q2 alone (control)': q2only}
        for cn, d in dec.items():
            r = seam_metrics(np.asarray(d).astype(np.int32), orig); r.update(crop=name, codec=cn); rows.append(r)
            P('  %-30s rms interior %.2f | ratio d0 %.2f d1-3 %.2f d4-7 %.2f d8-15 %.2f | grad ratio seam %.3f (ctrl %.3f) | DC step luma %.2f (interior %.2f) chroma %.2f (interior %.2f)'
              % (cn, r['rms_interior'], r['rms_ratio_d0'], r['rms_ratio_d1_3'], r['rms_ratio_d4_7'], r['rms_ratio_d8_15'], r['grad_ratio_seam'], r['grad_ratio_control_p100'], r['dc_step_luma_seam'], r['dc_step_luma_interior'], r['dc_step_chroma_seam'], r['dc_step_chroma_interior']))
        if ci == 0:
            mont['orig'] = orig; mont['dec'] = dec; Lo = luma(orig.astype(np.float64)); gm = np.hypot(ndi.sobel(Lo, 0), ndi.sobel(Lo, 1)); cs = []
            for cy in range(F, n, F):
                for cx in range(F, n, F): cs.append((gm[cy - 32:cy + 32, cx - 32:cx + 32].mean(), cy, cx))
            cs.sort(reverse=True); mont['corners'] = [(c[1], c[2]) for c in cs[:2]]
    keys = list(rows[0].keys())
    with open(os.path.join(outdir, 'seams.csv'), 'w', newline='') as f: w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(rows)
    P('\n=== summary (mean over %d tissue crops)' % len(crops))
    for cn in dec:
        t = [r for r in rows if r['codec'] == cn]; m = lambda k: sum(r[k] for r in t) / len(t)
        P('  %-30s rms ratio at boundary d0 %.2f d1-3 %.2f d4-7 %.2f | grad ratio seam %.3f (ctrl %.3f) | DC step luma seam %.2f vs interior %.2f, chroma seam %.2f vs interior %.2f'
          % (cn, m('rms_ratio_d0'), m('rms_ratio_d1_3'), m('rms_ratio_d4_7'), m('grad_ratio_seam'), m('grad_ratio_control_p100'), m('dc_step_luma_seam'), m('dc_step_luma_interior'), m('dc_step_chroma_seam'), m('dc_step_chroma_interior')))
    names = ['orig'] + list(mont['dec'].keys()); sc = 5; W = 64 * sc; mg = 8
    for wi, (cy, cx) in enumerate(mont['corners']):
        cv = Image.new('RGB', (mg + 2 * W + 4, mg + W * len(names)), 'white'); d = ImageDraw.Draw(cv)
        for i, nme in enumerate(names):
            a = (mont['orig'] if nme == 'orig' else mont['dec'][nme])[cy - 32:cy + 32, cx - 32:cx + 32].astype(np.int32); e = np.clip(np.abs(a - mont['orig'][cy - 32:cy + 32, cx - 32:cx + 32]) * 8, 0, 255).astype(np.uint8)
            y = mg + i * W; cv.paste(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).resize((W, W), Image.NEAREST), (mg, y)); cv.paste(Image.fromarray(e).resize((W, W), Image.NEAREST), (mg + W + 4, y))
            d.line([(0, y + 32 * sc), (mg - 2, y + 32 * sc)], fill='red', width=2)                          # horizontal boundary tick, left margin
            d.rectangle([mg, y, mg + 150, y + 12], fill='black'); d.text((mg + 2, y), nme, fill='white')
        for xx in (mg + 32 * sc, mg + W + 4 + 32 * sc): d.line([(xx, 0), (xx, mg - 2)], fill='red', width=2)          # vertical boundary ticks, top margin
        cv.save(os.path.join(outdir, 'seam_montage_corner%d_row%d_col%d.png' % (wi + 1, cy, cx))); P('seam montage %d: tile corner at region row %d col %d (boundaries at the red ticks)' % (wi + 1, cy, cx))
    P('total %.0fs' % (time.time() - t0))
if __name__ == '__main__': main()
