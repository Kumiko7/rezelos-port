"""Music changes the recordings contradict, and where they belong (D7 gaps; music_gaps.py found them).

apply_detections.apply_bgm walks each recording's lines in time order, originals first, and records a
line's music *change* the first time a recording shows one. A recording that shows the same line with
the track continuing records nothing, so it cannot veto a change straightbet hears there. Straightbet
is tapped through at x5 speed and replays every choice, so the change it hears can land a line or more
early, or on a replay. This finds those lines:

  contradicted  a line whose bg_music / stopbgm (_src.music) an original recording contradicts: it shows
                the line, its music state there equals its state at the line before (no change), and
                that state is not the new one
  moved to      the first later line (in the straightbet recording that heard the change) that no
                original shows with another state, and that has no change of its own
  stop          a run of failing spans (music_gaps.json) where the data plays a track, the spectra hear
                no track (best < 0.35) and the fingerprints hear none either on most spans: candidate
                stopbgm on the run's first line, the track back on the first line after it where the
                fingerprints hear it

Output: archive/detect/music_fixes.json {"fixes": [{sec, sid, key, set: track | "stopbgm" | "", why}], ...}
usage: music_fixes.py [--no-stops]
"""
import collections, glob, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio_cache import ARCHIVE                              # noqa: E402

ANN = os.environ.get('AUDIO_ANN') or os.path.join(ARCHIVE, 'rebuild', 'annotated')
STOP, UNKNOWN = 'stop', None          # apply_detections.STOP: _src.music of a stopped line


def sightings(x):
    s = x.get('_src') or {}
    return s.get('copies') or ([{'video': s['video'], 't': s['t']}] if s.get('t') is not None else [])


def key(x):
    s = x['_src']
    return [s['video'], s['t']]


