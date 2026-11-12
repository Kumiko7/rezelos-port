"""Re-key the detection overlays that carry scenario ids after a rebuild renumbered the lines.

apply_detections.py finds bg, cards, points, music and sound effects by the recording time of a line
(_src.video, _src.t, or _src.copies), which survives a rebuild. faces.json is the exception: its reads
are applied by scenario_id (apply_faces); cards.json and bg.json carry ids that only break ties and feed
speaker_families(), which is enough to change a card on a few lines. A rebuild that drops or reorders lines (check_structure.py
c3a, collapsed forks) shifts those ids, so each record's id is translated through the line it named:
old id -> (video, t) of that line in the old annotated copy -> id of the line holding that sighting in
the new one. A record whose line is gone (a removed reload copy) is dropped and listed.

usage: rekey_detections.py <old annotated dir> <new annotated dir> <overlay in> <overlay out>   (faces, cards, bg)
"""
import glob, json, os, sys


def sightings(x):
    s = x.get('_src') or {}
    if s.get('t') is None:                      # an invisible server line: its place in the server file
        return [('server', tuple(s.get('server_pos') or ()))] if s.get('server_pos') else []
    return [(c['video'], round(c['t'], 2)) for c in s.get('copies') or ([{'video': s['video'], 't': s['t']}] if s.get('t') is not None else [])]


def main():
    old_dir, new_dir, src, dst = sys.argv[1:5]
    faces = json.load(open(src, encoding='utf-8'))
    out, dropped, moved, kept = {}, [], 0, 0
    for name, recs in faces.items():
        op, np_ = os.path.join(old_dir, name), os.path.join(new_dir, name)
        if not os.path.exists(op) or not os.path.exists(np_):
            out[name] = recs
            continue
        old = {x['scenario_id']: x for x in json.load(open(op, encoding='utf-8'))}
        by_sight = {}
        for x in json.load(open(np_, encoding='utf-8')):
            for sg in sightings(x):
                by_sight.setdefault(sg, x['scenario_id'])
        out[name] = []
        for r in recs:
            ox = old.get(r['scenario_id'])
            new_id = next((by_sight[sg] for sg in sightings(ox) if sg in by_sight), None) if ox else None
            if new_id is None:
                dropped.append((name, r['scenario_id'], r.get('video'), r.get('t')))
                continue
            moved += new_id != r['scenario_id']
            kept += new_id == r['scenario_id']
            out[name].append(dict(r, scenario_id=new_id))
    json.dump(out, open(dst, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'records: {kept} unchanged, {moved} re-keyed, {len(dropped)} dropped (line removed)')
    for d in dropped:
        print('  dropped', d)


if __name__ == '__main__':
    main()
