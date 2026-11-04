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
                if isinstance(v.get('value'), (int, float)) and k in ('scene', 'bubble', 'text'):
                    values[k].append(v['value'])
        cells = []
        for k in ('text', 'speaker', 'timing', 'scene', 'bubble'):
            c = levels.get(k)
            if c:
                mean = f" μ{sum(values[k]) / len(values[k]):.2f}" if values.get(k) else ''
                cells.append(f"{k} {c['ok']}/{sum(c.values())}{mean}")
        print(f"{r['section']:>5} {len(r['rows']):4d} lines  " + '  '.join(cells))


if __name__ == '__main__':
    main()
