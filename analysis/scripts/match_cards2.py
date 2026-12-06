import os
"""Matcher experiment, cards: every model x (default pose + held acts) against the test lines' frames, several metrics
(docs/notes/match-algorithms.md). Global python (torch). Output E:/.../match_test/cards_<metric>.npy [line][frame k][model]
is reduced to cards_scores.npz."""
import json, glob, os, sys, numpy as np, torch, torch.nn.functional as F
STAGE2 = True
OUT = os.environ.get('MATCH_TEST', 'archive/match_test').rstrip('/\\') + '/'
J = lambda p: json.load(open(p, encoding='utf8'))
lines = J(OUT + 'lines.json'); jobs = [j for j in J('viewer/public/data/md_A.json')]
D = 'cuda'; H, W = 416, 328
frames = np.load(OUT + 'frames.npy', mmap_mode='r')
ids = [j['id'] for j in jobs if j['id']]
bgs = jobs[1]['bgs']; npose = [len(j['poses']) for j in jobs if j['id']]
def load(name, bg, n):
    fs = [f'archive/detect/md_{name}_{bg}_{k}.bin' for k in range((n + 59) // 60)]
    if not all(os.path.exists(f) for f in fs): return None
    return np.concatenate([np.fromfile(f, np.uint8) for f in fs]).reshape(n, H, W, 4)
def half(x): return F.avg_pool2d(x, 2)                       # NCHW
Y0, Y1 = 28, 192                                             # rows clear of the bubble and the buttons (half scale)
gray = lambda x: (x * torch.tensor([.299, .587, .114], device=D).view(1, 3, 1, 1)).sum(1, keepdim=True)
def grads(x):                                                # Prewitt per channel stack
    c = x.shape[1]
    k = torch.tensor([[1., 0, -1]] * 3, device=D) / 3
    kx = k.expand(c, 1, 3, 3); ky = k.t().expand(c, 1, 3, 3)
    return F.conv2d(x, kx, padding=1, groups=c), F.conv2d(x, ky, padding=1, groups=c)
def wncc(a, b, w):                                           # weighted colour correlation, per-channel means; w N1HW
    s = w.sum((2, 3), keepdim=True).clamp(min=1)
    a = a - (a * w).sum((2, 3), keepdim=True) / s; b = b - (b * w).sum((2, 3), keepdim=True) / s
    return (a * b * w).sum((1, 2, 3)) / ((a * a * w).sum((1, 2, 3)) * (b * b * w).sum((1, 2, 3))).sqrt().clamp(min=1e-6)
def wmean(x, w): return (x * w).sum((1, 2, 3)) / w.sum((1, 2, 3)).clamp(min=1)
def ssim(a, b):
    m = lambda x: F.avg_pool2d(x, 7, 1, 3, count_include_pad=False)
    ma, mb = m(a), m(b); va = m(a * a) - ma * ma; vb = m(b * b) - mb * mb; cab = m(a * b) - ma * mb
    return (2 * ma * mb + 6.5) * (2 * cab + 58.5) / ((ma * ma + mb * mb + 6.5) * (va + vb + 58.5))
METR = ['ncc_rect', 'ncc_fg', 'gmsd_rect', 'gmsd_fg', 'gms_fg', 'ssim_fg', 'grad_fg', 'rob_fg']

METR = ['ncc_rect', 'ncc_fg', 'gmsd_rect', 'gms_fg', 'ssim_fg', 'grad_fg', 'rob_fg', 'gradb_fg', 'nccx']
SH = [(dy, dx) for dy in (-6, -3, 0, 3, 6) for dx in (-3, 0, 3)]
def gb(x): return F.avg_pool2d(x, 3, 1, 1)
GA = np.load(OUT + 'gains.npz')
@torch.no_grad()
def main():
    L = [i for i, l in enumerate(lines) if l['bg'] in bgs and l['sec'] in ('3011', '3046')]
    res, kept = {}, {}
    for b in bgs:
        Lb = [i for i in L if lines[i]['bg'] == b]
        if not Lb: continue
        R, A, own = [], [], []; gain = torch.from_numpy(GA[b]).to(D).t().view(1, 3, H, 1)
        for mi, (id_, n) in enumerate(zip(ids, npose)):
            x = load('A_' + id_, b, n)
            if x is None: continue
            x = torch.from_numpy(x).permute(0, 3, 1, 2).float().to(D); a = x[:, 3:] / 255
            R.append(half((x[:, :3] * gain).clamp(0, 255) * a).half()); A.append(half(a).half()); own += [(mi, k) for k in range(n)]
        R = torch.cat(R); A = torch.cat(A); own = torch.tensor(own, device=D)
        B = half(torch.from_numpy(np.fromfile(f'archive/detect/md_bg_{b}_0.bin', np.uint8).reshape(H, W, 4)[..., :3].copy()).permute(2, 0, 1)[None].float().to(D))
        R = torch.cat([R, torch.zeros_like(R[:1])]); A = torch.cat([A, torch.zeros_like(A[:1])])
        own = torch.cat([own, torch.tensor([[len(ids), 0]], device=D)])
        cover = torch.cat([(A[c:c+256, :, Y0:Y1].float() > .5).float().mean((1, 2, 3)) for c in range(0, len(A), 256)])
        usable = (cover > .04) | (own[:, 0] == len(ids))
        for li in Lb:
            l = lines[li]; ok = [k for k, s in enumerate(l['slots']) if s[0] is not None and s[0] >= .4] or [k for k, s in enumerate(l['slots']) if s[0] is not None]
            if not ok: continue
            pick = sorted({ok[len(ok) // 4], ok[len(ok) // 2], ok[-1]})
            Ts = [half(torch.from_numpy(frames[l['slots'][k][1]].copy()).permute(2, 0, 1)[None].float().to(D)) for k in pick]
            s1 = torch.zeros(len(R), device=D)                                   # stage 1: correlation, every pose
            for T in Ts:
                t = T[:, :, Y0:Y1]; q = []
                for c in range(0, len(R), 256):
                    a = A[c:c+256, :, Y0:Y1].float(); C = R[c:c+256, :, Y0:Y1].float() + (1 - a) * B[:, :, Y0:Y1]
                    q.append(wncc(C, t.expand(len(C), -1, -1, -1), torch.ones_like(a)))
                s1 += torch.cat(q)
            s1[~usable] = -9
            bm = torch.full((len(ids) + 1,), -9., device=D).scatter_reduce_(0, own[:, 0], s1, 'amax')
            top = bm.topk(16).indices
            top = torch.unique(torch.cat([top, torch.tensor([len(ids)], device=D)]))
            # stage 2: per model its best poses by stage 1, with a shift search
            P = []
            for m in top.tolist():
                pi = (own[:, 0] == m).nonzero()[:, 0]; P += pi[s1[pi].topk(min(5, len(pi))).indices].tolist()
            P = torch.tensor(P, device=D); Rr, Aa, oo = R[P].float(), A[P].float(), own[P, 0]
            out = []
            for T in Ts:
                tf = F.max_pool2d(((T - B).abs().sum(1, keepdim=True) > 45).float(), 3, 1, 1)
                t = T[:, :, Y0:Y1]; tf = tf[:, :, Y0:Y1]; best = None
                g2 = gray(t); tx, ty = grads(t); bx, by = grads(g2); txb, tyb = grads(gb(gb(t)))
                for dy, dx in SH:
                    r = torch.roll(Rr, (dy, dx), (2, 3)); a = torch.roll(Aa, (dy, dx), (2, 3))
                    a = a[:, :, Y0:Y1]; C = r[:, :, Y0:Y1] + (1 - a) * B[:, :, Y0:Y1]; n = len(C); e = t.expand(n, -1, -1, -1)
                    w = torch.maximum((a > .05).float(), tf.expand(n, -1, -1, -1)); one = torch.ones_like(w)
                    g1 = gray(C); ax, ay = grads(g1); ma = (ax**2 + ay**2).sqrt(); mb = (bx**2 + by**2).sqrt()
                    gms = (2 * ma * mb + 170) / (ma * ma + mb * mb + 170); sd = wmean((gms - wmean(gms, one).view(-1, 1, 1, 1)) ** 2, one).clamp(min=0).sqrt()
                    gc = lambda cx, cy, tx, ty: ((cx * tx + cy * ty) * w).sum((1, 2, 3)) / (((cx**2 + cy**2) * w).sum((1, 2, 3)) * ((tx**2 + ty**2) * w).sum((1, 2, 3))).sqrt().clamp(min=1e-6)
                    gr = gc(*grads(C), tx, ty); grb = gc(*grads(gb(gb(C))), txb, tyb); nf = wncc(C, e, w); nr = wncc(C, e, one)
                    S = torch.stack([nr, nf, -sd, wmean(gms, w), wmean(ssim(g1, g2.expand(n, -1, -1, -1)), w), gr, wmean(torch.exp(-((C - e)**2).sum(1, keepdim=True) / 3200), w), grb, (nf + grb) / 2], 1)
                    best = S if best is None else torch.maximum(best, S)
                red = torch.full((len(METR), len(ids) + 1), -9., device=D)
                for m in range(len(METR)): red[m].scatter_reduce_(0, oo, best[:, m].float(), 'amax')
                out.append(red[:, top].cpu().numpy())
            res[f'{li}'] = np.stack(out).astype(np.float32); kept[f'{li}t'] = top.cpu().numpy(); kept[f'{li}s'] = bm.cpu().numpy()
        print(b, len(Lb), flush=True); np.savez(OUT + 'cards2.npz', **res, **kept)
main()
