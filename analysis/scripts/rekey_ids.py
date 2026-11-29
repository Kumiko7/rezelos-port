"""Translate the scenario ids stored in detection files and overrides after a rebuild renumbered lines (D9, 2026-11-18).

rekey_detections.py covers cards / faces / bg and rekey_line_overlays.py the 'video|t'-keyed review overlays. The
newer files store an id next to a section in other shapes: {'sec': 1048, 'sid': 287} (voice_cues, voice_grunts,
voice_gaps, music_fixes), {'section': 1048 or 'ch001_s1048.json', 'scenario_id': ...} (choices_wiki, commands,
slot2_waits, fog, analysis/overrides/lines.json). This walks any JSON and translates every 'sid' / 'scenario_id'
found under a known section, through the line that held the id: old id -> that line's sightings in the old annotated
copy -> the line holding them in the new one. Ids whose line is gone are left alone and counted.

usage: rekey_ids.py <old annotated dir> <new annotated dir> <file.json>...   (in place; take a backup first)
"""
import collections, glob, json, os, re, sys


def sightings(x):
    s = x.get('_src') or {}
    if s.get('t') is None:
        return [('server', tuple(s.get('server_pos') or ()))] if s.get('server_pos') else []
    cs = s.get('copies') or [{'video': s['video'], 't': s['t']}]
    return [(c['video'], round(c['t'], 2)) for c in cs]


def id_map(old_dir, new_dir):
    out = {}
    for p in sorted(glob.glob(os.path.join(new_dir, 'ch*_s*.json'))):
        name = os.path.basename(p)
        if name.endswith('.videos.json') or not os.path.exists(os.path.join(old_dir, name)):
            continue
        new_lines = json.load(open(p, encoding='utf-8'))
        old_lines = json.load(open(os.path.join(old_dir, name), encoding='utf-8'))
        if [x['scenario_id'] for x in new_lines] == [x['scenario_id'] for x in old_lines] and                 [sightings(x) for x in new_lines] == [sightings(x) for x in old_lines]:
            # (2026-11-29) a section the rebuild did not touch keeps every id: lines restored from the server share
            # server positions, which took 1001:12 (a dash line) to 115
            out.update({(name, x['scenario_id']): x['scenario_id'] for x in old_lines})
            continue
        where = {}
        for x in new_lines:
            for k in sightings(x):
                where[k] = x['scenario_id']
        for x in old_lines:
            hits = {where[k] for k in sightings(x) if k in where}
            out[(name, x['scenario_id'])] = hits.pop() if len(hits) == 1 else None
    return out


def section_name(v):
    if isinstance(v, int):          # 1 -> the prologue; 1048 -> ch001_s1048.json, 2012 -> ch002_s2012.json (2026-11-22:
        return 'ch000_s1.json' if v == 1 else f'ch{v // 1000:03d}_s{v}.json'   # it was ch001_ for every chapter)
    if isinstance(v, str) and re.fullmatch(r'ch\d+_s\d+\.json', v):
        return v
    if isinstance(v, str) and v.isdigit():
        return section_name(int(v))
    return None


def walk(o, sec, m, st):
    if isinstance(o, dict):
        here = section_name(o.get('sec')) or section_name(o.get('section')) or sec
        if 'video' in o and o['video'] is None and 'text' in o:
            st['named by text, left'] += 1          # a 'lines' entry for a line no recording names (manual-overrides.md §2)
            return
        for k in ('sid', 'scenario_id'):
            if isinstance(o.get(k), int) and here:
                new = m.get((here, o[k]), 'unknown')
                if new == 'unknown':
                    st['id not in old data'] += 1
                elif new is None:
                    st['line gone'] += 1
                elif new != o[k]:
                    o[k] = new
                    st['changed'] += 1
                else:
                    st['same'] += 1
        for k, v in o.items():
            walk(v, section_name(k) or here, m, st)
    elif isinstance(o, list):
        for v in o:
            walk(v, sec, m, st)


def main():
    old_dir, new_dir, files = sys.argv[1], sys.argv[2], sys.argv[3:]
    m = id_map(old_dir, new_dir)
    for f in files:
        d = json.load(open(f, encoding='utf-8'))
        st = collections.Counter()
        walk(d, None, m, st)
        json.dump(d, open(f, 'w', encoding='utf-8'), ensure_ascii=False, indent=1 if os.path.getsize(f) > 2e5 else 2)
        print(f'{os.path.basename(f):24s}', dict(st))


if __name__ == '__main__':
    main()
