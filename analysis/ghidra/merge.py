# usage: merge.py -> merge analysis/decomp/*.c (incl. *.part_*.c) into one <class>.c per class, one entry per RVA (successful decompile preferred), delete the part files
import glob, re, os, collections
d = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'analysis', 'decomp')
ent = collections.defaultdict(dict)   # class file -> rva -> (ok, text)
files = glob.glob(os.path.join(d, '*.c'))
for f in files:
    base = os.path.basename(f)
    cls = re.sub(r'\.part_[0-9a-f]+\.c$', '', base)
    cls = re.sub(r'\.c$', '', cls)
    t = open(f, encoding='utf-8').read()
    for p in re.split(r'\n(?=// ==== RVA)', t):
        m = re.match(r'// ==== RVA (0x[0-9a-f]+)\s+(\S+)', p.strip('\n'))
        if not m: continue
        ok = 'decompile failed' not in p[:300] and '(no function)' not in p[:200]
        cur = ent[cls].get(m.group(1))
        if cur is None or (ok and not cur[0]) or (ok == cur[0] and len(p) > len(cur[1])):
            ent[cls][m.group(1)] = (ok, p.strip('\n'))
for f in files: os.remove(f)
nf = 0
for cls, es in ent.items():
    with open(os.path.join(d, cls + '.c'), 'w', encoding='utf-8') as o:
        for rva in sorted(es, key=lambda x: int(x, 16)):
            o.write('\n' + es[rva][1] + '\n'); nf += 1
print(len(ent), 'class files', nf, 'functions', sum(1 for c in ent.values() for v in c.values() if not v[0]), 'failed')
