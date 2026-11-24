"""Score the voice clips still unplaced against the recordings, on the lines the voice-pack
numbering names (D7 gaps; voice_skeleton.py gives the candidates).

Decode once, score many:
  cache    per straightbet recording (voices on), the mix residual without any D7 voice overlay
           (AUDIO_PRE_OVERLAY=all: cues and residual-placed grunts are left in the residual) and the
           placed story-voice layer, as dB float16 -> archive/audio_cache/resid_sb/<video>.npz
  score    every unplaced clip at every straightbet sighting of every line its sequence neighbours
           bound: clamped log-mel correlation of the clip with the residual for clip starts
           LAG s around the line's first sighting; z against the clip at NULL random places of that
           recording. The bank's voice cues compete on the same window (one voice field per line:
           a cue heard there means the line is not story-voiced)
  validate the same on fingerprint-placed clips up to VAL_DUR s, taken back out of the mix (their
           voice layer added back to the residual), with their own line among the candidates

Output: archive/detect/voice_gap_scores.json   {"clips": [{clip, sec, lines: [{key, sid, z, corr, cue_corr, ...}]}]}
usage: score_voice_gaps.py cache [--workers N]
       score_voice_gaps.py score
       score_voice_gaps.py validate
"""
import collections, json, os, random, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('AUDIO_PRE_OVERLAY', 'all')
from audio_cache import FPS, ARCHIVE, CACHE, load as cached   # noqa: E402

RES = os.path.join(CACHE, 'resid_sb')
FLOOR = -40.0
MAXLEN = 3.0            # s of a clip compared
LAG = (-0.4, 1.2)       # s: clip start around the line's first sighting (voices: 0.14-0.31 s; OCR can be late)
NULL = 300
VAL_DUR = 1.5           # s: validation clips (fingerprint-placed) up to this long


def build_one(v):
    import audio_mix as am
    mx = am.Mix(v)
    R = np.maximum(mx.X - mx.M, 0)
    V = mx.gain.get('voice', 0) * mx.layers['voice'] * mx.eq if 'voice' in mx.layers else np.zeros_like(R)
    np.savez(os.path.join(RES, v + '.tmp.npz'), R=(10 * np.log10(R + 1e-12)).astype(np.float16),
             V=(10 * np.log10(V + 1e-12)).astype(np.float16))
    os.replace(os.path.join(RES, v + '.tmp.npz'), os.path.join(RES, v + '.npz'))
    return v


def cache(workers=4):
    import audio_mix as am
    from concurrent.futures import ProcessPoolExecutor
    os.makedirs(RES, exist_ok=True)
    vids = [v for v in sorted(am.load_data()['seen']) if v.startswith(('sb_', 'st_'))]
    with ProcessPoolExecutor(workers) as ex:
        done = list(ex.map(build_one, vids))
    print('residual cache:', len(done), 'recordings ->', RES, flush=True)


_R = {}


def resid(v):
    if v not in _R:
        if len(_R) > 6:
            _R.pop(next(iter(_R)))
        z = np.load(os.path.join(RES, v + '.npz'))
        _R[v] = (z['R'].astype(np.float32), z['V'].astype(np.float32))
    return _R[v]


def sliding_corr(R, C):
    """Pearson correlation of C (n, b) with every window of R (N, b) (locate_grunts.sliding_corr)."""
    from locate_grunts import sliding_corr as sc
    return sc(R, C)


def clip_db(kind, name):
    C = cached(kind, name)
    return None if C is None else np.maximum(C[:int(MAXLEN * FPS)], FLOOR)


_NULL = {}


def null(v, name, C, rng):
    k = (v, name)
    if k not in _NULL:
        R = np.maximum(resid(v)[0], FLOOR)
        vals = []
        for _ in range(NULL):
            r = rng.randrange(0, len(R) - len(C))
            vals.append(float(sliding_corr(R[r:r + len(C)], C)[0]))
        _NULL[k] = (float(np.mean(vals)), float(np.std(vals)) + 1e-9)
    return _NULL[k]


