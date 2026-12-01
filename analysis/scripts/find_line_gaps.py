"""Lines on screen that no published line holds, found from the recordings' timing (2026-11-29).

The reader misses some lines entirely: a dash-only bubble (――――。) has no letters it keeps, a title card read badly
leaves a whole scene to no section (4061's 霧, 5-274 s), a reading the build merged into an earlier copy leaves nothing
at its own time (4031, 4062, 4211). Server data cannot be trusted to list them. The recordings can: in a recording
played through, one bubble follows another with a short, steady change between them, so time on screen that no line
holds is a line, or something else that can be named.

For each recording of the chosen chapters:
  - the held units: the reading units (archive/ocr_units) that a published line has as a sighting (_src.copies);
  - between two consecutive held units, the dead time: the next held unit's start minus this one's end;
  - what explains dead time: the choice screen after a choice line, an anime clip (movie_matches*.json), a battle
    (units with the battle badge X.0 / X25 / x7.0 or WAVE / VICTORY / TARGET), the scene and location cards and the
    Complete / flow chart screens, and the recorder's own reloads (a backwards jump in the section's lines);
  - units in the dead time that no line holds and that read like dialogue are reported as `unheld` (a reading the build
    dropped or folded into another line); dead time with no such unit and nothing to explain it beyond the measured
    change time is `silent` (a bubble the reader could not read, or a stretch no section took).

The expected change time is measured, not assumed: per recording kind (くりあ auto ×1, straightbet tapped through, the
story channel's phone captures), the distribution of dead time between two plain consecutive lines (no choice, nothing
in between). A candidate is dead time above that kind's q95 plus MARGIN, with no explanation covering it.

Each candidate gets its neighbours (section, scenario id, text) and the span; `--truth` scores the run against the
known missing lines of chapters 0-3 (the dash-line overrides' spans, the inserted lines).

usage: find_line_gaps.py --chapter 1,2 [--truth] [--out archive/detect/line_gaps_ch1-2.json]
"""
import bisect, collections, glob, json, os, re, statistics, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # python -I leaves the script's folder out
import bubble_cache

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
ANN = os.path.join(ROOT, 'archive', 'rebuild', 'annotated')
UNITS = os.path.join(ROOT, 'archive', 'ocr_units')
TOL = 0.6               # s: a sighting this close to a unit's start is that unit
MARGIN = 0.6            # s above the kind's q95 change time
JP = re.compile(r'[぀-ヿ㐀-鿿]')
BATTLE_NAME = re.compile(r'^[Xx]\s?[\d.]+$|^[Xx]\d')
BATTLE_TEXT = re.compile(r'WAVE|VICTORY|TARGET|GUARD|攻撃アップ|速度アップ|行動ゲージ|クリティカル|潜在|業物')
SCREEN_TEXT = re.compile(r'Compl|プレイ進行|次に進む|開放可能|スタートへ|現在地|フローチャート|本編、?$|分岐発生|ルートが変化|IFルート')
CARD_TEXT = re.compile(r'^[―—–-]{1,2}.{0,24}[・･].{1,6}$')      # location cards: 「――王都の商い通り・昼」


def kind_of(video):
    return 'kuria' if re.match(r'0\d_', video) else 'st' if video.startswith('st_') else 'sb'


def sightings(x):
    s = x.get('_src') or {}
    cs = s.get('copies') or ([{'video': s['video'], 't': s['t']}] if s.get('t') is not None and s.get('video') else [])
    return [(c['video'], float(c['t'])) for c in cs if c.get('video')]


def dialogue_like(u):
    t = u['text'] or ''
    if u.get('samples', 0) < 4 or len(t) < 2:
        return False
    if BATTLE_NAME.search(u.get('name') or '') or BATTLE_TEXT.search(t) or SCREEN_TEXT.search(t):
        return False
    return len(JP.findall(t)) >= max(2, 0.5 * len(t.replace('\n', '')))


def explains(u):
    """What a non-line unit inside dead time is, or None."""
    t, n = u['text'] or '', u.get('name') or ''
    if BATTLE_NAME.search(n) or BATTLE_TEXT.search(t):
        return 'battle'
    if SCREEN_TEXT.search(t) or SCREEN_TEXT.search(n):
        return 'screen'
    if CARD_TEXT.search(t.strip()):
        return 'card'
    return None


