#!/usr/bin/env python3
"""Owner's visual labels (2026-12-07) for the macro-image survey, turned into a table.
Labels come from the owner's review of the contact sheets in colour_survey/ (sheet = 40 files of a category,
in sorted file order). Unlisted files in a reviewed sheet get that sheet's default label.
Writes ground_truth.csv (file,label,source). Labels: HE, DAB, WG (Wright-Giemsa smear). Files with no label are not listed."""
import csv, sys
survey, out = sys.argv[1], sys.argv[2]
cat = {}
for r in csv.DictReader(open(survey)): cat.setdefault(r['category'], []).append(r['file'])
for c in cat: cat[c].sort()
def sheet(c, n): return cat[c][(n - 1) * 40:n * 40]
gt = {}
def setl(files, default, exc=(), exc_label=None, src=''):
    for f in files:
        gt[f] = (default, src)
    for p, l in exc:
        m = [f for f in files if f.startswith(p)]
        assert len(m) == 1, (src, p, m)
        gt[m[0]] = (l, src + ' exception')
D = lambda *p: [(x, 'DAB') for x in p]
W = lambda *p: [(x, 'WG') for x in p]
setl(sheet('H&E_like', 1), 'HE', D('5b96'), src='H&E_like-1')
setl(sheet('H&E_like', 2), 'HE', D('75e4', '81ea', '9fd0', 'aea0', 'b426'), src='H&E_like-2')
setl(sheet('H&E_like', 3), 'HE', D('cc89', 'fdeb'), src='H&E_like-3')
setl(sheet('magenta_purple', 1), 'HE', W('2fa1', '80b7', '8f15', 'b7a9'), src='magenta_purple-1')
setl(sheet('magenta_purple', 2), 'HE', src='magenta_purple-2')
setl(cat['brown_yellow'], 'DAB', W('eeb5'), src='brown_yellow')
setl(cat['blue'], 'DAB', src='blue')
setl(cat['faint_or_none'], 'DAB', src='faint_or_none')
setl(sheet('pink', 1), 'HE', D('0dd3','1e4f','21b1','23f9','26a6','2ac9','3054','3361','44dd','4d28','4e5a','4f0d','5c45','6567','65d8','7062','7689','768f'), src='pink-1')
p2 = sheet('pink', 2)
setl(p2, 'HE', D('7c7f','7f17','7f4b','8044','8053','840b','94c8','9881','a2f2','a4f7','acf6','af37','af68','b381','b3bf','b445','b526','bd2b','bf0d','c22a'), src='pink-2')
gt.pop([f for f in p2 if f.startswith('b103')][0])          # owner: too tiny to classify
setl(sheet('pink', 3), 'HE', D('c22c','c4d1','c91a','d56c','d66c','df3f','e093','e94b','efdb','fa8c','fbd2'), src='pink-3')
for p in ('52819961', '8520bf5f', 'dbe6b1c5'):
    m = [f for f in cat['mixed_review'] if f.startswith(p)]; assert len(m) == 1; gt[m[0]] = ('WG', 'mixed_review confirmed')
with open(out, 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow(['file', 'label', 'source'])
    for f in sorted(gt): w.writerow([f, gt[f][0], gt[f][1]])
from collections import Counter
print(Counter(v[0] for v in gt.values()), len(gt), 'labelled of', sum(len(v) for v in cat.values()))
