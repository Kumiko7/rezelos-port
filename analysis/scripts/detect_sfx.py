"""Find the ADV sound effects in the recordings (audio fingerprints).

The game's ADV effects are one CRI bank, se_adv.acb (244 streams, decoded by
vgmstream into archive/sfx/<cue>.wav). The server data names none (its `se` is
empty on every line), so they are found by sound: every effect is fingerprinted
(audio_fp.py) and each recording searched once, votes counted per (effect, start
frame) over the whole recording, like locate_voices.py. A hit keeps its votes and
`share`, its votes over the effect's own landmark pairs: short effects have few
landmarks, so the share, not the raw votes, says how much of the effect was heard.
Thresholds are set in apply_detections.py, from samples checked by hand.

Each hit is then confirmed independently: the spectral correlation of the effect with
the recording at the hit, against the same effect at BG random places of that
recording. Fingerprint votes alone can't separate weak true hits from chance (of 24
hits checked by hand, 12 were clearly real; the false ones had 6-17 votes), the two
signals together can: `ok` = z >= Z_MIN, or corr >= CORR_MIN and CORR_LIFT above the
background (generic crowd noise has a wide background, so z alone undersells it).

Output: archive/detect/sfx_hits.json = {video: [{effect, t, votes, share, corr, z, ok}]}
usage: detect_sfx.py [video...]
"""
import collections, glob, json, os, random, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio_fp import load, peaks, pairs, SR, HOP   # noqa: E402

ARCHIVE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive')
MIN_VOTES = 4
SEP = 1.0               # s: peaks of one effect closer than this are one hearing
BG = 40                 # random places per (recording, effect) for the background correlation
Z_MIN, CORR_MIN, CORR_LIFT = 3.0, 0.6, 0.3
CMP_S = 3.0             # s of an effect compared
FPS = SR / HOP


def spec(x):
    fr = np.lib.stride_tricks.sliding_window_view(x, 1024)[::256] * np.hanning(1024)
    return np.log(np.abs(np.fft.rfft(fr, axis=1))[:, 4:300] + 1e-4)


def corr(a, b):
    m = min(len(a), len(b))
    a, b = a[:m].ravel(), b[:m].ravel()
    a, b = a - a.mean(), b - b.mean()
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))


def confirm(x, effect_audio, hits):
    """corr / z / ok for each hit of one effect in one recording (see the module doc)."""
    E = spec(effect_audio)
    n = len(effect_audio)
    rng = random.Random(len(x))
    bg = [corr(spec(x[r:r + n]), E) for r in (rng.randrange(0, max(1, len(x) - n)) for _ in range(BG))]
    mu, sd = float(np.mean(bg)), float(np.std(bg)) + 1e-9
    for hit in hits:
        seg = x[int(hit['t'] * SR):int(hit['t'] * SR) + n]
        c = corr(spec(seg), E) if len(seg) == n else -1.0
        hit['corr'], hit['z'] = round(c, 3), round((c - mu) / sd, 2)
        hit['ok'] = bool(hit['z'] >= Z_MIN or (c >= CORR_MIN and c - mu >= CORR_LIFT))


def main():
    out_path = os.path.join(ARCHIVE, 'detect', 'sfx_hits.json')
    res = json.load(open(out_path, encoding='utf-8')) if os.path.exists(out_path) else {}
    table, names, size = collections.defaultdict(list), [], []
    audio = {}
    for k, p in enumerate(sorted(glob.glob(os.path.join(ARCHIVE, 'sfx', '*.wav')))):
        names.append(os.path.basename(p)[:-4])
        a = load(p)
        audio[names[-1]] = a[:int(CMP_S * SR)]
        ps = pairs(peaks(a))
        size.append(max(1, len(ps)))
        for h, t in ps:
            table[h].append((k, t))
    videos = sys.argv[1:] or sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(ARCHIVE, 'recordings', '*.mp4')))
    for v in videos:
        votes = collections.Counter()
        x = load(os.path.join(ARCHIVE, 'recordings', v + '.mp4'))
        for h, tq in pairs(peaks(x)):
            for k, tr in table.get(h, ()):
                votes[(k, int(tq - tr))] += 1
        per = collections.defaultdict(list)
        for (k, start), n in votes.items():
            if n >= MIN_VOTES:
                per[k].append((start, n))
        hits = []
        for k, cand in per.items():
            cand.sort()
            merged = []
            for start, n in cand:
                if merged and start - merged[-1][0] <= SEP * FPS:
                    if n > merged[-1][1]:
                        merged[-1] = [start, n]
                else:
                    merged.append([start, n])
            for start, n in merged:
                hits.append({'effect': names[k], 't': round(start / FPS, 2), 'votes': int(n),
                             'share': round(n / size[k], 3)})
        by_effect = collections.defaultdict(list)
        for hit in hits:
            by_effect[hit['effect']].append(hit)
        for e, hs in by_effect.items():
            if len(audio[e]) >= 2048:
                confirm(x, audio[e], hs)
        res[v] = sorted(hits, key=lambda h: h['t'])
        print(v, len(hits), 'hits,', sum(1 for h in hits if h.get('ok')), 'confirmed;', ', '.join(f"{e} {c}" for e, c in collections.Counter(h['effect'] for h in hits).most_common(5)), flush=True)
    json.dump(res, open(out_path, 'w', encoding='utf-8'), indent=1)


if __name__ == '__main__':
    main()