# the bubble signal (bubble_cache.py: the text area at 15 fps): a line change closes the bubble (the scene shows through,
# about 0.3-0.5 s) and opens the next. Stable runs: frames whose change from the last is under RUN_EPS, at least RUN_MIN
# long. Two runs are the same kind when their mean difference is under SAME (a bubble against a bubble: 1-5; a bubble
# against the closed state: 60+, measured on 1048:199-203).
FPS = bubble_cache.FPS
RUN_EPS, RUN_MIN, SAME, HIDDEN_MIN, MIN_STD = 4.0, 3, 12.0, 0.2, 8.0
# MIN_STD: a dash bubble over a pale sky measures 13-15 (5043's hill, 2026-12-01: 17 lines under the old 15.0); the
# reader's own bubble test (read_hidden_lines.is_bubble) rejects the closed state that also passes there


def bubble_runs(video):
    a = bubble_cache.load(video)
    if a is None:
        return None, None
    a = np.asarray(a, dtype=np.float32)
    d = np.abs(np.diff(a, axis=0)).mean(axis=(1, 2))
    st = np.concatenate([[True], d < RUN_EPS])
    edges = np.flatnonzero(np.diff(np.concatenate([[0], st.astype(np.int8), [0]])))
    runs = [(i, j - 1) for i, j in zip(edges[::2], edges[1::2]) if j - i >= RUN_MIN]
    return a, runs


def held_pool(a, runs, times):
    """The bubble signal of the run each held character line sits in (the middle of its OCR unit, when its text is up):
    what this recording's speech bubbles look like. A sighting + 0.5 s can fall in the closed state, and a textured scene
    behind it passes for a bubble (chapter 0-2 sample, 24 of 24 false, 2026-11-29)."""
    if a is None or not runs:
        return None
    starts = [r[0] for r in runs]
    sel = []
    for t in times:
        f = int(t * FPS)
        i = bisect.bisect_right(starts, f) - 1
        if i >= 0 and runs[i][0] <= f <= runs[i][1]:
            sel.append(a[runs[i][1]])
    return np.stack(sel) if sel else None


def hidden_bubbles(a, runs, ta, tb, pool=None):
    """Bubble states between line A (its unit's last frame at ta) and line B (its unit's start tb): stable runs between
    A's run and B's, each a bubble like A's or B's (or like the other bubbles there), at least HIDDEN_MIN long. A change
    of text splits runs; typing does not (its frame-to-frame change is under RUN_EPS). In auto mode the bubble does not
    close between lines (the prologue's dash lines 0:3, 0:4 sit bubble to bubble); tapped through, it closes and
    opens (1048:199-203). [(start s, end s)]"""
    if a is None:
        return None
    starts = [r[0] for r in runs]
    lo = bisect.bisect_right(starts, int(ta * FPS)) - 1
    hi = bisect.bisect_right(starts, int(tb * FPS + 0.3 * FPS))
    win = runs[max(lo, 0):hi]
    if len(win) < 3:
        return []
    sig = lambda r: a[r[1]]
    like = lambda r, q: float(np.abs(sig(r) - sig(q)).mean()) < SAME
    # like a box some held line shows: a character's bubble between two narration boxes (4053:69, 2026-11-29) is like
    # neither neighbour
    known = lambda r: pool is not None and float(np.abs(pool - sig(r)).mean(axis=(1, 2)).min()) < SAME
    A, B = win[0], win[-1]
    out = []
    for r in win[1:-1]:
        # a bubble has text on it: a flat frame (a black or white flash, 1:20+96.0) is no line
        if (like(r, A) or like(r, B) or known(r)) and (r[1] - r[0] + 1) / FPS >= HIDDEN_MIN and float(sig(r).std()) >= MIN_STD:
            out.append((round(r[0] / FPS, 2), round((r[1] + 1) / FPS, 2)))
    return out


NEXT = {}       # (section, id) -> the ids its branches lead to
INSERTED = set()    # (section, id) of inserted lines (load_lines leaves them out)


def between(a, b, limit=8):
    """The fewest lines on a path from line a to line b (same section), or None when b is not within limit steps."""
    if a['sec'] != b['sec']:
        return None
    frontier, seen = [(a['id'], 0)], {a['id']}
    while frontier:
        i, d = frontier.pop(0)
        for j in NEXT.get((a['sec'], i), []):
            if j == b['id']:
                return d
            if j not in seen and d + 1 < limit:
                seen.add(j)
                frontier.append((j, d if (a['sec'], j) in INSERTED else d + 1))     # inserted lines are not counted
    return None


