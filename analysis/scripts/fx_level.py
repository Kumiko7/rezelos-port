"""Before/after level matcher for persistent effects (black fog, white fog, snow, profiles; S4/D4, 2026-11-15).

The onset matcher (fx_library.py) compares 1.6 s residual sequences, which suits short additive effects. A persistent
effect changes the level of the picture and stays: the black fog darkens the edges over a second or more, a profile
grades the whole picture. Over 1.6 s the fog looked like black_fade and like a line change (0/14 lines).

Per line, from the proxies (fx_proxy.py): the masked mean luminance over [t - LOOKBACK, t + body]; the split point
where the picture after (AFTER, persistent) differs most from the picture before (BEFORE). Card-change dims are short
(0.1 s at x5, up to 1 s at x1), so the after picture is a median over 2 s. At that split, the per-pixel log ratio of the
after and before pictures (grey, masked) is compared with the same map of every library level case (effect line
against its case's base line; cards, card-out and plain lines as no-effect classes).

  templates                 level maps of the library -> archive/calibration/fx_level_templates.npz (git-ignored)
  validate [--cards 500]    black-fog runs (the fog may start with the line before the labelled one: credited when the
                            split lies in [t - LOOKBACK, t + body]) and plain card changes of the development set
  scan [--out F]            every line -> archive/detect/fx_level_match.json (ranked review input)

usage: fx_level.py templates | validate | scan
"""
import argparse, collections, json, os, sys, time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import detect_fx  # noqa: E402
import fx_library as F  # noqa: E402
import fx_proxy  # noqa: E402

ROOT = detect_fx.ROOT
LTPL = os.path.join(ROOT, 'archive', 'calibration', 'fx_level_templates.npz')   # git-ignored
OUT = os.path.join(ROOT, 'archive', 'detect', 'fx_level_match.json')
FPS = F.FPS15
LOOKBACK = 3.0                                # s before the line's key searched for the split
BEFORE = (-0.9, -0.2)                         # s around the split: the before picture (median)
AFTER = (0.4, 2.4)                            # s: the after picture (median; longer than a card-change dim)
OFF = 8.0                                     # log((x + OFF) / (y + OFF)): near-black pixels do not dominate
M2 = F.MASK[..., 0] > 0
EDGE = int(os.environ.get('FX_LEVEL_EDGE', '14'))  # columns of 51 kept at each side for the map (0: whole panel;
                                                   # validate: 14 gives fog 4/16, cards 2/500; 10 and 0 do worse)
MAPMASK = F.MASK.copy()
if EDGE:
    MAPMASK[:, EDGE:F.TW - EDGE] = 0          # the card stands in the middle; the fog darkens the sides


def _grey(S):
    return S.mean(-1)


def level_map(B, A):
    """Per-pixel, per-channel log ratio after / before, masked, flattened (colour kept: profiles grade colour)."""
    return (np.log((A + OFF) / (B + OFF)) * MAPMASK).reshape(-1)


def best_split(S, s0, lo, hi, sign=-1):
    """(split time, D, before picture, after picture) at the split in [lo, hi] where the picture darkens most
    (sign -1) or brightens most (sign +1): D = log of the masked mean luminance after over before."""
    L = (_grey(S) * M2).reshape(len(S), -1).sum(1) / M2.sum()
    b0, b1 = int(round(BEFORE[0] * FPS)), int(round(BEFORE[1] * FPS))
    a0, a1 = int(round(AFTER[0] * FPS)), int(round(AFTER[1] * FPS))
    best = None
    for i in range(max(-b0, int((lo - s0) * FPS)), min(len(S) - a1, int((hi - s0) * FPS) + 1)):
        lb = np.median(L[i + b0:i + b1])
        la = np.median(L[i + a0:i + a1])
        d = float(np.log((la + OFF) / (lb + OFF)))
        if best is None or sign * d > sign * best[1]:
            best = (i, d)
    if best is None:
        return None
    i, d = best
    return (round(s0 + i / FPS, 3), round(d, 3), np.median(S[i + b0:i + b1], axis=0), np.median(S[i + a0:i + a1], axis=0))


