"""Which card (character and outfit) is on screen, by the wd-eva02 tagger (2026-11-25, docs/notes/match-algorithms.md).

A frame and a render are compared by their tag logits (10,861 tags), standardised over the renders. Three frames inside
the line; every story model, default pose and up to four held acts. Two steps:
  1. every model rendered once on a neutral background; frames and renders each with their own background's logits
     subtracted (the right model was in the first 5 of 303 on every test line);
  2. the line's first NEAR models (and the published one) rendered on the line's own background and lighting, and the
     empty background itself ('' = nobody): decided there.
Outfits of a family that tie (TIE) are decided per scene. Reads nothing it changes: lines, backgrounds and times only (the
published card is only added to the candidates).

Output archive/detect/card_tags.json {lines: {key: {section, sid, card, lead, score, how, top: [[card, score], ...]}}}; how:
  clear   leads every other card by LEAD
  scene   a tie between outfits of one family (or close look-alikes), decided over the scene
  open    not decided: apply_detections.py keeps what it had

usage (venv python): detect_tags.py <N | section file ...> [--fresh]    decide: detect_tags.py decide <N | files>
"""
import collections, json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, cv2
import matcher_lib as ml

NEUTRAL = 'adv_bg155a_prison'
NEAR, LEAD, TIE, EMPTY_LEAD, SCORE_MIN, EMPTY_MIN, SAME = 8, 0.10, 0.06, 0.15, 0.5, 0.85, 0.03      # (right picks score 0.6-0.98; a wrong one at 0.36)
OUT = os.path.join(ml.CACHE, 'tags')
CHUNK = 6000                                    # renders per dump run (disk: 0.5 MB each, deleted once tagged)


class Tagger:
    def __init__(self):
        import onnxruntime as ort
        try:
            ort.preload_dlls()
        except Exception:
            pass
        self.s = ort.InferenceSession(os.path.join(ml.CACHE, 'models', 'wd_eva02.onnx'),
                                      providers=['CUDAExecutionProvider', 'CPUExecutionProvider'])
        if 'CUDAExecutionProvider' not in self.s.get_providers():
            print('warning: the tagger runs on the CPU (about 50 times slower)', flush=True)
        self.inp = self.s.get_inputs()[0].name

    def __call__(self, imgs, bs=8):
        out = []
        for i in range(0, len(imgs), bs):
            x = np.stack([cv2.resize(im[56:384], (448, 448), interpolation=cv2.INTER_CUBIC)[..., ::-1].astype(np.float32)
                          for im in imgs[i:i + bs]])
            p = self.s.run(None, {self.inp: x})[0].clip(1e-7, 1 - 1e-7)
            out.append(np.log(p / (1 - p)).astype(np.float16))
        return np.concatenate(out) if out else np.zeros((0, 10861), np.float16)


def poses(cid):
    acts = [m.replace(f'ac_{cid}_', '') for m in ml.models()[cid] if '_act_' in m and not m.endswith('_w')]
    pick = [acts[k] for k in sorted({int(v) for v in np.linspace(0, len(acts) - 1, min(4, len(acts)))})] if acts else []
    return [[None, 0]] + [[a, 2.5] for a in pick]


def bg_path(bg):
    return os.path.join(OUT, 'bg', bg + '.npz')


def load_bg(bg):
    p = bg_path(bg)
    if not os.path.exists(p):
        return {}
    d = np.load(p)
    return {k: d[k] for k in d.files}


def save_bg(bg, d):
    os.makedirs(os.path.join(OUT, 'bg'), exist_ok=True)
    tmp = bg_path(bg)[:-4] + '.tmp.npz'
    np.savez(tmp, **d)
    os.replace(tmp, bg_path(bg))


