"""What the matchers decided and left open in a chapter (2026-11-25): counts, the lines to look at, and where a matcher overruled a
weak override (analysis/overrides/lines.json). The lines go to the review stage (review_lines.py) first.

usage: states_report.py <N | 01> [--out file]"""
import collections, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import matcher_lib as ml

arg = sys.argv[1]
files = [f for n in ((0, 1) if arg == '01' else (int(arg),)) for f in ml.chapter_files(n)]
mine = set(files)
T = {k: e for k, e in ml.jload(os.path.join(ml.DETECT, 'card_tags.json'))['lines'].items() if e['section'] in mine}
S = {k: e for k, e in ml.jload(os.path.join(ml.DETECT, 'states.json'))['lines'].items() if e['section'] in mine}
OVL = [e for e in ml.jload(os.path.join(ml.ROOT, 'analysis', 'overrides', 'lines.json'))['lines'] if e['section'] in mine]
OV = {(e['video'], round(e['t'], 2)): e for e in OVL if e.get('video')}
OV_ID = {(e['section'], e['scenario_id']) for e in OVL if not e.get('video') and 'character' in e['set']}     # lines no sighting names
out = []
L = ml.lines(files)
out.append(f'{len(files)} sections, {len(L)} lines that can show a card')
out.append('card   ' + str(dict(collections.Counter(e['how'] + (' nobody' if not e['card'] else '') for e in T.values()))))
out.append('state  ' + str(dict(collections.Counter(e['how'] for e in S.values()))))
no_frame = [l for l in L if l['key'] not in T]
if no_frame:
    out.append(f'{len(no_frame)} lines have no stored frame')
over = collections.Counter()
conflict, unmatched = [], []
for f in files:
    p = os.path.join(ml.ANN, f)
    for x in json.load(open(p, encoding='utf-8')) if os.path.exists(p) else []:
        s = x.get('_src') or {}
        cast = x['character'].strip()
        if cast and not s.get('state') and (f, x['scenario_id']) not in OV_ID and 'character' not in (OV.get((s.get('video'), round(s['t'], 2) if s.get('t') is not None else None)) or {}).get('set', {}):
            # a card the face matcher never ran on: it is the older detectors' (or the build's) and may show nobody
            key = f"{s.get('video')}|{s.get('t')}"
            e = S.get(key)
            why = ('several cards' if '\n' in cast else 'no recording' if not s.get('video')
                   else 'anime picture or still' if (x.get('bg_picture') or '').startswith(('adv_pic_', 'adv_still_'))
                   else f"no face of any card there (matcher tried {e['card']})" if e and e['card'] != cast
                   else 'no matcher reading')
            unmatched.append(f"{f} {x['scenario_id']}  {cast.replace(chr(10), '+')!r} {x['motion']!r}  {why}  {key}  tags {s.get('tags')}")
        if s.get('matched_from'):
            over['lines whose card or motion the matchers changed'] += 1
            key = f"{s.get('video')}|{s.get('t')}"
            if (s.get('video'), round(s['t'], 2) if s.get('t') is not None else None) in OV:
                o = OV[(s.get('video'), round(s['t'], 2))]['set']
                if any(k in o and o[k] != x[k] for k in ('character', 'motion')):
                    conflict.append(f"{f} {x['scenario_id']}  override {o.get('character', '-')!r} {o.get('motion', '-')!r} -> {x['character']!r} {x['motion']!r}"
                                    f"  {s.get('tags')} {s.get('state')}")
out += [f'{v} {k}' for k, v in over.items()]
out.append(f'\n== card not decided ({sum(e["how"] == "open" for e in T.values())})')
out += [f"{e['section']} {e['sid']}  {e['top'][:3]}" for e in T.values() if e['how'] == 'open']
for how in ('review', 'tie', 'empty'):
    R = [e for e in S.values() if e['how'] == how]
    out.append(f'\n== state: {how} ({len(R)})')
    out += [f"{e['section']} {e['sid']}  {e['card']}  {(e.get('body') + '+') if e.get('body') else ''}{e['state']} fit {e['fit']} lead {e['lead']}  {e.get('alts', [])[:3]}" for e in R]
out.append(f'\n== a weak override overruled ({len(conflict)})')
out += conflict
out.append(f'\n== card the matchers never ran on: check by hand ({len(unmatched)})')
out += unmatched
text = '\n'.join(out) + '\n'
if '--out' in sys.argv:
    with open(sys.argv[sys.argv.index('--out') + 1], 'w', encoding='utf-8') as fh:
        fh.write(text)
print('\n'.join(out[:8]))
print(f'weak overrides overruled: {len(conflict)}')