def main():
    stops = '--no-stops' not in sys.argv
    music = json.load(open(os.path.join(ARCHIVE, 'detect', 'bgm_music.json'), encoding='utf-8'))
    quiet = {(v, q['start']) for v, qs in json.load(open(os.path.join(ARCHIVE, 'detect', 'bgm_quiet.json'),
                                                          encoding='utf-8')).items() for q in qs if q['stopped']}

    def state(v, t):
        segs, qs = music[v]['segments'], music[v]['quiet']
        on = [g for g in segs if g['start'] - 0.5 <= t < g['end']]
        if on:
            return max(on, key=lambda g: g['start'])['track']
        q = next((q for q in qs if q['start'] <= t < q['end']), None)
        return STOP if q and (q['silent'] or (v, q['start']) in quiet) else UNKNOWN

    secs = {int(re.findall(r'_s(\d+)\.json$', p)[0]): json.load(open(p, encoding='utf-8'))
            for p in glob.glob(os.path.join(ANN, 'ch00*_s*[0-9].json'))}
    seen = collections.defaultdict(list)                     # video -> [(t, sec, sid)]
    for sec, lines in secs.items():
        for x in lines:
            for c in sightings(x):
                if c['video'] in music:
                    seen[c['video']].append((c['t'], sec, x['scenario_id']))
    for v in seen:
        seen[v].sort()
    prev_of = {}                                             # (video, t) -> previous sighting's t in that recording
    for v, sl in seen.items():
        for a, b in zip(sl, sl[1:]):
            prev_of[(v, b[0])] = a[0]
    fixes, report = [], []
    for sec, lines in sorted(secs.items()):
        idx = {x['scenario_id']: x for x in lines}
        for x in lines:
            new = (x.get('_src') or {}).get('music')
            if not new:
                continue
            contra = []
            for c in sightings(x):
                v = c['video']
                if v.startswith(('sb_', 'st_')) or v not in music or (v, c['t']) not in prev_of:
                    continue
                st, sp = state(v, c['t'] + 1.0), state(v, prev_of[(v, c['t'])] + 1.0)
                if st is not UNKNOWN and st == sp and st != new:
                    contra.append({'video': v, 't': c['t'], 'state': st})
            if not contra:
                continue
            # where straightbet heard it: follow that recording's lines after this one
            moved = None
            for c in sightings(x):
                v = c['video']
                if not v.startswith(('sb_', 'st_')) or v not in music:
                    continue
                later = [s for s in seen[v] if s[0] > c['t'] and s[1] == sec]
                for t, s_, sid in later:
                    y = idx[sid]
                    if (y.get('_src') or {}).get('music'):
                        break
                    if state(v, t + 1.0) != new:
                        break
                    other = [d for d in sightings(y) if not d['video'].startswith(('sb_', 'st_')) and d['video'] in music
                             and state(d['video'], d['t'] + 1.0) not in (UNKNOWN, new)]
                    if not other:
                        moved = y
                        break
                if moved is not None:
                    break
            fixes.append({'sec': sec, 'sid': x['scenario_id'], 'key': key(x), 'set': '', 'was': new,
                          'why': 'contradicted by ' + ', '.join(f"{d['video']}@{d['t']:.1f} ({(d['state'] or '')[8:]})" for d in contra)})
            if moved is not None:
                fixes.append({'sec': sec, 'sid': moved['scenario_id'], 'key': key(moved), 'set': 'stopbgm' if new == STOP else new, 'was': '',
                              'why': f"moved from line {x['scenario_id']}: the first later line no original contradicts"})
            report.append({'sec': sec, 'sid': x['scenario_id'], 'was': new, 'contra': contra,
                           'moved_to': moved and moved['scenario_id']})
    if stops:
        mg = json.load(open(os.path.join(ARCHIVE, 'detect', 'music_gaps.json'), encoding='utf-8'))
        for v, runs in mg['runs'].items():
            for r in runs:
                if not r['verdict'].startswith('no music heard') or r['spans'] < 2:
                    continue
                fpn = sum(n for k, n in r['fingerprint_tracks'].items() if k in (None, '', 'null'))
                if fpn < r['spans'] / 2:
                    continue                                   # the fingerprints hear the track: not a stop
                # the stop goes on the run's first line where the fingerprints no longer hear any track
                first = next((sp for sp in mg['spans'][v] if r['t0'] - 0.01 <= sp['t0'] < r['t1'] and not sp['pass']
                              and not sp['fingerprint_track']), None)
                sec, sid = (first['sec'], first['sid']) if first else (r['sec'], r['sids'][0])
                x = next(x for x in secs[sec] if x['scenario_id'] == sid)
                fixes.append({'sec': sec, 'sid': sid, 'key': key(x), 'set': 'stopbgm', 'was': '',
                              'why': f"{v}: no track heard on {r['support']} from {r['t0']:.1f} s (fingerprints: none on {fpn})"})
                after = [s for s in seen[v] if s[0] >= r['t1'] - 0.01 and s[1] == sec]
                for t, s_, sid2 in after:
                    st = state(v, t + 1.0)
                    if st and st != STOP:
                        y = next(y for y in secs[sec] if y['scenario_id'] == sid2)
                        if not y['bg_music']:
                            fixes.append({'sec': sec, 'sid': sid2, 'key': key(y), 'set': st, 'was': '',
                                          'why': f'{v}: the track is heard again at {t:.1f} s after the stop'})
                        break
    out = {'fixes': fixes, 'contradicted': report,
           'histogram': dict(collections.Counter(('stop' if f['set'] == 'stopbgm' else 'drop' if not f['set'] else 'set')
                                                 for f in fixes))}
    p = os.path.join(ARCHIVE, 'detect', 'music_fixes.json')
    json.dump(out, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    for f in fixes:
        print(f['sec'], f['sid'], repr(f['set'][8:] if f['set'] != 'stopbgm' else f['set']), 'was', f['was'], '|', f['why'])
    print(out['histogram'], '->', p)


if __name__ == '__main__':
    main()
