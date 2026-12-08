#!/usr/bin/env python3
"""Colour-family survey of macro images (stopgap for choosing example files; NOT a stain diagnosis).

Input : a folder of macro JPEGs (named <uuid>.jpg).  Output folder gets:
  survey.csv           one row per image: tissue pixel count, fraction per colour family, category
  category_<name>.jpg  contact sheet per category (filename under each thumbnail) for manual review
  by_category.txt      file names grouped by category, with the candidate stains from the reference table
Macro images carry red scan-area rectangles, '+' fiducials and sometimes red/pink ink; the red
rectangles are masked, grey marks are excluded by the saturation threshold, ink is NOT removed
(so a heavily inked slide can drift towards 'pink').
Usage: classify_macro.py MACRO_DIR OUT_DIR
"""
import csv, os, sys, glob
import numpy as np
from PIL import Image, ImageDraw

FAMILIES = ['pink', 'magenta_purple', 'blue', 'teal_green', 'brown_yellow', 'dark_grey']
CANDIDATES = {
    'H&E_like':        'H&E (pink + purple/blue both present); also Giemsa, trichrome red parts',
    'pink':            'eosin-heavy H&E, Congo red, elastic (pale pink), reticulum counterstain',
    'magenta_purple':  'PAS, Diastase/PAS, Jones, Giemsa, Gram, purple-leaning H&E',
    'blue':            'hematoxylin-only (DAB-negative immunostain), Alcian blue, iron, trichrome blue',
    'teal_green':      'GMS, Lt Green counterstains, Jones Lt Green, Alcian blue (cyan), trichrome green',
    'brown_yellow':    'DAB immunostain, Steiner, mucicarmine, Alcian yellow, Gram (yellow)',
    'dark_grey':       'reticulum, GMS (black silver), heavily pigmented tissue',
    'faint_or_none':   'too little stain to classify (blank, very pale, or not tissue)',
    'mixed_review':    'two non-pink families of similar size (e.g. brown+blue = DAB with hematoxylin)',
}

def hsv_arrays(im):
    h, s, v = [np.asarray(c, dtype=np.float32) for c in im.convert('HSV').split()]
    return h * (360.0 / 255.0), s / 255.0, v / 255.0

def dilate(m, r=2):
    o = m.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            o |= np.roll(np.roll(m, dy, 0), dx, 1)
    return o

def analyse(path):
    im = Image.open(path).convert('RGB')
    if im.width > 800:
        im = im.resize((800, round(im.height * 800 / im.width)), Image.BILINEAR)
    a = np.asarray(im).astype(np.int16)
    R, G, B = a[..., 0], a[..., 1], a[..., 2]
    box = dilate((R > 180) & (G < 90) & (B < 90) & (R - G > 110), 2)
    h, s, v = hsv_arrays(im)
    tissue = (s > 0.13) & (v > 0.20) & ~box
    dark = (v < 0.40) & (s < 0.35) & ~box            # black/grey silver or pigment
    n = int(tissue.sum())
    fam = dict.fromkeys(FAMILIES, 0.0)
    nd = int(dark.sum())
    if n + nd > 0:
        hh = h[tissue]
        fam['pink']           = float(((hh >= 318) | (hh < 12)).sum())
        fam['magenta_purple'] = float(((hh >= 262) & (hh < 318)).sum())
        fam['blue']           = float(((hh >= 190) & (hh < 262)).sum())
        fam['teal_green']     = float(((hh >= 75) & (hh < 190)).sum())
        fam['brown_yellow']   = float(((hh >= 12) & (hh < 75)).sum())
        fam['dark_grey']      = float(nd)
        tot = sum(fam.values())
        fam = {k: v_ / tot for k, v_ in fam.items()}
    return n + nd, fam, im.size

def categorise(npx, fam, size):
    if npx < 0.0015 * size[0] * size[1]:
        return 'faint_or_none'
    top = sorted(fam.items(), key=lambda kv: -kv[1])
    (n1, f1), (n2, f2) = top[0], top[1]
    pk, mp, bl = fam['pink'], fam['magenta_purple'], fam['blue']
    if pk >= 0.20 and (mp + bl) >= 0.15 and pk + mp + bl >= 0.70:
        return 'H&E_like' if pk >= mp or pk >= 0.35 else 'magenta_purple'
    if f2 >= 0.6 * f1 and f1 < 0.75 and {n1, n2} != {'pink', 'magenta_purple'}:
        return 'mixed_review'
    return n1

def sheet(files, titles, out, tw=400, th=210, cols=4):
    rows = (len(files) + cols - 1) // cols
    S = Image.new('RGB', (cols * tw, rows * (th + 16)), 'white')
    d = ImageDraw.Draw(S)
    for i, (f, t) in enumerate(zip(files, titles)):
        try:
            im = Image.open(f).convert('RGB'); im.thumbnail((tw, th))
        except Exception:
            im = Image.new('RGB', (tw, th), 'lightgrey')
        x, y = (i % cols) * tw, (i // cols) * (th + 16)
        S.paste(im, (x, y)); d.text((x + 2, y + th + 2), t, fill='black')
    S.save(out, quality=85)

def main(mdir, odir):
    os.makedirs(odir, exist_ok=True)
    files = sorted(glob.glob(os.path.join(mdir, '*.jpg')))
    rows = []
    for f in files:
        try:
            npx, fam, size = analyse(f)
            cat = categorise(npx, fam, size)
        except Exception as e:
            npx, fam, size, cat = 0, dict.fromkeys(FAMILIES, 0.0), (0, 0), 'ERROR:' + str(e)
        rows.append((os.path.basename(f)[:-4], npx, fam, cat, f))
    with open(os.path.join(odir, 'survey.csv'), 'w', newline='') as fh:
        w = csv.writer(fh); w.writerow(['file', 'colour_px'] + FAMILIES + ['category'])
        for n, npx, fam, cat, _ in rows:
            w.writerow([n, npx] + ['%.3f' % fam[k] for k in FAMILIES] + [cat])
    cats = sorted({r[3] for r in rows})
    with open(os.path.join(odir, 'by_category.txt'), 'w') as fh:
        for c in cats:
            m = [r for r in rows if r[3] == c]
            fh.write('## %s  (%d files)\n   candidates: %s\n' % (c, len(m), CANDIDATES.get(c, '')))
            for r in m: fh.write('   %s\n' % r[0])
            fh.write('\n')
    for c in cats:
        m = [r for r in rows if r[3] == c]
        for part in range(0, len(m), 40):
            sub = m[part:part + 40]
            sheet([r[4] for r in sub], [r[0][:8] + ' ' + ' '.join('%s%.0f' % (k[:2], 100 * r[2][k]) for k in FAMILIES if r[2][k] >= .1) for r in sub],
                  os.path.join(odir, 'category_%s_%d.jpg' % (c.replace('&', 'and'), part // 40 + 1)))
    print({c: sum(1 for r in rows if r[3] == c) for c in cats})

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
