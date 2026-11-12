# @category Il2Cpp
# -postScript trace.py <outfile> <hexRVA[,hexRVA...]> : disassembly skeleton of each function:
# calls (bl / b to a function entry), string-literal / metadata slots (adrp+ldr|add resolved), float and small int immediates,
# and field accesses [xN,#off] on the first argument register (x0) for 'this'-style reads.
import io, re
args = getScriptArgs()
out = io.open(args[0], 'w', encoding='utf-8')
prog = currentProgram
af = prog.getAddressFactory().getDefaultAddressSpace()
fm = prog.getFunctionManager(); lst = prog.getListing(); st = prog.getSymbolTable()
rx_imm = re.compile(r'#(-?[0-9.e+-]+|0x[0-9a-fA-F]+)')
def A(a): return af.getAddress(a)
def label(ad):
    s = st.getPrimarySymbol(ad)
    return s.getName() if s else None
for a in args[1].split(','):
    lo = int(a, 16)
    f = fm.getFunctionAt(A(lo))
    out.write(u'=== %s %s\n' % (a, f.getName() if f else '?'))
    if f is None: continue
    _it = fm.getFunctions(f.getEntryPoint().add(1), True)
    nf = _it.next() if _it.hasNext() else None
    from ghidra.program.model.address import AddressSet
    hi = nf.getEntryPoint().subtract(1) if nf is not None else f.getBody().getMaxAddress()
    if hi.compareTo(f.getEntryPoint()) < 0: hi = f.getBody().getMaxAddress()
    body = AddressSet(f.getEntryPoint(), hi)
    regs = {}
    from ghidra.app.util import PseudoDisassembler
    pd = PseudoDisassembler(prog)
    def _gen():
        a = f.getEntryPoint()
        while a.compareTo(hi) <= 0:
            try:
                pi = pd.disassemble(a)
            except:
                pi = None
            if pi is not None:
                yield pi
            a = a.add(4)
    for i in _gen():
        mn = i.getMnemonicString().lower()
        ad = i.getMinAddress()
        txt = str(i)
        off = ad.getOffset()
        if mn == 'adrp':
            m = re.match(r'adrp\s+(\w+),\s*0x([0-9a-f]+)', txt)
            if m: regs[m.group(1)] = int(m.group(2), 16)
            continue
        if mn in ('ldr', 'add', 'ldrb', 'ldrsw', 'str'):
            m = re.match(r'\w+\s+\w+,\s*\[(\w+),\s*#0x([0-9a-f]+)\]', txt) or re.match(r'add\s+\w+,\s*(\w+),\s*#0x([0-9a-f]+)', txt)
            if m and m.group(1) in regs:
                t = regs[m.group(1)] + int(m.group(2), 16)
                l = label(A(t))
                if not l:
                    try:
                        v = prog.getMemory().getLong(A(t)) & 0xffffffffffff
                        l = label(A(v))
                    except: l = None
                if l:
                    out.write(u'  %x %s %s\n' % (off, mn, l))
                continue
        if mn in ('bl', 'b'):
            tgt = i.getFlows()
            for t in tgt:
                ff = fm.getFunctionAt(t)
                if ff is not None and ff.getEntryPoint() != f.getEntryPoint():
                    out.write(u'  %x %s %s\n' % (off, mn, ff.getName()))
                elif mn == 'bl':
                    out.write(u'  %x bl %s\n' % (off, t))
            continue
        if mn == 'blr':
            out.write(u'  %x blr (virtual/delegate)\n' % off); continue
        if mn == 'fmov' and '#' in txt:
            out.write(u'  %x %s\n' % (off, txt)); continue
        if mn in ('mov', 'movz') and '#' in txt:
            m = re.search(r'#(0x[0-9a-fA-F]+|-?\d+)', txt)
            if m and mn == 'movz' or (m and re.match(r'mov\s+[wx]\d+,\s*#', txt)):
                out.write(u'  %x %s\n' % (off, txt))
        if mn == 'movk':
            out.write(u'  %x %s\n' % (off, txt))
out.close()
