"""The black fog's state per line (V4, 2026-11-16) -> archive/detect/fog_states.json.

The fog lines (fog.json, written as `playfxstate,adv_ef_black_fog,0` by review_commands.py) were given trigger 0 on every
line, marked "not established". The real client (probe_state, probe_state2, 2026-11-16) says:
  - trigger 0 (state _a): a vignette that builds over about 4 s to about 0.72 of the picture; the centre (card) stays
    as bright as before (centre 160-163 against 163);
  - trigger 1 on a fog already in state 0 (state _b): it closes in over the centre within the line, card included (to
    0.1-0.2), and further trigger-1 lines keep it there; a fresh trigger 1 (no fog yet) does not close: the fog builds as
    state 0, and repeating 1 changes nothing;
  - trigger 2 (_c): the fog lifts.
The recordings' fog lines mostly show the centre dark (0.0-0.4 of the line before the episode), which only state 1 does.

Per fog line, from its own sighting: the centre's grey (x 300-520, y 0.45-0.62 of the panel; median at t + 0.3, 1, 2 s)
against a base with the same composition: the last line before the episode that shows the same card (or no card), from
the same video. ratio < CLOSED -> trigger 1, except on an episode's first line (a fresh trigger 1 does not close; the
first line keeps 0 and the next line's 1 closes it). Without a base for the composition, the nearest base of the video
with another card (confidence low); with none at all, the previous line's state carries (a repeated trigger changes
nothing in the client). After a closed line, the fog counts as open again only at ratio >= OPEN (the client reopens
slowly: 16 -> 38 over a line).
Thresholds come from the client probes, not from the recordings: state 0 leaves the centre at 0.94-1.0, state 1 takes it
under 0.3 within the line; CLOSED = 0.6 sits between them.

usage: fog_states.py
"""
import collections, json, os, statistics

import cv2

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
D = os.path.join(ROOT, 'archive', 'detect')
PANEL_X = 552
CENTRE = (int(0.45 * 1080), int(0.62 * 1080), 300, 520)     # y0, y1, x0, x1 in the panel
AT = (0.3, 1.0, 2.0)
CLOSED = 0.6
OPEN = 0.8             # after a closed line, the centre must be this bright to count as open again (state 0: 0.94-1.0)
BASE_MIN = 15          # a base darker than this (black screen, a fade) is not a base
LOOKBACK = 15          # lines before the episode searched for a base


def centre(caps, video, t):
    cap = caps.setdefault(video, cv2.VideoCapture(os.path.join(ROOT, 'archive', 'recordings', video + '.mp4')))
    vals = []
    for d in AT:
        cap.set(cv2.CAP_PROP_POS_MSEC, (t + d) * 1000)
        ok, f = cap.read()
        if ok:
            y0, y1, x0, x1 = CENTRE
            vals.append(float(cv2.cvtColor(f[y0:y1, PANEL_X + x0:PANEL_X + x1], cv2.COLOR_BGR2GRAY).mean()))
    return statistics.median(vals) if vals else None


def main():
    fog = json.load(open(os.path.join(D, 'fog.json'), encoding='utf-8'))['lines']
    eps = collections.defaultdict(list)
    for k, v in fog.items():
        if v['fog'] and v['scenario_id'] is not None:
            eps[(v['section'], v['episode'])].append((v['scenario_id'], k))
    caps, out, hist = {}, {}, collections.Counter()
    for (sec, ep), items in sorted(eps.items()):
        items.sort()
        lines = {x['scenario_id']: x for x in json.load(open(os.path.join(ROOT, 'archive', 'rebuild', 'annotated', sec),
                                                             encoding='utf-8'))}
        first = items[0][0]
        bases = {}                                  # (video, card) -> (scenario id, grey)
        for s in range(first - 1, first - 1 - LOOKBACK, -1):
            src = (lines.get(s) or {}).get('_src') or {}
            if not src.get('video') or src.get('t') is None:
                continue
            key = (src['video'], src.get('card'))
            if key in bases:
                continue
            g = centre(caps, src['video'], src['t'])
            if g is not None and g >= BASE_MIN:
                bases[key] = (s, round(g, 1))
        prev = None
        for n, (s, lk) in enumerate(items):
            src = lines[s].get('_src') or {}
            g = centre(caps, src['video'], src['t'])
            base, conf = bases.get((src['video'], src.get('card'))), 'medium'
            if not base:                            # the nearest base of this video with another card: weaker
                near = [v for (vid, _), v in bases.items() if vid == src['video']]
                base, conf = (max(near), 'low') if near else (None, None)
            rec = dict(section=sec, scenario_id=s, episode=ep, card=src.get('card'), centre=round(g, 1) if g is not None else None,
                       base=base, first=n == 0, confidence=conf)
            r = g / base[1] if g is not None and base else None
            if r is not None:
                rec['ratio'] = round(r, 2)
            if n == 0:
                state, why = 0, 'first line of the episode: a fresh trigger 1 does not close the fog' + (
                    ' (the centre is already dark here: not reproduced)' if r is not None and r < CLOSED else '')
                hist['first line' + (', dark' if r is not None and r < CLOSED else '')] += 1
            elif r is None:
                state, why = prev, 'no base: the previous line state carries (repeating a trigger changes nothing)'
                hist['carried, no base'] += 1
            elif prev == 1:
                state = 0 if r >= OPEN else 1
                why = (f'centre at {r:.2f}: open again' if state == 0 else
                       f'centre at {r:.2f}: still closed (the client reopens slowly; open needs >= {OPEN})')
                hist[f'state {state}'] += 1
            else:
                state = 1 if r < CLOSED else 0
                why = f'centre at {r:.2f} of the base: ' + ('closed over the centre (state 1)' if state else 'open (state 0)')
                hist[f'state {state}'] += 1
            rec.update(state=state, reason=why)
            prev = state
            out[lk] = rec
    ratios = collections.Counter(min(12, int(r['ratio'] * 10)) / 10 for r in out.values() if 'ratio' in r)
    meta = dict(script='analysis/scripts/fog_states.py', closed=CLOSED, region=CENTRE, at=AT, counts=dict(hist),
                ratio_hist={str(k): v for k, v in sorted(ratios.items())},
                client='probe_state, probe_state2 (archive/client_caps), docs/notes/v4-fog.md')
    json.dump(dict(meta=meta, lines=out), open(os.path.join(D, 'fog_states.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print(json.dumps(meta, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
