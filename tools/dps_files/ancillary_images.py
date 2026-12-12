#!/usr/bin/env python3
"""Compare the base64 images in an iSyntax FIC/XML header with the matching .blk files.

Read-only. Run with -I (needs numpy + Pillow, the repo .venv has them):

    .venv/bin/python3 -I tools/dps_files/ancillary_images.py \
        ISYNTAX_TOPDIR BLK_TOPDIR MAP.tsv OUT_PREFIX [--n 5 --seed 20261211 | --files a.isyntax b.isyntax]

* Only files directly inside ISYNTAX_TOPDIR and BLK_TOPDIR are opened. A .blk whose mapped name
  contains '/' (a subfolder) is reported as "not read" and never opened.
* MAP.tsv columns: isyntax_name, role(LABEL|MACRO|THUMB), blk_rel_path, db_rows, db_cols, db_bytes
  (exported from DpsFiles + DpsMaster.master.SlideImage by slide_guid).
* The XML header is read up to the first 0x04 byte (same rule as libisyntax and raw_macro.py),
  with retries for transient Box (9p) I/O errors.
* Per embedded image it records: type, byte length, magic, container format, size, mode,
  progressive / ICC / JFIF flags, JPEG subsampling when Pillow reports it.
* Per blk it records: expected size = rows x cols x 3 (checked against the real byte count), and,
  when the dimensions equal the embedded image, exact pixel statistics (embedded JPEG decoded to RGB
  vs raw blk as row-major RGB). When the dimensions differ, the embedded image is resized to the blk
  size only to give an indicative number, flagged as 'resampled'.

Outputs OUT_PREFIX.tsv (one row per file and role) and OUT_PREFIX_facts.sql (T-SQL that inserts
scan.FileFact rows, evidence 'measured', for scan_id 1). Nothing is written under the input folders.
"""
import argparse
import base64
import io
import os
import random
import re
import sys
import time

import numpy as np
from PIL import Image

TYPE = re.compile(rb'<Attribute Name="PIM_DP_IMAGE_TYPE"[^>]*>([A-Z]+)<')
DATA = re.compile(rb'<Attribute Name="PIM_DP_IMAGE_DATA"[^>]*>([^<]*)<')
OBJ = re.compile(rb'<DataObject ObjectType="DPScannedImage"[^>]*>')


def retry(fn, what):
    for a in range(4):
        try:
            return fn()
        except OSError as ex:
            print(f"  {what}: {ex} (attempt {a + 1})", flush=True)
            time.sleep(5 * (a + 1))
    return None


def read_header(path, chunk=1 << 20, limit=256 << 20):
    def go():
        buf = bytearray()
        with open(path, "rb") as f:
            while len(buf) < limit:
                c = f.read(chunk)
                if not c:
                    break
                start = max(0, len(buf) - 1)
                buf += c
                i = buf.find(b"\x04", start)
                if i >= 0:
                    return bytes(buf[:i])
        raise ValueError("no EOT byte found in header")
    return retry(go, os.path.basename(path))


def embedded_images(xml):
    """Yield (type, decoded_bytes_or_None, b64_chars) for each DPScannedImage block that has a type."""
    out = []
    for m in TYPE.finditer(xml):
        t = m.group(1).decode()
        d = DATA.search(xml, m.start())
        # make sure the DATA attribute belongs to this block (before the next image type)
        nxt = TYPE.search(xml, m.end())
        if d and (not nxt or d.start() < nxt.start()):
            raw = base64.b64decode(d.group(1))
            out.append((t, raw, len(d.group(1))))
        else:
            out.append((t, None, 0))
    return out


def describe(raw):
    magic = raw[:4].hex()
    info = {"bytes": len(raw), "magic": magic}
    try:
        im = Image.open(io.BytesIO(raw))
        info.update(format=im.format, size=f"{im.size[0]}x{im.size[1]}", mode=im.mode,
                    progressive=int(bool(im.info.get("progressive") or im.info.get("progression"))),
                    icc=len(im.info.get("icc_profile", b"") or b""),
                    jfif=int("jfif" in im.info))
        if im.format == "JPEG":
            try:
                from PIL import JpegImagePlugin
                info["subsampling"] = JpegImagePlugin.get_sampling(im)
            except Exception:
                info["subsampling"] = ""
        info["_im"] = im
    except Exception as ex:
        info.update(format="UNREADABLE", error=str(ex)[:80])
    return info


