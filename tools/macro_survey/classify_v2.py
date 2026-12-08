#!/usr/bin/env python3
"""Stain-family classifier v2 for macro images: looks ONLY inside the red 'scanned area' rectangles.

Why: the red rectangles (and green pen ink on the coverslip) polluted v1 colour statistics. Here:
  1. find the red rectangle outlines (thin red connected components), keep their interiors only;
  2. drop green/teal pen ink (hue 120-200, saturated) and the red lines themselves;
  3. compute colour features of the remaining tissue pixels (hue fractions, Lab chroma, saturation, box coverage);
  4. Wright-Giemsa (WG) smears by rule: median Lab a* of the empty glass inside the boxes > 1.5 (a pink film);
     HE vs DAB by a 2-class logistic regression trained on the owner's labels (ground_truth.csv).
Validation is leave-one-out on the labelled files. Predictions for labelled files are the held-out ones.
This is a stopgap for choosing example files, not a stain diagnosis (see CLAUDE.md, Stain survey).
Usage: classify_v2.py MACRO_DIR GROUND_TRUTH.csv OUT_DIR
"""
import csv, glob, os, sys
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from scipy.optimize import minimize
from skimage.color import rgb2lab

CLASSES = ['HE', 'DAB', 'WG']
FEATS = ['box_cov', 'tissue_frac', 'S_med', 'S_p90', 'V_med', 'f_pink', 'f_purple', 'f_blue', 'f_brown', 'f_dark_brown',
         'a_mean', 'b_mean', 'b_p90', 'a_p90', 'L_p10', 'n_boxes', 'big_box_tissue', 'bg_a', 'bg_b']

