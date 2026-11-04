import sys,struct
b=bytearray(open(sys.argv[1],'rb').read()[:int(sys.argv[3])])
h=list(struct.unpack_from('<66I',b,0)); vals=set(h)
off=0x108; pairs=[]
while True:
    s=[x for x in h if x and off+x in vals and off+x!=off]
    if not s: break
    pairs.append((off,s[0])); off+=s[0]
# final section(s): empty windowsRuntimeTypeNames then exportedTypeDefinitions
end=len(b)
pairs.append((off,0)); pairs.append((off,[x for x in h if off+x<=end and off+x>end-16 and x][0]))
assert len(pairs)==32,len(pairs)
hdr=struct.pack('<II',0xFAB11BAF,24)+b''.join(struct.pack('<II',o,s) for o,s in pairs)
assert len(hdr)==0x108
b[:0x108]=hdr
open(sys.argv[2],'wb').write(b)
for i,(o,s) in enumerate(pairs): print(i,hex(o),hex(s))