def tag_renders(tagger, want):
    """want: {bg: set of model ids}; renders and tags what the cache lacks. '' = the background alone."""
    need = {}
    for bg, ids in want.items():
        have = set(load_bg(bg))
        miss = {i for i in ids if (i or 'EMPTY') not in have}
        if miss:
            need[bg] = miss
    if not need:
        return
    img_dir = os.path.join(OUT, 'img')          # the empty backgrounds' pictures, for compositing
    os.makedirs(img_dir, exist_ok=True)
    empties = [bg for bg in need if not os.path.exists(os.path.join(img_dir, bg + '.npy'))]
    if empties:
        jobs = [{'name': f'G{k}', 'id': None, 'bgs': [bg], 'poses': [[None, 0]]} for k, bg in enumerate(empties)]
        ml.dump(jobs, 'tagbg', workers=1)
        for j in jobs:
            np.save(os.path.join(img_dir, j['bgs'][0] + '.npy'), ml.parts(j, j['bgs'][0]).reshape(ml.CH, ml.CW, 4)[..., :3])
    flat = [(i, bg) for bg, ids in need.items() for i in ids if i]
    by_model = collections.defaultdict(list)
    for i, bg in flat:
        by_model[i].append(bg)
    jobs, size, batches = [], 0, []
    for i, bgs in sorted(by_model.items()):
        n = len(poses(i)) * len(bgs)
        if size and size + n > CHUNK:
            batches.append(jobs)
            jobs, size = [], 0
        jobs.append({'name': 'C_' + i, 'id': i, 'bgs': bgs, 'poses': poses(i)})
        size += n
    if jobs:
        batches.append(jobs)
    got = collections.defaultdict(dict)
    for bg, ids in need.items():
        if '' in ids:
            got[bg]['EMPTY'] = tagger([np.load(os.path.join(img_dir, bg + '.npy'))])
    for k, b in enumerate(batches):
        t = time.time()
        ml.dump(b, 'tagcards')
        n = 0
        for j in b:
            for bg in j['bgs']:
                x = ml.parts(j, bg).reshape(-1, ml.CH, ml.CW, 4).astype(np.float32)
                a = x[..., 3:] / 255
                base = np.load(os.path.join(img_dir, bg + '.npy')).astype(np.float32)
                got[bg][j['id']] = tagger(list((x[..., :3] * a + base * (1 - a) + .5).astype(np.uint8)))
                n += len(x)
        print(f'  renders {k + 1}/{len(batches)}: {n} tagged in {time.time() - t:.0f} s', flush=True)
        for bg in list(got):
            save_bg(bg, {**load_bg(bg), **got.pop(bg)})
    for bg in list(got):
        save_bg(bg, {**load_bg(bg), **got.pop(bg)})


