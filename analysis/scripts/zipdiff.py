import zipfile,sys,collections
a,b=[zipfile.ZipFile(p) for p in sys.argv[1:3]]
A={i.filename:i for i in a.infolist()}; B={i.filename:i for i in b.infolist()}
def top(n):
    p=n.split('/'); return '/'.join(p[:2]) if p[0] in('lib','assets') and len(p)>2 else p[0]
for label,keys,src in (('ONLY IN A (full)',A.keys()-B.keys(),A),('ONLY IN B (prefetch)',B.keys()-A.keys(),B)):
    g=collections.Counter(); s=collections.Counter()
    for k in keys: g[top(k)]+=1; s[top(k)]+=src[k].file_size
    print('==',label,len(keys))
    for k,v in sorted(g.items(),key=lambda x:-s[x[0]]): print(f'  {k}: {v} files, {s[k]/1e6:.1f} MB')
ch=[k for k in A.keys()&B.keys() if A[k].CRC!=B[k].CRC]
print('== CHANGED',len(ch),'of',len(A.keys()&B.keys()),'common')
for k in sorted(ch): print(f'  {k}  {A[k].file_size} -> {B[k].file_size}')
