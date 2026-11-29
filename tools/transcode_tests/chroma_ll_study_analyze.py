#!/usr/bin/env python3
"""Stage 2 of the --chroma-ll-shift study. For each slide of the list: re-stage the iSyntax file (DpsBulk, top level only), sample coded
frames of layers 0,1,2,3,5 from the baseline and shifted DICOM output (c_decoder_output/chroma_ll_study/<guid>/{base,shift}), read the
reference pixels with the truncating build (builddir/libisyntax.so via dump_regions), and write per-class statistics.
Usage: python3 -I chroma_ll_study_analyze.py LIST.tsv OUTCSV [jobs]"""
import os, sys, io, re, csv, subprocess, shutil, multiprocessing as mp, numpy as np, pydicom
from PIL import Image
ROOT = "/home/regula/source/dregula"; STUDY = ROOT + "/c_decoder_output/chroma_ll_study"; SRC = ROOT + "/DpsBulk"
DUMP = os.environ.get("DUMP", os.environ["TMPDIR"] + "/dump_regions"); TMP = os.environ["TMPDIR"]
LAYERS = (0, 1, 2, 3, 5); NS = 40
def lab(rgb):
    c = rgb / 255.0; c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    M = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]])
    xyz = c @ M.T / np.array([0.95047, 1.0, 1.08883]); f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)
def frames_of(path):
    ds = pydicom.dcmread(path); n = int(ds.NumberOfFrames)
    return ds, list(pydicom.encaps.generate_pixel_data_frame(ds.PixelData, n)), (int(ds.TotalPixelMatrixColumns) + 255) // 256
def dec(b): return np.array(Image.open(io.BytesIO(b))).astype(np.int32)
def luma(a): return (a[..., 0] + 2 * a[..., 1] + a[..., 2]) >> 2
def read_ref(file, level, rects, tag):
    rf = f"{TMP}/rects_{tag}.txt"; out = f"{TMP}/ref_{tag}.bin"
    open(rf, "w").write("\n".join("%d %d %d %d" % r for r in rects) + "\n")
    subprocess.run([DUMP, file, str(level), out], stdin=open(rf), check=True)
    raw = open(out, "rb").read(); W, H = np.frombuffer(raw[:8], np.int32); pos = 8; res = []
    for _ in rects:
        x0, y0, w, h = np.frombuffer(raw[pos:pos + 16], np.int32); pos += 16
        res.append((int(x0), int(y0), raw and np.frombuffer(raw[pos:pos + int(w) * int(h) * 3], np.uint8).reshape(int(h), int(w), 3).astype(np.int32))); pos += int(w) * int(h) * 3
    os.remove(rf); os.remove(out); return int(W), int(H), res
def stats(d, ref, cls_masks):
    """d, ref: (h,w,3) int arrays of the overlap. returns dict class -> accumulators"""
    out = {}
    clamp = ((d == 0) | (d == 255)).any(-1) | ((ref == 0) | (ref == 255)).any(-1)
    Lr, Ld = lab(ref.astype(float)), lab(d.astype(float)); dE = np.sqrt(((Lr - Ld) ** 2).sum(-1))
    ecb = (d[..., 2] - d[..., 1]) - (ref[..., 2] - ref[..., 1]); ecr = (d[..., 0] - d[..., 1]) - (ref[..., 0] - ref[..., 1])
    e = d - ref; big = (np.abs(e) > 40).any(-1)      # reference artefact: the truncating libisyntax build has no lower clamp, a value below 0 wraps to 239..255; the DICOM clamps to 0
    for name, m in cls_masks.items():
        mm = m & ~big & (~clamp if name == "tissue" else True)
        if not mm.any(): continue
        out[name] = dict(nbig=int((m & big).sum()), n=int(mm.sum()), dE=dE[mm], cb=ecb[mm], cr=ecr[mm], r=e[..., 0][mm], g=e[..., 1][mm], b=e[..., 2][mm], dec=d[mm])
    return out
def summarize(acc):
    rows = {}
    for cls, parts in acc.items():
        cat = {k: np.concatenate([p[k] for p in parts]) for k in ("dE", "cb", "cr", "r", "g", "b")}; dec = np.concatenate([p["dec"] for p in parts])
        rows[cls] = dict(n=len(cat["dE"]), wrap_px=int(sum(p['nbig'] for p in parts)), mean_cb=cat["cb"].mean(), rms_cb=np.sqrt((cat["cb"] ** 2).mean()), mean_cr=cat["cr"].mean(), rms_cr=np.sqrt((cat["cr"] ** 2).mean()),
            dE_mean=cat["dE"].mean(), dE_med=np.median(cat["dE"]), dE_p90=np.percentile(cat["dE"], 90), dE_p99=np.percentile(cat["dE"], 99),
            dE_gt2p3=(cat["dE"] > 2.3).mean(), dE_gt5=(cat["dE"] > 5).mean(), mean_r=cat["r"].mean(), mean_g=cat["g"].mean(), mean_b=cat["b"].mean(),
            dec_not_white=float((dec != 255).any(-1).mean()))
    return rows
