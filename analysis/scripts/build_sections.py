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

usage: build_sections.py <out_dir> <report.json> [--chapter N [--source sb|st]]

--chapter N (2026-11-19, N >= 2): build chapter N's sections from its source's recordings
(rec_source.py: archive/playlist_sb_chN.txt, or playlist_st_chN.txt where straightbet has none), with their scene cards (scene_cards_sb_chN.json) and clip subtitles
(movie_subs_sb_chN.json), and chapter N's server files as the metadata donor. Without it: chapters 0-1 (the original
くりあ recordings chained, plus playlist_sb.txt). Only the chapter's own sections are written.
"""
import copy, glob, itertools, json, os, re, sys
from rapidfuzz import fuzz, process

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rec_source  # noqa: E402
from assemble import fix_text, good_unit, flat   # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive')
SERVER = os.path.join(ROOT, 'backup', 'scenario_20261028')
CHAIN = ['01_72eR71cgL-o', '02_l329-FAlroM', '03_ec0zpaCmzBI', '04__mvM4cpWQ48', '05_XBX05ziMNiU', '06_aoO02XVDRhw']
ORIGINAL = CHAIN + ['07_E4zK5O4jaoc', '08_WvmNEhkuZVs']
# straightbet8095 全選択肢 recordings (sb_<youtube id>, normalize_recording.py): every
# branch and reply, but OCR a little worse, so they only add what the originals lack
# (2026-11-19) the recordings of archive/playlist_sb.txt only (chapter 0-1): other chapters' recordings (playlist_sb_ch2.txt)
# share the folder and must not reach these sections or the bigram corpus
SECOND = sorted('sb_' + l.split('|')[0] for l in open(os.path.join(ROOT, 'playlist_sb.txt'), encoding='utf-8') if l.strip()
                and os.path.exists(os.path.join(ROOT, 'ocr_units', 'sb_' + l.split('|')[0] + '.json')))
VIDEOS = ORIGINAL + SECOND
CARDS = ('scene_cards.json', 'scene_cards_sb.json')          # scene title cards per video (scene_cards.py)
MOVIE_SUBS = ('movie_subs.json', 'movie_subs_sb.json')       # clip matches with subtitles (clip_subs.py)
SERVER_GLOB = 'ch00[01]_s*.json'                             # the chapter's server files (metadata donor)


def set_chapter(n, src=None):
    """Point the build at chapter n >= 2: its source's recordings only (rec_source.py; no chained originals, no prologue)."""
    global CHAIN, ORIGINAL, SECOND, VIDEOS, CARDS, MOVIE_SUBS, SERVER_GLOB
    CHAIN, ORIGINAL = [], []
    src = src or rec_source.chapter_source(n)
    SECOND = sorted(f'{src}_' + l.split('|')[0] for l in open(rec_source.playlist(n, src), encoding='utf-8')
                    if l.strip() and os.path.exists(os.path.join(ROOT, 'ocr_units', f'{src}_' + l.split('|')[0] + '.json')))
    VIDEOS = SECOND
    CARDS = (f'scene_cards_{src}_ch{n}.json',)
    MOVIE_SUBS = (f'movie_subs_{src}_ch{n}.json',)
    SERVER_GLOB = f'ch{n:03d}_s*.json'
PROLOGUE = (1, 1)                     # ch0 section 1: everything in video 01 before its first card
SAME = 85                             # two OCR'd lines are "the same line" at this fuzz ratio
META = ('bg_picture', 'bg_music', 'se', 'character', 'character_image', 'motion', 'talk_chara', 'position')
CHOICE_NOISE = {'分岐発生', '既読', 'MENU', 'NEXT', 'SKIP', 'AUTO', 'LOG'}
REPLY_SAME = 90                       # fuzz ratio: two showings with this similar a reply bubble show the same reply
LABEL_SAME = 80                       # fuzz ratio: two OCR readings of one option button
MAX_EXTRA = 3                         # lines: the most a false fork's extra branch may have
EXTRA_LEN = 24                        # characters: ... and each of those lines is short
RELOAD_BACK = 80                      # lines: how far back a reloaded line may be found in its play
REPLAY_BACK = 30                      # s: how far before a replayed route's card its choice line may be
PLACE = re.compile(r'.+・(朝|昼|夕刻|夕方|夜|深夜|早朝)$')


