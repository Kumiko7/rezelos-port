# @category Il2Cpp
# Decompile every method of the given classes: -postScript decomp.py <script.json> <outdir> <prefix[,prefix...]>
import json, io, re, os, time
from ghidra.app.decompiler import DecompInterface, DecompileOptions
from ghidra.util.task import ConsoleTaskMonitor

args = getScriptArgs()
d = json.load(io.open(args[0], 'r', encoding='utf-8'))
outdir = args[1]
TMO = int(args[4]) if len(args) > 4 else 60
prefixes = [p for p in args[2].split(',') if p]
only = set(int(x, 16) for x in args[3].split(',')) if len(args) > 3 and args[3] else None
prog = currentProgram
af = prog.getAddressFactory().getDefaultAddressSpace()
fm = prog.getFunctionManager()
pats = [re.compile(r'(^|\.)' + re.escape(p) + r'($|\.)') for p in prefixes]

def classfile(c):
    parts = c.split('.')
    # fold compiler closure classes into the parent class
    while len(parts) > 1 and parts[-1].startswith('<>c'):
        parts.pop()
    return '.'.join(parts)

groups = {}
for m in d['ScriptMethod']:
    n = m['Name']
    if '$$' not in n:
        continue
    c, meth = n.split('$$', 1)
    if any(p.search(c) for p in pats):
        groups.setdefault(classfile(c), []).append((m['Address'], n))

ifc = DecompInterface()
opts = DecompileOptions()
try:
    opts.setMaxPayloadMBytes(512)
except Exception as e:
    print('payload opt', e)
ifc.setOptions(opts)
ifc.openProgram(prog)
if not os.path.isdir(outdir):
    os.makedirs(outdir)
bad = re.compile(r'[<>:"/\|?*]')
tot = 0
t0 = time.time()
for cls, ms in sorted(groups.items()):
    seen = set()
    out = io.open(os.path.join(outdir, bad.sub('_', cls) + ('.part_%x.c' % min(only) if only is not None else '.c')), 'w', encoding='utf-8')
    for a, n in sorted(ms):
        if only is not None and a not in only:
            continue
        if (a, n) in seen:
            continue
        seen.add((a, n))
        out.write(u'\n// ==== RVA 0x%x  %s\n' % (a, n))
        f = fm.getFunctionAt(af.getAddress(a))
        if f is None:
            out.write(u'// (no function)\n')
            continue
        try:
            r = ifc.decompileFunction(f, TMO, monitor)
            if r.decompileCompleted():
                out.write(unicode(r.getDecompiledFunction().getC()))
            else:
                out.write(u'// decompile failed: %s\n' % r.getErrorMessage())
        except Exception as e:
            out.write(u'// exception %s\n' % e)
        tot += 1
        out.flush()
    out.close()
print('decompiled %d functions in %d classes, %.1fs' % (tot, len(groups), time.time() - t0))