def window(v, t, C, add_back=None):
    """best corr of clip C starting within LAG of t; add_back (a, b): frames where the placed voice
    layer goes back into the residual (validation)."""
    R, V = resid(v)
    a = max(0, int((t + LAG[0]) * FPS))
    b = min(len(R), int((t + LAG[1]) * FPS) + len(C))
    W = R[a:b]
    if add_back:
        W = 10 * np.log10(10 ** (W / 10) + 10 ** (V[a:b] / 10))
    cc = sliding_corr(np.maximum(W, FLOOR), C)
    if not len(cc):
        return None
    k = int(cc.argmax())
    return float(cc[k]), round((a + k) / FPS - t, 2)


def banks():
    import glob
    out = collections.defaultdict(list)
    for p in glob.glob(os.path.join(CACHE, 'bark', '*.npy')):
        b, c = os.path.basename(p)[:-4].split('__', 1)
        out[b].append(c)
    return out


BANK_ALIAS = {'elsa': 'elsa'}


def score_line(clip, cand, rng, bank_cues, add_back=False):
    """scores of one clip on one candidate line, over its straightbet sightings"""
    C = clip_db('voice', clip)
    if C is None:              # not decoded (audio_cache.py voice): nothing to score
        return None
    best = None
    for s in cand['sightings']:
        v, t = s
        if not v.startswith(('sb_', 'st_')) or not os.path.exists(os.path.join(RES, v + '.npz')):
            continue
        w = window(v, t, C, add_back)
        if w is None:
            continue
        mu, sd = null(v, clip, C, rng)
        z = (w[0] - mu) / sd
        row = {'video': v, 't': t, 'corr': round(w[0], 3), 'lag': w[1], 'z': round(z, 1)}
        if best is None or z > best['z']:
            best = row
    if best and bank_cues:
        cc = []
        for cue in bank_cues:
            Cq = clip_db('bark', cue)
            w = window(best['video'], best['t'], Cq[:int(1.3 * FPS)], add_back)
            if w:
                cc.append((w[0], cue))
        if cc:
            best['cue_corr'], best['cue'] = round(max(cc)[0], 3), max(cc)[1].split('__', 1)[1]
    return best


def sightings(x):
    s = x.get('_src') or {}
    cs = s.get('copies') or ([{'video': s['video'], 't': s['t']}] if s.get('t') is not None else [])
    return [(c['video'], float(c['t'])) for c in cs]


def items(validation=False):
    """(clip, sec, candidate lines with sightings, truth sid or None)"""
    import voice_skeleton as vs
    secs, asr, rep = vs.load()
    groups, where, replies, tok_names, _ = vs.index(secs, asr, rep)
    ranks = {s: vs.script_order(l) for s, l in secs.items()}
    out = []
    if validation:
        heard = {h['clip'] for h in rep['heard'] if not h.get('weak')}
        todo = [c for c in where if c in heard and asr.get(c, {}).get('dur', 9) <= VAL_DUR]
    else:
        todo = [c for g in groups.values() for c in g if c not in where and c not in replies]
    for c in sorted(todo):
        p = vs.parse(c)
        sec = vs.pack_sec(asr[c]['pack'])
        if sec not in secs:
            out.append({'clip': c, 'sec': sec, 'cands': [], 'why': 'section not in the build'})
            continue
        cl = groups[(sec, p['group'])]
        j = cl.index(c)
        truth = where.get(c)
        placed = {d: w for d, w in where.items() if d != c}
        lines, rk = secs[sec], ranks[sec]
        inv = {r: i for i, r in rk.items()}
        prev = next((d for d in reversed(cl[:j]) if d in placed and placed[d][0] == sec), None)
        nxt = next((d for d in cl[j + 1:] if d in placed and placed[d][0] == sec), None)
        lo = rk[placed[prev][1]] if prev else -1
        hi = rk[placed[nxt][1]] if nxt else len(lines)
        conflict = lo >= hi
        if conflict:
            lo, hi = -1, len(lines)
        nm = tok_names.get(p['speaker'], set())
        cands = []
        for r in range(lo + 1, hi):
            i = inv[r]
            x = lines[i]
            if truth and i == truth[1]:
                pass                                       # its own line, voice removed (validation)
            elif vs.story_clips(x):
                continue
            ss = sightings(x)
            if not any(v.startswith(('sb_', 'st_')) for v, _ in ss):
                continue
            cands.append({'sid': x['scenario_id'], 'i': i, 'key': vs.line_key(x), 'speaker': x['msg_character'],
                          'same_speaker': x['msg_character'] in nm, 'nobody': x['msg_character'] in ('', '???'),
                          'text': x['msg_text'][:40], 'voice': x['voice'].strip(), 'sightings': ss})
        out.append({'clip': c, 'sec': sec, 'speaker': p['speaker'], 'asr': asr[c]['text'], 'dur': asr[c]['dur'],
                    'prev': prev, 'next': nxt, 'conflict': conflict, 'cands': cands,
                    'truth': lines[truth[1]]['scenario_id'] if truth else None,
                    'between': max(0, hi - lo - 1)})
    return out


