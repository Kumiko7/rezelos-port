"""State matcher test, second pass: each pose's face at its own best position (FFT, +-12 px half scale), every pose, up to 4 settled
frames. For the lines the first pass does not accept (body of one act under another's face). Writes st_widen.pkl:
entry -> [pose][frame] masked gradient correlation of the face."""
import sys, time, pickle, numpy as np, torch, torch.nn.functional as F
import state_match as sm
from state_match import *
@torch.no_grad()
def face_search(G, M, t, RY=12, RX=14, box=(30, 128, 31, 133)):
    """G [n,2,h,w] masked template gradients (rows Y0..Y1), t [k,2,H,W] targets: best masked correlation over shifts, [n][k]"""
    n = len(G); T = t[:, :, Y0 - 24:Y1] if Y0 >= 24 else t; size = (256, 256); f = face[:, :, Y0:Y1]
    tf = torch.fft.rfft2(T, size); t2 = torch.fft.rfft2((T ** 2).sum(1), size); oy = Y0 - (Y0 - 24); out = []
    for c in range(0, n, 48):
        g = G[c:c + 48] * f; m = (M[c:c + 48] * f)[:, 0]; e = (g * g).sum((1, 2, 3)).clamp(min=1e-9)
        gf = torch.fft.rfft2(g, size).conj(); mf = torch.fft.rfft2(m, size).conj(); r = []
        for k in range(len(T)):
            num = torch.fft.irfft2((gf * tf[k][None]).sum(1), size); den = torch.fft.irfft2(mf * t2[k][None], size).clamp(min=1e-6)
            q = num / (den * e[:, None, None]).sqrt()
            ys = torch.arange(oy - RY, oy + RY + 1, device=D) % 256; xs = torch.arange(-RX, RX + 1, device=D) % 256
            r.append(q[:, ys][:, :, xs].amax((1, 2)))
        out.append(torch.stack(r, 1))
    return torch.cat(out)
if __name__ == '__main__':
    dec = list(pickle.load(open(OUT + f'st_scores{SUF}.pkl', 'rb'))) if 'all' in sys.argv else pickle.load(open(OUT + f'todo_widen{SUF}.pkl', 'rb')); by = {}; res = {}
    for i in dec: by.setdefault(E[i]['card'], []).append(i)
    t0 = time.time()
    for id_, I in by.items():
        G, M = atlas(id_)
        for i in I:
            f = E[i]['fr']; s = [x for x in f if x[0] >= .8] or f[-1:]; s = [s[k] for k in sorted({int(round(q * (len(s) - 1))) for q in (.1, .35, .65, .9)})]
            fr = torch.from_numpy(np.stack([frames[k] for _, k in s])).to(D).permute(0, 3, 1, 2).float(); res[i] = face_search(G, M, target(fr)[0]).half().cpu().numpy()
        print(id_, len(I), round(time.time() - t0, 1), flush=True)
    print(round((time.time() - t0) / len(dec), 3), 's/line'); pickle.dump(res, open(OUT + f'st_widen_all{SUF}.pkl' if 'all' in sys.argv else OUT + f'st_widen{SUF}.pkl', 'wb'))
