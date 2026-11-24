"""Character voice cues (vo_adv_<bank>: advg_* / advk_* cues) on spoken lines (D7).

The recordings play a short voice cue (a gasp, a laugh, "hm?") at the start of many spoken
lines: in the くりあ recordings (older client, story voices off) on most spoken lines, in the
straightbet ones on lines without a story voice. The client plays it from the line's `voice`
field: a value without `advs_` goes to UIController.PlayNormalVoice -> ADVUtil.PlayVoiceFromScript,
whose cue sheet is "vo_adv_" + the second '_' part of the name (GetCueSheetName), so
`advg_subaru_gimon` plays from vo_adv_subaru. The server data names none (all 7,040 of its voices
are advs_ clips).

Found on the mix residual (audio_mix.py: the recording minus music, effects, story voices and
anime clips): for each sighting of a spoken line, every cue of the speaker's bank is correlated
(clamped log-mel, Pearson) with the residual at lags LAG around the line's first OCR sighting.
The same search at a point inside the line (NULL_AT s after its start, where no cue starts) gives
the per-recording null.

Speaker -> bank: the speaker token of the story voices placed on that speaker's lines (advs_<token>_),
else the line's card family (shion01 -> shion), when a bank of that name exists.

Output: archive/detect/barks.json
  {video: [{"t", "sec", "sid", "speaker", "bank", "cue", "corr", "lag", "second", "second_corr",
            "null", "top"}]}  keyed by (video, t) like every line overlay; "null" is the same search's
                            best correlation inside the line
Decision (detect_barks.py decide -> archive/detect/voice_cues.json): a line gets the cue of its
best sighting when that sighting correlates >= ACCEPT, or >= AGREE and another sighting picked the
same cue at >= AGREE. Checked on lines seen in two recordings (2026-11-17): at min corr >= 0.8 the
くりあ and straightbet sightings name the same cue on 89% of 213 pairs, two straightbet sightings on
97% of 120; chance within a bank is 8%; the in-line null passes 0.8 in about 1% of searches.
Lines with a story voice keep it (the newer client plays the story voice instead, IsFullVoice); the
cue their くりあ sighting heard is kept in the overlay as `older_client` and not applied.

voice_cues.json: {"<video>|<t>": {sec, sid, cue, bank, corr, lag, sightings, agree, applied}}, keyed
by the line's own key (_src.video, _src.t).

usage: detect_barks.py [video...] [--out path]
       detect_barks.py decide [--chapter N]     (N: only that chapter's lines are decided, the rest kept)
"""
import collections, glob, json, os, re, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('AUDIO_PRE_OVERLAY', 'all')       # never mix this script's own published output
import audio_mix as am                                   # noqa: E402
from audio_cache import CACHE, FPS, ARCHIVE              # noqa: E402

FLOOR = -40.0           # dB clamp of residual and cues (a cue's silence vs the residual's)
NP = 40                 # frames (0.46 s) of each cue compared in the first pass
FULL = 110              # frames (1.3 s): the top candidates are rescored on this much of the cue
LAG = (-0.15, 0.8)      # s around the line's first sighting (story voices: 0.14-0.31 s)
NULL_AT = 1.6           # s into the line for the null search (lines at least NULL_AT + 1.2 s long)


def bank_map():
    """speaker display name -> bank, from placed story voices, else card families."""
    D = am.load_data()
    banks = {os.path.basename(p) for p in glob.glob(os.path.join(ARCHIVE, 'voice', 'vo_adv', '*'))}
    tok, fam = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
    for lines in D['secs'].values():
        for x in lines:
            sp = x['msg_character']
            if not sp:
                continue
            if x['voice'].startswith('advs_'):
                tok[sp][x['voice'].split('_')[1]] += 1
            for c in ((x.get('_src') or {}).get('card') or '').split('\n'):
                parts = re.sub(r'\d+$', '', c).split('_')
                for k in range(len(parts), 0, -1):          # reinhard_formal -> reinhard
                    if '_'.join(parts[:k]) in banks:
                        fam[sp]['_'.join(parts[:k])] += 1
                        break
    out = {}
    for sp in set(tok) | set(fam):
        t = [b for b, _ in tok[sp].most_common() if b in banks]
        if t:
            out[sp] = t[0]
        elif fam[sp] and fam[sp].most_common(1)[0][1] >= 2:
            out[sp] = fam[sp].most_common(1)[0][0]
    return out


_BANKS = {}


def bank(b):
    """(names, first-pass patches (n, NP, NMEL) normalised, full patches list) of one bank."""
    if b in _BANKS:
        return _BANKS[b]
    names, A, full = [], [], []
    pattern = os.path.join(CACHE, 'se', '*.npy') if b == '*se' else os.path.join(CACHE, 'bark', b + '__*.npy')
    for p in sorted(glob.glob(pattern)):
        B = np.maximum(np.load(p).astype(np.float32), FLOOR)
        if len(B) < 8:
            continue
        P = np.vstack([B[:NP], np.full((max(0, NP - len(B)), B.shape[1]), FLOOR, np.float32)])
        P = P - P.mean()
        A.append(P / (np.linalg.norm(P) + 1e-9))
        names.append(os.path.basename(p)[:-4].split('__', 1)[-1])
        full.append(B[:FULL])
    _BANKS[b] = (names, np.array(A), full)
    return _BANKS[b]


def windows(Rdb, f0, lags, n):
    W = np.array([Rdb[f0 + d:f0 + d + n] for d in lags])
    W = W - W.mean((1, 2), keepdims=True)
    return W / (np.linalg.norm(W, axis=(1, 2), keepdims=True) + 1e-9)


