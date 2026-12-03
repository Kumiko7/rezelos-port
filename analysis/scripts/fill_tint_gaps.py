"""Sepia / negative runs with holes (2026-12-03, event chapters 914-915).

detect_tint.py skips flat screens (black, white) and gives up behind wide cards, so a flashback played under
profileset,sepia has holes: 915003 lines 20-121 were tinted on 77 of 102 lines, the others black screens (a caption on
black) and a wide-card line the strips could not grade, all of them inside the same sepia scene. The apply would end the
profile at every hole (`profileset,off` on the line after a run) and restart it after.

A hole of at most MAX_HOLE lines between two lines of the same profile in a section's line order, inside a span where at
least SHARE of the lines are tinted, is filled: an entry in tint.json with `filled: true`. Run after detect_tint.py (which
replaces its chapter's entries) and before the apply; idempotent.

usage: fill_tint_gaps.py <chapter> [chapter...] [--dry]
"""
import glob, json, os, sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
TINT = os.path.join(ROOT, 'archive', 'detect', 'tint.json')
# tinted by the detector, rejected on frames: only the memory CARD is sepia (the father and the child in 915's dream scenes
# are drawn in sepia over a plain room), not the screen, so a scene-wide profileset would tint the room
NOT_TINT = {'ch915_s915009.json': {85}, 'ch915_s915026.json': {36, 42, 43}, 'ch913_s913026.json': {63}, 'ch916_s916006.json': {149, 150}}
MAX_HOLE = 14
SHARE = 0.6


def main():
    args = sys.argv[1:]
    dry = '--dry' in args
    chapters = [int(a) for a in args if a.isdigit()]
    d = json.load(open(TINT, encoding='utf-8'))
    L = d['lines']
    added = 0
    for k in [k for k, v in L.items() if v['scenario_id'] in NOT_TINT.get(v['section'], ())]:
        del L[k]
        print('rejected', k)
    for c in chapters:
        for p in sorted(glob.glob(os.path.join(ROOT, 'archive', 'rebuild', 'annotated', f'ch{c:03d}_s*.json'))):
            sec = os.path.basename(p)
            lines = json.load(open(p, encoding='utf-8'))
            key = [f"{(x.get('_src') or {}).get('video')}|{(x.get('_src') or {}).get('t')}" for x in lines]
            prof = [L[k]['profile'] if k in L and L[k]['scenario_id'] == x['scenario_id'] else None for k, x in zip(key, lines)]
            i, n = 0, len(lines)
            while i < n:
                if prof[i] is None:
                    i += 1
                    continue
                # the run of this profile with holes: extend while the next tinted line of it is within MAX_HOLE
                a, last = i, i
                j = i + 1
                while j < n and j - last <= MAX_HOLE + 1:
                    if prof[j] == prof[a]:
                        last = j
                    j += 1
                span = last - a + 1
                tinted = sum(1 for q in range(a, last + 1) if prof[q] == prof[a])
                if span > tinted and tinted / span >= SHARE:
                    for q in range(a, last + 1):
                        if prof[q] is None and key[q].split('|')[0] != 'None':
                            L[key[q]] = dict(section=sec, scenario_id=lines[q]['scenario_id'], profile=prof[a], filled=True)
                            prof[q] = prof[a]
                            added += 1
                i = last + 1
    print('filled', added, 'lines')
    if not dry:
        json.dump(d, open(TINT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
