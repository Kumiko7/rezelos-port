"""Per-line change between a partial comparison report and the same lines of a
full baseline run.

usage: compare_delta.py <baseline dir> <report.json>...
"""
import json, os, sys

KEYS = ('scene', 'bubble', 'timing', 'text', 'speaker')


def main():
    base_dir = sys.argv[1]
    for path in sys.argv[2:]:
        r = json.load(open(path, encoding='utf-8'))
        base = {x['id']: x for x in json.load(open(os.path.join(base_dir, f"compare_{r['section']}.json"), encoding='utf-8'))['rows']}
        sums = {k: [0.0, 0.0, 0] for k in ('scene', 'bubble')}
        ok = {k: [0, 0] for k in KEYS}
        print(os.path.basename(path))
        for x in r['rows']:
            b = base.get(x['id'], {}).get('checks', {})
            cells = []
            for k in ('scene', 'bubble'):
                old, new = b.get(k, {}).get('value'), x['checks'].get(k, {}).get('value')
                if isinstance(old, (int, float)) and isinstance(new, (int, float)):
                    sums[k][0] += old; sums[k][1] += new; sums[k][2] += 1
                    cells.append(f"{k} {old:.2f}->{new:.2f}" + (' *' if abs(new - old) >= 0.15 else ''))
            for k in KEYS:
                if k in x['checks'] and k in b:
                    ok[k][0] += b[k]['level'] == 'ok'; ok[k][1] += x['checks'][k]['level'] == 'ok'
            print(f"  {x['id']:4d} " + '  '.join(cells))
        print('  mean ' + '  '.join(f"{k} {s[0] / s[2]:.2f}->{s[1] / s[2]:.2f}" for k, s in sums.items() if s[2])
              + '  ok ' + ' '.join(f"{k} {a}->{b}" for k, (a, b) in ok.items()))


if __name__ == '__main__':
    main()
