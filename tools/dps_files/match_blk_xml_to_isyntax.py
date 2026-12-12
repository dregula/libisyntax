#!/usr/bin/env python3
"""Match the XML-type .blk files in DpsBlk (top level) to .isyntax files in DpsBulk (top level)
by scanner acquisition metadata. Read-only; run with -I.

    .venv/bin/python3 -I tools/dps_files/match_blk_xml_to_isyntax.py BLKDIR BULKDIR OUT_TSV

Reads only the first 1 MB of each .isyntax (the XML header starts there) and each .blk that
begins with '<?xml'. Extracts: acquisition datetime, device serial, scanner rack, slot, and the
scanner's temp filename (X:\\...\\<timestamp>.isyntax). Operator / patient fields are never read out.
"""
import os
import re
import sys
import time
from collections import defaultdict

KEYS = {
    "acq": "DICOM_ACQUISITION_DATETIME",
    "serial": "DICOM_DEVICE_SERIAL_NUMBER",
    "rack": "PIIM_DP_SCANNER_RACK_NUMBER",
    "slot": "PIIM_DP_SCANNER_SLOT_NUMBER",
}
TEMP_RE = re.compile(rb'X:\\[^"<>\s]*?([0-9T-]+(?:-[0-9]+)?\.isyntax)')


def fields(buf: bytes):
    out = {}
    for k, name in KEYS.items():
        m = re.search(rb'Name="' + name.encode() + rb'"[^>]*>\s*"?([^<"]*)', buf)
        out[k] = m.group(1).decode("latin-1").strip() if m else ""
    m = TEMP_RE.search(buf)
    out["tempname"] = m.group(1).decode("latin-1") if m else ""
    return out


def key(f):
    return (f["acq"], f["serial"], f["rack"], f["slot"])


def main(blkdir, bulkdir, out_tsv):
    xmls = {}
    blk_failed = []
    for e in sorted(os.scandir(blkdir), key=lambda e: e.name):
        if e.is_file() and e.name.lower().endswith(".blk"):
            def probe(path=e.path):
                with open(path, "rb") as fh:
                    if fh.read(5) != b"<?xml":  # raw image .blk: do not read further
                        return b""
                    fh.seek(0)
                    return fh.read(1 << 20)
            head = None
            for attempt in range(6):            # Box (9p) can return transient EIO
                try:
                    head = probe()
                    break
                except OSError as ex:
                    print(f"  {e.name}: {ex} (attempt {attempt + 1})", flush=True)
                    time.sleep(5 * (attempt + 1))
            if head is None:
                blk_failed.append(e.name)
            elif head:
                xmls[e.name] = fields(head)
    print(f"scanned blk dir: {len(xmls)} xml files; unreadable: {len(blk_failed)} {blk_failed[:3]}", flush=True)
    isx = {}
    io_failed = []
    for e in sorted(os.scandir(bulkdir), key=lambda e: e.name):
        if e.is_file() and e.name.lower().endswith(".isyntax"):
            head = None
            for attempt in range(4):             # Box (9p) can return transient EIO
                try:
                    with open(e.path, "rb") as fh:
                        head = fh.read(1 << 20)
                    break
                except OSError as ex:
                    print(f"  {e.name}: {ex} (attempt {attempt + 1})", flush=True)
                    time.sleep(5 * (attempt + 1))
            if head is None:
                io_failed.append(e.name)
                continue
            isx[e.name] = fields(head)
            if len(isx) % 50 == 0:
                print(f"  isyntax headers read: {len(isx)}", flush=True)
    print(f"isyntax unreadable after retries: {len(io_failed)} {io_failed[:5]}", flush=True)

    print(f"xml-type .blk: {len(xmls)}   top-level .isyntax: {len(isx)}")
    for label, d in (("xml", xmls), ("isyntax", isx)):
        miss = sum(1 for f in d.values() if not all(f[k] for k in KEYS))
        tn = sum(1 for f in d.values() if f["tempname"])
        print(f"{label}: files missing any key field: {miss}; with scanner temp filename: {tn}")

    by_key = defaultdict(list)
    for n, f in isx.items():
        by_key[key(f)].append(n)
    by_temp = defaultdict(list)
    for n, f in isx.items():
        if f["tempname"]:
            by_temp[f["tempname"]].append(n)

    stats = defaultdict(int)
    rows = []
    for n, f in xmls.items():
        m_key = by_key.get(key(f), [])
        m_tmp = by_temp.get(f["tempname"], []) if f["tempname"] else []
        stats["key_0" if not m_key else "key_1" if len(m_key) == 1 else "key_many"] += 1
        stats["temp_0" if not m_tmp else "temp_1" if len(m_tmp) == 1 else "temp_many"] += 1
        if m_key and m_tmp:
            stats["both_agree" if set(m_key) & set(m_tmp) else "both_disagree"] += 1
        rows.append((n, f["acq"], f["serial"], f["rack"], f["slot"], f["tempname"],
                     ";".join(m_key), ";".join(m_tmp)))
    matched_isx = {r[6] for r in rows if r[6] and ";" not in r[6]}
    stats["isyntax_files_matched_by_exactly_one_xml_key"] = len(matched_isx)
    stats["xml_per_isyntax_max"] = max(
        (sum(1 for r in rows if n in r[6].split(";")) for n in isx), default=0)

    with open(out_tsv, "w", encoding="utf-8") as fh:
        fh.write("xml_blk\tacq\tserial\track\tslot\ttempname\tisyntax_by_key\tisyntax_by_tempname\n")
        for r in rows:
            fh.write("\t".join(r) + "\n")
    for k in sorted(stats):
        print(f"{k}: {stats[k]}")
    print("wrote", out_tsv)


if __name__ == "__main__":
    main(*sys.argv[1:4])
