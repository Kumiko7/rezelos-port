import os
"""Matcher experiment, cards: every model x (default pose + held acts) against the test lines' frames, several metrics
(docs/notes/match-algorithms.md). Global python (torch). Output E:/.../match_test/cards_<metric>.npy [line][frame k][model]
is reduced to cards_scores.npz."""
import json, glob, os, sys, numpy as np, torch, torch.nn.functional as F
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
@torch.no_grad()
def main():
    L = [i for i, l in enumerate(lines) if l['bg'] in bgs and l['sec'] in ('3011', '3046')]
    res = {}
    bgimg = {b: np.fromfile(f'archive/detect/md_bg_{b}_0.bin', np.uint8).reshape(H, W, 4) for b in bgs}
    for b in bgs:
        Lb = [i for i in L if lines[i]['bg'] == b]
        if not Lb: continue
        R, A, own = [], [], []
        for mi, (id_, n) in enumerate(zip(ids, npose)):
            x = load('A_' + id_, b, n)
            if x is None: print('missing', id_, b); continue
            x = torch.from_numpy(x).permute(0, 3, 1, 2).float().to(D)
            a = x[:, 3:] / 255; p = half(x[:, :3] * a); R.append(p.half().cpu()); A.append(half(a).half().cpu())
            own += [(mi, k) for k in range(n)]
        R = torch.cat(R).to(D); A = torch.cat(A).to(D); own = torch.tensor(own, device=D)
        B = half(torch.from_numpy(bgimg[b][..., :3].copy()).permute(2, 0, 1)[None].float().to(D))
        R = torch.cat([R, torch.zeros_like(R[:1])]); A = torch.cat([A, torch.zeros_like(A[:1])])    # last: nobody
        own = torch.cat([own, torch.tensor([[len(ids), 0]], device=D)])
        for li in Lb:
            sl = lines[li]['slots']; pick = [0] + [k for k, s in enumerate(sl) if s[0] in (0.8, 1.6, 2.5)]
            out = []
            for k in pick:
                T = half(torch.from_numpy(frames[sl[k][1]].copy()).permute(2, 0, 1)[None].float().to(D))
                tf = ((T - B).abs().sum(1, keepdim=True) > 45).float()
                tf = F.max_pool2d(tf, 3, 1, 1)
                T = T[:, :, Y0:Y1]; tf = tf[:, :, Y0:Y1]
                S = []
                for c in range(0, len(R), 128):
                    a = A[c:c + 128, :, Y0:Y1].float(); C = R[c:c + 128, :, Y0:Y1].float() + (1 - a) * B[:, :, Y0:Y1]
                    n = len(C); t = T.expand(n, -1, -1, -1); w = torch.maximum((a > .05).float(), tf.expand(n, -1, -1, -1)); one = torch.ones_like(w)
                    g1, g2 = gray(C), gray(t)
                    ax, ay = grads(g1); bx, by = grads(g2)
                    ma = (ax * ax + ay * ay).sqrt(); mb = (bx * bx + by * by).sqrt()
                    gms = (2 * ma * mb + 170) / (ma * ma + mb * mb + 170)
                    sd = lambda w: (wmean((gms - wmean(gms, w).view(-1, 1, 1, 1)) ** 2, w)).clamp(min=0).sqrt()
                    cx, cy = grads(C); tx, ty = grads(t)
                    gn = ((cx * tx + cy * ty) * w).sum((1, 2, 3)) / (((cx * cx + cy * cy) * w).sum((1, 2, 3)) * ((tx * tx + ty * ty) * w).sum((1, 2, 3))).sqrt().clamp(min=1e-6)
                    rob = wmean(torch.exp(-((C - t) ** 2).sum(1, keepdim=True) / (2 * 40 ** 2)), w)
                    S.append(torch.stack([wncc(C, t, one), wncc(C, t, w), -sd(one), -sd(w), wmean(gms, w), wmean(ssim(g1, g2), w), gn, rob], 1))
                S = torch.cat(S)
                red = torch.full((len(METR), len(ids) + 1, 2), -9., device=D)          # [metric][model][default, max pose]
                for m in range(len(METR)):
                    red[m, :, 1].scatter_reduce_(0, own[:, 0], S[:, m].float(), 'amax')
                    d = own[:, 1] == 0; red[m, own[d, 0], 0] = S[d, m].float()
                out.append(red.cpu().numpy())
            res[str(li)] = np.stack(out).astype(np.float32)
        print(b, len(Lb), len(R), flush=True); del R, A; torch.cuda.empty_cache()
        np.savez(OUT + 'cards_scores.npz', **res)
main()
