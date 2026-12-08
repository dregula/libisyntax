#!/usr/bin/env python3
"""Copy a selection (JSON list of [uuid, stain_label, size]) from DpsBulk (read-only) to a local folder,
verify sizes, and write MANIFEST.csv. Resumable (skips files already present with the right size).
Usage: copy_selection.py SELECTION.json SRC_DIR DEST_DIR"""
import csv, json, os, shutil, sys, time
sel = json.load(open(sys.argv[1])); src, dst = sys.argv[2], sys.argv[3]
mp = os.path.join(dst, 'MANIFEST.csv')
rows = {}
if os.path.exists(mp):
    rows = {r['file']: r for r in csv.DictReader(open(mp))}
rows.setdefault('1.isyntax', {'file': '1.isyntax', 'stain': 'PAS (deidentified, v1 data model)', 'size_bytes': str(os.path.getsize(os.path.join(dst, '1.isyntax'))), 'copied_ok': '1'})
for i, (u, lab, size) in enumerate(sel, 1):
    name = u + '.isyntax'; d = os.path.join(dst, name); t = time.time()
    if not (os.path.exists(d) and os.path.getsize(d) == size):
        shutil.copyfile(os.path.join(src, name), d + '.part'); os.replace(d + '.part', d)
    ok = os.path.getsize(d) == size
    rows[name] = {'file': name, 'stain': lab, 'size_bytes': str(size), 'copied_ok': str(int(ok))}
    with open(mp, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['file', 'stain', 'size_bytes', 'copied_ok']); w.writeheader(); w.writerows(rows.values())
    print('[%d/%d] %s %s %.2f GB %.0fs ok=%d' % (i, len(sel), u[:8], lab[:6], size / 1e9, time.time() - t, ok), flush=True)
print('COPY DONE', flush=True)
