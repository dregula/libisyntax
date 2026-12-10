# Forward-encoder self-test (read-only on the input file; writes only the report files in <outdir>). Needs numpy (repo .venv). usage:
#   .venv/bin/python3 -B -I tools/v1_analysis/forward_encode_test.py <file.isyntax> <blocks.csv> <outdir> [window=2048]
#
# What it does (docs/Forward_Encoder_Test_Claude.md):
#  * decodes windows of the level-0 pixel planes (YCoCg, signed, BEFORE colour conversion) with the windowed IDWT of windowed_idwt_halo.py;
#  * runs the Philips forward transform on the window: reversible 5/3, vertical then horizontal, per level, NO extension at any edge
#    (Philips wavelet2dlift: a coefficient exists only where its whole filter support lies inside the zero-padded image), H at odd and
#    L at even positions of each level's input sequence, first valid H at position 1 (global index n = 0);
#  * compares every valid coefficient of every level (HL, LH, HH, and the top LL) with the coefficient STORED in the file;
#  * checks every stored value against the OUTPUT SET of Philips' quantizer + deadzone (quantanddeadzone.m: abs(c) <= dz -> 0, then
#    fix(c / 2^q) * 2^q; Q2 set from the headers, Quality=2): multiple of 2^q, and 0 or >= ((dz+1)>>q)<<q. (The quantizer is not
#    idempotent: Y scale 0, 3 -> 2, and 2 <= dz = 2 would be zeroed by a second pass.)
# Windows: tissue (largest LL standard deviation), glass (smallest), and the top-left and bottom-right corners of the padded image
# (these include the real image boundary, so they test the zero padding and the valid-coefficient rule).
# Expected: because the 5/3 lifting is a bijection, the forward transform of a pixel plane that was produced by the inverse of
# stored coefficients returns those coefficients exactly wherever the inverse and the forward see the same support.
import sys, os, time, csv, collections
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hulsken_v1 import decode_block_v1
from windowed_idwt_halo import open_file, unpack, Windowed, need

