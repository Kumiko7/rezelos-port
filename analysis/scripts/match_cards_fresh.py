"""Matcher experiment: wd-eva02 card identity on a fresh section (3054; docs/notes/match-algorithms.md). Venv python; needs the
dump of archive/review/match_test/j4.py."""
import json,sys,os,numpy as np,cv2,re; sys.argv=['x','none']
exec(open('analysis/scripts/match_wd.py',encoding='utf8').read())
b='adv_bg171a_castle'; Bg=np.fromfile(f'archive/detect/md_bgx_{b}_0.bin',np.uint8).reshape(H,W,4); Jd=[j for j in J('viewer/public/data/md_D.json') if j['id']]
im,own,cov=[],[],[]
for j in Jd:
    x=load(j['name'],b,len(j['poses']))
    for k in range(len(x)): a=x[k][...,3:]/255.; im.append((x[k][...,:3]*a+Bg[...,:3]*(1-a)).astype(np.uint8)); own.append(j['id'])
f='ch003_s3054.json'; C={round(r['t'],2):r for r in J('archive/detect/cards_ch3.json')[f] if r.get('t')}
L=[x for x in J('archive/rebuild/annotated/'+f) if x['bg_picture']==b and x['_src'].get('t') and '\n' not in x['character']]
v=L[0]['_src']['video']; E={round(l['t'],2):l['end'] for l in J(f'viewer/public/data/reference/{v}.json')['lines']}
F={}
for n,x in enumerate(L):
    t=x['_src']['t'];e=E.get(round(t,2)) or t+2
    for q in (.35,.6,.85): F.setdefault(int((t+(max(e-t,.4)-.1)*q)*30),[]).append(n)
cap=cv2.VideoCapture(f'archive/recordings/{v}.mp4'); fr=[];ow=[]
for i in range(max(F)+1):
    if not cap.grab(): break
    if i in F:
        g=cv2.resize(cap.retrieve()[1][:,552:1366],(407,540),interpolation=cv2.INTER_AREA)[80:496,40:368,::-1]
        for n in F[i]: fr.append(g.copy()); ow.append(n)
z=run(im+[Bg[...,:3].copy()]).astype(np.float32); zf=run(fr).astype(np.float32); own.append('')
keep=z.max(0)>-2.5; mu,sd=z[:,keep].mean(0),z[:,keep].std(0)+.3; q=(z[:,keep]-mu)/sd; q/=np.linalg.norm(q,axis=1,keepdims=True)
fam=lambda i:re.split(r'[_0-9]',i)[0]; ids=sorted(set(own)); oi=np.array([ids.index(o) for o in own]); P=[]
for n,x in enumerate(L):
    s=np.zeros(len(ids))
    for k in [k for k in range(len(ow)) if ow[k]==n]:
        g=(zf[k][keep]-mu)/sd; c=q@(g/np.linalg.norm(g)); m=np.full(len(ids),-9.); np.maximum.at(m,oi,c); s+=m/3
    o=np.argsort(-s); r=C.get(round(x['_src']['t'],2),{}); P.append((ids[o[0]],s[o[0]]-s[o[1]],s[o[0]],ids[o[1]],r.get('card') or '',x['character'],x['scenario_id'],n))
a=[p[0]==p[5] for p in P]; print(len(P),'wd exact',np.mean(a),'fam',np.mean([fam(p[0])==fam(p[5]) for p in P]),'raw exact',np.mean([p[4]==p[5] for p in P]),'raw fam',np.mean([fam(p[4])==fam(p[5]) for p in P]))
bad=[p for p in P if p[0]!=p[5]]
for p in bad: print(p[6],'man',p[5],'wd',p[0],round(p[1],3),round(p[2],2),'2nd',p[3],'raw',p[4])
cells=[]
for p in bad[:40]:
    ks=[k for k in range(len(ow)) if ow[k]==p[7]]; r=lambda h: im[own.index(h)] if h in own and h else Bg[...,:3]
    c=np.hstack([cv2.resize(y,(118,150),interpolation=cv2.INTER_AREA) for y in (fr[ks[0]],fr[ks[-1]],r(p[5]),r(p[0]))]);bar=np.zeros((14,c.shape[1],3),np.uint8);cv2.putText(bar,f"{p[6]} man {p[5]} wd {p[0]} {p[1]:.2f}",(2,11),0,.36,(255,255,255),1);cells.append(np.vstack([bar,c]))
while len(cells)%3: cells.append(np.zeros_like(cells[0]))
sp='archive/review/match_test'
cv2.imwrite(sp+'/f1.png',cv2.cvtColor(np.vstack([np.hstack(cells[k:k+3]) for k in range(0,len(cells),3)]),4))
