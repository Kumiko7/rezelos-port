"""D4 playfx, item cut-ins: identify the adv_cutin_item<NNN> picture shown in event strips (detect_fx.py events).

The cut-in is the item's own PNG (frame included) drawn as a square at about 0.11 of its 1024 px size in the 1/4-scale panel. For
each event with the right area / duration, the peak frame of its strip is matched (TM_CCOEFF_NORMED, 3 scales) against all item pictures;
the best and second-best item and their scores are kept. A cut-in is a best score >= 0.85 with the second best below 0.8 (histogram printed).
Output: archive/detect/fx_cutin.json.   usage: detect_cutin.py [--extract]
"""
import glob, json, os, sys, collections
import cv2
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import detect_fx as d

ASSETS = os.path.join(d.ROOT, 'archive', 'files', 'AssetBundle', 'assets')
TEX = os.path.join(d.SCRATCH, 'cutin')
SCALES = (0.10, 0.11, 0.12)
# the story channel's phone captures (st_, chapters 5-8) draw the picture larger in the normalised frame: best scale 0.13
# on real cut-ins (0.96-0.99 there, 0.84-0.87 at 0.10-0.12), while a false match stays flat (054 at 0.83 on every scale)
PHONE_SCALES = (0.12, 0.13, 0.14)


# cut-ins read on the strips where a sepia tint misleads the colour match (check_detect.CUTIN_READ has the reasons): event -> item.
# 2026-11-28: the cat doll scores 0.84, under the threshold; the red book 034 loses to the blue 084 in colour (0.913 / 0.962)
# but wins on shape (gray 0.985 / 0.972), and its cover shows 034's plate
HAND = {'st_GZoX5YSvgJo|593.833#1': '039', 'st_wlCTyARtGSg|583.500#1': '039',
        'st_8870kE6LxHE|758.167#0': '034', 'st_xNO5KvG9Oo8|777.833#0': '034'}


def scales_of(key):
    return PHONE_SCALES if key.startswith('st_') else SCALES
REVIEWED = ('fx_se_cutin.json', 'fx_rank_cutin.json')   # fx_review.py overlays; their accepted lines join commands.json


def extract():
    import UnityPy
    os.makedirs(TEX, exist_ok=True)
    for p in sorted(glob.glob(os.path.join(ASSETS, 'adv_cutin_item*.png'))):
        for o in UnityPy.load(p).objects:
            if o.type.name == 'Texture2D':
                t = o.read()
                t.image.save(os.path.join(TEX, t.m_Name + '.png'))


def load_items(scales=SCALES):
    items = {}
    for p in sorted(glob.glob(os.path.join(TEX, 'ADV_cutin_item*.png'))):
        t0 = cv2.imread(p, cv2.IMREAD_UNCHANGED)
        a = t0[..., 3:4] / 255.0 if t0.shape[2] == 4 else 1.0
        t0 = (t0[..., :3] * a + 255 * (1 - a)).astype(np.uint8)[100:924, 100:924]
        items[os.path.basename(p)[len('ADV_cutin_item'):-4]] = [cv2.resize(t0, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) for s in scales]
    return items


_SETS = {}


def score_event(job):
    """One event's strip against every item picture at the recording's scales: (key, event, entry or None)."""
    k, e, x, sc_ = job
    if sc_ not in _SETS:
        _SETS[sc_] = load_items(sc_)
    items = _SETS[sc_]
    im = cv2.imread(d.strip_path(k, e))
    if im is None:
        return k, e, None
    sc = []
    for f in (2, 3):                      # two frames of the strip: two thirds in, and the peak
        fr = im[:, f * 204:(f + 1) * 204]
        for name, ts in items.items():
            sc.append((max(float(cv2.matchTemplate(fr, t, cv2.TM_CCOEFF_NORMED).max()) for t in ts), name, f))
    best = {}
    for s, name, f in sc:
        if s > best.get(name, (-2,))[0]:     # -2: a strip every item matches at or below 0 still ranks them
            best[name] = (s, f)
    order = sorted(best.items(), key=lambda kv: -kv[1][0])
    return k, e, dict(key=k, event=e, best=order[0][0], score=round(order[0][1][0], 3), second=order[1][0], score2=round(order[1][1][0], 3),
                      start=x['start'], dur=x['dur'], area=x['area_peak'], **({'scales': list(sc_)} if sc_ != SCALES else {}))


