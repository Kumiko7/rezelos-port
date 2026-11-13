"""Summarise viewer-vs-recording comparison reports (viewer ?compare=...).

usage: compare_summary.py <report dir> [section ids...]
"""
import collections, glob, json, os, sys


def main():
    d = sys.argv[1]
    files = [os.path.join(d, f'compare_{s}.json') for s in sys.argv[2:]] or sorted(glob.glob(os.path.join(d, 'compare_*.json')))
    for f in files:
        if not os.path.exists(f):
            continue
        r = json.load(open(f, encoding='utf-8'))
        levels = collections.defaultdict(collections.Counter)
        values = collections.defaultdict(list)
        for row in r['rows']:
            for k, v in row['checks'].items():
                levels[k][v['level']] += 1
                if isinstance(v.get('value'), (int, float)) and k in ('scene', 'bubble', 'bubble_full', 'text'):
                    values[k].append(v['value'])
        cells = []
        for k in ('text', 'speaker', 'timing', 'scene', 'bubble', 'bubble_full'):
            c = levels.get(k)
            if c:
                mean = f" μ{sum(values[k]) / len(values[k]):.2f}" if values.get(k) else ''
                cells.append(f"{k} {c['ok']}/{sum(c.values())}{mean}")
        # scene fit (row.fit, written by newer comparisons): the scene on the part both views hold, against the
        # recording at the zoom that fits each reference video best (median over its lines). Recordings differ in
        # framing (straightbet's are mostly 1.11x), so the plain scene check undercounts them.
        fits = collections.defaultdict(list)
        for row in r['rows']:
            if row.get('fit') and row.get('ref'):
                fits[row['ref']['video']].append(row['fit'])
        if fits:
            best = {v: max(l[0], key=lambda z: sorted(f[z] for f in l)[len(l) // 2]) for v, l in fits.items()}
            vals = [row['fit'][best[row['ref']['video']]] for row in r['rows'] if row.get('fit') and row.get('ref')]
            cells.append(f"fit {sum(v >= 0.7 for v in vals)}/{len(vals)} μ{sum(vals) / len(vals):.2f}")
        print(f"{r['section']:>5} {len(r['rows']):4d} lines  " + '  '.join(cells))


if __name__ == '__main__':
    main()
