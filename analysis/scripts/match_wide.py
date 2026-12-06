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

NAMES = ['gmsd', 'gmsdb', 'ssimface', 'gradface', 'ncc']
@torch.no_grad()
def main():
    by = {}
    for i, l in enumerate(lines):
        if (l['bg'], l['man']) in jobs: by.setdefault((l['bg'], l['man']), []).append(i)
    out = {}
    for (bg, id_), Ls in by.items():
        j = jobs[bg, id_]; P = j['poses']; X = load(j['name'], bg, len(P))
        gain = torch.from_numpy(GA[bg]).to(D).t().view(1, 3, H, 1)
        B = torch.from_numpy(np.fromfile(f'archive/detect/md_bg_{bg}_0.bin', np.uint8).reshape(H, W, 4)[..., :3].copy()).permute(2, 0, 1)[None].float().to(D)
        ks = [k for k, p in enumerate(P) if not p[2]]
        Xs = torch.from_numpy(X[ks]).permute(0, 3, 1, 2)
        h = lambda x: F.avg_pool2d(x, 2)
        fr_ = (slice(None), slice(None), slice(fy0 // 2, fy1 // 2), slice(fx0 // 2, fx1 // 2))
        pr = []                                                       # half-scale premultiplied renders + alpha on the GPU
        for c in range(0, len(ks), 128):
            x = Xs[c:c+128].to(D).float(); a = x[:, 3:] / 255; pr.append((h((x[:, :3] * gain).clamp(0, 255) * a).half(), h(a).half()))
        R, A = torch.cat([p[0] for p in pr]), torch.cat([p[1] for p in pr]); Bh = h(B)
        y0, y1 = 30, 192
        face = torch.zeros(1, 1, H // 2, W // 2, device=D); face[fr_] = 1; face = face[:, :, y0:y1]
        mm = lambda x: F.avg_pool2d(x, 7, 1, 3, count_include_pad=False)
        def f(C):
            g = gray(C); g = F.avg_pool2d(g, 3, 1, 1); ax, ay = grads(g); m = (ax**2 + ay**2).sqrt(); return g, ax, ay, m, mm(g), mm(g * g), F.avg_pool2d(m, 5, 1, 2)
        def sc(C, w, t, T):
            g, ax, ay, m, a1, s1, mb = f(C); g2, bx, by_, m2, a2, s2, mb2 = t; n = len(C); fw = face * w
            gm = (2 * m * m2 + 60) / (m*m + m2*m2 + 60); gb = (2 * mb * mb2 + 60) / (mb**2 + mb2**2 + 60)
            sd = lambda p, w: wm((p - wm(p, w).view(-1, 1, 1, 1))**2, w).clamp(min=0).sqrt()
            cs = (2 * (mm(g * g2) - a1 * a2) + 30) / (s1 - a1*a1 + s2 - a2*a2 + 30)
            gf = ((ax * bx + ay * by_) * fw).sum((1, 2, 3)) / (((ax**2 + ay**2) * fw).sum((1, 2, 3)) * ((bx**2 + by_**2) * fw).sum((1, 2, 3))).sqrt().clamp(min=1e-6)
            return torch.stack([-sd(gm, w), -sd(gb, w), wm(cs, fw), gf, wncc(C, T.expand(n, -1, -1, -1), fw)], 1)
        for li in Ls:
            sl = [s for s in lines[li]['slots'] if s[0] is not None and s[0] >= 1.0]
            if not sl: continue
            res = []
            for g, fi in (sl[len(sl) // 2], sl[-1]):
                T = h(torch.from_numpy(frames[fi].copy()).permute(2, 0, 1)[None].float().to(D)); tf = F.max_pool2d(((T - Bh).abs().sum(1, keepdim=True) > 45).float(), 3, 1, 1)[:, :, y0:y1]; T = T[:, :, y0:y1]; t = f(T)
                best = None; 
                for dy, dx in [(a, b) for a in (-2, -1, 0, 1, 2, 3, 4) for b in (-1, 0, 1)] if WIDE else [(0, 0)]:
                    q = []
                    for c in range(0, len(R), 256):
                        r = torch.roll(R[c:c+256].float(), (dy, dx), (2, 3))[:, :, y0:y1]; a = torch.roll(A[c:c+256].float(), (dy, dx), (2, 3))[:, :, y0:y1]
                        q.append(sc(r + (1 - a) * Bh[:, :, y0:y1], torch.maximum((a > .05).float(), tf.expand(len(a), -1, -1, -1)), t, T))
                    q = torch.cat(q); best = q if best is None else torch.maximum(best, q)
                res.append(best.cpu().numpy())
            out[li] = np.stack(res).astype(np.float16)
        print(bg, id_, len(Ls), len(ks), flush=True); del R, A; torch.cuda.empty_cache()
        pickle.dump(out, open(OUT + 'wide_scores.pkl', 'wb'))
WIDE = True
main()