# ------------------------------------------------------------------ lazy access to the stored coefficients
class Store:
    def __init__(self, path, csvp):
        self.g, rows = open_file(path, csvp); g = self.g; self.f = open(path, 'rb'); self.cache = collections.OrderedDict(); self.idx = {}
        for r in rows:
            off = (3 << r['s']) - 2 + ((1 << r['s']) if r['k'] == 0 else 0)
            self.idx[(r['c'], r['s'], r['k'], (r['x'] - g['ox'] - off) // (256 << r['s']), (r['y'] - g['oy'] - off) // (256 << r['s']))] = (r['o'], r['z'])
        self.nblk = 0
    def block(self, c, s, k, tx, ty):
        key = (c, s, k, tx, ty)
        if key in self.cache: return self.cache[key]
        o, z = self.idx.get(key, (0, 0))
        if z <= 8: v = np.zeros((1 if k == 0 else 3, 128, 128), dtype=np.int16)           # blocks of <= 8 bytes are empty (zeros)
        else:
            self.f.seek(o); masks, planes, info = decode_block_v1(self.f.read(z), 1 if k == 0 else 3); v = unpack(masks, planes, 1 if k == 0 else 3); self.nblk += 1
        self.cache[key] = v
        if len(self.cache) > 6000: self.cache.popitem(last=False)
        return v
class Band:
    """array-like view of one stored band: H[(c,s)][b] (k=1, b = 0 HL, 1 LH, 2 HH) or the top LL (k=0); region reads decode only the needed blocks."""
    def __init__(self, st, c, s, k, b): self.st, self.c, self.s, self.k, self.b = st, c, s, k, b
    def __getitem__(self, key):
        rs, cs = key; r0, r1, c0, c1 = rs.start, rs.stop, cs.start, cs.stop; out = np.zeros((r1 - r0, c1 - c0), dtype=np.int16)
        for br in range(r0 // 128, (r1 - 1) // 128 + 1):
            for bc in range(c0 // 128, (c1 - 1) // 128 + 1):
                v = self.st.block(self.c, self.s, self.k, bc, br)[self.b if self.k else 0]
                ya, yb = max(r0, br * 128), min(r1, br * 128 + 128); xa, xb = max(c0, bc * 128), min(c1, bc * 128 + 128)
                out[ya - r0:yb - r0, xa - c0:xb - c0] = v[ya - br * 128:yb - br * 128, xa - bc * 128:xb - bc * 128]
        return out

# ------------------------------------------------------------------ Philips forward transform, valid coefficients only
def fwd_axis_valid(x, axis):
    """1-D reversible 5/3 along `axis`, no extension. Local index 0 is an EVEN global index. Returns (L, H, nothing else):
    H[n] = x[2n+1] - ((x[2n] + x[2n+2]) >> 1)                      for n = 0 .. nH-1, nH = (N-1)//2
    L[m] = x[2m+2] + ((H[m] + H[m+1] + 2) >> 2)                    for m = 0 .. nH-2   (L[m] sits at local index 2m+2)"""
    x = np.moveaxis(x, axis, 0).astype(np.int32); N = x.shape[0]; nH = (N - 1) // 2
    H = x[1:2 * nH:2] - ((x[0:2 * nH - 1:2] + x[2:2 * nH + 1:2]) >> 1)
    L = x[2:2 * nH - 1:2] + ((H[:-1] + H[1:] + 2) >> 2)
    return np.moveaxis(L, 0, axis), np.moveaxis(H, 0, axis)
def fwd2_valid(x):                                  # vertical first, then horizontal (wavelet2dlift)
    Lv, Hv = fwd_axis_valid(x, 0)
    LL, HL = fwd_axis_valid(Lv, 1); LH, HH = fwd_axis_valid(Hv, 1)
    return LL, HL, LH, HH
def philips_forward(plane, gy0, gx0, S):
    """plane: window of the zero-padded image at level 0, local (0,0) = global padded position (gy0, gx0), both multiples of 2^S.
    Returns {s: {'HL': (array, gy, gx), 'LH': ..., 'HH': ...}} and the final LL with its origin; (gy, gx) = global index of element [0,0]."""
    cur = plane.astype(np.int32); out = {}
    for s in range(S):
        LL, HL, LH, HH = fwd2_valid(cur); gy0 //= 2; gx0 //= 2
        out[s] = dict(HL=(HL, gy0, gx0), LH=(LH, gy0, gx0), HH=(HH, gy0, gx0)); cur = LL
    return out, (cur, gy0, gx0)
G = {}
Q2 = {0: {0: (1, 2), 1: (0, 0)}, 1: {0: (4, 16), 1: (2, 8)}, 2: {0: (4, 16), 1: (2, 8)}}      # colour -> scale -> (Quantizer, Deadzone); LL untouched
def quant_deadzone(c, q, dz):
    a = np.abs(c); r = (a >> q) << q; r = np.where(a <= dz, 0, r); return np.where(c < 0, -r, r)

# ------------------------------------------------------------------ window selection
def pick_windows(st, g, W, S):
    top, Hp, Wp, pad = g['top'], g['Hp'], g['Wp'], g['pad']; R, C = need(Hp, top), need(Wp, top)
    LL = Band(st, 0, top, 0, 0)[0:R, 0:C].astype(np.float32); cell = 2 << top; a0 = (3 << top) - 2 + (1 << top)           # padded position of LL[n] = a0 + cell n
    cw = max(2, W // cell); wins = []; best = {}
    lo_n = -(-(pad + 64) // cell) + 1; hi_r = (Hp - pad - 64) // cell - 1 - cw; hi_c = (Wp - pad - 64) // cell - 1 - cw
    for r in range(lo_n, hi_r, max(1, cw // 2)):
        for c in range(lo_n, hi_c, max(1, cw // 2)):
            blk = LL[r:r + cw, c:c + cw]
            if blk.min() < 40: continue                                       # padding / black filler inside
            sd = float(blk.std()); mu = float(blk.mean())
            if 'tissue' not in best or sd > best['tissue'][0]: best['tissue'] = (sd, r, c, mu)
            if mu > 200 and ('glass' not in best or sd < best['glass'][0]): best['glass'] = (sd, r, c, mu)
    for name, (sd, r, c, mu) in best.items():
        y0 = ((a0 + cell * r) >> S) << S; x0 = ((a0 + cell * c) >> S) << S
        wins.append((name, y0, y0 + W, x0, x0 + W, 'LL std %.1f mean %.1f' % (sd, mu)))
    sz = 1 << S; by0 = ((Hp - W) // sz) * sz; bx0 = ((Wp - W) // sz) * sz
    wins.append(('corner top-left', 0, W, 0, W, 'real image boundary: padded position 0')); wins.append(('corner bottom-right', by0, Hp, bx0, Wp, 'real image boundary: padded end'))
    return wins

def get_plane(dec, y0, y1, x0, x1, Hp, Wp):
    """level-0 plane for padded coordinates [y0,y1) x [x0,x1): out_0[i] is at padded position i+1 (padded position 0 is 0 by construction)."""
    ry0, rx0 = max(y0, 1), max(x0, 1); P = dec.out_region(0, ry0 - 1, y1 - 1, rx0 - 1, x1 - 1)
    return np.pad(P, ((ry0 - y0, 0), (rx0 - x0, 0))).astype(np.int32)

def compare(st, dec, c, name, plane, y0, x0, S, lim, rep, edge_mask_pad=None):
    t = time.time(); fw, (LLf, ly, lx) = philips_forward(plane, y0, x0, S); rows = []
    items = [(s, b, *fw[s][b]) for s in range(S) for b in ('HL', 'LH', 'HH')] + [(S - 1, 'LL', LLf, ly, lx)]
    for s, b, arr, gy, gx in items:
        Rl, Cl = lim[s]; h = min(arr.shape[0], Rl - gy); w = min(arr.shape[1], Cl - gx)
        if h <= 0 or w <= 0: continue
        arr = arr[:h, :w]
        stored = (Band(st, c, s, 0, 0) if b == 'LL' else Band(st, c, s, 1, ('HL', 'LH', 'HH').index(b)))[gy:gy + h, gx:gx + w].astype(np.int32)
        d = arr - stored; bad = d != 0; nb = int(bad.sum())
        q, dz = Q2[c].get(s, (0, 0)) if b != 'LL' else (0, 0)
        # the quantizer is NOT idempotent (3 -> 2 in Y scale 0, then 2 <= deadzone -> 0), so test the OUTPUT SET instead:
        # a stored value must be a multiple of 2^q and either 0 or >= ((dz+1)>>q)<<q (the smallest value the quantizer can produce)
        minout = ((dz + 1) >> q) << q if dz else 0; viol = int((((stored % (1 << q)) != 0) | ((stored != 0) & (np.abs(stored) < minout))).sum())
        at_min = int((np.abs(stored) == minout).sum()) if minout else 0; nzs = int((stored != 0).sum())
        # distance of each mismatch to the nearest edge of the computed array, in coefficients (window edges are not image edges)
        dist = None; inimg = 0
        if nb:
            yy, xx = np.nonzero(bad); dist = np.minimum.reduce([yy, xx, h - 1 - yy, w - 1 - xx])
            fh = (3 << s) - 2; fl = fh + (1 << s); step = 2 << s                  # padded position of coefficient n: first valid + step * n
            py = (fl if b in ('HL', 'LL') else fh) + step * (gy + yy); px = (fl if b in ('LH', 'LL') else fh) + step * (gx + xx)
            inimg = int(((py >= G['pad']) & (py < G['Hp'] - G['pad']) & (px >= G['pad']) & (px < G['Wp'] - G['pad'])).sum())   # mismatch inside the real image?
        rows.append(dict(window=name, colour=('Y', 'Co', 'Cg')[c], scale=s, band=b, n=arr.size, mismatch=nb, maxabs=int(np.abs(d).max()) if nb else 0,
                         nonzero_fwd=int((arr != 0).sum()), q=q, dz=dz, minout=minout, stored_nonzero=nzs, stored_at_min=at_min, outputset_violations=viol, mismatch_in_image=inimg,
                         edge0=int((dist == 0).sum()) if nb else 0, edge1_2=int(((dist >= 1) & (dist <= 2)).sum()) if nb else 0,
                         edge3_8=int(((dist >= 3) & (dist <= 8)).sum()) if nb else 0, inner=int((dist > 8).sum()) if nb else 0))
    rep.extend(rows); return time.time() - t

if __name__ == '__main__':
    path, csvp, outdir = sys.argv[1], sys.argv[2], sys.argv[3]; W = int(sys.argv[4]) if len(sys.argv) > 4 else 2048
    os.makedirs(outdir, exist_ok=True); t0 = time.time(); st = Store(path, csvp); g = st.g; Hp, Wp, top, pad, S = g['Hp'], g['Wp'], g['top'], g['pad'], g['L']
    log = open(os.path.join(outdir, 'report.txt'), 'w')
    def P(*a):
        s = ' '.join(str(x) for x in a); print(s, flush=True); log.write(s + '\n'); log.flush()
    P('file', path, '| padded', Wp, 'x', Hp, '| levels', S, '| pad', pad, '| window', W, '| quantizer set Q2 (Quality=2 in the header)')
    lim = {s: (need(Hp, s), need(Wp, s)) for s in range(S)}; G['pad'], G['Hp'], G['Wp'] = pad, Hp, Wp
    wins = pick_windows(st, g, W, S); rep = []
    for name, y0, y1, x0, x1, note in wins:
        P('\n== window %-20s padded rows [%d,%d) cols [%d,%d)  (%s)' % (name, y0, y1, x0, x1, note))
        for c in range(3):
            dec = Windowed({s: [Band(st, c, s, 1, b) for b in range(3)] for s in range(S)}, Band(st, c, top, 0, 0), top, Hp, Wp)
            plane = get_plane(dec, y0, y1, x0, x1, Hp, Wp); tt = compare(st, dec, c, name, plane, y0, x0, S, lim, rep)
            P('   colour %s: plane %s min %d max %d | forward+compare %.1fs | %d blocks decoded so far' % (('Y', 'Co', 'Cg')[c], plane.shape, plane.min(), plane.max(), tt, st.nblk))
            if name.startswith('corner'):                                     # variant: force the padding to zero, as the encoder's source has it
                Z = plane.copy(); py0 = pad - y0; px0 = pad - x0
                if y0 < pad: Z[:max(0, pad - y0), :] = 0
                if x0 < pad: Z[:, :max(0, pad - x0)] = 0
                if y1 > Hp - pad: Z[Hp - pad - y0:, :] = 0
                if x1 > Wp - pad: Z[:, Wp - pad - x0:] = 0
                zr = []; compare(st, dec, c, name + ' (padding forced to 0)', Z, y0, x0, S, lim, zr); rep.extend(zr)
                P('   colour %s: pixels in the padding zone that the decoder reconstructs as non-zero: %d' % (('Y', 'Co', 'Cg')[c], int((plane != Z).sum())))
    with open(os.path.join(outdir, 'bands.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rep[0].keys())); w.writeheader(); w.writerows(rep)
    P('\n=== summary per window (all colours, scales and bands): coefficients compared / mismatching / quantizer-deadzone changes')
    agg = collections.OrderedDict()
    for r in rep:
        a = agg.setdefault(r['window'], collections.Counter())
        for k in ('n', 'mismatch', 'mismatch_in_image', 'outputset_violations', 'nonzero_fwd', 'edge0', 'edge1_2', 'edge3_8', 'inner'): a[k] += r[k]
        a['maxabs'] = max(a['maxabs'], r['maxabs'])
    for k, a in agg.items():
        P('  %-40s n=%11d mismatch=%9d (%.5f%%) max|diff|=%d | mismatches inside the real image: %d | stored values outside the Q2 output set: %d | by distance to the computed-array edge: 0:%d 1-2:%d 3-8:%d >8:%d'
          % (k, a['n'], a['mismatch'], 100.0 * a['mismatch'] / max(1, a['n']), a['maxabs'], a['mismatch_in_image'], a['outputset_violations'], a['edge0'], a['edge1_2'], a['edge3_8'], a['inner']))
    P('\ntotal %.0fs, %d blocks decoded; outputs in %s' % (time.time() - t0, st.nblk, outdir))
