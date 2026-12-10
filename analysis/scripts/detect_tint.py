"""Screens under the client's sepia or negative profile (profileset,<name>; 2026-12-01).

The client's pps_profile_sepia is x*(1-w) + w*lum(x)*colour (ImageEffectSepia: weight 0.829, colour 1 / 0.816 / 0.392,
BT.709 luminance, in gamma space: fitted on cl_lib_b07 at 3/255, and 132b under it matches 5031:60 at 0.999);
pps_profile_negative inverts. It grades the whole scene (background, cards, stills), not the UI. The server data had no
profileset in the chapters seen, and the older survey met none in chapters 0-2, so flashbacks played in full colour.

Two measures, on the frame store's samples of each line (t + 0.5, 1.0, 1.5, 2.0, those before the next line
the recording shows):
  share   the share of lit scene pixels that the sepia formula can produce at all (invert it and ask for a colour in
          range: the weight leaves 0.171 of the original, so almost no ordinary pixel passes). Independent of the
          background, so it holds behind a wide card. Chapter 5: sepia >= 0.985, everything else <= 0.81 but a warm
          evening village (0.94-0.95, which matches its plain background).
  match   the side strips against every background plain, under sepia and inverted, by absolute colour error.
A line is negative when the inverted match is good and far better than the plain one; sepia when the share is at least
SHARE or the sepia match is good and better than the plain one, unless a plain background matches closely. The share alone
does not count while a plain background fits about as well (dim warm rooms and black screens pass the share: 3011's
prison, 1003's vignette). The first sample and at least half of them must agree (the later ones may already show the
next line's scene; a choice menu at the end of a line is not a tint). Flat frames (black, white) and anime clip lines are
left alone.

Output archive/detect/tint.json {lines: {"video|t": {section, scenario_id, profile, share, plain, sepia, negative}}},
one chapter's entries replaced per run; apply_detections.py writes profileset,<name> into command slot 0 of these lines
and profileset,off on the first line after them.

usage: detect_tint.py <chapter> [chapter...] [--show] [--recheck]
--recheck reads again only the lines already in tint.json for these chapters and two lines either side of them (after a
rule change: minutes instead of half an hour a chapter).
"""
import bisect, collections, glob, json, os, sys
import numpy as np, cv2

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # python -I leaves the script's folder out
import detect_bg as bg  # noqa: E402
import frame_store as fs  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
ANN = os.path.join(ROOT, 'archive', 'rebuild', 'annotated')
OUT = os.path.join(ROOT, 'archive', 'detect', 'tint.json')
WEIGHT = 0.829
COLOUR = np.array([0.3915094, 0.8160377, 1.0], np.float32)          # BGR
LUM = np.array([0.0721750, 0.7151522, 0.2126729], np.float32)
SAMPLES = (0.5, 1.0, 1.5, 2.0)
SHARE = 0.985
MATCH, MARGIN, PLAIN_CLOSE = 12.0, 6.0, 5.0       # sepia: error under MATCH and MARGIN under plain; never when plain < PLAIN_CLOSE
SHARE_PLAIN, SHARE_MARGIN = 25.0, 4.5             # the share alone: only when plain fits worse than this, or sepia beats it so
NEG_MATCH, NEG_MARGIN = 20.0, 15.0
FLAT = 8.0                                        # strip contrast under this: a black or white screen


def sepia(x):
    """The profile on BGR float 0..255."""
    return x * (1 - WEIGHT) + WEIGHT * (x @ LUM)[..., None] * COLOUR


def share(panel, slack=12.0):
    """Share of the lit scene pixels (below the bubble, above the buttons) that some colour gives under the profile."""
    y = cv2.resize(panel[330:900, 104:710], (101, 95), interpolation=cv2.INTER_AREA).astype(np.float32)
    ly = y @ LUM
    lx = ly / ((1 - WEIGHT) + WEIGHT * float(COLOUR @ LUM))
    x = (y - WEIGHT * lx[..., None] * COLOUR) / (1 - WEIGHT)
    ok = np.all((x > -slack) & (x < 255 + slack), axis=-1)
    lit = ly >= 25
    return float(ok[lit].mean()) if lit.sum() > 400 else None