def line_split(px, t, body, sign=-1):
    lo, hi = t - LOOKBACK, t + body
    w0 = lo + BEFORE[0] - 0.1
    if w0 < 0:
        return None
    S, s0 = px.window(w0, hi + AFTER[1] + 0.2 - w0)
    if len(S) < (hi + AFTER[1] - w0) * FPS * 0.9:
        return None
    return best_split(S, s0, lo, hi, sign)


def level_class(v):
    """Level class of a library line: fx_library.label_of, except that the profile case is split by profile."""
    c = F.label_of(v)
    if c == 'profile':
        return 'profile:' + next((x.split(',')[1] for x in v['command'] if x.startswith('profileset')), '?')
    return c


def is_level_class(c):
    """Classes the level matcher knows: persistent effects (playfxstate prefabs, profiles) and the no-effect classes.
    Short playfx effects are over by the time the after picture is taken; their maps are noise."""
    return c.startswith(('(', 'st_', 'profile:'))


def cmd_templates(a):
    lib = json.load(open(F.OUT, encoding='utf-8'))
    base = {}
    for v in lib.values():
        if v['role'] == 'base':
            base[(v['capture'], v['case'])] = v
    names, maps, ds = [], [], []
    for k, v in sorted(lib.items(), key=lambda kv: (kv[1]['video'], kv[1]['t'])):
        if v['role'] == 'base' or v['dur'] < 1.5:
            continue
        px = fx_proxy.Proxy(v['video'])
        if v['role'] == 'effect' and (v['capture'], v['case']) in base:
            # an effect line against its case's base line (state after state would compare fog with fog)
            b = base[(v['capture'], v['case'])]
            B, _ = px.window(b['t'] + b['dur'] - 1.0, 0.9)
            A, _ = px.window(v['t'] + v['dur'] - 1.0, 0.9)
            if not len(B) or not len(A):
                continue
            B, A = np.median(B, axis=0), np.median(A, axis=0)
            d = float(np.log(((_grey(A) * M2).sum() / M2.sum() + OFF) / ((_grey(B) * M2).sum() / M2.sum() + OFF)))
        else:
            # no-effect lines (a card coming, going or changing; a plain line): their own split
            r = line_split(px, v['t'], min(v['dur'], F.BODY))
            if r is None:
                continue
            _, d, B, A = r
        if not is_level_class(level_class(v)):
            continue
        names.append(f"{level_class(v)}|{v['scenario_id']}|{' '.join(c for c in v['command'] if c)}")
        maps.append(level_map(B, A))
        ds.append(d)
    np.savez_compressed(LTPL, names=np.array(names), maps=F._norm(np.stack(maps)).astype(np.float32), d=np.array(ds))
    cnt = collections.Counter(n.split('|')[0] for n in names)
    print('wrote', LTPL, len(names), 'level templates;', dict(cnt))
    for n, d in zip(names, ds):
        if n.startswith(('st_black_fog', 'st_white_fog', 'st_snow', 'profile', 'st_black_fade')):
            print(f'  {n[:60]:60s} D {d:+.2f}')


class LevelBank:
    def __init__(self):
        T = np.load(LTPL)
        self.names, self.T, self.d = list(T['names']), T['maps'], T['d']
        cls = [n.split('|')[0] for n in self.names]
        self.classes = sorted(set(cls))
        self.members = [np.array([j for j, c in enumerate(cls) if c == k]) for k in self.classes]

    def score(self, B, A):
        x = F._norm(level_map(B, A)[None])[0]
        s = self.T @ x
        return {k: round(float(s[m].max()), 3) for k, m in zip(self.classes, self.members)}


DARK = ('st_black_fog', 'st_black_fade', 'st_tut_')   # darkening persistent classes: the levels alone do not
                                                        # tell the fog from the fade and the tutorial dimmers


def family(r, fam=DARK):
    """(best score of the family's classes, its lead over the best no-effect class)."""
    non = max(v for k, v in r['cls'].items() if k.startswith('('))
    s = max(v for k, v in r['cls'].items() if k.startswith(fam))
    return s, s - non


def decide(line, thr=0.6, margin=0.05, dmin=0.25):
    """Darkening family called on a line: its map scores >= thr and leads every no-effect class by margin at the
    darkest split, which darkens by at least dmin."""
    r = (line or {}).get('dark')
    if not r:
        return False
    s, ld = family(r)
    return s >= thr and ld >= margin and r['d'] <= -dmin


