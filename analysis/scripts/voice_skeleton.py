"""Voice packs as a skeleton (D7 gaps, completion plan 4.10): are voiced scenes fully voiced?

Clip names give each scene's voice sequence: advs_<speaker>_<CCC><route>_<EESS><n>, group =
route + EESS, n = place in the scene's sequence (both options of every choice included). This
script measures, on the annotated lines (AUDIO_ANN, default archive/rebuild/annotated):

  numbering   per pack and group: is n contiguous (1..max, no gap), and are the placed clips in
              line order (inversions)?
  coverage    per group: the lines between its first and last placed clip; per speaker of the
              group, how many of that speaker's lines there carry an advs_ clip (full voicing), and
              what the unvoiced ones carry instead (a voice cue vo_adv_, nothing)
  grunt       the second hypothesis: is an unvoiced line by a voiced speaker always given a grunt
              clip (the 136 unplaced clips), i.e. do unplaced clips cover the unvoiced lines?
  gaps        for each unplaced clip: the lines its placed neighbours in the sequence bound, by
              the clip's speaker, without a story voice: the candidate lines the skeleton names

Output: archive/detect/voice_skeleton.json (candidates keyed by line key (video, t) from _src)
usage:  voice_skeleton.py [measure]
"""
import collections, glob, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio_cache import ARCHIVE, ROOT  # noqa: E402
import voice_packs  # noqa: E402

ANN = os.environ.get('AUDIO_ANN') or os.path.join(ARCHIVE, 'rebuild', 'annotated')
NAME = re.compile(r'advs_(.+?)_(\d{2,3})([a-z]+)_(\d+)(?:_(\d+))?$')


def parse(c):
    """speaker, sequence group and place n of a clip name. Tails are EESS + n (n two digits, or one,
    never padded beyond that); a few are irregular: EE + n (1012 ott_0202-0224), EESS + n with n
    written short (1048 ram_04081-04089), a _1/_2 suffix (two takes of one place, 1048 040810_1/_2)."""
    m = NAME.match(c)
    if not m:
        return None
    tail, sub = m.group(4), int(m.group(5) or 0)
    if len(tail) == 6:
        g, n, reg = tail[:4], int(tail[4:]), True
    elif len(tail) == 5:
        g, n, reg = tail[:4], int(tail[4:]), False
    else:
        g, n, reg = tail[:2], int(tail[2:]), False
    return {'speaker': m.group(1), 'group': m.group(3) + g, 'n': n + sub / 10, 'regular': reg}


def line_key(x):
    s = x.get('_src') or {}
    if s.get('t') is not None:
        return [s['video'], s['t']]
    c = (s.get('copies') or [None])[0]
    return [c['video'], c['t']] if c else None


def story_clips(x):
    """advs_ clips of a line's published voice, and the pre-overlay voice (_src.voice_pre)."""
    return [v.strip() for v in re.split(r'[\n,]', x['voice']) if v.strip().startswith('advs_')]


def script_order(lines):
    """rank of each line index in script order: the transition graph walked so that each option's
    lines come before the line where the options rejoin, option 0 first (the order the voice
    sequence runs in). Branch lines sit at the end of the file, so file order is not script order."""
    idx = {x['scenario_id']: i for i, x in enumerate(lines)}
    succ = [[idx[t['next_scenario_id']] for b in x['branch_list'] for t in b['transition_list']
             if t['next_scenario_id'] in idx and idx[t['next_scenario_id']] != i] for i, x in enumerate(lines)]
    indeg = [0] * len(lines)
    for ss in succ:
        for j in set(ss):
            indeg[j] += 1
    rank, seen, stack = {}, set(), []
    while len(rank) < len(lines):
        if not stack:                                    # start, or a cycle (a retry loop): lowest unvisited index
            stack.append(min(i for i in range(len(lines)) if i not in seen))
            seen.add(stack[-1])
        i = stack.pop()
        rank[i] = len(rank)
        for j in reversed(list(dict.fromkeys(succ[i]))):
            indeg[j] -= 1
            if indeg[j] <= 0 and j not in seen:
                seen.add(j)
                stack.append(j)
    return rank


