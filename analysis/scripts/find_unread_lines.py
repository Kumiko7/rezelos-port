"""Lines the OCR saw only as a speaker tab: the body is there but unread (dashes, dots: ――。 …… ――！ ……？).

`segment_ocr.py` keeps a name-only sample only as the pending name of the next unit, so such a line makes no unit,
no sighting and, unless another recording read it, no line in the rebuild. This lists every run of at least
MIN_SAMPLES consecutive samples (OCR at 6 fps) with the same name and no body, checks that a speech bubble is on
screen (the body area is bright), and places each run against the published sightings of its recording:

  missing    the sightings before and after it are consecutive lines of one section: the line is not in the data
  sighting   the data has a line by that speaker between them: only this recording's sighting is missing
  other      lines lie between them, none by that speaker (often a name spelt differently: ??? / ？？？)
  inverted   the neighbours are out of file order (a route or replay)
  edge       first or last sighting of the recording

usage: find_unread_lines.py [out.json]   (default archive/detect/unread_lines.json)
Keys are (video, start) of the run; nothing is applied.
"""
import bisect, collections, glob, json, os, sys
import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from segment_ocr import norm, split_name  # noqa: E402

MIN_SAMPLES = 4          # 0.67 s; a tab shown while typing starts lasts 1-3 samples (histogram in the note)
PANEL_X = 552            # the game panel in the normalised recordings (1920x1080, panel 814 wide)
BODY = (140, 215, 175, 640)   # y0, y1, x0, x1 of the bubble's text rows in the panel
BUBBLE_MIN = 170         # mean grey of the body area when the white bubble is up (dark screens and menus ~ 40-120)


def runs_of(rows):
    runs, cur = [], None
    for r in rows:
        name, body, _ = split_name(r['lines'])
        text = norm(''.join(l['text'] for l in body))
        if name and not text:
            if cur and cur['name'] == name and r['t'] - cur['end'] <= 0.4:
                cur['end'] = r['t']
                cur['samples'] += 1
                continue
            if cur:
                runs.append(cur)
            cur = {'name': name, 'start': r['t'], 'end': r['t'], 'samples': 1}
        elif cur:
            runs.append(cur)
            cur = None
    if cur:
        runs.append(cur)
    return runs


def bubble_grey(video, t):
    cap = cv2.VideoCapture(f'archive/recordings/{video}.mp4')
    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
    ok, f = cap.read()
    if not ok:
        return None
    y0, y1, x0, x1 = BODY
    return float(cv2.cvtColor(f[y0:y1, PANEL_X + x0:PANEL_X + x1], cv2.COLOR_BGR2GRAY).mean())


def sighting_index():
    idx, sections = collections.defaultdict(list), {}
    for f in sorted(glob.glob('archive/rebuild/annotated/ch00*_s*.json')):
        if f.endswith('.videos.json'):
            continue
        lines = json.load(open(f, encoding='utf-8'))
        sec = os.path.basename(f)[:-5]
        sections[sec] = lines
        for i, l in enumerate(lines):
            s = l.get('_src') or {}
            for c in [s] + [c for c in (s.get('copies') or []) if isinstance(c, dict)]:
                if c.get('video') and c.get('t') is not None:
                    idx[c['video']].append((c['t'], sec, i))
    for v in idx:
        idx[v].sort()
    return idx, sections


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else 'archive/detect/unread_lines.json'
    idx, sections = sighting_index()
    hist, found = collections.Counter(), []
    for f in sorted(glob.glob('archive/ocr_raw/*.jsonl')):
        video = os.path.basename(f)[:-6]
        rows = [json.loads(l) for l in open(f, encoding='utf-8')]
        S = idx.get(video, [])
        ts = [x[0] for x in S]
        for r in runs_of(rows):
            hist[min(r['samples'], 20)] += 1
            if r['samples'] < MIN_SAMPLES:
                continue
            r['video'] = video
            r['grey'] = bubble_grey(video, (r['start'] + r['end']) / 2)
            r['bubble'] = r['grey'] is not None and r['grey'] >= BUBBLE_MIN
            i = bisect.bisect_right(ts, r['start'])
            prev, nxt = (S[i - 1] if i else None), (S[i] if i < len(S) else None)
            if not prev or not nxt or prev[1] != nxt[1]:
                r['category'] = 'edge'
            elif nxt[2] <= prev[2]:
                r['category'] = 'inverted'
            else:
                lines = sections[prev[1]]
                between = lines[prev[2] + 1:nxt[2]]
                same = [l for l in between if norm(l.get('msg_character') or '') == r['name']]
                r['category'] = 'missing' if not between else 'sighting' if same else 'other'
                if same:
                    r['lines'] = [l['scenario_id'] for l in same]
            if prev:
                r['prev'] = [prev[1], sections[prev[1]][prev[2]]['scenario_id'], prev[0]]
            if nxt:
                r['next'] = [nxt[1], sections[nxt[1]][nxt[2]]['scenario_id'], nxt[0]]
            found.append(r)
    cats = collections.Counter((r['category'], r['bubble']) for r in found)
    greys = np.array([r['grey'] for r in found if r['grey'] is not None])
    meta = {'min_samples': MIN_SAMPLES, 'bubble_min': BUBBLE_MIN,
            'run_length_histogram': {str(k): v for k, v in sorted(hist.items())},
            'grey_histogram': np.histogram(greys, bins=[0, 60, 100, 140, 170, 200, 230, 256])[0].tolist(),
            'categories': {f'{c}{"" if b else " (no bubble)"}': n for (c, b), n in sorted(cats.items())}}
    # sanity: most runs are bubbles (a sample of 32 had 29); a detector that finds mostly dark screens is broken
    share = sum(r['bubble'] for r in found) / max(1, len(found))
    meta['bubble_share'] = round(share, 3)
    json.dump({'meta': meta, 'runs': found}, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps(meta, ensure_ascii=False, indent=1))
    if share < 0.7:
        sys.exit(f'only {share:.0%} of the runs have a bubble: check BODY / BUBBLE_MIN')


if __name__ == '__main__':
    main()
