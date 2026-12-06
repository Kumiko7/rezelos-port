import os
"""Decisions from state_match.py's scores: trajectories (act from its start, held loop, face on the idle body), state and act labels,
real-client truth, cross-recording agreement (くりあ / straightbet) against D6's own sightings."""
import json, os, pickle, re, sys, collections, numpy as np
OUT = os.environ.get('MATCH_TEST', 'archive/match_test').rstrip('/\\') + '/'; SUF = os.environ.get('SUF', '')
J = lambda p: json.load(open(p, encoding='utf8')); E = J(OUT + f'st_entries{SUF}.json'); R = pickle.load(open(OUT + os.environ.get('ST', f'st_scores{SUF}.pkl'), 'rb'))
PO = {j['id']: j['poses'] for j in J(OUT + f'md_S{SUF}.json')}; IX = {}
for c, P in PO.items():
    d = collections.defaultdict(dict)
    for k, p in enumerate(P): d[('F' if len(p) > 3 else 'L' if p[0].endswith('_w') else 'A', p[3] if len(p) > 3 else p[0])][p[1]] = k
    IX[c] = {h: (np.array(sorted(v)), np.array([v[g] for g in sorted(v)])) for h, v in d.items()}
off = lambda e: 0.4 if e['video'].startswith('cl_') else -0.3
TAU = np.round(np.arange(-.5, .81, .1), 1)
def tm(v, trim):                                   # mean over frames without the worst share (blinks)
    v = np.sort(v, -1); n = v.shape[-1]; return v[..., int(n * trim):].mean(-1)
def mets(S, m):
    if isinstance(m, int): return S[m]
    return sum(w * S[k] for k, w in m)
def hyps(i, m=((0, 1.), (1, 1.)), trim=.2):
    e = E[i]; S = mets(R[i]['S'].astype(np.float32), m)
    if ME is not None and 'Sm' in R[i]: S = np.maximum(S, mets(R[i]['Sm'].astype(np.float32), m) - ME)      # the mouth may be open in any pose (lip-sync)
    r_ = 0; r = np.array([x[0] for x in e['fr']]); h = {}
    for (kind, n), (g, ix) in IX[e['card']].items():
        if kind == 'A':
            best = (-9, 0)
            for t in TAU:
                q = np.abs(np.clip(r + off(e) + t, 0, 5)[:, None] - g[None]).argmin(1); v = tm(S[ix[q], np.arange(len(r))], trim) - TP * abs(t)
                if v > best[0]: best = (float(v), t)
            h[('A', n)] = best
        elif kind == 'L' and COH:                   # a loop runs at its own speed from an unknown phase
            du = dur(e['card'], n); sp = g[1] - g[0] if len(g) > 1 else .5; best = -9
            for p0 in np.arange(0, min(du, 4), sp):
                q = np.abs(((p0 + r) % du)[:, None] - g[None]).argmin(1); best = max(best, float(tm(S[ix[q], np.arange(len(r))], trim)))
            h[(kind, n)] = (best - LP, 0)
        else: h[(kind, n)] = (float(tm(S[ix].max(0), trim)) - (LP if kind == 'L' else FP), 0)
    return h
