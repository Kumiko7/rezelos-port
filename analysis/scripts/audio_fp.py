"""Landmark (peak-pair) audio fingerprints: find BGM tracks and voice clips in recordings.

Feasibility test 2026-11-04 (1014): BGM found with clean offsets and loops in the
original recording; 25 of 33 voice clips found in the straightbet one (the original
recordings have voices off).

index:  fp.py index <out.npz> <audio>...      (BGM tracks / voice clips)
query:  fp.py query <index.npz> <recording> <t0> <t1> [win] [hop]
"""
import subprocess, sys, os, collections
import numpy as np
from scipy.ndimage import maximum_filter

import shutil
FFMPEG = os.environ.get('FFMPEG') or shutil.which('ffmpeg') or 'ffmpeg'
SR, N, HOP = 11025, 1024, 256          # ~43 frames/s
FAN, DT = 8, 48                        # pairs per anchor, max frame gap


def load(path, t0=None, t1=None):
    cmd = [FFMPEG, '-v', 'error']
    if t0 is not None:
        cmd += ['-ss', str(t0), '-t', str(t1 - t0)]
    cmd += ['-i', path, '-ac', '1', '-ar', str(SR), '-f', 's16le', '-']
    return np.frombuffer(subprocess.run(cmd, capture_output=True).stdout, np.int16).astype(np.float32) / 32768


def peaks(x):
    if len(x) < N:
        return np.zeros((0, 2), int)
    fr = np.lib.stride_tricks.sliding_window_view(x, N)[::HOP] * np.hanning(N)
    S = np.log(np.abs(np.fft.rfft(fr, axis=1))[:, 8:400] + 1e-6)          # ~90 Hz - 4.3 kHz
    S -= S.mean(0)
    loc = (S == maximum_filter(S, size=(15, 21))) & (S > np.percentile(S, 92))
    t, f = np.nonzero(loc)
    return np.stack([t, f], 1)


def pairs(pk):
    out = []
    pk = pk[np.argsort(pk[:, 0])]
    for i, (t, f) in enumerate(pk):
        n = 0
        for t2, f2 in pk[i + 1:]:
            d = t2 - t
            if d == 0:
                continue
            if d > DT or n >= FAN:
                break
            out.append(((f * 400 + f2) * 64 + d, t))
            n += 1
    return out


def index(out, paths):
    table = collections.defaultdict(list)
    names = []
    for k, p in enumerate(paths):
        names.append(os.path.splitext(os.path.basename(p))[0])
        for h, t in pairs(peaks(load(p))):
            table[h].append((k, t))
    keys = np.array(list(table), np.int64)
    vals = [np.array(v, np.int32) for v in table.values()]
    np.savez(out, keys=keys, starts=np.cumsum([0] + [len(v) for v in vals]), vals=np.concatenate(vals), names=names)


def query(ix, rec, t0, t1, win=6.0, hop=3.0):
    z = np.load(ix)
    lut = {int(k): i for i, k in enumerate(z['keys'])}
    starts, vals, names = z['starts'], z['vals'], z['names']
    x = load(rec, t0, t1)
    pk = peaks(x)
    fps = SR / HOP
    t = 0.0
    while t + win <= (t1 - t0):
        sel = pk[(pk[:, 0] >= t * fps) & (pk[:, 0] < (t + win) * fps)]
        votes = collections.Counter()
        for h, tq in pairs(sel):
            i = lut.get(h)
            if i is None:
                continue
            for k, tr in vals[starts[i]:starts[i + 1]]:
                votes[(k, int(tr - tq))] += 1
        best = votes.most_common(2)
        if best:
            (k, off), n = best[0]
            n2 = best[1][1] if len(best) > 1 else 0
            print(f"{t0 + t:8.1f}  {names[k]:40s} at {(off + t * fps) / fps:7.1f}s  votes {n:4d}  next {n2}")
        else:
            print(f"{t0 + t:8.1f}  -")
        t += hop


if __name__ == '__main__':
    if sys.argv[1] == 'index':
        index(sys.argv[2], sys.argv[3:])
    else:
        a = sys.argv
        query(a[2], a[3], float(a[4]), float(a[5]), *(float(v) for v in a[6:8]))
