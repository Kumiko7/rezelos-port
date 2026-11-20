"""Print override entries for analysis/overrides/lines.json, naming lines the way apply_detections.py finds them.

A line is named by its first sighting (_src video, t) with its scenario_id as a check; the apply looks the sighting up
among every copy of every line, so the entry survives a rebuild that renumbers lines (rekey_ids.py updates the ids).
Paste the printed entry into the file, fill in 'set' or the reason, and run apply_detections.py --relock.

usage: override_stub.py line <section> <id> [field=value ...]        a 'lines' entry ('set' from the fields given)
       override_stub.py link <section> <id> <target id>              a 'links' entry: the FINISH branch goes to target
       override_stub.py drop <section> <id> <target id>              a 'links' entry: remove the branch to target
       override_stub.py remove <section> <id>                         a 'remove' entry: take the line out (a partly typed copy)
       override_stub.py show <section> <id>[-<id>] ...               the lines, their links and sightings
       (section: 1045 or ch001_s1045.json; values: \\n for a newline)

docs/notes/manual-overrides.md is the guide.
"""
import collections, glob, json, os, sys

ANN = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive', 'rebuild', 'annotated')


def load(sec):
    sec = str(sec)
    pat = sec if sec.endswith('.json') else f'ch*_s{sec}.json'
    p = glob.glob(os.path.join(ANN, pat))
    if not p:
        sys.exit(f'no annotated file for {sec}')
    return os.path.basename(p[0]), [x for x in json.load(open(p[0], encoding='utf-8')) if 'scenario_id' in x]


def key(x):
    s = x.get('_src') or {}
    c = (s.get('copies') or [{'video': s.get('video'), 't': s.get('t')}])[0]
    if c.get('t') is None:
        sys.exit(f"line {x['scenario_id']} has no sighting (server line): it cannot be named by an override")
    return {'scenario_id': x['scenario_id'], 'video': c['video'], 't': round(c['t'], 2)}


def nxt(b):
    t = (b.get('transition_list') or [{}])[0]
    return t.get('next_scenario_label') or t.get('next_scenario_id')


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    cmd, sec = sys.argv[1], sys.argv[2]
    name, lines = load(sec)
    by = {x['scenario_id']: x for x in lines}
    if cmd == 'show':
        pred = collections.defaultdict(list)
        for x in lines:
            for b in x['branch_list']:
                if isinstance(nxt(b), int):
                    pred[nxt(b)].append(x['scenario_id'])
        for r in sys.argv[3:]:
            a, _, b = r.partition('-')
            for i in range(int(a), int(b or a) + 1):
                x = by.get(i)
                if not x:
                    continue
                s = x.get('_src') or {}
                print(f"{i:4} scene {s.get('scene')} {s.get('video')} {s.get('t')} {x['msg_character']}: {x['msg_text'][:40]!r}"
                      f" | cast {x['character']!r} | from {pred.get(i)} -> {[nxt(b) for b in x['branch_list']]}"
                      + (f" options {[b.get('msg_quote', '')[:12] for b in x['branch_list']]}" if len(x['branch_list']) > 1 else ''))
        return
    x = by[int(sys.argv[3])]
    e = {'section': name, **key(x)}
    if cmd == 'line':
        e['set'] = {k: v.replace('\\n', '\n') for k, v in (a.split('=', 1) for a in sys.argv[4:])}
    elif cmd == 'remove':
        pass
    elif cmd in ('link', 'drop'):
        e['to' if cmd == 'link' else 'drop'] = key(by[int(sys.argv[4])])
    else:
        sys.exit(__doc__)
    e['reason'] = 'TODO: what the frames / recording show'
    print(json.dumps(e, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
