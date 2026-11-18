"""(usage: motion_offset_refit.py archive/detect <base run> <kr run>...)  Refit the くりあ motion offset under given renderer
settings: each <kr run> is a motion_run.js set run on mtraj_kronly.json (the くりあ sightings of the cross halves) at one
?offkr=; <base run> is the full evaluation run with the same settings, whose straightbet sightings (x5 +0.8) are the
other side of every pair, and whose own くりあ sightings stand for the default offset (-0.3). Each sighting is decided on
its first 8 moments. Per offset, on cross0 (tuning) and cross1 (held-out): agreement of the two sightings on every
line, at matched coverage (the くりあ lead reaching a share of cross0's くりあ sightings; straightbet at 0.01), and at
the production leads (くりあ 0.015, straightbet 0.01)."""
import glob, json, os, sys, collections

D = sys.argv[1]
NONE = {'carry', 'idle', 'loop'}
cls = lambda h: 'none' if h in NONE else h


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


base = load(sys.argv[2])
sb = {(e['set'], e['file'], e['sid']): decide(e) for e in base if e.get('side') == 'sb'}
runs = {f'{sys.argv[2]} (-0.3)': [e for e in base if e.get('side') == 'kr']}
for name in sys.argv[3:]:
    runs[name] = load(name)


def row(K, th_kr, th_sb=0.01):
    out = []
    for half in ('cross0', 'cross1'):
        P = [(d, sb[k]) for k, d in K.items() if k[0] == half and k in sb]
        c = [(a, b) for a, b in P if a[1] >= th_kr and b[1] >= th_sb]
        n_kr = sum(1 for a, _ in P if a[1] >= th_kr)
        out.append(f'{half} {sum(a[0] == b[0] for a, b in c)}/{len(c)} (kr cov {n_kr / max(1, len(P)):.2f})')
    return ' | '.join(out)


for name, E in runs.items():
    K = {(e['set'], e['file'], e['sid']): decide(e) for e in E}
    print(f'== {name}: {len(K)} くりあ sightings')
    print('  every line:             ' + row(K, -9, -9))
    for cov in (0.4, 0.5, 0.6, 0.7):
        L = sorted((d[1] for k, d in K.items() if k[0] == 'cross0'), reverse=True)
        th = L[min(len(L) - 1, int(cov * len(L)))]
        print(f'  cov {cov:.1f} (kr lead {th:.4f}): ' + row(K, th))
    print('  production (0.015/0.01): ' + row(K, 0.015))
