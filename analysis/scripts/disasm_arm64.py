import sys,capstone
d=open(sys.argv[1],'rb').read()
md=capstone.Cs(capstone.CS_ARCH_ARM64,capstone.CS_MODE_ARM)
for spec in sys.argv[2:]:
    off,before,after=[int(x,0) for x in spec.split(':')]
    print('=== patch @',hex(off))
    for i in md.disasm(d[off-before:off+after],off-before):
        print(('>> ' if i.address==off else '   ')+f'{i.address:x}: {i.mnemonic} {i.op_str}')
