import os
"""Evaluation of match_cards2.py (in-line frames, light calibrated, shift search) and wd-eva02 (match_wd.py)."""
import json, re, os, numpy as np
OUT = os.environ.get('MATCH_TEST', 'archive/match_test').rstrip('/\\') + '/'
J = lambda p: json.load(open(p, encoding='utf8'))
lines = J(OUT + 'lines.json'); ids = [j['id'] for j in J(OUT + 'md_A.json') if j['id']] + ['']
Z = np.load(OUT + 'cards2.npz'); METR = ['ncc_rect', 'ncc_fg', 'gmsd_rect', 'gms_fg', 'ssim_fg', 'grad_fg', 'rob_fg', 'gradb_fg', 'ncc+gradb']
fam = lambda i: re.split(r'[_0-9]', i)[0]
WF = np.load(OUT + 'wd_frames.npy', mmap_mode='r'); WC = {}
for b in ('adv_bg159a_prison', 'adv_bg154a_prison', 'adv_bg155a_prison', 'adv_bg158a_prison'):
    d = np.load(OUT + f'wd_cards_{b}.npz'); z = np.concatenate([d['z'], d['bg']]).astype(np.float32); own = [o[0] for o in d['own']] + ['']
    keep = (z.max(0) > -2.5); mu, sd = z[:, keep].mean(0), z[:, keep].std(0) + .3
    q = (z[:, keep] - mu) / sd; q /= np.linalg.norm(q, axis=1, keepdims=True); WC[b] = (q, np.array([ids.index(o) for o in own]), keep, mu, sd)
def picks(l):
    ok = [k for k, s in enumerate(l['slots']) if s[0] is not None and s[0] >= .4] or [k for k, s in enumerate(l['slots']) if s[0] is not None]
    return sorted({ok[len(ok) // 4], ok[len(ok) // 2], ok[-1]})
def wd(i):
    l = lines[i]; q, own, keep, mu, sd = WC[l['bg']]; s = np.zeros(len(ids))
    for k in picks(l):
        f = (WF[l['slots'][k][1]].astype(np.float32)[keep] - mu) / sd; f /= np.linalg.norm(f); c = q @ f
        m = np.full(len(ids), -9.); np.maximum.at(m, own, c); s += m
    return s / len(picks(l))
def scores(i, name):
    """(model indices, scores) under a metric"""
    top = Z[f'{i}t']
    if name == 'wd open': return np.arange(len(ids)), wd(i)
    if name == 'wd top16': return top, wd(i)[top]
    if name in METR: return top, Z[str(i)][:, METR.index(name)].mean(0)
    parts = {'ncc_fg+gradb+ssim': ['ncc_fg', 'gradb_fg', 'ssim_fg'], 'ncc_fg+gradb+ssim+wd': ['ncc_fg', 'gradb_fg', 'ssim_fg', 'wd'], 'ncc_rect+ncc_fg+gradb': ['ncc_rect', 'ncc_fg', 'gradb_fg'], 'ncc_rect+wd': ['ncc_rect', 'wd'],'ncc+gradb+wd': ['ncc_fg', 'gradb_fg', 'wd']}[name]
    return top, sum(wd(i)[top] if p == 'wd' else Z[str(i)][:, METR.index(p)].mean(0) for p in parts) / len(parts)
def decide(i, name):
    t, s = scores(i, name); o = np.argsort(-s); return ids[t[o[0]]], s[o[0]] - s[o[1]], s[o[0]], [(ids[t[k]], round(float(s[k]), 3)) for k in o[:4]]
L = [i for i, l in enumerate(lines) if str(i) in Z.files and l['bg'] in WC and '\n' not in l['man']]
TRUTH = J(OUT + 'truth_fix.json') if os.path.exists(OUT + 'truth_fix.json') else {}
truth = lambda i: TRUTH.get(f"{lines[i]['sec']}:{lines[i]['id']}", lines[i]['man'])
SKIP = {k for k, v in TRUTH.items() if v is None}
L = [i for i in L if f"{lines[i]['sec']}:{lines[i]['id']}" not in SKIP]
ALL = METR + ['wd open', 'wd top16', 'ncc_rect+ncc_fg+gradb', 'ncc_fg+gradb+ssim', 'ncc_rect+wd', 'ncc+gradb+wd', 'ncc_fg+gradb+ssim+wd']
def rep(name, dec, I):
    out = []
    for sec in ('3011', '3046'):
        S = [i for i in I if lines[i]['sec'] == sec]; O = [i for i in S if 'character' in lines[i]['ov']]
        d = {i: dec(i) for i in S}; ok = np.array([d[i][0] == truth(i) for i in S]); mg = np.array([d[i][1] for i in S])
        s = np.argsort(-mg); c = np.cumsum(ok[s]) / np.arange(1, len(S) + 1); cov = lambda q: max([k + 1 for k in range(len(S)) if c[k] >= q], default=0) / len(S)
        auc = np.mean(mg[ok][:, None] > mg[~ok][None]) if ok.any() and (~ok).any() else 1
        out.append(f'{sec} n={len(S)} exact {ok.mean():.3f} fam {np.mean([fam(d[i][0]) == fam(truth(i)) for i in S]):.3f} ovr({len(O)}) {np.mean([d[i][0] == truth(i) for i in O]):.2f} cov95 {cov(.95):.2f} cov99 {cov(.99):.2f} auc {auc:.2f}')
    print(f'{name:22s}', ' | '.join(out))
if __name__ == '__main__':
    rep('raw detector', lambda i: (lines[i]['raw'] or '', (lines[i]['raw_score'] or 0) - (lines[i]['raw_runner'] or [0, 0])[1]), L)
    rep('auto published', lambda i: (lines[i]['auto'] or '', 0), L); rep('manual', lambda i: (lines[i]['man'], 0), L)
    for n in ALL: rep(n, lambda i: decide(i, n), L)
    print('stage-1 recall@16', np.mean([ids.index(truth(i)) in Z[f'{i}t'] for i in L if truth(i) in ids]))
