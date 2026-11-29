#!/usr/bin/env python3
"""Stage 3 of the --chroma-ll-shift study: tables from results.csv, the DICOM file sizes and the run logs (see chroma_ll_study_run.sh / _analyze.py)."""
import csv, glob, os, re, numpy as np
S = "/home/regula/source/dregula/c_decoder_output/chroma_ll_study/"
order = [l.split('\t')[0][:-8] for l in open(S + "../dpsbulk/chroma_ll_ten.tsv")]
rows = list(csv.DictReader(open(S + "results.csv")))
for r in rows:
    for k in r:
        if k not in ("slide", "variant", "cls", "align"): r[k] = float(r[k])
def get(g, k, v, c):
    for r in rows:
        if r['slide'] == g and r['layer'] == k and r['variant'] == v and r['cls'] == c: return r
print("== TISSUE (layer 0), per slide: base -> shift; wrap-artefact pixels excluded")
for g in order:
    b = get(g, 0, "base", "tissue"); s = get(g, 0, "shift", "tissue")
    print(f"{g[:8]} frames {int(b['frames']):2d} px {b['n']/1e6:4.1f}M  Cb {b['mean_cb']:+.2f}->{s['mean_cb']:+.2f}  Cr {b['mean_cr']:+.2f}->{s['mean_cr']:+.2f}  RMS Cb {b['rms_cb']:.2f}->{s['rms_cb']:.2f} Cr {b['rms_cr']:.2f}->{s['rms_cr']:.2f}  dE {b['dE_mean']:.2f}->{s['dE_mean']:.2f}  p99 {b['dE_p99']:.1f}->{s['dE_p99']:.1f}  >2.3: {100*b['dE_gt2p3']:.0f}%->{100*s['dE_gt2p3']:.1f}%  frame-mean sd {b['fm_cb_sd']:.2f}/{b['fm_cr_sd']:.2f}  wrap px {int(b['wrap_px'])}")
print("\n== TISSUE by layer (mean over slides; range of per-slide means)")
for k in (0, 1, 2, 3, 5):
    B = [get(g, k, "base", "tissue") for g in order if get(g, k, "base", "tissue")]; X = [get(g, k, "shift", "tissue") for g in order if get(g, k, "shift", "tissue")]
    cb = [r['mean_cb'] for r in B]; cr = [r['mean_cr'] for r in B]
    print(f"layer {k}: {len(B)} slides/{int(sum(r['frames'] for r in B))} frames | base Cb {np.mean(cb):+.2f} [{min(cb):+.2f},{max(cb):+.2f}] Cr {np.mean(cr):+.2f} [{min(cr):+.2f},{max(cr):+.2f}] dE {np.mean([r['dE_mean'] for r in B]):.2f} | shift Cb {np.mean([r['mean_cb'] for r in X]):+.2f} [{min(r['mean_cb'] for r in X):+.2f},{max(r['mean_cb'] for r in X):+.2f}] Cr {np.mean([r['mean_cr'] for r in X]):+.2f} RMS Cb {np.mean([r['rms_cb'] for r in X]):.2f} Cr {np.mean([r['rms_cr'] for r in X]):.2f} dE {np.mean([r['dE_mean'] for r in X]):.2f} (worst slide {max(r['dE_mean'] for r in X):.2f}) p99 {np.mean([r['dE_p99'] for r in X]):.1f} >2.3 {100*np.mean([r['dE_gt2p3'] for r in X]):.1f}% >5 {100*np.mean([r['dE_gt5'] for r in X]):.2f}% | RGB mean shift base ({np.mean([r['mean_r'] for r in B]):+.2f},{np.mean([r['mean_g'] for r in B]):+.2f},{np.mean([r['mean_b'] for r in B]):+.2f}) -> ({np.mean([r['mean_r'] for r in X]):+.2f},{np.mean([r['mean_g'] for r in X]):+.2f},{np.mean([r['mean_b'] for r in X]):+.2f})")
print("\n== GLASS and WHITE classes in coded frames (pixel-weighted over slides)")
for c in ("glass", "white"):
    for k in (0, 1, 2, 3):
        B = [get(g, k, "base", c) for g in order if get(g, k, "base", c)]; X = [get(g, k, "shift", c) for g in order if get(g, k, "shift", c)]
        if not B: continue
        n = sum(r['n'] for r in B); w = lambda L, key: sum(r[key] * r['n'] for r in L) / n
        print(f"{c:5s} L{k}: px {n:.2e}; Cb {w(B,'mean_cb'):+.2f}->{w(X,'mean_cb'):+.2f} Cr {w(B,'mean_cr'):+.2f}->{w(X,'mean_cr'):+.2f}; dE {w(B,'dE_mean'):.2f}->{w(X,'dE_mean'):.2f}; >2.3 {100*w(B,'dE_gt2p3'):.0f}%->{100*w(X,'dE_gt2p3'):.0f}%; RGB shift ({w(B,'mean_r'):+.2f},{w(B,'mean_g'):+.2f},{w(B,'mean_b'):+.2f})->({w(X,'mean_r'):+.2f},{w(X,'mean_g'):+.2f},{w(X,'mean_b'):+.2f}); pixels != pure white {100*w(B,'dec_not_white'):.0f}%->{100*w(X,'dec_not_white'):.0f}%")
