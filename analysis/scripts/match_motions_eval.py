import os
"""Decisions of the motion matchers (match_motions.py, wd-eva02) against the calibration truth, the manual data and D6."""
import json, pickle, re, os, numpy as np, collections
OUT = os.environ.get('MATCH_TEST', 'archive/match_test').rstrip('/\\') + '/'
J = lambda p: json.load(open(p, encoding='utf8')); lines = J(OUT + 'lines.json'); M = pickle.load(open(OUT + '' + os.environ.get('MS', 'motion_scores3.pkl') + '', 'rb'))
METR = ['ncc', 'ncc_fg', 'ncc_disc', 'gmsd_rect', 'gmsd_fg', 'gms_fg', 'gms_disc', 'grad_fg', 'grad_disc', 'rob_fg', 'rob_disc', 'gms_disc_nui', 'rob_disc_nui', 'gradface', 'comb', 'gmsd_face', 'gmsd_face_nui', 'gmsd_blur', 'ssim_face', 'gmsd_disc']
WF = np.load(OUT + 'wd_frames.npy', mmap_mode='r'); JC = {(j['bgs'][0], j['id']): j for j in J('viewer/public/data/md_C.json')}; WC = {}
def act(m, card):
    for p in (m or '').split('\n'):
        for q in p.split(','):
            k = re.match(rf'ac_{card}_(act_.+)', q.strip().lower())
            if k: return k.group(1)
def eff():
    prev, last = {}, {}
    for i, l in enumerate(lines):
        p = last.get(l['video']); a = act(l['man_motion'], l['man']) if '\n' not in l['man'] else None
        if p and p[0] == l['man']: prev[i] = p[1]; last[l['video']] = (l['man'], a or p[1])
        else: last[l['video']] = (l['man'], a)
    return prev
PREV = eff()
def wdmodel(bg, id_):
    if (bg, id_) not in WC:
        d = np.load(OUT + f'wd_C_{id_}_{bg}.npz'); z = d['z'].astype(np.float32); P = [JC[bg, id_]['poses'][k] for k in d['k']]
        # tags that differ over this card's poses, scaled by their spread there
        keep = z.std(0) > .4; mu, sd = z[:, keep].mean(0), z[:, keep].std(0) + .3; q = (z[:, keep] - mu) / sd; q /= np.linalg.norm(q, axis=1, keepdims=True)
        WC[bg, id_] = (q, P, keep, mu, sd)
    return WC[bg, id_]
def hyps(i, name, faces=True):
    e = M[i]; l = lines[i]; prev = PREV.get(i); h = {}
    if name.startswith('wd'):
        q, P, keep, mu, sd = wdmodel(l['bg'], l['man']); sl = [s for s in l['slots'] if s[0] is not None]
        f = np.stack([WF[s[1]].astype(np.float32)[keep] for s in sl]); f = (f - mu) / sd; f /= np.linalg.norm(f, axis=1, keepdims=True); c = f @ q.T
        early = np.array([s[0] < 2.2 for s in sl])
        for k, p in enumerate(P):
            if len(p) > 3: h[p[3]] = c[:, k].mean(); continue
            if p[0].endswith('_w'): h[p[0]] = max(h.get(p[0], -9), c[:, k].mean()); continue
            if p[1] == 1.0:
                k4 = [x for x, r in enumerate(P) if r[0] == p[0] and r[1] == 4.0 and len(r) < 4][0]
                h[p[0]] = np.where(early, c[:, k], c[:, k4]).mean()
                if p[0] == prev: h['carry'] = c[:, k4].mean()
        w = h
    else:
        m = METR.index(name)
        for k, a in enumerate(e['acts']): h[a] = e['S'][m][k].mean()
        if prev in e['acts']: h['carry'] = e['H'][m][e['acts'].index(prev)].mean()
        for k, a in enumerate(e['loops']): h[a] = e['L'][m][8 * k:8 * k + 8].mean(1).max()
        for k, a in enumerate(e['faces']): h[a] = e['F'][m][k].mean()
    if not faces: h = {k: v for k, v in h.items() if not k.startswith('face_') and (not k.endswith('_w') or k == 'act_normal_w')}
    h['none'] = max(h.pop('act_normal_w', -9), h.pop('carry', -9))
    return h
def decide(i, name, faces=True):
    h = hyps(i, name, faces)
    if '+' in name: pass
    o = sorted(h.items(), key=lambda x: -x[1]); return o[0][0], o[0][1] - o[1][1], o
def fused(i, parts, faces=True):
    hs = [hyps(i, p, faces) for p in parts]; h = {}
    for k in hs[0]:
        h[k] = sum((x[k] - np.median(list(x.values()))) / (np.std(list(x.values())) + 1e-6) for x in hs)
    o = sorted(h.items(), key=lambda x: -x[1]); return o[0][0], (o[0][1] - o[1][1]) / len(parts), o
ALL = METR + ['wd']; FUS = {'ncc+gms': ['ncc', 'gms_disc_nui'], 'gmsd+rob': ['gmsd_fg', 'rob_disc_nui'], 'gmsd+face': ['gmsd_fg', 'gmsd_face'], 'gmsd+ssim': ['gmsd_fg', 'ssim_face'], 'ssim+gradface': ['ssim_face', 'gradface'], 'wd+gms': ['wd', 'gms_disc_nui'], 'wd+ncc': ['wd', 'ncc'], 'wd+gmsd+rob+grad': ['wd', 'gmsd_fg', 'rob_disc_nui', 'grad_disc']}
def dec(i, name, faces=True): return fused(i, FUS[name], faces) if name in FUS else decide(i, name, faces)
def run(title, I, truth, base=None, faces=True):
    print('==', title, len(I))
    for name in (['D6'] if base else []) + ALL + list(FUS):
        d = {i: base[i] if name == 'D6' else dec(i, name, faces) for i in I}
        ok = np.array([d[i][0] == truth[i] for i in I]); mg = np.array([d[i][1] for i in I]); s = np.argsort(-mg); c = np.cumsum(ok[s]) / np.arange(1, len(I) + 1)
        cov = lambda q: max([k + 1 for k in range(len(I)) if c[k] >= q], default=0) / len(I)
        auc = np.mean(mg[ok][:, None] > mg[~ok][None]) if ok.any() and (~ok).any() else 1
        print(f'{name:17s} top1 {ok.mean():.3f} cov@95 {cov(.95):.2f} cov@99 {cov(.99):.2f} auc {auc:.2f}')
if __name__ == '__main__':
    truth = {i: act(lines[i]['man_motion'], lines[i]['man']) or 'none' for i in M}
    cal = [i for i in M if lines[i]['sec'].startswith('cl_')]
    run('calibration', cal, truth); 
    for s in ('3011', '3046'):
        I = [i for i in M if lines[i]['sec'] == s and len(M[i]['g']) >= 2 and lines[i]['d6']]
        b = {i: ('none' if lines[i]['d6']['best'] in ('carry', 'idle', 'loop') else lines[i]['d6']['best'], lines[i]['d6']['lead']) for i in I}
        same = [i for i in I if (lines[i]['raw'] or '-').split('_')[0] == lines[i]['man'].split('_')[0]]
        run(s + ' vs D6-derived data', [i for i in same if not lines[i]['ov']], truth, b)
