import os
"""Matcher experiment, motions/faces: every act of the line's card (poses at the frame's own game time), the idle loop and
the held poses, under several metrics (docs/notes/match-algorithms.md). Global python (torch).
Writes E:/.../match_test/motion_scores3.pkl: line -> {acts, g, S [metric][act][frame], L [metric][phase][frame], H [metric][act][frame]}"""
import json, os, pickle, numpy as np, torch, torch.nn.functional as F
OUT = os.environ.get('MATCH_TEST', 'archive/match_test').rstrip('/\\') + '/'
J = lambda p: json.load(open(p, encoding='utf8'))
lines = J(OUT + 'lines.json'); jobs = {(j['bgs'][0], j['id']): j for j in J('viewer/public/data/md_C.json')}
D = 'cuda'; H, W = 416, 328
frames = np.load(OUT + 'frames.npy', mmap_mode='r')
def load(name, bg, n):
    fs = [f'archive/detect/md_{name}_{bg}_{k}.bin' for k in range((n + 59) // 60)]
    return np.concatenate([np.fromfile(f, np.uint8) for f in fs]).reshape(n, H, W, 4) if all(map(os.path.exists, fs)) else None
Y0, Y1 = 60, 384
fx0, fx1, fy0, fy1 = 62, 265, 60, 255        # FACE_REGION [.25,.2,.75,.62] in crop pixels
gk = torch.exp(-torch.arange(-3, 4).float() ** 2 / 2).to(D); gk = gk / gk.sum()
def blur(x):
    c = x.shape[1]; return F.conv2d(F.conv2d(x, gk.view(1, 1, 1, 7).expand(c, 1, 1, 7), padding=(0, 3), groups=c), gk.view(1, 1, 7, 1).expand(c, 1, 7, 1), padding=(3, 0), groups=c)
def grads(x):
    c = x.shape[1]; k = torch.tensor([[1., 0, -1]] * 3, device=D) / 3
    return F.conv2d(x, k.expand(c, 1, 3, 3), padding=1, groups=c), F.conv2d(x, k.t().expand(c, 1, 3, 3), padding=1, groups=c)
gray = lambda x: (x * torch.tensor([.299, .587, .114], device=D).view(1, 3, 1, 1)).sum(1, keepdim=True)
def wncc(a, b, w):
    s = w.sum((2, 3), keepdim=True).clamp(min=1e-3)
    a = a - (a * w).sum((2, 3), keepdim=True) / s; b = b - (b * w).sum((2, 3), keepdim=True) / s
    return (a * b * w).sum((1, 2, 3)) / ((a * a * w).sum((1, 2, 3)) * (b * b * w).sum((1, 2, 3))).sqrt().clamp(min=1e-6)
wm = lambda x, w: (x * w).sum((1, 2, 3)) / w.sum((1, 2, 3)).clamp(min=1e-3)
METR = ['ncc', 'ncc_fg', 'ncc_disc', 'gmsd_rect', 'gmsd_fg', 'gms_fg', 'gms_disc', 'grad_fg', 'grad_disc', 'rob_fg', 'rob_disc', 'gms_disc_nui', 'rob_disc_nui', 'gradface', 'comb', 'gmsd_face', 'gmsd_face_nui', 'gmsd_blur', 'ssim_face', 'gmsd_disc']
def feats(C):                                   # a composite: colour (blurred), gray grads
    g = blur(gray(C)); ax, ay = grads(g); cx, cy = grads(blur(C)); return dict(c=C, b=blur(C), m=(ax * ax + ay * ay).sqrt(), cx=cx, cy=cy)
pool = lambda x: F.avg_pool2d(x, 9, 1, 4, count_include_pad=False)
def score(R, N, t, a, tf, disc):                # R, N: feature dicts of n renders; t: target's
    n = len(R['c']); ex = lambda x: x.expand(n, -1, -1, -1)
    w = torch.maximum((a > .05).float(), ex(tf)); one = torch.ones_like(w); dw = disc.expand(n, -1, -1, -1)
    gms = lambda q: (2 * q['m'] * ex(t['m']) + 60) / (q['m'] ** 2 + ex(t['m']) ** 2 + 60)
    rob = lambda q: torch.exp(-((q['b'] - ex(t['b'])) ** 2).sum(1, keepdim=True) / (2 * 35 ** 2))
    gr, ro = gms(R), rob(R)
    nui = (pool((R['c'] - N['c']).abs().sum(1, keepdim=True)) > 6).float()
    best = lambda p, q: torch.where(nui > 0, torch.maximum(pool(p), pool(q)), p)
    gn, rn = best(gr, gms(N)), best(ro, rob(N))
    sd = lambda w: wm((gr - wm(gr, w).view(-1, 1, 1, 1)) ** 2, w).clamp(min=0).sqrt()
    gc = lambda w: ((R['cx'] * t['cx'] + R['cy'] * t['cy']) * w).sum((1, 2, 3)) / (((R['cx'] ** 2 + R['cy'] ** 2) * w).sum((1, 2, 3)) * ((t['cx'] ** 2 + t['cy'] ** 2) * w).sum((1, 2, 3))).sqrt().clamp(min=1e-6)
    f = (slice(None), slice(None), slice(fy0 - Y0, fy1 - Y0), slice(fx0, fx1))
    face = torch.zeros_like(one); face[f] = 1
    ncc = (wncc(R['c'], t['c'].expand(n, -1, -1, -1), one) + wncc(R['c'], ex(t['c']), face)) / 2
    g_d = gc(dw)
    fw = face * w
    sdq = lambda p, w: wm((p - wm(p, w).view(-1, 1, 1, 1)) ** 2, w).clamp(min=0).sqrt()
    bb = lambda q: (q['cx'] ** 2 + q['cy'] ** 2).sum(1, keepdim=True).sqrt()
    m1, m2 = F.avg_pool2d(bb(R), 5, 1, 2), ex(F.avg_pool2d(bb(t), 5, 1, 2)); gb = (2 * m1 * m2 + 60) / (m1 ** 2 + m2 ** 2 + 60)
    y1, y2 = gray(R['b']), ex(gray(t['b'])); mm = lambda x: F.avg_pool2d(x, 11, 1, 5, count_include_pad=False)
    a1, a2 = mm(y1), mm(y2); cs = (2 * (mm(y1 * y2) - a1 * a2) + 58.5) / (mm(y1 * y1) - a1 * a1 + mm(y2 * y2) - a2 * a2 + 58.5)
    return torch.stack([ncc, wncc(R['b'], ex(t['b']), w), wncc(R['b'], ex(t['b']), dw), -sd(one), -sd(w), wm(gr, w), wm(gr, dw), gc(w), g_d, wm(ro, w), wm(ro, dw),
                        wm(gn, dw), wm(rn, dw), gc(face * w), g_d + wm(rn, dw), -sdq(gr, fw), -sdq(gn, fw), -sdq(gb, w), wm(cs, fw), -sdq(gr, dw)])
DY = dict(governor01=2, hetaro_prison01=2, otto_prison01=1, prisoner01=2, prisoner02=3, prisonguard01=3, ram01=1, rem_pokerface01=2, ricardo_prison01=1, soldier01=1, subaru_prison01=1, tibby_prison01=3, ton_prison01=2, zelga01=2)
GA = np.load(OUT + 'gains.npz')
@torch.no_grad()
def main():
    by = {}
    for i, l in enumerate(lines):
        k = (l['bg'], l['man']); 
        if k in jobs: by.setdefault(k, []).append(i)
    out = {}
    for (bg, id_), Ls in by.items():
        j = jobs[bg, id_]; P = j['poses']; X = load(j['name'], bg, len(P))
        if X is None: print('missing', j['name']); continue
        X = torch.from_numpy(X).permute(0, 3, 1, 2)
        B = torch.from_numpy(np.fromfile(f'archive/detect/md_bg_{bg}_0.bin', np.uint8).reshape(H, W, 4)[..., :3].copy()).permute(2, 0, 1)[None].float().to(D)[:, :, Y0:Y1]
        gain = torch.from_numpy(GA[bg]).to(D).t().view(1, 3, H, 1)[:, :, Y0:Y1]
        ix = {(p[0] if len(p) < 4 else 'F:' + p[3], p[1], bool(p[2])): k for k, p in enumerate(P)}
        acts = sorted({p[0] for p in P if not p[0].endswith('_w')}); won = sorted({p[0] for p in P if p[0].endswith('_w') and len(p) < 4}); faces = sorted({p[3] for p in P if len(p) > 3})
        cache = {}
        def get(keys):
            x = torch.roll(X[[ix[k] for k in keys]].to(D).float(), DY.get(id_, 0), 2)[:, :, Y0:Y1]; a = x[:, 3:] / 255
            return feats((x[:, :3] * gain).clamp(0, 255) * a + (1 - a) * B), a
        def stk(keys):                        # (R, N, alpha) of the poses
            kk = tuple(keys)
            if kk not in cache:
                r, a = get([(s, g, False) for s, g in keys]); n, _ = get([(s, g, True) for s, g in keys]); cache[kk] = (r, n, a)
            return cache[kk]
        dur = 4.0
        for li in Ls:
            sl = [s for s in lines[li]['slots'] if s[0] is not None]
            if not sl: continue
            out[li] = dict(acts=acts, loops=won, faces=faces, g=[s[0] for s in sl]); acc = {k: [] for k in 'SHLF'}
            for g, fi in sl:
                T = torch.from_numpy(frames[fi].copy()).permute(2, 0, 1)[None].float().to(D)[:, :, Y0:Y1]
                t = feats(T); tf = F.max_pool2d(((T - B).abs().sum(1, keepdim=True) > 45).float(), 3, 1, 1)
                sets = {'S': [(a, g) for a in acts], 'H': [(a, 4.0) for a in acts], 'L': [(a, p * .25) for a in won for p in range(0, 16, 2)],
                        'F': [('F:' + f, min((0.4, 1.0, 2.0, 3.2), key=lambda z: abs(z - g))) for f in faces]}
                q = {k: stk(v) for k, v in sets.items() if v}
                d = blur(torch.cat([q[k][0]['b'] for k in ('S', 'H', 'F') if k in q]).std(0, keepdim=True).mean(1, keepdim=True)); d = d / d.mean().clamp(min=1e-3)
                for k in q: acc[k].append(score(q[k][0], q[k][1], t, q[k][2], tf, d))
            for k in 'SHLF': out[li][k] = torch.stack(acc[k], 2).cpu().numpy() if acc[k] else None       # L: [metric][loop x 8 phases][frame]
        print(bg, id_, len(Ls), flush=True); cache.clear(); torch.cuda.empty_cache()
        pickle.dump(out, open(OUT + 'motion_scores3.pkl', 'wb'))
main()
