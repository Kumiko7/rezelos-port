"""Quiet stretches between music segments that are the music stopped, by their level (D7).

detect_bgm.py marks a quiet stretch 'silent' (the music stopped) only when its windows sit below
-36 dBFS. In the くりあ recordings (story voices off) a stretch without music still has voice cues and
effects, so it is rarely that quiet: apply_bgm then calls it unknown and the data keeps the track
playing (08 kinpaku01: the recording loses it at 1185 s, the data runs it to 1231 s).

Measured on the decode-once cache (audio_cache.py, 64-band log-mel, mean power per 3 s window, median
over the stretch), くりあ 01-08:
- inside detected music segments the median is -1.5 dB at the very lowest (02 heartwarm01), then
  0.4, then 3.8 and up;
- quiet stretches cluster at -5.8 +- 0.2 dB, whether detect_bgm called them silent or not: cues and
  effects alone.
So a stretch at <= STOP_DB is stopped music. Stretches between STOP_DB and the quietest music stay
unknown. Only the くりあ recordings: in the straightbet ones story voices fill the stretch.

Output: archive/detect/bgm_quiet.json  {video: [{"start", "end", "level_db", "stopped"}]}
        (the stretches of bgm_music.json's `quiet`; recordings only, no published value read)
usage: music_stops.py
"""
import json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio_cache import load, FPS, ARCHIVE          # noqa: E402

STOP_DB = -4.0
WIN = 3.0


def main():
    music = json.load(open(os.path.join(ARCHIVE, 'detect', 'bgm_music.json'), encoding='utf-8'))
    out = {}
    for v, m in sorted(music.items()):
        if not v[:2].isdigit():
            continue
        L = load('rec', v)
        if L is None:
            continue
        P = 10 ** (L / 10)
        rows = []
        for q in m['quiet']:
            a, b = q['start'], min(q['end'], len(P) / FPS)
            w = [10 * np.log10(P[int(t * FPS):int((t + WIN) * FPS)].mean() + 1e-12) for t in np.arange(a, b - WIN + 1e-6, WIN)]
            lv = float(np.median(w)) if w else None
            rows.append({'start': q['start'], 'end': q['end'], 'level_db': None if lv is None else round(lv, 2),
                         'stopped': bool(q['silent'] or (lv is not None and lv <= STOP_DB))})
        out[v] = rows
    p = os.path.join(ARCHIVE, 'detect', 'bgm_quiet.json')
    json.dump(out, open(p, 'w', encoding='utf-8'), indent=1)
    n = sum(len(r) for r in out.values())
    s = sum(x['stopped'] for r in out.values() for x in r)
    was = sum(1 for v in out for q in music[v]['quiet'] if q['silent'])
    print(f'quiet stretches {n}: stopped {s} (detect_bgm silent: {was}) -> {p}')


if __name__ == '__main__':
    main()
