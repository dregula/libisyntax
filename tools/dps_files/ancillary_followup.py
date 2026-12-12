#!/usr/bin/env python3
"""Follow-up on ancillary images: ICC profiles, colour correction, and what the THUMB contains.

Read-only; run with -I. Only top-level files of ISYNTAX_TOPDIR / BLK_TOPDIR are opened.

    .venv/bin/python3 -I tools/dps_files/ancillary_followup.py ISYNTAX_TOPDIR BLK_TOPDIR MAP.tsv OUT_PREFIX FILE.isyntax ...

For each .isyntax:
  * every DPScannedImage block in the XML header: type, DICOM_ICCPROFILE length/description/colour space,
    md5 of the profile bytes, embedded JPEG size;
  * colour test: embedded JPEG decoded as-is vs blk (already ~identical) and embedded JPEG converted
    through its ICC profile to sRGB vs blk -> tells whether the blk holds ICC-corrected pixels;
  * thumbnail test: normalised cross-correlation of the THUMB blk (grey) against the camera image made
    by placing LABEL | MACRO side by side (same height), over a range of scales.
Writes OUT_PREFIX.tsv (summary) and OUT_PREFIX_facts.sql (scan.FileFact inserts, evidence 'measured').
"""
import base64, hashlib, io, os, re, sys, time
import numpy as np
from PIL import Image, ImageCms

OBJ = re.compile(rb'<DataObject ObjectType="DPScannedImage"[^>]*>')
TYPE = re.compile(rb'<Attribute Name="PIM_DP_IMAGE_TYPE"[^>]*>([A-Z]+)<')
DATA = re.compile(rb'<Attribute Name="PIM_DP_IMAGE_DATA"[^>]*>([^<]*)<')
ICC = re.compile(rb'<Attribute Name="DICOM_ICCPROFILE"[^>]*>([^<]*)<')


def retry(fn, what):
    for a in range(5):
        try:
            return fn()
        except OSError as ex:
            print(f"  {what}: {ex} (attempt {a + 1})", flush=True)
            time.sleep(5 * (a + 1))
    raise OSError(what)


def read_header(path):
    def go():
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
    return retry(go, os.path.basename(path))


def blocks(xml):
    pos = [m.start() for m in OBJ.finditer(xml)]
    pos.append(len(xml))
    out = []
    for a, b in zip(pos, pos[1:]):
        seg = xml[a:b]
        t = TYPE.search(seg)
        if not t:
            continue
        d, i = DATA.search(seg), ICC.search(seg)
        out.append(dict(type=t.group(1).decode(),
                        jpeg=base64.b64decode(d.group(1)) if d else None,
                        icc=base64.b64decode(i.group(1)) if i else None))
    return out


def prof_info(raw):
    p = ImageCms.ImageCmsProfile(io.BytesIO(raw))
    try:
        desc = ImageCms.getProfileDescription(p).strip()
    except Exception:
        desc = "?"
    return dict(desc=desc, cs=p.profile.xcolor_space.strip(), cls=p.profile.device_class,
                ver=f"{p.profile.version:.1f}", md5=hashlib.md5(raw).hexdigest()[:10], bytes=len(raw)), p


def mad(a, b):
    d = np.abs(a.astype(np.int16) - b.astype(np.int16))
    return float(d.mean()), int(d.max()), float((d.max(axis=2) == 0).mean())


