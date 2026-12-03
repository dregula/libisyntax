# Visual-review material for tile-omission strategies (rewrite; the original generator named in
# the first review folder (single_tile_omission_analysis_v1.zip) was not in the repository).  Read-only: reads the numpy planes written by
# reconstruct_np.py (SAVE_PLANES=1) and writes PNG/CSV files into <outdir>.  Never touches the decoder.
#
# usage: <venv>/python3 -I omission_review_images.py <planes_dir> <outdir> [frame=256] [eosin_min_px=10] [blob_min_px=30]
#   planes_dir: folder with Y.npy Co.npy Cg.npy (int16, valid region, 21126 x 25222 for 1.isyntax)
#
# Frame grid: F x F frames starting at pixel (0,0) of the valid region (99 x 83 frames for 1.isyntax at F=256).
# NOTE: this is NOT the grid of the first (lost) generator, which started at plane offset 157; tile numbers differ.
# RGB: YCoCg-R inverse with floor (>>1), clipped to 0..255 (the SIMD / Philips path).
# Exact filler (outside the scanned envelope): Y=255, Co=0, Cg=0 -> RGB (255,255,255).
#
# Omission strategies (a frame is "omittable" only if it contains NO filler pixel):
#   A    exact filler frames only (pure white; changes no pixel)                       [reference]
#   R4   robust range <= 4  (p99.5 - p0.5 of RGB, worst channel)  and not guarded
#   S16  strict range <= 16 (max - min of RGB, worst channel)     and not guarded
# Guard (new, from the 2026-12-03 review): a frame is kept if its largest blob of "eosin-like" pixels has >= blob_min_px pixels; eosin-like =
#   pixels where green drops below the frame median by >= 8 and by >= 6 more than red and >= 4 more than blue
#   (faint pink/red stain such as a lone red cell), counting only pixels farther than 4 px from a strong deviation (> 35 levels).
#   The distance rule drops the coloured fringes around dust specks (review 2 found all first-version rescues were specks).
# Omitted frames take ONE fill colour (median RGB of the omittable non-guarded frames).  Frames that are exact
# filler keep their own pure white, so nothing is recoloured outside the scanned area.
import sys, os, struct, zlib, time, csv
import numpy as np

planes, outdir = sys.argv[1], sys.argv[2]
F = int(sys.argv[3]) if len(sys.argv) > 3 else 256
EOSIN_MIN = int(sys.argv[4]) if len(sys.argv) > 4 else 10     # pre-filter: eosin-like pixels in the frame
BLOB_MIN = int(sys.argv[5]) if len(sys.argv) > 5 else 30      # guard: largest compact blob of such pixels (a cell, not a speck)
DS = 8                                     # overview downsample (layer 3 = 1/8)
assert F % DS == 0
os.makedirs(outdir, exist_ok=True)
Y = np.load(os.path.join(planes, 'Y.npy'), mmap_mode='r')
Co = np.load(os.path.join(planes, 'Co.npy'), mmap_mode='r')
Cg = np.load(os.path.join(planes, 'Cg.npy'), mmap_mode='r')
H, W = Y.shape
NTY, NTX = -(-H // F), -(-W // F)

def save_png(path, a):
    a = np.ascontiguousarray(a, dtype=np.uint8); hh, ww = a.shape[:2]
    raw = b''.join(b'\x00' + a[r].tobytes() for r in range(hh))
    def chunk(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', ww, hh, 8, 2, 0, 0, 0))
                           + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))

def rgb_of(y0, y1, x0, x1):
    y = Y[y0:y1, x0:x1].astype(np.int32); co = Co[y0:y1, x0:x1].astype(np.int32); cg = Cg[y0:y1, x0:x1].astype(np.int32)
    t = y - (cg >> 1); g = cg + t; b = t - (co >> 1); r = b + co
    filler = (y == 255) & (co == 0) & (cg == 0)
    return np.clip(np.stack([r, g, b], -1), 0, 255).astype(np.int16), filler

