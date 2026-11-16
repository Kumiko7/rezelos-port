"""Viewer against the real client on the fog probe (cal_fogstate, section 9205 = probe_state2), moment by moment (V4).

Reads compare outputs of `run.mjs compare 9205 --query "play=1&frames=...&tag=<tag>"` and prints, per line and moment,
the scene level of the viewer and the client capture, then the mean absolute difference over the fog lines, split by the
probe's state (0 fresh / 1 after 0), and the signed mean (viewer - client: negative = the viewer is darker).

The fog's particles are random, so one run of the same code varies by several levels per state (2026-11-16: four runs at
one setting gave 5.7-16.2 on state 0); --pool averages the viewer over the given tags (runs of one setting) per line
and moment before comparing.

usage: fog_series.py <tag> [<tag> ...] [--pool]
"""
import json, os, sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
STATE = {2: '0', 3: '1', 4: '1', 5: '1', 6: '-', 7: '0', 8: '0', 9: '1', 10: '0>', 11: '-'}   # probe_state2's lines


def load(tag):
    d = json.load(open(os.path.join(ROOT, 'archive', 'detect', f'compare_9205_{tag}.json'), encoding='utf-8'))
    return {(r['id'], f['at']): (f['level'][0], f['level'][1]) for r in d['rows'] for f in r.get('frames') or []
            if f.get('level')}


def report(name, pts):
    print('==', name)
    errs, signed = {}, {}
    for i in sorted({i for i, _ in pts}):
        st = STATE.get(i, '?')
        row = sorted((a, v, c) for (j, a), (v, c) in pts.items() if j == i)
        print(f"  {i:2d} [{st:2s}] " + ' '.join(f'{a:g}:{v:.0f}/{c:.0f}' for a, v, c in row))
        for _, v, c in row:
            errs.setdefault(st, []).append(abs(v - c))
            signed.setdefault(st, []).append(v - c)
    print('  mean |viewer - client| by state:', {k: round(sum(v) / len(v), 1) for k, v in sorted(errs.items())})
    print('  mean viewer - client by state:  ', {k: round(sum(v) / len(v), 1) for k, v in sorted(signed.items())})


def main():
    tags = [a for a in sys.argv[1:] if not a.startswith('--')]
    runs = {t: load(t) for t in tags}
    if '--pool' in sys.argv:
        keys = set.intersection(*(set(r) for r in runs.values()))
        report('pooled ' + ','.join(tags), {k: (sum(r[k][0] for r in runs.values()) / len(runs), runs[tags[0]][k][1])
                                            for k in keys})
    else:
        for t, r in runs.items():
            report(t, r)


if __name__ == '__main__':
    main()
