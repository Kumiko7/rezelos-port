"""Can the points reachable in our data satisfy the wiki's route conditions? And do our locked options match them?

The bar starts at 0 in every section (checked in points.json: every section's first reading is [0,0,0,0]),
so a condition on "points" is read as the running total of the section up to the locked choice. For each
condition the largest total of the stat along any path from the section's first line to the choice line is
computed three ways: from our stored gain_points, from the wiki's values where the overlay has them (else ours),
and from the larger of the two per option. The bar floors at 0 at every step, which cannot lower a maximum
that only takes positive gains. The path must pass through the lines of the graph (every branch of every
choice, both options' replies included).

usage: check_route_conditions.py <choices_wiki.json> [--json out.json]
"""
import collections, glob, json, os, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
ANN = os.path.join(ROOT, 'archive', 'rebuild', 'annotated')
STATS = ['知力', '勇気', 'ノリ', '魅力']
# condition table from docs/notes/s0-external-sources.md section 2 (page 189100 and the episode pages)
CONDITIONS = [
    dict(name='IF オットー (本編第10話): 引き留める needs 魅力 >= 40', section=1041, line=51, stat=3, need=40),
]
NOT_TESTABLE = [
    'IF ラインハルト (第2章 第7話, ノリ 75): chapter 2, not in our data',
    'IF 監獄王 (新章1 第1話 勇気 15, 2話 勇気 110): new chapter, not in our data',
    'IF クルシュ / IF フェルト / 本編別Ver routes: keys earned in other episodes, no stat threshold on the pages',
]


def load(section):
    return json.load(open(os.path.join(ANN, f'ch001_s{section}.json'), encoding='utf-8'))


def edges(lines, wiki_gain, mode):
    """[(from, to, gain)] for every branch; gain is ours, wiki's (where known) or the larger, by mode."""
    out = []
    for x in lines:
        sid = x['scenario_id']
        for k, b in enumerate(x['branch_list']):
            g = list(b['gain_points'])
            w = wiki_gain.get((sid, k))
            if w is not None and mode in ('wiki', 'max'):
                g = w if mode == 'wiki' else [max(a, c) for a, c in zip(g, w)]
            out.append((sid, b['transition_list'][0]['next_scenario_id'], g))
    return out


def best_to(lines, edge_list, stat):
    """Largest sum of `stat` on a path from any line without predecessor to every line (Bellman-Ford, capped)."""
    ids = {x['scenario_id'] for x in lines}
    preds = {t for _, t, _ in edge_list if t in ids}
    roots = ids - preds
    best = {i: (0 if i in roots else None) for i in ids}
    for _ in range(len(ids) + 1):
        changed = False
        for f, t, g in edge_list:
            if t in ids and best.get(f) is not None and (best[t] is None or best[f] + g[stat] > best[t]):
                best[t] = best[f] + g[stat]
                changed = True
        if not changed:
            return best, False
    return best, True                     # still changing: a positive cycle


def main():
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    overlay = json.load(open(a[0], encoding='utf-8'))['entries']
    by_key = {}
    for k, e in overlay.items():
        by_key[(e['section'], e['scenario_id'])] = e
    res = dict(conditions=[], locked=[], sections={})
    for c in CONDITIONS:
        lines = load(c['section'])
        wiki_gain = {}
        for (sec, sid), e in by_key.items():
            if sec == c['section']:
                for o in e['options']:
                    if o['gain_points'] is not None:
                        wiki_gain[(sid, o['index'])] = o['gain_points']
        row = dict(c)
        for mode in ('ours', 'wiki', 'max'):
            best, cyc = best_to(lines, edges(lines, wiki_gain, mode), c['stat'])
            row[mode] = best.get(c['line'])
            row[mode + '_cycle'] = cyc
        res['conditions'].append(row)
    # largest total of each stat reachable anywhere in each section (to any line), wiki-filled
    for f in sorted(glob.glob(os.path.join(ANN, 'ch001_s*.json'))):
        if f.endswith('videos.json'):
            continue
        sec = int(os.path.basename(f)[7:11])
        lines = json.load(open(f, encoding='utf-8'))
        wiki_gain = {(sid, o['index']): o['gain_points'] for (s, sid), e in by_key.items() if s == sec for o in e['options'] if o['gain_points'] is not None}
        res['sections'][sec] = {mode: [max((v for v in best_to(lines, edges(lines, wiki_gain, mode), st)[0].values() if v is not None), default=0) for st in range(4)]
                                for mode in ('ours', 'wiki', 'max')}
    # locked options in our data
    for f in sorted(glob.glob(os.path.join(ANN, 'ch001_s*.json'))):
        if f.endswith('videos.json'):
            continue
        sec = int(os.path.basename(f)[7:11])
        for x in json.load(open(f, encoding='utf-8')):
            c = (x.get('_src') or {}).get('choice') or {}
            if any(c.get('locked') or []):
                e = by_key.get((sec, x['scenario_id']))
                res['locked'].append(dict(section=sec, sid=x['scenario_id'], labels=c['labels'], locked=c['locked'],
                                          wiki=(e['wiki'] if e else None), wiki_labels=[o['label'] for o in e['options']] if e else None,
                                          next=[b['transition_list'][0]['next_scenario_id'] for b in x['branch_list']], copies=x['_src']['copies']))
    if '--json' in sys.argv:
        json.dump(res, open(sys.argv[sys.argv.index('--json') + 1], 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    for r in res['conditions']:
        print(r['name'], '| need', r['need'], '| reachable: ours', r['ours'], 'wiki', r['wiki'], 'max', r['max'])
    print('sections: largest reachable totals [知力,勇気,ノリ,魅力] (wiki-filled / ours)')
    for sec, v in res['sections'].items():
        print(sec, v['max'], v['ours'])
    for l in res['locked']:
        print('locked', l['section'], l['sid'], l['labels'], l['locked'], l['wiki'])
    for n in NOT_TESTABLE:
        print('not testable:', n)


if __name__ == '__main__':
    main()
