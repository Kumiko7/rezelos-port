"""Detect each rebuilt line's background from the recordings.

Every background is rendered the way the game frames it (the square texture
stretched to the screen with 13% overscan, centred: 920x1220 in the 814x1080
recording panel), and so is every anime picture (adv_pic_*: an 814 square at
y=133 on black, like the anime clips), and compared with the recording frame
1 s after the line appeared. Only the side strips are compared (the character card covers the
middle; bubble, points bar and buttons cover the top and bottom). Per-line
scores are smoothed per section with Viterbi so the background only switches
when the evidence holds.

Output: archive/detect/bg.json = {section file: [{scenario_id, t, data, best, score, top}]}
        plain frames also get 'flat' (mean brightness) and 'fog' (see FOG_REGION)
usage: detect_bg.py [annotated section files...]
"""
import collections, glob, json, os, re, sys
import cv2
import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
ARCHIVE = os.path.join(ROOT, 'archive')
BG_DIR = os.path.join(ROOT, 'viewer', 'public', 'bg')
PIC_DIR = os.path.join(ROOT, 'viewer', 'public', 'pic')
PIC_SIZE, PIC_TOP = 814, 133
PANEL_X, PW, PH = 552, 814, 1080
BG_W, BG_H = 920, 1220
# the straightbet recordings' newer game version shows backgrounds larger: 1020 wide
# (sb_vg9Hak9cjxA 0:28.5 matches adv_bg024b_slum at 0.994 against 0.52 at 920)
SB_BG_W = 1020
# the story channel's phone screen shows them 1.0645 larger again against the characters, pictures 0.75 of the size, and
# only x 102-712 of the panel (normalize_recording.py): the strips beside the card are narrower
ST_BG_W, ST_PIC = 1086, 611
D = 4                                   # compare at 1/4 scale
ROWS = (250, 950)
STRIPS = ((0, 190), (624, 814))
ST_STRIPS = ((104, 190), (624, 710))
PIC_SURE = 0.93
SWITCH = 0.2                           # Viterbi cost of changing background between lines
MIN_EVIDENCE = 0.6                      # below this the frame shows something else (anime clip, fade)
EARLY = 0.4                 # s into the line: a second look when the frame at 1 s is plain
FLAT = {'adv_bg001_black': lambda m: m < 12, 'adv_bg001_white': lambda m: m > 243}   # plain screens, by mean
# A near-black frame is either a black screen or the scene under adv_ef_black_fog (dark
# smoke closing in on a dying Subaru), where the middle of the scene still shows faintly.
# 'fog' = the share of the middle with any light in it: 0 on a black screen.
FOG_REGION = (slice(300, 950), slice(100, 714))
FOG_LIT = 4


