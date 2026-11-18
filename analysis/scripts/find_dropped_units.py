"""D9: reading units (archive/ocr_units) that no published line has as a sighting.

A unit is a line the OCR read in one recording (start, end, speaker tab, text). The build turns units into lines and
keeps every recording's sighting in _src.copies. A unit inside a recording's story stretch (between its first and last
published sighting) that no line lists is a line the build dropped, unless it is not a line at all.

Each dropped unit is sorted:
  elsewhere   a published line has the same text (normalised, ratio >= 0.8) but not this sighting: the build matched
              it to a line in another place (a repeated line), or folded it into a neighbour
  missing     no published line has its text, and the unit carries a speaker tab the published data uses: the line is
              not in the data
  unnamed     no published line has its text and no known speaker tab: menus, title and location cards, battle
              screens, movie subtitles, narration (narration has no tab, so a dropped narration line lands here)
  short       fewer than MIN_SAMPLES samples (typing frames, a flash between lines)
and gets its neighbours: the published sightings of that recording just before and after it.

usage: find_dropped_units.py   -> archive/detect/dropped_units.json and a histogram
"""
import bisect, collections, difflib, glob, json, os, re

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
ANN = os.path.join(ROOT, 'archive', 'rebuild', 'annotated')
UNITS = os.path.join(ROOT, 'archive', 'ocr_units')
OUT = os.path.join(ROOT, 'archive', 'detect', 'dropped_units.json')
TOL = 0.6               # s: a sighting this close to a unit's start is that unit
MIN_SAMPLES = 6         # a unit shown for less than about 1 s at 6 samples/s is not taken as a line
norm = lambda s: re.sub(r'[\s、。！？!?…―ー〜~「」『』（）()・\-—.,♪☆一]', '', s or '')


def sightings(x):
    s = x.get('_src') or {}
    cs = s.get('copies') or ([{'video': s['video'], 't': s['t']}] if s.get('t') is not None else [])
    return [(c['video'], float(c['t'])) for c in cs]


def main():
    by_video = collections.defaultdict(list)        # video -> sorted [(t, section, scenario_id)]
    texts = collections.defaultdict(list)           # normalised text -> [(section, scenario_id)]
    speakers = set()
    for p in sorted(glob.glob(os.path.join(ANN, 'ch00[01]_s*.json'))):
        if p.endswith('.videos.json'):
            continue
        name = os.path.basename(p)
        for x in json.load(open(p, encoding='utf-8')):
            for v, t in sightings(x):
                by_video[v].append((t, name, x['scenario_id']))
            if norm(x.get('msg_text')):
                texts[norm(x['msg_text'])].append((name, x['scenario_id']))
            if x.get('msg_character'):
                speakers.add(x['msg_character'])
    for v in by_video:
        by_video[v].sort()
    all_texts = list(texts)
    out, hist = [], collections.Counter()
    for v, seen in sorted(by_video.items()):
        p = os.path.join(UNITS, v + '.json')
        if not os.path.exists(p):
            continue
        ts = [s[0] for s in seen]
        for u in json.load(open(p, encoding='utf-8')):
            t = u['start']
            if not (ts[0] - TOL <= t <= ts[-1] + TOL):
                continue                            # outside the story stretch of this recording
            i = bisect.bisect_left(ts, t - TOL)
            if i < len(ts) and abs(ts[i] - t) <= TOL:
                continue                            # a published line has this sighting
            n = norm(u.get('text'))
            if not n or re.fullmatch(r'M[EF]NU|MENU.?', n):
                continue                            # (an empty bubble read as the MENU button: D1's unread lines)
            prev, nxt = (seen[i - 1] if i > 0 else None), (seen[i] if i < len(seen) else None)
            if n in texts:
                where, r = texts[n], 1.0
            else:
                close = difflib.get_close_matches(n, all_texts, n=1, cutoff=0.8)
                where, r = (texts[close[0]], round(difflib.SequenceMatcher(None, n, close[0]).ratio(), 2)) if close else ([], 0)
            kind = ('short' if u.get('samples', 0) < MIN_SAMPLES else 'elsewhere' if where else
                    'missing' if u.get('name') in speakers else 'unnamed')
            hist[kind] += 1
            out.append({'video': v, 'start': t, 'end': u['end'], 'samples': u.get('samples'), 'name': u.get('name', ''),
                        'text': u.get('text', ''), 'kind': kind, 'match': where[:3], 'ratio': r,
                        'prev': prev and {'t': prev[0], 'section': prev[1], 'scenario_id': prev[2]},
                        'next': nxt and {'t': nxt[0], 'section': nxt[1], 'scenario_id': nxt[2]}})
    json.dump({'_doc': __doc__.strip().split('\n')[0], 'units': out}, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('dropped units:', dict(hist))
    same = sum(1 for o in out if o['kind'] != 'short' and o['prev'] and o['next'] and o['prev']['section'] == o['next']['section'])
    print('between two lines of one section:', same)
    print('->', os.path.relpath(OUT, ROOT))


if __name__ == '__main__':
    main()
