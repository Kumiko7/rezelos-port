"""Key-matched field diff of two annotated (or scenario) directories: lines matched by (_src.video, _src.t, scenario_id)
(server_pos for lines without t); counts per field, branch_list split by branch field, _src split by key.

--renumbered (a rebuild that changed the line set, D1 2026-11-16): lines are matched by sighting alone, the ids
(scenario_id, uniq_id, branch/transition uniq_id) are not compared, and transition targets are compared through the
old -> new id map (a target with no counterpart counts as changed). Lines only in one side are counted per section.
usage: diff_fields.py <before dir> <after dir> [--scenario] [--renumbered] [--fields f1,f2]   (--fields: list those lines)"""
import collections, glob, json, os, sys

RENUM = '--renumbered' in sys.argv
IDS = {'scenario_id', 'uniq_id'}


def key(x, scen):
    s = x.get('_src') or {}
    k = (s.get('video'), s.get('t')) if s.get('t') is not None else ('server', tuple(s.get('server_pos') or ()))
    return k if RENUM else k + (x['scenario_id'],)


def main():
    a, b = sys.argv[1], sys.argv[2]
    show = set(sys.argv[sys.argv.index('--fields') + 1].split(',')) if '--fields' in sys.argv else set()
    cnt, lines, missing, gone = collections.Counter(), 0, 0, 0
    per_sec = {}
    for p in sorted(glob.glob(os.path.join(a, 'ch*_s*[0-9].json'))):
        q = os.path.join(b, os.path.basename(p))
        before, after = json.load(open(p, encoding='utf-8')), json.load(open(q, encoding='utf-8'))
        old = {}
        for x in before:
            old.setdefault(key(x, 0), x)
        new_keys = {key(x, 0) for x in after}
        idmap = {}                                           # old scenario id -> new (renumbered)
        if RENUM:
            newid = {}
            for x in after:
                newid.setdefault(key(x, 0), x['scenario_id'])
            idmap = {o['scenario_id']: newid[k] for k, o in old.items() if k in newid}
        add = rem = 0
        for x in after:
            o = old.get(key(x, 0))
            if o is None:
                missing += 1
                add += 1
                continue
            lines += 1
            changed = set()
            for f in set(o) | set(x):
                if f in ('branch_list', '_src') or (RENUM and f in IDS):
                    continue
                if o.get(f) != x.get(f):
                    changed.add(f)
            ob, xb = o.get('branch_list', []), x.get('branch_list', [])
            if len(ob) != len(xb):
                changed.add('branch_list.count')
            for u, v in zip(ob, xb):
                for f in set(u) | set(v):
                    if RENUM and f == 'uniq_id':
                        continue
                    if RENUM and f == 'transition_list':
                        tu = [(idmap.get(t['next_scenario_id'], ('gone', t['next_scenario_id'])), t.get('next_section_id'),
                               t.get('next_scene_id'), t.get('next_scenario_label')) for t in u.get(f) or []]
                        tv = [(t['next_scenario_id'], t.get('next_section_id'), t.get('next_scene_id'),
                               t.get('next_scenario_label')) for t in v.get(f) or []]
                        if tu != tv:
                            changed.add('branch_list.transition_list')
                        continue
                    if u.get(f) != v.get(f):
                        changed.add('branch_list.' + f)
            os_, xs = o.get('_src') or {}, x.get('_src') or {}
            for f in set(os_) | set(xs):
                if f == 'choice':
                    for g in set(os_.get(f) or {}) | set(xs.get(f) or {}):
                        if (os_.get(f) or {}).get(g) != (xs.get(f) or {}).get(g):
                            changed.add('_src.choice.' + g)
                elif os_.get(f) != xs.get(f):
                    changed.add('_src.' + f)
            for f in changed:
                cnt[f] += 1
                if f in show:
                    print(f'  {os.path.basename(p)} {key(x, 0)} {f}: {o.get(f)!r} -> {x.get(f)!r}'[:240])
        rem = sum(1 for k in old if k not in new_keys)
        gone += rem
        if add or rem:
            per_sec[os.path.basename(p)] = (add, rem)
    print('lines compared', lines, 'not in before', missing, 'not in after', gone)
    if RENUM:
        print('per section (added, removed):', per_sec)
    for k, v in sorted(cnt.items()):
        print(f'{k:32s}{v}')


main()
