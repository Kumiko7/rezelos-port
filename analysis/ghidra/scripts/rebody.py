# @category Il2Cpp
# Set each function's body to the code reachable from its entry WITHOUT leaving [entry, next function entry).
# A jump out of that range is a tail call (or IL2CPP outlined helper) and stays a jump target, not body.
import time
from ghidra.program.model.address import AddressSet
prog = currentProgram
fm = prog.getFunctionManager(); lst = prog.getListing()
t0 = time.time()
funcs = sorted([f for f in fm.getFunctions(True)], key=lambda f: f.getEntryPoint().getOffset())
for f in funcs:
    e = f.getEntryPoint()
    try: f.setBody(AddressSet(e, e.add(3)))
    except: pass
print('shrunk', time.time() - t0)
bad = 0
for i, f in enumerate(funcs):
    e = f.getEntryPoint()
    lo = e.getOffset()
    hi = funcs[i + 1].getEntryPoint().getOffset() - 1 if i + 1 < len(funcs) else lo + 0x8000
    hi = min(hi, lo + 0x20000)
    seen = set(); stack = [lo]; body = AddressSet()
    ok = True
    while stack:
        a = stack.pop()
        if a in seen or a < lo or a > hi: continue
        ad = e.getNewAddress(a)
        ins = lst.getInstructionAt(ad)
        if ins is None: continue
        seen.add(a)
        body.add(ins.getMinAddress(), ins.getMaxAddress())
        ft = ins.getFlowType()
        if not ft.isTerminal() and not (ft.isJump() and not ft.isConditional()):
            stack.append(a + ins.getLength())
        if ft.isJump():
            for r in ins.getReferencesFrom():
                if r.getReferenceType().isFlow():
                    stack.append(r.getToAddress().getOffset())
        # computed jumps (jump tables) already carry references
    try:
        f.setBody(body)
    except:
        bad += 1
    if i % 20000 == 0: print('body', i, time.time() - t0)
print('done', len(funcs), 'bad', bad, time.time() - t0)