print("\nY' equal in base and shift output (unclamped pixels), minimum over rows:", min(r['yprime_equal'] for r in rows))
tb_ = [r for r in rows if r['variant'] == "base" and r['cls'] == "tissue"]
print("wrap-artefact pixels excluded (reference below 0 wrapped):", int(sum(r['wrap_px'] for r in tb_)), "of", f"{sum(r['n'] for r in tb_):.2e}", "tissue pixels kept; slides:", sorted({r['slide'][:8] for r in tb_ if r['wrap_px'] > 0}))
print("\n== FILE SIZE (bytes), base -> shift"); tb = ts = 0
for g in order:
    d = S + g; sb = sum(os.path.getsize(f) for f in glob.glob(d + "/base/*.dcm")); ss = sum(os.path.getsize(f) for f in glob.glob(d + "/shift/*.dcm")); tb += sb; ts += ss
    per = [(os.path.getsize(f"{d}/base/{g}_L{k}.dcm"), os.path.getsize(f"{d}/shift/{g}_L{k}.dcm")) for k in range(12) if os.path.exists(f"{d}/base/{g}_L{k}.dcm")]
    big = max((100 * (b2 - b1) / b1, k) for k, (b1, b2) in enumerate(per))
    print(f"{g[:8]} {sb/1e6:8.1f} MB -> {ss/1e6:8.1f} MB  diff {ss-sb:+8d} B ({100*(ss-sb)/sb:+.4f}%); largest per-layer change {big[0]:+.4f}% (layer {big[1]}); layers {len(per)}")
print(f"TOTAL {tb/1e6:.1f} MB -> {ts/1e6:.1f} MB, diff {ts-tb:+d} B ({100*(ts-tb)/tb:+.4f}%)")
print("\n== TIME (wall s; thread-seconds)")
def parse(f):
    t = open(f).read(); w = float(re.search(r"wall ([\d.]+) s", t).group(1)); ph = dict((a, float(b)) for a, b in re.findall(r"(plan|builder|pixel path|omission pixel test|Tier-1|block decode \(wall in phase\)|fast path|verify) ([\d.]+)", t.split("thread-seconds:")[1])); return w, ph
ratios = []; tbw = tsw = 0; t1b = t1s = cb_ = cs_ = 0
for g in order:
    b = sorted(glob.glob(S + g + "/base.run*.log")); s = sorted(glob.glob(S + g + "/shift.run*.log")); wb = [parse(f) for f in b]; ws = [parse(f) for f in s]
    mb = np.mean([w for w, _ in wb]); ms = np.mean([w for w, _ in ws]); tbw += mb; tsw += ms; cpu = lambda L: np.mean([sum(p.values()) for _, p in L]); ratios.append(ms / mb); cb_ += cpu(wb); cs_ += cpu(ws)
    print(f"{g[:8]} base {', '.join('%.1f' % w for w, _ in wb)} s ; shift {', '.join('%.1f' % w for w, _ in ws)} s ; ratio shift/base {ms/mb:.3f}; thread-s {cpu(wb):.0f} -> {cpu(ws):.0f} ({100*(cpu(ws)/cpu(wb)-1):+.1f}%)")
print(f"sum of mean wall: base {tbw:.0f} s, shift {tsw:.0f} s, ratio {tsw/tbw:.4f}; per-slide ratio mean {np.mean(ratios):.3f}, range {min(ratios):.3f}..{max(ratios):.3f}; thread-seconds total {cb_:.0f} -> {cs_:.0f} ({100*(cs_/cb_-1):+.2f}%)")
rep = []
for g in order[:3]:
    for v in ("base", "shift"):
        w = [parse(f)[0] for f in sorted(glob.glob(S + g + f"/{v}.run*.log"))]; rep.append(abs(w[0] - w[1]) / np.mean(w))
print("run-to-run wall difference of the same variant (first three slides, two runs each): mean %.1f%%, max %.1f%%" % (100 * np.mean(rep), 100 * max(rep)))
