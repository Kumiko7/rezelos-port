"""Waits around the slot-2 effects (V1 follow-up, 2026-11-16) -> archive/detect/slot2_waits.json.

The client runs command[2] when the typing ends (docs/notes/v1-effects.md). In the x1 recordings (くりあ, auto mode) the slot-2
effects come later, 1-3 s after the typing, with the bubble still up, and their lines last about twice as long as plain lines
(typing + 4.1 s against + 2.2 s). Only a `wait` gives that in the client: `tap` is ruled out (in auto mode it is never released
and the client hides the bubble while it waits: probe_tap, 2026-11-16), and the bubble stays up through the effect. So the data
needs  command[2] = wait,<before><br><effects><br>wait,<after>.

Per line with slot-2 effect entries in commands.json, from its x1 sightings only (speed mode skips waits; the x5 sightings are
tapped through, so their delays are the player's):
  before = median(onset - typing), typing = 0.1 s x characters; onset = the earliest slot-2 effect's start after the key t
  after  = median(T - typing) - before - hold - 0.05 - OVERHEAD, T = the next line's key t - this line's key t, where the next sighting
           in the video is a successor of this line; the client advances 0.05 s after the slot ends (a slot-2 wait replaces the
           auto margin) and OVERHEAD is what plain x1 lines show beyond the client's auto wait (typing + 1.5 s): 2.22 - 1.5;
           hold is what the effect holds by itself (an item cut-in: 3.83 s)
A sighting counts only when the bubble is up just before the onset (body area mean grey >= BUBBLE_MIN); an effect that comes
after the bubble has gone belongs to the next line's start (e.g. 07_ 1565.1 zangeki01 after line 1558.5) and is listed in
'not_on_this_line' for review. Values are rounded to 100 ms; an `after` under 100 ms is not written.

usage: slot2_waits.py
"""
import collections, glob, json, os, re, statistics, sys

import cv2

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
D = os.path.join(ROOT, 'archive', 'detect')
EFFECT_CLASSES = ('playfx_flash', 'playfx_effect', 'playfx_cutin', 'quake')
CHAR_S = 0.1                 # typing, s per character (10 characters/s)
OVERHEAD = 2.22 - 1.5        # plain x1 lines: median (next key - key - typing) 2.22 s (1,460 lines) against the auto wait's 1.5 s
STEP = 0.05                  # the client advances this long after a slot-2 wait
PANEL_X, BODY = 552, (140, 215, 175, 640)
BUBBLE_MIN = 150
AFTER_MAX = 4.0             # a longer remainder is taken to hold something else (choice, clip) and is not written
# what a slot-2 command holds by itself: an item cut-in blocks its in clip (0.833 s) + CutinManager.AUTO_OUT_TIME (3 s)
# (real client, cal_flow F14/F15 and library batch 07, 2026-11-16); the line advances when it ends
HOLD = {'adv_cutin_item': 0.833 + 3.0}


def chars(line):
    return len(re.sub(r'\s', '', line.get('msg_text') or ''))


def grey(video, t, caps):
    cap = caps.setdefault(video, cv2.VideoCapture(os.path.join(ROOT, 'archive', 'recordings', video + '.mp4')))
    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
    ok, f = cap.read()
    if not ok:
        return None
    y0, y1, x0, x1 = BODY
    return float(cv2.cvtColor(f[y0:y1, PANEL_X + x0:PANEL_X + x1], cv2.COLOR_BGR2GRAY).mean())


def onsets(c):
    ev = c['evidence']
    out = [(o['sighting'], o['start']) for o in ev.get('onsets', [])]
    out += [(o['sighting'], o['start']) for o in ev.get('runs', [])]
    out += [(o.get('key'), o['start']) for o in ev.get('sightings', []) if 'start' in o and o.get('key')]
    for e in ev.get('events', []) if isinstance(ev.get('events'), list) else []:
        if isinstance(e, str) and '|' in e:                      # quake events 'video|t' (absolute time)
            out.append((e, None))
    return out