def mask_vec(panel, strips=STRIPS):
    """Side strips of a 814x1080 BGR panel, downscaled, as a mean-free unit vector."""
    small = cv2.resize(panel, (PW // D, PH // D), interpolation=cv2.INTER_AREA).astype(np.float32)
    parts = [small[ROWS[0] // D:ROWS[1] // D, a // D:b // D] for a, b in strips]
    v = np.concatenate([p.reshape(-1, 3) for p in parts])
    mean, std = float(v.mean()), float(v.std())
    v = v - v.mean(0)                   # per channel: robust to the game's colour grading / fades
    n = np.linalg.norm(v)
    return (v / n).ravel() if std > 6 else None, mean


def render_bgs(bg_w=BG_W, pic=PIC_SIZE, strips=STRIPS):
    names, vecs = [], []
    bg_h = int(round(bg_w * BG_H / BG_W))
    x0, y0 = (PW - bg_w) // 2, (PH - bg_h) // 2
    # story stills (adv_still_*, 3:4 CGs) are framed like backgrounds: a 2026-11-17 scan matched 17 of them on 164
    # line sightings at >= 0.99 with this framing, nothing between 0.8 and 0.95. A still taller than 3:4 (adv_still_001,
    # 1536 x 4616, with a pan prefab) is tried at both ends of its pan.
    for p in sorted(glob.glob(os.path.join(BG_DIR, 'adv_bg*.png'))) + sorted(glob.glob(os.path.join(BG_DIR, 'adv_still_*.png'))):
        im = cv2.imread(p)
        if im.shape[0] < 100:
            continue
        h, w = im.shape[:2]
        crops = [im[:w * 4 // 3], im[h - w * 4 // 3:]] if h > w * 1.5 else [im]
        for crop in crops:
            big = cv2.resize(crop, (bg_w, bg_h), interpolation=cv2.INTER_AREA)
            panel = big[-y0:-y0 + PH, -x0:-x0 + PW]
            v, _ = mask_vec(panel, strips)
            if v is not None:
                names.append(os.path.basename(p)[:-4])
                vecs.append(v)
    for p in sorted(glob.glob(os.path.join(PIC_DIR, 'adv_pic_*.png'))):
        panel = np.zeros((PH, PW, 3), np.uint8)
        y, x = PIC_TOP + (PIC_SIZE - pic) // 2, (PW - pic) // 2
        panel[y:y + pic, x:x + pic] = cv2.resize(cv2.imread(p), (pic, pic), interpolation=cv2.INTER_AREA)
        v, _ = mask_vec(panel, strips)
        if v is not None:
            names.append(os.path.basename(p)[:-4])
            vecs.append(v)
    for n in FLAT:                       # no texture to correlate: scored by brightness instead
        names.append(n)
        vecs.append(np.zeros_like(vecs[0]))
    return names, np.stack(vecs)


class Frames:
    def __init__(self):
        self.caps = {}

    def get(self, video, t):
        cap = self.caps.get(video)
        if cap is None:
            cap = self.caps[video] = cv2.VideoCapture(os.path.join(ARCHIVE, 'recordings', video + '.mp4'))
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, im = cap.read()
        return im[:, PANEL_X:PANEL_X + PW] if ok else None


def viterbi(scores, names):
    """scores: lines x candidates (None rows = no evidence). Returns best index per line."""
    n, k = len(scores), len(names)
    cost = np.zeros(k)
    back = []
    for s in scores:
        s = np.zeros(k) if s is None else s
        stay = cost
        jump = cost.max() - SWITCH
        prev = np.where(stay >= jump, np.arange(k), cost.argmax())
        cost = np.maximum(stay, jump) + s
        back.append(prev)
    path = [int(cost.argmax())]
    for b in reversed(back[1:]):
        path.append(int(b[path[-1]]))
    return path[::-1]


def main():
    files = sys.argv[1:] or sorted(f for f in glob.glob(os.path.join(ARCHIVE, 'rebuild', 'annotated', 'ch*_s*.json'))
                                   if not f.endswith('.videos.json'))
    names, M = render_bgs()
    _, M_sb = render_bgs(SB_BG_W)
    st_names, st_vecs = render_bgs(ST_BG_W, ST_PIC, ST_STRIPS)      # its own list: a texture plain in one framing's strips
                                                                    # and not the other's is left out
    M_st = np.zeros((len(names), st_vecs.shape[1]), st_vecs.dtype)
    best = {}
    for n, v in zip(st_names, st_vecs):
        best.setdefault(n, []).append(v)
    used = collections.Counter()
    for i, n in enumerate(names):
        if used[n] < len(best.get(n, ())):
            M_st[i] = best[n][used[n]]
            used[n] += 1
    print(len(names), 'backgrounds')
    frames = Frames()
    chapter_of = lambda f: re.search(r'ch(\d+)_', os.path.basename(f)).group(1)
    parts = collections.defaultdict(set)
    for g in glob.glob(os.path.join(ARCHIVE, 'rebuild', 'annotated', 'ch*_s*.json')):
        if not g.endswith('.videos.json'):
            parts[chapter_of(g)].update(x['video'][10:13] for x in json.load(open(g, encoding='utf-8')) if x['video'].startswith('adv_movie_'))
    out = {}
    for f in files:
        lines = json.load(open(f, encoding='utf-8'))
        rows, recs = [], []
        # pictures belong to the parts of the story their chapter's anime clips come from
        # (chapter 1: adv_movie_101xx-103xx, so adv_pic_101xxx-103xxx); others are excluded
        allowed = np.array([not n.startswith('adv_pic_') or n[8:11] in parts[chapter_of(f)] for n in names])
        for x in lines:
            src = x.get('_src') or {}
            rec = {'scenario_id': x['scenario_id'], 't': src.get('t'), 'data': x['bg_picture']}
            s = None
            if src.get('video') and src.get('t') is not None and not x['video'] and x['scenario_type'] != 4:
                st = src['video'].startswith(('st_', 'sega_'))
                M_v = M_st if st else M_sb if src['video'].startswith('sb_') else M

                def look(at):
                    """(scores or None, record fields, textured match?) for the frame at t + at"""
                    fr = frames.get(src['video'], src['t'] + at)
                    if fr is None:
                        return None, {}, False
                    v, mean = mask_vec(fr, ST_STRIPS if st else STRIPS)
                    if v is None:
                        got = {'flat': round(mean, 1), 'fog': round(float((fr[FOG_REGION].max(2) > FOG_LIT).mean()), 3)}
                        hit = [n for n, test in FLAT.items() if test(mean)]
                        if not hit:
                            return None, got, False
                        return np.array([1.0 if n == hit[0] else 0.0 for n in names]), {**got, 'top': [(hit[0], 1.0)]}, False
                    raw = M_v @ v
                    # a chapter whose clips the recordings leave out (the story channel, アニメシーンなし) names no parts: a
                    # picture that fills the strips is its own evidence
                    sc = np.where(allowed | (st & (raw >= PIC_SURE)), raw, -1.0)
                    top = np.argsort(-sc)[:3]
                    ok = sc[top[0]] >= MIN_EVIDENCE
                    return (sc if ok else None), {'top': [(names[i], round(float(sc[i]), 3)) for i in top]}, ok

                # the frame 1 s in, unless it matches no texture and one early in the line does:
                # in recordings tapped through, 1 s in can already be the fade to the next line
                # (1003 sb: black at 20.7 s in a line showing Subaru in the street; black at 66 s
                # in a line that shows adv_pic_102001 until 65.9 s)
                s, got, ok = look(1.0)
                if not ok:
                    s2, got2, ok2 = look(EARLY)
                    if ok2:
                        s, got = s2, {**got2, 'early': True}
                rec.update(got)
            rows.append(s)
            recs.append(rec)
        path = viterbi(rows, names)
        for rec, i, s in zip(recs, path, rows):
            rec['best'] = names[i]
            rec['score'] = round(float(s[i]), 3) if s is not None else None
        out[os.path.basename(f)] = recs
        changed = sum(1 for r in recs if r['best'] != r['data'])
        print(f'{os.path.basename(f):24s} {len(recs):4d} lines, {changed} differ from data;',
              ' → '.join(dict.fromkeys(r['best'] for r in recs)))
    os.makedirs(os.path.join(ARCHIVE, 'detect'), exist_ok=True)
    path = os.path.join(ARCHIVE, 'detect', 'bg.json')
    if sys.argv[1:] and os.path.exists(path):          # a partial run updates those sections only
        out = {**json.load(open(path, encoding='utf-8')), **out}
    json.dump(out, open(os.path.join(ARCHIVE, 'detect', 'bg.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