def key(t):
    # (D9, 2026-11-18) also without what one reading has and another drops: the dots the OCR adds to a closing ……
    # ("ら、む…….ッ"), a thought line's brackets, a final 。. On a short line each cost the 92 a match needs, so two
    # recordings' readings of a line the build had not seen before became two parallel copies and an unlabelled fork.
    return re.sub(r'[.()（）]|。$', '', flat(t).replace('―', '').replace('…', '').replace('~', '〜'))


def plays():
    """{(sec, scene): [ (video, [items]) ]} where items are units or movie markers, in time order."""
    cards = {}
    for f in CARDS:
        if os.path.exists(os.path.join(ROOT, f)):
            cards.update(json.load(open(os.path.join(ROOT, f), encoding='utf-8')))
    movies = load_movies()
    out, carry = {}, None
    for v in VIDEOS:
        units = json.load(open(os.path.join(ROOT, 'ocr_units', v + '.json'), encoding='utf-8'))
        items = [dict(u, video=v) for u in units if good_unit(u)]
        items += [{'movie': m, 'start': m['start'], 'video': v} for m in movies if m['video'] == v]
        items.sort(key=lambda u: u['start'])
        ev = [e for e in cards.get(v, []) if e.get('sec') is not None or e['clear']]
        label = carry if v in CHAIN else None
        if CHAIN and v == CHAIN[0]:
            label = PROLOGUE
        bounds = [(e['start'], e['end'], None if e['clear'] else (e['sec'], e['scene'])) for e in ev]
        replays = replay_starts(items, bounds) if v in SECOND else {}
        bi = 0
        for it in items:
            while bi < len(bounds) and bounds[bi][0] <= it['start']:
                label = bounds[bi][2]
                bi += 1
            if label is None or any(s <= it['start'] <= e + 0.3 for s, e, _ in bounds):
                continue
            lab = label
            if bi in replays and it['start'] >= replays[bi]:
                lab = (bounds[bi][2][0], None)               # reloaded choice: scene unknown until the card
            replay = sum(1 for t in replays.values() if t <= it['start'])
            seq = out.setdefault(lab, [])
            pid = 'chain' if v in CHAIN else f'{v}#{replay}' if replay else v   # chained videos are one continuous playthrough
            if not seq or seq[-1][0] != pid:
                seq.append((pid, []))
            seq[-1][1].append(dict(it, scene=lab[1]))
        carry = label if v in CHAIN else None
    return out


def replay_starts(items, bounds):
    """全選択肢 recordings show every branch: after a route ends the player reloads the
    choice line (分岐発生) and picks the next option, then the route's card follows.
    {card index: time the replay starts} for cards of a scene this video already
    reached in that section; the replay starts at the reloaded choice line (if one is
    shown in the REPLAY_BACK s before the card), else at the card."""
    out, reached = {}, {}
    for i, (s, _, lab) in enumerate(bounds):
        if not lab:
            continue
        if reached.get(lab[0], -1) >= lab[1]:
            back = [it for it in items if s - REPLAY_BACK <= it['start'] < s
                    and any('分岐発生' in e for e in it.get('extras', []))]
            if back:
                b = max(back, key=lambda it: it['start'])
                # a reload shows a choice line the recording showed before; a choice shown for the first time is a
                # branch going on into a lower-numbered scene of the section (2026-11-22: 2012's エミリアたん goes from
                # scene 52 to 51; taken as a replay, the 64 lines after it became the section's backbone)
                if not any('text' in it and key(it['text']) == key(b['text']) for it in items if it['start'] < b['start'] - 1):
                    reached[lab[0]] = lab[1]
                    continue
                out[i] = b['start']
            else:
                out[i] = s
        reached[lab[0]] = lab[1]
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

    def reaches(self, a, b):
        seen, stack = {a}, [a]
        while stack:
            n = stack.pop()
            if n == b:
                return True
            for s in self.succ[n]:
                if s not in seen:
                    seen.add(s); stack.append(s)
        return False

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


