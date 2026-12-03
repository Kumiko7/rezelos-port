"""Scene cards for an event chapter (910-920), written in scene_cards.py's format so build_sections.py can use them.

Event chapters have no AdventureScene entries and their scene flowcharts are empty, so scene_cards.py finds nothing to
match the title cards against (2026-11-23: chapter 910 built 0 sections). Each event section is one scene. Each
recording plays one episode: the episode-select menu, a title card, the story, then the event logo or the next
episode's menu. Section titles repeat (four sections are called 第8話), and A/B parts are separate sections (第12話A is
910010, 第12話B 910001), so a recording is matched to its section by text: its OCR units against each section's server
lines (the server only donates the identity here; the lines come from the recording).

  1. coverage: the share of a section's server lines found in the recording (rapidfuzz ratio >= build_sections.SAME);
  2. the sections within RIVAL of the best are near-duplicate versions of one episode (910009 / 910024 differ in 4 of
     8 lines). Each is scored again on its own lines only (those no rival has), and the best of that wins;
  3. a win by less than MARGIN, or a best under MIN_COVER, is not decided: the recording is left out (no cards) and
     printed as undecided.

A recording is split into plays at its menus (plays()). The first play is matched as above; a short later play
(REPLAY_MAX) or one that decides nothing is a reload of a choice and gets the same section, so build_sections.py's
replay logic makes it the choice's other branch. Each play gets a card at its first story unit naming (section,
EVENT_SCENE) and a CLEAR card after its last. The versions a decision passed over are reported (event_report_<src>_chN.json beside <out>:
alternates), not built: the recordings show one episode.

usage: event_cards.py <N> <out.json> [--source sb|st]
"""
import glob, json, os, re, sys
from rapidfuzz import fuzz, process

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # python -I leaves the script's folder out
import build_sections as bs  # noqa: E402
import rec_source  # noqa: E402

ARCHIVE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive')
EVENT_SCENE = 1          # an event section is one scene (scene id = section id * 10000 + 1 in the client's numbering)
MIN_LEN = 4              # characters: shorter server lines (よーし) match anything
RIVAL = 0.25             # coverage this close to the best: a version of the same episode
MARGIN = 0.10            # a decision must win on its own lines by this much
MIN_COVER = 0.40         # a section whose lines the recording mostly lacks is not it
MENU = ('閲覧する', '開放済み')


def is_event(n):
    return n >= 900


def server_lines(n):
    out = {}
    # the raw server files: archive/scenario holds the rebuilt lines once a chapter is published, and matching a
    # recording against its own rebuilt text decides differently from the build that made it (2026-12-03)
    for p in sorted(glob.glob(os.path.join(bs.SERVER, f'ch{n:03d}_s*.json'))):
        sec = int(re.findall(r'_s(\d+)', p)[0])
        out[sec] = [k for k in (bs.key(x['msg_text']) for x in json.load(open(p, encoding='utf-8')) if x.get('msg_text'))
                    if len(k) >= MIN_LEN]
    return out


def found(lines, keys):
    return [l for l in lines if process.extractOne(l, keys, scorer=fuzz.ratio, score_cutoff=bs.SAME)]


def decide(srv, keys):
    """(section, note) or (None, why)."""
    cover = sorted(((len(found(l, keys)) / len(l), s) for s, l in srv.items() if l), reverse=True)
    if not cover or cover[0][0] < MIN_COVER:
        return None, f'best coverage {cover[0][0]:.0%} under {MIN_COVER:.0%}' if cover else 'no server lines'
    rivals = [s for c, s in cover if c >= cover[0][0] - RIVAL]
    if len(rivals) == 1:
        return rivals[0], f'coverage {cover[0][0]:.0%}, next {cover[1][0]:.0%}' if len(cover) > 1 else 'only section'
    own = {}
    for s in rivals:
        others = [l for r in rivals if r != s for l in srv[r]]
        mine = [l for l in srv[s] if not process.extractOne(l, others, scorer=fuzz.ratio, score_cutoff=bs.SAME)]
        own[s] = (len(found(mine, keys)) / len(mine), len(mine)) if mine else (dict((s_, c) for c, s_ in cover)[s], 0)
    ranked = sorted(own, key=lambda s: -own[s][0])
    a, b = ranked[0], ranked[1]
    note = (f'versions {", ".join(map(str, rivals))}: own lines found {own[a][0]:.0%} of {own[a][1]} '
            f'against {b} {own[b][0]:.0%} of {own[b][1]}')
    if own[a][0] - own[b][0] < MARGIN:
        return None, 'undecided: ' + note
    return a, note


def story(u):
    return bs.good_unit(u) and u.get('text') and not any(m in e for e in u.get('extras', []) for m in MENU)


def plays(units):
    """[(first, last)] unit ranges of the plays: the story units between two menus (the episode-select screen or the
    event logo, units whose extras show 閲覧する / 開放済み). A 全選択肢 recording plays the episode, returns to the
    menu, reloads the choice line and plays the other option (2026-11-29: 910's 第11話, units 2-21, then 25-27)."""
    out, cur = [], None
    for i, u in enumerate(units):
        menu = any(m in e for e in u.get('extras', []) for m in MENU) or (not bs.good_unit(u) and re.match(r'第\d+話', u.get('name') or ''))
        if menu:
            if cur:
                out.append(cur)
            cur = None
        elif story(u):
            cur = [cur[0], i] if cur else [i, i]
    if cur:
        out.append(cur)
    return out


