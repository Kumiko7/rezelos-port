"""Read the memory point values (知識 / 勇気 / ノリ / 魅力) shown at each line of the chapter sections.

The values are white SEGA_MatisseN digits, right-aligned in four boxes of the
points bar. Each box is thresholded to its white ink, split into digit blobs,
and every blob is matched against the digit glyphs of the font atlas the game
uses (viewer/public/fonts/SEGA_MatisseN_v2-B). Every sighting of every line is
read at MOMENTS after it appears, each box keeping its best match; readings whose every digit matches with at least MIN_SCORE are kept
(the bar can be covered, fading or mid-animation).

Output: archive/detect/points.json = {section file: [{t, video, points, score}]}
usage: detect_points.py [annotated section files...]
  (with files: only those sections, merged into points.json; a later chapter must not re-read the locked
  chapters 0-1, whose readings vary slightly from run to run: 2026-11-20, three chapter-1 sections moved)
"""
import collections, glob, json, os, re, sys
import cv2
import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
ARCHIVE = os.path.join(ROOT, 'archive')
FONT = os.path.join(ROOT, 'viewer', 'public', 'fonts', 'SEGA_MatisseN_v2-B')
PANEL_X, PW = 552, 814
ENDS = (244, 392, 540, 688)          # right edge of each value in the recording panel
ROWS = (34, 66)                      # digit rows (the bar's white edge is above)
INK = 215
INK_REL, LIFT = 200, 18               # the relative test: this white, this much above the 15 px mean
# the story channel's phone captures (st_*, upscaled to the panel) draw thinner, greyer digits: at the thresholds above
# a 0 falls apart into 「11」 and a 1 loses its serifs (2026-12-01). Each box is read at all of PHONE_INKS (a bright
# background needs the high ones) and a bare stem counts as a 1: 82 of 90 chapter-5 choice readings pass MIN_SCORE
# (39 with one threshold), none of those that passed before changed value
PHONE_INKS = ((180, 165, 15), (170, 160, 12), (150, 140, 8), (215, 200, 18), (230, 215, 25))
SIZE = (16, 24)                      # blobs and glyphs are compared at this size
MIN_SCORE = 0.7
MOMENTS = (0.5, 1.0, 1.5, 2.5)     # s after a line appears
SEEK_GAP = 8.0                     # s: further ahead than this, seek instead of decoding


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


def stem(b, blobs):
    """A phone capture's 1 without its serifs: a narrow solid bar as tall as the digits beside it."""
    x, y, w, h, area = b
    tall = max(blobs, key=lambda o: o[2])
    return 3 <= w <= 7 and 18 <= h <= 26 and area >= 0.6 * w * h and (tall[2] <= 7 or (abs(y - tall[1]) <= 3 and abs(h - tall[3]) <= 3))


def blobs_to_value(ink, G, phone=False):
    n, lab, stats, _ = cv2.connectedComponentsWithStats(ink, 8)
    blobs = sorted((s for s in stats[1:] if s[3] >= 10 and s[4] >= 12), key=lambda s: s[0])
    digits, worst = '', 1.0
    for b in blobs:
        x, y, w, h, _ = b
        if phone and stem(b, blobs):
            d, s = '1', 0.9
        else:
            v = norm(lab[y:y + h, x:x + w] > 0)
            d, s = max(((d, float(v @ g)) for d, g in G.items()), key=lambda p: p[1])
        digits += d
        worst = min(worst, s)
    return (int(digits) if digits else None), round(worst, 3)


def read_value(panel, end, G, phone=False):
    """The value right-aligned at end: its white ink, taken two ways (absolutely white;
    or white and brighter than its surroundings, which holds over a bright sky where
    the first catches the background), keeping the better-matching reading."""
    box = panel[ROWS[0]:ROWS[1], end - 60:end + 16]
    g = cv2.cvtColor(box, cv2.COLOR_BGR2GRAY).astype(np.float32)
    reads = []
    for ink, rel, lift in PHONE_INKS if phone else ((INK, INK_REL, LIFT),):
        plain = (box.min(axis=2) > ink).astype(np.uint8)
        local = ((box.min(axis=2) > rel) & (g - cv2.blur(g, (15, 15)) > lift)).astype(np.uint8)
        reads += [blobs_to_value(plain, G, phone), blobs_to_value(local, G, phone)]
    return max(reads, key=lambda r: (r[0] is not None, r[1]))


class Frames:
    """Frames of one recording in time order: decodes forward, seeking only across gaps
    (one seek per frame read made a full run take hours)."""

    def __init__(self, path):
        self.cap = cv2.VideoCapture(path)
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 30
        self.pos = -1                                   # index of the last decoded frame

    def at(self, t):
        want = int(round(t * self.fps))
        if want <= self.pos or want - self.pos > SEEK_GAP * self.fps:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, want)
            self.pos = want - 1
        while self.pos < want - 1:
            self.cap.grab()
            self.pos += 1
        ok, im = self.cap.read()
        self.pos += 1
        return im if ok else None


def main():
    G = glyphs()
    files = sys.argv[1:] or sorted(glob.glob(os.path.join(ARCHIVE, 'rebuild', 'annotated', 'ch00[1-9]_s*[0-9].json')))
    # every sighting of every line: the main one gives the bar per line; the others
    # (straightbet replays of other options) give each option's reward
    want = collections.defaultdict(set)                # video -> {sighting t}
    owners = collections.defaultdict(list)             # (video, t) -> section files
    for f in files:
        for x in json.load(open(f, encoding='utf-8')):
            s = x.get('_src') or {}
            if s.get('t') is None or x['video'] or x['scenario_type'] == 4:
                continue
            for c in s.get('copies') or [{'video': s['video'], 't': s['t']}]:
                want[c['video']].add(c['t'])
                owners[(c['video'], c['t'])].append(os.path.basename(f))
    out = {os.path.basename(f): [] for f in files}
    for v in sorted(want):
        fr = Frames(os.path.join(ARCHIVE, 'recordings', v + '.mp4'))
        n = 0
        for t in sorted(want[v]):
            best = [(None, 0.0)] * 4                   # each box from its best moment
            for dt in MOMENTS:
                im = fr.at(t + dt)
                if im is None:
                    continue
                vals = [read_value(im[:, PANEL_X:PANEL_X + PW], e, G, v.startswith(('st_', 'sega_'))) for e in ENDS]
                best = [nv if nv[0] is not None and nv[1] > b[1] else b for nv, b in zip(vals, best)]
            score = min(sc for _, sc in best) if all(val is not None for val, _ in best) else 0
            if score >= MIN_SCORE:
                n += 1
                for f in set(owners[(v, t)]):
                    out[f].append({'t': t, 'video': v, 'points': [val for val, _ in best], 'score': round(score, 3)})
        print(v, f'{n}/{len(want[v])} sightings read', flush=True)
    for f in out:
        out[f].sort(key=lambda r: (r['video'], r['t']))
    path = os.path.join(ARCHIVE, 'detect', 'points.json')
    if sys.argv[1:] and os.path.exists(path):          # a partial run updates those sections only
        out = {**json.load(open(path)), **out}
    json.dump(out, open(path + '.tmp', 'w'), indent=1)     # applies of a running pipeline read this file
    os.replace(path + '.tmp', path)


if __name__ == '__main__':
    main()