TP, LP, FP = 0.0, 0.0, 0.0
ME = float(os.environ['ME']) if os.environ.get('ME') else None
st = lambda n: re.sub(r'^(act|face)_', '', n).replace('_w', '')
EQ = {}
def eq(card):                                      # states whose settled pictures coincide (measured on the atlas itself)
    if card not in EQ:
        import torch, state_match as sm
        G, M = sm.atlas(card); f = sm.face[:, :, 30:192]; rep = {}
        for (k, n), (g, ix) in IX[card].items(): rep.setdefault(st(n), ix[-1] if k == 'A' else ix[len(ix) // 4])
        ns = list(rep); K = [int(rep[n]) for n in ns]; g = (G[K] * f).reshape(len(K), -1); g = g / g.norm(dim=1, keepdim=True); c = (g @ g.T).cpu().numpy()
        EQ[card] = {(a, b): float(c[i, j]) for i, a in enumerate(ns) for j, b in enumerate(ns)}; del G, M; torch.cuda.empty_cache()
    return EQ[card]
def same(card, a, b, th=.9): return a == b or eq(card).get((a, b), 0) > th
def decide(i, **kw):
    """state, its lead over the best state that looks different, label (act name or none), fit"""
    h = hyps(i, **kw); s = {}
    for (k, n), v in h.items():
        if v[0] > s.get(st(n), (-9,))[0]: s[st(n)] = (v[0], k, n, v[1])
    o = sorted(s.items(), key=lambda x: -x[1][0]); a = o[0]; c = E[i]['card']
    lead = a[1][0] - next((x[1][0] for x in o[1:] if not same(c, a[0], x[0])), a[1][0] - 1)
    # act label: among the acts of the state's look-alikes and itself, against the held / face reading of the same state
    al = sorted(((v[0], n) for (k, n), v in h.items() if k == 'A'), reverse=True); nl = max(v[0] for (k, n), v in h.items() if k != 'A') if any(k != 'A' for k, _ in h) else -9
    lab = al[0][1] if al and al[0][0] > nl + AB else 'none'
    return dict(state=a[0], lead=lead, fit=a[1][0], label=lab, kind=a[1][1], llead=abs((al[0][0] if al else -9) - nl) if lab == 'none' else min(al[0][0] - nl, al[0][0] - (al[1][0] if len(al) > 1 else -9)))
AB = 0.0
COH = os.environ.get('COH', '1') == '1'; _D = {}
def dur(c, n):
    if (c, n) not in _D: _D[c, n] = max(.5, J(f'viewer/public/live2d/{c.split(chr(126))[0]}/motions/AC_{c.split(chr(126))[0]}_{n}.motion3.json')['Meta']['Duration'])
    return _D[c, n]
def pairs(g):
    d = collections.defaultdict(dict)
    for i, e in enumerate(E):
        if e['grp'] == g and i in R: d[e['file'], e['sid']][e['side']] = i
    return [(v['kr'], v['sb']) for v in d.values() if len(v) == 2]
def cross(g, **kw):
    P = pairs(g); D = {i: decide(i, **kw) for p in P for i in p}; n = len(P)
    ex = np.array([D[a]['state'] == D[b]['state'] for a, b in P]); sq = np.array([same(E[a]['card'], D[a]['state'], D[b]['state']) for a, b in P]); lb = np.array([D[a]['label'] == D[b]['label'] for a, b in P])
    cf = np.array([min(D[a]['lead'], D[b]['lead']) for a, b in P]); ft = np.array([min(D[a]['fit'], D[b]['fit']) for a, b in P])
    return n, ex, sq, lb, cf, ft, D, P
def cal(**kw):
    I = [i for i, e in enumerate(E) if e['grp'] == 'cal' and i in R]; ok, oks = [], []
    for i in I:
        d = decide(i, **kw); t = E[i]['truth']
        tl = t if t and t.startswith('act_') else 'none'; ok.append(d['label'] == tl)
        if tl != 'none': oks.append(same(E[i]['card'], d['state'], st(tl)))
    return f'label {sum(ok)}/{len(ok)} state {sum(oks)}/{len(oks)}'
if __name__ == '__main__':
    d6 = J('archive/detect/motions_ch01.json'); V = {}
    for f, L in d6.items():
        for l in L:
            for s in l.get('sightings', []): V[s['video'], round(s['t'], 2)] = s['v']['v0']
    for g in ('cross0', 'cross1'):
        P = pairs(g); a = [(V.get((E[x]['video'], round(E[x]['t'], 2))), V.get((E[y]['video'], round(E[y]['t'], 2))), E[x]['card']) for x, y in P]; a = [q for q in a if q[0] and q[1]]
        nn = lambda b: 'none' if b in ('carry', 'idle', 'loop') else b
        ok = [nn(x['best']) == nn(y['best']) for x, y, _ in a]; cf = [min(x['lead'], y['lead']) >= .015 for x, y, _ in a]; eqv = [nn(x['best']) == nn(y['best']) or ('none' not in (nn(x['best']), nn(y['best'])) and same(c, st(x['best']), st(y['best']))) for x, y, c in a]
        print('D6 today', g, f'label {sum(ok)}/{len(ok)} look-alikes merged {sum(eqv)}; both lead>=.015: {sum(o for o, c in zip(ok, cf) if c)}/{sum(cf)}', collections.Counter(nn(x['best']) for q in a for x in q[:2]).most_common(4))
    for name, m in (('gc', 0), ('gcf', 1), ('gmsd', 2), ('gmsdf', 3), ('gc+gcf', ((0, 1.), (1, 1.))), ('gc+gmsd', ((0, 1.), (2, 1.))), ('gmsd+gmsdf', ((2, 1.), (3, 1.))), ('all', ((0, 1.), (1, 1.), (2, 2.), (3, 2.)))):
        out = [cal(m=m)]
        for g in ('cross0',):
            n, ex, sq, lb, cf, ft, D, P = cross(g, m=m); s = np.argsort(-cf); c = np.cumsum(sq[s]) / np.arange(1, n + 1)
            out.append(f'{g} state {ex.sum()} look-alike {sq.sum()} label {lb.sum()} of {n}; cov@97% {max([k + 1 for k in range(n) if c[k] >= .97], default=0) / n:.2f} fit med {np.median(ft):.3f}')
        print(f'{name:11s}', ' | '.join(out), flush=True)
