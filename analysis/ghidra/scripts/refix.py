# @category Il2Cpp
# Recompute every function body so that a tail jump into another function's entry stops there
# (the first labelling pass created functions in address order, so bodies swallowed later functions).
import time
from ghidra.program.model.address import AddressSet
from ghidra.app.cmd.function import CreateFunctionCmd
prog = currentProgram
fm = prog.getFunctionManager()
t0 = time.time()
funcs = [f for f in fm.getFunctions(True)]
print('functions', len(funcs))
for f in funcs:
    e = f.getEntryPoint()
    try:
        f.setBody(AddressSet(e, e.add(3)))
    except:
        print('setBody fail', e, ex)
print('shrunk', time.time() - t0)
n = 0
bad = 0
for f in funcs:
    try:
        ok = CreateFunctionCmd.fixupFunctionBody(prog, f, monitor)
        if not ok: bad += 1
    except:
        bad += 1
    n += 1
    if n % 20000 == 0:
        print('fixed', n, time.time() - t0)
print('done', n, 'bad', bad, time.time() - t0)