def decoys(it, secs, k, rng):
    """k unvoiced lines of the clip's section, away from its own line: lines it does not belong on"""
    import voice_skeleton as vs
    lines = secs[it['sec']]
    pool = [x for x in lines if not vs.story_clips(x) and x['scenario_id'] != it['truth'] and x['msg_character']
            and any(v.startswith(('sb_', 'st_')) for v, _ in sightings(x))]
    rng.shuffle(pool)
    return [{'sid': x['scenario_id'], 'key': vs.line_key(x), 'speaker': x['msg_character'], 'same_speaker': None,
             'nobody': False, 'text': x['msg_text'][:40], 'voice': x['voice'].strip(), 'sightings': sightings(x),
             'decoy': True} for x in pool[:k]]


DECOYS = 12


# VOICE_CHAPTER=N (chapter_pipeline.py's voices stage, 2026-11-20): only chapter N's clips are searched, and the other
# chapters' entries of the output are kept as they were, so a locked chapter's results never move.
VOICE_CHAPTER = int(os.environ['VOICE_CHAPTER']) if os.environ.get('VOICE_CHAPTER') else None


def in_chapter(sec):
    return VOICE_CHAPTER is None or int(sec) // 1000 == VOICE_CHAPTER


def keep_other_chapters(path, new):
    """With VOICE_CHAPTER: every list in `new` keeps its chapter's entries, the old file gives the others'."""
    if VOICE_CHAPTER is None or not os.path.exists(path):
        return new
    old = json.load(open(path, encoding='utf-8'))
    for k, v in new.items():
        if isinstance(v, list) and isinstance(old.get(k), list):
            new[k] = [x for x in old[k] if not in_chapter(x['sec'])] + [x for x in v if in_chapter(x['sec'])]
    return new


def run(validation=False):
    rng = random.Random(11)
    bk = banks()
    res = []
    its = [it for it in items(validation) if in_chapter(it['sec'])]
    if validation:
        import voice_skeleton as vs
        secs = vs.load()[0]
        drng = random.Random(5)
    for it in its:
        cue_bank = bk.get(it.get('speaker'), []) if it.get('speaker') else []
        lines = []
        extra = decoys(it, secs, DECOYS, drng) if validation else []
        for cd in it['cands'] + extra:
            add = validation and cd['sid'] == it['truth']
            s = score_line(it['clip'], cd, rng, [it['speaker'] + '__' + q for q in cue_bank], add_back=add)
            if s:
                lines.append({**{k: cd[k] for k in ('sid', 'key', 'speaker', 'same_speaker', 'nobody', 'text', 'voice')},
                              'decoy': cd.get('decoy', False), 'truth': cd['sid'] == it.get('truth') and not cd.get('decoy'), **s})
        lines.sort(key=lambda r: -r['z'])
        res.append({**{k: v for k, v in it.items() if k != 'cands'}, 'n_cands': len(it['cands']), 'lines': lines})
    return res


