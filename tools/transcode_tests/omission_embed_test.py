# Embedding-level check of tile omission with a frozen DINOv2-base (same model and pooling as codec_leak/features.py).
# Run with the codec_leak environment (read-only use of its venv and model cache):
#   cd $SOURCEROOT/codec_leak && HF_HOME=$PWD/models HF_HUB_OFFLINE=1 ./venv/bin/python -W ignore -I \
#       $SOURCEROOT/libisyntax/tools/transcode_tests/omission_embed_test.py SAMPLE_DIR
# SAMPLE_DIR has <slide>.json (from omission_embed_sample.py) and frames_<slide>/0_<ty>_<tx>.rgb (from run_omission_embed_dump.sh).
# E1 (glass): original omittable glass patch (224 px crop of the exact decoded frame) vs the same patch replaced by its flat mean colour (what the transcoded file holds).
# E2 (tissue edge): 224 x 224 patch straddling a kept tissue frame (left) and an omittable frame (right): original vs right half flattened; baselines = the same patch shifted left by 32 and 64 px.
# Distances are cosine distances of the CLS token (and of the mean patch token). Natural-variation references: same-slide glass vs glass, kept noisy glass vs omittable glass, between slides.
import sys, os, json, glob, numpy as np
sd = sys.argv[1]
import torch
from transformers import AutoModel
m = AutoModel.from_pretrained('facebook/dinov2-base').cuda().half().eval()
mean = torch.tensor([0.485, 0.456, 0.406], device='cuda').view(1, 3, 1, 1).half(); std = torch.tensor([0.229, 0.224, 0.225], device='cuda').view(1, 3, 1, 1).half()
def embed(P):                                              # P: list of 224x224x3 uint8 -> (n, 768) CLS, (n, 768) mean patch token
    cls, pt = [], []
    for s in range(0, len(P), 64):
        x = torch.from_numpy(np.stack(P[s:s + 64])).cuda().permute(0, 3, 1, 2).half() / 255.0
        with torch.no_grad(): h = m(pixel_values=(x - mean) / std)
        cls.append(h.pooler_output.float().cpu().numpy()); pt.append(h.last_hidden_state[:, 1:].mean(1).float().cpu().numpy())
    return np.concatenate(cls), np.concatenate(pt)
def cosd(a, b): a = a / np.linalg.norm(a, axis=-1, keepdims=True); b = b / np.linalg.norm(b, axis=-1, keepdims=True); return 1 - (a * b).sum(-1)
def load(slide, ty, tx): return np.fromfile(f'{sd}/frames_{slide}/0_{ty}_{tx}.rgb', np.uint8).reshape(256, 256, 3)
def flat(col): return np.broadcast_to(np.round(np.array(col)).astype(np.uint8), (224, 224, 3)).copy()
rng = np.random.default_rng(1); slides = sorted(os.path.basename(p)[:-5] for p in glob.glob(f'{sd}/*.json')); E = {}
for s in slides:
    J = json.load(open(f'{sd}/{s}.json')); d = {}
    om = [(load(s, a, b)[16:240, 16:240], flat(c3)) for a, b, *c3 in J['OM'] if os.path.exists(f'{sd}/frames_{s}/0_{a}_{b}.rgb')]
    kg = [load(s, a, b)[16:240, 16:240] for a, b in J['KG'] if os.path.exists(f'{sd}/frames_{s}/0_{a}_{b}.rgb')]
    pa = []
    for a, b, a2, b2, *c3 in J['PAIR']:
        if not (os.path.exists(f'{sd}/frames_{s}/0_{a}_{b}.rgb') and os.path.exists(f'{sd}/frames_{s}/0_{a2}_{b2}.rgb')): continue
        L, R = load(s, a, b), load(s, a2, b2); comp = np.concatenate([L, R], 1); fl = comp.copy(); fl[:, 256:] = np.round(np.array(c3)).astype(np.uint8)
        pa.append((comp[16:240, 144:368], fl[16:240, 144:368], comp[16:240, 112:336], comp[16:240, 80:304]))      # orig, flattened right half, shift left 32, shift left 64
    d['om'] = [embed([o for o, f in om]), embed([f for o, f in om])] if om else None; d['kg'] = embed(kg) if kg else None
    d['pa'] = [embed([p[i] for p in pa]) for i in range(4)] if pa else None; E[s] = d; print(s[:12], len(om), len(kg), len(pa), flush=True)
def med_pair(A, B, n=3000):
    i = rng.integers(0, len(A), n); j = rng.integers(0, len(B), n); k = i != j if A is B else np.ones(n, bool); return np.median(cosd(A[i[k]], B[j[k]]))
for pool, name in ((0, 'CLS token'), (1, 'mean patch token')):
    print(f'\n=== {name}: cosine distances, medians (x1000) ===')
    print(f'{"slide":14s} {"flat vs orig":>12s} {"glass-glass":>11s} {"kept-vs-omit":>12s} {"flat/glass-glass":>16s} {"flat outside 95% cloud":>22s} | {"edge: flattened":>15s} {"shift32":>8s} {"shift64":>8s} {"flat/shift32":>12s}')
    allom = {s: E[s]['om'][0][pool] for s in slides if E[s]['om'] is not None}; tot = []
    for s in slides:
        d = E[s]; o = d['om'][0][pool]; f = d['om'][1][pool]
        dflat = np.median(cosd(o, f)); wg = med_pair(o, o); kv = med_pair(d['kg'][pool], o) if d['kg'] is not None else np.nan
        cen = o.mean(0, keepdims=True); r95 = np.percentile(cosd(o, cen), 95); out = (cosd(f, cen) > r95).mean()
        if d['pa'] is not None:
            e0, e1, e2, e3 = (x[pool] for x in d['pa']); ef = np.median(cosd(e0, e1)); e32 = np.median(cosd(e0, e2)); e64 = np.median(cosd(e0, e3)); rr = ef / e32
        else: ef = e32 = e64 = rr = np.nan
        print(f'{s[:14]:14s} {1000*dflat:12.1f} {1000*wg:11.1f} {1000*kv:12.1f} {dflat/wg:16.2f} {100*out:21.0f}% | {1000*ef:15.1f} {1000*e32:8.1f} {1000*e64:8.1f} {rr:12.2f}')
    bs = np.median([np.median(cosd(allom[a][rng.integers(0, len(allom[a]), 400)], allom[b][rng.integers(0, len(allom[b]), 400)])) for a in allom for b in allom if a < b])
    print(f'between-slide glass-glass median (x1000): {1000*bs:.1f}')
    # slide-ID 1-NN (leave one out) on original glass vs flats, and a probe trained on original glass applied to flats
    X = np.concatenate([allom[s] for s in allom]); y = np.concatenate([[i] * len(allom[s]) for i, s in enumerate(allom)]); Xf = np.concatenate([E[s]['om'][1][pool] for s in allom])
    def nn(Q, R, ry, same):
        Qn = Q / np.linalg.norm(Q, axis=1, keepdims=True); Rn = R / np.linalg.norm(R, axis=1, keepdims=True); S = Qn @ Rn.T
        if same: np.fill_diagonal(S, -9)
        return ry[S.argmax(1)]
    print(f'slide-ID 1-NN accuracy: original glass {100*(nn(X, X, y, True) == y).mean():.1f} %, flat patches {100*(nn(Xf, Xf, y, True) == y).mean():.1f} %, trained on original, tested on flat {100*(nn(Xf, X, y, False) == y).mean():.1f} %  (chance {100/len(allom):.1f} %)')
