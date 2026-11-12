# @category Il2Cpp
# Disassemble every still-undefined range of the code block(s) (jump-table case blocks sit between functions).
import time
from ghidra.program.model.address import AddressSet
from ghidra.app.cmd.disassemble import DisassembleCommand
prog = currentProgram; lst = prog.getListing(); t0 = time.time()
text = None
for b in prog.getMemory().getBlocks():
    if b.isExecute():
        print('exec block', b.getName(), b.getStart(), b.getEnd())
        text = AddressSet(b.getStart(), b.getEnd()) if text is None else text.union(AddressSet(b.getStart(), b.getEnd()))
und = lst.getUndefinedRanges(text, False, monitor)
n = 0; s = AddressSet()
for r in und:
    s.add(r); n += 1
print('undefined ranges', n, s.getNumAddresses())
DisassembleCommand(s, None, False).applyTo(prog, monitor)
print('done', time.time() - t0)
