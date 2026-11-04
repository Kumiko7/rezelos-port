"""Assemble the viewer's data folder (viewer/public/data).

  index.json                 chapters -> sections (names, routes, scene titles, file, rebuilt?)
  scenario/<file>.json       scenario_list per section (rebuilt ch0-1 keep their _src provenance)
  scenario/<file>.videos.json  clip subtitles (AdventureVideoData) where present
  reference/<video>.json     per recording: displayed lines with timestamps (for comparison)
  recordings.json            recording id -> playlist title, YouTube id

usage: build_data.py
"""
import glob, json, os, re, shutil

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
A = os.path.join(ROOT, 'archive')
OUT = os.path.join(ROOT, 'viewer', 'public', 'data')


def main():
    os.makedirs(os.path.join(OUT, 'scenario'), exist_ok=True)
    os.makedirs(os.path.join(OUT, 'reference'), exist_ok=True)
    base = json.load(open(os.path.join(A, 'server', 'common_GetBaseData', 'type=Adv,key=0.decoded.json'), encoding='utf-8'))
    master = {s['id']: s for ch in base['AdventureSection'] for s in ch['section_list']}
    scenes = {s['section_id']: s['scene_list'] for s in base['AdventureScene']}
    chapters = json.load(open(os.path.join(A, 'server', 'AdventureChapterListView', 'all.json'), encoding='utf-8'))['chapter_list']
    rebuilt = {os.path.basename(p) for p in glob.glob(os.path.join(A, 'rebuild', 'annotated', 'ch*_s*.json'))}
    index = []
    for ch in chapters:
        lst = json.load(open(os.path.join(A, 'server', 'AdventureSectionListView', f"chapter_id={ch['id']}.json"),
                             encoding='utf-8'))['section_list']
        secs = []
        for s in lst:
            sid = s['section_id']
            fname = f"ch{ch['id']:03d}_s{sid}.json"
            src = os.path.join(A, 'rebuild', 'annotated', fname) if fname in rebuilt else os.path.join(A, 'scenario', fname)
            if not os.path.exists(src):
                continue
            shutil.copy2(src, os.path.join(OUT, 'scenario', fname))
            vid = src.replace('.json', '.videos.json')
            if os.path.exists(vid):
                shutil.copy2(vid, os.path.join(OUT, 'scenario', os.path.basename(vid)))
            m = master.get(sid, {})
            secs.append({'id': sid, 'file': fname, 'name': m.get('name', ''), 'route': m.get('route_name', ''),
                         'summary': m.get('summary', ''), 'next': m.get('next_section_id', []),
                         'rebuilt': fname in rebuilt, 'videos': os.path.exists(vid),
                         'scenes': [{'num': x['scene_num'], 'name': x['name'], 'anime': bool(x.get('is_anime'))}
                                    for x in scenes.get(sid, [])]})
        index.append({'id': ch['id'], 'name': ch['name'], 'title': ch['title'], 'sections': secs})
    json.dump(index, open(os.path.join(OUT, 'index.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    # speaker name -> Live2D character id. The game shows the speaking character,
    # but talk_chara flags are unset in this data; learn the mapping from lines
    # whose character list names a single model.
    # Score by lift (how much more often an id is listed when this name speaks
    # than overall), so ever-present characters like subaru01 don't win everything.
    from collections import Counter, defaultdict
    pairs, per_name, overall, total = defaultdict(Counter), Counter(), Counter(), 0
    for p in glob.glob(os.path.join(OUT, 'scenario', 'ch*_s*[0-9].json')):
        for x in json.load(open(p, encoding='utf-8')):
            ids = {c.strip() for c in x.get('character', '').split('\n') if c.strip()}
            if not ids:
                continue
            total += 1
            overall.update(ids)
            if x.get('msg_character'):
                per_name[x['msg_character']] += 1
                pairs[x['msg_character']].update(ids)
    speakers = {}
    for name, c in pairs.items():
        if per_name[name] < 3:
            continue
        lift = {i: (n / per_name[name]) / (overall[i] / total) for i, n in c.items() if n >= 2}
        if lift:
            best = max(lift, key=lift.get)
            if lift[best] >= 1.5 and c[best] >= 0.5 * per_name[name]:
                speakers[name] = best
    json.dump(speakers, open(os.path.join(OUT, 'speakers.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    # reference timelines: what each recording showed, line by line
    titles = {}
    for line in open(os.path.join(A, 'playlist.txt'), encoding='utf-8'):
        parts = line.strip().split('|')
        if len(parts) == 4 and parts[0].isdigit():
            titles[f'{int(parts[0]):02d}_{parts[1]}'] = {'youtube': parts[1], 'title': parts[3], 'duration': parts[2]}
    # straightbet8095 recordings (sb_<id>, analysis/scripts/normalize_recording.py)
    for line in open(os.path.join(A, 'playlist_sb.txt'), encoding='utf-8'):
        parts = line.strip().split('|')
        if len(parts) == 3 and os.path.exists(os.path.join(A, 'ocr_units', f'sb_{parts[0]}.json')):
            titles[f'sb_{parts[0]}'] = {'youtube': parts[0], 'title': parts[2], 'duration': parts[1]}
    cards = {}
    for f in ('scene_cards.json', 'scene_cards_sb.json'):
        if os.path.exists(os.path.join(A, f)):
            cards.update(json.load(open(os.path.join(A, f), encoding='utf-8')))
    for v in titles:
        units = json.load(open(os.path.join(A, 'ocr_units', v + '.json'), encoding='utf-8'))
        json.dump({'video': v, 'cards': cards.get(v, []),
                   'lines': [{'t': u['start'], 'end': u['end'], 'name': u['name'], 'text': u['text'], 'box': u['box'],
                              'extras': u['extras']} for u in units]},
                  open(os.path.join(OUT, 'reference', v + '.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    json.dump(titles, open(os.path.join(OUT, 'recordings.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(sum(len(c['sections']) for c in index), 'sections;', len(titles), 'recordings')


if __name__ == '__main__':
    main()
