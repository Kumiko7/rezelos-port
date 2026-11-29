"""Reconcile our choice lines with the fan-wiki list (archive/external/choices_ch<N>.json; --chapter N, default 1).

Matches every wiki choice to a choice line of the rebuilt sections, classifies label and gain_points
differences, checks the wiki's points against the detected face icons (client rule) and the detected
rewards, and writes the overlay archive/detect/choices_wiki.json. Nothing in archive/scenario,
archive/rebuild or the other detect files is touched.

The wiki is a prior; the recordings decide. Evidence that can mark an option confirmed:
  confirmed_by_frame      the detected reward (points bar change across the choice, detect_points.py)
                          equals the wiki's gain exactly
  confirmed_by_face_icon  the detected face icon (detect_faces.py) equals the icon the client picks for the
                          wiki's gain (largest |value|, ties to the lowest index, <=0 is down). This checks the
                          dominant stat and its sign only, not magnitudes or minor components, and only counts
                          where the detector is trustworthy (FACE_TRUST, measured in the note)
Labels: label_status is 'ocr_raw_exact' when the wiki's spelling occurs verbatim in a raw OCR reading at the
buttons' height in a sighting of the line (archive/ocr_raw).

A run replaces its chapter's entries in the overlay and keeps the other chapters' (2026-11-20, chapter 2).

usage: reconcile_choices.py [--chapter N] [--out archive/detect/choices_wiki.json] [--report <json>]
"""
import argparse, collections, difflib, glob, json, os, re, unicodedata

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
ANN = os.path.join(ROOT, 'archive', 'rebuild', 'annotated')
CHAPTER = 1                 # --chapter
WIKI = lambda: os.path.join(ROOT, 'archive', 'external', f'choices_ch{CHAPTER}.json')
RAW = os.path.join(ROOT, 'archive', 'ocr_raw')
STATS = ['int', 'courage', 'nori', 'charm']
LABEL_Y = (430, 700)

# wiki episode key -> our sections, derived from the sb_sections.json video titles and confirmed by label votes
EPISODE_SECTIONS_CH1 = {
    '1': [1001], '2': [1014], '3': [1019], '4': [1010], '5': [1009], '6': [1002],
    '7前': [1021], '7後': [1029], '8': [1003], '9': [1004], '10': [1041], '11': [1042], '12': [1043], '13': [1049],
    'ヴィルヘルム7': [1026], 'ヴィルヘルム10': [1046], 'ラム7': [1028], 'ラム10': [1048],
    'ユリウス7': [1025], 'ユリウス10': [1045], 'ミミ7前': [1027], 'ミミ7後': [1024], 'ミミ10': [1047],
}
# chapter 2 (2026-11-20), from label votes of every wiki choice against every chapter-2 fork (docs/notes/x5-ch2-choices.md):
# 2514-2517 replay 本編12-15 on the エミリア route with the same choices, 2511 holds 本編4's 王の理由 choices again,
# 2013 opens with 本編2's 使用人の日々. Each section is matched on its own (one wiki choice can match in each).
EPISODE_SECTIONS_CH2 = {
    '本編1': [2011], '本編2': [2012, 2013], '本編3': [2013], '本編4': [2021, 2511], '本編5': [2022], '本編6': [2023],
    '本編7': [2031], '本編8': [2032], '本編9': [2033], '本編10': [2041], '本編11': [2042], '本編12': [2051, 2514],
    '本編13': [2052, 2515], '本編14': [2053, 2516], '本編15': [2054, 2517], '本編17': [2061], '本編18': [2062],
    'エミリア5': [2024], 'エミリア6': [2025], 'エミリア11前編': [2043],
    'ロズワール3': [2711], 'ロズワール4': [2712], 'ロズワール5': [2713], 'ラインハルト8': [2611],
}
# chapter 3 (新章1, 2026-11-23), from the section names (route + 第N話) of the master data; 本編1 holds 監獄王 第1話 (3011's
# scene 2010), and IFルート：ラインハルト is a branch inside 3211
EPISODE_SECTIONS_CH3 = {
    '本編1': [3011], '本編2': [3012], '本編3': [3021], '本編4': [3022], '本編5': [3031], '本編6': [3032], '本編7': [3033],
    '本編8': [3041], '本編11': [3051], 'True9': [3042], 'True10': [3043], 'True12': [3052], 'True13': [3053],
    'オットー9': [3046], 'オットー10': [3047], 'オットー12': [3056], 'リカード9': [3048], 'リカード10': [3049],
    'リカード12': [3058], '監獄王2': [3211], '監獄王3': [3212],
}
EPISODE_SECTIONS = EPISODE_SECTIONS_CH1
MATCH_MIN = 0.62
# a detected face may confirm a wiki value only if, among the options whose gain the points bar confirmed, that face
# is right at least FACE_PRECISION of the time with at least FACE_MIN_N such options (measured in main)
FACE_PRECISION, FACE_MIN_N = 0.7, 5


