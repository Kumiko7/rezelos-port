"""Read the memory point values (知識 / 勇気 / ノリ / 魅力) shown at each line of the chapter sections.

The values are white SEGA_MatisseN digits, right-aligned in four boxes of the
points bar. Each box is thresholded to its white ink, split into digit blobs,
and every blob is matched against the digit glyphs of the font atlas the game
uses (viewer/public/fonts/SEGA_MatisseN_v2-B). Every line is read 1 s after it
appears; readings whose every digit matches with at least MIN_SCORE are kept
(the bar can be covered, fading or mid-animation).

Output: archive/detect/points.json = {section file: [{t, points, score}]}
usage: detect_points.py
"""
import glob, json, os, re
import cv2
import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
ARCHIVE = os.path.join(ROOT, 'archive')
FONT = os.path.join(ROOT, 'viewer', 'public', 'fonts', 'SEGA_MatisseN_v2-B')
PANEL_X, PW = 552, 814
ENDS = (244, 392, 540, 688)          # right edge of each value in the recording panel
ROWS = (34, 66)                      # digit rows (the bar's white edge is above)
INK = 215
SIZE = (16, 24)                      # blobs and glyphs are compared at this size
MIN_SCORE = 0.7


def glyphs():
    atlas = cv2.imread(FONT + '.png', cv2.IMREAD_UNCHANGED)
    alpha = atlas[:, :, 3] if atlas.ndim == 3 and atlas.shape[2] == 4 else cv2.cvtColor(atlas, cv2.COLOR_BGR2GRAY)
    out = {}
    for m in re.finditer(r'<char id="(\d+)" x="(\d+)" y="(\d+)" width="(\d+)" height="(\d+)"', open(FONT + '.fnt', encoding='utf-8').read()):
        cid, x, y, w, h = map(int, m.groups())
        if 48 <= cid <= 57:
            g = alpha[y:y + h, x:x + w]
            ys, xs = np.where(g > 127)
            out[chr(cid)] = norm(g[ys.min():ys.max() + 1, xs.min():xs.max() + 1] > 127)
    return out


def norm(mask):
    v = cv2.resize(mask.astype(np.float32), SIZE, interpolation=cv2.INTER_AREA).ravel()
    v -= v.mean()
    return v / (np.linalg.norm(v) or 1)


def read_value(panel, end, G):
    box = panel[ROWS[0]:ROWS[1], end - 60:end + 16]
    ink = (box.min(axis=2) > INK).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(ink, 8)
    blobs = sorted((s for s in stats[1:] if s[3] >= 10 and s[4] >= 12), key=lambda s: s[0])
    digits, worst = '', 1.0
    for x, y, w, h, _ in blobs:
        v = norm(lab[y:y + h, x:x + w] > 0)
        d, s = max(((d, float(v @ g)) for d, g in G.items()), key=lambda p: p[1])
        digits += d
        worst = min(worst, s)
    return (int(digits) if digits else None), round(worst, 3)


def main():
    G = glyphs()
    caps, out = {}, {}
    for f in sorted(glob.glob(os.path.join(ARCHIVE, 'rebuild', 'annotated', 'ch00[1-9]_s*[0-9].json'))):
        lines = [x for x in json.load(open(f, encoding='utf-8'))
                 if x.get('_src', {}).get('t') is not None and not x['video'] and x['scenario_type'] != 4]
        res = []
        for x in lines:
            v = x['_src']['video']
            cap = caps.setdefault(v, cv2.VideoCapture(os.path.join(ARCHIVE, 'recordings', v + '.mp4')))
            cap.set(cv2.CAP_PROP_POS_MSEC, (x['_src']['t'] + 1.0) * 1000)
            ok, im = cap.read()
            if not ok:
                continue
            vals = [read_value(im[:, PANEL_X:PANEL_X + PW], e, G) for e in ENDS]
            score = min(s for _, s in vals) if all(v is not None for v, _ in vals) else 0
            if score >= MIN_SCORE:
                res.append({'t': x['_src']['t'], 'points': [v for v, _ in vals], 'score': round(score, 3)})
        out[os.path.basename(f)] = res
        print(os.path.basename(f), f'{len(res)}/{len(lines)} lines read;',
              ' → '.join(str(r['points']) for i, r in enumerate(res) if i == 0 or r['points'] != res[i - 1]['points']))
    json.dump(out, open(os.path.join(ARCHIVE, 'detect', 'points.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
