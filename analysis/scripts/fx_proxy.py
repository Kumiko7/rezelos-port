"""Decode-once proxies of the recordings for the effect matcher (S4/D4, 2026-11-15).

Every fx_library.py scan used to decode all recordings again (20-30 min) to test a change of templates, negatives or
thresholds. A proxy is each recording's panel through the matcher's own resize path, decoded once: detect_fx.FrameStream
(panel crop, 204x270, 30 fps, ffmpeg area scale), then fx_library._small (cv2 INTER_AREA to 51x68, every 2nd frame:
15 fps). Proxy frame k is source frame 2k. Stored losslessly as uint8, one raw file per video plus a JSON sidecar
(shape, source size), and read as a memmap. archive/proxy/ is git-ignored.

  build [--videos ...] [--procs 8]   write the missing / stale proxies
  check <video> [--seconds 120]      the proxy equals FrameStream + _small on that video's first seconds (bitwise)
  list                               proxies and their sizes

usage: fx_proxy.py build | check 01_72eR71cgL-o | list
"""
import argparse, json, os, sys, time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import detect_fx  # noqa: E402

ROOT = detect_fx.ROOT
PROXY = os.path.join(ROOT, 'archive', 'proxy')
TW, TH = 51, 68                               # as fx_library.TW, TH
STEP = 2                                      # 30 fps -> 15 fps (fx_library.STEP)
FPS = detect_fx.FPS / STEP


def _paths(video):
    return os.path.join(PROXY, video + '.u8'), os.path.join(PROXY, video + '.json')


def _resize(f):
    import cv2
    return cv2.resize(f, (TW, TH), interpolation=cv2.INTER_AREA)


def build_one(video):
    import cv2
    cv2.setNumThreads(1)
    src = os.path.join(detect_fx.REC, video + '.mp4')
    raw, side = _paths(video)
    t0 = time.time()
    s = detect_fx.FrameStream(video)
    n = 0
    with open(raw + '.part', 'wb') as fh:
        i = 0
        while True:
            b = s.p.stdout.read(s.fsz)
            if len(b) < s.fsz:
                break
            if i % STEP == 0:
                fh.write(_resize(np.frombuffer(b, np.uint8).reshape(detect_fx.H4, detect_fx.W4, 3)).tobytes())
                n += 1
            i += 1
    s.close()
    os.replace(raw + '.part', raw)
    json.dump({'video': video, 'frames': n, 'source_frames': i, 'shape': [n, TH, TW, 3], 'fps': FPS, 'step': STEP,
               'source': os.path.relpath(src, ROOT), 'source_size': os.path.getsize(src),
               'path': 'detect_fx.FrameStream (crop, 204x270 area) -> cv2.resize INTER_AREA 51x68, frames 0,2,4,..'},
              open(side, 'w', encoding='utf-8'), indent=1)
    return video, n, time.time() - t0


def fresh(video):
    raw, side = _paths(video)
    if not (os.path.exists(raw) and os.path.exists(side)):
        return False
    m = json.load(open(side, encoding='utf-8'))
    return m['source_size'] == os.path.getsize(os.path.join(detect_fx.REC, video + '.mp4'))


class Proxy:
    """A recording's proxy as a memmap. window(start, dur) -> (frames float32 (n, 68, 51, 3), time of the first one):
    the proxy frames whose source frame lies in [round(start*30), round((start+dur)*30)), as FrameStream.window does,
    but always on even source frames (FrameStream + _small took every 2nd frame from wherever the window began)."""

    def __init__(self, video):
        raw, side = _paths(video)
        if not os.path.exists(side):
            sys.exit(f'no proxy for {video}: run fx_proxy.py build --videos {video}')
        m = json.load(open(side, encoding='utf-8'))
        self.video, self.n = video, m['frames']
        self.M = np.memmap(raw, np.uint8, 'r', shape=tuple(m['shape']))

    def window(self, start, dur):
        a, b = max(int(round(start * detect_fx.FPS)), 0), int(round((start + dur) * detect_fx.FPS))
        ka, kb = (a + STEP - 1) // STEP, min((b + STEP - 1) // STEP, self.n)
        return np.asarray(self.M[ka:kb], np.float32), ka * STEP / detect_fx.FPS

    def close(self):
        del self.M


def videos_all():
    return sorted(f[:-4] for f in os.listdir(detect_fx.REC) if f.endswith('.mp4'))


def cmd_build(a):
    import multiprocessing as mp
    os.makedirs(PROXY, exist_ok=True)
    todo = [v for v in (a.videos or videos_all()) if a.force or not fresh(v)]
    # longest first, so the pool ends together
    todo.sort(key=lambda v: -os.path.getsize(os.path.join(detect_fx.REC, v + '.mp4')))
    print(len(todo), 'proxies to build')
    t0 = time.time()
    with mp.Pool(min(a.procs, max(len(todo), 1))) as pool:
        for video, n, dt in pool.imap_unordered(build_one, todo):
            print(f'{video}: {n} frames, {dt:.0f} s  (total {time.time() - t0:.0f} s)', flush=True)


def cmd_check(a):
    """Bitwise: FrameStream + fx_library._small over the first seconds against the proxy."""
    import fx_library
    s = detect_fx.FrameStream(a.video)
    F = s.window(0, a.seconds)
    s.close()
    ref = fx_library._small(F).astype(np.uint8)                       # F[::2] from source frame 0
    P, t0 = Proxy(a.video).window(0, a.seconds)
    n = min(len(ref), len(P))
    d = np.abs(ref[:n].astype(np.int16) - P[:n].astype(np.int16))
    print(f'{a.video}: {n} frames compared (t0 {t0}), max abs difference {int(d.max())}, '
          f'{int((d > 0).sum())} differing values')
    sys.exit(0 if n and n == len(ref) and d.max() == 0 else 1)


def cmd_list(a):
    tot = 0
    for v in videos_all():
        raw, side = _paths(v)
        if os.path.exists(side):
            m = json.load(open(side, encoding='utf-8'))
            tot += os.path.getsize(raw)
            print(f'{v:24s} {m["frames"]:7d} frames  {os.path.getsize(raw) / 1e9:5.2f} GB  {"" if fresh(v) else "STALE"}')
        else:
            print(f'{v:24s} missing')
    print(f'total {tot / 1e9:.2f} GB')


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    b = sub.add_parser('build'); b.add_argument('--videos', nargs='*'); b.add_argument('--procs', type=int, default=8)
    b.add_argument('--force', action='store_true')
    c = sub.add_parser('check'); c.add_argument('video'); c.add_argument('--seconds', type=float, default=120)
    sub.add_parser('list')
    a = ap.parse_args()
    {'build': cmd_build, 'check': cmd_check, 'list': cmd_list}[a.cmd](a)


if __name__ == '__main__':
    main()