def strips_of(panel, strips):
    s = cv2.resize(panel, (bg.PW // 8, bg.PH // 8), interpolation=cv2.INTER_AREA).astype(np.float32)
    return np.concatenate([s[bg.ROWS[0] // 8:bg.ROWS[1] // 8, a // 8:b // 8].reshape(-1, 3) for a, b in strips])


def references(kind):
    """{plain, sepia, negative: [n][pixels][3]} of every background, still and picture, framed as the recordings of
    this kind show them."""
    width, pic, strips = {'st': (bg.ST_BG_W, bg.ST_PIC, bg.ST_STRIPS), 'sb': (bg.SB_BG_W, bg.PIC_SIZE, bg.STRIPS),
                          'k': (bg.BG_W, bg.PIC_SIZE, bg.STRIPS)}[kind]
    height = int(round(width * bg.BG_H / bg.BG_W))
    x0, y0 = (bg.PW - width) // 2, (bg.PH - height) // 2
    out = []
    for p in sorted(glob.glob(os.path.join(bg.BG_DIR, 'adv_bg*.png'))) + sorted(glob.glob(os.path.join(bg.BG_DIR, 'adv_still_*.png'))):
        im = cv2.imread(p)
        if im.shape[0] < 100:
            continue
        h, w = im.shape[:2]
        for crop in ([im[:w * 4 // 3], im[h - w * 4 // 3:]] if h > w * 1.5 else [im]):
            big = cv2.resize(crop, (width, height), interpolation=cv2.INTER_AREA)
            out.append(strips_of(big[-y0:-y0 + bg.PH, -x0:-x0 + bg.PW], strips))
    for p in sorted(glob.glob(os.path.join(bg.PIC_DIR, 'adv_pic_*.png'))):
        panel = np.zeros((bg.PH, bg.PW, 3), np.uint8)
        y, x = bg.PIC_TOP + (bg.PIC_SIZE - pic) // 2, (bg.PW - pic) // 2
        panel[y:y + pic, x:x + pic] = cv2.resize(cv2.imread(p), (pic, pic), interpolation=cv2.INTER_AREA)
        out.append(strips_of(panel, strips))
    plain = np.stack(out)
    return {'plain': plain, 'sepia': sepia(plain), 'negative': 255 - plain}, strips


class Matcher:
    """The smallest colour error of a frame's strips against every reference, per profile (and per image with `full`).
    Consecutive lines mostly show the same strips: the last results are kept and reused while the strips barely differ."""

    def __init__(self, keep=24, same=0.8):
        self.recent, self.keep, self.same = [], keep, same

    def errors(self, R, q):
        for strips, refs, got in self.recent:
            if refs is R and np.abs(strips - q).mean() < self.same:      # one recording kind's references
                return got
        got = {k: np.concatenate([np.abs(A[i:i + 100] - q[None]).mean(axis=(1, 2)) for i in range(0, len(A), 100)])
               for k, A in R.items()}
        self.recent = ([(q, R, got)] + self.recent)[:self.keep]
        return got


class Store:
    def __init__(self):
        self.video, self.index, self.pack = None, None, None

    def frame(self, video, t):
        if video != self.video:
            if self.pack:
                self.pack.close()
            p = os.path.join(fs.STORE, video + '.json')
            self.video = video
            self.index = json.load(open(p)) if os.path.exists(p) else None
            self.pack = open(os.path.join(fs.STORE, video + '.pack'), 'rb') if self.index else None
        if not self.index:
            return None
        e = self.index['frames'].get(str(fs.frame_index(t, self.index['fps'])))
        if not e:
            return None
        self.pack.seek(e[0])
        return cv2.imdecode(np.frombuffer(self.pack.read(e[1]), np.uint8), 1)


def decide(samples):
    """(profile or None, evidence) from a line's samples [(share, plain, sepia, negative)]."""
    neg = [s for s in samples if s[3] < NEG_MATCH and s[3] < s[1] - NEG_MARGIN]
    sep = [s for s in samples if s[1] >= PLAIN_CLOSE and (
        (s[0] is not None and s[0] >= SHARE and (s[1] >= SHARE_PLAIN or s[1] - s[2] >= SHARE_MARGIN))
        or (s[2] < MATCH and s[2] < s[1] - MARGIN))]
    for name, got in (('negative', neg), ('sepia', sep)):
        if got and got[0] is samples[0] and 2 * len(got) >= len(samples):
            s = got[len(got) // 2]
            return name, dict(share=None if s[0] is None else round(s[0], 3), plain=round(s[1], 1), sepia=round(s[2], 1),
                              negative=round(s[3], 1), samples=f'{len(got)}/{len(samples)}')
    return None, None


def main():
    chapters = [int(a) for a in sys.argv[1:] if not a.startswith('--')]
    refs, store, matcher = {}, Store(), Matcher()
    old = json.load(open(OUT, encoding='utf-8'))['lines'] if os.path.exists(OUT) else {}
    names = {f'ch{c:03d}' for c in chapters}
    lines = {k: v for k, v in old.items() if v['section'][:5] not in names}
    key = lambda x: f"{(x.get('_src') or {}).get('video')}|{(x.get('_src') or {}).get('t')}"
    counts, missing, shares = collections.Counter(), 0, []
    starts = collections.defaultdict(list)          # every line start per recording: branches break the file's order
    for c in chapters:
        for p in glob.glob(os.path.join(ANN, f'ch{c:03d}_s*[0-9].json')):
            for x in json.load(open(p, encoding='utf-8')):
                src = x.get('_src') or {}
                if src.get('video') and src.get('t') is not None:
                    starts[src['video']].append(src['t'])
    for v in starts:
        starts[v].sort()
    for c in chapters:
        for p in sorted(glob.glob(os.path.join(ANN, f'ch{c:03d}_s*[0-9].json'))):
            name = os.path.basename(p)
            data = json.load(open(p, encoding='utf-8'))
            marked = [i for i, x in enumerate(data) if key(x) in old]
            near = {j for i in marked for j in range(i - 2, i + 3)}
            for i, x in enumerate(data):
                if '--recheck' in sys.argv and i not in near:
                    continue
                src = x.get('_src') or {}
                v, t = src.get('video'), src.get('t')
                if not v or t is None or x.get('video'):
                    continue
                kind = 'st' if v.startswith(('st_', 'sega_')) else 'sb' if v.startswith('sb_') else 'k'
                if kind not in refs:
                    refs[kind] = references(kind)
                R, strips = refs[kind]
                k = bisect.bisect_right(starts[v], t + 0.05)
                length = starts[v][k] - t if k < len(starts[v]) else None
                samples = []
                for d in [d for d in SAMPLES if length is None or d < length - 0.15] or SAMPLES[:1]:
                    im = store.frame(v, t + d)
                    if im is None:
                        continue
                    q = strips_of(im, strips)
                    if q.std() <= FLAT:
                        continue
                    err = {k: float(e.min()) for k, e in matcher.errors(R, q).items()}
                    samples.append((share(im), err['plain'], err['sepia'], err['negative']))
                if not samples:
                    missing += 1
                    continue
                shares += [s[0] for s in samples if s[0] is not None]
                profile, evidence = decide(samples)
                if profile:
                    counts[(name, profile)] += 1
                    lines[f'{v}|{t}'] = dict(section=name, scenario_id=x['scenario_id'], profile=profile, **evidence)
                    if '--show' in sys.argv:
                        print(name, x['scenario_id'], profile, evidence)
    json.dump(dict(meta=dict(share=SHARE, match=[MATCH, MARGIN, PLAIN_CLOSE], share_alone=[SHARE_PLAIN, SHARE_MARGIN], negative=[NEG_MATCH, NEG_MARGIN]), lines=lines),
              open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('sepia-share histogram [0,.2,.4,.6,.8,.9,.95,.985,1]:',
          np.histogram(shares, bins=[0, .2, .4, .6, .8, .9, .95, .985, 1.001])[0].tolist())
    print(f'{missing} lines without a usable frame (flat or not stored)')
    for (name, profile), n in sorted(counts.items()):
        print(name, profile, n)
    print(sum(counts.values()), 'tinted lines in', ','.join(map(str, chapters)), '->', os.path.relpath(OUT, ROOT))


if __name__ == '__main__':
    main()
