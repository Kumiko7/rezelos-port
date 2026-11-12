# @category Il2Cpp
import io
args = getScriptArgs()
af = currentProgram.getAddressFactory().getDefaultAddressSpace()
fm = currentProgram.getFunctionManager()
out = io.open(args[0], 'w', encoding='utf-8')
for a in args[1].split(','):
    f = fm.getFunctionAt(af.getAddress(int(a, 16)))
    if f is None: out.write(u'%s none\n' % a); continue
    b = f.getBody()
    out.write(u'%s %s numaddr=%d ranges=%d min=%s max=%s\n' % (a, f.getName(), b.getNumAddresses(), b.getNumAddressRanges(), b.getMinAddress(), b.getMaxAddress()))
out.close()
