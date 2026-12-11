# Codec-leak experiment, Test D: slide colour normalisation (Macenko 2009, Reinhard 2001) applied to every variant, to test whether normalisation removes colour effects
# (eosin density, the pipeline's chroma bias) while texture effects (JPEG, Q2 sparsity) survive. Plan: docs/Codec_Leak_Experiment_Plan_Claude.md (Test D, added 2026-12-10).
#   ./venv/bin/python -I normalize_variants.py macenko|reinhard [srcdir=data] [dstdir=data_<method>]
# Each (crop, variant) is normalised on its own, as a real pipeline would see one slide: the stain parameters are FITTED on the 3584 x 3584 mosaic of the crop's tiles (subsampled
# 4x) and APPLIED to the tissue tiles only (tissue fraction > 0.5; other tiles are written as zeros and never used). Output dstdir/<slide>/crop<k>/<variant>.npy has the same layout and
# names as srcdir, so test_a / test_b / test_c / test_cnn / features.py run on it unchanged.
# Macenko: OD = -ln((I+1)/256); drop pixels with any OD < 0.15; two principal directions of the OD covariance, extreme angles at the 1st/99th percentile give the stain vectors;
#   concentrations by least squares, scaled so that the 99th percentile of each equals the reference (1.9705, 1.0308); reconstructed with the REFERENCE stain matrix of the reference
#   implementation of Macenko et al. (haematoxylin 0.5626 0.7201 0.4062, eosin 0.2159 0.8012 0.5581). The reference is fixed, not taken from our slides.
# Reinhard: CIELAB (skimage, D65); per channel mean and std of tissue pixels matched to a fixed target = the mean/std of the Slide10 V0 tissue pixels over all its crops (computed once).
import sys, os, csv, glob, shutil, numpy as np
from multiprocessing import Pool
from skimage.color import rgb2lab, lab2rgb

method = sys.argv[1]; SRC = sys.argv[2] if len(sys.argv) > 2 else 'data'; DST = sys.argv[3] if len(sys.argv) > 3 else 'data_' + method
T = 224; MARGIN = 64; TISSUE = 0.5
HE_REF = np.array([[0.5626, 0.2159], [0.7201, 0.8012], [0.4062, 0.5581]]); MAXC_REF = np.array([1.9705, 1.0308])

def mosaic(tiles, pos, step=4):
    ys = sorted({p[0] for p in pos}); xs = sorted({p[1] for p in pos}); y0, x0 = ys[0], xs[0]; Hm = (ys[-1] - y0 + T) // step; Wm = (xs[-1] - x0 + T) // step
    m = np.zeros((Hm, Wm, 3), np.uint8)
    for t, (y, x) in zip(tiles, pos): m[(y - y0) // step:(y - y0 + T) // step, (x - x0) // step:(x - x0 + T) // step] = t[::step, ::step]
    return m

def macenko_fit(img, beta=0.15, alpha=1):
    od = -np.log((img.reshape(-1, 3).astype(np.float64) + 1) / 256.0); od = od[(od > beta).all(1)]
    if len(od) < 1000: return None
    w, v = np.linalg.eigh(np.cov(od.T)); v = v[:, [1, 2]]                                   # two largest eigenvectors
    if v[0, 0] < 0: v[:, 0] *= -1
    if v[0, 1] < 0: v[:, 1] *= -1
    proj = od @ v; phi = np.arctan2(proj[:, 1], proj[:, 0]); lo, hi = np.percentile(phi, alpha), np.percentile(phi, 100 - alpha)
    a = v @ np.array([np.cos(lo), np.sin(lo)]); b = v @ np.array([np.cos(hi), np.sin(hi)]); HE = np.stack([a, b], 1) if a[0] > b[0] else np.stack([b, a], 1)
    conc = np.linalg.lstsq(HE, od.T, rcond=None)[0]; return HE, np.percentile(conc, 99, axis=1)
def macenko_apply(t, fit):
    HE, maxc = fit; od = -np.log((t.reshape(-1, 3).astype(np.float64) + 1) / 256.0); c = np.linalg.lstsq(HE, od.T, rcond=None)[0] * (MAXC_REF / maxc)[:, None]
    return np.clip(np.rint(256.0 * np.exp(-(HE_REF @ c)) - 1), 0, 255).astype(np.uint8).T.reshape(t.shape)

def tissue_mask_lab(lab):
    L = lab[..., 0]; return L < np.percentile(L, 90) - 10
def reinhard_fit(img):
    lab = rgb2lab(img); m = tissue_mask_lab(lab)
    if m.sum() < 1000: return None
    px = lab[m]; return px.mean(0), px.std(0) + 1e-6
def reinhard_apply(t, fit, target):
    (mu, sd), (tmu, tsd) = fit, target; lab = (rgb2lab(t) - mu) / sd * tsd + tmu; return np.clip(np.rint(lab2rgb(lab) * 255.0), 0, 255).astype(np.uint8)

def read_tiles(cdir):
    rows = list(csv.DictReader(open(os.path.join(cdir, 'tiles.csv')))); return [(int(r['y']), int(r['x'])) for r in rows], np.array([float(r['tissue']) for r in rows])

def task(args):
    path, dst, target = args; cdir = os.path.dirname(path); out = os.path.join(dst, os.path.relpath(path, SRC))
    if os.path.exists(out): return out
    os.makedirs(os.path.dirname(out), exist_ok=True); pos, tis = read_tiles(cdir); a = np.load(path, mmap_mode='r'); idx = np.where(tis > TISSUE)[0]; res = np.zeros(a.shape, np.uint8)
    if len(idx):
        img = mosaic(np.asarray(a), pos)
        fit = macenko_fit(img) if method == 'macenko' else reinhard_fit(img)
        for i in idx: res[i] = macenko_apply(np.asarray(a[i]), fit) if method == 'macenko' else reinhard_apply(np.asarray(a[i]), fit, target)
    np.save(out, res); return out

def reinhard_target():
    px = []
    for cdir in sorted(glob.glob(os.path.join(SRC, sorted(os.listdir(SRC))[0], 'crop*'))):
        pos, tis = read_tiles(cdir); a = np.load(os.path.join(cdir, 'V0_orig.npy'), mmap_mode='r'); idx = np.where(tis > TISSUE)[0]
        if len(idx) == 0: continue
        lab = rgb2lab(mosaic(np.asarray(a), pos)); px.append(lab[tissue_mask_lab(lab)])
    px = np.concatenate(px); return px.mean(0), px.std(0) + 1e-6

if __name__ == '__main__':
    target = reinhard_target() if method == 'reinhard' else None
    if target is not None: print('Reinhard target (Lab mean, std):', np.round(target[0], 2), np.round(target[1], 2), flush=True)
    files = sorted(p for p in glob.glob(os.path.join(SRC, '*', 'crop*', '*.npy')) if not os.path.basename(p).startswith('feat_'))
    for cdir in glob.glob(os.path.join(SRC, '*', 'crop*')):
        d = os.path.join(DST, os.path.relpath(cdir, SRC)); os.makedirs(d, exist_ok=True); shutil.copy(os.path.join(cdir, 'tiles.csv'), d); shutil.copy(os.path.join(cdir, 'meta.json'), d)
    print(len(files), 'files ->', DST, flush=True)
    with Pool(int(os.environ.get('NPROC', 12))) as p:
        for i, o in enumerate(p.imap_unordered(task, [(f, DST, target) for f in files])):
            if i % 25 == 0: print(i + 1, '/', len(files), flush=True)
