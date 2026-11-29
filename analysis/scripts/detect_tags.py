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
  best    less sure, the likeliest by score, scene and speaker
  open    not decided: apply_detections.py keeps what it had

usage (venv python): detect_tags.py <N | section file ...> [--fresh]    decide: detect_tags.py decide <N | files>
"""
import collections, json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, cv2
import matcher_lib as ml

NEUTRAL = 'adv_bg155a_prison'
NEAR, LEAD, TIE, EMPTY_LEAD, SCORE_MIN, EMPTY_MIN, SAME = 8, 0.10, 0.06, 0.15, 0.5, 0.85, 0.012      # (right picks score 0.6-0.98; a wrong one at 0.36)
OPT_LEAD = 0.06
SPEAKER_NEAR = 0.15                             # the speaker's card this close behind another character's takes the line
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


def variants(cid):
    """Options that change the picture so much that the model is not found without them: the beaten Subaru, a collar off."""
    want = ('face_option01_on', 'face_option03_on') if cid.startswith('subaru') else ()
    if '_prison' in cid or cid in ('zelga01', 'prisoner01', 'prisoner02'):
        want += ('face_option05_off', 'option01_off')
    return [f'{cid}@{o}' for o in want if f'ac_{cid}_{o}' in ml.models()[cid]]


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
    want = {bg: set(ids) | {v for i in ids if i for v in variants(i)} for bg, ids in want.items()}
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
        cid, _, opt = i.partition('@')
        P = poses(cid) if not opt else [['act_normal_w', 1], ['act_normal_w', 2.5]]
        n = len(P) * len(bgs)
        if size and size + n > CHUNK:
            batches.append(jobs)
            jobs, size = [], 0
        jobs.append({'name': 'C_' + i, 'id': cid, 'key': i, 'bgs': bgs, 'poses': P, **({'option': f'AC_{cid}_{opt}'} if opt else {})})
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
                shown = a.mean((1, 2, 3)) > .01          # a blank render would match every empty screen
                if not shown.all():
                    print(f"  blank renders of {j['key']} on {bg}: {int((~shown).sum())}", flush=True)
                    if not shown.any():
                        continue
                    x, a = x[shown], a[shown]
                base = np.load(os.path.join(img_dir, bg + '.npy')).astype(np.float32)
                got[bg][j['key']] = tagger(list((x[..., :3] * a + base * (1 - a) + .5).astype(np.uint8)))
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
        self.ids = sorted({o.split('@')[0] for o in own})
        self.keys = sorted(set(own))                 # a model and its option variants apart
        self.own = np.array([self.keys.index(o) for o in own])
        self.of = np.array([self.ids.index(k.split('@')[0]) for k in self.keys])

    def __call__(self, f, sub=0):
        f = (f.astype(np.float32) - sub)[:, self.keep]
        f = (f - self.mu) / self.sd
        f /= np.linalg.norm(f, axis=1, keepdims=True)
        c = self.q @ f.T
        r = np.full((len(self.keys), c.shape[1]), -9., np.float32)
        np.maximum.at(r, self.own, c)
        m = np.full((len(self.ids), c.shape[1]), -9., np.float32)
        np.maximum.at(m, self.of, r)
        best = m.max(0)                          # a frame no card fits (the reply bubble, a wipe) against ones that do
        k = best >= best.max() - .2
        self.raw = r[:, k].mean(1)
        return m[:, k].mean(1)

    def option(self, cid):
        """(option, its lead over the plain model) of the last call's best variant of a model"""
        v = {k.partition('@')[2]: float(x) for k, x in zip(self.keys, self.raw) if k.split('@')[0] == cid}
        o = max((x for x in v if x), key=v.get, default='')
        return (o, round(v[o] - v[''], 4)) if o else None


def stack(d, skip=()):
    ids = [i for i in d if i not in skip]
    return np.concatenate([d[i] for i in ids]), [('' if i == 'EMPTY' else i) for i in ids for _ in range(len(d[i]))]


