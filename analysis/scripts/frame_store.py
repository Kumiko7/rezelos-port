"""Frame store (F4, 2026-11-17): the recording frames that detection and comparison read, decoded once.

Card detection (detect.js) and the viewer comparison (compare.js) used to seek the 1080p recordings in the browser for
every moment they read. A seek decodes from the previous keyframe (up to 8.3 s, 250 frames, apart in these files), the
'seeked' event can fire before the frame is presented (stale frames), and long runs exhausted file handles. Here every
moment they read is decoded once, in one sequential ffmpeg pass per recording, and kept as a JPEG of the game panel.

Moments, per line of each recording's reference timeline (viewer/public/data/reference/<video>.json, build_data.py):
  start + 1.0 s                        detection (detect.js AT, recording time), comparison of clips
  start + 0.5 / 1.5 / 2.0 s            comparison OFFSETS (the x5 capture: + 0.1 / 0.2 / 0.3 / 0.4 s, its x5 game time)
  max(start, end - 0.15 s)             comparison: the bubble at the end of the line, and the fallback moment
  start + g / speed, g in MOTION_G     motion trajectories (D6, motion_traj.js: game seconds 0.3 .. 3.0; speed 5 only for
                                       the x5 client capture: straightbet played at x1)
A time maps to the frame shown at it: index floor(t * fps + 1e-6) (frame_index; the browser shows the frame whose
interval contains t). A moment that is not in the store is a miss: the viewer seeks the video for it, as before.

Pixels as the browser has them: the frame is scaled to the browser's natural size of the video first (natural_size:
straightbet's recordings carry SAR 405:407, so Chrome stretches them to 1920 x 1085 and the panel crop at y 0..1080
loses the bottom 5 rows), with bilinear scaling and full chroma interpolation; colour from BT.709 limited range to
full-range BT.601 YUV 4:4:4 (JFIF), so the browser's JPEG decode gives the RGB its video decode gives. Checked with
viewer/tools/frame_check.mjs + frame_check.py (browser seek frames against these).

Store: archive/frames/<video>.pack (the JPEGs back to back) and <video>.json
  {video, fps, crop: [x, y, w, h], frames: {"<index>": [offset, length]}}.
Served by the viewer at /frames/<video>?t=<seconds> (vite.config.js); 404 when the frame is not stored.

usage: frame_store.py build [video ...] [--workers N] [--force | --add]    (default: every recording with a reference timeline)
  --add: only the moments the store lacks (lines added since it was built), decoded in short clusters (one seek each, a
         cluster ends where the next frame is more than GAP_ADD frames on) and appended to the pack; the rest is kept
         (2026-11-29: 838 lines added to 120 recordings; a full build decodes every recording again)
       frame_store.py stats
"""
import concurrent.futures, glob, json, math, os, re, shutil, subprocess, sys, tempfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
RECORDINGS = os.path.join(ROOT, 'archive', 'recordings')
REFERENCE = os.path.join(ROOT, 'viewer', 'public', 'data', 'reference')
STORE = os.path.join(ROOT, 'archive', 'frames')
CROP = (552, 0, 814, 1080)                      # the game panel (detect.js / compare.js PANEL)
AT = 1.0
OFFSETS = {'cl_mlong_x5': (0.1, 0.2, 0.3, 0.4)}  # compare.js OFFSETS 0.5..2 divided by the speed factor (SPEEDUP)
OFFSETS_X1 = (0.5, 1.5, 2.0)
END_LEAD = 0.15
MOTION_G = (0.3, 0.55, 0.8, 1.1, 1.4, 1.8, 2.3, 3.0, 3.8, 4.8, 6.0, 7.5)   # motion_traj.js MOTION_G + LATE_G (game s)
QUALITY = 2                                     # ffmpeg mjpeg -q:v (2 = best usable)
CHUNK = 400                                     # frames per ffmpeg call (see build)
GAP_ADD = 300                                   # --add: frames between two moments that still share one decode


def frame_index(t, fps):
    return int(math.floor(t * fps + 1e-6))


def moments(video):
    ref = json.load(open(os.path.join(REFERENCE, video + '.json'), encoding='utf-8'))
    offs = next((o for k, o in OFFSETS.items() if video.startswith(k)), OFFSETS_X1)
    out = set()
    for x in ref['lines']:
        t, end = x['t'], x.get('end', x['t'])
        out.add(t + AT)
        out.update(t + o for o in offs)
        out.add(max(t, end - END_LEAD))
        speed = 5 if video.endswith('_x5') else 1      # (straightbet played at x1: docs/notes/straightbet-speed.md)
        out.update(t + g / speed for g in MOTION_G if t + g / speed <= end)
    return sorted(out)


