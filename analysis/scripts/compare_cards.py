"""Two card-detection results for the same lines, side by side (F4: the frame store against video seeking).

Lines are matched by section and recording time. Reports how many lines pick the same card / motion, the spread of the
score differences, and each line that differs (with both picks and scores), so a difference can be checked against the
frames. Also prints each run's time split from <out>.timing.json when present.

usage: compare_cards.py <a.json> <b.json> [--list N]
"""
import json, os, statistics, sys


def main():
    a_path, b_path = sys.argv[1], sys.argv[2]
    show = int(sys.argv[sys.argv.index('--list') + 1]) if '--list' in sys.argv else 20
    a, b = (json.load(open(p, encoding='utf-8')) for p in (a_path, b_path))
    same = {'card': 0, 'motion': 0}
    n, diffs, out = 0, [], []
    for f in sorted(set(a) & set(b)):
        bb = {round(r['t'], 2): r for r in b[f] if r.get('t') is not None and not r.get('skipped')}
        for r in a[f]:
            if r.get('t') is None or r.get('skipped'):
                continue
            s = bb.get(round(r['t'], 2))
            if not s:
                continue
            n += 1
            for k in same:
                same[k] += r.get(k) == s.get(k)
            diffs.append(s['card_score'] - r['card_score'])
            if r.get('card') != s.get('card') or r.get('motion') != s.get('motion'):
                out.append((f, r['scenario_id'], r['t'], r.get('card'), r['card_score'], s.get('card'), s['card_score'],
                            r.get('runner_up'), r.get('motion'), s.get('motion')))
    print(f'{n} lines: same card {same["card"]}, same motion {same["motion"]}')
    if diffs:
        ad = sorted(abs(d) for d in diffs)
        print(f'card score b - a: mean {statistics.mean(diffs):+.4f}, |d| median {ad[len(ad) // 2]:.4f}, '
              f'p95 {ad[int(0.95 * len(ad))]:.4f}, max {ad[-1]:.4f}')
    for x in out[:show]:
        f, sid, t, ca, sa, cb, sb, ru, ma, mb = x
        print(f'  {f} {sid} t={t}: {ca} {sa} -> {cb} {sb} (runner-up {ru}) motion {ma} -> {mb}')
    for p in (a_path, b_path):
        tp = p[:-5] + '.timing.json'
        if os.path.exists(tp):
            print(os.path.basename(tp), json.load(open(tp, encoding='utf-8')))


if __name__ == '__main__':
    main()
