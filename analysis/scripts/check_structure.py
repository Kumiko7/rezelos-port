"""Structure checker for the published chapter 0-1 scenario files (read-only).

usage: check_structure.py [archive/scenario] [--sections 1014,1029] [--chapter 2] [--json out.json] [-v]

Encoding of the files, as read from the data and the master data:
  * a line continues through branch_list[*].transition_list[0].next_scenario_id (ids are
    1..n in depth-first order); one branch = plain line, 2+ = choice (dialogue and route alike)
  * a section end is a transition with next_scenario_label 'FINISH' that points at its own line
    (a section can have several: one per route end / loose tail). No transition carries a
    next_section_id; the jump to the next section lives only in the master data
  * the master data is archive/server/common_GetBaseData/type=Adv,key=0.decoded.json. The next
    section is chosen on the chart map, not in the script, so check 7 can only test: a FINISH exists
    when the master continues, a FINISH lies in a scene the master marks is_end, no transition
    names a section outside the master's next_section_id
Hard errors (exit 1): 1 ids/transitions, 2 unreachable (except lines cut off by a 'drop' override) or cycles, 3a reload replays, 6 missing scenes
(known gaps, listed in KNOWN_MISSING, are shown but do not fail). Everything else is reported only.
"""
import glob, json, os, re, sys
from collections import Counter, deque
from difflib import SequenceMatcher

KNOWN_MISSING = {(8012, 2010)}                     # 剣聖讃歌, behind key 104001: no recording takes that option (ch8-manual-pass.md; 1026 scene 24 restored 2026-12-05 from sb_byZulHjXgp4)
UI_WORDS = ('チュートリアル', '閉じる', 'SWIPE', 'LOG', 'AUTO', 'SKIP')
CHECKS = ['c1_ids', 'c1_trans', 'c2_unreach', 'c2_dropped', 'c2_cycle', 'c3a_replay', 'c3b_routes', 'c3c_same_path',
          'c4_empty_label', 'c4_same_label', 'c4_no_reply', 'c4_garbage', 'c4_halfwidth', 'c4_mismatch',
          'c5_brackets', 'c5_stray', 'c5_ichi', 'c5_latin', 'c5_ui', 'c5_name', 'c6_missing', 'c6_novideo',
          'c7_links']
HARD = ['c1_ids', 'c1_trans', 'c2_unreach', 'c2_cycle', 'c3a_replay', 'c6_missing']


def norm(s):
    return re.sub(r'[\s　―…・、。]', '', (s or '').replace('!', '！').replace('?', '？'))


def trans(l):
    return [t for b in l['branch_list'] for t in b['transition_list']]


def succ_of(l):
    return [t['next_scenario_id'] for b in l['branch_list'] for t in b['transition_list'][:1]
            if t['next_scenario_label'] != 'FINISH']


def graph_checks(lines):
    """-> ids, bad ids/transitions, unreachable ids, back edges, succ map"""
    ids = [l['scenario_id'] for l in lines]
    S = {l['scenario_id']: succ_of(l) for l in lines}
    idset = set(ids)
    dup = [i for i, n in Counter(ids).items() if n > 1]
    bad = []
    for l in lines:
        if not l['branch_list']:
            bad.append((l['scenario_id'], 'no branch_list'))
        for t in trans(l):
            if t['next_scenario_label'] == 'FINISH':
                if t['next_scenario_id'] != l['scenario_id']:
                    bad.append((l['scenario_id'], 'FINISH not self'))
            elif t['next_scenario_id'] not in idset:
                bad.append((l['scenario_id'], f"-> {t['next_scenario_id']} missing"))
            if t['next_section_id']:
                bad.append((l['scenario_id'], f"next_section_id {t['next_section_id']}"))
    seen, order, back = set(), [], []
    if ids:
        state = {}
        stack = [(ids[0], iter(S[ids[0]]))]
        state[ids[0]] = 1
        while stack:
            n, it = stack[-1]
            for m in it:
                if m not in S:
                    continue
                if state.get(m) == 1:
                    back.append((n, m))
                elif m not in state:
                    state[m] = 1
                    stack.append((m, iter(S[m])))
                    break
            else:
                state[n] = 2
                stack.pop()
        seen = set(state)
    return dup, bad, [i for i in ids if i not in seen], back, S


def dist(S, a, b, limit):
    """steps from a to b along transitions, or None if more than limit / unreachable"""
    q, d = deque([a]), {a: 0}
    while q:
        n = q.popleft()
        if n == b:
            return d[n]
        if d[n] < limit:
            for m in S.get(n, []):
                if m not in d:
                    d[m] = d[n] + 1
                    q.append(m)
    return None


