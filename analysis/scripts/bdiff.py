import sys
a=open(sys.argv[1],'rb').read(); b=open(sys.argv[2],'rb').read()
runs=[];i=0;n=min(len(a),len(b))
while i<n:
    if a[i]!=b[i]:
        j=i
        while j<n and (a[j]!=b[j] or (j+8<n and a[j:j+8]!=b[j:j+8])): j+=1
        runs.append((i,j));i=j
    else: i+=1
print(len(runs),'diff runs')
for s,e in runs: print(hex(s),e-s,a[s:e].hex(),'->',b[s:e].hex()[:400], repr(b[s:e][:120]))
