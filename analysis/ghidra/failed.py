# usage: failed.py -> lists "class RVA reason" for every function whose decompile failed (analysis/decomp/*.c)
import glob, re, os
d = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'analysis', 'decomp')
for f in sorted(glob.glob(os.path.join(d, '*.c'))):
    t = open(f, encoding='utf-8').read()
    for m in re.finditer(r'// ==== RVA (0x[0-9a-f]+)\s+(\S+)\n// decompile failed: [^:]*: ?([^\n]*)', t):
        print(os.path.basename(f), m.group(1), m.group(2).split('$$')[-1], m.group(3)[:40])
