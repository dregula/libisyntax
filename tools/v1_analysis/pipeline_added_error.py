# Predict the error that the iSyntax -> DICOM JPEG 2000 lossless pipeline adds on top of Philips' Q2 quantization, entirely in the wavelet domain.
#   .venv/bin/python3 -B -I tools/v1_analysis/pipeline_added_error.py <uncompressed.tif> <outdir> [crop=4096] [ntissue=3] [layers=0,1,2,3]
# Simulation (NumPy; Pillow/OpenJPEG for the coded sizes; no decoder code):
#   source RGB crop -> YCoCg (Philips rgb2ycocg.m, fix) -> Philips forward 5/3, 6 levels, zero padded -> Q2 -> iSyntax-style decode: planes out_k (k = DICOM layer)
#   "iSyntax / SDK" reference RGB = truncating YCoCg->RGB of out_k (Philips SDK convention), clamped.
#   Pipeline = per 256 x 256 frame of out_k: standard JPEG 2000 5/3 forward, D = 5 levels, mirror at the frame edges (exact copy of what the transcoder reproduces,
#   docs/iSyntax_to_DICOM_WSI_Transcoding_Claude.md) -> wavelet-domain conversion of every band exactly as src/transcode/strip_transcoder.cpp colour_convert
#   (Cb = -qhalf(Co) - Cg, Cr = Cb + Co, Y' = Y, DC shift -128 on the LL of Y', optional constants kb, kr added to the LL of Cb, Cr) -> lossless JPEG 2000 (inverse 5/3)
#   -> viewer: inverse RCT (G = Y - ((Cb+Cr)>>2), R = Cr + G, B = Cb + G) + 128, clamp.
# Frame grid: the frame origin i0 in out_k must satisfy (i0 + 3) % 2^D == 0, otherwise the J2K coefficients are not the stored (sparse) ones and everything below is wrong.
# Facts used: a constant added to the LL band is a constant added to every pixel of the frame (exact for the reversible 5/3), so the shifted variants are the
# unshifted variant plus kb, kr on the Cb, Cr pixel planes. The coded size is a real OpenJPEG lossless encode (Pillow) of the pipeline's RGB output as
# 5 levels, 64 x 64 code-blocks, one codestream per frame (the same parameters as encode_frame in the transcoder), of the UNCLAMPED pipeline planes Y' - 128, Cb, Cr
# (coded as three single-component 16-bit streams minus two empty-frame headers; Pillow cannot write signed 3-component streams; 0.02 % off a true 3-component stream).
import sys, os, io, time, csv, collections
import numpy as np, tifffile
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from encode_uncompressed_q2 import rgb2ycocg, fix2, choose_crops, h0, lab, Q2, de76_sample
from forward_encode_test import philips_forward, quant_deadzone
from windowed_idwt_halo import lift_axis, need, full_pyramid, inv_pyramid

D, F = 5, 256
def decode_levels(fw, LL, Hp, Wp, S):
    """iSyntax-style inverse (as encode_uncompressed_q2.decode_like_isyntax) but returns out_s for every scale s."""
    top = S - 1; cur = np.zeros((need(Hp, top), need(Wp, top)), dtype=np.int32); a = LL[0]; cur[:a.shape[0], :a.shape[1]] = a; outs = {}
    for s in range(top, -1, -1):
        n_r, n_c = need(Hp, s), need(Wp, s); bands = []
        for b in ('HL', 'LH', 'HH'):
            arr = fw[s][b][0]; z = np.zeros((n_r, n_c), dtype=np.int32); z[:arr.shape[0], :arr.shape[1]] = arr; bands.append(z)
        cur = cur[:n_r, :n_c]; out = lift_axis(lift_axis(cur, bands[0], 1), lift_axis(bands[1], bands[2], 1), 0); outs[s] = out
        nxt = np.zeros_like(out); nxt[1:, 1:] = out[:-1, :-1]; cur = nxt
    return outs