def all_asr():
    """Every chapter's transcripts (asr_ch01.json, asr_ch02.json, ...), one dict keyed by clip (2026-11-20: was ch01 only)."""
    out = {}
    for p in sorted(glob.glob(os.path.join(ARCHIVE, 'voice', 'asr_ch0*.json'))):
        out.update(json.load(open(p, encoding='utf-8')))
    return out


def all_reports():
    """Every chapter's apply_voices.py report (voice_report.json is chapter 1's, voice_report_chN.json the later ones),
    the lists joined (2026-11-20: was chapter 1's only)."""
    out = {}
    for p in [os.path.join(ARCHIVE, 'voice_report.json')] + sorted(glob.glob(os.path.join(ARCHIVE, 'voice_report_ch*.json'))):
        if os.path.exists(p):
            for k, v in json.load(open(p, encoding='utf-8')).items():
                if isinstance(v, list):
                    out.setdefault(k, []).extend(v)
                else:
                    out.setdefault(k, v)
    return out


def load():
    secs = {}
    for p in sorted(glob.glob(os.path.join(ANN, 'ch00*_s*[0-9].json'))):
        secs[int(re.findall(r'_s(\d+)\.json$', p)[0])] = json.load(open(p, encoding='utf-8'))
    asr = all_asr()
    rep = all_reports()
    return secs, asr, rep




def pack_sec(pack):
    return 1000 * int(pack[len('advs_chapter'):len('advs_chapter') + 2]) + int(pack[-3:])


def index(secs, asr, rep):
    """groups {(sec, group): clips by n}, where {clip: (sec, i)}, replies, speaker token -> names"""
    groups = collections.defaultdict(list)
    for pack, clips in voice_packs.by_pack(asr).items():          # a clip can be in several sections' packs
        for c in clips:
            p = parse(c)
            if p:
                groups[(pack_sec(pack), p['group'])].append(c)
    for g in groups.values():
        g.sort(key=lambda c: parse(c)['n'])
    where, replies = {}, {}
    names = collections.defaultdict(collections.Counter)
    for sec, lines in secs.items():
        for i, x in enumerate(lines):
            for c in story_clips(x):
                where[c] = (sec, i)
                if x['msg_character'] and parse(c):
                    names[parse(c)['speaker']][x['msg_character']] += 1
            for b in x['branch_list']:
                if b.get('quote_voice'):
                    replies[b['quote_voice']] = (sec, i)
    for r in rep['replies']:
        replies.setdefault(r['clip'], (r['sec'], r['line']))
    tok_names = {t: {n for n, k in cn.items() if k >= 2 or len(cn) == 1} or set(cn) for t, cn in names.items()}
    return groups, where, replies, tok_names, names


