# @category Il2Cpp
# Find code reached by jumps from outside a method's own address range (IL2CPP / compiler outlined helpers),
# make each such target a function so method bodies stop swallowing them; then recompute all bodies.
import time
from ghidra.program.model.address import AddressSet
from ghidra.program.model.symbol import SourceType
from ghidra.app.cmd.function import CreateFunctionCmd
from ghidra.app.cmd.disassemble import DisassembleCommand
prog = currentProgram
fm = prog.getFunctionManager(); lst = prog.getListing(); rm = prog.getReferenceManager()
t0 = time.time()
for rnd in range(2):
    funcs = sorted([f for f in fm.getFunctions(True)], key=lambda f: f.getEntryPoint().getOffset())
    ents = set(f.getEntryPoint().getOffset() for f in funcs)
    targets = {}
    for i, f in enumerate(funcs):
        lo = f.getEntryPoint()
        hi = funcs[i + 1].getEntryPoint().getOffset() - 1 if i + 1 < len(funcs) else lo.getOffset() + 0x10000
        lo_o = lo.getOffset()
        it = lst.getInstructions(AddressSet(lo, lo.getNewAddress(hi)), True)
        for ins in it:
            ft = ins.getFlowType()
            if not ft.isJump():
                continue
            for r in ins.getReferencesFrom():
                if not r.getReferenceType().isFlow():
                    continue
                t = r.getToAddress().getOffset()
                if (t < lo_o or t > hi) and t not in ents:
                    targets[t] = targets.get(t, 0) + 1
    print('round', rnd, 'targets', len(targets), time.time() - t0)
    if not targets:
        break
    af = prog.getAddressFactory().getDefaultAddressSpace()
    n = 0
    for t in sorted(targets):
        ad = af.getAddress(t)
        if fm.getFunctionAt(ad) is None:
            try:
                f = fm.createFunction('OL_%x' % t, ad, AddressSet(ad, ad.add(3)), SourceType.USER_DEFINED)
                n += 1
            except:
                pass
    print('created', n)
    for f in [f for f in fm.getFunctions(True)]:
        e = f.getEntryPoint()
        try:
            f.setBody(AddressSet(e, e.add(3)))
        except:
            pass
    bad = 0
    for f in [f for f in fm.getFunctions(True)]:
        try:
            if not CreateFunctionCmd.fixupFunctionBody(prog, f, monitor): bad += 1
        except:
            bad += 1
    print('refixed bad', bad, time.time() - t0)
print('done', time.time() - t0)
