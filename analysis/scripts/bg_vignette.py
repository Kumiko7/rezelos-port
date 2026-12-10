"""Backgrounds under a white fog vignette (2026-12-02, chapter 8's 8032-8034).

detect_bg compares absolute colours on the side strips, which a white vignette washes out: it picked the Crusch garden
for ~320 lines whose recordings show a trench, a wasteland and a river forest. Here the structure is compared instead:
the grey side strips of the frame and of every plain background (framed as the straightbet / story-channel recordings
show them), high-passed and divided by their local contrast, then Pearson-correlated. A white overlay scales local
contrast, which the division removes. Cards over the strips and the bubble at the top lower the score but not the
ranking; the result is a candidate list, decided on frames.

usage: [BG_ONLY=<file with one background name per line>] bg_vignette.py <out.json> <item> ...      item = "<section>:<id>" or "<section>:<a>-<b>" (published sections)
Output {"<section>:<id>": {"video", "t", "published", "top": [[name, corr], ...3]}}.
"""
import glob, json, os, subprocess, sys
import cv2, numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
BG_DIR = os.path.join(ROOT, 'viewer', 'public', 'bg')
PW, PH = 814, 1080
BG_W = 1086                                  # st recordings: the background's width in the panel (detect_bg.ST_BG_W)
BG_H0, BG_W0 = 1220, 920
import shutil
FFMPEG = os.environ.get('FFMPEG') or shutil.which('ffmpeg') or 'ffmpeg'
PANEL_X = 552
STRIPS = ((0, 190), (624, 814))
Y0, Y1 = 130, 900
DT = 1.0
SCALE = 2


def feat(gray):
    g = gray.astype(np.float32)
    hp = g - cv2.GaussianBlur(g, (0, 0), 6)
    sd = np.sqrt(cv2.GaussianBlur(hp * hp, (0, 0), 14)) + 3.0
    return hp / sd


def strips_feat(gray):
    f = feat(gray)[Y0:Y1:SCALE]
    return np.concatenate([f[:, a:b:SCALE].ravel() for a, b in STRIPS])


def references():
    names, F = [], []
    h = int(round(BG_W * BG_H0 / BG_W0))
    x0, y0 = (PW - BG_W) // 2, (PH - h) // 2
    only = set(open(os.environ['BG_ONLY'], encoding='utf-8').read().split()) if os.environ.get('BG_ONLY') else None
    for p in sorted(glob.glob(os.path.join(BG_DIR, 'adv_bg*.png'))):
        if only is not None and os.path.basename(p)[:-4] not in only:
            continue
        im = cv2.imread(p, cv2.IMREAD_GRAYSCALE)
        if im is None or im.shape[0] < 100 or im.shape[0] > im.shape[1] * 1.5:
            continue
        big = cv2.resize(im, (BG_W, h), interpolation=cv2.INTER_AREA)
        panel = big[-y0:-y0 + PH, -x0:-x0 + PW]
        names.append(os.path.basename(p)[:-4])
        F.append(strips_feat(panel))
    F = np.stack(F)
    F -= F.mean(1, keepdims=True)
    F /= np.linalg.norm(F, axis=1, keepdims=True) + 1e-6
    return names, F


def grab(video, t):
    rec = os.path.join(ROOT, 'archive', 'recordings', video + '.mp4')
    r = subprocess.run([FFMPEG, '-v', 'error', '-ss', f'{t:.3f}', '-i', rec, '-frames:v', '1', '-vf',
                        f'crop={PW}:{PH}:{PANEL_X}:0,format=gray', '-f', 'rawvideo', '-'], capture_output=True)
    if r.returncode or len(r.stdout) != PW * PH:
        return None
    return np.frombuffer(r.stdout, np.uint8).reshape(PH, PW)


def main():
    out, items = sys.argv[1], sys.argv[2:]
    names, F = references()
    res = {}
    for it in items:
        sec, r = it.split(':')
        a, b = (r.split('-') + [r])[:2] if '-' in r else (r, r)
        ann = json.load(open(os.path.join(ROOT, 'archive', 'rebuild', 'annotated', f'ch{int(sec) // 1000:03d}_s{sec}.json'), encoding='utf-8'))
        for x in ann:
            if not (int(a) <= x['scenario_id'] <= int(b)):
                continue
            s = x['_src']
            g = grab(s['video'], s['t'] + DT)
            if g is None:
                continue
            v = strips_feat(g)
            v = v - v.mean()
            v /= np.linalg.norm(v) + 1e-6
            c = F @ v
            top = np.argsort(-c)[:3]
            res[f"{sec}:{x['scenario_id']}"] = {'video': s['video'], 't': s['t'], 'published': x.get('bg_picture'),
                                                 'top': [[names[i], round(float(c[i]), 3)] for i in top]}
    json.dump(res, open(out, 'w', encoding='utf-8'), ensure_ascii=False)
    print(len(res), 'lines ->', out)


if __name__ == '__main__':
    main()