def frame_tags(tagger, f, L):
    """Logits of up to three frames inside each line, at its first sighting that has frames: {key: [n][tags]}."""
    p = os.path.join(OUT, 'frames', f[:-5] + '.npz')
    have = {}
    if os.path.exists(p) and '--fresh' not in sys.argv:
        d = np.load(p)
        have = dict(zip(d['keys'].tolist(), np.split(d['z'], np.cumsum(d['n'])[:-1]))) if len(d['keys']) else {}
    todo = [l for l in L if l['key'] not in have]
    ims, own = [], []
    for l in todo:
        for video, t in l['sights']:
            m = [g for g in ml.moments(t, ml.line_end(video, t)) if g >= .5] or ml.moments(t, ml.line_end(video, t))
            pick = [m[k] for k in sorted({len(m) // 4, len(m) // 2, len(m) - 1})]
            fr = [x for x in (ml.frames(video).frame(t + g) for g in pick) if x is not None]
            if fr:
                ims += fr
                own += [l['key']] * len(fr)
                break
    if ims:
        z = tagger(ims)
        own = np.array(own)
        for k in dict.fromkeys(own.tolist()):
            have[k] = z[own == k]
        os.makedirs(os.path.dirname(p), exist_ok=True)
        keys = list(have)
        np.savez(p, keys=np.array(keys), n=np.array([len(have[k]) for k in keys]), z=np.concatenate([have[k] for k in keys]))
    return have


class Scorer:
    def __init__(self, z, own, sub=None):
        z = z.astype(np.float32) - (0 if sub is None else sub)
        self.keep = z.max(0) > -2.5 if sub is None else z.std(0) > .3
        self.mu, self.sd = z[:, self.keep].mean(0), z[:, self.keep].std(0) + .3
        q = (z[:, self.keep] - self.mu) / self.sd
        self.q = q / np.linalg.norm(q, axis=1, keepdims=True)
        self.ids = sorted(set(own))
        self.own = np.array([self.ids.index(o) for o in own])

    def __call__(self, f, sub=0):
        f = (f.astype(np.float32) - sub)[:, self.keep]
        f = (f - self.mu) / self.sd
        f /= np.linalg.norm(f, axis=1, keepdims=True)
        c = self.q @ f.T
        m = np.full((len(self.ids), c.shape[1]), -9., np.float32)
        np.maximum.at(m, self.own, c)
        return m.mean(1)


def stack(d, skip=()):
    ids = [i for i in d if i not in skip]
    return np.concatenate([d[i] for i in ids]), [('' if i == 'EMPTY' else i) for i in ids for _ in range(len(d[i]))]


def detect(files):
    t0 = time.time()
    tagger = Tagger()
    L = ml.lines(files)
    bgs = sorted({l['bg'] for l in L})
    print(f'{len(files)} sections, {len(L)} lines, {len(bgs)} backgrounds', flush=True)
    tag_renders(tagger, {NEUTRAL: set(ml.models()) | {''}, **{b: {''} for b in bgs if b != NEUTRAL}})
    N = load_bg(NEUTRAL)
    z, own = stack({k: v for k, v in N.items() if k == 'EMPTY' or k in ml.models()}, skip=('EMPTY',))
    first = Scorer(z, own, sub=N['EMPTY'][0].astype(np.float32))
    by_file = collections.defaultdict(list)
    for l in L:
        by_file[l['file']].append(l)
    tags, near, missing = {}, collections.defaultdict(set), 0
    empty = {b: load_bg(b)['EMPTY'][0].astype(np.float32) for b in bgs}
    for k, f in enumerate(files):
        fz = frame_tags(tagger, f, by_file[f])
        for l in by_file[f]:
            if l['key'] not in fz:
                missing += 1
                continue
            tags[l['key']] = fz[l['key']]
            s = first(fz[l['key']], empty[l['bg']])
            top = [first.ids[i] for i in np.argsort(-s)[:NEAR]]
            l['near'] = top
            near[l['bg']] |= set(top) | {c.strip() for c in l['character'].split('\n') if c.strip() in ml.models()}
        print(f'  frames {k + 1}/{len(files)} {f} {time.time() - t0:.0f} s', flush=True)
    tag_renders(tagger, {b: ids | {''} for b, ids in near.items()})
    if missing:
        print(f'  {missing} lines have no stored frame', flush=True)
    os.makedirs(os.path.join(OUT, 'scores'), exist_ok=True)
    per = collections.defaultdict(dict)
    for bg in near:
        d = load_bg(bg)
        z, own = stack({k: v for k, v in d.items() if k == 'EMPTY' or k in ml.models()})
        sc = Scorer(z, own)
        for l in L:
            if l['bg'] == bg and l['key'] in tags:
                s = sc(tags[l['key']])
                o = np.argsort(-s)[:12]
                per[l['file']][l['key']] = [[sc.ids[i], round(float(s[i]), 4)] for i in o]
    for f in files:
        ml.write_json(os.path.join(OUT, 'scores', f), per.get(f, {}))
    print(f'scored {sum(map(len, per.values()))} lines in {(time.time() - t0) / 60:.1f} min', flush=True)


def decide(files):
    """The overlay from the saved scores (seconds)."""
    out, hist = {}, collections.Counter()
    for f in files:
        p = os.path.join(OUT, 'scores', f)
        S = ml.jload(p) if os.path.exists(p) else {}
        L = [l for l in ml.lines([f]) if l['key'] in S]
        # a scene's evidence for each outfit of a family: mean score over the lines where it is among the first
        ev = collections.defaultdict(list)
        for l in L:
            top = S[l['key']]
            for c, s in top:
                if c and top[0][0] and ml.family(c) == ml.family(top[0][0]) and s >= top[0][1] - .25:
                    ev[l['scene'], c].append(s - top[0][1])
        for l in L:
            top = S[l['key']]
            c, s = top[0]
            lead = s - top[1][1] if len(top) > 1 else 1.
            how = 'open'
            if c == '':
                how = 'clear' if lead >= EMPTY_LEAD and s >= EMPTY_MIN else 'open'
            elif lead >= LEAD and s >= SCORE_MIN:
                how = 'clear'
            elif s >= SCORE_MIN:
                tied = [x for x, v in top if v >= s - TIE]
                other = next((v for x, v in top if x == '' or ml.family(x) != ml.family(c)), -9)
                if all(x and ml.family(x) == ml.family(c) for x in tied) and s - other >= LEAD:
                    # outfits of one character: the scene's evidence; a tie there too keeps the published outfit, else the base
                    m = {x: float(np.mean(ev[l['scene'], x])) for x in tied if ev[l['scene'], x]}
                    best = max(m.values())
                    near = [x for x in m if m[x] >= best - SAME]
                    pub = [x.strip() for x in l['character'].split('\n')]
                    c = next((x for x in near if x in pub), None) or (max(near, key=lambda x: (x == ml.family(x) + '01', m[x])))
                    how = 'scene'
            hist[how + (' nobody' if c == '' else '')] += 1
            out[l['key']] = dict(section=f, sid=l['sid'], card=c, lead=round(lead, 4), score=s, how=how, top=top[:5])
    ml.merge_overlay('card_tags.json', files, out, 'Which card is on screen, by the wd-eva02 tagger (detect_tags.py; docs/notes/match-algorithms.md)')
    n = max(1, len(out))
    cards = collections.Counter(e['card'] for e in out.values() if e['how'] != 'open')
    print(f'{len(out)} lines: {dict(hist)}; most read: {cards.most_common(6)}')
    # sanity: one card on most lines, or hardly anything decided, means the renders or frames broke
    if len(out) >= 200:
        if hist['open'] + hist['open nobody'] > .5 * n:
            sys.exit('check failed: more than half of the lines are not decided')
        if cards and cards.most_common(1)[0][1] > .6 * n:
            sys.exit(f'check failed: {cards.most_common(1)[0]} on more than 60% of the lines')


if __name__ == '__main__':
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    only = a and a[0] == 'decide'
    a = a[1:] if only else a
    if not a:
        sys.exit(__doc__)
    fs = [f for x in a for f in (ml.chapter_files(int(x)) if x.isdigit() else [x])]
    if not only:
        detect(fs)
    decide(fs)
