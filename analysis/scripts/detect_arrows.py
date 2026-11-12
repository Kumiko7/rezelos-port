"""Read the points bar's direction arrows around the choices.

While a choice is open the bar marks, for the option under the slider (and for the taken option during the
hold after it), every stat that option changes: a teal arrow above the stat for a gain, a purple one for a
loss (`adv_point_ui_entry_arrow_up/down`); the other stats are dimmed. A loss of 2 on a stat standing at 0 still
shows its arrow, so this sees the penalties the bar's numbers hide. It carries the sign of each stat only,
no magnitudes.

For each choice line named in a request file, every sighting (archive/rebuild/annotated `_src.copies`) is scanned
from the line's first frame for WINDOW s (cut at the next choice line of that recording), every STEP s. Per frame
a pattern over [知力, 勇気, ノリ, 魅力] of u / d / - is read from the colour of the four columns; a pattern
counts when it is seen in at least MIN_FRAMES frames of one sighting.

Detector sanity (see docs/notes/d3-choices-wiki.md): the histogram of patterns and the fraction of frames with
both an up and a down arrow on one stat (impossible, must be 0).

usage: detect_arrows.py <requests.json> <out.json> [--procs 3]
requests: [{"key": "video@t", "copies": [[video, t], ...]}, ...] ; out: {key: {video@t_copy: {pattern: frames}}}
"""
import collections, json, os, sys
import cv2
import numpy as np
from multiprocessing import Pool

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
PANEL_X, PW = 552, 814
COLS = (172, 320, 468, 616)       # arrow centres above the four stats, panel px
HALF = 24
BAR_ROWS = 100
TEAL, PURPLE = (75, 100), (125, 150)      # OpenCV hue
MIN_PIXELS = 250                  # a column's arrow is ~800-1100 px
WINDOW, STEP, MIN_FRAMES = 20.0, 0.2, 2


def pattern(frame):
    hsv = cv2.cvtColor(frame[:BAR_ROWS, PANEL_X:PANEL_X + PW], cv2.COLOR_BGR2HSV)
    h, s, v = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    base = (s > 110) & (v > 150)
    up = base & (h >= TEAL[0]) & (h <= TEAL[1])
    down = base & (h >= PURPLE[0]) & (h <= PURPLE[1])
    out, both = '', 0
    for c in COLS:
        u, d = int(up[:, c - HALF:c + HALF].sum()), int(down[:, c - HALF:c + HALF].sum())
        both += u >= MIN_PIXELS and d >= MIN_PIXELS
        out += 'u' if u >= MIN_PIXELS and u > d else 'd' if d >= MIN_PIXELS else '-'
    return out, both


def scan(job):
    video, windows = job                 # windows: [(key, t0, t1)]
    cap = cv2.VideoCapture(os.path.join(ROOT, 'archive', 'recordings', video + '.mp4'))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    stride = max(1, int(round(STEP * fps)))
    res, both_frames, frames = [], 0, 0
    for key, t0, t1 in windows:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(t0 * fps))
        n = int(round((t1 - t0) * fps))
        pats = collections.Counter()
        for i in range(n):
            if i % stride:
                if not cap.grab():
                    break
                continue
            ok, im = cap.read()
            if not ok:
                break
            p, both = pattern(im)
            frames += 1
            both_frames += both
            pats[p] += 1
        res.append((key, video, t0, dict(pats)))
    return res, frames, both_frames


def main():
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    procs = int(sys.argv[sys.argv.index('--procs') + 1]) if '--procs' in sys.argv else 3
    if '--procs' in sys.argv:
        a.remove(sys.argv[sys.argv.index('--procs') + 1])
    reqs = json.load(open(a[0], encoding='utf-8'))
    choice_t = collections.defaultdict(list)
    for r in reqs:
        for v, t in r['copies']:
            choice_t[v].append(t)
    jobs = collections.defaultdict(list)
    for r in reqs:
        for v, t in r['copies']:
            nxt = min([x for x in choice_t[v] if x > t + 1.0] + [t + WINDOW])
            jobs[v].append((r['key'], max(0.0, t - 0.5), min(nxt, t + WINDOW)))
    with Pool(procs) as pool:
        results = pool.map(scan, [(v, sorted(w, key=lambda x: x[1])) for v, w in jobs.items()], chunksize=1)
    out, frames, both = {}, 0, 0
    for res, f, b in results:
        frames += f; both += b
        for key, video, t0, pats in res:
            out.setdefault(key, {})[f'{video}@{t0:.2f}'] = pats
    json.dump(dict(frames=frames, both_up_and_down_on_one_stat=both, readings=out), open(a[1], 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    hist = collections.Counter()
    for sights in out.values():
        for pats in sights.values():
            for p, n in pats.items():
                if n >= MIN_FRAMES:
                    hist[p] += 1
    print('frames', frames, 'up+down on one stat', both)
    for p, n in hist.most_common():
        print(p, n)


if __name__ == '__main__':
    main()
