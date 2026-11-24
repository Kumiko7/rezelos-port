"""D7 residual report: does the data's audio timeline explain the recordings? (completion plan 4.6)

Reads archive/detect/audio_residual.json (audio_mix.py run) and judges every line span:

  pass   the mix explains the span: the median |dB| difference between recording and mix over the
         span's 0.25 s x 4-band cells (both clamped at -30 dB; audio_mix.span_stats `mad_db`) is at
         most MAD_MAX. (The power shares `excess` / `deficit` do not separate a right mix from a
         wrong one: with gains fitted by median, half the cells sit under the mix by construction.)
  fail   otherwise; failures are sorted into clusters by what the residual looks like, which say
         what the data is missing

The plan's criterion: pass on >= 95% of the line spans in the くりあ recordings.

Calibration (`audio_report.py control`): the same recordings with every music event swapped for a
wrong track must fail; the thresholds are set where the swapped mix fails and the data's mix passes.

usage: audio_report.py [report.json]            summary, clusters -> archive/detect/audio_residual_summary.json
       audio_report.py control <video>...       wrong-track control (recomputes those mixes)
"""
import collections, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio_cache import ARCHIVE                          # noqa: E402

MAD_MAX = 4.0           # dB: set from the wrong-track control (see `control` and the D7 note)
MIN_SPAN = 0.5          # s: shorter spans are not judged


def judge(r):
    if r['t1'] - r['t0'] < MIN_SPAN:
        return None
    return r['mad_db'] <= MAD_MAX


def cluster(r):
    """what a failing span's residual looks like"""
    if r['signed_db'] < -MAD_MAX:
        if r['level'] < -20:
            return 'mix plays where the recording is silent (music not stopped, or started too early)'
        return 'mix louder than the recording (wrong track or position, wrong effect)'
    if 'bgm' not in r['sources']:
        return 'sound where the data plays no music (music missing, or not stopped yet)'
    if r['signed_db'] > MAD_MAX:
        return 'recording louder than the mix (unmodelled sound over most of the span)'
    return 'partly unexplained (short sounds on top: effects, cues, interface sounds)'


def summary(path):
    res = json.load(open(path, encoding='utf-8'))
    out = {'per_recording': {}, 'clusters': collections.defaultdict(list)}
    tot = collections.Counter()
    for v, r in sorted(res.items()):
        kind = 'sb' if v.startswith(('sb_', 'st_')) else ('kuria' if v[:2].isdigit() else 'other')
        n = ok = 0
        for s in r['spans']:
            j = judge(s)
            if j is None:
                continue
            n += 1
            ok += j
            if not j:
                out['clusters'][cluster(s)].append({'key': s['key'], 'sec': s['sec'], 'sid': s['sid'],
                                                    'mad_db': s['mad_db'], 'signed_db': s['signed_db'],
                                                    'level': s['level'], 'sources': s['sources']})
        tot[kind + '_n'] += n
        tot[kind + '_ok'] += ok
        out['per_recording'][v] = {'spans': n, 'pass': ok, 'share': round(ok / max(n, 1), 3),
                                   'gain': {k: round(g, 4) for k, g in r['gain'].items()}}
    for kind in ('kuria', 'sb'):
        out[kind] = {'spans': tot[kind + '_n'], 'pass': tot[kind + '_ok'],
                     'share': round(tot[kind + '_ok'] / max(tot[kind + '_n'], 1), 4)}
    out['criterion'] = {'kuria_share': out['kuria']['share'], 'needed': 0.95, 'met': out['kuria']['share'] >= 0.95}
    out['thresholds'] = {'mad_db_max': MAD_MAX, 'min_span_s': MIN_SPAN}
    out['clusters'] = {k: {'n': len(v), 'spans': v} for k, v in sorted(out['clusters'].items(), key=lambda kv: -len(kv[1]))}
    p = os.path.join(ARCHIVE, 'detect', 'audio_residual_summary.json')
    json.dump(out, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('くりあ', out['kuria'], ' straightbet', out['sb'])
    for k, v in out['clusters'].items():
        print(f"  {v['n']:5d}  {k}")
    print('criterion (>= 95% of くりあ line spans pass):', 'met' if out['criterion']['met'] else 'not met', '->', p)


def control(videos):
    """swap every music event for a wrong track: the judged share must collapse."""
    import audio_mix as am
    from audio_cache import FPS
    tracks = sorted(am.BGM_LOOPS)
    for v in videos:
        for swap in (False, True):
            tl = am.timeline(v)
            if swap:
                for e in tl['events']:
                    if e['kind'] == 'bgm':
                        e['name'] = tracks[(tracks.index(e['name']) + 7) % len(tracks)] if e['name'] in tracks else tracks[0]
            mx = am.Mix(v, tl=tl)
            mads = []
            for s in tl['spans']:
                st = mx.span_stats(int(s['t0'] * FPS), int(s['t1'] * FPS))
                if st and s['t1'] - s['t0'] >= MIN_SPAN:
                    mads.append(st['mad_db'])
            mads = np.array(mads)
            print(v, 'wrong tracks' if swap else 'data        ', 'mad_db q10/25/50/75/90',
                  np.percentile(mads, [10, 25, 50, 75, 90]).round(1),
                  ' pass at 3/4/5/6 dB:', [round(float((mads <= t).mean()), 3) for t in (3, 4, 5, 6)], flush=True)


if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == 'control':
        control(a[1:])
    else:
        summary(a[0] if a else os.path.join(ARCHIVE, 'detect', 'audio_residual.json'))