def search(Rdb, f0, b, top=5, lag=LAG):
    """best cues of bank b ('*se': the ADV effect library) at the line starting at frame f0:
    [(corr, cue, lag s)] best first."""
    names, A, full = bank(b)
    lags = list(range(int(lag[0] * FPS), int(lag[1] * FPS) + 1))
    if f0 + lags[0] < 0 or f0 + lags[-1] + FULL > len(Rdb) or not names:
        return []
    c = np.einsum('ntb,dtb->nd', A, windows(Rdb, f0, lags, NP))
    best = []
    for i in np.argsort(c.max(1))[::-1][:top]:
        B = full[i]
        d0 = lags[int(c[i].argmax())]
        sc = []
        for d in range(d0 - 3, d0 + 4):
            seg = Rdb[f0 + d:f0 + d + len(B)]
            if len(seg) == len(B):
                sc.append((am._pearson(seg, B), d))
        if sc:
            s, d = max(sc)
            best.append((round(s, 3), names[i], round(d / FPS, 3)))
    return sorted(best, reverse=True)


def residual_db(mx):
    return np.maximum(10 * np.log10(np.maximum(mx.X - mx.M, 0) + 1e-6), FLOOR).astype(np.float32)


def detect(video, bmap=None, mx=None):
    D = am.load_data()
    bmap = bmap or bank_map()
    mx = mx or am.Mix(video)
    Rdb = residual_db(mx)
    out = []
    for s in mx.tl['spans']:
        x = D['secs'][s['sec']][s['i']]
        sp = x['msg_character']
        if not sp or sp not in bmap:
            continue
        if video.startswith(('sb_', 'st_')) and 'advs_' in x['voice']:
            continue                                  # a story voice plays instead (IsFullVoice)
        f0 = int(round(s['t0'] * FPS))
        r = search(Rdb, f0, bmap[sp])
        if not r:
            continue
        nl = None
        if s['t1'] - s['t0'] >= NULL_AT + 1.2:
            n = search(Rdb, f0 + int(NULL_AT * FPS), bmap[sp], top=3)
            nl = n[0][0] if n else None
        sec = next((y for y in r[1:] if y[1] != r[0][1]), (None, None, None))
        out.append({'t': s['t0'], 'sec': s['sec'], 'sid': s['sid'], 'speaker': sp, 'bank': bmap[sp],
                    'cue': r[0][1], 'corr': r[0][0], 'lag': r[0][2], 'second': sec[1], 'second_corr': sec[0],
                    'null': nl, 'top': [[c, n, l] for c, n, l in r]})
    return out


ACCEPT, AGREE = 0.8, 0.7


def decide(chapter=None):
    """chapter: decide that chapter's lines only and keep the other entries of voice_cues.json. barks.json names
    lines by (section, scenario id), which an override's 'remove' shifts in a locked chapter, so an earlier chapter's
    searches are not re-decided (2026-11-20: a full re-decide moved 627 chapter-1 cues)."""
    D = am.load_data()
    res = json.load(open(os.path.join(ARCHIVE, 'detect', 'barks.json'), encoding='utf-8'))
    by = collections.defaultdict(list)
    for v, rows in res.items():
        for r in rows:
            by[(r['sec'], r['sid'])].append({**r, 'video': v})
    out = {}
    p = os.path.join(ARCHIVE, 'detect', 'voice_cues.json')
    if chapter is not None:
        old = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}
        out = {k: v for k, v in old.items() if v['sec'] // 1000 != chapter}
    for (sec, sid), sights in by.items():
        if chapter is not None and sec // 1000 != chapter:
            continue
        sights.sort(key=lambda r: -r['corr'])
        b = sights[0]
        agree = [r for r in sights[1:] if r['cue'] == b['cue'] and r['corr'] >= AGREE]
        ok = b['corr'] >= ACCEPT or (b['corr'] >= AGREE and agree)
        if not ok:
            continue
        lines = D['secs'][sec]
        x = next((y for y in lines if y['scenario_id'] == sid), None)
        if x is None:          # the line is gone since the search (an override's 'remove'; 2026-11-20)
            continue
        src = x.get('_src') or {}
        if src.get('t') is None:
            continue
        story = 'advs_' in x['voice']
        out[f"{src['video']}|{src['t']}"] = {
            'sec': sec, 'sid': sid, 'speaker': x['msg_character'], 'cue': b['cue'], 'bank': b['bank'],
            'corr': b['corr'], 'lag': b['lag'], 'video': b['video'], 't': b['t'],
            'sightings': len(sights), 'agree': len(agree),
            'disagree': sum(1 for r in sights[1:] if r['cue'] != b['cue'] and r['corr'] >= ACCEPT),
            'applied': not story, **({'older_client': True} if story else {})}
    json.dump(out, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f"voice cues: {sum(v['applied'] for v in out.values())} lines get a cue, "
          f"{sum(not v['applied'] for v in out.values())} heard on story-voiced lines (older client, not applied); "
          f"{len(by)} spoken lines searched -> {p}")


def main():
    a = sys.argv[1:]
    if a and a[0] == 'decide':
        return decide(int(a[a.index('--chapter') + 1]) if '--chapter' in a else None)
    out = os.path.join(ARCHIVE, 'detect', 'barks.json')
    if '--out' in a:
        out = a[a.index('--out') + 1]
        a = a[:a.index('--out')] + a[a.index('--out') + 2:]
    res = json.load(open(out, encoding='utf-8')) if os.path.exists(out) else {}
    bmap = bank_map()
    vids = a or sorted(am.load_data()['seen'])
    for v in vids:
        res[v] = detect(v, bmap)
    json.dump(res, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    n = sum(len(r) for r in res.values())
    print(f'barks: {n} spoken line sightings searched in {len(res)} recordings -> {out}', flush=True)


if __name__ == '__main__':
    main()
