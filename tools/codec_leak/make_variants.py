# Codec-leak experiment, step 1: write matched 224-px tiles of every codec variant from the SAME original crop.
#   HF_HOME=$PWD/models ./venv/bin/python -I make_variants.py <uncompressed.tif> <outdir> [crop=4096] [ntissue=3] [skip_glass=0] [crop_index=all]
# Plan: libisyntax/docs/Codec_Leak_Experiment_Plan_Claude.md (sections 2 and 3). Read-only on the TIFF and on the libisyntax repo (imports its NumPy functions).
# Per crop and variant: codec applied to the WHOLE crop, then tiles cut on a 16-px grid, at least MARGIN px from the crop border (the Q2 simulation zero-pads).
# Output: <outdir>/<slide>/crop<k>/<variant>.npy  uint8 (N,224,224,3), tiles.csv (y,x in slide coordinates, tissue fraction), timings.csv, meta.json.
import sys, os, io, time, json, csv, hashlib
sys.path.insert(0, '/home/regula/source/dregula/libisyntax/tools/v1_analysis')
import numpy as np, tifffile, PIL
from PIL import Image
from scipy.ndimage import gaussian_filter
import encode_uncompressed_q2 as q2
import pipeline_added_error as pae       # decode_levels, convert_pyr, inv_pix, to_rgb, region; the verified NumPy model of the DICOM pipeline's colour route
from windowed_idwt_halo import full_pyramid
from skimage.color import rgb2hed, hed2rgb

T, MARGIN, STEP = 224, 64, 224            # tile size, border margin, tile stride (224 = 14 x 16, so every tile origin is 16-aligned)
S = 6                                      # wavelet levels, as in the stage-1 study

_CACHE = {}
def q2_outs(rgb):
    """Philips Q2 encode + iSyntax-style decode, returning out_s planes (Y, Co, Cg) for every scale s; cached per crop (the id of the array is the key)."""
    key = id(rgb)
    if key in _CACHE: return _CACHE[key]
    h, w, _ = rgb.shape; pad = (3 << S) - 3; Hp, Wp = h + 2 * pad, w + 2 * pad; planes = q2.rgb2ycocg(rgb); outs = []
    for c in range(3):
        padded = np.zeros((Hp, Wp), dtype=np.int32); padded[pad:pad + h, pad:pad + w] = planes[c]; fw, LL = q2.philips_forward(padded, 0, 0, S)
        qd = {s: {b: (q2.quant_deadzone(fw[s][b][0], *q2.Q2[c].get(s, (0, 0))) if q2.Q2[c].get(s) else fw[s][b][0], 0, 0) for b in ('HL', 'LH', 'HH')} for s in range(S)}
        outs.append(pae.decode_levels(qd, LL, Hp, Wp, S)); del fw, qd
    _CACHE.clear(); _CACHE[key] = outs; return outs

def q2_variant(rgb):
    """V1: Philips Q2 + iSyntax decode with the truncating inverse (the SDK convention); same pixels as the 'Q2' variant of encode_uncompressed_q2.py (check below)."""
    h, w, _ = rgb.shape; pad = (3 << S) - 3; outs = q2_outs(rgb)
    # crop pixel i is out_0 index i + pad - 1 (decode_like_isyntax: pix[1:,1:] = final[:-1,:-1], then crop at pad)
    Y, Co, Cg = (outs[c][0][pad - 1:pad - 1 + h, pad - 1:pad - 1 + w] for c in range(3))
    return q2.ycocg2rgb(np.abs(Y), Co, Cg).clip(0, 255).astype(np.uint8)

