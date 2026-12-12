#!/usr/bin/env python3
"""MACRO without and with its ICC profile, side by side, for the same random slides as montage.py.

Read-only; run with -I. Only top-level files of ISYNTAX_TOPDIR are opened.

    .venv/bin/python3 -I tools/dps_files/montage_icc.py ISYNTAX_TOPDIR MAP.tsv OUT.png [--n 6 --seed 7 --height 330 --intent perceptual|relative]

Left  : the embedded MACRO JPEG decoded as-is (identical, within +-3 levels, to the .blk file).
Right : the same pixels converted from the MACRO's own ICC profile (DICOM_ICCPROFILE in the XML header)
        to sRGB with Pillow/littleCMS (ImageCms.profileToProfile), default rendering intent perceptual.
The slide selection uses the same rule as montage.py (slides whose three blk files are all top-level).
"""
import argparse, base64, io, os, random, re, time
import numpy as np
from PIL import Image, ImageCms, ImageDraw

OBJ = re.compile(rb'<DataObject ObjectType="DPScannedImage"[^>]*>')
TYPE = re.compile(rb'<Attribute Name="PIM_DP_IMAGE_TYPE"[^>]*>([A-Z]+)<')
DATA = re.compile(rb'<Attribute Name="PIM_DP_IMAGE_DATA"[^>]*>([^<]*)<')
ICC = re.compile(rb'<Attribute Name="DICOM_ICCPROFILE"[^>]*>([^<]*)<')


def read_header(path):
    for a in range(6):
        try:
            buf = bytearray()
            with open(path, "rb") as f:
                while True:
                    c = f.read(1 << 20)
                    if not c:
                        raise ValueError("no EOT")
                    s = max(0, len(buf) - 1)
                    buf += c
                    i = buf.find(b"\x04", s)
                    if i >= 0:
                        return bytes(buf[:i])
        except OSError as ex:
            print("  retry", os.path.basename(path), ex, flush=True)
            time.sleep(5 * (a + 1))
    raise OSError(path)


def macro(xml):
    pos = [m.start() for m in OBJ.finditer(xml)] + [len(xml)]
    for a, b in zip(pos, pos[1:]):
        seg = xml[a:b]
        t = TYPE.search(seg)
        if t and t.group(1) == b"MACROIMAGE":
            d, i = DATA.search(seg), ICC.search(seg)
            return base64.b64decode(d.group(1)), base64.b64decode(i.group(1)) if i else None
    raise ValueError("no MACROIMAGE")


def patch_gamma(icc, g):
    """Return a copy of a matrix/TRC ICC profile whose single-gamma rTRC/gTRC/bTRC curves are set to g."""
    import struct
    b = bytearray(icc)
    n = struct.unpack(">I", b[128:132])[0]
    for i in range(n):
        sig = bytes(b[132 + 12 * i:136 + 12 * i])
        o, sz = struct.unpack(">II", b[136 + 12 * i:144 + 12 * i])
        if sig in (b"rTRC", b"gTRC", b"bTRC") and bytes(b[o:o + 4]) == b"curv" and struct.unpack(">I", b[o + 8:o + 12])[0] == 1:
            b[o + 12:o + 14] = struct.pack(">H", int(round(g * 256)))
    return bytes(b)


ap = argparse.ArgumentParser()
ap.add_argument("isyntax_dir"); ap.add_argument("map_tsv"); ap.add_argument("out")
ap.add_argument("--n", type=int, default=6); ap.add_argument("--seed", type=int, default=7)
ap.add_argument("--height", type=int, default=330)
ap.add_argument("--experiment-gamma", type=float, default=0.0, help="also show the ICC with its TRC gamma replaced (hypothesis test)")
ap.add_argument("--intent", default="perceptual", choices=["perceptual", "relative"])
a = ap.parse_args()

mp = {}
for l in open(a.map_tsv, encoding="utf-8"):
    p = l.rstrip("\n").split("\t")
    if len(p) >= 6:
        mp.setdefault(p[0], {})[p[1]] = p[2]
ok = sorted(k for k, v in mp.items() if len(v) == 3 and all("/" not in x for x in v.values()))
pick = random.Random(a.seed).sample(ok, a.n)          # same draw as montage.py

srgb = ImageCms.createProfile("sRGB")
intent = {"perceptual": ImageCms.Intent.PERCEPTUAL, "relative": ImageCms.Intent.RELATIVE_COLORIMETRIC}[a.intent]
H, gap, cap = a.height, 12, 18
rows, stats = [], []
for fn in pick:
    jpeg, icc = macro(read_header(os.path.join(a.isyntax_dir, fn)))
    im = Image.open(io.BytesIO(jpeg)).convert("RGB")
    if icc:
        cor = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(icc)), srgb,
                                        renderingIntent=intent, outputMode="RGB")
    else:
        cor = im
    exp = None
    if a.experiment_gamma and icc:
        exp = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(patch_gamma(icc, a.experiment_gamma))), srgb,
                                        renderingIntent=intent, outputMode="RGB")
    A, B = np.asarray(im, dtype=np.float64), np.asarray(cor, dtype=np.float64)
    stats.append((fn[:8], im.size, len(icc) if icc else 0, B.mean(axis=(0, 1)) - A.mean(axis=(0, 1)), np.abs(B - A).mean()))
    sc = lambda x: x.resize((round(x.width * H / x.height), H), Image.LANCZOS)
    rows.append((fn, sc(im), sc(cor), sc(exp) if exp is not None else None))
W = max(r[1].width + r[2].width + (r[3].width if r[3] is not None else 0) for r in rows) + 4 * gap
canvas = Image.new("RGB", (W, len(rows) * (H + cap + gap) + gap), (40, 40, 40))
d = ImageDraw.Draw(canvas)
y = gap
for fn, left, right, third in rows:
    d.text((gap, y), f"{fn[:8]}   MACRO without ICC (as stored)", fill=(230, 230, 230))
    d.text((gap + left.width + gap, y), f"MACRO through its own ICC profile -> sRGB ({a.intent})", fill=(230, 230, 230))
    canvas.paste(left, (gap, y + cap)); canvas.paste(right, (gap + left.width + gap, y + cap))
    if third is not None:
        x3 = gap + left.width + gap + right.width + gap
        d.text((x3, y), f"EXPERIMENT: ICC with gamma {a.experiment_gamma} instead of 1.0", fill=(255, 210, 120))
        canvas.paste(third, (x3, y + cap))
    y += H + cap + gap
canvas.save(a.out)
for s in stats:
    print(f"{s[0]} {s[1][0]}x{s[1][1]} icc={s[2]}B mean RGB shift (with-without) = {np.round(s[3],1)} mean|diff|={s[4]:.1f}")
print("wrote", a.out, canvas.size)