def probe(path):
    """fps, duration and the frame size the browser gives the video (no ffprobe here)."""
    r = subprocess.run(['ffmpeg', '-hide_banner', '-i', path], capture_output=True, text=True, encoding='utf-8', errors='replace')
    fps = float(re.search(r'(\d+(?:\.\d+)?) fps', r.stderr).group(1))
    h, m, s = re.search(r'Duration: (\d+):(\d+):(\d+(?:\.\d+)?)', r.stderr).groups()
    return fps, int(h) * 3600 + int(m) * 60 + float(s)


def natural_size(path):
    """The size Chrome gives a video with a non-square sample aspect ratio (videoWidth x videoHeight), which is what
    drawImage samples: a ratio under 1 stretches the height (straightbet's normalised recordings, SAR 405:407:
    1920 x 1085), over 1 the width. Measured against browser frames: 0.11-0.15 grey levels from the browser's
    pixels with the stretch, 4-6 without (2026-11-17)."""
    r = subprocess.run(['ffmpeg', '-hide_banner', '-i', path], capture_output=True, text=True, encoding='utf-8', errors='replace')
    w, h = map(int, re.search(r', (\d{2,5})x(\d{2,5})', r.stderr).groups())
    sar = re.search(r'SAR (\d+):(\d+)', r.stderr)
    a, b = map(int, sar.groups()) if sar else (1, 1)
    if a < b:
        return w, round(h * b / a)
    if a > b:
        return round(w * a / b), h
    return w, h


def decode(src, want, fps, nw, nh, tmp, start_number=0):
    """The frames `want` (sorted indices, at most CHUNK, one seek) as JPEGs numbered from start_number in tmp."""
    x, y, w, h = CROP
    first = want[0]
    script = os.path.join(tmp, f'filter{start_number}.txt')
    with open(script, 'w', encoding='ascii') as f:
        terms = '+'.join('eq(n\\,%d)' % (i - first) for i in want)
        f.write(f"select='{terms}',scale={nw}:{nh}:in_color_matrix=bt709:out_color_matrix=bt601:in_range=tv:out_range=pc:"
                f"flags=accurate_rnd+full_chroma_int+full_chroma_inp+bilinear,crop={w}:{h}:{x}:{y},format=yuvj444p")
    subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-ss', f'{(first - 0.5) / fps:.6f}', '-i', src,
                    '-t', f'{(want[-1] - first + 1.5) / fps:.6f}', '-/filter:v', script,
                    '-fps_mode', 'passthrough', '-an', '-c:v', 'mjpeg', '-q:v', str(QUALITY),
                    '-start_number', str(start_number), os.path.join(tmp, '%06d.jpg')], check=True)