def same(a, b, any_scene=False):
    if not any_scene and None not in (a.get('scene'), b.get('scene')) and a.get('scene') != b.get('scene'):
        return False                                 # different scenes never share lines, even if worded alike
    if 'movie' in a or 'movie' in b:
        return 'movie' in a and 'movie' in b and a['movie']['clip'] == b['movie']['clip']
    ka, kb = key(a['text']), key(b['text'])
    # long lines tolerate OCR variance between recordings; short ones must agree closely
    return fuzz.ratio(ka, kb) >= (78 if min(len(ka), len(kb)) >= 10 else 92)


BUTTON_NOISE = CHOICE_NOISE | {'SWIPE', 'XX', 'スワイプ'}


def option_labels(extras):
    """Strings of a unit's extras that can be option buttons (short, not UI text, not digits or Latin letters)."""
    return [e for e in extras if e not in BUTTON_NOISE and 2 <= len(e) <= 14 and not re.fullmatch(r'[A-Za-z0-9 ]+', e)]


def shows_options(extras, other):
    """Two showings of a line show the same option buttons: at least two different short strings of
    one are found (OCR slips allowed) in the other. One unrelated pair of strings does not make a
    choice: only a choice shows the same two buttons on the same line twice."""
    a, b = option_labels(extras), option_labels(other)
    hit = {i for i, x in enumerate(a) if any(fuzz.ratio(x, y) >= LABEL_SAME for y in b)}
    return len(hit) >= 2


def reply_text(extras, labels):
    """What a showing's extras hold besides the option buttons and UI text: the reply bubble of the option taken."""
    return ' '.join(e for e in extras if e not in BUTTON_NOISE and not any(fuzz.ratio(e, l) >= LABEL_SAME for l in labels))


def reload_of_choice(node, it):
    """`it` is the choice line `node` showed again (全選択肢 recordings reload a choice to take the
    other option): the same text, the same option buttons, and a different reply bubble. That
    the reply differs is what tells a reload from a line the script repeats: Rom's toast
    (1004) says 「白鯨に」 three times with the same two buttons and nothing else on screen,
    each time in a new place of a retry loop; merging those makes a cycle. The scene label may
    differ (the reloaded line is labelled with the scene of the card that follows)."""
    for c in node.get('extras_copies', []):
        if shows_options(it.get('extras', []), c):
            labels = [e for e in option_labels(c) if any(fuzz.ratio(e, f) >= LABEL_SAME for f in option_labels(it.get('extras', [])))]
            ra, rb = reply_text(it.get('extras', []), labels), reply_text(c, labels)
            if (ra or rb) and fuzz.ratio(ra, rb) < REPLY_SAME:
                return True
    return False


def distinctive(it):
    """Lines safe to rejoin on from a distance (not location cards / short interjections)."""
    return 'movie' in it or (len(key(it['text'])) >= 12 and not PLACE.match(it['text'].replace('\n', '').lstrip('―')))


def load_movies():
    """Clip matches with subtitles, original recordings first (movie_subs_sb.json: straightbet)."""
    out = []
    for f in MOVIE_SUBS:
        p = os.path.join(ROOT, f)
        if os.path.exists(p):
            out += json.load(open(p, encoding='utf-8'))
    return out