# decision (set on voice_gap_validation.json, split in two halves by clip-name hash: each half alone
# gives line recall 0.91 / 0.92 and no false line out of 846 / 1022 decoy lines)
Z_MIN, CUE_MARGIN = 4.0, 0.05            # a hearing: z >= Z_MIN and the clip beats the bank's best cue by CUE_MARGIN
MANY, Z_MANY, CUE_MANY = 10, 5.0, 0.10   # more candidate lines than MANY: stricter (no decoy passes it either)
HIGH_Z = 5.0
HALLUCINATION = ('ご視聴ありがとうございました',)


def heard(l, n):
    z_, m = (Z_MANY, CUE_MANY) if n > MANY else (Z_MIN, CUE_MARGIN)
    return l['z'] >= z_ and l['corr'] >= (l.get('cue_corr') or 0) + m


def decide():
    """archive/detect/voice_gaps.json: the overlay proposal, one entry per unplaced clip"""
    import re
    import voice_skeleton as vs
    from rapidfuzz import fuzz
    secs, asr, rep = vs.load()
    groups, where, replies, tok_names, names = vs.index(secs, asr, rep)
    other = collections.defaultdict(set)                  # display name -> tokens placed on it
    for t, cn in names.items():
        for n in cn:
            other[n].add(t)
    sc = json.load(open(os.path.join(ARCHIVE, 'detect', 'voice_gap_scores.json'), encoding='utf-8'))['clips']
    d7 = {u['clip']: u for u in json.load(open(os.path.join(ARCHIVE, 'detect', 'voice_grunts.json'), encoding='utf-8'))['unplaced']}
    punct = re.compile(r'[\s　…―ー、。！？!?「」『』・〜～.,（）()]')
    out = {'placed': [], 'unplaced': []}
    taken = {}
    for c in sorted(sc, key=lambda c: -(c['lines'][0]['z'] if c['lines'] else -99)):
        if 'asr' not in c:      # nothing to score (e.g. 'section not in the build': chapter 3's 3056, 2026-11-20)
            out['unplaced'].append({'clip': c['clip'], 'sec': c['sec'], 'why': c.get('why', 'not scored'), 'n_cands': 0})
            continue
        base = {'clip': c['clip'], 'sec': c['sec'], 'asr': c['asr'], 'dur': c['dur'], 'n_cands': c['n_cands']}
        words = punct.sub('', c['asr'] or '')
        # a transcript worth comparing with the text: six distinct Japanese characters, from a clip long
        # enough to say them (Whisper writes おやすみなさい for a 0.3 s breath, くううう...solu for a scream)
        sentence = (len({ch for ch in words if ord(ch) > 0x3000}) >= 6 and c['dur'] >= 1.0
                    and not any(h in (c['asr'] or '') for h in HALLUCINATION))
        ok = [l for l in c['lines'] if heard(l, c['n_cands'])]
        if ok:
            b = ok[0]
            rival = [l for l in ok[1:] if l['z'] >= b['z'] - 1.0]
            spk_ok = b['same_speaker'] or b['nobody'] or not (other.get(b['speaker'], set()) - {c['speaker']})
            if rival:
                out['unplaced'].append({**base, 'why': 'ambiguous', 'detail': f"heard on {len(rival) + 1} candidate lines "
                                        f"within 1 z (best z {b['z']})", 'candidates': [l['key'] for l in [b] + rival]})
                continue
            if not spk_ok:
                out['unplaced'].append({**base, 'why': 'line missing', 'detail': f"heard (z {b['z']}) on line {b['sid']}, which "
                                        f"{b['speaker']} speaks: its own line is probably missing from the build (D9)",
                                        'heard': [b['video'], b['t']]})
                continue
            if sentence and fuzz.ratio(words, punct.sub('', b['text'])) < 40:
                out['unplaced'].append({**base, 'why': 'line missing', 'detail': f"heard (z {b['z']}) on line {b['sid']}, "
                                        f"but its words do not match that line: line missing from the build (D9)",
                                        'heard': [b['video'], b['t']]})
                continue
            if (c['sec'], b['sid']) in taken:
                out['unplaced'].append({**base, 'why': 'conflict', 'detail': f"line {b['sid']} already taken by "
                                        f"{taken[(c['sec'], b['sid'])]}", 'candidates': [b['key']]})
                continue
            taken[(c['sec'], b['sid'])] = c['clip']
            conf = 'high' if b['z'] >= HIGH_Z and b['corr'] >= (b.get('cue_corr') or 0) + 0.1 else 'medium'
            out['placed'].append({**base, 'sid': b['sid'], 'key': b['key'], 'video': b['video'], 't': b['t'],
                                  'lag': b['lag'], 'z': b['z'], 'corr': b['corr'], 'cue_corr': b.get('cue_corr'),
                                  'best_cue': b.get('cue'), 'replaces_cue': b['voice'] if b['voice'].startswith('vo_adv_') else '',
                                  'speaker': b['speaker'], 'text': b['text'], 'confidence': conf,
                                  'runner_up_z': c['lines'][1]['z'] if len(c['lines']) > 1 else None})
            continue
        # not heard on any candidate line
        prior = d7.get(c['clip'], {})
        if not c['n_cands']:
            row = {**base, 'why': 'line missing',
                   'detail': 'no unvoiced line with a voices-on sighting between its sequence neighbours '
                             f"({(c.get('prev') or '-')[5:]} .. {(c.get('next') or '-')[5:]}): its own line is not in the build (D9)"}
            if prior.get('reason', '').startswith('heard'):
                row['heard'] = [prior['video'], prior['at']]
            out['unplaced'].append(row)
            continue
        best = c['lines'][0] if c['lines'] else None
        same = [l for l in c['lines'] if l['same_speaker'] or l['nobody'] or not (other.get(l['speaker'], set()) - {c['speaker']})]
        tie = [l for l in same if l['z'] >= Z_MIN and l['corr'] < (l.get('cue_corr') or 0) + CUE_MARGIN]
        if sentence and not any(fuzz.ratio(words, punct.sub('', l['text'])) >= 40 for l in c['lines']):
            out['unplaced'].append({**base, 'why': 'line missing', 'detail': 'sentence-length clip, not heard, and its '
                                    'words match no candidate line: its own line is not in the build (D9)',
                                    'best_z': best and best['z']})
        elif tie:
            l = tie[0]
            out['unplaced'].append({**base, 'why': 'cue explains it as well', 'detail': f"heard on line {l['sid']} (z {l['z']}, "
                                    f"corr {l['corr']}), but the bank's cue {l.get('cue')} matches as well ({l.get('cue_corr')}): "
                                    'one voice field, and the recordings cannot tell which', 'candidates': [l['key']]})
        elif not same:
            out['unplaced'].append({**base, 'why': 'line missing', 'detail': "no candidate line is spoken by the clip's "
                                    'speaker, and it is not heard on the others (D9)', 'best_z': best and best['z']})
        else:
            out['unplaced'].append({**base, 'why': 'too short to hear', 'detail': f"not heard at the line starts of its "
                                    f"{len(same)} candidate line(s) (best z {same[0]['z']}, corr {same[0]['corr']} against "
                                    f"cue {same[0].get('cue_corr')}): sequence only", 'candidates': [l['key'] for l in same],
                                    'sequence_only': [l['key'] for l in same] if len(same) == 1 else None})
    out['histogram'] = {'placed': dict(collections.Counter(p['confidence'] for p in out['placed'])),
                        'unplaced': dict(collections.Counter(u['why'] for u in out['unplaced']))}
    p = os.path.join(ARCHIVE, 'detect', 'voice_gaps.json')
    out = keep_other_chapters(p, out)
    json.dump(out, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(out['histogram'], '->', p, flush=True)


def main():
    a = sys.argv[1:]
    if a and a[0] == 'cache':
        return cache(int(a[a.index('--workers') + 1]) if '--workers' in a else 4)
    if a and a[0] == 'decide':
        return decide()
    val = bool(a and a[0] == 'validate')
    res = run(val)
    p = os.path.join(ARCHIVE, 'detect', 'voice_gap_validation.json' if val else 'voice_gap_scores.json')
    json.dump(keep_other_chapters(p, {'clips': res}), open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(len(res), 'clips ->', p, flush=True)


if __name__ == '__main__':
    main()
