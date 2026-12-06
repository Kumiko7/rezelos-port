import os
"""Matcher experiment (docs/notes/match-algorithms.md): recording crops for the test lines, at the dump's scale.
Writes archive/match_test/{frames.npy,lines.json}: one row per line, frames at t+1.0 (the card detector's)
and at t + g - offset for the motion grid g."""
import json, subprocess, sys, collections, numpy as np, cv2
OUT = os.environ.get('MATCH_TEST', 'archive/match_test').rstrip('/\\') + '/'
G = [0.2, 0.4, 0.6, 0.8, 1.0, 1.3, 1.6, 2.0, 2.5, 3.2, 4.0, 5.0]
J = lambda p: json.load(open(p, encoding='utf8'))
models = J('viewer/public/live2d/index.json')
git = lambda rev, p: json.loads(subprocess.run(['git', 'show', f'{rev}:{p}'], capture_output=True).stdout)
def ends(v):
    return {round(l['t'], 2): l['end'] for l in J(f'viewer/public/data/reference/{v}.json')['lines']}
lines = []
ov = {(e['section'], e['video'], round(e['t'], 2)): e for e in J('analysis/overrides/lines.json')['lines']}
for s in ('3011', '3046'):
    f = f'ch003_s{s}.json'
    C = {round(r['t'], 2): r for r in J('archive/detect/cards_ch3.json')[f] if r.get('t')}
    D = {round(q['t'], 2): q for r in J('archive/detect/motions_ch3.json')[f] for q in r.get('sightings', [])}
    auto = {(x['_src']['video'], round(x['_src']['t'], 2)): x for x in git('f366dbb', f'archive/rebuild/annotated/{f}') if x['_src'].get('t') is not None}
    prev = {}
    for x in J(f'archive/rebuild/annotated/{f}'):
        src = x['_src']
        if src.get('t') is None: continue
        k = round(src['t'], 2); v = src['video']; a = auto.get((v, k)); e = ov.get((f, v, k)); c = C.get(k); d = D.get(k)
        on = prev.get(v) != x['character']; prev[v] = x['character']
        lines.append(dict(sec=s, id=x['scenario_id'], video=v, t=src['t'], end=ends(v).get(k), off=0.0 if on else -0.3, on=on, bg=x['bg_picture'],
          speaker=x['msg_character'], text=x['msg_text'], man=x['character'], man_motion=x['motion'], auto=a and a['character'], auto_motion=a and a['motion'],
          ov=sorted(e['set']) if e else [], raw=c and c['card'], raw_score=c and c.get('card_score'), raw_runner=c and c.get('runner_up'),
          d6=d and {'best': d['v']['v0']['best'], 'lead': d['v']['v0']['lead'], 'hyps': d['v']['v0']['hyps']}))
for cap, cal in (('cl_cal_motions', 'cal_motions'), ('cl_mlong_x1', 'cal_mlong')):
    L = {x['scenario_id']: x for x in J(f'archive/calibration/annotated/{cal}.json')}
    for r in J(f'archive/calibration/reference/{cap}.json')['lines']:
        x = L.get(r.get('scenario_id') or r.get('id'))
        if not x: continue
        lines.append(dict(sec=cap, id=x['scenario_id'], video=cap, t=r['t'], end=r['end'], off=0.4, on=False, bg=x['bg_picture'], speaker='', text='',
          man=x['character'], man_motion=x['motion'], auto=None, auto_motion=None, ov=[], raw=None, raw_score=None, raw_runner=None, d6=None))
want = collections.defaultdict(lambda: collections.defaultdict(list))   # video -> frame index -> [(line, slot)]
n = 0
for i, l in enumerate(lines):
    l['slots'] = []
    for g in [None] + G:
        r = l['t'] + 1.0 if g is None else l['t'] + g - l['off']
        if g is not None and (r < l['t'] - 0.02 or (l['end'] is not None and r > l['end'] - 0.1)): continue
        l['slots'].append([g, n]); want[l['video']][int(r * 30 + 1e-6)].append(n); n += 1
print(len(lines), 'lines', n, 'frames', flush=True)
arr = np.lib.format.open_memmap(OUT + 'frames.npy', mode='w+', dtype=np.uint8, shape=(n, 416, 328, 3))
for v, w in want.items():
    cap = cv2.VideoCapture(f'archive/recordings/{v}.mp4'); last = max(w); i = 0; hit = 0
    while i <= last:
        if not cap.grab(): break
        if i in w:
            _, f = cap.retrieve()
            c = cv2.resize(f[:, 552:1366], (407, 540), interpolation=cv2.INTER_AREA)[80:496, 40:368, ::-1]
            for k in w[i]: arr[k] = c; hit += 1
        i += 1
    print(v, cap.get(5), hit, sum(map(len, w.values())), flush=True)
json.dump(lines, open(OUT + 'lines.json', 'w', encoding='utf8'), ensure_ascii=False)
