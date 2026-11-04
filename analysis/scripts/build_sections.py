"""Build scenario sections from gameplay video (video is the source of truth).

Inputs (all produced earlier in the pipeline):
  units      archive/ocr_units/<video>.json      one entry per displayed line
  cards      scene_cards.json                    scene title / CLEAR cards per video
  movies     clip matches + subtitles            (clip_subs.py)
  server     original server scenario files      metadata donor (bg, music, character, motion)
  base       Adv base data                       section / scene master

Each video is split into scenes at its title cards; lines before a video's
first card continue the previous video's scene (CHAIN). Every play of a
section becomes a sequence of lines; the longest play is the backbone and the
others are merged onto it: matching lines are shared, lines a play skipped are
just skipped, and a play that departs from the backbone at a choice becomes a
branch (rejoining if it comes back). The resulting graph is written as a
server-style scenario_list (single scene, sequential ids, transitions).

usage: build_sections.py <out_dir> <report.json>
"""
import copy, glob, itertools, json, os, re, sys
from rapidfuzz import fuzz, process

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from assemble import fix_text, good_unit, flat   # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive')
SERVER = os.path.join(ROOT, 'backup', 'scenario_20261028')
CHAIN = ['01_72eR71cgL-o', '02_l329-FAlroM', '03_ec0zpaCmzBI', '04__mvM4cpWQ48', '05_XBX05ziMNiU', '06_aoO02XVDRhw']
VIDEOS = CHAIN + ['07_E4zK5O4jaoc', '08_WvmNEhkuZVs']
PROLOGUE = (1, 1)                     # ch0 section 1: everything in video 01 before its first card
SAME = 85                             # two OCR'd lines are "the same line" at this fuzz ratio
META = ('bg_picture', 'bg_music', 'se', 'character', 'character_image', 'motion', 'talk_chara', 'position')
CHOICE_NOISE = {'分岐発生', '既読', 'MENU', 'NEXT', 'SKIP', 'AUTO', 'LOG'}
PLACE = re.compile(r'.+・(朝|昼|夕刻|夕方|夜|深夜|早朝)$')


def key(t):
    return flat(t).replace('―', '').replace('…', '')


def plays():
    """{(sec, scene): [ (video, [items]) ]} where items are units or movie markers, in time order."""
    cards = json.load(open(os.path.join(ROOT, 'scene_cards.json'), encoding='utf-8'))
    movies = json.load(open(os.path.join(ROOT, 'movie_subs.json'), encoding='utf-8'))
    out, carry = {}, None
    for v in VIDEOS:
        units = json.load(open(os.path.join(ROOT, 'ocr_units', v + '.json'), encoding='utf-8'))
        items = [dict(u, video=v) for u in units if good_unit(u)]
        items += [{'movie': m, 'start': m['start'], 'video': v} for m in movies if m['video'] == v]
        items.sort(key=lambda u: u['start'])
        ev = [e for e in cards.get(v, []) if e.get('sec') is not None or e['clear']]
        label = carry if v in CHAIN else None
        if v == CHAIN[0]:
            label = PROLOGUE
        bounds = [(e['start'], e['end'], None if e['clear'] else (e['sec'], e['scene'])) for e in ev]
        bi = 0
        for it in items:
            while bi < len(bounds) and bounds[bi][0] <= it['start']:
                label = bounds[bi][2]
                bi += 1
            if label is None or any(s <= it['start'] <= e + 0.3 for s, e, _ in bounds):
                continue
            seq = out.setdefault(label, [])
            pid = 'chain' if v in CHAIN else v        # chained videos are one continuous playthrough
            if not seq or seq[-1][0] != pid:
                seq.append((pid, []))
            seq[-1][1].append(dict(it, scene=label[1]))
        carry = label if v in CHAIN else None
    return out


