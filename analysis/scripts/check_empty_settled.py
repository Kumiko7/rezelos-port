"""Settledness of "nobody on screen" card readings (2026-11-15).

detect.js reads the card at one moment, 1.0 s after a line appears. When that moment falls in the game's card-switch hold
(the screen dims and blurs while the next character is loaded), an empty reading is a timing artefact: the character
comes in later in the same line. A reading is settled when the card region at that moment matches a later frame of the
same line (0.7 of the way to the next line, at least 1.5 s in, at most 0.3 s before it): correlation of the grey card
region at 1/4 size >= SETTLED. Writes archive/detect/empty_settled.json keyed "video|t" with both correlations, for
apply_detections.py, which clears a line's characters only on a settled empty reading.

usage: check_empty_settled.py [section files...]   (reads archive/detect/cards.json and archive/rebuild/annotated)
  with section files (names such as ch002_s2011.json): only their readings, merged into empty_settled.json. A later
  chapter must not re-check the locked chapters 0-1: the seeks vary slightly from run to run (2026-11-20, two
  chapter-1 sections moved)
"""
import collections, glob, json, os, sys
import cv2
import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
ARCHIVE = os.path.join(ROOT, 'archive')
PANEL_X, PANEL_W = 552, 814
CARD_REGION = (0.14, 0.24, 0.86, 0.9)          # as detect.js
AT = 1.0
SETTLED = 0.9
EMPTY_MIN, EMPTY_LEAD = 0.9, 0.15               # as apply_detections.py


def region(fr):
    fr = cv2.resize(fr[:, PANEL_X:PANEL_X + PANEL_W], (204, 272), interpolation=cv2.INTER_AREA)
    x0, y0, x1, y1 = CARD_REGION
    g = cv2.cvtColor(fr[int(y0 * 272):int(y1 * 272), int(x0 * 204):int(x1 * 204)], cv2.COLOR_BGR2GRAY).astype(np.float32)
    g -= g.mean()
    return g / (np.linalg.norm(g) + 1e-6)


def main():
    cards = json.load(open(os.path.join(ARCHIVE, 'detect', 'cards.json'), encoding='utf-8'))
    starts = collections.defaultdict(set)        # video -> line start times (all sightings)
    lines = {}
    for p in glob.glob(os.path.join(ARCHIVE, 'rebuild', 'annotated', 'ch*_s*[0-9].json')):
        for x in json.load(open(p, encoding='utf-8')):
            s = x.get('_src') or {}
            for c in [s] + (s.get('copies') or []):
                if c and c.get('video') and c.get('t') is not None:
                    starts[c['video']].add(c['t'])
            if s.get('t') is not None:
                lines.setdefault((os.path.basename(p), round(s['t'], 2)), []).append(x)
    todo = []
    only = {os.path.basename(a) for a in sys.argv[1:]}
    for name, rs in cards.items():
        if only and name not in only:
            continue
        for r in rs:
            if r.get('skipped') or r.get('card') or r.get('t') is None:
                continue
            ru = (r.get('runner_up') or [None, -1])[1]
            if not (r['card_score'] >= EMPTY_MIN or r['card_score'] - ru >= EMPTY_LEAD):
                continue
            xs = lines.get((name, round(r['t'], 2)), [])
            if len(xs) == 1:
                todo.append((xs[0]['_src']['video'], xs[0]['_src']['t']))
    out, hist = {}, collections.Counter()
    by_video = collections.defaultdict(list)
    for v, t in todo:
        by_video[v].append(t)
    for v, ts in sorted(by_video.items()):
        cap = cv2.VideoCapture(glob.glob(os.path.join(ARCHIVE, 'recordings', v + '*'))[0])
        later_starts = sorted(starts[v])
        for t in sorted(ts):
            nxt = next((u for u in later_starts if u > t + 0.05), t + 6.0)
            dt = nxt - t
            t2 = t + min(max(1.5, 0.7 * dt), dt - 0.3)
            frames = []
            for tt in (t + AT, t2):
                cap.set(cv2.CAP_PROP_POS_MSEC, tt * 1000)
                ok, fr = cap.read()
                frames.append(region(fr) if ok else None)
            corr = float((frames[0] * frames[1]).sum()) if all(f is not None for f in frames) else None
            settled = corr is not None and t2 > t + AT + 0.2 and corr >= SETTLED
            out[f'{v}|{t}'] = {'corr': None if corr is None else round(corr, 3), 'later_t': round(t2, 3), 'settled': settled}
            hist[round(corr, 1) if corr is not None else None] += 1
    path = os.path.join(ARCHIVE, 'detect', 'empty_settled.json')
    if only and os.path.exists(path):                  # a partial run updates those sections' readings only
        out = {**json.load(open(path, encoding='utf-8'))['lines'], **out}
    json.dump({'about': __doc__.strip().splitlines()[0], 'settled_min': SETTLED, 'lines': out},
              open(os.path.join(ARCHIVE, 'detect', 'empty_settled.json'), 'w', encoding='utf-8'), indent=1)
    print('readings', len(out), 'settled', sum(o['settled'] for o in out.values()))
    print('corr histogram', sorted(hist.items(), key=lambda kv: (kv[0] is None, kv[0])))


if __name__ == '__main__':
    main()
