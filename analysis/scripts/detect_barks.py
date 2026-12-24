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
        # Prefer card family when advs token is mismatched or noisy (e.g. メリオ has advs_merio + 2 stray advs_subaru, card meleo01)
        f_top = fam[sp].most_common(1)[0] if fam[sp] else (None, 0)
        t_top = [(b, n) for b, n in tok[sp].most_common() if b in banks]
        if f_top[0] and f_top[1] >= 10 and (not t_top or t_top[0][1] < 5):
            out[sp] = f_top[0]
        elif t_top:
            out[sp] = t_top[0][0]
        elif f_top[0] and f_top[1] >= 2:
            out[sp] = f_top[0]
    # Explicit overrides for speakers whose advs token / card family diverges from their vo_adv bank name
    explicit = {
        'メリオ': 'meleo', 'ライラ': 'lilac', 'アルコル': 'alcor', 'ティセラ': 'tesera',
        'エキドナ': 'echidna', 'フレデリカ': 'frederica', 'ガーフィール': 'garfiel',
        'メィリィ': 'mary', 'ミネルヴァ': 'minerva', 'カーミラ': 'carmilla',
        'セクメト': 'sekhmet', 'テュフォン': 'typhon', 'テレシア': 'theresia',
        'ミルデ': 'milde', 'ミルド': 'mild', 'リュカ': 'lucas', 'ダイン': 'dine',
        'マイナ': 'maina', '村長': 'muraosa', 'コンウッド': 'conwood', 'ラッセル': 'russell',
        'カイン': 'cain', '名無しの少女': 'shion', '若かりしヴィルヘルム': 'wilhelm_y',
        '衛兵': 'soldier', 'ラヴンキル': 'nobility', 'レーン子爵': 'nobility', 'クレアム': 'nobility',
    }
    for sp, b in explicit.items():
        if b in banks:
            out[sp] = b
    return out


# Generic NPC card prefix -> candidate vo_adv banks
_GENERIC_CARD_BANKS = {
    'citizen_boy': ['boy'], 'villager_boy': ['boy'],
    'citizen_girl': ['girl'], 'villager_girl': ['girl'],
    'citizen_man': ['man', 'man_y'], 'villager_man': ['man', 'man_y'],
    'citizen_woman': ['woman_y'], 'villager_woman': ['woman_y'],
    'citizen_oldman': ['oldman'], 'villager_oldman': ['oldman'],
    'citizen_oldwoman': ['oldwoman'], 'villager_oldwoman': ['oldwoman'],
    'rowdy': ['bandit_high', 'bandit_low'], 'pirate': ['bandit_high', 'bandit_low'],
    'prisonguard': ['soldier', 'bandit_low'], 'soldier': ['soldier'],
    'nobility': ['nobility', 'nobility_marquis'], 'citizen_beast': ['beastmen'],
}