class Graph:
    """Line graph for one section: nodes hold an item; edges are next-line transitions."""

    def __init__(self):
        self.nodes, self.succ = [], []

    def add(self, item, prev):
        self.nodes.append(item); self.succ.append([])
        n = len(self.nodes) - 1
        if prev is not None and n not in self.succ[prev]:
            self.succ[prev].append(n)
        return n

    def link(self, a, b):
        if a is not None and b not in self.succ[a]:
            self.succ[a].append(b)

    def ahead(self, start, limit=60):
        """Nodes reachable from start (excluding start), nearest first."""
        seen, order, frontier = {start}, [], [start]
        while frontier and len(order) < limit:
            nxt = []
            for f in frontier:
                for s in self.succ[f]:
                    if s not in seen:
                        seen.add(s); order.append(s); nxt.append(s)
            frontier = nxt
        return order


def same(a, b):
    if a.get('scene') != b.get('scene'):            # different scenes never share lines, even if worded alike
        return False
    if 'movie' in a or 'movie' in b:
        return 'movie' in a and 'movie' in b and a['movie']['clip'] == b['movie']['clip']
    ka, kb = key(a['text']), key(b['text'])
    # long lines tolerate OCR variance between recordings; short ones must agree closely
    return fuzz.ratio(ka, kb) >= (78 if min(len(ka), len(kb)) >= 10 else 92)


def distinctive(it):
    """Lines safe to rejoin on from a distance (not location cards / short interjections)."""
    return 'movie' in it or (len(key(it['text'])) >= 12 and not PLACE.match(it['text'].replace('\n', '').lstrip('―')))


def merge(section_plays):
    """section_plays: [[items], ...] (each one play through the section, scenes concatenated)."""
    section_plays = sorted(section_plays, key=len, reverse=True)
    g, prev = Graph(), None
    for it in section_plays[0]:
        prev = g.add(dict(it, extras_copies=[it.get('extras', [])],
                          extras_by_video={it['video']: it.get('extras', [])}), prev)
    g.root = 0
    for play in section_plays[1:]:
        cur, pending = None, []          # pending: new nodes added since leaving the graph
        for it in play:
            # first line may join anywhere (a replay can fast-forward past the start)
            cands = range(len(g.nodes)) if cur is None and not pending else g.ahead(cur) if cur is not None else []
            near = set(g.succ[cur]) if cur is not None else set()
            hit = next((n for n in cands if same(g.nodes[n], it) and (n in near or distinctive(it))), None)
            if hit is not None:
                if pending:
                    g.link(pending[-1], hit)         # rejoin after a divergence
                g.nodes[hit].setdefault('extras_copies', []).append(it.get('extras', []))   # buttons per recording
                g.nodes[hit].setdefault('extras_by_video', {})[it['video']] = it.get('extras', [])
                cur, pending = hit, []
                continue
            # a line the graph doesn't have: branch off the current line
            parent = pending[-1] if pending else (cur if cur is not None else 0)
            pending.append(g.add(dict(it, extras_copies=[it.get('extras', [])],
                                      extras_by_video={it['video']: it.get('extras', [])}), parent))
        # a play that ends off the backbone leaves its tail as a leaf (FINISH)
    return g


def server_index():
    lines = []
    for p in glob.glob(os.path.join(SERVER, 'ch00[01]_s*.json')):
        sid = int(re.findall(r'_s(\d+)', p)[0])
        for i, x in enumerate(json.load(open(p, encoding='utf-8'))):
            lines.append(dict(x, _sec=sid, _idx=i))
    return lines, [key(x['msg_text']) for x in lines]


def is_dash_only(s):
    return bool(s) and not re.sub(r'[―ー。、！？…\s　]', '', s)


def invisible(x):
    """Server lines the OCR can never see: dash-only bubbles, battle triggers, empty lines."""
    return is_dash_only(x['msg_text']) or x['scenario_type'] != 1 or x['battle_stage_id'] or not x['msg_text'].strip()