def geometry(C):
    """out_0 region the pipeline model covers, in crop coordinates: [off, off+n) in both axes (frame origin must satisfy (i0 + 3) % 2^D == 0)."""
    pad = (3 << S) - 3; Hp = C + 2 * pad; lo0, hi = pae.region(Hp, pad, 0, 0); lo = lo0 + ((-(lo0 + 3)) % (1 << pae.D)); n = ((hi - lo) // pae.F) * pae.F
    return lo - lo0, n, lo

def pipeline_variant(rgb, kb, kr):
    """V9/V10: the DICOM pipeline's colour route (per 256-px frame, D = 5: standard 5/3 forward of Co, Cg; wavelet-domain Cb, Cr with truncating halves; optional constants kb, kr on the
    Cb, Cr planes = LL shift; inverse RCT), exactly as tools/v1_analysis/pipeline_added_error.py variants A and D. Pixels outside the model region stay 0 and are never tiled."""
    C = rgb.shape[0]; off, n, lo = geometry(C); outs = q2_outs(rgb); Y, Co, Cg = (outs[c][0][lo:lo + n, lo:lo + n] for c in range(3))
    cbp = np.zeros((n, n), dtype=np.int32); crp = np.zeros((n, n), dtype=np.int32)
    for fy in range(0, n, pae.F):
        for fx in range(0, n, pae.F):
            sl = (slice(fy, fy + pae.F), slice(fx, fx + pae.F)); cb, cr = pae.convert_pyr(full_pyramid(Co[sl], pae.D), full_pyramid(Cg[sl], pae.D), True)
            cbp[sl] = pae.inv_pix(cb); crp[sl] = pae.inv_pix(cr)
    out = np.zeros(rgb.shape, dtype=np.uint8); out[off:off + n, off:off + n] = pae.to_rgb(Y - 128, cbp + kb, crp + kr).astype(np.uint8); return out

# eosin / haematoxylin density change through colour deconvolution, applied as a DELTA so that everything else stays bit-identical to the original
def stain_variant(rgb, which, factor):
    hed = rgb2hed(rgb); a = hed.copy(); a[..., which] *= factor
    d = (hed2rgb(a) - hed2rgb(hed)) * 255.0; return np.clip(np.rint(rgb.astype(np.float32) + d), 0, 255).astype(np.uint8)

def jpeg(rgb, q, ss):
    b = io.BytesIO(); Image.fromarray(rgb).save(b, 'JPEG', quality=q, subsampling=ss, optimize=False); b.seek(0); return np.asarray(Image.open(b).convert('RGB')), b.getbuffer().nbytes

def j2k(rgb, mode, ratio=None):
    b = io.BytesIO(); kw = dict(no_jp2=True, num_resolutions=6, codeblock_size=(64, 64), mct=1); im = Image.fromarray(rgb)
    if mode == 'lossless': im.save(b, 'JPEG2000', irreversible=False, **kw)
    else: im.save(b, 'JPEG2000', irreversible=True, quality_mode='rates', quality_layers=[ratio], **kw)
    n = b.getbuffer().nbytes; b.seek(0); return np.asarray(Image.open(b).convert('RGB')), n

def gain(rgb, g):
    f = np.array([1 + g, 1.0, 1 - g], dtype=np.float32); return np.clip(np.rint(rgb.astype(np.float32) * f), 0, 255).astype(np.uint8)
def blur(rgb, sigma): return np.clip(np.rint(np.stack([gaussian_filter(rgb[..., k].astype(np.float32), sigma) for k in range(3)], -1)), 0, 255).astype(np.uint8)
def noise(rgb, sigma, seed): return np.clip(np.rint(rgb.astype(np.float32) + np.random.default_rng(seed).normal(0, sigma, rgb.shape)), 0, 255).astype(np.uint8)

def variants(rgb, seed):
    """name -> (function returning (pixels, bytes or None)). Order matters only for the timing table."""
    return [('V0_orig', lambda: (rgb, None)), ('V1_Q2', lambda: (q2_variant(rgb), None)),
            ('V3_jpeg75_444', lambda: jpeg(rgb, 75, 0)), ('V4_jpeg90_444', lambda: jpeg(rgb, 90, 0)), ('V5_jpeg95_444', lambda: jpeg(rgb, 95, 0)),
            ('V6_jpeg90_420', lambda: jpeg(rgb, 90, 2)), ('V7_j2k_12to1', lambda: j2k(rgb, 'lossy', 12)), ('V8_j2k_8to1', lambda: j2k(rgb, 'lossy', 8)),
            ('V9_pipe_noshift', lambda: (pipeline_variant(rgb, 0, 0), None)), ('V10_pipe_shift5_3', lambda: (pipeline_variant(rgb, 5, 3), None)),
            ('N1_gain1pct', lambda: (gain(rgb, 0.01), None)), ('N2_gain2pct', lambda: (gain(rgb, 0.02), None)), ('N3_gain4pct', lambda: (gain(rgb, 0.04), None)),
            ('N4_blur0.5', lambda: (blur(rgb, 0.5), None)), ('N5_noise1', lambda: (noise(rgb, 1.0, seed), None)),
            ('N6_eosin-15pct', lambda: (stain_variant(rgb, 1, 0.85), None)), ('N7_eosin+15pct', lambda: (stain_variant(rgb, 1, 1.15), None)),
            ('N8_haem-15pct', lambda: (stain_variant(rgb, 0, 0.85), None)), ('N9_haem+15pct', lambda: (stain_variant(rgb, 0, 1.15), None))]

def main():
    tif, outdir = sys.argv[1], sys.argv[2]; C = int(sys.argv[3]) if len(sys.argv) > 3 else 4096; ntissue = int(sys.argv[4]) if len(sys.argv) > 4 else 3
    only = None if len(sys.argv) <= 5 or sys.argv[5] == 'all' else [int(v) for v in sys.argv[5].split(',')]
    slide = os.path.basename(os.path.dirname(os.path.abspath(tif))); t0 = time.time()
    with tifffile.TiffFile(tif) as t: img = t.pages[0].asarray()
    crops, glass = q2.choose_crops(img, C, ntissue); print('source', tif, img.shape, 'glass %.1f' % glass, 'load %.0fs' % (time.time() - t0), flush=True)
    off, n, _lo = geometry(C); ys = [y for y in range(MARGIN, C - MARGIN - T + 1, STEP) if y >= off and y + T <= off + n]; pos = [(y, x) for y in ys for x in ys]   # common tile set: inside the pipeline model region
    for k, (name, y0, x0, frac) in enumerate(crops):
        if only is not None and k not in only: continue
        od = os.path.join(outdir, slide, 'crop%d' % k); os.makedirs(od, exist_ok=True); rgb = np.ascontiguousarray(img[y0:y0 + C, x0:x0 + C]); trows = []
        sub = rgb[::4, ::4].astype(np.float32).mean(-1)
        for (y, x) in pos: trows.append(dict(y=y0 + y, x=x0 + x, tissue=float((sub[y // 4:(y + T) // 4, x // 4:(x + T) // 4] < glass - 25).mean())))
        with open(os.path.join(od, 'tiles.csv'), 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=['y', 'x', 'tissue']); w.writeheader(); w.writerows(trows)
        timings = []; sizes = {}
        for vname, fn in variants(rgb, seed=k):
            ts = time.time(); pix, nb = fn(); dt = time.time() - ts
            tiles = np.stack([pix[y:y + T, x:x + T] for (y, x) in pos]); np.save(os.path.join(od, vname + '.npy'), tiles)
            ident = bool((pix == rgb).all()); timings.append((vname, dt, nb, ident)); sizes[vname] = nb
            print('crop%d %-9s %-15s %6.1fs  bytes=%s  identical_to_original=%s' % (k, name, vname, dt, nb, ident), flush=True)
        # identity control for the plan: Q2 pixels through lossless JPEG 2000 must come back bit for bit
        q2pix = np.load(os.path.join(od, 'V1_Q2.npy'))[0]; rt, _ = j2k(np.ascontiguousarray(q2pix), 'lossless'); print('identity control (Q2 tile through lossless J2K) exact:', bool((rt == q2pix).all()), flush=True)
        with open(os.path.join(od, 'timings.csv'), 'w', newline='') as f:
            w = csv.writer(f); w.writerow(['variant', 'seconds', 'bytes', 'identical_to_original']); w.writerows(timings)
        json.dump(dict(slide=slide, tif=os.path.abspath(tif), crop_index=k, crop_name=name, y0=y0, x0=x0, size=C, tissue_fraction=frac, glass_level=float(glass), tile=T, margin=MARGIN,
                       n_tiles=len(pos), versions=dict(numpy=np.__version__, pillow=PIL.__version__, tifffile=tifffile.__version__), q2_levels=S), open(os.path.join(od, 'meta.json'), 'w'), indent=1)
        print('crop%d done, %.0fs total' % (k, time.time() - t0), flush=True)

if __name__ == '__main__':
    main()