def measure():
    secs, asr, rep = load()
    groups, where, replies, tok_names, names = index(secs, asr, rep)
    ranks = {sec: script_order(lines) for sec, lines in secs.items()}
    # each section's own placements: a shared clip is placed (or not) in each section that holds it, while `where`
    # keeps only its last line
    inside = {sec: {c: (sec, i) for i, x in enumerate(lines) for c in story_clips(x)} for sec, lines in secs.items()}
    said = {(sec, b['quote_voice']) for sec, lines in secs.items() for x in lines for b in x['branch_list']
            if b.get('quote_voice')} | {(r['sec'], r['clip']) for r in rep['replies']}
    out = {'speakers': {t: dict(cn.most_common(6)) for t, cn in sorted(names.items())}}

    # ---- numbering: contiguous n per group (regular names), placed clips in script order
    num = collections.Counter()
    gaps_in_pack, inversions = [], []
    for (sec, g), cl in sorted(groups.items()):
        ps = [parse(c) for c in cl]
        num['groups'] += 1
        num['clips'] += len(cl)
        num['irregular_names'] += sum(not p['regular'] for p in ps)
        nn = sorted({int(p['n']) for p in ps if p['regular']})
        if nn:
            miss = sorted(set(range(1, nn[-1] + 1)) - set(nn))
            num['regular_groups'] += 1
            num['groups_contiguous'] += not miss
            if miss:
                num['missing_numbers'] += len(miss)
                gaps_in_pack.append({'sec': sec, 'group': g, 'missing': miss, 'max': nn[-1],
                                     'irregular_in_group': [c for c, p in zip(cl, ps) if not p['regular']]})
        if sec not in secs:
            continue
        here = inside.get(sec, {})
        pl = [(parse(c)['n'], ranks[sec][here[c][1]], c) for c in cl if c in here]
        for (n1, r1, c1), (n2, r2, c2) in zip(pl, pl[1:]):
            num['placed_pairs'] += 1
            if r2 < r1:
                num['placed_pairs_inverted'] += 1
                inversions.append({'sec': sec, 'clips': [c1, c2], 'ranks': [r1, r2]})
            elif r2 == r1:
                num['placed_pairs_same_line'] += 1
    out['numbering'] = {'counts': dict(num), 'gaps_in_pack': gaps_in_pack, 'inversions': inversions}

    # ---- full voicing: lines by a group's speakers between its first and last placed clip
    cov = collections.Counter()
    per_sec = collections.defaultdict(collections.Counter)
    per_spk = collections.defaultdict(collections.Counter)
    per_group = []
    tight = collections.Counter()           # consecutive n, both placed: lines strictly between
    unvoiced_rows = []
    for (sec, g), cl in sorted(groups.items()):
        if sec not in secs:
            continue
        lines, rk = secs[sec], ranks[sec]
        inv = {r: i for i, r in rk.items()}
        here = inside[sec]
        pl = sorted(rk[here[c][1]] for c in cl if c in here)
        if len(pl) < 2:
            continue
        spk = {parse(c)['speaker'] for c in cl}
        seq = [(parse(c)['n'], rk[here[c][1]] if c in here else None, c) for c in cl]

        def gap_kind(cl, r):
            """'between consecutive': the placed clips around rank r have consecutive places in the
            sequence, so the numbering leaves no clip for it; 'numbering gap': unplaced clips lie
            between them; 'edge': outside the placed clips"""
            before = [k for k, (n, rr, c) in enumerate(seq) if rr is not None and rr < r]
            after = [k for k, (n, rr, c) in enumerate(seq) if rr is not None and rr > r]
            if not before or not after:
                return 'edge'
            a, b = before[-1], after[0]
            if b <= a:
                return 'order conflict'
            return 'between consecutive' if all(seq[k][1] is not None for k in range(a + 1, b)) else 'numbering gap'
        L = V = 0
        for r in range(pl[0], pl[-1] + 1):
            x = lines[inv[r]]
            who = x['msg_character']
            tok = next((t for t in spk if who in tok_names.get(t, ())), None)
            v = bool(story_clips(x))
            if tok is None:
                k = 'narration' if not who else 'other_speaker'
                cov[k] += 1
                cov[k + '_voiced'] += v
                continue
            cue = x['voice'].strip().startswith('vo_adv_')
            L += 1
            V += v
            per_sec[sec]['lines'] += 1
            per_sec[sec]['voiced'] += v
            per_spk[tok]['lines'] += 1
            per_spk[tok]['voiced'] += v
            per_spk[tok]['cue_instead'] += cue and not v
            if not v:
                unvoiced_rows.append({'sec': sec, 'group': g, 'sid': x['scenario_id'], 'key': line_key(x), 'speaker': who,
                                      'tok': tok, 'text': x['msg_text'][:40], 'cue': x['voice'] if cue else '',
                                      'rank': r, 'gap': gap_kind(cl, r)})
        cov['group_speaker_lines'] += L
        cov['group_speaker_voiced'] += V
        per_group.append({'sec': sec, 'group': g, 'clips': len(cl), 'placed': len(pl), 'speaker_lines': L, 'voiced': V,
                          'capacity_short': len(cl) < L})
        cov['groups'] += 1
        cov['groups_fewer_clips_than_lines'] += len(cl) < L
        # consecutive numbers both placed in this section: what lies strictly between their lines?
        placed = [(parse(c)['n'], rk[here[c][1]]) for c in cl if c in here]
        for (n1, r1), (n2, r2) in zip(placed, placed[1:]):
            if int(n2) - int(n1) != 1 or r2 <= r1:
                continue
            tight['pairs'] += 1
            mid = [lines[inv[r]] for r in range(r1 + 1, r2)]
            sp = [x for x in mid if any(x['msg_character'] in tok_names.get(t, ()) for t in spk) and not story_clips(x)]
            tight['lines_between'] += len(mid)
            tight['group_speaker_lines_between'] += len(sp)
            tight['pairs_with_unvoiced_group_speaker_line'] += bool(sp)
    out['full_voicing'] = {'counts': dict(cov), 'consecutive_pairs': dict(tight), 'per_group': per_group,
                           'per_section': {s: dict(c) for s, c in sorted(per_sec.items())},
                           'per_speaker': {t: dict(c) for t, c in sorted(per_spk.items(), key=lambda kv: -kv[1]['lines'])},
                           'unvoiced': unvoiced_rows}

    # ---- unplaced clips: the lines the numbering gap names
    cands = []
    for (sec, g), cl in sorted(groups.items()):
        here = inside.get(sec, {})
        for j, c in enumerate(cl):
            if c in here or (sec, c) in said or (sec not in secs and (c in where or c in replies)):
                continue
            p = parse(c)
            row = {'clip': c, 'sec': sec, 'group': g, 'n': p['n'], 'speaker': p['speaker'], 'asr': asr[c]['text'],
                   'dur': asr[c]['dur']}
            if sec not in secs:
                row['why'] = 'section not in the build'
                cands.append(row)
                continue
            lines, rk = secs[sec], ranks[sec]
            inv = {r: i for i, r in rk.items()}
            prev = next((d for d in reversed(cl[:j]) if d in here), None)
            nxt = next((d for d in cl[j + 1:] if d in here), None)
            lo = rk[here[prev][1]] if prev else -1
            hi = rk[here[nxt][1]] if nxt else len(lines)
            row.update({'prev': prev, 'next': nxt})
            if lo >= hi:
                row['why'] = 'neighbours out of order'
                lo, hi = -1, len(lines)
            a = cl.index(prev) + 1 if prev else 0
            b = cl.index(nxt) if nxt else len(cl)
            row['unplaced_between'] = [d for d in cl[a:b] if d not in here and (sec, d) not in said]
            nm = tok_names.get(p['speaker'], set())
            cand = []
            for r in range(lo + 1, hi):
                x = lines[inv[r]]
                if story_clips(x) or (x.get('_src') or {}).get('kind') == 'server_invisible':
                    continue
                who = x['msg_character']
                cand.append({'sid': x['scenario_id'], 'key': line_key(x), 'rank': r, 'speaker': who,
                             'same_speaker': who in nm, 'text': x['msg_text'][:50], 'voice': x['voice'].strip()})
            row['bounds'] = [lines[inv[lo]]['scenario_id'] if lo >= 0 else None,
                             lines[inv[hi]]['scenario_id'] if hi < len(lines) else None]
            row['candidates'] = cand
            row['same_speaker_candidates'] = sum(x['same_speaker'] for x in cand)
            cands.append(row)
    hist = collections.Counter()
    for r in cands:
        k = r.get('why') if r.get('why') == 'section not in the build' else (
            '0' if not r['same_speaker_candidates'] else '1' if r['same_speaker_candidates'] == 1 else
            '2-3' if r['same_speaker_candidates'] <= 3 else '4+')
        hist[k] += 1
    out['unplaced'] = cands
    out['unplaced_histogram'] = dict(hist)
    p = os.path.join(ARCHIVE, 'detect', 'voice_skeleton.json')
    json.dump(out, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('numbering', dict(num))
    print('full voicing', dict(cov))
    print('consecutive placed pairs', dict(tight))
    for t, c in list(out['full_voicing']['per_speaker'].items())[:24]:
        print(f"  {t:12s} lines {c['lines']:4d} voiced {c['voiced']:4d} ({c['voiced'] / c['lines']:.0%}) cue instead {c['cue_instead']}")
    print('unplaced', len(cands), 'same-speaker candidate lines per clip', dict(hist))
    print('->', p)


if __name__ == '__main__':
    measure()