def restore_invisible_lines(g, srv):
    """Put back server lines the video can't show. For a video line A matched
    to server line (s, i), look a few lines ahead for the next video line B
    matched to (s, j>i); if every server line between i and j that the video
    did not show is invisible, insert those lines right before B."""
    lines, keys = srv
    donors = {}
    for n, it in enumerate(g.nodes):
        if 'movie' in it:
            continue
        k = key(it['text'])
        hit = process.extractOne(k, keys, scorer=fuzz.ratio, score_cutoff=80) if len(k) >= 2 else None
        if hit:
            donors[n] = lines[hit[2]]
    by_pos = {(x['_sec'], x['_idx']): x for x in lines}
    added = 0
    for a in list(donors):
        da = donors[a]
        prev, b, steps = a, None, 0
        while len(g.succ[prev]) == 1 and steps < 6:
            nxt = g.succ[prev][0]
            if nxt in donors:
                b = nxt
                break
            prev, steps = nxt, steps + 1
        if b is None:
            continue
        db = donors[b]
        if da['_sec'] != db['_sec'] or not 1 < db['_idx'] - da['_idx'] <= 8:
            continue
        mid = [by_pos[(da['_sec'], i)] for i in range(da['_idx'] + 1, db['_idx'])]
        hidden = [m for m in mid if invisible(m)]
        if not hidden or len(hidden) < len(mid) - steps:     # visible server lines missing from video: leave it
            continue
        g.succ[prev] = [s for s in g.succ[prev] if s != b]
        p = prev
        for m in hidden:
            p = g.add({'text': m['msg_text'], 'name': m['msg_character'], 'start': g.nodes[prev].get('start', 0),
                       'video': g.nodes[prev].get('video'), 'scene': g.nodes[prev].get('scene'), 'server_line': m}, p)
            added += 1
        g.link(p, b)
    return added