def norm(s):
    return re.sub(r'[「」『』？?！!\s…・。、\d]', '', unicodedata.normalize('NFKC', s or ''))


def sim(a, b):
    a, b = norm(a), norm(b)
    return difflib.SequenceMatcher(None, a, b).ratio() if a and b else 0.0


def face_of(g):
    """ADVChoice.SetFaceIcon: the stat with the largest |value| (ties: lowest index); positive is up, else down."""
    m = max(abs(v) for v in g)
    i = next(i for i, v in enumerate(g) if abs(v) == m)
    return STATS[i] + ('_up' if g[i] > 0 else '_down')


def load_ours():
    out = []
    for f in sorted(glob.glob(os.path.join(ANN, f'ch{CHAPTER:03d}_s*.json'))):
        if f.endswith('videos.json'):
            continue
        sec = int(os.path.basename(f)[7:11])
        lines = json.load(open(f, encoding='utf-8'))
        for n, x in enumerate(lines):
            s = x.get('_src') or {}
            c = s.get('choice')
            if len(x['branch_list']) < 2:
                continue
            # ours as it was before the wiki overlay (apply_detections.py _src.pre_wiki), not as an earlier run left it
            pre = s.get('pre_wiki') or {}
            subj = pre.get('labels') or [b['msg_quote_subject'] for b in x['branch_list']]
            labs = [subj[k] or (c['labels'][k] if c and k < len(c['labels']) else '') for k in range(len(x['branch_list']))]
            c = c or {}
            ch = s.get('choices') or []
            side = [0, 1]
            if len(ch) == 2:       # screen order from the OCR of the buttons, when it is clear
                st = sim(labs[0], ch[0]) + sim(labs[1], ch[1]); cr = sim(labs[0], ch[1]) + sim(labs[1], ch[0])
                if cr > st + 0.2:
                    side = [1, 0]
            faces = (pre.get('faces') if 'faces' in pre else c.get('faces')) or [None, None]
            out.append(dict(
                section=sec, sid=x['scenario_id'], order=n, video=s['video'], t=s['t'],
                labels=labs[:2], gains=(pre.get('gain_points') or [b['gain_points'] for b in x['branch_list']])[:2],
                faces=[faces[side[k]] for k in (0, 1)], side=side,
                has_choice=bool(s.get('choice')), locked=(c.get('locked') or [False, False])[:2], route=bool(c.get('route')),
                reply=[bool(r) for r in (c.get('replies') or [None, None])][:2],
                copies=[(cp['video'], cp['t']) for cp in (s.get('copies') or [])], shown=c.get('shown'),
                reward_from=[int(k) for k in (s.get('reward_from') or {})], n_branches=len(x['branch_list']),
                nexts=[b['transition_list'][0]['next_scenario_id'] for b in x['branch_list']][:2],
                copy_next=[(cp['video'], cp['t'], cp.get('next')) for cp in (s.get('copies') or [])]))
    return out


def pair_score(w, o):
    L, R = w['left'], w['right']
    a, b = o['labels']

    def s(x, y):
        return 0.4 if not norm(y) else sim(x, y)    # an unread label is neutral
    if not norm(R):
        return max(s(L, a), s(L, b)) * 0.9, False
    st = (s(L, a) + s(R, b)) / 2
    cr = (s(L, b) + s(R, a)) / 2
    fused = max(sim(L + R, a), sim(L + R, b))          # both labels read as one string (1004/37)
    if fused >= 0.8 and fused > max(st, cr):
        return 0.8, False
    return (st, False) if st >= cr else (cr, True)


