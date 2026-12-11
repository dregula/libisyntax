# Cost of TILED_FULL (constant-colour frames written for omitted glass and non-scanned tiles) relative to a hypothetical TILED_SPARSE file that leaves them out.
# Reads the SUMMARY lines of transcoder logs. Usage: python3 -I full_vs_sparse_cost.py LOG [LOG ...]
# Assumptions (not measured here): constant codestream C = 170 bytes (166 measured for white, see Strip_Window_Cpp_Implementation_Claude.md);
# DICOM per-frame overhead OV = 24 bytes (8-byte fragment item header + 16 bytes Extended Offset Table). Sparse per-frame metadata for present frames is NOT subtracted.
import re, sys, os
C, OV = 170, 24
tot = [0.0, 0.0, 0.0]
print(f'{"log":42s} {"frames":>8s} {"const":>8s} {"%":>5s} {"coded MB":>9s} {"+% codestream":>13s} {"+% with DICOM":>13s}')
for p in sys.argv[1:]:
    t = open(p, errors='ignore').read()
    m = re.search(r'frames (\d+) \(interior \d+, edge \d+\).*?omitted (\d+) \(prefilter passed \d+\), encoded \d+, coded bytes ([\d.]+) MB', t)
    w = re.search(r'written white: (\d+)', t)
    if not (m and w): print('skip', p); continue
    fr, om, mb = int(m.group(1)), int(m.group(2)), float(m.group(3)); const = om + int(w.group(1))
    a, b = const * C / 1e6, const * (C + OV) / 1e6
    print(f'{os.path.basename(os.path.dirname(p))[:20] + "/" + os.path.basename(p):42s} {fr:8d} {const:8d} {100*const/fr:5.1f} {mb:9.1f} {100*a/mb:13.2f} {100*b/mb:13.2f}')
    tot[0] += mb; tot[1] += a; tot[2] += b
print(f'TOTAL coded {tot[0]:.0f} MB; constant frames {tot[1]:.1f} MB = {100*tot[1]/tot[0]:.2f} % ; with DICOM overhead {tot[2]:.1f} MB = {100*tot[2]/tot[0]:.2f} %')