def ncc_search(big, t):
    """Best normalised cross-correlation of grey template t inside grey image big (valid positions)."""
    H, W = big.shape
    h, w = t.shape
    if h > H or w > W:
        return -1.0, 0, 0
    tz = t - t.mean()
    tn = np.sqrt((tz ** 2).sum())
    if tn < 1e-6:
        return -1.0, 0, 0
    fs = (H + h, W + w)
    cross = np.fft.irfft2(np.fft.rfft2(big, fs) * np.conj(np.fft.rfft2(tz, fs)), fs)[:H - h + 1, :W - w + 1]
    ii = np.pad(big, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    ii2 = np.pad(big ** 2, ((1, 0), (1, 0))).cumsum(0).cumsum(1)

    def box(I):
        return I[h:, w:] - I[:-h, w:] - I[h:, :-w] + I[:-h, :-w]
    s, s2 = box(ii), box(ii2)
    var = np.maximum(s2 - s * s / (h * w), 1e-6)
    ncc = cross / (tn * np.sqrt(var))
    k = np.unravel_index(np.argmax(ncc), ncc.shape)
    return float(ncc[k]), int(k[1]), int(k[0])


def thumb_vs_camera(thumb, label, macro):
    cam = np.concatenate([label, macro], axis=1)           # LABEL | MACRO, same height
    g = lambda a: a.astype(np.float64).mean(axis=2)
    cg, tg = g(cam), g(thumb)
    Wl = label.shape[1]
    best = (-1, None)
    def at(s):
        sw, sh = int(round(cam.shape[1] / s)), int(round(cam.shape[0] / s))
        small = np.asarray(Image.fromarray(cg.astype(np.float32), mode="F").resize((sw, sh), Image.BOX), dtype=np.float64)
        return ncc_search(small, tg)
    coarse = np.arange(1.5, 14.0, 0.5)
    for s in coarse:
        c, x, y = at(s)
        if c > best[0]:
            best = (c, (s, x, y))
    s0 = best[1][0]
    for s in np.arange(max(1.0, s0 - 0.5), s0 + 0.51, 0.05):
        c, x, y = at(s)
        if c > best[0]:
            best = (c, (s, x, y))
    c, (s, x, y) = best
    x0, y0, x1, y1 = x * s, y * s, (x + tg.shape[1]) * s, (y + tg.shape[0]) * s
    return dict(ncc=c, scale=s, box=(round(x0), round(y0), round(x1), round(y1)), cam_w=cam.shape[1], cam_h=cam.shape[0],
                label_w=Wl, in_label=max(0.0, min(x1, Wl) - x0) / (x1 - x0), covers_full_camera=(x1 - x0) / cam.shape[1])


def q(s):
    return "N'" + str(s).replace("'", "''") + "'"


def main():
    isx_dir, blk_dir, mp_path, out = sys.argv[1:5]
    files = sys.argv[5:]
    mp = {}
    for l in open(mp_path, encoding="utf-8"):
        p = l.rstrip("\n").split("\t")
        if len(p) >= 6:
            mp.setdefault(p[0], {})[p[1]] = (p[2], int(p[3] or 0), int(p[4] or 0))
    srgb = ImageCms.createProfile("sRGB")
    lines, facts = [], []

    def add(fn, name, val):
        facts.append((fn, name, val))
        lines.append(f"{fn[:8]}\t{name}\t{val}")

    for fn in files:
        xml = read_header(os.path.join(isx_dir, fn))
        bl = blocks(xml)
        add(fn, "header_blocks", ";".join(f"{b['type']}(icc={len(b['icc']) if b['icc'] else 0},jpeg={len(b['jpeg']) if b['jpeg'] else 0})" for b in bl))
        pix = {}
        for b in bl:
            if b["type"] not in ("LABELIMAGE", "MACROIMAGE"):
                if b["icc"]:
                    pi, _ = prof_info(b["icc"])
                    add(fn, f"icc_{b['type'].lower()}", f"{pi['desc']} | {pi['cs']} {pi['cls']} v{pi['ver']} | {pi['bytes']} B md5={pi['md5']}")
                continue
            role = "LABEL" if b["type"] == "LABELIMAGE" else "MACRO"
            im = Image.open(io.BytesIO(b["jpeg"]))
            jpeg_icc = len(im.info.get("icc_profile", b"") or b"")
            rgb = im.convert("RGB")
            blkp, rows, cols = mp[fn][role]
            if "/" in blkp:
                add(fn, f"colour_{role.lower()}", "blk in subfolder: not read")
                pix[role] = None
                continue
            blk = retry(lambda: np.fromfile(os.path.join(blk_dir, blkp), dtype=np.uint8), blkp).reshape(rows, cols, 3)
            pix[role] = blk
            raw = np.asarray(rgb)
            m_raw = mad(raw, blk)
            if b["icc"]:
                pi, prof = prof_info(b["icc"])
                add(fn, f"icc_{role.lower()}", f"{pi['desc']} | {pi['cs']} {pi['cls']} v{pi['ver']} | {pi['bytes']} B md5={pi['md5']} | jpeg_embedded_icc={jpeg_icc}")
                try:
                    cor = ImageCms.profileToProfile(rgb, prof, srgb, outputMode="RGB")
                    m_cor = mad(np.asarray(cor), blk)
                    add(fn, f"colour_{role.lower()}", f"blk vs JPEG-as-is mean_abs={m_raw[0]:.3f} max={m_raw[1]}; blk vs JPEG-through-ICC-to-sRGB mean_abs={m_cor[0]:.3f} max={m_cor[1]} -> "
                        + ("blk = uncorrected JPEG pixels" if m_raw[0] < m_cor[0] else "blk looks ICC-corrected"))
                except Exception as ex:
                    add(fn, f"colour_{role.lower()}", f"ICC transform failed: {str(ex)[:60]}; blk vs JPEG-as-is mean_abs={m_raw[0]:.3f}")
            else:
                add(fn, f"icc_{role.lower()}", f"none in header (jpeg_embedded_icc={jpeg_icc})")
                add(fn, f"colour_{role.lower()}", f"no ICC to apply; blk vs JPEG-as-is mean_abs={m_raw[0]:.3f} max={m_raw[1]}")
        tp, trows, tcols = mp[fn]["THUMB"]
        if pix.get("LABEL") is not None and pix.get("MACRO") is not None and "/" not in tp:
            th = retry(lambda: np.fromfile(os.path.join(blk_dir, tp), dtype=np.uint8), tp).reshape(trows, tcols, 3)
            r = thumb_vs_camera(th, pix["LABEL"], pix["MACRO"])
            add(fn, "thumb_vs_camera", f"thumb {tcols}x{trows}; best NCC={r['ncc']:.3f} at {r['scale']:.2f} camera-px per thumb-px; "
                f"crop box (camera px) {r['box']} of camera {r['cam_w']}x{r['cam_h']} (label width {r['label_w']}); "
                f"{100*r['in_label']:.0f}% of crop over LABEL part; crop width = {100*r['covers_full_camera']:.0f}% of camera width")
        print(fn, "done", flush=True)
    with open(out + ".tsv", "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    with open(out + "_facts.sql", "w", encoding="utf-8", newline="\n") as fh:
        fh.write("SET NOCOUNT ON; SET QUOTED_IDENTIFIER ON;\nUSE DpsFiles;\n")
        for fn, n, v in facts:
            fh.write("INSERT scan.FileFact (scan_id, rel_path, fact_name, fact_value, evidence, source) VALUES "
                     f"(1, {q(fn)}, '{n}', {q(v)}, 'measured', N'tools/dps_files/ancillary_followup.py');\n")
        fh.write("EXEC scan.usp_ResolveSlideGuids 1;\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
