"""Compare a real-client capture with the gameplay recordings, line by line (S4, 2026-11-15).

The client renders exactly the scenario data it is served, so where its frame differs from the recording of the same
line, the data is wrong (or the recording shows another route). Lines come from client_lines.py (counts must match the
expected path). For each line, the client frame and the recording frame 1.0 s after the line starts are brought into the
pipeline's panel geometry (814x1080) and compared on two regions, grey, at 1/4 size: the scene (detect.js CARD_REGION)
and the text area. Recording: a くりあ copy of the line if there is one (auto x1, like the client), else straightbet.

usage: client_compare.py <capture name> <section file in archive/rebuild/annotated>
  -> archive/client_caps/<name>/compare.json and compare_sheet.jpg (the 24 lowest scene scores, client | recording)
"""
import glob, json, os, sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client_frames  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
CAPS = os.path.join(ROOT, 'archive', 'client_caps')
PANEL_X, PW, PH = 552, 814, 1080
AT = 1.0
SCENE = (0.14, 0.24, 0.86, 0.9)
TEXT = (0.05, 0.08, 0.95, 0.23)


def panel_from_client(fr):
    return cv2.resize(fr[:1440], (PW, PH), interpolation=cv2.INTER_AREA)


def region(p, box):
    x0, y0, x1, y1 = box
    g = cv2.cvtColor(cv2.resize(p, (PW // 4, PH // 4), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
    h, w = g.shape
    r = g[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)].astype(np.float32)
    r -= r.mean()
    return r / (np.linalg.norm(r) + 1e-6)


def recording_frame(video, t):
    paths = glob.glob(os.path.join(ROOT, 'archive', 'recordings', video + '*'))
    if not paths:
        return None
    cap = cv2.VideoCapture(paths[0])
    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
    ok, fr = cap.read()
    return fr[:, PANEL_X:PANEL_X + PW] if ok else None


def main():
    name, section = sys.argv[1], sys.argv[2]
    cap_dir = os.path.join(CAPS, name)
    meta = client_frames.load_meta(cap_dir)
    lines = json.load(open(os.path.join(cap_dir, 'lines.json'), encoding='utf-8'))
    path, found = lines['expected_path'], lines['found']
    if len(path) != len(found):
        print(f'WARNING: {len(found)} lines found for {len(path)} expected; pairing the first {min(len(path), len(found))}')
    ann = {x['scenario_id']: x for x in json.load(open(os.path.join(ROOT, 'archive', 'rebuild', 'annotated', section),
                                                       encoding='utf-8'))}
    frame_at = client_frames.FrameAt(cap_dir, meta)
    rows, tiles = [], []
    for sid, f in zip(path, found):
        src = ann.get(sid, {}).get('_src') or {}
        cands = [c for c in [src] + (src.get('copies') or []) if c.get('video') and c.get('t') is not None]
        cands.sort(key=lambda c: c['video'].startswith('sb_'))       # くりあ first
        row = {'scenario_id': sid, 'client_t': round(f['start'], 2)}
        cf = frame_at(f['start'] + AT)
        if not cands or cf is None:
            row['skipped'] = 'no recording' if not cands else 'no client frame'
            rows.append(row)
            continue
        c = cands[0]
        rf = recording_frame(c['video'], c['t'] + AT)
        if rf is None:
            row['skipped'] = 'recording missing'
            rows.append(row)
            continue
        cp = panel_from_client(cf)
        row.update(video=c['video'], rec_t=c['t'],
                   scene=round(float((region(cp, SCENE) * region(rf, SCENE)).sum()), 3),
                   text=round(float((region(cp, TEXT) * region(rf, TEXT)).sum()), 3))
        rows.append(row)
        tiles.append((row['scene'], sid, cp, rf))
    scored = [r for r in rows if 'scene' in r]
    hist = np.histogram([r['scene'] for r in scored], bins=[-1, 0, 0.2, 0.4, 0.6, 0.7, 0.8, 0.9, 1.01])
    print('lines compared', len(scored), 'of', len(rows))
    print('scene correlation histogram', list(zip(hist[1][:-1].round(2).tolist(), hist[0].tolist())))
    json.dump({'section': section, 'at': AT, 'lines': rows}, open(os.path.join(cap_dir, 'compare.json'), 'w',
                                                                  encoding='utf-8'), indent=1)
    tiles.sort(key=lambda x: x[0])
    sheet = []
    for s, sid, cp, rf in tiles[:24]:
        pair = np.hstack([cv2.resize(cp, (203, 270)), cv2.resize(rf, (203, 270))])
        cv2.rectangle(pair, (0, 0), (406, 16), (0, 0, 0), -1)
        cv2.putText(pair, f'{sid}  scene {s:.2f}', (3, 12), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1)
        sheet.append(pair)
    while len(sheet) % 4:
        sheet.append(np.zeros_like(sheet[0]))
    if sheet:
        cv2.imwrite(os.path.join(cap_dir, 'compare_sheet.jpg'),
                    np.vstack([np.hstack(sheet[k:k + 4]) for k in range(0, len(sheet), 4)]), [cv2.IMWRITE_JPEG_QUALITY, 85])


if __name__ == '__main__':
    main()