def add(video):
    """--add: the moments the store lacks, appended to the pack."""
    src = os.path.join(RECORDINGS, video + '.mp4')
    pack, index = os.path.join(STORE, video + '.pack'), os.path.join(STORE, video + '.json')
    if not os.path.exists(index):
        return build(video)
    have = json.load(open(index, encoding='utf-8'))
    fps = have['fps']
    nw, nh = have.get('natural') or natural_size(src)
    duration = probe(src)[1]
    stored = {int(k) for k in have['frames']}
    miss = sorted({frame_index(t, fps) for t in moments(video) if t < duration} - stored)
    if not miss:
        return video, 'up to date', 0
    groups, cur = [], [miss[0]]
    for i in miss[1:]:
        if i - cur[-1] > GAP_ADD or len(cur) >= CHUNK:
            groups.append(cur)
            cur = []
        cur.append(i)
    groups.append(cur)
    tmp = tempfile.mkdtemp(prefix=f'frames_{video}_')
    try:
        k0, done = 0, []
        for g in groups:
            decode(src, g, fps, nw, nh, tmp, k0)
            got = [os.path.join(tmp, f'{k:06d}.jpg') for k in range(k0, k0 + len(g))]
            ok = [(i, q) for i, q in zip(g, got) if os.path.exists(q)]
            if len(ok) < len(g) and g is not groups[-1]:
                raise RuntimeError(f'{video}: asked for {len(g)} frames at {g[0]}, ffmpeg wrote {len(ok)}')
            done += ok
            k0 += len(g)
        frames, off = dict(have['frames']), os.path.getsize(pack)
        with open(pack, 'ab') as out:
            for i, q in done:
                b = open(q, 'rb').read()
                out.write(b)
                frames[str(i)] = [off, len(b)]
                off += len(b)
        tmpi = index + '.part'
        json.dump(dict(have, frames=frames), open(tmpi, 'w', encoding='utf-8'))
        os.replace(tmpi, index)
        return video, f'{len(done)} frames added in {len(groups)} decodes', len(done)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def build(video, force=False):
    src = os.path.join(RECORDINGS, video + '.mp4')
    pack, index = os.path.join(STORE, video + '.pack'), os.path.join(STORE, video + '.json')
    probed = None
    if not force and os.path.exists(index) and os.path.getmtime(index) >= os.path.getmtime(src):
        # up to date only if it holds every frame the moments want now (they change with the time model: straightbet's
        # moments moved from x5 to x1 game time on 2026-11-20); otherwise the recording is decoded again
        have = json.load(open(index, encoding='utf-8'))
        stored = {int(k) for k in have['frames']}
        if {frame_index(t, have['fps']) for t in moments(video)} <= stored:
            return video, 'up to date', 0
        probed = probe(src)
        if {frame_index(t, probed[0]) for t in moments(video) if t < probed[1]} <= stored:
            return video, 'up to date', 0
    fps, duration = probed or probe(src)
    nw, nh = natural_size(src)
    want = sorted({frame_index(t, fps) for t in moments(video) if t < duration})
    tmp = tempfile.mkdtemp(prefix=f'frames_{video}_')
    try:
        x, y, w, h = CROP
        # in chunks of CHUNK frames: one select expression over a whole recording (3,000+ terms) overflows ffmpeg's
        # expression parser stack (exit 0xC00000FD). Each chunk seeks to half a frame before its first frame (input
        # seeking is exact: the first frame out is the first with pts >= the seek time) and numbers frames from there.
        for c, k0 in enumerate(range(0, len(want), CHUNK)):
            part = want[k0:k0 + CHUNK]
            first = part[0]
            script = os.path.join(tmp, f'filter{c}.txt')
            with open(script, 'w', encoding='ascii') as f:
                terms = '+'.join('eq(n\\,%d)' % (i - first) for i in part)
                f.write(f"select='{terms}',scale={nw}:{nh}:in_color_matrix=bt709:out_color_matrix=bt601:in_range=tv:out_range=pc:"
                        f"flags=accurate_rnd+full_chroma_int+full_chroma_inp+bilinear,crop={w}:{h}:{x}:{y},format=yuvj444p")
            subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-ss', f'{(first - 0.5) / fps:.6f}', '-i', src,
                            '-t', f'{(part[-1] - first + 1.5) / fps:.6f}', '-/filter:v', script,
                            '-fps_mode', 'passthrough', '-an', '-c:v', 'mjpeg', '-q:v', str(QUALITY),
                            '-start_number', str(k0), os.path.join(tmp, '%06d.jpg')], check=True)
        got = sorted(glob.glob(os.path.join(tmp, '*.jpg')))
        # a moment just past the last frame (the header's duration is rounded) comes back missing: only the final
        # chunk may be short, and only by its last frames; anything else is an error
        last = (len(want) - 1) // CHUNK * CHUNK
        if len(got) < len(want) and len(got) >= last and all(os.path.basename(g) == f'{k:06d}.jpg' for k, g in enumerate(got)):
            want = want[:len(got)]
        if len(got) != len(want):
            raise RuntimeError(f'{video}: asked for {len(want)} frames, ffmpeg wrote {len(got)}')
        frames, off = {}, 0
        os.makedirs(STORE, exist_ok=True)
        with open(pack + '.part', 'wb') as out:
            for i, p in zip(want, got):
                b = open(p, 'rb').read()
                out.write(b)
                frames[str(i)] = [off, len(b)]
                off += len(b)
        os.replace(pack + '.part', pack)
        json.dump({'video': video, 'fps': fps, 'natural': [nw, nh], 'crop': list(CROP), 'quality': QUALITY, 'frames': frames},
                  open(index, 'w', encoding='utf-8'))
        return video, f'{len(want)} frames, {off / 1e6:.0f} MB', len(want)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    args = sys.argv[1:]
    if not args or args[0] not in ('build', 'stats'):
        sys.exit(__doc__)
    if args[0] == 'stats':
        n = size = 0
        for p in sorted(glob.glob(os.path.join(STORE, '*.json'))):
            k = len(json.load(open(p, encoding='utf-8'))['frames'])
            s = os.path.getsize(p[:-5] + '.pack')
            n, size = n + k, size + s
            print(f'{os.path.basename(p)[:-5]:24s} {k:6d} frames {s / 1e6:7.0f} MB')
        print(f'total {n} frames, {size / 1e9:.1f} GB')
        return
    workers = int(args[args.index('--workers') + 1]) if '--workers' in args else 3
    force = '--force' in args
    names = [a for i, a in enumerate(args[1:], 1) if not a.startswith('--') and args[i - 1] != '--workers']
    videos = names or sorted(os.path.basename(p)[:-5] for p in glob.glob(os.path.join(REFERENCE, '*.json'))
                             if os.path.exists(os.path.join(RECORDINGS, os.path.basename(p)[:-5] + '.mp4')))
    def one(v):
        try:
            return add(v) if '--add' in args else build(v, force)
        except Exception as e:             # one recording's failure must not stop the others
            return v, f'FAILED: {e}', 0
    total, failed = 0, 0
    with concurrent.futures.ThreadPoolExecutor(workers) as ex:
        for video, what, n in ex.map(one, videos):
            total += n
            failed += what.startswith('FAILED')
            print(f'{video:24s} {what}', flush=True)
    print(f'{len(videos)} recordings, {total} frames written, {failed} failed')
    if not failed:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        __import__('pipeline').stamp('frame store')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