def banks_for_line(x, sec, bmap, all_banks=None):
    """Ordered list of vo_adv banks to search for one spoken line (handling age/mood variants + generic NPCs)."""
    sp = x.get('msg_character') or ''
    if not sp:
        return []
    ch = (x.get('character') or '').split('\n')[0].split(':')[0].strip().lower()
    cmds = ' '.join(x.get('command') or []).lower()
    is_sepia = 'sepia' in cmds
    # Variant-specific routing for main cast with multiple voice banks
    if sp == 'スバル':
        if 'subaru_after20y' in ch or (sec // 1000 == 6 and sec >= 6021 and sec != 6071 and 'subaru01' not in ch and not is_sepia):
            return ['subaru_after20y']
        if sec // 1000 == 912 and 'subaru_after20y' in ch:
            return ['subaru_after20y']
        return ['subaru']
    if sp == 'フェリス':
        if 'ferris_after20y' in ch or (sec // 1000 == 6 and sec >= 6021 and 'ferris01' not in ch and not is_sepia):
            return ['ferris_after20y']
        return ['ferris']
    if sp == 'ベアトリス':
        if 'beatrice_after20y' in ch:
            return ['beatrice_after20y']
        if sec // 1000 == 6 and sec >= 6021:
            return ['beatrice', 'beatrice_after20y']
        return ['beatrice']
    if sp == 'レム':
        if 'rem_pokerface' in ch:
            return ['rem_pokerface', 'rem']
        if 'rem_ogre' in ch:
            return ['rem_ogre', 'rem']
        if 'rem_childhood' in ch:
            return ['rem_y', 'rem']
        return ['rem']
    if sp == 'ラム':
        if 'ram_childhood' in ch:
            return ['ram_y', 'ram']
        return ['ram']
    if sp in ('ヴィルヘルム', '若かりしヴィルヘルム'):
        if 'wilhelm_young' in ch or sp == '若かりしヴィルヘルム':
            return ['wilhelm_y', 'wilhelm']
        return ['wilhelm']
    if sp == 'アルコル':
        return ['alcor', 'alcor_off']
    if sp in bmap:
        return [bmap[sp]]
    # Fall back to card family (exact bank or generic NPC bank)
    if ch:
        base = re.sub(r'\d+$', '', ch)
        if all_banks and base in all_banks:
            return [base]
        for pref, cands in _GENERIC_CARD_BANKS.items():
            if base.startswith(pref):
                return [c for c in cands if not all_banks or c in all_banks]
    return []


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
    # Rescore top 10 (not 5) and pad short voice cues with silence on both sides so a ~0.24s grunt
    # (e.g. advk_subaru_kirare) cannot beat a longer spoken word by matching one syllable inside it.
    n_cand = max(top, 10) if b != '*se' else top
    for i in np.argsort(c.max(1))[::-1][:n_cand]:
        B = full[i]
        d0 = lags[int(c[i].argmax())]
        if b != '*se':
            pad_l = 10
            pad_r = max(10, 52 - len(B) - pad_l)
            Bp = np.vstack([
                np.full((pad_l, B.shape[1]), FLOOR, np.float32),
                B,
                np.full((pad_r, B.shape[1]), FLOOR, np.float32),
            ])
            sc = []
            for d in range(d0 - 3, d0 + 4):
                st = f0 + d - pad_l
                en = st + len(Bp)
                if st >= 0 and en <= len(Rdb):
                    sc.append((am._pearson(Rdb[st:en], Bp), d))
        else:
            sc = []
            for d in range(d0 - 3, d0 + 4):
                seg = Rdb[f0 + d:f0 + d + len(B)]
                if len(seg) == len(B):
                    sc.append((am._pearson(seg, B), d))
        if sc:
            s, d = max(sc)
            best.append((round(s, 3), names[i], round(d / FPS, 3)))
    return sorted(best, reverse=True)[:top]


def residual_db(mx):
    return np.maximum(10 * np.log10(np.maximum(mx.X - mx.M, 0) + 1e-6), FLOOR).astype(np.float32)


def detect(video, bmap=None, mx=None, all_banks=None):
    D = am.load_data()
    bmap = bmap or bank_map()
    if all_banks is None:
        all_banks = {os.path.basename(p) for p in glob.glob(os.path.join(ARCHIVE, 'voice', 'vo_adv', '*'))}
    # Never subtract existing barks when detecting barks (avoids self-cancellation on re-runs)
    mx = mx or am.Mix(video, classes=('bgm', 'se', 'voice', 'movie'))
    Rdb = residual_db(mx)
    out = []
    for s in mx.tl['spans']:
        x = D['secs'][s['sec']][s['i']]
        sp = x['msg_character']
        if not sp:
            continue
        if video.startswith(('sb_', 'st_', 'sega_')) and 'advs_' in x['voice']:
            continue                                  # a story voice plays instead (IsFullVoice)
        bs = banks_for_line(x, s['sec'], bmap, all_banks)
        if not bs:
            continue
        f0 = int(round(s['t0'] * FPS))
        all_r = []
        for b in bs:
            for sc, cue, lag in search(Rdb, f0, b, top=5):
                all_r.append((sc, cue, lag, b))
        if not all_r:
            continue
        all_r.sort(reverse=True)
        best_sc, best_cue, best_lag, best_b = all_r[0]
        nl = None
        if s['t1'] - s['t0'] >= NULL_AT + 1.2:
            n_all = [sc for b in bs for sc, _, _ in search(Rdb, f0 + int(NULL_AT * FPS), b, top=2)]
            nl = max(n_all) if n_all else None
        sec = next((y for y in all_r[1:] if y[1] != best_cue), (None, None, None, None))
        out.append({'t': s['t0'], 'sec': s['sec'], 'sid': s['sid'], 'speaker': sp, 'bank': best_b,
                    'cue': best_cue, 'corr': best_sc, 'lag': best_lag, 'second': sec[1], 'second_corr': sec[0],
                    'null': nl, 'top': [[c, n, l] for c, n, l, _ in all_r[:5]]})
    return out


ACCEPT, AGREE = 0.8, 0.7


def _null_bad(r):
    nl = r.get('null')
    if nl is None:
        return False
    c = r.get('corr') or 0.0
    return nl >= c - 0.10 or (nl >= 0.75 and c - nl < 0.15)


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
    rejected_null = 0
    for (sec, sid), sights in by.items():
        if chapter is not None and sec // 1000 != chapter:
            continue
        sights.sort(key=lambda r: -r['corr'])
        b = sights[0]
        if _null_bad(b):
            # check if another sighting passes cleanly
            clean = [r for r in sights if not _null_bad(r)]
            if not clean:
                rejected_null += 1
                continue
            b = clean[0]
        agree = [r for r in sights if r is not b and r['cue'] == b['cue'] and r['corr'] >= AGREE and not _null_bad(r)]
        ok = b['corr'] >= ACCEPT or (b['corr'] >= AGREE and agree)
        if not ok:
            continue
        lines = D['secs'].get(sec)
        if not lines:
            continue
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
            'disagree': sum(1 for r in sights[1:] if r['cue'] != b['cue'] and r['corr'] >= ACCEPT and not _null_bad(r)),
            'applied': not story, **({'older_client': True} if story else {})}
    json.dump(out, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f"voice cues: {sum(v['applied'] for v in out.values())} lines get a cue, "
          f"{sum(not v['applied'] for v in out.values())} heard on story-voiced lines (older client, not applied), "
          f"{rejected_null} rejected by null guard; {len(by)} spoken lines searched -> {p}")


_W_BMAP = None
_W_BANKS = None


def _worker_init():
    global _W_BMAP, _W_BANKS
    os.environ['AUDIO_PRE_OVERLAY'] = 'all'
    _W_BMAP = bank_map()
    _W_BANKS = {os.path.basename(p) for p in glob.glob(os.path.join(ARCHIVE, 'voice', 'vo_adv', '*'))}


def _worker_one(v):
    if not os.path.exists(os.path.join(CACHE, 'rec', v + '.npy')):
        return v, []
    return v, detect(v, _W_BMAP, all_banks=_W_BANKS)


def main():
    a = sys.argv[1:]
    if a and a[0] == 'decide':
        return decide(int(a[a.index('--chapter') + 1]) if '--chapter' in a else None)
    out = os.path.join(ARCHIVE, 'detect', 'barks.json')
    if '--out' in a:
        out = a[a.index('--out') + 1]
        a = a[:a.index('--out')] + a[a.index('--out') + 2:]
    workers = 1
    if '--workers' in a:
        workers = int(a[a.index('--workers') + 1])
        a = a[:a.index('--workers')] + a[a.index('--workers') + 2:]
    res = json.load(open(out, encoding='utf-8')) if os.path.exists(out) else {}
    vids = a or sorted(am.load_data()['seen'])
    if workers > 1:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(workers, initializer=_worker_init) as ex:
            for i, (v, rows) in enumerate(ex.map(_worker_one, vids), 1):
                res[v] = rows
                if i % 50 == 0 or i == len(vids):
                    print(f'  barks {i}/{len(vids)} ({v}: {len(rows)} rows)', flush=True)
    else:
        bmap = bank_map()
        all_banks = {os.path.basename(p) for p in glob.glob(os.path.join(ARCHIVE, 'voice', 'vo_adv', '*'))}
        for v in vids:
            if os.path.exists(os.path.join(CACHE, 'rec', v + '.npy')):
                res[v] = detect(v, bmap, all_banks=all_banks)
    json.dump(res, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    n = sum(len(r) for r in res.values())
    print(f'barks: {n} spoken line sightings searched in {len(res)} recordings -> {out}', flush=True)


if __name__ == '__main__':
    main()
