"""List the places where a section's script ends before its last scene, for scene-link overrides (2026-11-19).

A FINISH before the section's last scene is either
  jump  the route continues in another section: a section in the master data's next list (viewer index.json `next`)
        starts at the following scene (1002 scene 23 -> 1026 ヴィルヘルムVer. at 24). The viewer follows these; leave them.
  end   a FINISH in a scene the master data marks as an END (is_end): a route's own ending (3041's オットーver. scene
        6030 ends that route while 8030 follows it in number) (2026-11-23)
  route end  a FINISH an override marks as reviewed ('links' entry with "finish": true): the route goes on in
        another section, while later scenes of this one belong to another route
  gap   no recording carried the path on: in a 全選択肢 replay the recorder plays reply A, reloads, plays reply B and
        goes on, so A's path stops. It needs a 'links' entry in analysis/overrides/lines.json (the line A rejoins).
For a gap the script names a candidate: the first line on a sibling branch (from the nearest choice) with the same
text as the dead end ("twin": continue after it), and what the recordings showed next. Candidates are hints; read the
lines (override_stub.py show) and decide. Also lists lines nothing reaches.

usage: find_dead_ends.py [--sections 1002,1045] [--all] [--ann <annotated dir>]
       (--all: also FINISH lines in a section's last scene; --ann: another copy, e.g. a backup)
"""
import collections, glob, json, os, re, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
ANN = os.path.join(ROOT, 'archive', 'rebuild', 'annotated')
INDEX = os.path.join(ROOT, 'viewer', 'public', 'data', 'index.json')


def T(b):
    return (b.get('transition_list') or [{}])[0]


def norm(t):
    return re.sub(r'[\s。、！？!?…―「」『』（）()]', '', t or '')


def main():
    args = sys.argv[1:]
    only = set(args[args.index('--sections') + 1].split(',')) if '--sections' in args else None
    every = '--all' in args
    ann = args[args.index('--ann') + 1] if '--ann' in args else ANN
    starts, nexts, end_scenes = {}, {}, {}
    if os.path.exists(INDEX):
        ix = json.load(open(INDEX, encoding='utf-8'))
        for ch in (ix if isinstance(ix, list) else ix.get('story') or ix.get('chapters') or []):
            for s in ch.get('sections', []):
                nums = [c['num'] for c in s.get('scenes', [])]
                starts[s['id']] = min(nums) if nums else None
                nexts[s['id']] = s.get('next') or []
                end_scenes[s['id']] = {c['num'] for c in s.get('scenes', []) if c.get('end')}
    else:
        print('(no viewer index: run viewer/tools/build_data.py; jumps cannot be told from gaps)')
    counts = collections.Counter()
    # lines a 'links' override ends on purpose ("finish": true, a reviewed route end): not gaps (2026-11-20)
    ov = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'overrides', 'lines.json')
    reviewed = {(e['section'], e['scenario_id']) for e in (json.load(open(ov, encoding='utf-8')).get('links', [])
                                                              if os.path.exists(ov) else []) if e.get('finish')}
    for p in sorted(glob.glob(os.path.join(ann, 'ch*_s*.json'))):
        m = re.search(r'_s(\d+)\.json$', p)
        if not m:
            continue
        sec = int(m.group(1))
        if only and str(sec) not in only:
            continue
        a = [x for x in json.load(open(p, encoding='utf-8')) if 'scenario_id' in x]
        if not a or not any(x.get('_src') for x in a):
            continue
        by = {x['scenario_id']: x for x in a}
        scene = lambda x: (x.get('_src') or {}).get('scene')
        last = max((scene(x) for x in a if scene(x) is not None), default=None)
        pred = collections.defaultdict(list)
        for x in a:
            for b in x['branch_list']:
                if T(b).get('next_scenario_label') != 'FINISH':
                    pred[T(b).get('next_scenario_id')].append(x['scenario_id'])
        seen, todo = set(), [a[0]['scenario_id']]
        while todo:
            i = todo.pop()
            if i in seen or i not in by:
                continue
            seen.add(i)
            todo += [T(b).get('next_scenario_id') for b in by[i]['branch_list'] if T(b).get('next_scenario_label') != 'FINISH']
        # every sighting in time order, for "what the recording showed next"
        sights = sorted(((c['video'], c['t'], x['scenario_id']) for x in a for c in ((x.get('_src') or {}).get('copies')
                         or ([{'video': x['_src']['video'], 't': x['_src']['t']}] if (x.get('_src') or {}).get('t') is not None else []))))
        for x in a:
            if x['scenario_id'] not in seen:
                continue
            if not any(T(b).get('next_scenario_label') == 'FINISH' or T(b).get('next_scenario_id') not in by for b in x['branch_list']):
                continue
            s = scene(x)
            if s is None or last is None or (s >= last and not every):
                continue
            jump = [n for n in nexts.get(sec, []) if starts.get(n) == s + 1]
            kind = ('jump' if jump else 'end' if s >= last
                    else 'route end' if (os.path.basename(p), x['scenario_id']) in reviewed else 'gap')
            # in an END scene a FINISH is the route's ending, unless a sibling branch has its twin (a reply the
            # recorder reloaded after: 3041:69); decided below
            in_end = kind == 'gap' and s in end_scenes.get(sec, ())
            counts[kind] += 1
            line = f"{sec}:{x['scenario_id']} scene {s}/{last} {kind}{' -> ' + str(jump) if jump else ''} {x['msg_text'][:24]!r}"
            if kind == 'gap':
                # back to the nearest choice, then a twin on a sibling branch
                i, path = x['scenario_id'], []
                while len(pred.get(i, [])) == 1 and len(path) < 60:
                    i = pred[i][0]
                    path.append(i)
                    if len(by[i]['branch_list']) > 1:
                        break
                twin = None
                if path and len(by[path[-1]]['branch_list']) > 1:
                    for b in by[path[-1]]['branch_list']:
                        j, k = T(b).get('next_scenario_id'), 0
                        while j in by and j != x['scenario_id'] and k < 15 and j not in path:
                            if norm(by[j]['msg_text']) == norm(x['msg_text']):
                                nx = [T(c).get('next_scenario_id') for c in by[j]['branch_list']]
                                twin = (j, nx[0] if nx else None)
                                break
                            nb = [T(c).get('next_scenario_id') for c in by[j]['branch_list'] if T(c).get('next_scenario_label') != 'FINISH']
                            j, k = (nb[0] if nb else None), k + 1
                        if twin:
                            break
                if in_end and not twin:
                    kind = 'end'
                    counts['gap'] -= 1
                    counts['end'] += 1
                    line = line.replace(' gap ', ' end ', 1)
                    print(line)
                    continue
                if twin:
                    line += f' | twin {twin[0]}: link to {twin[1]}'
                me = [k for k, r in enumerate(sights) if r[2] == x['scenario_id']]
                if me:
                    after = sights[me[0] + 1:me[0] + 4]
                    line += ' | recording next: ' + ' '.join(f'{r[2]}' for r in after if r[0] == sights[me[0]][0])
            print(line)
        dead = [x['scenario_id'] for x in a if x['scenario_id'] not in seen]
        if dead:
            counts['unreachable'] += len(dead)
            print(f'{sec}: unreachable {dead[:12]}{" …" if len(dead) > 12 else ""}')
    print(dict(counts))


if __name__ == '__main__':
    main()