def main():
    if '--extract' in sys.argv:       # the item textures, then a scoring run
        extract()
    sets = {sc: load_items(sc) for sc in (SCALES, PHONE_SCALES)}
    data = json.load(open(d.OUT_EVENTS, encoding='utf-8'))
    out = {}
    ev = [x for x in d.owned_events(data) if 0.08 <= x[2]['area_peak'] <= 0.5 and x[2]['dur'] >= 0.8]
    print(len(sets[SCALES]), 'items;', len(ev), 'candidate events')
    # events scored before keep their scores: their strips may be gone (temp folders), and a re-score of the same strip
    # gives the same numbers (2026-11-20: a full run without the strips left 7 of 2,820 entries)
    p = os.path.join(d.DETECT, 'fx_cutin.json')
    prev = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}
    todo = []
    for k, e, x in ev:
        sc_ = scales_of(k)
        if f'{k}#{e}' in prev and tuple(prev[f'{k}#{e}'].get('scales', SCALES)) == sc_:   # scored at these scales
            out[f'{k}#{e}'] = prev[f'{k}#{e}']
        else:
            todo.append((k, e, x, sc_))
    # CPU work in a pool (2026-11-27: 5,749 phone events re-scored at their own scales, 1.8 s each)
    import multiprocessing as mp
    print(len(todo), 'events to score', flush=True)
    with mp.Pool(min(16, max(1, os.cpu_count() - 4))) as pool:
        for n, (k, e, r) in enumerate(pool.imap_unordered(score_event, todo, chunksize=8)):
            if r is not None:
                out[f'{k}#{e}'] = r
            elif f'{k}#{e}' in prev:            # strip gone: the old score stands
                out[f'{k}#{e}'] = prev[f'{k}#{e}']
            if n % 500 == 0:
                print(n, flush=True)
    out = dict(sorted(out.items()))
    json.dump(out, open(os.path.join(d.DETECT, 'fx_cutin.json'), 'w', encoding='utf-8'), indent=0)
    h, _ = np.histogram([v['score'] for v in out.values()], bins=[0, .5, .6, .7, .8, .85, .9, .95, 1.01])
    print('best-score histogram [0,.5,.6,.7,.8,.85,.9,.95,1]:', h.tolist())


def rescore(out, sets):
    """Events whose two sampled frames missed the picture (it slides in and out): all five strip frames for the picture that matched best."""
    n = 0
    for v in out.values():
        if 0.7 <= v['score'] < 0.85:
            im = cv2.imread(d.strip_path(v['key'], v['event']))
            if im is None or v.get('rescored') is not None:     # strip gone (its score stands) or already looked at
                continue
            b = max(float(cv2.matchTemplate(im[:, f * 204:(f + 1) * 204], t, cv2.TM_CCOEFF_NORMED).max()) for f in range(5) for t in sets[scales_of(v['key'])][v['best']])
            if b >= 0.85:
                v['score'], v['rescored'] = round(b, 3), True
                n += 1
    return n


FAR = 0.03      # below the recording's smallest scale: a drawn picture drops there, a false match does not