def compare(emb_im, blk_path, rows, cols):
    """Return (status, detail) comparing embedded PIL image to raw RGB blk."""
    if "/" in blk_path:
        return "blk_not_read_subfolder", ""
    full = os.path.join(blk_dir, blk_path)
    st = retry(lambda: os.stat(full), blk_path)
    if st is None:
        return "blk_missing_or_unreadable", ""
    exp = rows * cols * 3
    if st.st_size != exp:
        return "blk_size_mismatch", f"bytes={st.st_size} expected={exp}"
    raw = retry(lambda: np.fromfile(full, dtype=np.uint8), blk_path)
    if raw is None:
        return "blk_unreadable", ""
    blk = raw.reshape(rows, cols, 3)
    if emb_im is None:
        return "no_embedded_image", f"blk={cols}x{rows}"
    emb = emb_im.convert("RGB")
    if emb.size == (cols, rows):
        a = np.asarray(emb, dtype=np.int16)
        d = np.abs(a - blk.astype(np.int16))
        return "same_size", (f"exact={float((d.max(axis=2) == 0).mean()):.4f} mean_abs={d.mean():.3f} "
                             f"max={int(d.max())}")
    r = emb.resize((cols, rows), Image.LANCZOS)
    a = np.asarray(r, dtype=np.int16)
    d = np.abs(a - blk.astype(np.int16))
    return "different_size", (f"emb={emb.size[0]}x{emb.size[1]} blk={cols}x{rows} "
                              f"aspect_emb={emb.size[0]/emb.size[1]:.4f} aspect_blk={cols/rows:.4f} "
                              f"resampled_mean_abs={d.mean():.2f}")


def q(s):
    return "N'" + str(s).replace("'", "''") + "'"


def main():
    global blk_dir
    ap = argparse.ArgumentParser()
    ap.add_argument("isyntax_dir")
    ap.add_argument("blk_dir")
    ap.add_argument("map_tsv")
    ap.add_argument("out_prefix")
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--seed", type=int, default=20261211)
    ap.add_argument("--files", nargs="*")
    a = ap.parse_args()
    blk_dir = a.blk_dir

    mp = {}
    for line in open(a.map_tsv, encoding="utf-8"):
        p = line.rstrip("\n").split("\t")
        if len(p) >= 6 and p[1] in ("LABEL", "MACRO", "THUMB"):
            mp.setdefault(p[0], {})[p[1]] = (p[2], int(p[3] or 0), int(p[4] or 0), int(p[5] or 0))
    names = sorted(mp)
    pick = a.files or random.Random(a.seed).sample(names, a.n)
    print("files:", pick, flush=True)

    rows_out, facts = [], []
    for fn in pick:
        path = os.path.join(a.isyntax_dir, fn)
        xml = read_header(path)
        if xml is None:
            rows_out.append((fn, "-", "HEADER_UNREADABLE") + ("",) * 10)
            continue
        imgs = embedded_images(xml)
        types_seen = ",".join(t for t, _, _ in imgs)
        by_type = {t: (raw, nb) for t, raw, nb in imgs if raw is not None}
        print(f"{fn}: header {len(xml)} bytes; image types in header: {types_seen}", flush=True)
        for role, etype in (("LABEL", "LABELIMAGE"), ("MACRO", "MACROIMAGE"), ("THUMB", None)):
            blkp, drows, dcols, dbytes = mp[fn][role]
            emb = by_type.get(etype) if etype else None
            info = describe(emb[0]) if emb else {}
            emb_im = info.pop("_im", None)
            status, detail = compare(emb_im, blkp, drows, dcols)
            fmt = (f"{info.get('format','none')} {info.get('size','')} {info.get('mode','')} "
                   f"bytes={info.get('bytes','')} b64chars={emb[1] if emb else ''} progressive={info.get('progressive','')} "
                   f"icc={info.get('icc','')} jfif={info.get('jfif','')} sub={info.get('subsampling','')} magic={info.get('magic','')}"
                   ) if emb else ("not embedded in header" if role == "THUMB" else "embedded image missing")
            rows_out.append((fn, role, blkp, f"{dcols}x{drows}", dbytes, fmt.strip(), status, detail))
            facts.append((fn, f"embedded_{role.lower()}_format", fmt.strip()))
            facts.append((fn, f"blk_{role.lower()}_vs_embedded", f"{status} {detail}".strip()))
        facts.append((fn, "header_image_types", types_seen))
        facts.append((fn, "xml_header_bytes", len(xml)))

    with open(a.out_prefix + ".tsv", "w", encoding="utf-8") as fh:
        fh.write("isyntax\trole\tblk\tblk_db_dims\tblk_bytes\tembedded_format\tcompare_status\tcompare_detail\n")
        for r in rows_out:
            fh.write("\t".join(str(x) for x in r) + "\n")
    with open(a.out_prefix + "_facts.sql", "w", encoding="utf-8", newline="\n") as fh:
        fh.write("SET NOCOUNT ON; SET QUOTED_IDENTIFIER ON;\nUSE DpsFiles;\n")
        for fn, name, val in facts:
            fh.write("INSERT scan.FileFact (scan_id, rel_path, fact_name, fact_value, evidence, source) VALUES "
                     f"(1, {q(fn)}, '{name}', {q(val)}, 'measured', N'tools/dps_files/ancillary_images.py');\n")
        fh.write("EXEC scan.usp_ResolveSlideGuids 1;\n")
    print("wrote", a.out_prefix + ".tsv", "and", a.out_prefix + "_facts.sql", flush=True)


if __name__ == "__main__":
    main()