def score_lines(items, bank):
    out = {}
    by = collections.defaultdict(list)
    for it in items:
        by[it[1]].append(it)
    for video in sorted(by):
        px = fx_proxy.Proxy(video)
        for key, _, t, body in by[video]:
            out[key] = {}
            for name, sign in (('dark', -1), ('bright', 1)):
                r = line_split(px, t, body, sign)
                if r is not None:
                    ts, d, B, A = r
                    out[key][name] = {'split': ts, 'start': round(ts - t, 3), 'd': d, 'cls': bank.score(B, A)}
        px.close()
    return out


def cmd_validate(a):
    t0 = time.time()
    rows = [r for r in F.dev_items(a.cards) if r[4] != 'cutin']
    res = score_lines([r[:4] for r in rows], LevelBank())
    truth = {r[0]: r[4] for r in rows}
    print(f'{len(rows)} lines scored in {time.time() - t0:.1f} s')
    for k in sorted(k for k, t in truth.items() if t == 'st_black_fog'):
        r = res[k].get('dark')
        top = sorted(r['cls'].items(), key=lambda kv: -kv[1])[:3] if r else None
        fs = family(r) if r else ('-', '-')
        print(f'  fog {k:28s} split {r["start"] if r else "-":>6} D {r["d"] if r else "-":>6}  dark family '
              f'{fs[0]:.2f} lead {fs[1]:+.2f}  top {top}')
    print('  thr  margin dmin   ' + '  '.join(f'{s}: fog / card called dark' for s in ('kuria', 'sb')))
    for thr in (0.4, 0.5, 0.6, 0.7):
        for margin in (0.0, 0.05, 0.1):
            for dmin in (0.15, 0.3, 0.5):
                ok, n = collections.Counter(), collections.Counter()
                for k, t in truth.items():
                    s = F.source_of(k)
                    n[(s, t)] += 1
                    ok[(s, t)] += decide(res[k], thr, margin, dmin)
                print(f'  {thr:.2f} {margin:5.2f} {dmin:4.2f}   ' + '  '.join(
                    f'{ok[(s, "st_black_fog")]:2d}/{n[(s, "st_black_fog")]:<2d} {ok[(s, "card change")]:4d}/{n[(s, "card change")]:<4d}'
                    for s in ('kuria', 'sb')))
    tops = collections.Counter()
    for k, t in truth.items():
        r = res[k].get('dark')
        if t == 'card change' and r:
            tops[max(r['cls'].items(), key=lambda kv: kv[1])[0]] += 1
    print('card changes, top level class at the darkest split:', tops.most_common(10))
    # as a ranking for review: where each fog sighting falls among the card changes (by lead, darkening >= 0.3)
    key = lambda r: family(r['dark'])[1] if r.get('dark') and r['dark']['d'] <= -0.3 else -9
    cards = sorted((key(res[k]) for k, t in truth.items() if t == 'card change'), reverse=True)
    ranks = sorted(sum(c > key(res[k]) for c in cards) for k, t in truth.items() if t == 'st_black_fog')
    print(f'fog sightings ranked among {len(cards)} card changes (card changes above each):', ranks)


def cmd_scan(a):
    t0 = time.time()
    data = json.load(open(detect_fx.OUT_EVENTS, encoding='utf-8'))
    items = F._scan_rows(argparse.Namespace(videos=a.videos, holdout=False, known_only=False), data)
    res = score_lines(items, LevelBank())
    json.dump({'meta': {'script': 'analysis/scripts/fx_level.py scan', 'lookback': LOOKBACK, 'before': BEFORE,
                        'after': AFTER, 'seconds': round(time.time() - t0)}, 'lines': res},
              open(a.out or OUT, 'w', encoding='utf-8'), ensure_ascii=False)
    print('wrote', a.out or OUT, len(res), f'lines, {time.time() - t0:.0f} s')


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('templates')
    v = sub.add_parser('validate'); v.add_argument('--cards', type=int, default=500)
    s = sub.add_parser('scan'); s.add_argument('--out'); s.add_argument('--videos', nargs='*')
    a = ap.parse_args()
    {'templates': cmd_templates, 'validate': cmd_validate, 'scan': cmd_scan}[a.cmd](a)


if __name__ == '__main__':
    main()