def fused_index(w, o):
    """The branch whose label is both wiki labels read as one string, if that is what matched."""
    if not norm(w['right']):
        return None
    f = [sim(w['left'] + w['right'], l) for l in o['labels']]
    st = (sim(w['left'], o['labels'][0]) + sim(w['right'], o['labels'][1])) / 2
    cr = (sim(w['left'], o['labels'][1]) + sim(w['right'], o['labels'][0])) / 2
    return f.index(max(f)) if max(f) >= 0.8 and max(f) > max(st, cr) else None


def recover_unlabelled(wiki, ours, match):
    """A section's one unmatched two-option wiki choice and its one fork with no readable labels: paired by
    elimination (score 0). A candidate for the labels, not a match on evidence."""
    got = {(m[0]['section'], m[0]['sid']) for m in match.values()}
    for sec in {sec for secs in EPISODE_SECTIONS.values() for sec in secs}:
        ws = [i for i, w in enumerate(wiki) if (i, sec) not in match and sec in EPISODE_SECTIONS.get(w['episode'], []) and norm(w['right'])]
        os_ = [o for o in ours if o['section'] == sec and (sec, o['sid']) not in got and not any(norm(l) for l in o['labels'])]
        if len(ws) == 1 and len(os_) == 1:
            match[(ws[0], sec)] = (os_[0], 0.0, False)
    return match


def assign(wiki, ours):
    by_sec = collections.defaultdict(list)
    for o in ours:
        by_sec[o['section']].append(o)
    cands = []
    for i, w in enumerate(wiki):
        for sec in EPISODE_SECTIONS.get(w['episode'], []):
            for o in by_sec[sec]:
                sc, swap = pair_score(w, o)
                if sc >= MATCH_MIN:
                    cands.append((-round(sc, 3), o['order'], i, o['sid'], sc, swap, o))
    cands.sort(key=lambda c: c[:4])
    done_w, done_o, match, ambiguous = set(), set(), {}, []
    for _, _, i, sid, sc, swap, o in cands:
        ok = (o['section'], sid)
        if (i, o['section']) in done_w or ok in done_o:      # one-to-one inside each section
            continue
        rivals = [c for c in cands if c[2] == i and c[6]['section'] == o['section'] and (c[6]['section'], c[3]) not in done_o
                  and c[3] != sid and c[4] >= sc - 0.02]
        if rivals:
            ambiguous.append(dict(wiki=i, section=o['section'], sid=sid, rivals=[(c[3], round(c[4], 3)) for c in rivals]))
        done_w.add((i, o['section'])); done_o.add(ok); match[(i, o['section'])] = (o, sc, swap)
    return match, ambiguous


_RAW = {}


def raw_label_hits(o, wiki_label):
    """Raw OCR readings at the buttons' height, in the sightings of the line, that equal the wiki spelling."""
    hits, best, want = 0, 0.0, norm(wiki_label)
    if not want:
        return 0, 0.0
    windows = collections.defaultdict(list)
    for v, t in o['copies'] or [(o['video'], o['t'])]:
        windows[v].append((t - 0.5, t + (o['shown'] or 10) + 1.5))
    for v, ws in windows.items():
        if v not in _RAW:
            _RAW.clear()
            p = os.path.join(RAW, v + '.jsonl')
            _RAW[v] = [json.loads(l) for l in open(p, encoding='utf-8')] if os.path.exists(p) else []
        for r in _RAW[v]:
            if any(a <= r['t'] <= b for a, b in ws):
                for l in r['lines']:
                    if LABEL_Y[0] <= l['box'][1] <= LABEL_Y[1]:
                        if norm(l['text']) == want:
                            hits += 1
                        best = max(best, sim(l['text'], wiki_label))
    return hits, round(best, 3)


POINTS = os.path.join(ROOT, 'archive', 'detect', 'points.json')
LOOKBACK = 40.0        # s: the bar is read up to this long before the choice (it is not shown on every line)
WINDOW = 45.0          # s of recording after a choice in which the bar's change is looked for
MAX_GAIN = 50          # chapter 1: its gains are at most 50
max_gain = lambda: MAX_GAIN if CHAPTER == 1 else 250      # chapter 2's go to 200