def region(Hp, pad, k, margin):
    lo = -(-(pad + 2) // (1 << k)) - 3 + margin; hi = (Hp - pad - 1 + 2) // (1 << k) - 3 - margin; return lo, hi + 1       # out_k[lo:hi] lies inside the real image
def qh(x, trunc): return fix2(x) if trunc else (x >> 1)
def convert_pyr(Co, Cg, trunc):
    """wavelet-domain conversion of the pyramids of Co and Cg (lists as full_pyramid returns); returns the pyramids of Cb and Cr."""
    def cv(co, cg): cb = -qh(co, trunc) - cg; return cb, cb + co
    cbL, crL = cv(Co[0], Cg[0]); lvb = []; lvr = []
    for (a1, a2, a3), (b1, b2, b3) in zip(Co[1], Cg[1]):
        r = [cv(a, b) for a, b in ((a1, b1), (a2, b2), (a3, b3))]; lvb.append(tuple(x[0] for x in r)); lvr.append(tuple(x[1] for x in r))
    return (cbL, lvb), (crL, lvr)
def inv_pix(pyr): return inv_pyramid(pyr[0], pyr[1])
def to_rgb(Yc, Cb, Cr):
    G = Yc - ((Cb + Cr) >> 2); R = Cr + G; B = Cb + G; return np.clip(np.stack([R, G, B], -1) + 128, 0, 255)
def sdk_rgb(Y, Co, Cg):
    Y = np.abs(Y); t = Y - fix2(Cg); G = Cg + t; B = t - fix2(Co); R = B + Co; return np.clip(np.stack([R, G, B], -1), 0, 255)
def _enc1(a):
    b = io.BytesIO(); Image.fromarray((a.astype(np.int32) + 32768).astype(np.uint16)).save(b, format='JPEG2000', no_jp2=True, irreversible=False, mct=0, num_resolutions=D + 1, codeblock_size=(64, 64)); return b.tell()
_HDR = None
def jp2_bytes_planes(Yc, Cb, Cr):
    """lossless JPEG 2000 size of one frame's three planes (the unclamped pipeline components Y' - 128, Cb, Cr): three single-component codestreams (Pillow cannot write signed
    3-component streams) minus two empty-frame headers; checked against a true 3-component RCT stream on test data: 0.02 % difference."""
    global _HDR
    if _HDR is None: _HDR = _enc1(np.zeros((F, F), dtype=np.int32))
    return _enc1(Yc) + _enc1(Cb) + _enc1(Cr) - 2 * _HDR
def metrics(out, ref):
    E = out.astype(np.int32) - ref.astype(np.int32); hE = [h0(E[..., k]) for k in range(3)]
    dem, dep, _ = de76_sample(out, ref)
    return dict(exact=float((E == 0).all(-1).mean()), bias_R=float(E[..., 0].mean()), bias_G=float(E[..., 1].mean()), bias_B=float(E[..., 2].mean()),
                rms_R=float(np.sqrt((E[..., 0] ** 2).mean())), rms_G=float(np.sqrt((E[..., 1] ** 2).mean())), rms_B=float(np.sqrt((E[..., 2] ** 2).mean())), maxabs=int(np.abs(E).max()),
                H_ch=float(np.mean(hE)), H_joint=h0(E[..., 0] + 511 * (E[..., 1] + 255) + 511 * 511 * (E[..., 2] + 255)), dE_mean=dem, dE_p99=dep)

def main():
    tif, outdir = sys.argv[1], sys.argv[2]; C = int(sys.argv[3]) if len(sys.argv) > 3 else 4096; ntissue = int(sys.argv[4]) if len(sys.argv) > 4 else 3
    layers = [int(v) for v in sys.argv[5].split(',')] if len(sys.argv) > 5 else [0, 1, 2, 3]
    S = 6; pad = (3 << S) - 3; os.makedirs(outdir, exist_ok=True); t0 = time.time(); log = open(os.path.join(outdir, 'report.txt'), 'w')
    def P(*a):
        s = ' '.join(str(x) for x in a); print(s, flush=True); log.write(s + '\n'); log.flush()
    with tifffile.TiffFile(tif) as t: img = t.pages[0].asarray()
    crops, glass = choose_crops(img, C, ntissue); P('source', tif, img.shape, '| crop', C, '| iSyntax levels', S, '| frame', F, 'D', D, '| layers', layers)
    # variants: name -> (trunc, kb, kr); the shifted ones are offsets of the unshifted pixel planes; 'E' = per layer integer bias correction measured below
    var = collections.OrderedDict([('A trunc, no shift', (True, 0, 0)), ('B trunc, shift 6,4', (True, 6, 4)), ('C floor, no shift', (False, 0, 0)), ('D trunc, shift 5,3', (True, 5, 3)), ('E trunc, bias-corrected', (True, None, None))])
    rows = []; bias_acc = collections.defaultdict(lambda: np.zeros(3)); keep = {}
    for name, y0, x0, frac in crops:
        rgb = img[y0:y0 + C, x0:x0 + C]; h = w = C; Hp, Wp = h + 2 * pad, w + 2 * pad
        P('\n== crop %-9s at row %d col %d (tissue fraction %.2f) t=%.0fs' % (name, y0, x0, frac, time.time() - t0))
        planes = rgb2ycocg(rgb); outs = []
        for c in range(3):
            padded = np.zeros((Hp, Wp), dtype=np.int32); padded[pad:pad + h, pad:pad + w] = planes[c]; fw, LL = philips_forward(padded, 0, 0, S); del padded
            q = {s: {b: (quant_deadzone(fw[s][b][0], *Q2[c].get(s, (0, 0))) if Q2[c].get(s) else fw[s][b][0], 0, 0) for b in ('HL', 'LH', 'HH')} for s in range(S)}
            outs.append(decode_levels(q, LL, Hp, Wp, S)); del fw, q
        for k in layers:
            lo0, hi = region(Hp, pad, k, 0 if k == 0 else 6); lo = lo0 + ((-(lo0 + 3)) % (1 << D)); n = ((hi - lo) // F) * F      # frame origin must satisfy (i0 + 3) % 2^D == 0
            if n < F: continue
            Y, Co, Cg = (outs[c][k][lo:lo + n, lo:lo + n] for c in range(3)); ref = sdk_rgb(Y, Co, Cg)
            off = lo - lo0; orig = rgb[off:off + n, off:off + n] if k == 0 else None          # out_0[i] sits at padded position i + 1, the crop starts at padded position pad
            P('  layer %d: plane %dx%d (%d frames), t=%.0fs' % (k, n, n, (n // F) ** 2, time.time() - t0))
            pl = {tr: [np.zeros((n, n), dtype=np.int32) for _ in range(2)] for tr in (True, False)}
            for fy in range(0, n, F):
                for fx in range(0, n, F):
                    sl = (slice(fy, fy + F), slice(fx, fx + F)); co = full_pyramid(Co[sl], D); cg = full_pyramid(Cg[sl], D)
                    for tr in (True, False):
                        cb, cr = convert_pyr(co, cg, tr); pl[tr][0][sl] = inv_pix(cb); pl[tr][1][sl] = inv_pix(cr)
            Yc = Y - 128
            # bias of the unshifted trunc variant against the exact pixel-domain chroma (what the shift constants have to cancel)
            cb_ref = -fix2(Co) - Cg; cr_ref = cb_ref + Co; bias_acc[(k, name)] = np.array([float((pl[True][0] - cb_ref).mean()), float((pl[True][1] - cr_ref).mean()), 1.0])
            keep[(k, name)] = (Yc, pl, ref, orig, Y, Co, Cg)
    # E constants per layer: mean over the tissue crops of the bias, rounded
    E = {}
    for k in layers:
        bs = [v for (kk, nm), v in bias_acc.items() if kk == k and nm.startswith('tissue')]
        if bs: E[k] = (int(round(-np.mean([b[0] for b in bs]))), int(round(-np.mean([b[1] for b in bs]))))
    P('\nper-layer constants for variant E (rounded negative mean chroma bias of the unshifted truncating variant, tissue crops): ' + ', '.join('layer %d: kb=%+d kr=%+d' % (k, *E[k]) for k in E))
    cs = collections.defaultdict(list)
    for (k, name), (Yc, pl, ref, orig, Y, Co, Cg) in keep.items():
        for vn, (tr, kb, kr) in var.items():
            if kb is None:
                if k not in E: continue
                kb, kr = E[k]
            rgbo = to_rgb(Yc, pl[tr][0] + kb, pl[tr][1] + kr)
            r = dict(crop=name, layer=k, variant=vn, **{'added_' + a: b for a, b in metrics(rgbo, ref).items()})
            if orig is not None: r.update({'total_' + a: b for a, b in metrics(rgbo, orig).items()})
            if k == 0 and vn != 'E trunc, bias-corrected':                       # real lossless JPEG 2000 size of the pipeline output, frame by frame
                Cbv, Crv = pl[tr][0] + kb, pl[tr][1] + kr; tot = sum(jp2_bytes_planes(Yc[fy:fy + F, fx:fx + F], Cbv[fy:fy + F, fx:fx + F], Crv[fy:fy + F, fx:fx + F]) for fy in range(0, Yc.shape[0], F) for fx in range(0, Yc.shape[1], F))
                r['jp2_bytes'] = tot; r['jp2_bits_per_pixel'] = 8.0 * tot / rgbo[..., 0].size
            rows.append(r)
            P('  %-9s L%d %-24s | added vs iSyntax/SDK: exact %.3f bias %+.2f %+.2f %+.2f rms %.2f %.2f %.2f max %d H(E) %.2f dE76 %.2f p99 %.2f%s%s' % (name, k, vn, r['added_exact'], r['added_bias_R'], r['added_bias_G'], r['added_bias_B'],
              r['added_rms_R'], r['added_rms_G'], r['added_rms_B'], r['added_maxabs'], r['added_H_ch'], r['added_dE_mean'], r['added_dE_p99'],
              (' | total vs original: rms %.2f %.2f %.2f dE76 %.2f H(E) %.2f' % (r['total_rms_R'], r['total_rms_G'], r['total_rms_B'], r['total_dE_mean'], r['total_H_ch'])) if 'total_dE_mean' in r else '',
              (' | JP2K lossless %.3f b/px' % r['jp2_bits_per_pixel']) if 'jp2_bits_per_pixel' in r else ''))
        if k == 0:                                                                # the Q2-only reference (what iSyntax/SDK shows) against the original
            r = dict(crop=name, layer=0, variant='Q2 only (iSyntax / SDK decode)', **{'total_' + a: b for a, b in metrics(ref, orig).items()}); rows.append(r)
    keys = []
    for r in rows:
        for k_ in r:
            if k_ not in keys: keys.append(k_)
    with open(os.path.join(outdir, 'pipeline_errors.csv'), 'w', newline='') as f: w = csv.DictWriter(f, fieldnames=keys, restval=''); w.writeheader(); w.writerows(rows)
    P('\ntotal %.0fs; outputs in %s' % (time.time() - t0, outdir))
if __name__ == '__main__': main()
