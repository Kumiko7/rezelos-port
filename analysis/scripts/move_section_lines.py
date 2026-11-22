"""Move the detection records of lines a rebuild moved from one section to another (2026-11-22: 2012's 使用人の日々,
which the old build had put in 2013 as lines 122-186).

rekey_ids.py and rekey_detections.py translate ids inside one section file: a line that now lives in another section
is "gone" to them and its records stay under the old section with stale ids. This maps each line of the old section
(the backup's annotated copy) through its sightings (video, t) to the line holding them in the new section, then
rewrites every detection file:

  - lists keyed by section file ({"ch002_s2013.json": [records]}: bg, cards, points, motions, ...): a record whose
    scenario_id is a moved line, or whose (video, t) is one of a moved line's sightings, goes to the new section's
    list with the new id;
  - entries naming {section or sec, scenario_id or sid}: section and id rewritten;
  - entries naming a section and a sighting (video, t) only: the section rewritten.

Records of lines that did not move are not touched. Prints what moved per file.

usage: move_section_lines.py <old annotated dir> <new annotated dir> <old section> <new section> <file.json>...
       (sections as ids, e.g. 2013 2012; files rewritten in place: take a backup first)
"""
import collections, json, os, sys


def sightings(x):
    s = x.get('_src') or {}
    if s.get('t') is None:
        return []
    cs = s.get('copies') or [{'video': s['video'], 't': s['t']}]
    return [(c['video'], round(c['t'], 2)) for c in cs] + [(s['video'], round(s['t'], 2))]


def load(d, sid):
    p = os.path.join(d, 'ch%03d_s%d.json' % (sid // 1000, sid))
    return [x for x in json.load(open(p, encoding='utf-8')) if 'scenario_id' in x]


def main():
    old_dir, new_dir, a, b = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    fa, fb = 'ch%03d_s%d.json' % (a // 1000, a), 'ch%03d_s%d.json' % (b // 1000, b)
    new_a = {k for x in load(new_dir, a) for k in sightings(x)}
    where_b = {k: x['scenario_id'] for x in load(new_dir, b) for k in sightings(x)}
    ids, sight = {}, {}                      # old id in a -> new id in b; sighting -> new id in b
    for x in load(old_dir, a):
        ks = sightings(x)
        if any(k in new_a for k in ks):
            continue                         # still in a
        hit = next((where_b[k] for k in ks if k in where_b), None)
        if hit is not None:
            ids[x['scenario_id']] = hit
            for k in ks:
                sight[k] = hit
    print(f'{len(ids)} lines of {fa} now in {fb}')

    def sec_of(v):
        return v if isinstance(v, int) else int(v.split('_s')[1][:-5]) if isinstance(v, str) and v.endswith('.json') else None

    def new_sec(v):
        return b if isinstance(v, int) else fb

    for path in sys.argv[5:]:
        raw = open(path, encoding='utf-8').read()
        d = json.loads(raw)
        rows = raw.splitlines()
        second = rows[1] if len(rows) >= 2 else ''
        indent = (len(second) - len(second.lstrip(' '))) or None      # the file's own indentation (None: one line)
        n = collections.Counter()

        def rec_target(r):
            if isinstance(r.get('scenario_id'), int) and r['scenario_id'] in ids and not (r.get('video') and r.get('t') is not None and (r['video'], round(r['t'], 2)) in new_a):
                return ids[r['scenario_id']]
            if r.get('video') and r.get('t') is not None:
                return sight.get((r['video'], round(r['t'], 2)))
            return None

        def walk(o):
            if isinstance(o, dict):
                # a list keyed by the section file
                if isinstance(o.get(fa), list):
                    keep, move = [], []
                    for r in o[fa]:
                        t = rec_target(r) if isinstance(r, dict) else None
                        if t is None:
                            keep.append(r)
                        else:
                            if 'scenario_id' in r:
                                r['scenario_id'] = t
                            move.append(r)
                    if move:
                        o[fa] = keep
                        o.setdefault(fb, []).extend(move)
                        n['records moved'] += len(move)
                # an entry naming the section
                for sk, ik in (('section', 'scenario_id'), ('sec', 'sid')):
                    if sk in o and sec_of(o[sk]) == a:
                        t = None
                        if isinstance(o.get(ik), int) and o[ik] in ids:
                            t = ids[o[ik]]
                        elif o.get('video') and o.get('t') is not None:
                            t = sight.get((o['video'], round(o['t'], 2)))
                        if t is not None:
                            o[sk] = new_sec(o[sk])
                            if ik in o:
                                o[ik] = t
                            n['entries moved'] += 1
                for v in o.values():
                    walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)

        walk(d)
        if n:
            json.dump(d, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=indent)
        print(f'{os.path.basename(path):28s} {dict(n) or "nothing"}')


if __name__ == '__main__':
    main()