OVERRIDES = os.path.join(ARCHIVE, '..', 'analysis', 'overrides', 'event_sections.json')


def overrides():
    """{video: (section, reason)}: recordings placed by hand (2026-12-03), used where the text match decides nothing."""
    if not os.path.exists(OVERRIDES):
        return {}
    return {v: tuple(x) for v, x in json.load(open(OVERRIDES, encoding='utf-8'))['videos'].items()}


REPLAY_MAX = 8           # story units: a play this short after the first is a reload of a choice, not a section of its own


def report_path(out):
    """event_report_<src>_chN.json beside the cards: outside the scene_cards_s[bt]_ch*.json glob the readers of the
    cards use (a report there was read as recordings: fx_review.py's whites, 2026-11-30)."""
    d, f = os.path.split(out)
    return os.path.join(d, f.replace('scene_cards_', 'event_report_', 1) if f.startswith('scene_cards_') else
                        f.replace('.json', '.report.json'))


def main():
    n, out = int(sys.argv[1]), sys.argv[2]
    src = sys.argv[sys.argv.index('--source') + 1] if '--source' in sys.argv else rec_source.chapter_source(n)
    srv = server_lines(n)
    cards, used, undecided, alternates = {}, {}, [], {}
    for line in open(rec_source.playlist(n, src), encoding='utf-8'):
        if not line.strip():
            continue
        vid, _, title = line.rstrip('\r\n').split('|', 2)
        v = f'{src}_{vid}'
        p = os.path.join(ARCHIVE, 'ocr_units', v + '.json')
        if not os.path.exists(p):
            print(f'{v}: not read')
            continue
        units = json.load(open(p, encoding='utf-8'))
        keys_of = [bs.key(u['text']) if story(u) else '' for u in units]
        ep = re.search(r'第\d+話[AB]?', title)
        ep = ep[0] if ep else '?'
        ev, prev = [], None
        by_hand = overrides().get(v)
        pl = plays(units)
        if by_hand and not pl:        # the episode menu stays on screen under the text: every unit looks like a menu
            good = [i for i, u in enumerate(units) if bs.good_unit(u) and u.get('text')]
            pl = [(good[0], good[-1])] if good else []
        if by_hand and len(by_hand) > 2 and by_hand[2] == 'merge' and pl:     # one story told between menus (920's card stories)
            pl = [(pl[0][0], pl[-1][1])]
        for a, b in pl:
            keys = [k for k in keys_of[a:b + 1] if k]
            if prev is not None and len(keys) <= REPLAY_MAX:
                sec, note = prev, f'replay of a choice ({len(keys)} lines)'
            elif by_hand and prev is None:
                sec, note = by_hand[0], 'by hand: ' + by_hand[1]
            else:
                sec, note = decide(srv, keys)
                if sec is None and by_hand:
                    sec, note = by_hand[0], 'by hand: ' + by_hand[1]
                if sec is None and prev is not None:
                    sec, note = prev, 'replay (' + note + ')'
            if sec is None:
                print(f'{v} {ep:7s} units {a}-{b}: UNDECIDED: {note}')
                continue
            if 'versions' in note:
                alternates.setdefault(sec, set()).update(int(x) for x in re.findall(r'\d{6,}', note.split(':')[0]) if int(x) != sec)
            t0, t1 = units[a]['start'], units[b]['start']
            t_end = (t1 + units[b + 1]['start']) / 2 if b + 1 < len(units) else t1 + 1.0
            ev += [dict(start=round(t0 - 1.0, 3), end=round(t0 - 0.9, 3), route='本編', title=title, clear=False, sec=sec,
                        scene=EVENT_SCENE, scene_name=ep, anime=False, scene_end=True, score=100.0,
                        event=dict(units=[a, b], note=note)),
                   dict(start=round(t_end, 3), end=round(t_end, 3), route='本編', title='CLEAR', clear=True, sec=sec,
                        scene=None, scene_name='', anime=False, scene_end=True, score=100.0)]
            used.setdefault(sec, []).append(f'{v}@{t0:.0f}')
            print(f'{v} {ep:7s} units {a:3d}-{b:3d} ({t0:6.1f}-{t1:6.1f} s) -> {sec}  {note}')
            prev = sec
        if not ev:
            undecided.append(v)
        cards[v] = ev
    json.dump(cards, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    alt = {s: sorted(x - set(used)) for s, x in alternates.items() if x - set(used)}
    missing = sorted(set(srv) - set(used) - {a for x in alt.values() for a in x})
    print(f'{len(cards)} recordings: {len(cards) - len(undecided)} placed in {len(used)} sections, {len(undecided)} undecided '
          f'({", ".join(undecided) or "-"})')
    print('versions not built (the same episode as the section built):', alt or '-')
    print('sections without a recording:', ', '.join(map(str, missing)) or 'none')
    json.dump(dict(alternates={str(k): v for k, v in alt.items()}, missing=missing, undecided=undecided),
              open(report_path(out), 'w', encoding='utf-8'), indent=1)


if __name__ == '__main__':
    main()