def load_lines(chapters):
    lines = {}                  # (video, t rounded) -> line info
    by_video = collections.defaultdict(list)
    for ch in chapters:
        for p in sorted(glob.glob(os.path.join(ANN, f'ch{ch:03d}_s*.json'))):
            if p.endswith('.videos.json'):
                continue
            sec = int(re.search(r'_s(\d+)\.json$', p)[1])
            for x in json.load(open(p, encoding='utf-8')):
                if ((x.get('_src') or {}).get('override') or {}).get('inserted'):
                    # inserted lines (this detector's finds and the hand inserts) are left out: the gaps stay those of
                    # the build, so a rerun reads the same bubbles under the same keys and finds only what is new.
                    # Counted, a hidden line has no unit and its gap starts at its bubble's start: a rerun after the
                    # 884 inserts found 456 runs, mostly the 0.4 s close-and-open (2026-11-30). apply_detections places
                    # each reading by time among the lines inserted between its neighbours.
                    NEXT[(sec, x['scenario_id'])] = [t['next_scenario_id'] for b in x.get('branch_list') or []
                                                     for t in (b.get('transition_list') or [])[:1] if not t.get('next_scenario_label')]
                    INSERTED.add((sec, x['scenario_id']))
                    continue
                info = dict(sec=sec, id=x['scenario_id'], text=x['msg_text'], speaker=x['msg_character'],
                            choice=len(x.get('branch_list') or []) > 1,
                            next=[t['next_scenario_id'] for b in x.get('branch_list') or []
                                  for t in (b.get('transition_list') or [])[:1] if not t.get('next_scenario_label')])
                NEXT[(sec, x['scenario_id'])] = info['next']
                for v, t in sightings(x):
                    by_video[v].append((t, info))
    for v in by_video:
        by_video[v].sort(key=lambda e: e[0])
    return by_video


def restored(chapters):
    """Lines no recording names (restored from the server data, build_sections.py): for each, the nearest lines before and
    after it on its path that a recording shows, in the same recording. [(section, id, text, video, t_before, t_after)]"""
    out = []
    for ch in chapters:
        for p in sorted(glob.glob(os.path.join(ANN, f'ch{ch:03d}_s*.json'))):
            if p.endswith('.videos.json'):
                continue
            sec = int(re.search(r'_s(\d+)\.json$', p)[1])
            L = json.load(open(p, encoding='utf-8'))
            by = {x['scenario_id']: x for x in L}
            prev = collections.defaultdict(list)
            for x in L:
                for b in x.get('branch_list') or []:
                    for t in b.get('transition_list') or []:
                        if not t.get('next_scenario_label'):
                            prev[t['next_scenario_id']].append(x['scenario_id'])
            for x in L:
                if sightings(x) or x.get('video') or not (x.get('msg_text') or '').strip():
                    continue            # (an anime clip line has no sighting either)
                def walk(i, step, seen=0):
                    while seen < 6:
                        nxt = prev.get(i, []) if step < 0 else [t['next_scenario_id'] for b in by[i].get('branch_list') or []
                                                                  for t in (b.get('transition_list') or [])[:1]
                                                                  if not t.get('next_scenario_label')]
                        if len(nxt) != 1 or nxt[0] not in by:
                            return None
                        i, seen = nxt[0], seen + 1
                        if sightings(by[i]):
                            return by[i]
                    return None
                a, b = walk(x['scenario_id'], -1), walk(x['scenario_id'], 1)
                if not a or not b:
                    out.append((sec, x['scenario_id'], x['msg_text'], None, None, None))
                    continue
                common = {v for v, _ in sightings(a)} & {v for v, _ in sightings(b)}
                for v in sorted(common):
                    ta = max(t for w, t in sightings(a) if w == v)
                    tb = min(t for w, t in sightings(b) if w == v and t > ta) if any(w == v and t > ta for w, t in sightings(b)) else None
                    if tb is not None:
                        out.append((sec, x['scenario_id'], x['msg_text'], v, ta, tb))
                        break
                else:
                    out.append((sec, x['scenario_id'], x['msg_text'], None, None, None))
    return out


