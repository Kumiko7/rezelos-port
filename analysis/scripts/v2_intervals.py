"""Start-to-start intervals, viewer against a real-client capture (V2, 2026-11-16).

`run.mjs compare <section>` writes archive/detect/compare_<section>.json; each row has the viewer's text start (`start`, game
seconds from the run's first line, speed mode scaled back) and the reference line's start (`refStart`, the capture's first ink).
This prints, per line, the interval to the next line in both and the difference, with what the next line changes (cast,
background), and the median and spread of the differences.

usage: v2_intervals.py <section> [<section> ...]
"""
import json, os, re, statistics, sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))


def cast(x):
    return tuple(c.strip() for c in (x.get('character') or '').split('\n') if c.strip())


def main():
    data = {}
    for f in ('cal_cards', 'cal_motions', 'cal_text', 'cal_flow', 'cal_extra'):
        p = os.path.join(ROOT, 'archive', 'calibration', f + '.json')
        if os.path.exists(p):
            for x in json.load(open(p, encoding='utf-8')):
                data[x['uniq_id'] // 10000] = data.get(x['uniq_id'] // 10000, {})
                data[x['uniq_id'] // 10000][x['scenario_id']] = x
    for sec in sys.argv[1:]:
        d = json.load(open(os.path.join(ROOT, 'archive', 'detect', f'compare_{sec}.json'), encoding='utf-8'))
        rows = [r for r in d['rows'] if r.get('start') is not None and r.get('refStart') is not None]
        lines = next((v for k, v in data.items() if str(k).startswith(sec)), {})
        diffs = []
        print(f'{sec}: line  chars  next changes            viewer  client  diff')
        for a, b in zip(rows, rows[1:]):
            x, y = lines.get(a['id'], {}), lines.get(b['id'], {})
            ca, cb = cast(x), cast(y)
            what = ('cast same' if ca == cb else 'cast ' + ('in' if not ca else 'out' if not cb else 'change')) \
                if ca or cb else 'no cards'
            if x.get('bg_picture') != y.get('bg_picture'):
                what += ', bg'
            v, c = b['start'] - a['start'], b['refStart'] - a['refStart']
            diffs.append(v - c)
            n = len(re.sub(r'\s', '', a.get('text') or ''))
            print(f'{a["id"]:>8}  {n:>5}  {what:<22} {v:6.2f}  {c:6.2f}  {v - c:+.2f}')
        if diffs:
            print(f'{sec}: {len(diffs)} intervals, diff median {statistics.median(diffs):+.2f} s, '
                  f'range {min(diffs):+.2f}..{max(diffs):+.2f}, |diff| <= 0.1 s: {sum(abs(x) <= 0.1 for x in diffs)}')


if __name__ == '__main__':
    main()