def merge(section_plays, log=None):
    """section_plays: [[items], ...] (each one play through the section, scenes concatenated).
    The longest original play is the backbone; second-source plays only add what it lacks."""
    section_plays = sorted(section_plays, key=lambda p: (p[0]['video'] in SECOND, -len(p)))
    g, trail = Graph(), []
    for play in section_plays:
        cur, pending, passed = None, [], []   # pending: new nodes added since leaving the graph
        for idx, it in enumerate(play):
            if passed:
                trail.append((passed[-1], prev_it))
            prev_it = it
            follow = play[idx + 1] if idx + 1 < len(play) else None
            # a short line ("ですよねー") may rejoin from a distance too, when the line the
            # recording shows next also follows it in the graph
            sure = lambda n: distinctive(it) or (follow is not None and any(same(g.nodes[m], follow) for m in g.succ[n]))
            # first line may join anywhere (a replay can fast-forward past the start)
            cands = range(len(g.nodes)) if cur is None and not pending else g.ahead(cur) if cur is not None else []
            near = set(g.succ[cur]) if cur is not None else set()
            hit = next((n for n in cands if same(g.nodes[n], it) and (n in near or sure(n))), None)
            back = None
            if hit is None and it['video'] in SECOND:
                # 全選択肢 recordings reload a choice to show its other options: back to a line this play passed
                back = next((n for n in reversed(passed[-RELOAD_BACK:]) if ((same(g.nodes[n], it) and sure(n)) or (same(g.nodes[n], it, any_scene=True) and reload_of_choice(g.nodes[n], it)))), None)
                if back is None and any('分岐発生' in e for e in it.get('extras', [])):
                    # a route end, then a reload of a choice from further back (2026-11-22: 1002's opening choice after
                    # 異世界の味, 300 lines on): the choice line this play passed, however long ago
                    back = next((n for n in reversed(passed[:-RELOAD_BACK]) if same(g.nodes[n], it, any_scene=True)
                                 and (sure(n) or reload_of_choice(g.nodes[n], it))), None)
                if back is not None and log is not None:
                    log.append({'video': it['video'], 't': it['start'], 'text': it['text'][:40], 'scene': it.get('scene'),
                                'node_scene': g.nodes[back].get('scene'), 'node_t': g.nodes[back].get('start'),
                                'sure': bool(sure(back) and same(g.nodes[back], it)),        # False: the option-button rule
                                'between': len(passed) - 1 - passed.index(back) if back in passed else None,
                                'gap': round(it['start'] - (play[idx - 1].get('end', play[idx - 1]['start']) if idx else it['start']), 2)})
                if back is None and it.get('scene') is not None:
                    # the scene's lines may lie beyond the look-ahead in a many-branched section
                    src = pending[-1] if pending else cur
                    hit = next((n for n in range(len(g.nodes)) if g.nodes[n].get('scene') == it['scene']
                                and same(g.nodes[n], it) and (sure(n) or reload_of_choice(g.nodes[n], it)) and n not in pending
                                and (src is None or not g.reaches(n, src))), None)
            if hit is not None or back is not None:
                # a choice line this play showed before, shown again with its buttons, is a reload, not a rejoin: the
                # route's last line ends there (FINISH). (2026-11-22: 2012's 使用人の日々 ran on into the reloaded 捗る妄想
                # choice.) A reply that rejoins a line passed before (the other option of a reloaded minor choice) still links
                reloaded = hit in passed and any('分岐発生' in e for e in it.get('extras', []))
                if hit is not None and pending and hit not in pending and not reloaded:
                    g.link(pending[-1], hit)         # rejoin after a divergence (one of its own lines: a reload)
                n = hit if hit is not None else back
                g.nodes[n].setdefault('extras_copies', []).append(it.get('extras', []))   # buttons per recording
                g.nodes[n].setdefault('extras_by_video', {}).setdefault(it['video'], it.get('extras', []))
                cur, pending = n, []
                passed.append(n)
                continue
            # a line the graph doesn't have: branch off the current line
            parent = pending[-1] if pending else cur if cur is not None else 0 if g.nodes else None
            pending.append(g.add(dict(it, extras_copies=[it.get('extras', [])],
                                      extras_by_video={it['video']: it.get('extras', [])}), parent))
            passed.append(pending[-1])
        if passed:
            trail.append((passed[-1], prev_it))
        # every sighting of a line and the line the recording showed next (minor_choices.py
        # maps each dialogue option to the replies that followed it)
        for (a, it), (b, _) in zip(trail, trail[1:] + [(None, None)]):
            g.nodes[a].setdefault('copies', []).append({'video': it['video'], 't': it['start'], 'next': b})
        trail.clear()
        # a play that ends off the backbone leaves its tail as a leaf (FINISH)
    return g


def buttons_seen(node):
    """Did any recording show option buttons (two button-like strings) or the route banner on this line?"""
    return any('分岐発生' in c or len(option_labels(c)) >= 2 for c in node.get('extras_copies', []))


def chain(g, n, limit):
    """n and the lines that follow it while each has exactly one successor (at most `limit` lines)."""
    out = [n]
    while len(out) < limit and len(g.succ[out[-1]]) == 1 and g.succ[out[-1]][0] not in out:
        out.append(g.succ[out[-1]][0])
    return out