def movies():
    out = collections.defaultdict(list)
    for p in glob.glob(os.path.join(ROOT, 'archive', 'movie_matches*.json')):
        for m in json.load(open(p, encoding='utf-8')):
            out[m['video']].append((m['start'], m['end']))
    return out


def scan(chapters):
    by_video = load_lines(chapters)
    mov = movies()
    gaps = []
    for v, held in sorted(by_video.items()):
        up = os.path.join(UNITS, v + '.json')
        if not os.path.exists(up):
            continue
        units = sorted(json.load(open(up, encoding='utf-8')), key=lambda u: u['start'])
        starts = [u['start'] for u in units]
        # each held sighting -> its unit (the nearest start within TOL)
        hu = []
        for t, info in held:
            i = bisect.bisect_left(starts, t - TOL)
            best = None
            while i < len(units) and units[i]['start'] <= t + TOL:
                if best is None or abs(units[i]['start'] - t) < abs(units[best]['start'] - t):
                    best = i
                i += 1
            hu.append((t, info, best))
        held_idx = {b for _, _, b in hu if b is not None}
        bub, runs = bubble_runs(v)
        pool = held_pool(bub, runs, [(units[i]['start'] + units[i]['end']) / 2 for _, info, i in hu
                                     if i is not None and info['speaker']])
        for (t0, a, i0), (t1, b, i1) in zip(hu, hu[1:]):
            end0 = units[i0]['end'] if i0 is not None else t0
            dead = t1 - end0
            if dead <= 0:
                continue
            inner = [u for j, u in enumerate(units) if end0 < u['start'] < t1 - 0.05 and j not in held_idx]
            why = collections.Counter(filter(None, (explains(u) for u in inner)))
            if any(s < t1 and e > end0 for s, e in mov.get(v, [])):
                why['movie'] += 1
            if a['choice']:
                why['choice'] += 1
            if a['sec'] == b['sec'] and b['id'] < a['id'] - 1 and not a['choice']:
                pass        # ids are not play order; reloads show as backwards jumps only with a choice before
            unheld = [u for u in inner if dialogue_like(u)]
            hidden = hidden_bubbles(bub, runs, end0, t1, pool if not (a['speaker'] and b['speaker']) else None)
            path = between(a, b)        # lines the data has between a and b (held by other recordings, or restored)
            gaps.append(dict(video=v, kind=kind_of(v), t0=round(end0, 2), t1=round(t1, 2), dead=round(dead, 2), hidden=hidden, path=path,
                             a=a, b=b, why=dict(why), unheld=[dict(start=u['start'], end=u['end'], name=u['name'],
                                                                   text=u['text']) for u in unheld]))
    return gaps


def check_restored(chapters, gaps):
    """Each restored line against its recording: `seen` when the span between its neighbours holds bubbles of its own
    (as many as the restored lines there), `unseen` when it holds none (the server repeats a dash line the screen shows
    once: 0:15/16, 1048:226/227; 10 of chapters 0-2's 17 restored dash lines, 2026-11-29), `unplayed` when no recording
    plays its neighbours."""
    R = restored(chapters)
    by_span = collections.defaultdict(list)
    for r in R:
        if r[3]:
            by_span[(r[3], round(r[4], 2), round(r[5], 2))].append(r)
    out = []
    for g in gaps:
        key = (g['video'], None, round(g['t1'], 2))
        hits = [rs for (v, ta, tb), rs in by_span.items() if v == g['video'] and tb == round(g['t1'], 2) and ta <= g['t0'] + 0.01]
        for rs in hits:
            n = len(g['hidden'] or [])
            for r in rs:
                out.append(dict(section=r[0], id=r[1], text=r[2], video=r[3], t_before=r[4], t_after=r[5],
                                bubbles=g['hidden'], verdict='seen' if g['hidden'] is not None and n >= len(rs) else
                                'unseen' if g['hidden'] is not None and n == 0 else 'unclear' if g['hidden'] is not None else 'no cache'))
            g['restored'] = len(rs)
    out += [dict(section=r[0], id=r[1], text=r[2], verdict='unplayed') for r in R if not r[3]]
    return out


