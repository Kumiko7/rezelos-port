"""(usage: motion_eval_runs.py archive/detect)  Old vs new renderer settings on the D6 evaluation set (motion_run.js set mode, per-moment scores km).
Runs: old (straight-line motions, old framing, small renders), new at the x5 offset +0.8 (full set), and new at +0.5 /
+1.1 (straightbet sightings only; their x1 sightings are taken from the new full run). Each sighting is decided on its
first 8 moments (production). Per run, at matched coverage (per speed, the lead reaching the share on the tuning half
cross0): agreement of both-confident pairs on cross0 and the held-out cross1, and real-client truth (x1: calibration
captures and mlong_x1; x5: mlong_x5); also at the production leads (x1 0.015, x5 0.01) and with no threshold."""
import glob, json, os, sys, collections

D = sys.argv[1]
NONE = {'carry', 'idle', 'loop'}
cls = lambda h: 'none' if h in NONE else h
sp = lambda e: 5 if e['video'].startswith('sb_') or e['video'].endswith('_x5') else 1


def load(name):
    return [e for p in sorted(glob.glob(os.path.join(D, f'{name}.shard*.json'))) if not p.endswith('.timing.json')
            for e in json.load(open(p, encoding='utf-8'))['entries'] if e.get('v')]


def decide(e, n=8):
    km = e['v']['v0']['km']
    hyps = {h: sum(pm[:n]) / len(pm[:n]) for h, pm in km.items() if pm[:n]}
    order = sorted(hyps.items(), key=lambda kv: -kv[1])
    best = order[0][0]
    other = next((x for k, x in order[1:] if cls(k) != cls(best)), -2)
    return cls(best), order[0][1] - other


key = lambda e: (e['set'], e['file'], e['sid'], e['video'], round(e['t'], 3))
runs = {}
old, new = load('mtraj_old'), load('mtraj_new')
if old:
    runs['old @0.8'] = old
if new:
    runs['new @0.8'] = new
for o in ('0.5', '1.1'):
    part = load(f'mtraj_new_o{o}')
    if part and new:
        got = {key(e) for e in part}
        runs[f'new @{o}'] = part + [e for e in new if key(e) not in got and sp(e) == 1]

truth_x1 = lambda e: e.get('truth') and e['set'] != 'mlong_x5'
truth_x5 = lambda e: e.get('set') == 'mlong_x5'


def pairs(E, Dc, half):
    P = collections.defaultdict(dict)
    for e in E:
        if e.get('set') == half:
            P[(e['file'], e['sid'])][e['side']] = Dc[id(e)]
    return [p for p in P.values() if len(p) == 2]


def row(E, Dc, th):
    out = []
    for half in ('cross0', 'cross1'):
        P = pairs(E, Dc, half)
        c = [p for p in P if p['kr'][1] >= th[1] and p['sb'][1] >= th[5]]
        out.append(f'{half} {sum(p["kr"][0] == p["sb"][0] for p in c)}/{len(c)}')
    for name, pick in (('x1', truth_x1), ('x5', truth_x5)):
        T = [e for e in E if pick(e)]
        c = [e for e in T if Dc[id(e)][1] >= th[sp(e)]]
        out.append(f"{name} {sum(Dc[id(e)][0] == cls(e['truth']) for e in c)}/{len(c)} of {len(T)}")
    return ' | '.join(out)


for name, E in runs.items():
    Dc = {id(e): decide(e) for e in E}
    print(f'== {name}: {len(E)} sightings')
    for cov in (0.4, 0.5, 0.6, 0.7):
        th = {}
        for s in (1, 5):
            L = sorted((Dc[id(e)][1] for e in E if e.get('set') == 'cross0' and sp(e) == s), reverse=True)
            th[s] = L[min(len(L) - 1, int(cov * len(L)))]
        print(f'  cov {cov:.1f} (lead x1 {th[1]:.4f} x5 {th[5]:.4f}): ' + row(E, Dc, th))
    print('  production leads (0.015 / 0.01): ' + row(E, Dc, {1: 0.015, 5: 0.01}))
    print('  no threshold:                    ' + row(E, Dc, {1: -9, 5: -9}))
