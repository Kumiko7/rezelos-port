# @category Il2Cpp
# -postScript dis.py <out> <hexaddr> <ninstr> : linear pseudo-disassembly (no database change); also: dis.py <out> tbl <hexbase> <n> prints jump-table targets
import io
args = getScriptArgs()
prog = currentProgram
af = prog.getAddressFactory().getDefaultAddressSpace()
out = io.open(args[0], 'w', encoding='utf-8')
from ghidra.app.util import PseudoDisassembler
pd = PseudoDisassembler(prog)
if args[1] == 'tbl':
    base = int(args[2], 16)
    for k in range(int(args[3])):
        v = prog.getMemory().getInt(af.getAddress(base + 4 * k))
        out.write(u'case %d -> %x\n' % (k, (base + v) & 0xffffffff))
else:
    a = af.getAddress(int(args[1], 16)); n = int(args[2])
    while n > 0:
        try:
            i = pd.disassemble(a)
            out.write(u'%s  %s\n' % (a, i))
        except:
            out.write(u'%s  ??\n' % a)
        a = a.add(4); n -= 1
out.close()