def thresholds(gaps):
    """Per recording kind: q95 of the dead time between plain consecutive lines (nothing in between)."""
    plain = collections.defaultdict(list)
    for g in gaps:
        if not g['why'] and not g['unheld'] and g['a']['sec'] == g['b']['sec']:
            plain[g['kind']].append(g['dead'])
    out = {}
    for k, xs in plain.items():
        xs.sort()
        q = lambda f: xs[min(len(xs) - 1, int(f * len(xs)))]
        out[k] = dict(n=len(xs), median=q(0.5), q90=q(0.9), q95=q(0.95), q99=q(0.99), limit=round(q(0.95) + MARGIN, 2))
    return out


def candidates(gaps, th):
    out = []
    for g in gaps:
        lim = th.get(g['kind'], {}).get('limit', 2.0)
        if g['unheld']:
            out.append(dict(g, verdict='unheld'))
            # the gap's bubbles beside the units are read too (2026-11-30: 4012:167-168 had Emilia's two dash bubbles
            # either side of the unheld 「――？ エミリアたん？」, and the unit verdict alone left them unread; 13 runs in
            # 12 gaps of chapters 0-4). A run a unit overlaps is that unit.
            rest = [h for h in g['hidden'] or [] if not any(u['start'] < h[1] and u['end'] > h[0] for u in g['unheld'])]
            if rest and len(rest) > max(g.get('restored', 0), g['path'] or 0) and not ({'battle', 'movie', 'choice', 'screen'} & set(g['why'])):
                out.append(dict(g, hidden=rest, verdict='bubble'))
        elif g['hidden'] and len(g['hidden']) > max(g.get('restored', 0), g['path'] or 0) and not ({'battle', 'movie', 'choice', 'screen'} & set(g['why'])):
            out.append(dict(g, verdict='bubble'))
        elif g['hidden'] is None and g['dead'] > lim and not g['why']:
            out.append(dict(g, verdict='silent'))
    return out


def truth():
    d = json.load(open(os.path.join(ROOT, 'analysis', 'overrides', 'lines.json'), encoding='utf-8'))
    T = []
    for e in d['lines']:
        if e.get('tag') == 'dash-lines':
            m = re.search(r'placed in (\S+) at ([\d.]+)-([\d.]+)', e['reason'])
            if m:
                T.append(dict(kind='dash', section=e['section'], id=e['scenario_id'], video=m[1], t0=float(m[2]), t1=float(m[3])))
    for e in d['insert']:
        T.append(dict(kind='insert', section=e['section'], id=None, video=e['line']['video'], t0=e['line']['t'], t1=e['line']['t'] + 1))
    return T


def main():
    args = sys.argv[1:]
    chapters = [int(c) for c in args[args.index('--chapter') + 1].split(',')]
    out = args[args.index('--out') + 1] if '--out' in args else os.path.join(
        ROOT, 'archive', 'detect', f"line_gaps_ch{'-'.join(map(str, chapters))}.json")
    gaps = scan(chapters)
    th = thresholds(gaps)
    rest = check_restored(chapters, gaps)
    cands = candidates(gaps, th)
    print('restored lines:', collections.Counter(r['verdict'] for r in rest))
    print('change time per kind:', json.dumps(th))
    print('gaps', len(gaps), 'candidates', collections.Counter(c['verdict'] for c in cands))
    print('dead time of the candidates (s):', collections.Counter(min(10, int(c['dead'])) for c in cands))
    if '--truth' in args:
        secs = {f'ch{c:03d}' for c in chapters}
        T = [x for x in truth() if x['section'][:5] in secs]
        found = 0
        for x in T:
            hit = [c for c in cands if c['video'] == x['video'] and c['t0'] - 0.3 <= x['t0'] and x['t1'] <= c['t1'] + 0.3]
            g = [g for g in gaps if g['video'] == x['video'] and g['t0'] - 0.3 <= x['t0'] and x['t1'] <= g['t1'] + 0.3]
            found += bool(hit)
            print(f"  truth {x['kind']:6s} {x['section']} {x['id']} {x['video']} {x['t0']}-{x['t1']}: "
                  + (f"FOUND ({hit[0]['verdict']}, dead {hit[0]['dead']})" if hit else
                     f"missed (gap {g[0]['dead']} why {g[0]['why']} unheld {len(g[0]['unheld'])})" if g else 'missed (no gap: inside a held unit)'))
        print(f'truth: {found}/{len(T)} found')
    json.dump(dict(meta=dict(chapters=chapters, thresholds=th, margin=MARGIN), candidates=cands, restored=rest),
              open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('->', out)


if __name__ == '__main__':
    main()