def window_rewards(ours):
    """For every sighting that took an option (its next line is one branch's), the change of the points bar
    from the readings at the choice to the first different reading after it (stable: the next reading, if
    there is one before the window ends, equals it), before any other choice line of that recording.
    Uses detect_points.py's stored readings only. Returns {(section, sid): {branch: [gain, ...]}}."""
    pts = json.load(open(POINTS, encoding='utf-8'))
    out = collections.defaultdict(lambda: collections.defaultdict(list))
    by_sec = collections.defaultdict(list)
    for o in ours:
        by_sec[o['section']].append(o)
    for sec, lst in by_sec.items():
        reads = collections.defaultdict(list)
        for r in pts.get('ch%03d_s%d.json' % (CHAPTER, sec), []):
            if all(v is not None and v <= 9999 for v in r['points']):  # the bar's boxes hold four digits: 魅力 reaches 1020 in chapter 8 (2026-11-29; the limit was 999)
                reads[r['video']].append((r['t'], r['points']))
        for v in reads:
            reads[v].sort(key=lambda r: r[0])
        choice_t = collections.defaultdict(list)             # every choice sighting of the recording, all sections
        for o in ours:
            for v, t, _ in o['copy_next']:
                choice_t[v].append(t)
        for o in lst:
            for v, t, nx in o['copy_next']:
                if nx is None or o['nexts'].count(nx) != 1:
                    out[(sec, o['sid'])]['?'].append(('none:no_next', None, None))
                    continue
                k = o['nexts'].index(nx)
                rs = reads.get(v, [])
                prev = max([tt for tt in choice_t[v] if tt < t - 0.5] + [t - LOOKBACK])
                before = [p for tt, p in rs if max(prev, t - LOOKBACK) + 1.5 < tt <= t + 1.5]
                if not before:
                    out[(sec, o['sid'])][k].append(('none:no_reading_at_choice', None, None))
                    continue
                b = before[-1]
                limit = min([tt for tt in choice_t[v] if tt > t + 1.0] + [t + WINDOW])
                after = [(tt, p) for tt, p in rs if t + 1.5 < tt <= min(limit, t + WINDOW)]
                ch = next((i for i, (tt, p) in enumerate(after) if p != b), None)
                if ch is None:
                    out[(sec, o['sid'])][k].append(('nochange' if after else 'none:no_reading_after', [0, 0, 0, 0] if after else None, b))
                    continue
                p = after[ch][1]
                stable = ch + 1 >= len(after) or after[ch + 1][1] == p
                g = [y - x for x, y in zip(b, p)]
                out[(sec, o['sid'])][k].append(('change' if stable and all(abs(x) <= max_gain() for x in g) else 'none:unstable', g, b))
    return out


def bar_check(wg, wr):
    """Does the bar's measured change agree with the wiki's gain? The bar floors at 0 (a -2 on a stat that
    stands at 0 shows nothing), so the prediction is max(0, before + wiki). 'match' needs a record whose
    visible change equals the prediction and which has at least one visible component; components the floor
    hides (before + wiki < 0) are returned as unobservable. Returns (verdict, unobservable stats, mismatches)."""
    if wg is None:
        return 'no_wiki_value', [], 0
    recs = [(kd, g, b) for kd, g, b in wr if kd in ('change', 'nochange')]
    if not recs:
        return 'no_reading', [], 0
    ok, bad, unobs = False, 0, []
    for kd, g, b in recs:
        pred = [max(0, x + y) for x, y in zip(b, wg)]
        seen = [x + y for x, y in zip(b, g)]
        if pred == seen and pred != b:
            ok = True
            unobs = [i for i, (x, y) in enumerate(zip(b, wg)) if y < 0 and x + y < 0]
        elif pred != seen:
            bad += 1
    return ('match' if ok else ('mismatch' if bad else 'uninformative')), unobs, bad


def arrow_patterns(arrows, o):
    """The arrow patterns (not all '-') seen in at least MIN_FRAMES frames of one sighting of the line."""
    sights = arrows['readings'].get(f"{o['video']}@{o['t']}", {})
    seen = {p for pats in sights.values() for p, n in pats.items() if n >= 2 and p != '----'}
    return seen if sights else None


def pat_of(g):
    return ''.join('u' if v > 0 else 'd' if v < 0 else '-' for v in g)


