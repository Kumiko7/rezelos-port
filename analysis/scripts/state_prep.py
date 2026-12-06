import os
"""State matcher test (docs/notes/match-algorithms.md): the entries, the render job and the recording frames.
state_prep.py  -> E:/.../match_test/st_entries.json, st_frames.npy, viewer/public/data/md_S.json (run.mjs detect matchdump=md_S.json)"""
import json, re, collections, numpy as np, cv2
OUT = os.environ.get('MATCH_TEST', 'archive/match_test').rstrip('/\\') + '/'
J = lambda p: json.load(open(p, encoding='utf8')); models = J('viewer/public/live2d/index.json')
RT = [0.1, 0.3, 0.5, 0.8, 1.1, 1.5, 2.0, 2.6, 3.4, 4.5]
E = []
for n in ('mcache_cal', 'mcache_cross0', 'mcache_cross1'):
    for e in J(f'viewer/public/data/{n}.json'):
        if e['card'] in models and not e['video'].endswith('_x5'): E.append({**e, 'set': e.get('set') or n[7:], 'grp': n[7:]})
L = {x['scenario_id']: x for x in J('archive/calibration/annotated/cal_faces.json')}
for s, f in (('3054', 'ch003_s3054.json'), ('3033', 'ch003_s3033.json')):
    led = {8, 10, 11, 12, 32, 35, 37, 39, 52, 56, 58, 73, 95, 99, 108, 109, 111, 124, 126, 127, 128}
    for x in J(f'archive/rebuild/annotated/{f}'):
        t = x['_src'].get('t'); v = x['_src'].get('video')
        if t is None or not v: continue
        ends = {round(l['t'], 2): l['end'] for l in J(f'viewer/public/data/reference/{v}.json')['lines']} if (v,) not in globals().setdefault('_c', {}) else _c[(v,)]
        _c[(v,)] = ends; c = 'ledhal01' if s == '3054' and x['scenario_id'] in led else x['character']
        if c in models and x['bg_picture'].startswith('adv_bg'): E.append(dict(key=f'{v}|{t}', video=v, t=t, end=ends.get(round(t, 2)), card=c, bg=x['bg_picture'], sid=x['scenario_id'], set=s, grp='fresh', man=x['character'], man_motion=x['motion'], text=x['msg_text'], side='sb'))
G = [round(.1 * k, 1) for k in range(25)] + [2.8, 3.2, 4.0, 5.0]; jobs = []; tot = 0
for i in sorted({e['card'] for e in E}):
    s = lambda p: [a.replace(f'ac_{i}_', '') for a in models[i] if p in a]
    acts = s('_act_'); base = [a for a in acts if not a.endswith('_w')]; loops = [a for a in acts if a.endswith('_w')]
    F = [f for f in s('_face_') if not re.match('face_(talk|cheek|option|normal_w)', f)]; fb = [f for f in F if not f.endswith('_w')]; fw = [f for f in F if f.endswith('_w') and f[:-2] not in fb]
    P = [[a, g, {}] for a in base for g in G] + [[a, round(.5 * k, 1) if a != 'act_normal_w' else round(.25 * k, 2), {}] for a in loops for k in range(16 if a == 'act_normal_w' else 8)]
    if 'act_normal_w' in loops: P += [['act_normal_w', g, {}, f] for f in fb + fw for g in (1.0, 2.5, 4.0)]
    jobs.append({'name': 'S_' + i, 'id': i, 'bgs': ['nop'], 'poses': P}); tot += len(P)
json.dump(jobs, open('viewer/public/data/md_S.json', 'w')); json.dump(jobs, open(OUT + 'md_S.json', 'w')); print(len(jobs), 'models', tot, 'poses')
want = collections.defaultdict(lambda: collections.defaultdict(list)); n = 0
for e in E:
    e['fr'] = []
    for r in RT:
        if e['end'] is not None and r > e['end'] - e['t'] - .1 and e['fr']: continue
        e['fr'].append([r, n]); want[e['video']][int((e['t'] + r) * 30 + 1e-6)].append(n); n += 1
print(len(E), 'entries', n, 'frames', collections.Counter(e['set'] for e in E), flush=True)
arr = np.lib.format.open_memmap(OUT + 'st_frames.npy', mode='w+', dtype=np.uint8, shape=(n, 208, 164, 3))
for v, w in want.items():
    cap = cv2.VideoCapture(f'archive/recordings/{v}.mp4'); i = 0; hit = 0
    gap = sorted(w)
    while i <= gap[-1]:
        if not cap.grab(): break
        if i in w:
            c = cv2.resize(cap.retrieve()[1][:, 552:1366], (407, 540), interpolation=cv2.INTER_AREA)[80:496, 40:368, ::-1]
            c = cv2.resize(c, (164, 208), interpolation=cv2.INTER_AREA)
            for k in w[i]: arr[k] = c; hit += 1
        i += 1
    print(v, hit, sum(map(len, w.values())), flush=True)
json.dump(E, open(OUT + 'st_entries.json', 'w', encoding='utf8'), ensure_ascii=False)
