"""Assemble the viewer's data folder (viewer/public/data).

  index.json                 chapters -> sections (names, routes, scene titles, file, rebuilt?)
  scenario/<file>.json       scenario_list per section (rebuilt ch0-1 keep their _src provenance)
  scenario/<file>.videos.json  clip subtitles (AdventureVideoData) where present
  reference/<video>.json     per recording: displayed lines with timestamps (for comparison)
  recordings.json            recording id -> playlist title, YouTube id

usage: build_data.py
"""
import glob, json, os, re, shutil, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
A = os.path.join(ROOT, 'archive')
OUT = os.path.join(ROOT, 'viewer', 'public', 'data')


def write_json(path, obj, **kw):
    """Write only when the content changes, so a file's time says when it last changed (pipeline.py status reads it)."""
    text = json.dumps(obj, ensure_ascii=False, **kw)
    if os.path.exists(path) and open(path, encoding='utf-8').read() == text:
        return
    open(path, 'w', encoding='utf-8').write(text)


def main():
    os.makedirs(os.path.join(OUT, 'scenario'), exist_ok=True)
    os.makedirs(os.path.join(OUT, 'reference'), exist_ok=True)
    base = json.load(open(os.path.join(A, 'server', 'common_GetBaseData', 'type=Adv,key=0.decoded.json'), encoding='utf-8'))
    master = {s['id']: s for ch in base['AdventureSection'] for s in ch['section_list']}
    scenes = {s['section_id']: s['scene_list'] for s in base['AdventureScene']}
    chapters = json.load(open(os.path.join(A, 'server', 'AdventureChapterListView', 'all.json'), encoding='utf-8'))['chapter_list']
    rebuilt = {os.path.basename(p) for p in glob.glob(os.path.join(A, 'rebuild', 'annotated', 'ch*_s*.json'))}
    # chapters the story menu offers from the server data as it is (2026-11-19): 新章4 was never released; its 28
    # sections hold the notice and the synopsis the game data kept, on a black screen. `rebuilt` stays false (the
    # detection tools read only rebuilt sections); `playable` puts them in the menu
    server_playable = {9}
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
                         'rebuilt': fname in rebuilt, 'playable': fname in rebuilt or ch['id'] in server_playable,
                         'videos': os.path.exists(vid),
                         'scenes': [{'num': x['scene_num'], 'name': x['name'], 'anime': bool(x.get('is_anime'))}
                                    for x in scenes.get(sid, [])]})
        index.append({'id': ch['id'], 'name': ch['name'], 'title': ch['title'], 'sections': secs})
    # calibration sections (make_calibration.py), with _src pointing at real-client captures where one has been
    # converted (client_reference.py): chapter 99, compared like any rebuilt section (compare=9901)
    cal = []
    for p in sorted(glob.glob(os.path.join(A, 'calibration', 'cal_*.json'))):
        ann = os.path.join(A, 'calibration', 'annotated', os.path.basename(p))
        src = ann if os.path.exists(ann) else p
        lines = json.load(open(src, encoding='utf-8'))
        fname = os.path.basename(p)
        shutil.copy2(src, os.path.join(OUT, 'scenario', fname))
        cal.append({'id': lines[0]['uniq_id'] // 10**8, 'file': fname, 'name': fname[4:-5], 'route': 'calibration',
                    'summary': '', 'next': [], 'rebuilt': os.path.exists(ann), 'videos': False,
                    'scenes': [{'num': 1, 'name': fname[4:-5], 'anime': False}]})
    if cal:
        index.append({'id': 99, 'name': 'calibration', 'title': 'calibration', 'sections': cal})
    write_json(os.path.join(OUT, 'index.json'), index, indent=1)

    # speaker name -> Live2D character id, from the game's own speaker tags: each server
    # line flags its speaking cast slot in talk_chara ("0\n1": the second of two), set on
    # ~6,800 lines of the original server data (the rebuilt copies lose it). A name maps
    # to the model it is flagged on, when the flags agree. Names the server never flags
    # (descriptions used before a character is introduced: 猫耳の少女) are learned from
    # the recordings: who is on screen when they speak (analysis/scripts/learn_speakers.py
    # -> archive/detect/speakers_learned.json). Co-occurrence with cast lists, used before
    # 2026-11-04, mapped エルザ, ユリウス and フェリス to nothing and 金髪の少女 to Ram.
    from collections import Counter, defaultdict
    flagged = defaultdict(Counter)
    for p in glob.glob(os.path.join(A, 'backup', 'scenario_20261028', 'ch*_s*.json')):
        for x in json.load(open(p, encoding='utf-8')):
            cast = [c.strip() for c in x.get('character', '').split('\n')]
            talk = x.get('talk_chara', '').split('\n')
            if not x.get('msg_character') or len(cast) != len(talk):
                continue
            on = [c for c, t in zip(cast, talk) if t.strip() == '1' and c]
            if len(on) == 1:
                flagged[x['msg_character']][on[0]] += 1
    speakers = {}
    for name, c in flagged.items():
        best, n = c.most_common(1)[0]
        if n >= 2 and n >= 0.6 * sum(c.values()):
            speakers[name] = best
    learned = os.path.join(A, 'detect', 'speakers_learned.json')
    if os.path.exists(learned):
        for name, v in json.load(open(learned, encoding='utf-8')).items():
            speakers.setdefault(name, v['id'])
    write_json(os.path.join(OUT, 'speakers.json'), speakers, indent=1)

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
        write_json(os.path.join(OUT, 'reference', v + '.json'),
                   {'video': v, 'cards': cards.get(v, []),
                    'lines': [{'t': u['start'], 'end': u['end'], 'name': u['name'], 'text': u['text'], 'box': u['box'],
                               'extras': u['extras']} for u in units]})
    for p in glob.glob(os.path.join(A, 'calibration', 'reference', 'cl_*.json')):     # client captures
        shutil.copy2(p, os.path.join(OUT, 'reference', os.path.basename(p)))
        v = os.path.basename(p)[:-5]
        titles[v] = {'youtube': '', 'title': f'real client capture {v[3:]}', 'duration': ''}
    json.dump(titles, open(os.path.join(OUT, 'recordings.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(sum(len(c['sections']) for c in index), 'sections;', len(titles), 'recordings')
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'analysis', 'scripts'))
    __import__('pipeline').stamp('viewer data')


if __name__ == '__main__':
    main()
