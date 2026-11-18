"""Which music plays where the residual says the data's music is wrong (D7 gaps).

For every judged line span of the くりあ recordings (voices off, so music dominates) the recording's
clamped log-mel window (the span, widened to WIN s) is correlated with:

  model   the mixer's music layer for that span (audio_mix.Mix on the published data): the track
          and position the data predicts
  tracks  every BGM track at every position (FFT cross-correlation of z-normalised log spectra,
          looped at loops.json): the best track, its position and correlation, and the runner-up

A span's music verdict:
  right        the model correlates >= GOOD, or the best track is the data's track at the model position
  position     the best track is the data's track, but the model's position is off (a restart or a jump)
  wrong track  another track explains the window better than the data's by MARGIN, at corr >= GOOD
  no music     no track reaches FAINT (silence, or music masked by effects); the data plays one
  unclear      otherwise

The track the fingerprints heard (bgm_music.json segments) and the server's track (_src.data_bg_music)
are listed for each span, so a wrong track can be traced to the step that chose it.

Output: archive/detect/music_gaps.json, keyed by line key (video, t)
usage: music_gaps.py [video...]           (default: the くりあ recordings)
"""
import collections, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audio_mix as am                                      # noqa: E402
from audio_cache import FPS, ARCHIVE, load as cached        # noqa: E402
from audio_report import judge                              # noqa: E402

FLOOR = -60.0
WIN = 8.0               # s: span windows are widened to this (centred on the span start + 1 s)
GOOD, FAINT, MARGIN = 0.6, 0.35, 0.1


def z(A):
    return (A - A.mean(0)) / (A.std(0) + 1e-6)


class Tracks:
    """every BGM track's looped, z-normalised log spectrum, FFT'd once for windows of NW frames"""
    NW = int(WIN * FPS)

    def __init__(self):
        self.T = {}
        n = self.NW
        for name in am.BGM_LOOPS:
            if cached('bgm', name) is None:
                continue
            P, a, b = am.track(name)
            Tdb = np.maximum(10 * np.log10(P + 1e-12), FLOOR)
            L = b + n
            nfft = 1 << int(np.ceil(np.log2(L + n)))
            Tz = z(Tdb[am.track_index(np.arange(L), a, b)])
            self.T[name] = (Tdb, a, b, nfft, np.fft.rfft(Tz, nfft, axis=0))

    def one(self, name, R):
        """(corr, position s) of one track's best position for window R"""
        if name not in self.T:
            return None, None
        Tdb, a, b, nfft, TF = self.T[name]
        n = len(R)
        xc = np.fft.irfft(np.conj(np.fft.rfft(z(R), nfft, axis=0)) * TF, nfft, axis=0).sum(1)[:b]
        cand = [(am._pearson(R, Tdb[am.track_index(np.arange(k, k + n), a, b)]), int(k)) for k in np.argsort(xc)[::-1][:3]]
        c, k = max(cand)
        return round(c, 3), round(k / FPS, 2)

    def best(self, R):
        """[(corr, track, position s)] for a window R of NW frames, best first, one per track"""
        n = len(R)
        Rz = z(R)
        out = []
        cache = {}
        for name, (Tdb, a, b, nfft, TF) in self.T.items():
            if nfft not in cache:
                cache[nfft] = np.conj(np.fft.rfft(Rz, nfft, axis=0))
            xc = np.fft.irfft(cache[nfft] * TF, nfft, axis=0).sum(1)[:b]
            cand = []
            for k in np.argsort(xc)[::-1][:3]:
                S = Tdb[am.track_index(np.arange(k, k + n), a, b)]
                cand.append((am._pearson(R, S), int(k)))
            c, k = max(cand)
            out.append((round(c, 3), name, round(k / FPS, 1)))
        out.sort(reverse=True)
        return out


def segment_at(segs, t):
    for s in segs:
        if s['start'] <= t <= s['end']:
            return s['track']
    return None


