"""Lines whose bubble on screen contradicts their speaker (2026-12-01): a narration box under a line with a speaker.

The client draws the navy narration box for a line without msg_character and the pale speech bubble otherwise, so a
narration line that kept the speaker of the dash bubble before it (the server row it matched) shows a name and a speech
bubble the game never showed (chapter 5: 29 lines the earlier clean-up missed).

Each recording kind gets two templates, the persistent edges of the speech bubble and of the narration box, learned from
held lines. A line is listed when at least one of its samples (t + 0.5, 1.0, 1.5 s, the moments the frame store keeps) reads as
narration, none as speech, and the line has a speaker. The list is a list of candidates: look at every one on a frame
(a short narration line may already show the next bubble, and dark scenes behind a tapped-through recording read badly).
It does not find them all: most speech samples of the straightbet recordings read as neither.

Output archive/detect/box_check_ch<N>.json [{section, scenario_id, speaker, text, video, t}].

usage: check_boxes.py <chapter> [chapter...]
"""
import collections, glob, json, os, random, sys
import numpy as np, cv2

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # python -I leaves the script's folder out
import frame_store as fs  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
ANN = os.path.join(ROOT, 'archive', 'rebuild', 'annotated')
DET = os.path.join(ROOT, 'archive', 'detect')
SAMPLES = (0.5, 1.0, 1.5)
SCORE, MARGIN = 0.85, 0.15      # a sample reads as a box: this share of its template's edges, and this far over the other
TRAIN = 90                      # held lines per template
# the frame of each box in the half-size crop edges() gives: outer rectangle minus inner one (rows, columns). The text and
# the name tab stay out of the templates (most speech lines are スバル's, so the name was part of the speech outline).
RING = {False: ((14, 92, 34, 344), (25, 79, 48, 330)), True: ((14, 108, 38, 344), (24, 79, 66, 314))}


def ring(speaking):
    (a, b, c, d), (e, f, g, h) = RING[speaking]
    m = np.zeros((120, 377), bool)
    m[a:b, c:d] = True
    m[e:f, g:h] = False
    return m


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


def edges(f):
    g = cv2.cvtColor(f[60:300, 30:784], cv2.COLOR_BGR2GRAY).astype(np.float32)
    g = cv2.resize(g, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)
    return np.stack([np.abs(cv2.Sobel(g, cv2.CV_32F, 1, 0)), np.abs(cv2.Sobel(g, cv2.CV_32F, 0, 1))])


def kind_of(v):
    return 'st' if v.startswith(('st_', 'sega_')) else 'sb' if v.startswith('sb_') else 'k'


def lines_of(chapter):
    out = []
    for p in sorted(glob.glob(os.path.join(ANN, f'ch{chapter:03d}_s*[0-9].json'))):
        for x in json.load(open(p, encoding='utf-8')):
            s = x.get('_src') or {}
            if s.get('t') is not None and s.get('video') and not x.get('video'):
                out.append(dict(section=os.path.basename(p), scenario_id=x['scenario_id'], speaker=x['msg_character'],
                                text=x['msg_text'], video=s['video'], t=s['t'],
                                inserted=bool((s.get('override') or {}).get('inserted'))))
    return out


def templates(lines, store):
    """{(kind, has speaker): (median edges, mask)} from held lines with full sentences."""
    random.seed(1)
    T = {}
    for kind in sorted({kind_of(x['video']) for x in lines}):
        for speaking in (False, True):
            pool = [x for x in lines if kind_of(x['video']) == kind and bool(x['speaker']) == speaking
                    and len(x['text']) > 8 and not x['inserted'] and not x['text'].startswith('――')]
            got = []
            for x in sorted(random.sample(pool, min(TRAIN, len(pool))), key=lambda x: x['video']):
                f = store.frame(x['video'], x['t'] + 1.0)
                if f is not None:
                    got.append(edges(f))
            med = np.median(np.stack(got), axis=0)
            T[kind, speaking] = (med, (med > np.maximum(25, np.percentile(med, 95, axis=(1, 2)))[:, None, None]) & ring(speaking))
            print(f'template {kind} {"speech" if speaking else "narration"}: {len(got)} frames, '
                  f'{int(T[kind, speaking][1].sum())} edge pixels', flush=True)
    return T


def main():
    chapters = [int(a) for a in sys.argv[1:]]
    store = Store()
    by = {c: lines_of(c) for c in chapters}
    T = templates([x for c in chapters for x in by[c]], store)
    for c in chapters:
        out, hist = [], collections.Counter()
        for x in sorted(by[c], key=lambda x: (x['video'], x['t'])):
            kind, seen = kind_of(x['video']), set()
            for d in SAMPLES:
                f = store.frame(x['video'], x['t'] + d)
                if f is None:
                    continue
                g = edges(f)
                score = {s: float(np.mean(g[T[kind, s][1]] > T[kind, s][0][T[kind, s][1]] * 0.33)) for s in (False, True)}
                w = max(score, key=score.get)
                if score[w] >= SCORE and score[w] - score[not w] >= MARGIN:
                    seen.add(w)
            read = 'both' if len(seen) == 2 else 'neither' if not seen else 'speech' if True in seen else 'narration'
            hist['speaker' if x['speaker'] else 'no speaker', read] += 1
            if x['speaker'] and read == 'narration':
                out.append({k: x[k] for k in ('section', 'scenario_id', 'speaker', 'text', 'video', 't')})
        path = os.path.join(DET, f'box_check_ch{c}.json')
        json.dump(out, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print(f'chapter {c}: box read per line {dict(sorted(hist.items()))}')
        print(f'{len(out)} lines with a speaker over a narration box -> {os.path.relpath(path, ROOT)}')


if __name__ == '__main__':
    main()
