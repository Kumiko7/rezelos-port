# @category Il2Cpp
# -postScript fill2.py <hexRVA,...> : disassemble undefined bytes inside [entry, next function entry) for the given functions
import time
from ghidra.program.model.address import AddressSet
from ghidra.app.cmd.disassemble import DisassembleCommand
prog = currentProgram; lst = prog.getListing(); fm = prog.getFunctionManager(); t0 = time.time()
af = prog.getAddressFactory().getDefaultAddressSpace()
args = getScriptArgs()
s = AddressSet(); n = 0
for a in args[0].split(','):
    ad = af.getAddress(int(a, 16))
    f = fm.getFunctionAt(ad)
    if f is None: continue
    it = fm.getFunctions(ad.add(1), True)
    nf = it.next() if it.hasNext() else None
    hi = nf.getEntryPoint().subtract(1) if nf is not None else ad.add(0x2000)
    if hi.getOffset() - ad.getOffset() > 0x10000: hi = ad.add(0x10000)
    for r in lst.getUndefinedRanges(AddressSet(ad, hi), False, monitor):
        s.add(r); n += 1
print('ranges', n, s.getNumAddresses())
DisassembleCommand(s, None, False).applyTo(prog, monitor)
print('done', time.time() - t0)