def main():
    lines, succ, seen = {}, {}, collections.defaultdict(list)
    for f in glob.glob(os.path.join(ROOT, 'archive', 'rebuild', 'annotated', 'ch00*_s*.json')):
        if f.endswith('.videos.json'):
            continue
        sec = os.path.basename(f)
        for l in json.load(open(f, encoding='utf-8')):
            lines[(sec, l['scenario_id'])] = l
            succ[(sec, l['scenario_id'])] = {t['next_scenario_id'] for b in l['branch_list'] for t in b['transition_list']}
            s = l.get('_src') or {}
            for c in [s] + [c for c in s.get('copies') or [] if isinstance(c, dict)]:
                if c.get('video') and c.get('t') is not None:
                    seen[c['video']].append((c['t'], sec, l['scenario_id']))
    for v in seen:
        seen[v].sort()
    ov = json.load(open(os.path.join(D, 'commands.json'), encoding='utf-8'))
    caps, out, hist = {}, {}, collections.Counter()
    for lk, e in ov['lines'].items():
        fx = [c for c in e['commands'] if c['apply'] and c['slot'] == 2 and c['class'] in EFFECT_CLASSES]
        if not fx:
            continue
        key = (e['section'], e['scenario_id'])
        line = lines.get(key)
        if not line:
            continue
        typing = CHAR_S * chars(line)
        # the earliest onset per x1 sighting, relative to that sighting's key t
        per = {}
        for c in fx:
            for sk, start in onsets(c):
                if not sk or sk.startswith('sb_') or start is None:
                    continue
                per[sk] = min(per.get(sk, 99), start)
        rec = dict(scenario_id=e['scenario_id'], section=e['section'], commands=[c['command'] for c in fx], chars=chars(line),
                   sightings=[], not_on_this_line=[])
        for sk, start in sorted(per.items()):
            video, t = sk.split('|')[0], float(sk.split('|')[1])
            g = grey(video, t + start - 0.1, caps)
            row = dict(sighting=sk, start=round(start, 3), delay=round(start - typing, 3), bubble=None if g is None else round(g))
            nxt = next(((t2, s2, i2) for t2, s2, i2 in seen[video] if t2 > t + 0.1), None)
            if nxt and nxt[1] == e['section'] and nxt[2] in succ[key]:
                row['T'] = round(nxt[0] - t, 3)
            (rec['sightings'] if g is not None and g >= BUBBLE_MIN and start - typing > 0.2 else rec['not_on_this_line']).append(row)
        if not rec['sightings']:
            hist['no x1 sighting with the bubble up' if per else 'x5 only'] += 1
            if rec['not_on_this_line']:
                out[lk] = rec
            continue
        before = round(statistics.median(r['delay'] for r in rec['sightings']), 1)
        Ts = [r['T'] for r in rec['sightings'] if 'T' in r]
        hold = max((v for k, v in HOLD.items() for c in rec['commands'] if k in c), default=0.0)
        rec['hold_s'] = hold
        after = round(statistics.median(Ts) - typing - before - hold - STEP - OVERHEAD, 1) if Ts else None
        # a held effect: when the bubble is already down as the hold ends, the line ended with it and the rest of T belongs
        # to the next line's start (07_ 1558.5: cut-in up 2.0-5.1 s, bubble gone 5.2 s, next line 9.5 s)
        if hold and after and after > 0:
            ends = []
            for r in rec['sightings']:
                video, t = r['sighting'].split('|')[0], float(r['sighting'].split('|')[1])
                at = min(r['start'] + hold + 0.3, r.get('T', 99) - 0.3)
                g = grey(video, t + at, caps)
                r['bubble_after_hold'] = None if g is None else round(g)
                ends.append(g is not None and g < BUBBLE_MIN)
            if all(ends):
                after = 0.0
                rec['after_note_hold'] = 'bubble down when the hold ends: no wait after'
        rec['before_ms'] = int(before * 1000)
        rec['after_ms'] = int(after * 1000) if after and 0.1 <= after <= AFTER_MAX else 0
        rec['after_note'] = ('measured' if not after or after <= AFTER_MAX else
                             f'{after:.1f} s measured: longer than {AFTER_MAX} s (a choice or clip in the interval?), not written')             if Ts else 'no successor sighting: no wait after'
        out[lk] = rec
        hist['waits written'] += 1
    meta = dict(script='analysis/scripts/slot2_waits.py', overhead=OVERHEAD, step=STEP, bubble_min=BUBBLE_MIN, counts=dict(hist),
                before_hist=collections.Counter(min(30, r['before_ms'] // 500 * 5) / 10 for r in out.values() if 'before_ms' in r),
                after_hist=collections.Counter(min(60, r['after_ms'] // 500 * 5) / 10 for r in out.values() if 'after_ms' in r),
                not_on_this_line=sum(len(r['not_on_this_line']) for r in out.values()))
    meta['before_hist'] = {str(k): v for k, v in sorted(meta['before_hist'].items())}
    meta['after_hist'] = {str(k): v for k, v in sorted(meta['after_hist'].items())}
    json.dump(dict(meta=meta, lines=out), open(os.path.join(D, 'slot2_waits.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps(meta, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
