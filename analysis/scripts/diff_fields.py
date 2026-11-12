"""Key-matched field diff of two annotated (or scenario) directories: lines matched by (_src.video, _src.t, scenario_id)
(server_pos for lines without t); counts per field, branch_list split by branch field, _src split by key.
usage: diff_fields.py <before dir> <after dir> [--scenario]"""
import collections, glob, json, os, sys

def key(x, scen):
    s = x.get('_src') or {}
    return (s.get('video'), s.get('t'), x['scenario_id']) if s.get('t') is not None else ('server', tuple(s.get('server_pos') or ()), x['scenario_id'])

def main():
    a, b = sys.argv[1], sys.argv[2]
    cnt, lines, missing = collections.Counter(), 0, 0
    for p in sorted(glob.glob(os.path.join(a, 'ch*_s*[0-9].json'))):
        q = os.path.join(b, os.path.basename(p))
        old = {}
        for x in json.load(open(p, encoding='utf-8')):
            old.setdefault(key(x, 0), x)
        for x in json.load(open(q, encoding='utf-8')):
            o = old.get(key(x, 0))
            if o is None:
                missing += 1
                continue
            lines += 1
            for f in set(o) | set(x):
                if f in ('branch_list', '_src'):
                    continue
                if o.get(f) != x.get(f):
                    cnt[f] += 1
            ob, xb = o.get('branch_list', []), x.get('branch_list', [])
            if len(ob) != len(xb):
                cnt['branch_list.count'] += 1
            for u, v in zip(ob, xb):
                for f in set(u) | set(v):
                    if u.get(f) != v.get(f):
                        cnt['branch_list.' + f] += 1
            os_, xs = o.get('_src') or {}, x.get('_src') or {}
            for f in set(os_) | set(xs):
                if f == 'choice':
                    for g in set(os_.get(f) or {}) | set(xs.get(f) or {}):
                        if (os_.get(f) or {}).get(g) != (xs.get(f) or {}).get(g):
                            cnt['_src.choice.' + g] += 1
                elif os_.get(f) != xs.get(f):
                    cnt['_src.' + f] += 1
    print('lines compared', lines, 'not in before', missing)
    for k, v in sorted(cnt.items()):
        print(f'{k:32s}{v}')

main()
