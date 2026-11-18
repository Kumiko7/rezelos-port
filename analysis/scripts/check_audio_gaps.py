"""Sanity checks and histograms for the D7-gaps detection files (run before using them).

  voice_gaps.json     every unplaced clip has a decision; placed keys resolve to their line (sid and section)
                      in the annotated lines; one clip per line; the line has no story voice; z histogram
  voice_gap_scores    best-line z histogram, and how many clips had no candidate line
  music_gaps.json     verdicts per failing span; on passing spans, how often the data's track is the best
                      track of all 65 (it should be, if the free search can be trusted)
  music_fixes.json    every fix resolves to its line; no line gets two fixes

usage: check_audio_gaps.py          (exit 1 on a failed check)
"""
import collections, glob, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio_cache import ARCHIVE                              # noqa: E402

ANN = os.environ.get('AUDIO_ANN') or os.path.join(ARCHIVE, 'rebuild', 'annotated')


def hist(vals, edges):
    c = collections.Counter()
    for v in vals:
        k = next((f'<{e}' for e in edges if v < e), f'>={edges[-1]}')
        c[k] += 1
    return {k: c[k] for k in [f'<{e}' for e in edges] + [f'>={edges[-1]}'] if c[k]}


def main():
    bad = []
    secs = {int(re.findall(r'_s(\d+)\.json$', p)[0]): json.load(open(p, encoding='utf-8'))
            for p in glob.glob(os.path.join(ANN, 'ch00*_s*[0-9].json'))}
    keyed = {}
    for sec, lines in secs.items():
        for x in lines:
            s = x.get('_src') or {}
            for c in (s.get('copies') or []) + ([{'video': s['video'], 't': s['t']}] if s.get('t') is not None else []):
                keyed[(c['video'], round(float(c['t']), 3))] = (sec, x)
    det = os.path.join(ARCHIVE, 'detect')
    g = json.load(open(os.path.join(det, 'voice_gaps.json'), encoding='utf-8'))
    sc = json.load(open(os.path.join(det, 'voice_gap_scores.json'), encoding='utf-8'))['clips']
    n = len(g['placed']) + len(g['unplaced'])
    print('voice_gaps: decisions', n, 'of', len(sc), 'scored clips;', g['histogram'])
    if n != len(sc) or len({p['clip'] for p in g['placed']} | {u['clip'] for u in g['unplaced']}) != n:
        bad.append('voice_gaps: not one decision per clip')
    lines_taken = collections.Counter()
    for p in g['placed']:
        hit = keyed.get((p['key'][0], round(float(p['key'][1]), 3)))
        if not hit or hit[0] != p['sec'] or hit[1]['scenario_id'] != p['sid']:
            bad.append(f"voice_gaps: {p['clip']} key {p['key']} does not resolve to {p['sec']}/{p['sid']}")
            continue
        if any(v.strip().startswith('advs_') for v in re.split(r'[\n,]', hit[1]['voice'])):
            bad.append(f"voice_gaps: {p['clip']} line {p['sid']} has a story voice already")
        lines_taken[(p['sec'], p['sid'])] += 1
    if any(k > 1 for k in lines_taken.values()):
        bad.append('voice_gaps: two clips on one line')
    print('  placed z', hist([p['z'] for p in g['placed']], [4, 5, 6, 8]), ' dur', hist([p['dur'] for p in g['placed']], [0.3, 0.6, 1.0, 2.0]))
    print('  placed lines carrying a cue now:', sum(1 for p in g['placed'] if p['replaces_cue']))
    best = [c['lines'][0]['z'] for c in sc if c['lines']]
    print('voice_gap_scores: best-line z', hist(best, [2, 3, 4, 5, 6, 8]), ' no candidate line:', sum(1 for c in sc if not c['lines']))
    mg = json.load(open(os.path.join(det, 'music_gaps.json'), encoding='utf-8'))
    print('music_gaps: failing spans by verdict', mg['failing_spans_by_verdict'])
    ok = tot = 0
    for v, rows in mg['spans'].items():
        for r in rows:
            if r['pass'] and r['data_track'] and r.get('data_free'):
                tot += 1
                ok += (r['model_corr'] or 0) >= 0.6 or r['data_free'][0] >= 0.6
    print(f'  passing spans with a track: the data track fits (model or free corr >= 0.6) on {ok} of {tot} ({ok / max(tot, 1):.0%})')
    mf = json.load(open(os.path.join(det, 'music_fixes.json'), encoding='utf-8'))
    seen = collections.Counter()
    for f in mf['fixes']:
        hit = keyed.get((f['key'][0], round(float(f['key'][1]), 3)))
        if not hit or hit[0] != f['sec'] or hit[1]['scenario_id'] != f['sid']:
            bad.append(f"music_fixes: key {f['key']} does not resolve to {f['sec']}/{f['sid']}")
        seen[(f['sec'], f['sid'])] += 1
    if any(k > 1 for k in seen.values()):
        bad.append('music_fixes: two fixes on one line')
    print('music_fixes:', mf['histogram'])
    for b in bad:
        print('FAIL', b)
    print('checks:', 'failed' if bad else 'passed')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
