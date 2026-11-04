"""Read each choice option's Subaru face from the recordings.

ADVChoice.SetFaceIcon shows an option's effect on the memory points as Subaru's
face: ADV_SEL_subaru_<stat>_<up|down>, stat int / courage / nori / charm (知識 /
勇気 / ノリ / 魅力). While a choice is open the two small portraits show the
lavender variant (_02, 288 px at 0.415 = 120 x 120 panel px, the left one mirrored;
positions from the viewer, which reproduces the open state). Each portrait is
compared with the eight faces (masked correlation, a few px of slack); the faces
differ only in eyes and mouth, so a sighting counts when the best face clearly
beats the runner-up.

Sprites: archive/files/AssetBundle/assets/adv_sel_subaru_*.png (Unity bundles).
Output: archive/detect/faces.json = {section file: [{scenario_id, video, t,
        faces: [[face, score, margin], [face, score, margin]]}]}
usage: detect_faces.py
"""
import collections, glob, json, os, sys
import cv2
import numpy as np
import UnityPy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from detect_points import Frames, PANEL_X, PW   # noqa: E402

ARCHIVE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive')
STATS = ('int', 'courage', 'nori', 'charm')
SIZE = 120
SPOTS = {0: (256, 730, True), 1: (438, 730, False)}     # left, right: top-left in panel px, mirrored
SLACK = 6                                                # px searched around each spot
BEFORE_PRESS = (2.6, 2.2)                                # s before the line goes out: open, not yet pressed
MIN_MARGIN = 0.01


def faces():
    out = {}
    for stat in STATS:
        for d in ('up', 'down'):
            env = UnityPy.load(os.path.join(ARCHIVE, 'files', 'AssetBundle', 'assets', f'adv_sel_subaru_{stat}_{d}_02.png'))
            sp = next(o.read() for o in env.objects if o.type.name == 'Sprite')
            im = np.array(sp.image.convert('RGBA'))
            g = cv2.cvtColor(im[:, :, :3], cv2.COLOR_RGB2GRAY).astype(np.float32)
            a = (im[:, :, 3] > 128).astype(np.float32)
            out[f'{stat}_{d}'] = (cv2.resize(g, (SIZE, SIZE), interpolation=cv2.INTER_AREA),
                                  cv2.resize(a, (SIZE, SIZE), interpolation=cv2.INTER_NEAREST))
    return out


def read(panel, side, F):
    x, y, mirror = SPOTS[side]
    region = panel[y - SLACK:y + SIZE + SLACK, x - SLACK:x + SIZE + SLACK]
    scores = {}
    for name, (g, a) in F.items():
        t, m = (g[:, ::-1], a[:, ::-1]) if mirror else (g, a)
        r = cv2.matchTemplate(region, np.ascontiguousarray(t), cv2.TM_CCOEFF_NORMED, mask=np.ascontiguousarray(m))
        scores[name] = float(np.nan_to_num(r).max())
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    return ranked[0][0], round(ranked[0][1], 4), round(ranked[0][1] - ranked[1][1], 4)


def main():
    F = faces()
    want = collections.defaultdict(list)                 # video -> [(t_read, file, scenario_id, t)]
    for f in sorted(glob.glob(os.path.join(ARCHIVE, 'rebuild', 'annotated', 'ch00[1-9]_s*[0-9].json'))):
        units = {}
        for x in json.load(open(f, encoding='utf-8')):
            s = x.get('_src') or {}
            if len(x['branch_list']) != 2 or not all(b['msg_quote_subject'] for b in x['branch_list']):
                continue
            for c in s.get('copies') or [{'video': s['video'], 't': s['t']}]:
                u = units.setdefault(c['video'], {round(u['start'], 2): u for u in
                                                  json.load(open(os.path.join(ARCHIVE, 'ocr_units', c['video'] + '.json'), encoding='utf-8'))})
                unit = u.get(round(c['t'], 2))
                if unit:
                    for back in BEFORE_PRESS:
                        want[c['video']].append((unit['end'] - back, os.path.basename(f), x['scenario_id'], c['t']))
    found = collections.defaultdict(dict)
    for v in sorted(want):
        fr = Frames(os.path.join(ARCHIVE, 'recordings', v + '.mp4'))
        for tr, f, sid, t in sorted(want[v]):
            im = fr.at(tr)
            if im is None:
                continue
            panel = cv2.cvtColor(im[:, PANEL_X:PANEL_X + PW], cv2.COLOR_BGR2GRAY).astype(np.float32)
            got = [read(panel, k, F) for k in (0, 1)]
            key = (sid, v, t)
            old = found[f].get(key)
            if not old or sum(g[1] for g in got) > sum(g[1] for g in old):
                found[f][key] = got
        print(v, len(want[v]) // len(BEFORE_PRESS), 'choice sightings', flush=True)
    out = {f: [{'scenario_id': sid, 'video': v, 't': t, 'faces': got} for (sid, v, t), got in sorted(d.items())]
           for f, d in found.items()}
    json.dump(out, open(os.path.join(ARCHIVE, 'detect', 'faces.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