def detect(files):
    t0 = time.time()
    tagger = Tagger()
    L = ml.lines(files)
    keys = ml.only_keys()
    if keys is not None:                 # --keys: only these lines are tagged and scored; the rest keep their scores
        L = [l for l in L if l['key'] in keys]
    bgs = sorted({l['bg'] for l in L})
    print(f'{len(files)} sections, {len(L)} lines, {len(bgs)} backgrounds', flush=True)
    tag_renders(tagger, {NEUTRAL: set(ml.models()) | {''}, **{b: {''} for b in bgs if b != NEUTRAL}})
    N = load_bg(NEUTRAL)
    z, own = stack({k: v for k, v in N.items() if k == 'EMPTY' or k.split('@')[0] in ml.models()}, skip=('EMPTY',))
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
    per, opts = collections.defaultdict(dict), collections.defaultdict(dict)
    for bg in near:
        d = load_bg(bg)
        z, own = stack({k: v for k, v in d.items() if k == 'EMPTY' or k.split('@')[0] in ml.models()})
        sc = Scorer(z, own)
        for l in L:
            if l['bg'] == bg and l['key'] in tags:
                s = sc(tags[l['key']])
                o = np.argsort(-s)[:12]
                per[l['file']][l['key']] = [[sc.ids[i], round(float(s[i]), 4)] for i in o]
                v = sc.option(sc.ids[o[0]])
                if v:
                    opts[l['file']][l['key']] = v
    for f in files:
        for name, got in ((f, per.get(f, {})), (f + '.options', opts.get(f, {}))):
            p = os.path.join(OUT, 'scores', name)
            if keys is not None and os.path.exists(p):      # --keys: added to the section's saved scores
                got = {**ml.jload(p), **got}
            ml.write_json(p, got)
    print(f'scored {sum(map(len, per.values()))} lines in {(time.time() - t0) / 60:.1f} min', flush=True)


