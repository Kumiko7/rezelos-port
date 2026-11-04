"""Detect scene title cards and section CLEAR cards in gameplay OCR, and map
them to (section_id, scene_num) using the Adv base data (AdventureScene).

A scene starts with a card: route label (e.g. "本編", "本編：ラムVer.") at
y≈470-500 and the scene title at y≈510-545, centred. A section ends with the
route label plus "CLEAR". Titles repeat across sections, so candidates are
chosen by following the section chain (AdventureSection.next_section_id).

usage: scene_cards.py <adv_base.json> <chapters,comma> <out.json> <ocr.jsonl>...
"""
import json, os, re, sys
from rapidfuzz import fuzz

ROUTE_Y, TITLE_Y = (455, 505), (505, 550)


def clean(s):
    return re.sub(r'\[♪\]|[♪\s]', '', s)


def card_events(rows):
    """[(t_start, t_end, route, title)] from consecutive card samples."""
    ev = []
    for r in rows:
        route = [l['text'] for l in r['lines'] if ROUTE_Y[0] <= l['box'][1] <= ROUTE_Y[1] and 250 <= l['box'][0] <= 460]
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
    res = {}
    for f in sys.argv[4:]:
        name = os.path.splitext(os.path.basename(f))[0]
        rows = [json.loads(l) for l in open(f, encoding='utf-8')]
        cur_sec, cur_scene, out = None, 0, []
        for e in card_events(rows):
            if e['clear']:
                out.append(dict(e, sec=cur_sec, scene=None))
                continue
            cands = []
            for s in scenes:
                score = fuzz.ratio(e['title'], s['name']) + 0.3 * fuzz.ratio(e['route'], s['route'])
                if cur_sec is not None:
                    if s['sec'] == cur_sec and s['scene'] > cur_scene:
                        score += 40 - min(20, s['scene'] - cur_scene - 1)
                    elif s['sec'] in sections[cur_sec]['next_section_id']:
                        score += 30
                cands.append((score, s))
            score, best = max(cands, key=lambda c: c[0])
            if score < 90:
                out.append(dict(e, sec=None, scene=None, note='unmatched title'))
                continue
            cur_sec, cur_scene = best['sec'], best['scene']
            out.append(dict(e, sec=best['sec'], scene=best['scene'], scene_name=best['name'], anime=best['anime'],
                            scene_end=best['end'], score=round(score, 1)))
        res[name] = out
        print(name, ' '.join(f"{o['sec']}:{o['scene']}" if not o['clear'] else 'CLEAR' for o in out), flush=True)
    json.dump(res, open(sys.argv[3], 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