def run(videos):
    D = am.load_data()
    bgm = json.load(open(os.path.join(ARCHIVE, 'detect', 'bgm_music.json'), encoding='utf-8'))
    TR = Tracks()
    out, runs_out = {}, {}
    hist = collections.Counter()
    for v in videos:
        mx = am.Mix(v)
        mus = [c for c in mx.layers if c.startswith('bgm_')]
        Mu = sum(mx.layers[c] * mx.gain[c] for c in mus) * mx.eq if mus else np.zeros_like(mx.X)
        if mx.music_curve is not None:
            Mu = Mu * mx.music_curve[:, None]
        segs = (bgm.get(v) or {}).get('segments', [])
        evs = [e for e in mx.placed if e['kind'] == 'bgm' and not e.get('missing')]
        rows = []
        for sp in mx.tl['spans']:
            st = mx.span_stats(int(sp['t0'] * FPS), int(sp['t1'] * FPS))
            if st is None:
                continue
            ok = judge({**sp, **st})
            if ok is None:
                continue
            row = {'key': sp['key'], 'sec': sp['sec'], 'sid': sp['sid'], 't0': sp['t0'], 't1': sp['t1'],
                   'mad_db': st['mad_db'], 'signed_db': st['signed_db'], 'pass': ok}
            a = max(0, min(int((sp['t0'] - 1.0) * FPS), mx.n - Tracks.NW))
            R = np.maximum(mx.Xdb[a:a + Tracks.NW], FLOOR)
            ev = next((e for e in evs if e['f'] <= int(sp['t0'] * FPS) < e['f'] + e['frames']), None)
            data = ev['name'] if ev else None
            row['data_track'] = data
            row['data_event_t'] = ev['t'] if ev else None
            M = Mu[a:a + Tracks.NW]
            row['model_corr'] = round(am._pearson(R, np.maximum(10 * np.log10(M + 1e-12), FLOOR)), 3) if M.max() > 0 else None
            if data:
                c, q = TR.one(data, R)
                row['data_free'] = [c, round(a / FPS - q, 2)]          # corr, implied start (t - position)
            x = D['secs'][sp['sec']][sp['i']]
            row['server_track'] = (x.get('_src') or {}).get('data_bg_music') or None
            fp = segment_at(segs, sp['t0'] + 1.0)
            row['fingerprint_track'] = fp
            if fp and fp != data:
                c, q = TR.one(fp, R)
                row['fp_free'] = [c, round(a / FPS - q, 2)]
            if not ok:
                row['best'] = TR.best(R)[:3]
            rows.append(row)
        out[v] = rows
        # runs of failing spans with one data track (a single passing span inside does not split a run)
        runs, cur, gap = [], [], 0
        for r in rows:
            if not r['pass'] and cur and r['data_track'] == cur[-1]['data_track'] and gap <= 1:
                cur.append(r)
                gap = 0
            elif not r['pass']:
                if cur:
                    runs.append(cur)
                cur, gap = [r], 0
            elif cur:
                gap += 1
                if gap > 1:
                    runs.append(cur)
                    cur, gap = [], 0
        if cur:
            runs.append(cur)
        vr = []
        for run_ in runs:
            vr.append(verdict(run_))
            hist[vr[-1]['verdict']] += len(run_)
        runs_out[v] = vr
        print(v, dict(collections.Counter(r['verdict'] for r in vr for _ in range(r['spans']))), flush=True)
    return out, runs_out, hist


def verdict(run):
    """what a run of failing spans says about the music"""
    data = run[0]['data_track']
    n = len(run)
    need = 1 if n == 1 else 2
    res = {'t0': run[0]['t0'], 't1': run[-1]['t1'], 'spans': n, 'keys': [r['key'] for r in run], 'sec': run[0]['sec'],
           'sids': [r['sid'] for r in run], 'data_track': data, 'data_event_t': run[0]['data_event_t'],
           'model_corr': round(float(np.median([r['model_corr'] or 0 for r in run])), 3),
           'fingerprint_tracks': dict(collections.Counter(r['fingerprint_track'] for r in run)),
           'server_tracks': dict(collections.Counter(r['server_track'] for r in run)),
           'mad_db': round(float(np.median([r['mad_db'] for r in run])), 2)}
    # the data's track at another position: a consistent implied start across spans (a restart or jump)
    df = [(r['data_free'][0], r['data_free'][1]) for r in run if r.get('data_free') and
          r['data_free'][0] >= max(FAINT + 0.05, (r['model_corr'] or 0) + 0.15)]
    if len(df) >= need:
        med = float(np.median([s for _, s in df]))
        agree = [c for c, s in df if abs(s - med) <= 1.0]
        if len(agree) >= need:
            res.update(verdict='data track, other position', start=round(med, 2), corr=round(float(np.median(agree)), 3),
                       support=f'{len(agree)} of {n} spans')
            return res
    # another track: the fingerprints and the spectra agree
    ff = collections.Counter(r['fingerprint_track'] for r in run if r.get('fp_free') and r['fp_free'][0] >= GOOD - 0.1
                             and r['fp_free'][0] >= (r.get('data_free') or [0])[0] + MARGIN)
    if ff and ff.most_common(1)[0][1] >= need:
        t = ff.most_common(1)[0][0]
        rr = [r for r in run if r['fingerprint_track'] == t and r.get('fp_free')]
        res.update(verdict='wrong track', track=t, start=round(float(np.median([r['fp_free'][1] for r in rr])), 2),
                   corr=round(float(np.median([r['fp_free'][0] for r in rr])), 3),
                   support=f'{ff.most_common(1)[0][1]} of {n} spans')
        return res
    quiet = [r for r in run if r.get('best') and r['best'][0][0] < FAINT]
    if data and len(quiet) >= max(need, n // 2):
        res.update(verdict='no music heard (data plays one)', support=f'{len(quiet)} of {n} spans')
        return res
    if not data and any(r['fingerprint_track'] for r in run):
        res.update(verdict='music heard, none in data', track=collections.Counter(
            r['fingerprint_track'] for r in run if r['fingerprint_track']).most_common(1)[0][0])
        return res
    if data and res['model_corr'] >= GOOD:
        res.update(verdict='music right (failure elsewhere)')
        return res
    res.update(verdict='unclear')
    return res


def main():
    vids = sys.argv[1:] or [v for v in sorted(am.load_data()['seen']) if v[:2].isdigit()]
    out, runs, hist = run(vids)
    p = os.path.join(ARCHIVE, 'detect', 'music_gaps.json')
    json.dump({'runs': runs, 'failing_spans_by_verdict': dict(hist), 'spans': out},
              open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    for k, n in sorted(hist.items(), key=lambda kv: -kv[1]):
        print(f'{n:5d}  {k}')
    print('->', p)


if __name__ == '__main__':
    main()