def reaches(S, a, b):
    return dist(S, a, b, 10 ** 6) is not None


def labels_of(l):
    return tuple(sorted(norm(b['msg_quote_subject']) for b in l['branch_list']))


def duplicates(lines, S):
    """3a reload replays, 3b the same line in different routes, 3c repeated on one path.
    Rule: key = (msg_text, msg_character) with whitespace/dashes/ellipses removed; keys shorter than 4
    characters (はい。 / ……) are ignored. Two copies a<b are
      (a) a replay if both are choices with the same set of labels (or, with all labels empty, the same
          set of replies): choice X, reply, common line, choice X. 'near' when b is within 10 transitions of a
          (or a of b); 'far' when the replay's copy was rejoined nowhere near (it sits in its own tail);
      (b) in different routes if neither line reaches the other (the time loops of the story may repeat lines);
      (c) otherwise (one reaches the other and they are not such a replay): a repeat on one path; this
          includes a choice whose other copy is a plain line (the reload copy lost its choice)."""
    groups = {}
    for l in lines:
        k = (norm(l['msg_text']), l['msg_character'])
        if len(k[0]) >= 4:
            groups.setdefault(k, []).append(l)
    out = {'a': [], 'b': [], 'c': []}
    for k, g in groups.items():
        for i in range(len(g)):
            for j in range(i + 1, len(g)):
                x, y = g[i], g[j]
                xi, yi = x['scenario_id'], y['scenario_id']
                near = dist(S, xi, yi, 10) is not None or dist(S, yi, xi, 10) is not None
                sig = lambda l: labels_of(l) if any(labels_of(l)) else tuple(sorted(norm(b['msg_quote']) for b in l['branch_list']))
                if len(x['branch_list']) > 1 and len(y['branch_list']) > 1 and sig(x) == sig(y):
                    out['a'].append((xi, yi, x, y, 'near' if near else 'far'))
                elif not reaches(S, xi, yi) and not reaches(S, yi, xi):
                    out['b'].append((xi, yi, x, y, ''))
                else:
                    out['c'].append((xi, yi, x, y, ''))
    return out


def choice_checks(l):
    """list of (check, detail) for one line with 2+ branches"""
    bl, res = l['branch_list'], []
    subj = [b['msg_quote_subject'] for b in bl]
    for i, b in enumerate(bl):
        s, q = subj[i], b['msg_quote']
        other = bl[1 - i]['msg_quote'] if len(bl) == 2 else ''
        if not s.strip():
            res.append(('c4_empty_label', f'option {i}'))
        if not q.strip():
            res.append(('c4_no_reply', f'option {i} ({s})'))
        bad = []
        if re.search(r'[A-Za-z0-9０-９]', s):
            bad.append('latin/digit')
        if 'SWIPE' in s.upper() or 'スワイプ' in s:
            bad.append('SWIPE')
        if len(s) > 10:
            bad.append('longer than 10')
        if len(norm(s)) >= 2 and other and norm(other).startswith(norm(s)):
            bad.append('prefix of the other reply')
        if len(bl) == 2 and s.strip() and not subj[1 - i].strip() and len(s) >= 8:
            bad.append('fused (other empty)')
        if bad:
            res.append(('c4_garbage', f'option {i} 「{s}」: ' + ', '.join(bad)))
        if re.search(r'[!?]', q):
            res.append(('c4_halfwidth', f'option {i} reply'))
    if len(bl) > 1 and len({norm(s) for s in subj if s.strip()}) < len([s for s in subj if s.strip()]):
        res.append(('c4_same_label', ' / '.join(subj)))
    # dialogue options normally share the next line, so only a choice with no reply at all and one target is bogus
    if len({t['next_scenario_id'] for b in bl for t in b['transition_list']}) == 1 and not any(b['msg_quote'].strip() for b in bl):
        res.append(('c4_same_label', f"no reply and all options lead to line {bl[0]['transition_list'][0]['next_scenario_id']}"))
    cl = (l.get('_src') or {}).get('choice')
    if cl and [norm(a) for a in cl['labels']] != [norm(a) for a in subj]:
        res.append(('c4_mismatch', f"published {subj} vs _src {cl['labels']}"))
    return res