def find_boxes(rgb):
    """Red rectangle outlines (about 5 px thick): bbox of a red component whose four edge bands are mostly red
    and whose interior is mostly not red (so handwriting and filled blobs are rejected)."""
    R, G, B = [rgb[..., i].astype(np.int16) for i in range(3)]
    red = (R > 150) & (G < 120) & (B < 120) & (R - G > 60)
    lab, n = ndi.label(red, structure=np.ones((3, 3)))
    boxes = []
    for i, sl in enumerate(ndi.find_objects(lab), 1):
        y0, y1, x0, x1 = sl[0].start, sl[0].stop, sl[1].start, sl[1].stop
        h, w = y1 - y0, x1 - x0
        if h < 14 or w < 14: continue
        m = red[y0:y1, x0:x1]
        band = min(6, h // 3, w // 3)
        cov = [m[:band].any(0).mean(), m[-band:].any(0).mean(), m[:, :band].any(1).mean(), m[:, -band:].any(1).mean()]
        inner = m[band + 2:-band - 2, band + 2:-band - 2]
        if min(cov) < 0.85 or (inner.size and inner.mean() > 0.05): continue
        boxes.append((y0, y1, x0, x1))
    return red, boxes

def features(path):
    im = Image.open(path).convert('RGB')
    rgb = np.asarray(im)
    H, W = rgb.shape[:2]
    red, boxes = find_boxes(rgb)
    inside = np.zeros((H, W), bool)
    for y0, y1, x0, x1 in boxes:
        inside[y0 + 4:y1 - 4, x0 + 4:x1 - 4] = True
    fallback = not inside.any()
    if fallback:
        inside[20:-20, int(0.12 * W):-20] = True
    red_d = ndi.binary_dilation(red, iterations=2)
    hsv = np.asarray(im.convert('HSV')).astype(np.float32)
    h = hsv[..., 0] * (360 / 255); s = hsv[..., 1] / 255; v = hsv[..., 2] / 255
    ink = ((h >= 120) & (h < 200) & (s > 0.25)) | ((v < 0.45) & (s < 0.35))     # green/teal pen and black/grey marker
    ink = ndi.binary_dilation(ink, iterations=3)
    ok = inside & ~red_d & ~ink
    tis = ok & (s > 0.10) & (v > 0.2)
    n_ok = max(int(ok.sum()), 1); nt = int(tis.sum())
    f = dict.fromkeys(FEATS, 0.0)
    f['box_cov'] = float(inside.mean()); f['n_boxes'] = float(len(boxes)); f['tissue_frac'] = nt / n_ok
    if nt > 30:
        hh, ss, vv = h[tis], s[tis], v[tis]
        f['S_med'] = float(np.median(ss)); f['S_p90'] = float(np.percentile(ss, 90)); f['V_med'] = float(np.median(vv))
        f['f_pink'] = float(((hh >= 318) | (hh < 12)).mean()); f['f_purple'] = float(((hh >= 262) & (hh < 318)).mean())
        f['f_blue'] = float(((hh >= 190) & (hh < 262)).mean()); f['f_brown'] = float(((hh >= 12) & (hh < 75)).mean())
        f['f_dark_brown'] = float((((hh >= 12) & (hh < 45)) & (vv < 0.65)).mean())
        sub = rgb[tis][::max(1, nt // 40000)]
        lab = rgb2lab(sub.reshape(-1, 1, 3).astype(np.float64) / 255).reshape(-1, 3)
        f['a_mean'] = float(lab[:, 1].mean()); f['b_mean'] = float(lab[:, 2].mean())
        f['b_p90'] = float(np.percentile(lab[:, 2], 90)); f['a_p90'] = float(np.percentile(lab[:, 1], 90)); f['L_p10'] = float(np.percentile(lab[:, 0], 10))
        big = max(boxes, key=lambda b: (b[1] - b[0]) * (b[3] - b[2])) if boxes else None
        if big:
            m = np.zeros((H, W), bool); m[big[0] + 4:big[1] - 4, big[2] + 4:big[3] - 4] = True
            f['big_box_tissue'] = float((tis & m).sum() / max(int((ok & m).sum()), 1))
    bgm = ok & (s <= 0.10) & (v > 0.5)                       # 'empty' glass inside the boxes
    if int(bgm.sum()) > 100:
        sub = rgb[bgm][::max(1, int(bgm.sum()) // 20000)]
        lab = rgb2lab(sub.reshape(-1, 1, 3).astype(np.float64) / 255).reshape(-1, 3)
        f['bg_a'] = float(np.median(lab[:, 1])); f['bg_b'] = float(np.median(lab[:, 2]))
    return np.array([f[k] for k in FEATS], np.float64), boxes, fallback

def fit(X, y, lam=1.0, w=None, K=2):
    n, d = X.shape
    Y = np.eye(K)[y]
    w = np.ones(n) if w is None else w
    def loss(theta):
        Wt = theta[:d * K].reshape(d, K); b = theta[d * K:]
        Z = X @ Wt + b; Z -= Z.max(1, keepdims=True); P = np.exp(Z); P /= P.sum(1, keepdims=True)
        L = -(w * np.log(P[np.arange(n), y] + 1e-12)).sum() / n + lam * (Wt ** 2).sum() / (2 * n)
        G = (P - Y) * w[:, None]
        gW = X.T @ G / n + lam * Wt / n; gb = G.sum(0) / n
        return L, np.concatenate([gW.ravel(), gb])
    r = minimize(loss, np.zeros(d * K + K), jac=True, method='L-BFGS-B', options={'maxiter': 500})
    return r.x
def predict(theta, X, K=2):
    d = X.shape[1]
    Z = X @ theta[:d * K].reshape(d, K) + theta[d * K:]; Z -= Z.max(1, keepdims=True); P = np.exp(Z); return P / P.sum(1, keepdims=True)

def sheet(items, out, tw=470, th=250, cols=4):
    rows = (len(items) + cols - 1) // cols
    S = Image.new('RGB', (cols * tw, rows * (th + 30)), 'white'); d = ImageDraw.Draw(S)
    for i, (path, cap, flag) in enumerate(items):
        im = Image.open(path).convert('RGB'); im.thumbnail((tw - 4, th))
        x, y = (i % cols) * tw, (i // cols) * (th + 30)
        S.paste(im, (x + 2, y))
        d.rectangle([x, y, x + tw - 1, y + th + 29], outline={'agree': (0, 150, 0), 'disagree': (220, 0, 0), 'unlabelled': (120, 120, 120)}[flag], width=2)
        d.text((x + 4, y + th + 4), cap[0], fill='black'); d.text((x + 4, y + th + 16), cap[1], fill='black')
    S.save(out, quality=85)

def main(mdir, gtp, odir):
    os.makedirs(odir, exist_ok=True)
    files = sorted(glob.glob(os.path.join(mdir, '*.jpg')))
    names = [os.path.basename(f)[:-4] for f in files]
    F, nbox, fb = [], [], []
    for f in files:
        x, boxes, fallback = features(f); F.append(x); nbox.append(len(boxes)); fb.append(fallback)
    F = np.array(F)
    gt = {r['file']: r['label'] for r in csv.DictReader(open(gtp))}
    lab_idx = [i for i, n in enumerate(names) if n in gt]
    mu = F[lab_idx].mean(0); sd = F[lab_idx].std(0) + 1e-9
    Z = (F - mu) / sd
    WG_BG_A = 1.5            # rule: a pink film (median Lab a* of empty glass inside the boxes) = whole-glass smear;
                             # measured: all 8 W-G >= 2.9, sampled H&E/DAB <= 0.0 (owner labels, 2026-12-07)
    bga = F[:, FEATS.index('bg_a')]
    wg_rule = bga > WG_BG_A
    y = np.array([CLASSES.index(gt[names[i]]) for i in lab_idx])
    he_dab = [j for j in range(len(y)) if y[j] < 2]                        # train HE vs DAB only
    XL = Z[lab_idx]; yb = y[he_dab]; Xb = XL[he_dab]
    P = np.zeros((len(names), 3))
    for j in range(len(y)):                                                # leave-one-out
        i = lab_idx[j]
        if y[j] < 2:
            keep = [q for q in range(len(he_dab)) if he_dab[q] != j]
            pb = predict(fit(Xb[keep], yb[keep]), Z[i:i + 1])[0]
        else:
            pb = predict(fit(Xb, yb), Z[i:i + 1])[0]
        P[i, :2] = pb
    th_all = fit(Xb, yb)
    un = [i for i in range(len(names)) if i not in set(lab_idx)]
    if un: P[un, :2] = predict(th_all, Z[un])
    for i in range(len(names)):
        if wg_rule[i]: P[i] = [0, 0, 1.0]
    P = np.where(wg_rule[:, None], P, P * np.array([1, 1, 0]))
    pred = P.argmax(1)
    conf = np.zeros((3, 3), int)
    for j, i in enumerate(lab_idx): conf[y[j], pred[i]] += 1
    acc = np.trace(conf) / conf.sum()
    lines = ['Leave-one-out accuracy on %d labelled files: %.1f%%' % (len(y), 100 * acc), 'rows = owner label, cols = predicted', '         ' + ' '.join('%5s' % c for c in CLASSES)]
    for k, c in enumerate(CLASSES): lines.append('%-8s %s' % (c, ' '.join('%5d' % v for v in conf[k])))
    lines.append('boxes not found (fallback to whole slide): %d files' % sum(fb))
    with open(os.path.join(odir, 'validation.txt'), 'w') as fh: fh.write('\n'.join(lines) + '\n')
    print('\n'.join(lines))
    with open(os.path.join(odir, 'survey_v2.csv'), 'w', newline='') as fh:
        w = csv.writer(fh); w.writerow(['file', 'predicted', 'p_HE', 'p_DAB', 'p_WG', 'owner_label', 'agree', 'n_boxes', 'box_fallback'] + FEATS)
        for i, n in enumerate(names):
            ol = gt.get(n, ''); w.writerow([n, CLASSES[pred[i]]] + ['%.3f' % p for p in P[i]] + [ol, ('' if not ol else int(ol == CLASSES[pred[i]])), nbox[i], int(fb[i])] + ['%.4f' % v for v in F[i]])
    groups = {c: [] for c in CLASSES}
    for i, n in enumerate(names): groups[CLASSES[pred[i]]].append(i)
    for c in CLASSES:
        idx = sorted(groups[c], key=lambda i: -P[i].max())
        dis = [i for i in idx if names[i] in gt and gt[names[i]] != c]
        order = dis + [i for i in idx if i not in set(dis)]               # disagreements first
        for part in range(0, len(order), 24):
            items = []
            for i in order[part:part + 24]:
                n = names[i]; ol = gt.get(n, '')
                flag = 'unlabelled' if not ol else ('agree' if ol == c else 'disagree')
                items.append((files[i], ('%s  pred %s %.2f' % (n[:8], c, P[i].max()), 'owner: %s' % (ol or '(none)')), flag))
            sheet(items, os.path.join(odir, 'pred_%s_%d.jpg' % (c, part // 24 + 1)))
    with open(os.path.join(odir, 'by_prediction.txt'), 'w') as fh:
        for c in CLASSES:
            fh.write('## %s (%d)\n' % (c, len(groups[c])))
            for i in sorted(groups[c], key=lambda i: -P[i].max()): fh.write('   %s  p=%.2f  owner=%s\n' % (names[i], P[i].max(), gt.get(names[i], '-')))
    print({c: len(groups[c]) for c in CLASSES})

if __name__ == '__main__':
    main(*sys.argv[1:4])
