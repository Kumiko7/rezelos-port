import os
"""State matcher test: every pose of the card against the line's frames, inside the card's own mask, on log-luminance gradients
(a background's light is a slow gain, which a log gradient does not see), so one render per model serves every background.
Writes E:/.../match_test/st_scores.pkl: entry -> {'S': [metric][pose][frame], 'shift'}."""
import json, os, pickle, sys, time, numpy as np, torch, torch.nn.functional as F
OUT = os.environ.get('MATCH_TEST', 'archive/match_test').rstrip('/\\') + '/'; SUF = os.environ.get('SUF', ''); D = 'cuda'; H, W = 208, 164; Y0, Y1 = 30, 192
J = lambda p: json.load(open(p, encoding='utf8')); E = J(OUT + f'st_entries{SUF}.json'); frames = np.load(OUT + 'st_frames.npy', mmap_mode='r')
jobs = {j['id']: j for j in J(OUT + f'md_S{SUF}.json')}
OFF = float(os.environ.get('LOGOFF', 20))
gk = torch.tensor([1., 2., 1.], device=D) / 4
def sm(x): c = x.shape[1]; return F.conv2d(F.conv2d(x, gk.view(1, 1, 1, 3).expand(c, 1, 1, 3), padding=(0, 1), groups=c), gk.view(1, 1, 3, 1).expand(c, 1, 3, 1), padding=(1, 0), groups=c)
lum = lambda x: (x * torch.tensor([.299, .587, .114], device=D).view(1, 3, 1, 1)).sum(1, keepdim=True)
def grad(x):
    k = torch.tensor([[1., 0, -1]] * 3, device=D).view(1, 1, 3, 3) / 3
    return F.conv2d(x, k, padding=1), F.conv2d(x, k.transpose(2, 3), padding=1)
def target(rgb): g = sm(torch.log(lum(rgb) + OFF)); return torch.cat(grad(g), 1), g
face = torch.zeros(1, 1, H, W, device=D); face[:, :, 30:128, 31:133] = 1
def atlas(id_, var='S'):
    """half-scale gradients of every pose, zero outside the eroded card mask"""
    p = OUT + f'atlas_{id_}{dict(S="", T="_m", X="_x")[var]}.npy'
    n = len(jobs[id_]['poses'])
    if not os.path.exists(p):
        fs = [f'archive/detect/md_{var}_{id_.replace(chr(126), chr(95))}_nop_{k}.bin' for k in range((n + 59) // 60)]
        x = np.concatenate([np.fromfile(f, np.uint8) for f in fs]).reshape(n, 416, 328, 4); o = []
        for c in range(0, n, 64):
            t = torch.from_numpy(x[c:c + 64]).to(D).permute(0, 3, 1, 2).float(); a = t[:, 3:] / 255; pr = F.avg_pool2d(t[:, :3] * a, 2); al = F.avg_pool2d(a, 2)
            o.append(torch.cat([pr / al.clamp(min=1e-3), al * 255], 1).round().clamp(0, 255).byte().permute(0, 2, 3, 1).cpu().numpy())
        np.save(p, np.concatenate(o))
    t = torch.from_numpy(np.load(p)).permute(0, 3, 1, 2); G, M = [], []
    for c in range(0, n, 64):
        x = t[c:c + 64].to(D).float(); m = (x[:, 3:] > 240).float(); m = -F.max_pool2d(-m, 5, 1, 2)
        g, _ = target(x[:, :3]); G.append((g * m)[:, :, Y0:Y1].half()); M.append(m[:, :, Y0:Y1].bool())
    return torch.cat(G).float(), torch.cat(M).float()
METR = ['gc', 'gcf', 'gmsd', 'gmsdf', 'mix']
def score(G, M, t, C=0.0004):
    """t: [2][h][w] target gradient. Correlations by matrix product; GMSD pointwise."""
    n = len(G); tt = t[None]; f = face[:, :, Y0:Y1]
    P = G.reshape(n, -1); T = t.reshape(-1); dot = P @ T; m2 = (t ** 2).sum(0).reshape(-1)
    gc = dot / ((P * P).sum(1) * (M.reshape(n, -1) @ m2)).sqrt().clamp(min=1e-9)
    fG = (G * f).reshape(n, -1); fM = (M * f).reshape(n, -1)
    gcf = (fG @ T) / ((fG * fG).sum(1) * (fM @ m2)).sqrt().clamp(min=1e-9)
    mr = (G ** 2).sum(1, keepdim=True).sqrt(); mt = (tt ** 2).sum(1, keepdim=True).sqrt()
    q = (2 * mr * mt + C) / (mr * mr + mt * mt + C)
    def sd(w): s = w.sum((2, 3)).clamp(min=1); mu = (q * w).sum((2, 3)) / s; return -(((q * q * w).sum((2, 3)) / s - mu ** 2).clamp(min=0).sqrt())[:, 0]
    gm, gf = sd(M), sd(M * f)
    return torch.stack([gc, gcf, gm, gf, gc + gcf + 2 * gm + 2 * gf])
@torch.no_grad()
def main(sel=None, out=f'st_scores{SUF}.pkl'):
    by = {}
    for i, e in enumerate(E):
        if sel is None or sel(e): by.setdefault(e['card'], []).append(i)
    res = {}; t0 = time.time(); nl = 0; load = 0
    for id_, I in by.items():
        t1 = time.time(); G, M = atlas(id_); torch.cuda.synchronize(); load += time.time() - t1
        for i in I:
            e = E[i]; fr = torch.from_numpy(np.stack([frames[k] for _, k in e['fr']])).to(D).permute(0, 3, 1, 2).float(); t, _ = target(fr)
            # the card's shift: best few poses at no shift on the middle frame, searched over +-4 px (half scale), by correlation
            k = len(fr) // 2; tc = t[k][:, Y0:Y1]; s0 = score(G[::2], M[::2], tc)[0]; top = s0.topk(min(40, len(s0))).indices * 2
            best = (-9, 0, 0)
            for dy in range(-4, 7):
                for dx in (-2, -1, 0, 1, 2):
                    v = float(score(G[top], M[top], torch.roll(t[k], (-dy, -dx), (1, 2))[:, Y0:Y1])[0].max())
                    if v > best[0]: best = (v, dy, dx)
            t = torch.roll(t, (-best[1], -best[2]), (2, 3))[:, :, Y0:Y1]
            res[i] = dict(shift=best[1:], S=torch.stack([score(G, M, t[q]) for q in range(len(fr))], 2).half().cpu().numpy()); nl += 1
        print(id_, len(I), len(G), f'{(time.time() - t0) / nl:.3f} s/line', flush=True)
    print('atlas load', round(load, 1), 's; total', round(time.time() - t0, 1)); pickle.dump(res, open(OUT + out, 'wb'))
if __name__ == '__main__': main()