def arrow_taken(arrows, o, k):
    """Dominant arrow pattern of each sighting that took branch k (the hold after the choice shows the taken
    option's arrows longest). Returns a list of patterns."""
    out = []
    sights = arrows['readings'].get(f"{o['video']}@{o['t']}", {})
    for v, t, nx in o['copy_next']:
        if nx is None or o['nexts'].count(nx) != 1 or o['nexts'].index(nx) != k:
            continue
        pats = sights.get(f"{v}@{max(0.0, t - 0.5):.2f}", {})
        pats = {p: n for p, n in pats.items() if n >= 2 and p != '----'}
        if pats:
            out.append(max(pats, key=pats.get))
    return out


def gain_class(ours, wiki):
    if wiki is None:
        return 'wiki_ambiguous'
    if ours == wiki:
        return 'agree_zero' if not any(wiki) else 'agree'
    if not any(ours):
        return 'missing_in_ours'
    if all(o == 0 or o == w for o, w in zip(ours, wiki)):
        return 'partial_in_ours'                     # what we have is part of the wiki's value
    if not any(wiki):
        return 'ours_extra'
    return 'conflict'


def label_class(ours, wiki):
    if norm(ours) == norm(wiki):
        return 'same'
    if not norm(ours):
        return 'ours_empty'
    return 'ocr_misread' if sim(ours, wiki) >= 0.5 else 'ours_garbage_or_other'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--chapter', type=int, default=1)
    ap.add_argument('--out', default=os.path.join(ROOT, 'archive', 'detect', 'choices_wiki.json'))
    ap.add_argument('--report', default=None)
    ap.add_argument('--requests', default=None, help='write the arrow-detector requests (matched lines) here')
    ap.add_argument('--arrows', default=None, help='detect_arrows.py output to use')
    ap.add_argument('--no-raw', action='store_true', help='skip the raw OCR label check (slow)')
    a = ap.parse_args()
    global CHAPTER, EPISODE_SECTIONS
    CHAPTER = a.chapter
    EPISODE_SECTIONS = {1: EPISODE_SECTIONS_CH1, 2: EPISODE_SECTIONS_CH2, 3: EPISODE_SECTIONS_CH3}[CHAPTER]
    wiki = json.load(open(WIKI(), encoding='utf-8'))['choices']
    ours = load_ours()
    match, ambiguous = assign(wiki, ours)
    match = recover_unlabelled(wiki, ours, match)
    used = {(m[0]['section'], m[0]['sid']) for m in match.values()}
    if a.requests:
        json.dump([dict(key=f"{o['video']}@{o['t']}", copies=[list(c) for c in (o['copies'] or [(o['video'], o['t'])])]) for o, _, _ in match.values()],
                  open(a.requests, 'w', encoding='utf-8'))
    arrows = json.load(open(a.arrows, encoding='utf-8')) if a.arrows else None
    if arrows:
        rep_arrows = dict(frames=arrows['frames'], up_and_down_on_one_stat=arrows['both_up_and_down_on_one_stat'])
    win = window_rewards(ours)
    rep = dict(n_wiki=len(wiki), n_ours=len(ours), matched=len(match))
    entries, flat = {}, []
    for (i, _sec), (o, sc, swap) in sorted(match.items(), key=lambda kv: (kv[1][0]['video'], kv[1][0]['t'])):
        w = wiki[i]
        key = f"{o['video']}@{o['t']}"
        e = entries.setdefault(key, dict(video=o['video'], t=o['t'], section=o['section'], scenario_id=o['sid'],
                                         wiki=dict(episode=w['episode'], section=w['section'], choice=w['choice'], mapping=w['mapping'], note=w.get('note')),
                                         match_score=round(sc, 3), order_swapped=swap, route=o['route'], options=[]))
        wopts = [(w['left'], w['left_gain'])] + ([(w['right'], w['right_gain'])] if norm(w['right']) else [])
        for j, (wl, wg) in enumerate(wopts):
            k = (1 - j if swap else j) if len(wopts) == 2 else max((0, 1), key=lambda k: sim(wl, o['labels'][k]))
            fk = fused_index(w, o)
            k = k if fk is None else fk
            ol, og = o['labels'][k], o['gains'][k]
            gc, lc = gain_class(og, wg), label_class(ol, wl)
            wr = win[(o['section'], o['sid'])].get(k, [])
            fw = face_of(wg) if wg is not None else None
            fd = o['faces'][k]
            fagree = None if (fd is None or fw is None) else fd == fw
            if len(wopts) == 2 and wg is not None and wopts[1 - j][1] is not None:
                if any(og) and og != wg and og == wopts[1 - j][1]:
                    gc = 'order_conflict'               # our points are the wiki's for the other option
            hits, bestraw = (None, None) if (lc == 'same' or a.no_raw) else raw_label_hits(o, wl)
            verdict, unobs, nmis = bar_check(wg, wr)
            exp = None if wg is None else ''.join('u' if v > 0 else 'd' if v < 0 else '-' for v in wg)
            seen = arrow_patterns(arrows, o) if arrows else None
            expected_all = {''.join('u' if v > 0 else 'd' if v < 0 else '-' for v in g) for _, g in wopts if g is not None} - {'----'}
            taken = arrow_taken(arrows, o, k) if arrows else []
            if seen is None or exp is None or exp == '----':
                av = 'not_tested'
            elif taken and exp not in taken:
                av = 'attribution_disagrees' if exp in seen else ('absent' if seen else 'no_arrows_read')
            elif exp in seen:
                av = 'match'
            elif not seen:
                av = 'no_arrows_read'
            elif seen - expected_all:
                av = 'foreign'
            else:
                av = 'other_option_only'
            if wg is None:
                status = 'wiki_only_unverified'
            elif gc == 'agree' and k in o['reward_from']:
                status = 'confirmed_by_frame'
            elif verdict == 'match':
                status = 'confirmed_by_frame'
            elif av == 'match' and (gc not in ('conflict', 'order_conflict', 'ours_extra') or (seen is not None and any(og) and pat_of(og) not in seen)):
                status = 'confirmed_by_frame'      # a stored reward that the arrows contradict is a detector artefact
            elif gc in ('conflict', 'order_conflict', 'ours_extra') or verdict == 'mismatch' or av in ('foreign', 'absent'):
                status = 'conflict'
            else:
                status = 'wiki_only_unverified'
            if fk is not None or sc == 0.0:
                status = 'wiki_only_unverified'       # fused labels / paired by elimination: the option cannot be told apart
            changes = wg is not None and wg != og
            opt = dict(index=k, wiki_side=['left', 'right'][j], label=wl, gain_points=wg, source=w['source'], status=status,
                       apply=status in ('confirmed_by_frame', 'confirmed_by_face_icon') and changes and fk is None,
                       label_fused=fk is not None, label_by_elimination=sc == 0.0,
                       label_status='same' if lc == 'same' else ('ocr_raw_exact' if hits else 'wiki_only_unverified'),
                       apply_label=lc != 'same' and bool(hits),
                       gain_class=gc, label_class=lc, label_raw_exact_hits=hits, label_raw_best=bestraw,
                       face_wiki=fw, face_detected=fd, face_agrees=fagree, bar_check=verdict, bar_unobservable=unobs, arrows_expected=exp, arrows_seen=sorted(seen) if seen is not None else None, arrows_taken=taken, arrows_check=av, ours_pattern_seen=(pat_of(og) in seen) if (seen is not None and any(og)) else None,
                       evidence=('bar_change' if (status == 'confirmed_by_frame' and (verdict == 'match' or (gc == 'agree' and k in o['reward_from']))) else 'arrows_sign_pattern' if status == 'confirmed_by_frame' else None),
                       magnitude_verified=bool(status == 'confirmed_by_frame' and (verdict == 'match' or (gc == 'agree' and k in o['reward_from']))), bar_records=[dict(kind=kd, gain=g, before=b0) for kd, g, b0 in wr],
                       ours=dict(label=ol, gain_points=og, face=fd, locked=o['locked'][k], has_reply=o['reply'][k], reward_detected=k in o['reward_from']))
            e['options'].append(opt)
            flat.append((o, w, opt))
    # how far the detected face can be trusted: its precision against options the points bar confirmed
    table = collections.defaultdict(collections.Counter)
    for o, w, p in flat:
        if p['status'] == 'confirmed_by_frame' and p['face_detected'] and p['face_wiki']:
            table[p['face_detected']][p['face_wiki'] == p['face_detected']] += 1
    trust = {f for f, c in table.items() if sum(c.values()) >= FACE_MIN_N and c[True] / sum(c.values()) >= FACE_PRECISION}
    rep['face_precision_on_frame_confirmed'] = {f: dict(c) for f, c in table.items()}
    rep['face_trusted'] = sorted(trust)
    for o, w, p in flat:
        if p['status'] == 'wiki_only_unverified' and p['face_agrees'] and any(p['gain_points'] or []) and p['face_detected'] in trust and not o['route']:
            p['status'] = 'confirmed_by_face_icon'
            p['apply'] = p['gain_points'] != p['ours']['gain_points']
    cnt = lambda f: dict(collections.Counter(f(o, w, p) for o, w, p in flat))
    rep['n_options'] = len(flat)
    rep['gain_class'] = cnt(lambda o, w, p: p['gain_class'])
    rep['label_class'] = cnt(lambda o, w, p: p['label_class'])
    rep['status'] = cnt(lambda o, w, p: p['status'])
    rep['apply'] = cnt(lambda o, w, p: p['apply'])
    rep['apply_label'] = cnt(lambda o, w, p: p['apply_label'])
    rep['face'] = cnt(lambda o, w, p: 'no_detection' if p['face_agrees'] is None else ('agree' if p['face_agrees'] else 'disagree'))
    rep['face_pairs'] = dict(collections.Counter(f"{p['face_wiki']}>{p['face_detected']}" for o, w, p in flat if p['face_detected'] and p['face_wiki']).most_common())
    rep['order_swapped'] = sum(1 for e in entries.values() if e['order_swapped'])
    if arrows:           # chance level: each option's expected pattern against the arrows read at another choice
        ents = list(entries.values())
        tested = hit = 0
        for n, e in enumerate(ents):
            other = ents[(n + 7) % len(ents)]
            seen = arrow_patterns(arrows, dict(video=other['video'], t=other['t']))
            for o in e['options']:
                if o['arrows_expected'] and o['arrows_expected'] != '----' and seen:
                    tested += 1
                    hit += o['arrows_expected'] in seen
        rep['arrows_chance_level'] = dict(tested=tested, matched_against_another_choice=hit)
    att = [(p['arrows_expected'] in p['arrows_taken']) for o, w, p in flat if p['arrows_taken'] and p['arrows_expected'] not in (None, '----')]
    rep['arrows_taken_sightings'] = dict(options=len(att), dominant_equals_wiki=sum(att))
    rep['arrows_check'] = cnt(lambda o, w, p: p['arrows_check'])
    rep['evidence'] = cnt(lambda o, w, p: p['evidence'])
    rep['ambiguous'] = ambiguous
    got = {i for i, _ in match}
    rep['wiki_only'] = [dict(i=i, **{k: wiki[i][k] for k in ('episode', 'section', 'choice', 'left', 'right')}) for i in range(len(wiki)) if i not in got]
    rep['ours_only'] = [dict(section=o['section'], sid=o['sid'], key=f"{o['video']}@{o['t']}", labels=o['labels']) for o in ours if (o['section'], o['sid']) not in used]
    if os.path.exists(a.out):     # the other chapters' entries stay
        old = json.load(open(a.out, encoding='utf-8'))['entries']
        mine = {sec for secs in EPISODE_SECTIONS.values() for sec in secs} | {o['section'] for o in ours}
        entries = {**{k: e for k, e in old.items() if e['section'] not in mine}, **entries}
    json.dump(dict(_about='Wiki reconciliation of the choices (reconcile_choices.py --chapter N), keyed by line key video@t. '
                          'apply=true only for options whose status is confirmed_by_frame or confirmed_by_face_icon and whose gain differs from ours; '
                          'apply_label=true only where a raw OCR reading equals the wiki spelling. Not applied to archive/scenario.',
                   entries=entries), open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if a.report:
        json.dump(rep, open(a.report, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in rep.items() if k not in ('wiki_only', 'ours_only', 'ambiguous')}, ensure_ascii=False, indent=1))
    print('wiki_only', len(rep['wiki_only']), 'ours_only', len(rep['ours_only']), 'ambiguous', len(ambiguous))


if __name__ == '__main__':
    main()
