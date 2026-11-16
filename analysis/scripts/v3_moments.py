"""Per-moment card agreement of two viewer runs against the same reference (V3, 2026-11-16).

`run.mjs compare <section> --query "play=1&frames=...&tag=<tag>"` writes archive/detect/compare_<section>_<tag>.json; each
row has frames [{at, scene, ...}] (correlation of the scene region, background + cards, viewer against the capture at that
moment). This sets two runs side by side: the mean scene score per moment over all lines, per line the mean over its
moments, and how many lines got better or worse by more than 0.02.

usage: v3_moments.py <section> <tag a> <tag b> [region: scene|card|face]      (tag '' = the untagged file)
"""
import json, os, statistics, sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))


def load(sec, tag):
    p = os.path.join(ROOT, 'archive', 'detect', f'compare_{sec}{"_" + tag if tag else ""}.json')
    return {r['id']: r for r in json.load(open(p, encoding='utf-8'))['rows'] if r.get('frames')}


def main():
    sec, ta, tb = sys.argv[1], sys.argv[2], sys.argv[3]
    key = sys.argv[4] if len(sys.argv) > 4 else 'scene'
    a, b = load(sec, ta), load(sec, tb)
    ids = [i for i in a if i in b]
    ats = sorted({f['at'] for i in ids for f in a[i]['frames'] if isinstance(f['at'], (int, float))})
    print(f'{sec}: {len(ids)} lines; mean {key} score per moment ({ta or "-"} -> {tb or "-"})')
    for at in ats:
        va = [f[key] for i in ids for f in a[i]['frames'] if f['at'] == at and f.get(key) is not None]
        vb = [f[key] for i in ids for f in b[i]['frames'] if f['at'] == at and f.get(key) is not None]
        if va and vb:
            print(f'  {at:>5} s  {statistics.mean(va):.3f} -> {statistics.mean(vb):.3f}  (n {len(va)}/{len(vb)})')
    better = worse = 0
    for i in ids:
        ma = statistics.mean(f[key] for f in a[i]['frames'] if f.get(key) is not None)
        mb = statistics.mean(f[key] for f in b[i]['frames'] if f.get(key) is not None)
        better += mb > ma + 0.02
        worse += mb < ma - 0.02
        print(f'  line {i:>3} {a[i]["text"][:28]:<28} {ma:.3f} -> {mb:.3f}')
    print(f'{sec}: better {better}, worse {worse}, same {len(ids) - better - worse}')


if __name__ == '__main__':
    main()
