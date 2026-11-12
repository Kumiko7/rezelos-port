# @category Il2Cpp
# -postScript xref.py <outfile> <hexaddr[,hexaddr...]> : list functions that reference each address
import io
args = getScriptArgs()
out = io.open(args[0], 'w', encoding='utf-8')
af = currentProgram.getAddressFactory().getDefaultAddressSpace()
rm = currentProgram.getReferenceManager()
fm = currentProgram.getFunctionManager()
for a in args[1].split(','):
    ad = af.getAddress(int(a, 16))
    f0 = fm.getFunctionAt(ad)
    out.write(u'## %s %s\n' % (a, f0.getName() if f0 else ''))
    seen = set()
    for r in rm.getReferencesTo(ad):
        fr = r.getFromAddress()
        f = fm.getFunctionContaining(fr)
        key = (f.getName() if f else None, str(fr))
        out.write(u'  %s from %s in %s\n' % (r.getReferenceType(), fr, f.getName() if f else '?'))
out.close()