def collapse_false_forks(g, log=None):
    """Two plays that disagree where one skipped a short line (or the OCR missed it) leave a fork
    that is not a choice: no recording showed option buttons, and one branch is the other with
    extra lines in front. Make it the straight sequence: the line is followed by the extra lines,
    then by what both reach. (A choice needs at least two options, which show as buttons; a
    reload merged by merge() leaves nothing like this.)"""
    done = 0
    for f in range(len(g.nodes)):
        if len(g.succ[f]) < 2 or buttons_seen(g.nodes[f]):
            continue
        merged = True
        while merged and len(g.succ[f]) >= 2:
            merged = False
            for a, b in itertools.permutations(g.succ[f], 2):
                ch = chain(g, b, MAX_EXTRA + 1)
                if a in ch[1:] and all(len(key(g.nodes[e].get('text', ''))) <= EXTRA_LEN for e in ch[:ch.index(a)]):
                    extra = ch[:ch.index(a)]
                    g.succ[f] = [s for s in g.succ[f] if s != a]
                    done += 1
                    if log is not None:
                        log.append({'line': g.nodes[f].get('text', ''), 'video': g.nodes[f].get('video'), 't': g.nodes[f].get('start'),
                                    'kept': [g.nodes[e].get('text', '') for e in extra]})
                    merged = True
                    break
    return done


def server_index():
    lines = []
    for p in glob.glob(os.path.join(SERVER, SERVER_GLOB)):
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
            if it.get('unread'):        # the body was read by read_unread_lines.py, not the OCR (segment_ocr --unread)
                x['_src']['unread'] = it['unread']
            if len(it.get('copies', [])) > 1:
                x['_src']['copies'] = [{'video': c['video'], 't': c['t'], 'next': newid.get(c['next'])}
                                       for c in it['copies']]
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
                        x['branch_list'][j]['msg_quote_subject'] = choices[i]   # as the server's route branches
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
    args = sys.argv[1:]
    if '--chapter' in args:
        i = args.index('--chapter')
        set_chapter(int(args[i + 1]), args[args.index('--source') + 1] if '--source' in args else None)
        del args[i:i + 2]
    out_dir, rep_path = args[0], args[1]
    os.makedirs(out_dir, exist_ok=True)
    by_scene = plays()
    # a play of a section = consecutive scenes of that section within one video
    sec_plays = {}
    for (sec, scene), ps in by_scene.items():
        for v, items in ps:
            sec_plays.setdefault(sec, {}).setdefault(v, []).append((items[0]['start'], scene, items))
    srv = server_index()
    movies = {}
    for m in load_movies():                          # subtitles: first (original) reading of each clip
        movies.setdefault(m['clip'], m)
    # character-pair counts over every server line (all chapters) + all OCR text, to
    # arbitrate one-character OCR/server disagreements ("手問" vs "手間")
    import assemble
    counts = {}
    corpus = [x['msg_text'] for p in glob.glob(os.path.join(SERVER, 'ch*_s*.json')) for x in json.load(open(p, encoding='utf-8'))]
    corpus += [u['text'] for v in VIDEOS for u in json.load(open(os.path.join(ROOT, 'ocr_units', v + '.json'), encoding='utf-8'))]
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
        g = merge(per_video, report.setdefault('reloads', {}).setdefault(sec, []))
        dash = restore_invisible_lines(g, srv)
        forks = collapse_false_forks(g, report.setdefault('collapsed', {}).setdefault(sec, []))
        res = to_scenario(sec, g, srv, report)
        ch = 0 if sec < 1000 else sec // 1000
        path = os.path.join(out_dir, f'ch{ch:03d}_s{sec}.json')
        json.dump(res, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
        vids = [{'name': m['clip'], 'command_list': [dict(c, serif=fix_text(c['serif'])) for c in m['command_list']]}
                for x in res if x['video'] and x['video'] in movies for m in [movies[x['video']]]]
        if vids:
            json.dump(vids, open(path.replace('.json', '.videos.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
        report['sections'][sec] = {'lines': len(res), 'plays': {v: len(x) for v, x in zip(sec_plays[sec], per_video)},
                                   'scenes_seen': sorted(sc for (s, sc) in by_scene if s == sec and sc is not None),
                                   'from_server_text': sum(1 for x in res if (x.get('_src') or {}).get('server_match')),
                                   'invisible_lines_restored': dash,
                                   'movies': sum(1 for x in res if x['video'])}
        print(sec, report['sections'][sec], flush=True)
    json.dump(report, open(rep_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
