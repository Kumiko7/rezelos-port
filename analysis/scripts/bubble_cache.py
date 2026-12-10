"""The speech bubble's text area of a recording, every frame at 15 fps, small and grey (2026-11-29, find_line_gaps.py).

One ffmpeg pass per recording (CUDA decode): the panel's bubble text area (x 100..700, y 100..300 of the 814 x 1080
panel), scaled to 48 x 16 grey. Enough to tell one bubble's text from the next and to see a bubble change, nothing
more. archive/work/bubble/<video>.npy, uint8 [frames, 16, 48]; frame i is at i / 15 s.

usage: bubble_cache.py <video> ... [--workers N] [--force]
"""
import concurrent.futures, os, subprocess, sys
import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
REC = os.path.join(ROOT, 'archive', 'recordings')
OUT = os.path.join(ROOT, 'archive', 'work', 'bubble')
import shutil
FFMPEG = os.environ.get('FFMPEG') or shutil.which('ffmpeg') or 'ffmpeg'
FPS, W, H = 15, 48, 16
PANEL_X = 552
AREA = (100, 100, 600, 200)         # x, y, w, h inside the panel


def path(video):
    return os.path.join(OUT, video + '.npy')


def build(video, force=False):
    p = path(video)
    if os.path.exists(p) and not force:
        return video, 'cached'
    x, y, w, h = AREA
    cmd = [FFMPEG, '-v', 'error', '-hwaccel', 'cuda', '-i', os.path.join(REC, video + '.mp4'),
           '-vf', f'fps={FPS},crop={w}:{h}:{PANEL_X + x}:{y},scale={W}:{H}:flags=area,format=gray', '-f', 'rawvideo', '-']
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0 or not r.stdout:
        return video, 'failed: ' + r.stderr.decode(errors='replace')[-200:]
    a = np.frombuffer(r.stdout, np.uint8).reshape(-1, H, W)
    os.makedirs(OUT, exist_ok=True)
    np.save(p + '.tmp.npy', a)
    os.replace(p + '.tmp.npy', p)
    return video, f'{len(a)} frames'


def load(video):
    p = path(video)
    return np.load(p, mmap_mode='r') if os.path.exists(p) else None


def main():
    args = sys.argv[1:]
    workers = int(args[args.index('--workers') + 1]) if '--workers' in args else 2
    force = '--force' in args
    vids = [a for i, a in enumerate(args) if not a.startswith('--') and (i == 0 or args[i - 1] != '--workers')]
    bad = 0
    with concurrent.futures.ThreadPoolExecutor(workers) as ex:
        for v, msg in ex.map(lambda v: build(v, force), vids):
            if msg.startswith('failed'):
                bad += 1
                print(v, msg, flush=True)
    print(f'{len(vids)} recordings, {bad} failed')


if __name__ == '__main__':
    main()