def decide(files):
    """The overlay from the saved scores (seconds). Nothing here reads the published card: a decision is the scores', the scene's and
    the speaker's."""
    out, hist = {}, collections.Counter()
    SC = {f: ml.jload(os.path.join(OUT, 'scores', f)) if os.path.exists(os.path.join(OUT, 'scores', f)) else {} for f in files}
    LN = {f: [l for l in ml.lines([f]) if l['key'] in SC[f]] for f in files}
    fam = lambda c: ml.family(c) if c else ''
    # whom a speaker label shows, by the clear lines of these sections
    seen = collections.defaultdict(collections.Counter)
    for f in files:
        for l in LN[f]:
            top = SC[f][l['key']]
            if top[0][0] and top[0][1] >= .7 and top[0][1] - top[1][1] >= LEAD:
                seen[l['speaker']][fam(top[0][0])] += 1
    spoken = {s: c.most_common(1)[0][0] for s, c in seen.items() if s and c.most_common(1)[0][1] >= max(5, .6 * sum(c.values()))}
    for f in files:
        S, L = SC[f], LN[f]
        # a scene's evidence for each outfit of a family: mean score over the lines where it is among the first
        ev, sure = collections.defaultdict(list), collections.defaultdict(set)
        for l in L:
            top = S[l['key']]
            for c, s in top:
                if c and top[0][0] and fam(c) == fam(top[0][0]) and s >= top[0][1] - .25:
                    ev[l['scene'], c].append(s - top[0][1])
            if top[0][0] and top[0][1] >= .6 and top[0][1] - top[1][1] >= LEAD:
                sure[l['scene']].add(top[0][0])
        def outfit(l, tied):                    # outfits of one character that tie: the scene's evidence, then the base model
            m = {x: float(np.mean(ev[l['scene'], x])) for x in tied if ev[l['scene'], x]}
            if not m:
                return tied[0]
            near = [x for x in m if m[x] >= max(m.values()) - SAME]
            return max(near, key=lambda x: (x == ml.family(x) + '01', m[x]))
        for l in L:
            top = S[l['key']]
            c, s = top[0]
            lead = s - top[1][1] if len(top) > 1 else 1.
            spk, how = spoken.get(l['speaker']), 'open'
            mine = next(((x, v) for x, v in top if spk and fam(x) == spk and v >= s - SPEAKER_NEAR), None)
            if c == '':
                how = 'clear' if lead >= EMPTY_LEAD and s >= EMPTY_MIN else 'best' if s >= EMPTY_MIN and lead >= .05 else 'open'
            elif mine and fam(c) != spk and s >= SCORE_MIN:     # a look-alike of the speaker (Ram / Rem as children, the triplets)
                c, how = outfit(l, [x for x, v in top if fam(x) == spk and v >= mine[1] - TIE]), 'best'
            elif lead >= LEAD and s >= SCORE_MIN:
                how = 'clear'
            elif s >= SCORE_MIN:
                tied = [x for x, v in top if x and fam(x) == fam(c) and v >= s - TIE]
                other = next((v for x, v in top if fam(x) != fam(c)), -9)
                if s - other >= LEAD:
                    c, how = outfit(l, tied), 'scene'
                elif fam(c) == spk or fam(c) in {fam(x) for x in sure[l['scene']]} or (s >= .7 and s - other >= .05) or (s >= .9 and c):
                    c, how = outfit(l, tied), 'best'
            out[l['key']] = dict(section=f, sid=l['sid'], card=c, lead=round(lead, 4), score=s, how=how, top=top[:5])
        # what is left (choice frames, effects, darkness): the cards decided in this scene first, outfits that tie included; then the
        # speaker's in this section
        used = collections.defaultdict(collections.Counter)
        for l in L:
            e = out[l['key']]
            if e['how'] in ('clear', 'scene') and e['card'] and e['score'] >= .6:
                used[l['scene']][e['card']] += 1
        every = sum(used.values(), collections.Counter())
        for l in L:
            e, top, spk = out[l['key']], S[l['key']], spoken.get(l['speaker'])
            if e['how'] == 'open' and top[0][0] != '' and top[0][1] >= .2:
                s = top[0][1]
                near = [(v, x) for x, v in top if x in used[l['scene']] and (fam(x) == spk if spk else s >= .5) and v >= s - .12] or                        [(v, x) for x, v in top if spk and fam(x) == spk and x in every and v >= s - .06]
                if near:
                    e.update(card=max(near)[1], how='best')
            hist[e['how'] + (' nobody' if e['card'] == '' else '')] += 1
        # an option that changes the face (the beaten Subaru): on for a scene's lines of the card where most read it
        p = os.path.join(OUT, 'scores', f + '.options')
        V, votes = ml.jload(p) if os.path.exists(p) else {}, collections.defaultdict(list)
        for l in L:
            e = out[l['key']]
            if l['key'] in V and e['how'] != 'open' and V[l['key']][0] in ('face_option01_on', 'face_option03_on'):
                votes[l['scene'], e['card']].append((l['key'], *V[l['key']]))
        for (sc, card), R in votes.items():
            on = collections.Counter(o for k, o, v in R if v >= OPT_LEAD)
            for i, (k, o, v) in enumerate(R):
                if sum(on.values()) >= 2 and np.median([x[2] for x in R[max(0, i - 2):i + 3]]) >= OPT_LEAD / 2:
                    out[k]['opt'] = on.most_common(1)[0][0]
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
    a = ml.plain_args()
    only = a and a[0] == 'decide'
    a = a[1:] if only else a
    if not a:
        sys.exit(__doc__)
    fs = [f for x in a for f in (ml.chapter_files(int(x)) if x.isdigit() else [x])]
    if not only:
        detect(fs)
    decide(fs)
