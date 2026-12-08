#!/usr/bin/env python3
"""Extract the MACROIMAGE JPEG from an .isyntax file by reading only the XML (FIC) header.

Read-only on the input. Reads 1 MB chunks until the EOT byte (0x04) that ends the XML, finds the
DPScannedImage whose PIM_DP_IMAGE_TYPE is MACROIMAGE, base64-decodes its PIM_DP_IMAGE_DATA
(group 0x301D element 0x1005). Same idea as libisyntax (isyntax_open scans for 0x04), but with no
XML parse, no seektable and no codeblock bookkeeping.
Usage: raw_macro.py IN.isyntax OUT.jpg [label|macro]
"""
import base64, re, sys

TYPE = re.compile(rb'<Attribute Name="PIM_DP_IMAGE_TYPE"[^>]*>([A-Z]+)<')
DATA = re.compile(rb'<Attribute Name="PIM_DP_IMAGE_DATA"[^>]*>([^<]*)<')

def read_header(path, chunk=1 << 20, limit=256 << 20):
    buf = bytearray()
    with open(path, 'rb') as f:
        while len(buf) < limit:
            c = f.read(chunk)
            if not c:
                break
            start = max(0, len(buf) - 1)
            buf += c
            i = buf.find(b'\x04', start)
            if i >= 0:
                return bytes(buf[:i])
    raise ValueError('no EOT byte found in header')

def extract(path, kind='MACROIMAGE'):
    x = read_header(path)
    types = [(m.start(), m.group(1)) for m in TYPE.finditer(x)]
    for pos, t in types:
        if t.decode() == kind:
            m = DATA.search(x, pos)
            if m:
                return base64.b64decode(m.group(1))
    raise ValueError(kind + ' not found')

if __name__ == '__main__':
    kind = {'label': 'LABELIMAGE', 'macro': 'MACROIMAGE'}[sys.argv[3] if len(sys.argv) > 3 else 'macro']
    open(sys.argv[2], 'wb').write(extract(sys.argv[1], kind))
