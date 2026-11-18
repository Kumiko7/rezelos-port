"""Act variants the motion matcher cannot tell apart (D6, 2026-11-18).

  motion_variants.py groups [--max 0.01]   archive/detect/motion_variants.shard*.json (run.mjs detect
        "motions=traj&variants=1&ss=1&ssres=0.5&smooth=high&out=motion_variants.json" --workers 4: every card's act
        chains rendered against each other at the production moments, in both sources' framing and offset) ->
        archive/detect/motion_groups.json {card: [[act, ...], ...]}: acts whose renders differ by at most --max
        (1 - v0 similarity, worst of the first 8 moments, worse of the two sources) from every other act of their group
        (complete linkage, so groups do not chain).
  motion_variants.py eval <set run>...      real-client truth (x1: calibration captures and mlong_x1; x5: mlong_x5) by
        lead, with acts compared as themselves and as their groups (a pick inside the truth's group counts as right:
        their renders differ by at most --max). Each sighting decided on its first 8 moments.

Why: on the D6 evaluation set (half-size renders) half the misses were a variant of the true act (Subaru odoroku2 /
odoroku, Emilia hohoemu / hohoemu03), and a twin that renders exactly alike holds every line showing either act at a
lead of 0, below any threshold.
"""
import glob, json, os, sys, collections

D = os.path.join(os.path.dirname(__file__), '..', '..', 'archive', 'detect')
NONE = {'carry', 'idle', 'loop'}


def arg(flag, default):
    return float(sys.argv[sys.argv.index(flag) + 1]) if flag in sys.argv else default


def load_variants():
    T = {}
    for p in sorted(glob.glob(os.path.join(D, 'motion_variants.shard*.json'))):
        if not p.endswith('.timing.json'):
            T.update(json.load(open(p, encoding='utf-8')))
    return T


def groups(T, tmax):
    out = {}
    for card, v in sorted(T.items()):
        acts = v['srcs']['kr']['acts']
        dist = {}
        for k in v['srcs']['kr']['sim']:
            dist[k] = max(1 - min(v['srcs'][s]['sim'][k][:8]) for s in v['srcs'] if k in v['srcs'][s]['sim'])
        near = lambda a, b: dist.get(f'{a}|{b}', dist.get(f'{b}|{a}', 9)) <= tmax
        # complete linkage, closest pairs first
        cl = [[a] for a in acts]
        for k in sorted(dist, key=dist.get):
            if dist[k] > tmax:
                break
            a, b = k.split('|')
            ga, gb = next(g for g in cl if a in g), next(g for g in cl if b in g)
            if ga is not gb and all(near(x, y) for x in ga for y in gb):
                ga.extend(gb)
                cl.remove(gb)
        multi = [sorted(g) for g in cl if len(g) > 1]
        if multi:
            out[card] = multi
    return out


def classer(G):
    """card -> hypothesis -> class: 'none' for carry / idle / loop, the group's first act for a grouped act."""
    def cls(card, h):
        if h in NONE:
            return 'none'
        for g in G.get(card, []):
            if h in g:
                return g[0]
        return h
    return cls


def decide(hyps, cls):
    order = sorted(hyps.items(), key=lambda kv: -kv[1])
    best = order[0][0]
    other = next((x for k, x in order[1:] if cls(k) != cls(best)), -2)
    return best, order[0][1] - other


def main():
    cmd = sys.argv[1]
    tmax = arg('--max', 0.01)
    if cmd == 'groups':
        G = groups(load_variants(), tmax)
        json.dump(G, open(os.path.join(D, 'motion_groups.json'), 'w', encoding='utf-8'), indent=1)
        n = collections.Counter(len(g) for gs in G.values() for g in gs)
        print(f'{sum(n.values())} groups on {len(G)} cards (sizes {dict(sorted(n.items()))}) -> archive/detect/motion_groups.json')
        for card, gs in G.items():
            print(' ', card, ' '.join('/'.join(a.replace('act_', '') for a in g) for g in gs))
    elif cmd == 'eval':
        G = groups(load_variants(), tmax)
        for run in sys.argv[2:]:
            if run.startswith('--') or run.replace('.', '').isdigit():
                continue
            E = [e for p in sorted(glob.glob(os.path.join(D, f'{run}.shard*.json'))) if not p.endswith('.timing.json')
                 for e in json.load(open(p, encoding='utf-8'))['entries'] if e.get('v') and e.get('truth')]
            for name, gs in (('acts', {}), (f'groups <= {tmax}', G)):
                c = classer(gs)
                for sp, pick in (('x1', lambda e: e['set'] != 'mlong_x5'), ('x5', lambda e: e['set'] == 'mlong_x5')):
                    T = [e for e in E if pick(e)]
                    R = []
                    for e in T:
                        km = e['v']['v0']['km']
                        hyps = {h: sum(pm[:8]) / len(pm[:8]) for h, pm in km.items() if pm[:8]}
                        best, lead = decide(hyps, lambda h: c(e['card'], h))
                        R.append((lead, c(e['card'], best) == c(e['card'], e['truth'])))
                    cells = []
                    for L in (0, 0.002, 0.004, 0.006, 0.008, 0.01, 0.015):
                        s = [ok for ld, ok in R if ld >= L]
                        cells.append(f'{L}: {sum(s)}/{len(s)}')
                    print(f'{run} {name:14s} {sp} ({len(T)}) ' + '  '.join(cells))


if __name__ == '__main__':
    main()