def text_checks(l, names):
    t, res = l['msg_text'], []
    for a, b in ('「」', '『』', '()', '（）'):
        if t.count(a) != t.count(b):
            res.append(('c5_brackets', f'{a}{b} {t.count(a)}/{t.count(b)}'))
    if re.match(r'^[」』)）]', t) or re.search(r'[「『(（]$', t):
        res.append(('c5_stray', 'leading closing / trailing opening bracket'))
    for m in re.finditer(r'(?<=[ぁ-んァ-ヶ])一(?=[ぁ-んァ-ヶ！？…。、」\s]|$)', t):
        if not (t[m.end():m.end() + 1] == 'つ' and t[m.start() - 1:m.start()] in 'をがはにものだり'):
            res.append(('c5_ichi', t[max(0, m.start() - 2):m.end() + 2]))
    if re.search(r'[A-Za-z]', t):
        res.append(('c5_latin', ''.join(re.findall(r'[A-Za-z]+', t))[:12]))
    for w in UI_WORDS:
        if w in t:
            res.append(('c5_ui', w))
    rows = t.split('\n')
    r0 = rows[0].strip()
    if len(rows) > 1 and 2 <= len(r0) <= 10 and not re.search(r'[、。！？!?「」…―]', r0) and r0 != l['msg_character']:
        if any(r0 == n or (len(n) >= 3 and SequenceMatcher(None, r0, n).ratio() >= 0.8) for n in names):
            res.append(('c5_name', r0))
    return res


def master():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive', 'server',
                     'common_GetBaseData', 'type=Adv,key=0.decoded.json')
    b = json.load(open(p, encoding='utf-8'))
    secs = {s['id']: s for ch in b['AdventureSection'] for s in ch['section_list']}
    scenes = {s['section_id']: {x['scene_num']: x for x in s['scene_list']} for s in b['AdventureScene']}
    return secs, scenes


