"""Detect the background music in the recordings (audio fingerprints).

Every ADV track (viewer/public/bgm/*.ogg, decoded from bgm_adv*.acb) is
fingerprinted (audio_fp.py: landmark peak pairs). Each recording is searched in
WIN-second windows every HOP s; a window hears a track when it gets MIN_VOTES
votes at one offset and clearly more than any other track. Consecutive windows of
one track whose position advances with the video (or wraps at the loop) form a
segment. A segment whose first position is under FRESH s is the track starting;
a later one continues a track already playing (after a quiet stretch).

The quiet stretches between segments are measured too: 'silent' when the audio
is near silence (the original recordings have voices off), else 'unheard' (a quiet
track the fingerprints can't hold, or voices and effects only).

Output: archive/detect/bgm_music.json (bg.json is the background detection)
  {video: {"segments": [{"start", "end", "track", "pos" (track time at start),
                         "fresh", "votes"}], "quiet": [{"start", "end", "silent"}]}}

usage: detect_bgm.py [video...]     (default: every recording)
"""
import collections, glob, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio_fp import load, peaks, pairs, SR, HOP   # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
ARCHIVE = os.path.join(ROOT, 'archive')
BGM = os.path.join(ROOT, 'viewer', 'public', 'bgm')
WIN, STEP = 6.0, 3.0
MIN_VOTES = 15
MARGIN = 2.0            # best track's votes / runner-up's
FRESH = 4.0             # s: a window this close to the track's start, mid-run, is a restart
START_WITHIN = 40.0     # s: a run first heard this far into its track started then (t - pos)
JOIN = 15.0             # s: unheard gap one run of a track may span
SILENT_DB = -36         # window RMS below this is silence (the music stopped: 02 1:03-1:36
                        # sits at -40 dB with digital silence; quiet tracks stay above -35)
FPS = SR / HOP


def index():
    table = collections.defaultdict(list)
    names, lengths = [], []
    for k, p in enumerate(sorted(glob.glob(os.path.join(BGM, '*.ogg')))):
        x = load(p)
        names.append(os.path.basename(p)[:-4])
        lengths.append(len(x) / SR)
        for h, t in pairs(peaks(x)):
            table[h].append((k, t))
    return table, names, lengths


def windows(table, x):
    pk = peaks(x)
    pp = np.array(pairs(pk), dtype=np.int64).reshape(-1, 2) if len(pk) else np.zeros((0, 2), np.int64)
    out, t = [], 0.0
    dur = len(x) / SR
    while t + WIN <= dur:
        a, b = int(t * FPS), int((t + WIN) * FPS)
        sel = pp[(pp[:, 1] >= a) & (pp[:, 1] < b)]
        votes = collections.Counter()
        for h, tq in sel:
            for k, tr in table.get(int(h), ()):
                votes[(k, tr - tq)] += 1
        per = {}
        for (k, off), n in votes.items():
            if n > per.get(k, (0, 0))[0]:
                per[k] = (n, off)
        ranked = sorted(per.items(), key=lambda kv: -kv[1][0])
        seg = x[int(t * SR):int((t + WIN) * SR)]
        db = 20 * np.log10(np.sqrt(np.mean(seg ** 2)) + 1e-9)
        if ranked:
            (k, (n, off)), second = ranked[0], (ranked[1][1][0] if len(ranked) > 1 else 0)
            out.append({'t': t, 'track': k, 'pos': (off + a) / FPS, 'votes': n, 'second': second, 'db': db})
        else:
            out.append({'t': t, 'track': None, 'votes': 0, 'second': 0, 'db': db})
        t += STEP
    return out


def segments(ws, names, lengths):
    """Runs of windows hearing one track (gaps up to JOIN s) form a segment. Positions
    only decide where it started: tracks repeat phrases, so a window can match a
    later passage of the same music, but the first window's position, when small,
    dates the start (t - pos: an intro too quiet to hear still started it)."""
    heard = [w for w in ws if w['track'] is not None and w['votes'] >= MIN_VOTES
             and w['votes'] >= MARGIN * max(1, w['second'])]
    runs = []
    for w in heard:
        if runs and runs[-1]['k'] == w['track'] and w['t'] - runs[-1]['end'] <= JOIN:
            r = runs[-1]
            r['end'] = w['t'] + WIN
            r['votes'] = max(r['votes'], w['votes'])
            if w['pos'] < FRESH and w['t'] - r['t0'] > 2 * WIN and w['t'] - r['end_prev'] > WIN:
                r['restarts'].append(round(w['t'] - w['pos'], 2))    # the same track started again
            r['end_prev'] = w['t']
        else:
            runs.append({'k': w['track'], 't0': w['t'], 'pos': w['pos'], 'end': w['t'] + WIN, 'end_prev': w['t'],
                         'votes': w['votes'], 'restarts': []})
    out = []
    for r in runs:
        fresh = r['pos'] < START_WITHIN
        out.append({'start': round(r['t0'] - r['pos'] if fresh else r['t0'], 2), 'end': round(r['end'], 2),
                    'track': names[r['k']], 'pos': round(max(0.0, r['pos']), 2), 'fresh': bool(fresh),
                    'votes': int(r['votes']), 'restarts': r['restarts']})
    # quiet stretches between segments: silence (the music stopped) or just unheard
    quiet = []
    for a, b in zip([{'end': 0.0}] + out, out + [{'start': ws[-1]['t'] + WIN if ws else 0.0}]):
        if b['start'] - a['end'] >= WIN:
            inside = [w for w in ws if a['end'] <= w['t'] and w['t'] + WIN <= b['start']]
            silent = bool(inside) and bool(float(np.median([w['db'] for w in inside])) < SILENT_DB)
            quiet.append({'start': round(a['end'], 2), 'end': round(b['start'], 2), 'silent': silent})
    return out, quiet


def main():
    out_path = os.path.join(ARCHIVE, 'detect', 'bgm_music.json')
    res = json.load(open(out_path, encoding='utf-8')) if os.path.exists(out_path) else {}
    videos = sys.argv[1:] or sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(ARCHIVE, 'recordings', '*.mp4')))
    table, names, lengths = index()
    for v in videos:
        x = load(os.path.join(ARCHIVE, 'recordings', v + '.mp4'))
        segs, quiet = segments(windows(table, x), names, lengths)
        res[v] = {'segments': segs, 'quiet': quiet}
        print(v, len(segs), 'segments,', len(quiet), 'quiet stretches,',
              f"{sum(s['end'] - s['start'] for s in segs) / max(1, len(x) / SR):.0%} with music", flush=True)
    json.dump(res, open(out_path, 'w', encoding='utf-8'), indent=1)


if __name__ == '__main__':
    main()