def one_slide(job):
    name, = job; g = name[:-8]; d = f"{STUDY}/{g}"; res = []; meta = {}
    local = f"{TMP}/{name}"; shutil.copyfile(f"{SRC}/{name}", local)
    import glob; log = open(sorted(glob.glob(f"{d}/base.run*.log"))[0]).read()
    L = int(re.search(r": (\d+) levels", log).group(1)); origins = {int(a): (int(b), int(c)) for a, b, c in re.findall(r"layer (\d+): \d+ x \d+ frames \(origin (-?\d+),(-?\d+)\)", log)}
    rng = np.random.default_rng(int(g[:8], 16))
    for k in LAYERS:
        if k >= L or k not in origins: continue
        pb = f"{d}/base/{g}_L{k}.dcm"; ps = f"{d}/shift/{g}_L{k}.dcm"
        if not (os.path.exists(pb) and os.path.exists(ps)): continue
        dsb, fb, cols = frames_of(pb); dss, fs, _ = frames_of(ps); NF = len(fb); ibx, iby = origins[k]; padk = (3 << (L - k)) - 3
        order = rng.permutation(NF); chosen = []; nconst = 0; tried = 0; Wk = Hk = None
        for i in order:
            tried += 1
            if tried > 4000 or len(chosen) >= NS: break
            a = dec(fb[i]); full = a.reshape(-1, 3)
            if (full.min(0) == full.max(0)).all(): nconst += 1; continue
            if (luma(a) < 215).sum() < 20000: continue
            chosen.append((int(i), a))
        if not chosen: continue
        # alignment: search offsets (+-6) on up to three chosen frames, keep the best match
        best = None; M = 6
        for ci in range(min(3, len(chosen))):
            fx, fy = chosen[ci][0] % cols, chosen[ci][0] // cols; xv = ibx + fx * 256 + 1 - padk; yv = iby + fy * 256 + 1 - padk
            W, H, rr = read_ref(local, k, [(xv - M, yv - M, 256 + 2 * M, 256 + 2 * M)], f"{g[:8]}_{k}_al"); x0, y0, refm = rr[0]
            a = chosen[ci][1]; ya = luma(a); msk = ya < 215
            for dy in range(-M, M + 1):
                for dx in range(-M, M + 1):
                    ox, oy = xv + dx - x0, yv + dy - y0
                    if ox < 0 or oy < 0 or ox + 256 > refm.shape[1] or oy + 256 > refm.shape[0]: continue
                    mad = np.abs(ya - luma(refm[oy:oy + 256, ox:ox + 256]))[msk].mean()
                    if best is None or mad < best[0]: best = (mad, dx, dy)
        if best is None: continue
        mad, dx, dy = best
        rects = []
        for i, a in chosen: fx, fy = i % cols, i // cols; rects.append((ibx + fx * 256 + 1 - padk + dx, iby + fy * 256 + 1 - padk + dy, 256, 256))
        W, H, refs = read_ref(local, k, rects, f"{g[:8]}_{k}")
        acc = {"base": {}, "shift": {}}; yeq = []; fmeans = []; used = 0
        for (i, ab), (rx, ry, rg), (rxq, ryq, _, _) in zip(chosen, refs, [(r[0], r[1], 0, 0) for r in rects]):
            if rg.shape[0] < 64 or rg.shape[1] < 64: continue
            # overlap of the frame with the clipped reference
            fxm, fym = rects[chosen.index((i, ab))][0], rects[chosen.index((i, ab))][1]
            u0, v0 = rx - fxm, ry - fym; h, w = rg.shape[:2]; asb = ab[v0:v0 + h, u0:u0 + w]
            ass = dec(fs[i])[v0:v0 + h, u0:u0 + w]; ref = rg
            yb, ysh = luma(asb), luma(ass); ok = ~(((asb == 0) | (asb == 255)).any(-1) | ((ass == 0) | (ass == 255)).any(-1)); yeq.append((yb == ysh)[ok])
            ylr = luma(ref); white = (ref == 255).all(-1); masks = {"tissue": ylr < 215, "glass": (ylr >= 215) & ~white, "white": white}
            for v, arr in (("base", asb), ("shift", ass)):
                for cls, st in stats(arr, ref, masks).items(): acc[v].setdefault(cls, []).append(st)
            mt = masks["tissue"] & ~(((asb == 0) | (asb == 255)).any(-1) | ((ref == 0) | (ref == 255)).any(-1))
            if mt.any(): fmeans.append((((asb[..., 2] - asb[..., 1]) - (ref[..., 2] - ref[..., 1]))[mt].mean(), ((asb[..., 0] - asb[..., 1]) - (ref[..., 0] - ref[..., 1]))[mt].mean()))
            used += 1
        fm = np.array(fmeans) if fmeans else np.zeros((1, 2))
        for v in ("base", "shift"):
            for cls, row in summarize(acc[v]).items():
                res.append(dict(slide=g, layer=k, variant=v, cls=cls, frames=used, const_share=round(nconst / max(1, tried), 3), align=f"{dx},{dy}", align_mad=round(mad, 3),
                    yprime_equal=round(float(np.concatenate(yeq).mean()), 6), fm_cb_mean=fm[:, 0].mean(), fm_cb_sd=fm[:, 0].std(), fm_cr_mean=fm[:, 1].mean(), fm_cr_sd=fm[:, 1].std(), **row))
    os.remove(local); return res
if __name__ == "__main__":
    names = [l.split("\t")[0] for l in open(sys.argv[1]) if l.strip()]; jobs = int(sys.argv[3]) if len(sys.argv) > 3 else 3
    with mp.get_context("fork").Pool(jobs) as p: allr = p.map(one_slide, [(n,) for n in names], chunksize=1)
    rows = [r for rr in allr for r in rr]
    with open(sys.argv[2], "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    print("rows", len(rows))
