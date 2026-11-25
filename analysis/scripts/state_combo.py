"""State matcher test, third pass: every act x face-layer combination at its settled pose (md_X job), face at its own position
(state_widen.face_search) and the whole card at the line's shift (the body's act). Scores every entry, so that false accepts
can be counted. Writes st_combo.pkl: entry -> {'F': [pose][frame] face, 'B': [pose][frame] card}."""
import json, time, pickle, numpy as np, torch
import state_match
from state_match import *
from state_widen import face_search
jx = {j['id']: j for j in J(OUT + f'md_X{SUF}.json')}
if __name__ == '__main__':
    R = pickle.load(open(OUT + f'st_scores{SUF}.pkl', 'rb')); by = {}; res = {}; t0 = time.time(); n = 0
    for i in R: by.setdefault(E[i]['card'], []).append(i)
    keep = dict(state_match.jobs)
    for id_, I in by.items():
        if id_ not in jx: continue
        state_match.jobs[id_] = jx[id_]; G, M = atlas(id_, 'X'); state_match.jobs[id_] = keep[id_]
        for i in I:
            f = E[i]['fr']; s = [x for x in f if x[0] >= .8] or f[-1:]; s = [s[k] for k in sorted({int(round(q * (len(s) - 1))) for q in (.1, .35, .65, .9)})]
            fr = torch.from_numpy(np.stack([frames[k] for _, k in s])).to(D).permute(0, 3, 1, 2).float(); t = target(fr)[0]
            dy, dx = R[i]['shift']; tr = torch.roll(t, (-dy, -dx), (2, 3))[:, :, Y0:Y1]
            res[i] = dict(F=face_search(G, M, t).half().cpu().numpy(), B=torch.stack([score(G, M, q)[0] for q in tr], 1).half().cpu().numpy()); n += 1
        print(id_, len(I), len(G), f'{(time.time() - t0) / n:.3f} s/line', flush=True); del G, M; torch.cuda.empty_cache()
    pickle.dump(res, open(OUT + f'st_combo{SUF}.pkl', 'wb'))