def main():
    args = [a for a in sys.argv[1:]]
    def opt(f):
        if f not in args:
            return None
        i = args.index(f)
        v = args[i + 1]
        del args[i:i + 2]
        return v
    only = opt('--sections')
    jpath = opt('--json')
    chapter = opt('--chapter')            # (2026-11-19) another chapter's files, e.g. a staged rebuild of chapter 2
    verbose = '-v' in args
    args = [a for a in args if a != '-v']
    root = args[0] if args else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive', 'scenario')
    annd = os.path.join(root, '..', 'rebuild', 'annotated')
    only = {int(x) for x in only.split(',')} if only else None
    secs, scenes = master()
    pat = f'ch{int(chapter):03d}_s*.json' if chapter else 'ch00[01]_s*.json'
    files = [p for p in sorted(glob.glob(os.path.join(root, pat)), key=lambda p: (os.path.basename(p)[:5], int(re.findall(r'_s(\d+)', p)[0])))
             if not p.endswith('.videos.json') and (not os.path.basename(p).startswith('ch000') or p.endswith('ch000_s1.json'))]
    data = {int(re.findall(r'_s(\d+)', p)[0]): json.load(open(p, encoding='utf-8')) for p in files}
    names = {n for n, c in Counter(l['msg_character'] for ls in data.values() for l in ls).items() if c >= 3 and n and '?' not in n}
    report, totals = {}, Counter()
    print(f"{'sec':>5} {'lines':>5} " + ' '.join(f'{c[:8]:>8}' for c in CHECKS))
    for sec, lines in data.items():
        if only and sec not in only:
            continue
        ap = os.path.join(annd, f'ch{0 if sec < 1000 else sec // 1000:03d}_s{sec}.json')
        ann = {x['scenario_id']: x for x in json.load(open(ap, encoding='utf-8'))} if os.path.exists(ap) else {}
        src = lambda l: (ann.get(l['scenario_id']) or {}).get('_src') or {}
        for l in lines:
            if src(l):
                l['_src'] = src(l)
        found = {c: [] for c in CHECKS}
        add = lambda c, l, d='': found[c].append({'id': l['scenario_id'], 'text': l['msg_text'].replace('\n', ' ')[:20],
                                                  'video': src(l).get('video'), 't': src(l).get('t'), 'detail': d})
        byid = {l['scenario_id']: l for l in lines}
        dup, bad, unreach, back, S = graph_checks(lines)
        for i in dup:
            add('c1_ids', byid[i], 'duplicate scenario_id')
        for i, d in bad:
            add('c1_trans', byid[i], d)
        # lines cut off on purpose: the targets of branches a 'drop' override removed (analysis/overrides/lines.json,
        # recorded in _src.override.was), and the lines only they lead to. Reported, not a hard error.
        dropped = set()
        for l in lines:
            was = ((src(l).get('override') or {}).get('was') or {}).get('branch_list')
            if was:
                now = {(b.get('transition_list') or [{}])[0].get('next_scenario_id') for b in l['branch_list']}
                dropped |= {(b.get('transition_list') or [{}])[0].get('next_scenario_id') for b in was} - now
            for rem in (src(l).get('override') or {}).get('removed') or []:
                for b in rem.get('was_branch_list') or []:
                    dropped.add((b.get('transition_list') or [{}])[0].get('next_scenario_id'))
        todo, cut = [i for i in dropped if i in unreach], set()
        while todo:
            i = todo.pop()
            if i in cut or i not in unreach:
                continue
            cut.add(i)
            todo += [(b.get('transition_list') or [{}])[0].get('next_scenario_id') for b in byid[i]['branch_list']]
        for i in unreach:
            add('c2_dropped' if i in cut else 'c2_unreach', byid[i])
        for a, b in sorted(set(back)):
            add('c2_cycle', byid[a], f'back edge to {b}')
        d3 = duplicates(lines, S)
        for k, c in (('a', 'c3a_replay'), ('b', 'c3b_routes'), ('c', 'c3c_same_path')):
            for xi, yi, x, y, how in d3[k]:
                add(c, y, f'same as {xi} {how}'.strip())
        for l in lines:
            if len(l['branch_list']) > 1:
                for c, d in choice_checks(l):
                    add(c, l, d)
            for c, d in text_checks(l, names):
                add(c, l, d)
            if ann and not src(l).get('video'):
                add('c6_novideo', l, src(l).get('kind', 'no _src' if not src(l) else ''))
        m = scenes.get(sec, {})
        present = {src(l).get('scene') for l in lines}
        for n in sorted(set(m) - present):
            found['c6_missing'].append({'id': None, 'text': f"scene {n} {m[n]['name']}", 'video': None, 't': None,
                                        'detail': 'known gap' if (sec, n) in KNOWN_MISSING else ''})
        # 7: section links and ends against the master data
        ms = secs.get(sec, {})
        fin = [l for l in lines if any(t['next_scenario_label'] == 'FINISH' for t in trans(l))]
        for l in lines:
            for t in trans(l):
                if t['next_section_id'] and t['next_section_id'] not in ms.get('next_section_id', []):
                    add('c7_links', l, f"next_section_id {t['next_section_id']} not in master {ms.get('next_section_id')}")
        if ms.get('next_section_id') and not fin:
            found['c7_links'].append({'id': None, 'text': 'no FINISH line', 'video': None, 't': None,
                                      'detail': f"master continues to {ms['next_section_id']}"})
        end_scenes = {n for n, x in m.items() if x.get('is_end')}
        fin_scenes = {src(l).get('scene') for l in fin}
        if ann and end_scenes and not (end_scenes & fin_scenes):
            found['c7_links'].append({'id': None, 'text': 'no FINISH in an is_end scene', 'video': None, 't': None,
                                      'detail': f'is_end scenes {sorted(end_scenes)}, FINISH in scenes {sorted(map(str, fin_scenes))}'})
        counts = {c: len(v) for c, v in found.items()}
        counts['c6_missing_hard'] = sum(1 for v in found['c6_missing'] if not v['detail'])
        report[sec] = {'lines': len(lines), 'finish': len(fin), 'counts': counts, 'found': found}
        totals.update(counts)
        totals['lines'] += len(lines)
        print(f'{sec:>5} {len(lines):>5} ' + ' '.join(f'{counts[c] or ".":>8}' for c in CHECKS))
    print(f"{'total':>5} {totals['lines']:>5} " + ' '.join(f'{totals[c]:>8}' for c in CHECKS))
    print('columns:', ', '.join(CHECKS))
    if verbose:
        for sec, r in report.items():
            for c, v in r['found'].items():
                for x in v:
                    print(f"  {sec} {c} id={x['id']} 「{x['text']}」 {x['video']}@{x['t']} {x['detail']}")
    hard = sum(totals[c] for c in HARD if c != 'c6_missing') + totals['c6_missing_hard']
    print(f'hard errors: {hard}' + ('' if not totals['c6_missing'] - totals['c6_missing_hard'] else
                                    f" (+{totals['c6_missing'] - totals['c6_missing_hard']} known missing scenes)"))
    if jpath:
        json.dump({'totals': totals, 'sections': report}, open(jpath, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    sys.exit(1 if hard else 0)


if __name__ == '__main__':
    main()
