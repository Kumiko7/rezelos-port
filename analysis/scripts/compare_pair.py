"""Pair two comparison reports of the same section against different references (viewer ?compare=...&ref=kr|sb&tag=...)
and show how the same lines score against each.

usage: compare_pair.py <report dir> <tag_a> <tag_b> <section> [section ...]
  reports are compare_<section>_<tag>.json; 'kr' / 'sb' tags as written by the triage runs.
Prints scene / bubble / bubble_full pass rates per reference, the scene fit at the best zoom of each video
(row.fit: the part of the scene both views hold, against the recording zoomed 0.95..1.25 about the centre),
and the agreement of the two references' verdicts.
"""
import collections, json, os, sys
import numpy as np


def load(path):
    r = json.load(open(path, encoding='utf-8'))
    return {x['id']: x for x in r['rows'] if 'scene' in x['checks']}


def main():
    d, ta, tb, *secs = sys.argv[1:]
    A, B = [], []
    for s in secs:
        a, b = load(os.path.join(d, f'compare_{s}_{ta}.json')), load(os.path.join(d, f'compare_{s}_{tb}.json'))
        for i in a:
            if i in b:
                A.append(a[i]); B.append(b[i])
    print(f'{len(A)} paired lines')
    for name, rows in ((ta, A), (tb, B)):
        for k in ('scene', 'bubble', 'bubble_full'):
            v = np.array([x['checks'][k]['value'] for x in rows if k in x['checks']])
            if len(v):
                print(f'  {name:8s} {k:12s} n={len(v)} mean {v.mean():.2f} pass(>=.7) {np.mean(v >= .7):.2f}')
    # best zoom per reference video, then the fit at that zoom
    for name, rows in ((ta, A), (tb, B)):
        by = collections.defaultdict(list)
        for x in rows:
            if x.get('fit'):
                by[x['ref']['video']].append(x['fit'])
        best = {v: max(l[0], key=lambda z: np.median([f[z] for f in l])) for v, l in by.items()}
        vals = [f[best[x['ref']['video']]] for x in rows if x.get('fit') for f in [x['fit']]]
        print(f'  {name:8s} fit at best zoom per video: mean {np.mean(vals):.2f} pass {np.mean(np.array(vals) >= .7):.2f}  zooms {dict((v[:8], z) for v, z in best.items())}')
    s_a = np.array([x['checks']['scene']['value'] for x in A]); s_b = np.array([x['checks']['scene']['value'] for x in B])
    print(f'  scene verdicts: both ok {np.mean((s_a >= .7) & (s_b >= .7)):.2f}  only {ta} {np.mean((s_a >= .7) & (s_b < .7)):.2f}  only {tb} {np.mean((s_a < .7) & (s_b >= .7)):.2f}  neither {np.mean((s_a < .7) & (s_b < .7)):.2f}')


if __name__ == '__main__':
    main()