# ---------------- pass 1: per-frame statistics + overview ----------------
cache = os.path.join(outdir, 'tile_stats_cache.npz')
OH, OW = H // DS, W // DS
if os.path.exists(cache):
    z = np.load(cache); S = {k: z[k] for k in z.files}; overview = S.pop('overview')
else:
    names = ['fill_frac', 'strict', 'robust', 'medr', 'medg', 'medb', 'maxdev', 'eosin_px', 'eosin_clean_px', 'darkest_dev']
    S = {k: np.full((NTY, NTX), np.nan, dtype=np.float64) for k in names}
    overview = np.zeros((OH, OW, 3), np.uint8); t0 = time.time()
    for ty in range(NTY):
        y0, y1 = ty * F, min(H, ty * F + F)
        band, fill = rgb_of(y0, y1, 0, W)
        r8 = (y1 - y0) // DS * DS
        if r8:
            blk = band[:r8, :OW * DS].astype(np.float32).reshape(r8 // DS, DS, OW, DS, 3).mean((1, 3))
            overview[y0 // DS:y0 // DS + r8 // DS] = np.rint(blk).astype(np.uint8)
        for tx in range(NTX):
            x0, x1 = tx * F, min(W, tx * F + F)
            px = band[:, x0:x1].reshape(-1, 3); fm = fill[:, x0:x1].reshape(-1)
            S['fill_frac'][ty, tx] = fm.mean()
            nf = px[~fm]
            if nf.shape[0] == 0: continue
            p = np.percentile(nf, [0.5, 99.5], axis=0)
            S['robust'][ty, tx] = (p[1] - p[0]).max(); S['strict'][ty, tx] = (nf.max(0) - nf.min(0)).max()
            med = np.median(nf, axis=0); S['medr'][ty, tx], S['medg'][ty, tx], S['medb'][ty, tx] = med
            d = med - nf                                    # positive = darker than the frame median
            S['maxdev'][ty, tx] = np.abs(d).max(); S['darkest_dev'][ty, tx] = d.max()
            dR, dG, dB = d[:, 0], d[:, 1], d[:, 2]
            S['eosin_px'][ty, tx] = int(((dG >= 8) & (dG - dR >= 6) & (dG - dB >= 4)).sum())
            S['eosin_clean_px'][ty, tx] = 0
            if S['eosin_px'][ty, tx] >= EOSIN_MIN and nf.shape[0] == px.shape[0]:      # frame without filler: can be reshaped
                eos = ((dG >= 8) & (dG - dR >= 6) & (dG - dB >= 4)).reshape(y1 - y0, x1 - x0)
                strong = (np.abs(d).max(1) > 35).reshape(y1 - y0, x1 - x0)           # dust speck / hard edge pixels
                near = strong.copy()
                for _ in range(4):                                                  # dilate by 4 px (cross-shaped steps)
                    n2 = near.copy(); n2[1:] |= near[:-1]; n2[:-1] |= near[1:]; n2[:, 1:] |= near[:, :-1]; n2[:, :-1] |= near[:, 1:]; near = n2
                pts = {tuple(c) for c in np.argwhere(eos & ~near)}; best = 0       # largest blob: pixels linked within 2 px
                while pts:
                    stack = [pts.pop()]; size = 1
                    while stack:
                        cy, cx = stack.pop()
                        for ddy in range(-2, 3):
                            for ddx in range(-2, 3):
                                q = (cy + ddy, cx + ddx)
                                if q in pts: pts.remove(q); stack.append(q); size += 1
                    best = max(best, size)
                S['eosin_clean_px'][ty, tx] = best                                  # column keeps its name; it is the blob size now
        if ty % 10 == 0: print(f'  frame row {ty}/{NTY}  {time.time() - t0:.0f}s', flush=True)
    np.savez(cache, overview=overview, **S)

# ---------------- classification ----------------
fill_frac = S['fill_frac']
exact_filler = fill_frac >= 1.0
clean = fill_frac == 0.0                                    # only frames without filler pixels may be omitted
guard = np.nan_to_num(S['eosin_clean_px']) >= BLOB_MIN
old_R4 = clean & (S['robust'] <= 4); old_S16 = clean & (S['strict'] <= 16)   # without the guard (first review)
R4 = old_R4 & ~guard; S16 = old_S16 & ~guard
mask = {'A': exact_filler, 'R4': R4, 'S16': S16}
fillm = np.stack([S[k][R4 | S16] for k in ('medr', 'medg', 'medb')], 1)
FILL = np.median(fillm, axis=0).astype(np.uint8) if len(fillm) else np.array([228, 230, 233], np.uint8)
print('frames', NTY * NTX, '| exact filler', int(exact_filler.sum()), '| partial filler', int(((fill_frac > 0) & ~exact_filler).sum()))
print('R4 old', int(old_R4.sum()), 'new', int(R4.sum()), '| S16 old', int(old_S16.sum()), 'new', int(S16.sum()),
      '| guard hits among old R4', int((old_R4 & guard).sum()), 'old S16', int((old_S16 & guard).sum()), '| FILL', FILL.tolist())

with open(os.path.join(outdir, f'tile_stats_F{F}_L0.csv'), 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['ty', 'tx', 'y0', 'x0', 'fill_frac', 'exact_filler', 'strict_range', 'robust_range', 'med_r', 'med_g', 'med_b',
                                   'maxdev', 'eosin_px', 'eosin_clean_px', 'guard', 'omit_A', 'omit_R4', 'omit_S16', 'would_omit_R4_without_guard'])
    for ty in range(NTY):
        for tx in range(NTX):
            w.writerow([ty, tx, ty * F, tx * F, round(fill_frac[ty, tx], 4), int(exact_filler[ty, tx]), S['strict'][ty, tx], S['robust'][ty, tx],
                        S['medr'][ty, tx], S['medg'][ty, tx], S['medb'][ty, tx], S['maxdev'][ty, tx], S['eosin_px'][ty, tx], S['eosin_clean_px'][ty, tx], int(guard[ty, tx]),
                        int(exact_filler[ty, tx]), int(R4[ty, tx]), int(S16[ty, tx]), int(old_R4[ty, tx])])

# ---------------- overviews, masks, differences ----------------
T = F // DS                                                  # frame size in overview pixels
def tile_slices(ty, tx):
    return slice(ty * T, min(OH, ty * T + T)), slice(tx * T, min(OW, tx * T + T))
def apply(m):
    o = overview.copy()
    for ty, tx in zip(*np.nonzero(m)): o[tile_slices(ty, tx)] = FILL
    return o
def tint(m, color, a=0.55):
    o = overview.astype(np.float32)
    for ty, tx in zip(*np.nonzero(m)):
        s = tile_slices(ty, tx); o[s] = o[s] * (1 - a) + np.array(color, np.float32) * a
    return o.astype(np.uint8)
save_png(os.path.join(outdir, 'overview_original_L3.png'), overview)
save_png(os.path.join(outdir, 'masks_A.png'), tint(mask['A'], (255, 0, 255)))
save_png(os.path.join(outdir, 'masks_R4.png'), tint(R4, (255, 140, 0)))
save_png(os.path.join(outdir, 'masks_S16.png'), tint(S16, (0, 200, 255)))
save_png(os.path.join(outdir, 'masks_guard.png'), tint(old_R4 & guard, (255, 0, 0), 0.9))   # frames the guard rescued
for name, m in (('R4', R4), ('S16', S16)):
    o = apply(m)
    save_png(os.path.join(outdir, f'overview_{name}_singlefill.png'), o)
    save_png(os.path.join(outdir, f'diff_{name}_x16.png'), np.clip(np.abs(o.astype(np.int16) - overview.astype(np.int16)) * 16, 0, 255))

# ---------------- crops: 3x3 frames = original | omitted (R4) | |diff| x16 ----------------
def crop(tag, ty, tx, strat=R4):
    y0, y1 = max(0, (ty - 1) * F), min(H, (ty + 2) * F); x0, x1 = max(0, (tx - 1) * F), min(W, (tx + 2) * F)
    a, _ = rgb_of(y0, y1, x0, x1); b = a.copy()
    for yy in range(ty - 1, ty + 2):
        for xx in range(tx - 1, tx + 2):
            if 0 <= yy < NTY and 0 <= xx < NTX and strat[yy, xx]:
                b[yy * F - y0:(yy + 1) * F - y0, xx * F - x0:(xx + 1) * F - x0] = FILL
    d = np.clip(np.abs(b.astype(np.int16) - a.astype(np.int16)) * 16, 0, 255)
    sep = np.full((a.shape[0], 4, 3), 255, np.int16)
    save_png(os.path.join(outdir, f'crops_{tag}_tile_{ty}_{tx}.png'), np.concatenate([a, sep, b, sep, d], 1))
    return tag, ty, tx

def pick(cands, k, spacing=8, score=None):
    cands = list(zip(*np.nonzero(cands)))
    if score is not None: cands.sort(key=lambda c: -score[c])
    out = []
    for c in cands:
        if all(abs(c[0] - o[0]) + abs(c[1] - o[1]) >= spacing for o in out): out.append(c)
        if len(out) == k: break
    return out
mx = np.nan_to_num(S['maxdev']); ey = np.nan_to_num(S['eosin_clean_px'])
robust = np.nan_to_num(S['robust'], nan=999)
tissue_nb = np.zeros_like(clean)                              # a neighbouring frame with real content
big = robust > 30
for dy in (-1, 0, 1):
    for dx in (-1, 0, 1):
        if dy or dx:
            sh = np.zeros_like(big); sh[max(0, dy):NTY + min(0, dy), max(0, dx):NTX + min(0, dx)] = big[max(0, -dy):NTY + min(0, -dy), max(0, -dx):NTX + min(0, -dx)]
            tissue_nb |= sh
nb_filler = np.zeros_like(clean)
for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
    sh = np.zeros_like(exact_filler); sh[max(0, dy):NTY + min(0, dy), max(0, dx):NTX + min(0, dx)] = exact_filler[max(0, -dy):NTY + min(0, -dy), max(0, -dx):NTX + min(0, -dx)]
    nb_filler |= sh
chosen = []
chosen += [crop('speck_inside_robust', *c) for c in pick(R4 & (mx > 60), 2, score=mx)]
chosen += [crop('guard_rescued_faint_stain', *c) for c in pick(old_R4 & guard & tissue_nb, 3, score=ey)]
chosen += [crop('guard_rescued_faintest', *c) for c in pick(old_R4 & guard, 3, score=-np.where(ey > 0, ey, 1e9))]   # closest to the threshold
if os.environ.get('EXTRA_CROPS'):                             # e.g. EXTRA_CROPS="review_faint_red_cell:11:57;other:3:4"
    for item in os.environ['EXTRA_CROPS'].split(';'):
        tag, a, b = item.split(':'); chosen.append(crop(tag, int(a), int(b)))
chosen += [crop('borderline_robust_5_to_8',*c) for c in pick(clean & (robust >= 5) & (robust <= 8) & ~guard, 2, score=mx)]
chosen += [crop('envelope_edge_omitted_next_to_filler', *c) for c in pick(R4 & nb_filler, 2)]
with open(os.path.join(outdir, 'crops_index.csv'), 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['crop', 'ty', 'tx', 'y0', 'x0']); [w.writerow([t, a, b, a * F, b * F]) for t, a, b in chosen]
print('crops:', chosen)