def to_scenario(sec, g, srv, report):
    lines, keys = srv
    # order: depth-first, backbone (first successor) first
    order, seen, stack = [], set(), [0]
    while stack:
        n = stack.pop()
        if n in seen:
            continue
        seen.add(n); order.append(n)
        stack.extend(reversed(g.succ[n]))
    newid = {n: i + 1 for i, n in enumerate(order)}
    res, last_meta = [], None
    for n in order:
        it = g.nodes[n]
        x = {'uniq_id': sec * 10 ** 8 + 10 ** 4 + newid[n], 'scenario_id': newid[n], 'scenario_type': 1,
             'battle_stage_id': 0, 'is_root': 0, 'position': '', 'bg_picture': '', 'bg_music': '', 'se': '',
             'character': '', 'character_image': '', 'motion': '', 'voice': '', 'video': '', 'talk_chara': '0',
             'msg_text': '', 'msg_character': '', 'command': ['', '', ''], 'branch_list': []}
        if 'server_line' in it:
            s = it['server_line']
            x.update({f: copy.deepcopy(s[f]) for f in x if f in s and f not in ('uniq_id', 'scenario_id', 'branch_list')})
            x['_src'] = {'kind': 'server_invisible', 'server_text': s['msg_text'],
                         'server_pos': [s['_sec'], s['_idx']], 'scene': it.get('scene')}
            if x['scenario_type'] == 1:
                last_meta = {f: s[f] for f in META}
        elif 'movie' in it:
            m = it['movie']
            x.update(video=m['clip'], bg_picture='adv_bg001_black')
            x['_src'] = {'video': it['video'], 't': m['start'], 'kind': 'movie', 'match_score': m['score'],
                         'scene': it.get('scene')}
            report['movies'].append({'sec': sec, 'clip': m['clip'], 'video': it['video'], 't': m['start']})
        else:
            text = fix_text(it['text'])
            if PLACE.match(text.replace('\n', '')) and not text.startswith('――'):
                text = '――' + text                          # location cards: "――盗品蔵・昼"
            k = key(text)
            # same-section server lines are trusted for metadata; anywhere else only for text
            own = [i for i, l in enumerate(lines) if l['_sec'] == sec]
            hit = process.extractOne(k, [keys[i] for i in own], scorer=fuzz.ratio, score_cutoff=70) if len(k) >= 2 else None
            if hit:
                hit = (hit[0], hit[1], own[hit[2]])
            else:
                hit = process.extractOne(k, keys, scorer=fuzz.ratio, score_cutoff=85) if len(k) >= 2 else None
            donor = lines[hit[2]] if hit else None
            if donor:
                text = fix_text(it['text'], donor['msg_text'])
                lead = re.match(r'^―+', donor['msg_text'])
                if lead and not text.startswith('―') and key(text) == key(donor['msg_text']):
                    text = lead.group() + text
                if PLACE.match(text.replace('\n', '')) and not text.startswith('――'):
                    text = '――' + text
                if donor['_sec'] == sec:
                    last_meta = {f: donor[f] for f in META}
            if last_meta:
                x.update(last_meta)
            name = re.sub(r'[、。,.・]+$', '', it.get('name', ''))
            x.update(msg_text=text, msg_character='???' if name in ('？？？', '???') else name)
            x['_src'] = {'video': it['video'], 't': it['start'], 'ocr': it['text'], 'scene': it.get('scene'),
                         'server_match': round(hit[1], 1) if hit else None,
                         'server_text': donor['msg_text'] if donor else None}
            copies = it.get('extras_copies') or [it.get('extras', [])]
            if any('分岐発生' in c for c in copies) or len(g.succ[n]) > 1:
                x['_src']['choices'] = buttons(copies, max(2, len(g.succ[n])))
        res.append(x)
    # transitions
    branch_no = [0]
    for n in order:
        x = res[newid[n] - 1]
        succ = g.succ[n]
        nid = newid[n]
        if not succ:
            x['branch_list'] = [branch(0, nid, nid, 'FINISH')]
        elif len(succ) == 1:
            x['branch_list'] = [branch(0, nid, newid[succ[0]], '')]
        else:
            choices = join_options(x.get('_src', {}).get('choices', []), len(succ))
            x['_src']['choices'] = choices
            x['branch_list'] = []
            for s in succ:
                branch_no[0] += 1
                x['branch_list'].append(branch(sec * 100 + branch_no[0], nid, newid[s], ''))
            # which option leads where: the option's words recur in the lines of its branch
            if len(choices) == len(succ):
                # the line right after the choice decides; the next few only break ties
                first = [branch_text(g, s, 1) for s in succ]
                more = [branch_text(g, s, 4) for s in succ]
                score = lambda p: (sum(overlap(choices[i], first[j]) for j, i in enumerate(p)),
                                   sum(overlap(choices[i], more[j]) for j, i in enumerate(p)))
                best = max(itertools.permutations(range(len(succ))), key=score)
                if score(best) > (0, 0):
                    for j, i in enumerate(best):
                        x['branch_list'][j]['msg_quote'] = choices[i]
            report['branches'].append({'sec': sec, 'line': x['msg_text'], 'choices': choices,
                                       'to': [res[newid[s] - 1]['msg_text'][:30] for s in succ]})
    return res


def branch_text(g, s, depth=4):
    out, n = [], s
    for _ in range(depth):
        out.append(g.nodes[n].get('text', ''))
        if len(g.succ[n]) != 1:
            break
        n = g.succ[n][0]
    return key(''.join(out))


def overlap(option, text):
    """Shared kanji plus shared 2-char sequences between a choice label and branch text."""
    o = key(option)
    kanji = sum(1 for c in set(o) if '一' <= c <= '龯' and c in text)
    grams = sum(1 for i in range(len(o) - 1) if o[i:i + 2] in text)
    return kanji + grams