def far_scores(out):
    """For the events near the threshold (0.80-0.90): the best item's score at a scale well under the drawn size, as 'far'.
    A real cut-in peaks at its size (phone: 0.96 at 0.13, 0.53-0.60 at 0.09); a dark picture matching a dark scene is flat
    (082 on chapter 8's trench: 0.82-0.85 at every scale), so far ~ score marks a false match (check_detect: not doubtful).
    2026-11-29."""
    n = 0
    for v in out.values():
        if 0.8 <= v['score'] < 0.9 and 'far' not in v:
            im = cv2.imread(d.strip_path(v['key'], v['event']))
            if im is None:
                continue
            s = scales_of(v['key'])[0] - FAR
            p = [f for f in glob.glob(os.path.join(TEX, 'ADV_cutin_item*.png')) if os.path.basename(f)[14:-4] == v['best']][0]
            t0 = cv2.imread(p, cv2.IMREAD_UNCHANGED)
            a = t0[..., 3:4] / 255.0 if t0.shape[2] == 4 else 1.0
            t = cv2.resize((t0[..., :3] * a + 255 * (1 - a)).astype(np.uint8)[100:924, 100:924], None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
            v['far'] = round(max(float(cv2.matchTemplate(im[:, f * 204:(f + 1) * 204], t, cv2.TM_CCOEFF_NORMED).max()) for f in range(5)), 3)
            n += 1
    return n


def line_keys():
    """sighting key (video|t) -> (line key video|t of _src, section, scenario_id)"""
    m = {}
    for f in sorted(glob.glob(os.path.join(d.ANN, 'ch*_s*.json'))):
        if f.endswith('.videos.json'):
            continue
        for l in json.load(open(f, encoding='utf-8')):
            s = l['_src']
            if s.get('t') is None:
                continue
            lk = f"{s['video']}|{s['t']}"
            for c in (s.get('copies') or [{'video': s['video'], 't': s['t']}]):
                m[d.skey(c['video'], round(c['t'], 3))] = (lk, os.path.basename(f), l['scenario_id'])
    return m


def commands():
    """Write the cut-in commands into archive/detect/commands.json (class playfx_cutin, slot 2)."""
    sets = {sc: load_items(sc) for sc in (SCALES, PHONE_SCALES)}
    out = json.load(open(os.path.join(d.DETECT, 'fx_cutin.json'), encoding='utf-8'))
    print('rescored', rescore(out, sets))
    print('far scores', far_scores(out))
    json.dump(out, open(os.path.join(d.DETECT, 'fx_cutin.json'), 'w', encoding='utf-8'), indent=0)
    lk = line_keys()
    ev = json.load(open(d.OUT_EVENTS, encoding='utf-8'))
    sm = ev['sight_meta']
    pos = collections.defaultdict(list)
    for v in out.values():
        h = HAND.get(f"{v['key']}#{v['event']}")
        if h:
            pos[lk[v['key']][0]].append(dict(v, best=h, read='by hand on the strip (detect_cutin.HAND)'))
        elif v['score'] >= 0.85:
            pos[lk[v['key']][0]].append(v)
    sights = collections.defaultdict(set)                 # line -> measured sightings
    for k, (l, sec, sid) in lk.items():
        if k in ev['sightings'] and 'events' in ev['sightings'][k]:
            sights[l].add(k)
    ov = json.load(open(os.path.join(d.DETECT, 'commands.json'), encoding='utf-8'))
    for l in list(ov['lines']):                            # a re-run replaces its own entries
        ov['lines'][l]['commands'] = [c for c in ov['lines'][l]['commands'] if c['class'] != 'playfx_cutin']
        if not ov['lines'][l]['commands']:
            del ov['lines'][l]
    n, conflicts = 0, []
    for l, vs in sorted(pos.items()):
        names = sorted(set(v['best'] for v in vs))
        if len(names) != 1:
            conflicts.append((l, names))
            continue
        k0 = vs[0]['key']
        _, sec, sid = lk[k0]
        npos = len(set(v['key'] for v in vs))
        e = ov['lines'].setdefault(l, dict(scenario_id=sid, section=sec, commands=[]))
        e['commands'].append(dict(
            slot=2, command=f'playfx,adv_cutin_item{names[0]}', **{'class': 'playfx_cutin'},
            evidence=dict(note=f"item picture adv_cutin_item{names[0]} matched in {npos} of {len(sights[l])} measured sightings (best {max(v['score'] for v in vs):.2f}, runner-up {max(v['score2'] for v in vs):.2f})",
                          sightings=[dict(key=v['key'], score=v['score'], second=v['score2'], start=v['start'], dur=v['dur']) for v in vs],
                          measured=len(sights[l]), prefab='adv_cutin_item (item picture drawn on its Quad; ADV_cutin_in 0.5 s slide from x=-4)',
                          slot_note='starts about 1.1 s after the typing ends at x1 (a preceding wait would explain it; not written); the recordings cut the picture off at the window end, so its length is not measured'),
            confidence='high' if npos >= 2 else 'medium', apply=True))
        n += 1
    # lines found by fx_review.py (the se prior and the ranked matcher onsets) whose item picture a reviewer accepted
    reviewed, dup = 0, []
    for f in REVIEWED:
        p = os.path.join(d.DETECT, f)
        if not os.path.exists(p):
            continue
        for l, r in json.load(open(p, encoding='utf-8'))['lines'].items():
            if r['status'] != 'accepted' or not r['command']:
                continue
            e = ov['lines'].setdefault(l, dict(scenario_id=r['scenario_id'], section=r['section'], commands=[]))
            if any(c['class'] == 'playfx_cutin' for c in e['commands']):
                dup.append(l)
                continue
            pos = [s for s in r['evidence']['sightings'] if s['score'] >= 0.85 and s['score2'] < 0.85]
            e['commands'].append(dict(
                slot=r['slot'], command=r['command'], **{'class': 'playfx_cutin'},
                evidence=dict(note=f"item picture {r['command'].split(',')[1]} matched in {len(pos)} of {len(r['evidence']['sightings'])} "
                                   f"sightings over the whole line (best {max(s['score'] for s in pos):.2f}, runner-up "
                                   f"{max(s['score2'] for s in pos):.2f}); found by fx_review.py, reviewed: {r['review']['by'] if r['review'] else '-'}",
                              overlay=f'archive/detect/{f}', rule=r['evidence']['rule'],
                              sightings=[dict(key=s['key'], score=s['score'], second=s['score2'], at=s['at']) for s in r['evidence']['sightings']],
                              review=r['review'], se=r['se']),
                confidence='high' if r['review'] and r['review']['by'].startswith('user') else 'medium', apply=True))
            reviewed += 1
    print('reviewed lines added', reviewed, 'already present', dup)
    ov['meta']['playfx_cutin'] = dict(script='analysis/scripts/detect_cutin.py', threshold=0.85, scales=list(SCALES), lines=n, conflicts=conflicts,
                                      reviewed=dict(overlays=list(REVIEWED), lines=reviewed, already_present=dup))
    json.dump(ov, open(os.path.join(d.DETECT, 'commands.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('lines', n, 'conflicts', conflicts, collections.Counter(c['confidence'] for e in ov['lines'].values() for c in e['commands'] if c['class'] == 'playfx_cutin'))


if __name__ == '__main__':
    if 'commands' in sys.argv:
        commands()
    else:
        main()
