"""Detect scene title cards and section CLEAR cards in gameplay OCR, and map
them to (section_id, scene_num) using the Adv base data (AdventureScene).

A scene starts with a card: route label (e.g. "本編", "本編：ラムVer.") at
y≈470-500 and the scene title at y≈510-545, centred. A section ends with the
route label plus "CLEAR". Titles repeat across sections, so candidates are
chosen by following the section chain (AdventureSection.next_section_id). A recording's first card, which has no
chain to follow, prefers the sections its playlist title names (2026-11-22: 第12話's 「脱獄計画」 opens 3056 and 3058, and
is also a scene name of 3046 / 3048, which won the tie).

usage: scene_cards.py <adv_base.json> <chapters,comma> <out.json> <ocr.jsonl>...
"""
import json, os, re, sys
from rapidfuzz import fuzz

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # python -I leaves the script's folder out
from chapter_report import playlist_sections  # noqa: E402

ROUTE_Y, TITLE_Y = (455, 505), (505, 550)
# the left edge of a card's two centred rows: the longest route name, IFルート：パーティ アナスタシアver., starts near
# x 180 (2026-12-01: 250 there lost every card of 5311 and 5312, so neither section was built)
ROUTE_X = (150, 460)


def clean(s):
    return re.sub(r'\[♪\]|[♪\s]', '', s)


HAND_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'overrides', 'scene_cards.json')
HAND = {k: v for k, v in json.load(open(HAND_PATH, encoding='utf-8')).items() if not k.startswith('_')} if os.path.exists(HAND_PATH) else {}


def card_events(rows):
    """[(t_start, t_end, route, title)] from consecutive card samples."""
    ev = []
    for r in rows:
        route = [l['text'] for l in r['lines'] if ROUTE_Y[0] <= l['box'][1] <= ROUTE_Y[1] and ROUTE_X[0] <= l['box'][0] <= ROUTE_X[1]]
        title = [l['text'] for l in r['lines'] if TITLE_Y[0] <= l['box'][1] <= TITLE_Y[1] and 150 <= l['box'][0] <= 460]
        if not (route and title):
            continue
        route, title = route[0], clean(title[0])
        if max(fuzz.partial_ratio('本編', route), fuzz.partial_ratio('IFルート', route)) < 50:   # battle banners, menus, save dialogs
            continue
        if ev and r['t'] - ev[-1]['end'] <= 0.5:
            ev[-1]['end'] = r['t']; ev[-1]['titles'].append(title); ev[-1]['routes'].append(route)
        else:
            ev.append({'start': r['t'], 'end': r['t'], 'titles': [title], 'routes': [route]})
    out = []
    for e in ev:
        if len(e['titles']) < 3:
            continue
        t = max(dict.fromkeys(e['titles']), key=e['titles'].count)
        rt = max(dict.fromkeys(e['routes']), key=e['routes'].count)
        out.append({'start': e['start'], 'end': e['end'], 'route': rt, 'title': t, 'clear': t.upper().startswith('CLEAR')})
    return out


def main():
    base = json.load(open(sys.argv[1], encoding='utf-8'))
    chapters = {int(c) for c in sys.argv[2].split(',')}
    sections, scenes = {}, []
    for ch in base['AdventureSection']:
        if ch['chapter_id'] in chapters:
            for s in ch['section_list']:
                sections[s['id']] = s
    for s in base['AdventureScene']:
        if s['section_id'] in sections:
            for x in s['scene_list']:
                scenes.append({'sec': s['section_id'], 'scene': x['scene_num'], 'name': clean(x['name']),
                               'route': x.get('route_name', ''), 'end': bool(x.get('is_end')),
                               'anime': bool(x.get('is_anime'))})
    titled = {}
    for c in chapters:
        titled.update(playlist_sections(c, 'st' if os.path.basename(sys.argv[4]).startswith('st_') else 'sb'))
    res = {}
    for f in sys.argv[4:]:
        name = os.path.splitext(os.path.basename(f))[0]
        rows = [json.loads(l) for l in open(f, encoding='utf-8')]
        cur_sec, cur_scene, cur_end, out = None, 0, False, []
        for e in card_events(rows):
            if e['clear']:
                out.append(dict(e, sec=cur_sec, scene=None))
                continue
            cands = []
            for s in scenes:
                score = fuzz.ratio(e['title'], s['name']) + 0.3 * fuzz.ratio(e['route'], s['route'])
                if cur_sec is None and s['sec'] in titled.get(name, ()):
                    score += 20             # the recording's first card: the episode its title names
                if cur_sec is not None:
                    if s['sec'] == cur_sec and s['scene'] > cur_scene:
                        score += 40 - min(20, s['scene'] - cur_scene - 1)
                    elif s['sec'] == cur_sec and (not cur_end or s['scene'] == cur_scene):
                        # a section's scenes are not numbered in play order (2012: 40, then 51 or 52 by the choice; 52's
                        # エミリアたん goes on to 51): until an END scene the next card stays in the section; less than a
                        # later scene's bonus. The current scene's own card again (a reload) counts too: 1002 has
                        # 異世界の味 as scene 4 and 37, and 37's card shown again, its route read as 本編, must stay 37
                        score += 20
                    elif s['sec'] in sections[cur_sec]['next_section_id'] and cur_end:
                        score += 30         # the next section starts only after an END scene (2026-11-22: 2012:52 ->
                                            # 2013:60 使用人の日々2 beat 2012:51 使用人の日々)
                cands.append((score, s))
            score, best = max(cands, key=lambda c: c[0])
            if score < 90:
                out.append(dict(e, sec=None, scene=None, note='unmatched title'))
                continue
            cur_sec, cur_scene, cur_end = best['sec'], best['scene'], best['end']
            out.append(dict(e, sec=best['sec'], scene=best['scene'], scene_name=best['name'], anime=best['anime'],
                            scene_end=best['end'], score=round(score, 1)))
        # cards the reader missed, entered by hand (analysis/overrides/scene_cards.json, 2026-11-29: 4061's one-character
        # title 霧 read 「家」 with no route row, so no section took its scene): {video: [{start, end, sec, scene, reason}]}
        for h in HAND.get(name, []):
            s = next(x for x in scenes if x['sec'] == h['sec'] and x['scene'] == h['scene'])
            out.append(dict(start=h['start'], end=h['end'], route=s['route'], title=s['name'], clear=False, sec=h['sec'],
                            scene=h['scene'], scene_name=s['name'], anime=s['anime'], scene_end=s['end'], score=None,
                            note='by hand: ' + h['reason']))
        out.sort(key=lambda o: o['start'])
        res[name] = out
        print(name, ' '.join(f"{o['sec']}:{o['scene']}" if not o['clear'] else 'CLEAR' for o in out), flush=True)
    json.dump(res, open(sys.argv[3], 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
