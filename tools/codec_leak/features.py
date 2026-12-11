# Codec-leak experiment, step 2: per-tile features for Test A (plan: libisyntax/docs/Codec_Leak_Experiment_Plan_Claude.md section 4).
#   HF_HOME=$PWD/models ./venv/bin/python -I features.py classical|dino [datadir=data]
# Writes <datadir>/<slide>/crop<k>/feat_<kind>_<variant>.npy for TISSUE tiles only (tissue fraction > 0.5, in tiles.csv order).
# classical: 5/3 detail statistics at 4 grid phases (Q2 quantizer fingerprint), JPEG 8x8 / chroma 16x16 boundary ratios, colour means. Model-agnostic detectors, the upper bound.
# dino: frozen DINOv2-base (CLS + mean patch token), fp16, GPU.
import sys, os, csv, glob, numpy as np
from multiprocessing import Pool

TISSUE = 0.5

def tissue_idx(cdir):
    t = np.array([float(r['tissue']) for r in csv.DictReader(open(os.path.join(cdir, 'tiles.csv')))]); return np.where(t > TISSUE)[0]

def detail53(a, axis):
    """one-level reversible 5/3 high-pass (detail) along axis: d[n] = x[2n+1] - floor((x[2n] + x[2n+2]) / 2), mirror at the end."""
    a = np.moveaxis(a, axis, 0); ev, od = a[0::2], a[1::2]; n = od.shape[0]; ev2 = np.concatenate([ev[1:], ev[-1:]], 0)[:n]; d = od - ((ev[:n] + ev2) >> 1); return np.moveaxis(d, 0, axis)

def planes(t):
    R, G, B = (t[..., i].astype(np.int32) for i in range(3)); Co = R - B; tmp = B + (Co >> 1); Cg = G - tmp; Y = tmp + (Cg >> 1); return Y, Co, Cg

def tile_feat(t):
    Y, Co, Cg = planes(t); f = []
    for p, mod in ((Y, 2), (Co, 16), (Cg, 16)):                       # Q2: Y finest scale multiples of 2 (Quantizer 1), chroma finest scale multiples of 16 (Quantizer 4)
        for py in (0, 1):
            for px in (0, 1):
                q = p[py:, px:]; hh = detail53(detail53(q, 1), 0)
                f += [float((hh == 0).mean()), float((hh % mod == 0).mean()), float(np.abs(hh).mean())]
    for p, per in ((Y, 8), (Co, 16), (Cg, 16)):                         # block-boundary gradient ratio, best of all phases
        d = np.abs(np.diff(p, axis=1)).mean(0); r = [d[ph::per].mean() / (d.mean() + 1e-9) for ph in range(per - 1)] + [d[per - 1::per].mean() / (d.mean() + 1e-9)]
        d2 = np.abs(np.diff(p, axis=0)).mean(1); r2 = [d2[ph::per].mean() / (d2.mean() + 1e-9) for ph in range(per - 1)] + [d2[per - 1::per].mean() / (d2.mean() + 1e-9)]
        f += [max(r), max(r2), float(np.abs(np.diff(p, axis=1)).mean()), float(np.abs(np.diff(p, axis=0)).mean())]
    f += [float(t[..., k].mean()) for k in range(3)] + [float(t[..., k].std()) for k in range(3)]
    return np.array(f, dtype=np.float32)

def classical_task(path):
    out = os.path.join(os.path.dirname(path), 'feat_classical_' + os.path.basename(path)[:-4] + '.npy')
    if os.path.exists(out): return out
    idx = tissue_idx(os.path.dirname(path)); a = np.load(path, mmap_mode='r'); np.save(out, np.stack([tile_feat(np.asarray(a[i])) for i in idx]) if len(idx) else np.zeros((0, 54), np.float32)); return out

def dino_all(files):
    import torch
    from transformers import AutoModel
    m = AutoModel.from_pretrained('facebook/dinov2-base').cuda().half().eval(); mean = torch.tensor([0.485, 0.456, 0.406], device='cuda').view(1, 3, 1, 1); std = torch.tensor([0.229, 0.224, 0.225], device='cuda').view(1, 3, 1, 1)
    for k, path in enumerate(files):
        out = os.path.join(os.path.dirname(path), 'feat_dino_' + os.path.basename(path)[:-4] + '.npy')
        if os.path.exists(out): continue
        idx = tissue_idx(os.path.dirname(path)); a = np.load(path, mmap_mode='r'); res = []
        for s in range(0, len(idx), 64):
            x = torch.from_numpy(np.stack([np.asarray(a[i]) for i in idx[s:s + 64]])).cuda().permute(0, 3, 1, 2).half() / 255.0
            with torch.no_grad(): h = m(pixel_values=(x - mean.half()) / std.half()); res.append(torch.cat([h.pooler_output, h.last_hidden_state[:, 1:].mean(1)], 1).float().cpu().numpy())
        np.save(out, np.concatenate(res) if res else np.zeros((0, 1536), np.float32)); print(k + 1, '/', len(files), os.path.relpath(out), flush=True)

def tile_files(datadir): return sorted(p for p in glob.glob(os.path.join(datadir, '*', 'crop*', '*.npy')) if not os.path.basename(p).startswith('feat_'))

if __name__ == '__main__':
    kind = sys.argv[1]; datadir = sys.argv[2] if len(sys.argv) > 2 else 'data'; files = tile_files(datadir); print(len(files), 'tile files', flush=True)
    if kind == 'classical':
        with Pool(16) as p:
            for i, o in enumerate(p.imap_unordered(classical_task, files)):
                if i % 20 == 0: print(i + 1, '/', len(files), flush=True)
    else: dino_all(files)