def buttons(copies, n):
    """Choice button labels for a line, from the recording that shows exactly n
    short buttons (others may show the post-choice thought instead)."""
    cands = []
    for c in copies:
        b = [e for e in c if e not in CHOICE_NOISE and len(e) <= 14 and not re.search(r'[！？!?]$', e)]
        clutter = sum(1 for e in c if e not in CHOICE_NOISE) - len(b)      # thought text shown next to buttons
        cands.append((clutter, b))
    exact = sorted((cl, b) for cl, b in cands if len(b) == n)
    if exact:
        return exact[0][1]
    cands = [b for _, b in cands]
    best = max(cands, key=len, default=[])
    return join_options(best, n) if len(best) > n else best


def join_options(opts, n):
    """Choice buttons can wrap onto two OCR lines ("ここは誰かに" + "助けを求めてみるか？");
    merge neighbours until there is one option per branch."""
    opts = list(opts)
    while len(opts) > n >= 1:
        i = min(range(len(opts) - 1), key=lambda i: len(opts[i]) + len(opts[i + 1]))
        opts[i:i + 2] = [opts[i] + opts[i + 1]]
    return opts


def branch(branch_id, uid, nxt, label):
    return {'uniq_id': 0, 'branch_id': branch_id, 'gain_points': [0, 0, 0, 0], 'quote_voice': '', 'type': 0,
            'msg_quote': '', 'msg_quote_subject': '',
            'transition_list': [{'uniq_id': uid, 'transition_id': 1, 'next_scenario_id': nxt, 'next_section_id': 0,
                                 'next_scene_id': 0, 'next_scenario_label': label}]}


def main():
    out_dir, rep_path = sys.argv[1], sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)
    by_scene = plays()
    # a play of a section = consecutive scenes of that section within one video
    sec_plays = {}
    for (sec, scene), ps in by_scene.items():
        for v, items in ps:
            sec_plays.setdefault(sec, {}).setdefault(v, []).append((items[0]['start'], scene, items))
    srv = server_index()
    movies = json.load(open(os.path.join(ROOT, 'movie_subs.json'), encoding='utf-8'))
    # character-pair counts over every server line (all chapters) + all OCR text, to
    # arbitrate one-character OCR/server disagreements ("手問" vs "手間")
    import assemble
    counts = {}
    corpus = [x['msg_text'] for p in glob.glob(os.path.join(SERVER, 'ch*_s*.json')) for x in json.load(open(p, encoding='utf-8'))]
    corpus += [u['text'] for p in glob.glob(os.path.join(ROOT, 'ocr_units', '*.json')) for u in json.load(open(p, encoding='utf-8'))]
    for t in corpus:
        t = flat(t)
        for i in range(len(t) - 1):
            counts[t[i:i + 2]] = counts.get(t[i:i + 2], 0) + 1
    assemble.BIGRAMS = counts
    report = {'sections': {}, 'branches': [], 'movies': []}
    for sec in sorted(sec_plays):
        per_video = []
        for v, scs in sec_plays[sec].items():
            scs.sort(key=lambda s: s[0])
            per_video.append([it for _, _, items in scs for it in items])
        g = merge(per_video)
        dash = restore_invisible_lines(g, srv)
        res = to_scenario(sec, g, srv, report)
        ch = 0 if sec < 1000 else sec // 1000
        path = os.path.join(out_dir, f'ch{ch:03d}_s{sec}.json')
        json.dump(res, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
        vids = [{'name': m['clip'], 'command_list': [dict(c, serif=fix_text(c['serif'])) for c in m['command_list']]}
                for x in res if x['video'] for m in movies if m['clip'] == x['video']]
        if vids:
            json.dump(vids, open(path.replace('.json', '.videos.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
        report['sections'][sec] = {'lines': len(res), 'plays': {v: len(x) for v, x in zip(sec_plays[sec], per_video)},
                                   'scenes_seen': sorted(sc for (s, sc) in by_scene if s == sec),
                                   'from_server_text': sum(1 for x in res if (x.get('_src') or {}).get('server_match')),
                                   'invisible_lines_restored': dash,
                                   'movies': sum(1 for x in res if x['video'])}
        print(sec, report['sections'][sec], flush=True)
    json.dump(report, open(rep_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
