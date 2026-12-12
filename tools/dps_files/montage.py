#!/usr/bin/env python3
"""Montage of LABEL | MACRO | THUMBNAIL blk images for random slides. Read-only; run with -I.

    .venv/bin/python3 -I tools/dps_files/montage.py BLK_TOPDIR MAP.tsv OUT.png [--n 6 --seed 7 --height 300]

Only top-level .blk files are opened (a slide whose blk lives in a subfolder is skipped).
Each row is scaled to the same height; the THUMBNAIL is enlarged to that height, so it looks soft.
"""
import argparse, os, random
import numpy as np
from PIL import Image, ImageDraw

ap = argparse.ArgumentParser()
ap.add_argument("blk_dir"); ap.add_argument("map_tsv"); ap.add_argument("out")
ap.add_argument("--n", type=int, default=6); ap.add_argument("--seed", type=int, default=7)
ap.add_argument("--height", type=int, default=300)
a = ap.parse_args()

mp = {}
for l in open(a.map_tsv, encoding="utf-8"):
    p = l.rstrip("\n").split("\t")
    if len(p) >= 6:
        mp.setdefault(p[0], {})[p[1]] = (p[2], int(p[3]), int(p[4]))   # name, rows, cols
ok = sorted(k for k, v in mp.items() if len(v) == 3 and all("/" not in x[0] for x in v.values()))
pick = random.Random(a.seed).sample(ok, a.n)

def load(role, fn):
    name, r, c = mp[fn][role]
    return Image.fromarray(np.fromfile(os.path.join(a.blk_dir, name), dtype=np.uint8).reshape(r, c, 3))

H, gap, cap = a.height, 12, 18
rows = []
for fn in pick:
    ims = []
    for role in ("LABEL", "MACRO", "THUMB"):
        im = load(role, fn)
        ims.append(im.resize((max(1, round(im.width * H / im.height)), H), Image.LANCZOS))
    rows.append((fn, ims))
W = max(sum(i.width for i in ims) + gap * 2 for _, ims in rows) + 2 * gap
canvas = Image.new("RGB", (W, len(rows) * (H + cap + gap) + gap), (40, 40, 40))
d = ImageDraw.Draw(canvas)
y = gap
for fn, ims in rows:
    d.text((gap, y), f"{fn[:8]}   LABEL | MACRO | THUMBNAIL (thumb enlarged)", fill=(230, 230, 230))
    x = gap
    for im in ims:
        canvas.paste(im, (x, y + cap)); x += im.width + gap
    y += H + cap + gap
canvas.save(a.out)
print("wrote", a.out, canvas.size, [fn[:8] for fn in pick])
