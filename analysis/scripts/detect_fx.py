"""D4 playfx: events as residuals, clusters, prefab matching.

Stages (CPU only):
  events   per line sighting, decode the window around its key t (2 s before to 5 s after, 30 fps, panel at 1/4
           scale), build the line's steady appearance (median of the settled frames, text bubble / points bar /
           buttons masked) and the previous line's, and report the frames that look like neither: the residual.
           A run of such frames is an event. Per event: start / end / duration relative to t, area profile,
           colour histogram, spatial layout, a strip of frames (scratch). -> archive/detect/fx_events.json
  report   histograms of the event measures and of the controls (black-fog lines, plain card-change lines)
  cluster  k-means over the event features -> archive/detect/fx_clusters.json, contact sheets (12 members)
  match    per cluster: best / second-best prefab by texture + duration + colour + layering
  See docs/notes/d4-effects.md.

usage: detect_fx.py events [--procs 8] [--videos a,b] | report | cluster [--k N] | sheets | match | all
"""
import argparse, collections, glob, json, os, subprocess, sys, time
import cv2
import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
REC = os.path.join(ROOT, 'archive', 'recordings')
REC_SB = os.path.join(ROOT, 'archive', 'recordings_sb')
ANN = os.path.join(ROOT, 'archive', 'rebuild', 'annotated')
DETECT = os.path.join(ROOT, 'archive', 'detect')
SURVEY = os.path.join(DETECT, 'events_survey.json')
OUT_EVENTS = os.path.join(DETECT, 'fx_events.json')
OUT_CLUSTERS = os.path.join(DETECT, 'fx_clusters.json')
SCRATCH = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive', 'work', 'fx'))   # 2026-11-20: was an old session's temp folder; archive/work is git-ignored and kept
STRIPS = os.path.join(SCRATCH, 'strips')
SHEETS = os.path.join(SCRATCH, 'sheets')
import shutil
FFMPEG = os.environ.get('FFMPEG') or shutil.which('ffmpeg') or 'ffmpeg'

PX, PW, PH = 552, 814, 1080
W4, H4 = 204, 270
FPS = 30.0
PRE, BODY_CAP, TAIL = 1.5, 8.0, 0.3

# masks at 1/4 scale: points bar, text bubble, the buttons under y=240
V = np.ones((H4, W4), bool)
V[0:20, 20:185] = False          # points bar (x 80..740, y 0..80)
V[20:58, 30:180] = False         # text bubble (x 120..720, y 80..232)
V[240:, :] = False               # bottom buttons / speed / menu
R_TXT = (34, 54, 44, 160)

DIFF_T = 36                      # max-channel difference that counts as "changed"
AREA_T = 0.02                    # share of valid pixels changed for a frame to be unexplained
MIN_RUN, GAP = 2, 5              # frames
GRID = (6, 8)                    # columns, rows of the layout feature
HUES = 12


def skey(v, t):
    return f'{v}|{t:.3f}'


def decode(video, start, dur, family):
    """Frames [start, start+dur) at 30 fps, panel at 1/4 scale, BGR (n, 270, 204, 3)."""
    path = os.path.join(REC, video + '.mp4')
    vf = f'crop={PW}:{PH}:{PX}:0,scale={W4}:{H4}:flags=area'
    cmd = [FFMPEG, '-v', 'error', '-ss', f'{max(start, 0):.3f}', '-i', path, '-t', f'{dur:.3f}', '-vf', vf, '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-']
    raw = subprocess.run(cmd, stdout=subprocess.PIPE).stdout
    fsz = W4 * H4 * 3
    n = len(raw) // fsz
    return np.frombuffer(raw[:n * fsz], np.uint8).reshape(n, H4, W4, 3)


class FrameStream:
    """One sequential ffmpeg decode of a recording (panel at 1/4 scale, 30 fps) with a rolling buffer; windows must be requested in
    non-decreasing order. Seeking per window cost far more than decoding the whole recording once."""

    def __init__(self, video):
        cmd = [FFMPEG, '-v', 'error', '-threads', '2', '-i', os.path.join(REC, video + '.mp4'), '-vf', f'crop={PW}:{PH}:{PX}:0,scale={W4}:{H4}:flags=area',
               '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-']
        self.p = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=W4 * H4 * 3 * 64)
        self.fsz = W4 * H4 * 3
        self.start, self.buf, self.next, self.eof = 0, collections.deque(), 0, False

    def window(self, start, dur):
        a, b = max(int(round(start * FPS)), 0), int(round((start + dur) * FPS))
        while self.buf and self.start < a:
            self.buf.popleft()
            self.start += 1
        if not self.buf:
            self.start = max(self.start, a)
        while self.next < b and not self.eof:
            raw = self.p.stdout.read(self.fsz)
            if len(raw) < self.fsz:
                self.eof = True
                break
            if self.next >= a:
                if not self.buf:
                    self.start = self.next
                self.buf.append(np.frombuffer(raw, np.uint8).reshape(H4, W4, 3))
            self.next += 1
        lo = max(a - self.start, 0)
        frames = list(self.buf)[lo:lo + (b - a)]
        return np.stack(frames) if frames else np.zeros((0, H4, W4, 3), np.uint8)

    def close(self):
        self.p.kill()


def settle_frames(n0, t, dur, w0):
    """Index range (a, b) of the frames of a window that show the settled line."""
    body = min(dur if dur else BODY_CAP, BODY_CAP)
    a = t + max(1.2, 0.4 * body)
    b = t + body - 0.05
    if b - a < 0.5:                            # fast lines (x5): the second half of the interval
        a = t + 0.5 * body
        b = t + body - 0.03
    return int(round((a - w0) * FPS)), int(round((b - w0) * FPS))


def steady_of(F, a, b):
    a, b = max(a, 0), min(b, len(F))
    if b - a < 3:
        a, b = max(len(F) - 4, 0), len(F)
    if b - a < 1:
        return None
    return np.median(F[a:b], axis=0).astype(np.int16)


def area(F, M8):
    """Per-frame share of valid pixels whose max-channel difference to M8 (uint8) exceeds DIFF_T."""
    n = len(F)
    R = cv2.absdiff(F.reshape(n * H4, W4, 3), np.tile(M8, (n, 1, 1))).reshape(n, H4, W4, 3).max(3)
    return ((R > DIFF_T) & V[None]).reshape(n, -1).sum(1) / float(V.sum())


def diffs(F, M):
    """Signed differences and the changed mask of frames F to the reference(s) M (broadcast)."""
    D = F.astype(np.int16) - M
    return D, (np.abs(D).max(3) > DIFF_T) & V[None]


def hue_hist(F, sel):
    """Hue histogram (HUES bins, saturation-weighted) of the pixels in sel (bool (h, w))."""
    if not sel.any():
        return [0.0] * HUES
    px = F[sel].reshape(-1, 1, 3)
    hsv = cv2.cvtColor(px, cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(np.float32)
    w = (hsv[:, 1] / 255.0) * (hsv[:, 2] / 255.0)
    h = np.minimum((hsv[:, 0] / 180.0 * HUES).astype(int), HUES - 1)
    hist = np.bincount(h, weights=w, minlength=HUES)
    return [round(float(x), 4) for x in hist / max(hist.sum(), 1e-6)]


def txt_energy(F):
    g = F[:, R_TXT[0]:R_TXT[1], R_TXT[2]:R_TXT[3]].mean(3).astype(np.float32)
    return np.array([np.abs(x - cv2.blur(x, (5, 5))).mean() for x in g])


def event_features(F, D, ch, p, best_ref_p, i0, i1, w0, t):
    """Features of the unexplained run F[i0:i1]."""
    n = i1 - i0
    seg = slice(i0, i1)
    pk = i0 + int(np.argmax(p[seg]))
    # the frames around the peak carry the layout / colour
    lo, hi = max(i0, pk - 1), min(i1, pk + 2)
    chm = ch[lo:hi].mean(0)                                            # (h, w) share of the frames that changed
    layout = cv2.resize(chm.astype(np.float32), GRID, interpolation=cv2.INTER_AREA).reshape(-1)
    lum = D[seg].mean(3)
    chg = ch[seg]
    bright = chg & (lum > 0)
    dark = chg & (lum < 0)
    nchg = max(int(chg.sum()), 1)
    fr = F[pk]
    selp = ch[pk]
    brightp = selp & (D[pk].mean(2) > 0)
    white = brightp & (fr.min(2) > 200)
    hh = hue_hist(fr, brightp & (fr.max(2) > 90))
    ys, xs = np.nonzero(selp)
    prof = np.interp(np.linspace(0, n - 1, 12), np.arange(n), p[seg] / max(p[pk], 1e-6)) if n > 1 else np.ones(12)
    meanrgb = fr[brightp].mean(0)[::-1].round(0).tolist() if brightp.any() else None
    return {
        'start': round((w0 + i0 / FPS) - t, 3), 'end': round((w0 + i1 / FPS) - t, 3), 'dur': round(n / FPS, 3), 'peak_t': round((w0 + pk / FPS) - t, 3),
        'area_peak': round(float(p[pk]), 4), 'area_mean': round(float(p[seg].mean()), 4),
        'ref_p': round(float(best_ref_p[pk]), 4),
        'bright': round(float(bright.sum() / nchg), 3), 'dark': round(float(dark.sum() / nchg), 3),
        'white': round(float(white.sum() / max(brightp.sum(), 1)), 3),
        'hue': hh, 'rgb': meanrgb,
        'layout': [round(float(x), 3) for x in layout],
        'cx': round(float(xs.mean() / W4), 3) if len(xs) else None, 'cy': round(float(ys.mean() / H4), 3) if len(ys) else None,
        'bbox': [round(float(xs.min() / W4), 3), round(float(ys.min() / H4), 3), round(float(xs.max() / W4), 3), round(float(ys.max() / H4), 3)] if len(xs) else None,
        'profile': [round(float(x), 3) for x in prof],
        'pk': pk,
    }


def save_strip(F, i0, i1, pk, path):
    n = i1 - i0
    idx = sorted(set([i0, i0 + n // 3, i0 + (2 * n) // 3, pk, i1 - 1]))[:5]
    if len(idx) < 5:
        idx = (idx + [idx[-1]] * 5)[:5]
    img = np.hstack([F[k] for k in idx])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    cv2.imwrite(path, img, [cv2.IMWRITE_JPEG_QUALITY, 82])


def process_video(job):
    cv2.setNumThreads(1)
    video, sights = job['video'], job['sights']
    fam = 'k' if video[:2].isdigit() else 'sb'
    t0 = time.time()
    out = {}
    stream = FrameStream(video)
    prev = None                                              # (t, steady)
    ts = sorted(sights)
    for k, t in enumerate(ts):
        s = sights[t]
        key = skey(video, t)
        if s.get('movie') or (s.get('nonadv_body') or 0) > 0.3 or s.get('dur') is None and False:
            out[key] = {'skipped': 'movie' if s.get('movie') else 'nonadv'}
            prev = None
            continue
        if k % 100 == 0:
            print(f'  {video} {k}/{len(ts)} {time.time() - t0:.0f}s', flush=True)
        t_prev = ts[k - 1] if k else None
        dur = s.get('dur')
        w0 = max(t - PRE, t_prev if t_prev is not None else 0.0, 0.0)
        body = min(dur if dur else BODY_CAP, BODY_CAP)
        w1 = t + body + TAIL
        F = stream.window(w0, w1 - w0)
        if len(F) < 10:
            out[key] = {'skipped': 'short'}
            continue
        a, b = settle_frames(len(F), t, dur, w0)
        M = steady_of(F, a, b)
        if M is None:
            out[key] = {'skipped': 'nosteady'}
            continue
        M8 = np.clip(M, 0, 255).astype(np.uint8)
        pc = area(F, M8)
        use_prev = prev is not None and t_prev is not None and t - prev[0] < 25
        if use_prev:
            pp = area(F, prev[1].astype(np.uint8))
        else:
            pp = np.full(len(F), 9.0)
        unexpl = (pc > AREA_T) & (pp > AREA_T)
        # a frame is only explained by the previous line while that line was still showing: never after t + 1 s
        # settled frames are unexplained by construction only if they differ; keep as is
        runs, i = [], 0
        while i < len(unexpl):
            if unexpl[i]:
                j = i
                last = i
                while j < len(unexpl) and (unexpl[j] or j - last <= GAP):
                    if unexpl[j]:
                        last = j
                    j += 1
                runs.append((i, last + 1))
                i = last + 1
            else:
                i += 1
        runs = [(i0, i1) for i0, i1 in runs if i1 - i0 >= MIN_RUN]
        best = np.minimum(pc, pp)
        te = txt_energy(F)
        rise = None
        for j in range(3, len(te)):
            tj = w0 + j / FPS - t
            if -1.0 <= tj <= 1.5 and te[j] >= 5 and te[j - 3:j].max() < 5:
                rise = round(tj, 3)
                break
        rec = {'w0': round(w0 - t, 3), 'n': len(F), 'steady': [round((w0 + a / FPS) - t, 2), round((w0 + b / FPS) - t, 2)], 'use_prev': bool(use_prev),
               'txt_rise': rise, 'p_max': round(float(pc.max()), 4), 'p_med': round(float(np.median(pc)), 4), 'events': []}
        for e, (i0, i1) in enumerate(runs):
            # per-frame reference: the closer of the two steadies
            ref = np.stack([prev[1] if (use_prev and pp[j] < pc[j]) else M for j in range(i0, i1)])
            Dsel = np.zeros((len(F), H4, W4, 3), np.int16)
            chsel = np.zeros((len(F), H4, W4), bool)
            Dsel[i0:i1], chsel[i0:i1] = diffs(F[i0:i1], ref)
            ev = event_features(F, Dsel, chsel, best, best, i0, i1, w0, t)
            path = os.path.join(STRIPS, video, f'{t:.3f}_{e}.jpg')
            save_strip(F, i0, i1, ev['pk'], path)
            rec['events'].append(ev)
        out[key] = rec
        prev = (t, M)
    stream.close()
    return video, out, time.time() - t0


def load_sightings():
    sv = json.load(open(SURVEY, encoding='utf-8'))['sightings']
    by = collections.defaultdict(dict)
    for k, s in sv.items():
        by[s['video']][s['t']] = {'dur': s.get('dur'), 'movie': s.get('movie'), 'nonadv_body': s.get('nonadv_body'), 'chars': s.get('chars'),
                                  'card_changed': s.get('card_changed'), 'bg_changed': s.get('bg_changed'), 'anchors': s.get('anchors'),
                                  'section': s.get('section'), 'scenario_id': s.get('scenario_id'), 'partners': s.get('partners'), 'bg': s.get('bg'),
                                  'card': s.get('card'), 'scene_end': s.get('scene_end'), 'next_movie': s.get('next_movie'), 'fam': s.get('fam')}
    return by


def cmd_events(a):
    import multiprocessing as mp
    by = load_sightings()
    vids = sorted(by)
    if a.videos:
        vids = [v for v in vids if v in a.videos.split(',')]
    prev = json.load(open(OUT_EVENTS, encoding='utf-8')) if os.path.exists(OUT_EVENTS) and a.videos else {'meta': {}, 'sightings': {}}
    jobs = [dict(video=v, sights=by[v]) for v in sorted(vids, key=lambda v: -len(by[v]))]
    res = prev['sightings']
    t0 = time.time()
    with mp.Pool(a.procs) as pool:
        for v, out, dt in pool.imap_unordered(process_video, jobs):
            res.update(out)
            ne = sum(len(r.get('events', [])) for r in out.values())
            print(f'{v}: {len(out)} sightings, {ne} events, {dt:.0f}s (total {time.time() - t0:.0f}s)', flush=True)
    meta = dict(script='analysis/scripts/detect_fx.py', pre=PRE, body_cap=BODY_CAP, diff_t=DIFF_T, area_t=AREA_T, min_run=MIN_RUN, gap=GAP, grid=GRID,
                notes='event = run of frames (30 fps) unexplained by both the line steady frame and the previous line steady frame; times relative to the key t')
    json.dump(dict(meta=meta, sightings=res, sight_meta={skey(v, t): m for v in by for t, m in by[v].items()}), open(OUT_EVENTS, 'w', encoding='utf-8'))
    print('wrote', OUT_EVENTS, len(res))

# ---------------------------------------------------------------------------------------------
# ownership, report, clusters, sheets
# ---------------------------------------------------------------------------------------------
OV_BRIGHT, OV_AREA = 0.7, 0.01
OWN = 1.0          # an event belongs to the line whose key t it starts within OWN seconds before, or after


def owned_events(data):
    """[(key, event index, event)] with each absolute-time event kept only in its owning window."""
    by = collections.defaultdict(list)
    for k in data['sightings']:
        v, t = k.rsplit('|', 1)
        by[v].append(float(t))
    out = []
    for v, ts in by.items():
        ts.sort()
        for i, t in enumerate(ts):
            r = data['sightings'][skey(v, t)]
            lo = t - OWN
            hi = (ts[i + 1] - OWN) if i + 1 < len(ts) else 1e9
            for e, ev in enumerate(r.get('events', [])):
                a = t + ev['start']
                if lo <= a < hi:
                    out.append((skey(v, t), e, ev))
    return out


def feature_matrix(evs):
    X = []
    for k, e, ev in evs:
        lay = np.sqrt(np.array(ev['layout']))
        X.append(np.concatenate([np.array(ev['hue']) * 1.0, [ev['white'] * 2, ev['dark'] * 2, ev['bright'] * 2,
                                                              np.log(ev['dur'] + 0.03) * 1.2, np.sqrt(ev['area_peak']) * 3, (ev['cx'] or .5) * 2, (ev['cy'] or .5) * 2],
                                 lay * 1.5, np.array(ev['profile'])[::2] * 0.8]))
    return np.array(X, np.float32)


def hist(vals, edges, width=40):
    h, _ = np.histogram(vals, bins=edges)
    m = max(h.max(), 1)
    return '\n'.join(f'  [{edges[i]:>8g}, {edges[i + 1]:>8g}) {h[i]:6d}  ' + '#' * int(width * h[i] / m) for i in range(len(h)))


def cmd_report(a):
    data = json.load(open(OUT_EVENTS, encoding='utf-8'))
    sm = data['sight_meta']
    ev = owned_events(data)
    meas = [k for k, r in data['sightings'].items() if 'events' in r]
    print(f'sightings {len(data["sightings"])}, measured {len(meas)}, skipped {collections.Counter(r.get("skipped") for r in data["sightings"].values() if "skipped" in r)}')
    print(f'events after ownership: {len(ev)} (raw {sum(len(data["sightings"][k]["events"]) for k in meas)})')
    per = collections.Counter(k for k, e, x in ev)
    print('events per measured sighting:', dict(sorted(collections.Counter(per.get(k, 0) for k in meas).items())))
    print('\nduration (s):\n' + hist([x['dur'] for _, _, x in ev], [0, .1, .2, .35, .5, 1, 2, 4, 9]))
    print('\narea at peak:\n' + hist([x['area_peak'] for _, _, x in ev], [0, .03, .06, .12, .25, .5, .9, 1.01]))
    print('\nstart rel. to key t (s):\n' + hist([x['start'] for _, _, x in ev], [-2, -1, -.5, 0, .5, 1, 2, 4, 9]))
    print('\nwhite share of the bright pixels at the peak:\n' + hist([x['white'] for _, _, x in ev], [0, .05, .2, .5, .8, 1.01]))
    print('\nfamilies: k', sum(1 for k, _, _ in ev if k[:2].isdigit()), 'sb', sum(1 for k, _, _ in ev if not k[:2].isdigit()))
    fog = [k for k in meas if any(x.startswith('fx:adv_ef_black_fog') for x in (sm[k].get('anchors') or []))]
    plain = [k for k in meas if sm[k].get('card_changed') and not (sm[k].get('anchors') or []) and not sm[k].get('scene_end')]
    for name, ks in (('black-fog lines (positive control)', fog), ('plain card-change lines (negative control)', plain)):
        c = collections.Counter(per.get(k, 0) for k in ks)
        big = set(kk for kk, _, x in ev if x['area_peak'] >= .12)
        print(f'\n{name}: {len(ks)} sightings; events per sighting {dict(sorted(c.items()))}; with an event of area >= 0.12: {sum(1 for k in ks if k in big)}')


def cmd_cluster(a):
    data = json.load(open(OUT_EVENTS, encoding='utf-8'))
    ev = owned_events(data)
    if a.overlay:
        # additive overlays: the frames are brighter than the settled line over most of the changed area
        sm = data['sight_meta']

        def sat(x):
            r = x[2]['rgb']
            return 0.0 if not r or max(r) < 1 else (max(r) - min(r)) / max(r)
        ev = [x for x in ev if x[2]['bright'] >= OV_BRIGHT and OV_AREA <= x[2]['area_peak'] < 0.7
              and 'choice' not in (sm[x[0]].get('anchors') or []) and not sm[x[0]].get('scene_end')
              and (sat(x) >= 0.4 or x[2]['white'] >= 0.15 or x[2]['dur'] >= 0.3)]
    X = feature_matrix(ev)
    Z = (X - X.mean(0)) / (X.std(0) + 1e-3)
    cv2.setRNGSeed(7)
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 100, 1e-3)
    comp, lab, cen = cv2.kmeans(Z.astype(np.float32), a.k, None, crit, 8, cv2.KMEANS_PP_CENTERS)
    lab = lab.reshape(-1)
    out = {'meta': dict(k=a.k, n=len(ev)), 'clusters': {}, 'events': []}
    for c in range(a.k):
        idx = np.nonzero(lab == c)[0]
        if not len(idx):
            continue
        d = np.linalg.norm(Z[idx] - cen[c], axis=1)
        order = idx[np.argsort(d)]
        evs = [ev[i][2] for i in idx]
        keys = sorted(set(ev[i][0] for i in idx))
        out['clusters'][str(c)] = dict(
            n=len(idx), lines=len(keys), k=sum(1 for i in idx if ev[i][0][:2].isdigit()),
            dur_med=round(float(np.median([x['dur'] for x in evs])), 3), area_med=round(float(np.median([x['area_peak'] for x in evs])), 3),
            start_med=round(float(np.median([x['start'] for x in evs])), 3), white=round(float(np.mean([x['white'] for x in evs])), 3),
            dark=round(float(np.mean([x['dark'] for x in evs])), 3), hue=[round(float(x), 3) for x in np.mean([x['hue'] for x in evs], 0)],
            central=[[ev[i][0], ev[i][1]] for i in order[:6]])
    out['events'] = [[ev[i][0], ev[i][1], int(lab[i])] for i in range(len(ev))]
    json.dump(out, open(OUT_CLUSTERS, 'w', encoding='utf-8'))
    for c, v in sorted(out['clusters'].items(), key=lambda kv: -kv[1]['n']):
        print(f'cluster {c:>2}: n {v["n"]:5d} lines {v["lines"]:5d} k {v["k"]:4d} dur {v["dur_med"]:.2f} area {v["area_med"]:.2f} start {v["start_med"]:+.2f} white {v["white"]:.2f} dark {v["dark"]:.2f} hue {int(np.argmax(v["hue"]))}')


def strip_path(key, e):
    v, t = key.rsplit('|', 1)
    return os.path.join(STRIPS, v, f'{float(t):.3f}_{e}.jpg')


def cmd_sheets(a):
    data = json.load(open(OUT_EVENTS, encoding='utf-8'))
    cl = json.load(open(OUT_CLUSTERS, encoding='utf-8'))
    import random
    rnd = random.Random(3)
    by = collections.defaultdict(list)
    for k, e, c in cl['events']:
        by[c].append((k, e))
    os.makedirs(SHEETS, exist_ok=True)
    for c, items in by.items():
        pick = items if len(items) <= 12 else rnd.sample(items, 12)
        rows = []
        for k, e in pick:
            p = strip_path(k, e)
            if not os.path.exists(p):
                continue
            im = cv2.resize(cv2.imread(p), None, fx=0.55, fy=0.55, interpolation=cv2.INTER_AREA)
            ev = data['sightings'][k]['events'][e]
            cv2.putText(im, f'{k} s{ev["start"]:+.2f} d{ev["dur"]:.2f} a{ev["area_peak"]:.2f}', (2, 12), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (0, 255, 255), 1, cv2.LINE_AA)
            rows.append(im)
        if not rows:
            continue
        while len(rows) % 2:
            rows.append(np.zeros_like(rows[0]))
        img = np.vstack([np.hstack(rows[i:i + 2]) for i in range(0, len(rows), 2)])
        v = cl['clusters'][str(c)]
        head = np.zeros((20, img.shape[1], 3), np.uint8)
        cv2.putText(head, f'cluster {c}: n {v["n"]} lines {v["lines"]} dur {v["dur_med"]} area {v["area_med"]} start {v["start_med"]}', (4, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        cv2.imwrite(os.path.join(SHEETS, f'cluster_{int(c):02d}.jpg'), np.vstack([head, img]), [cv2.IMWRITE_JPEG_QUALITY, 80])
    print('sheets in', SHEETS)



def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('stage')
    ap.add_argument('--procs', type=int, default=8)
    ap.add_argument('--videos')
    ap.add_argument('--k', type=int, default=24)
    ap.add_argument('--overlay', action='store_true')
    a = ap.parse_args()
    {'events': cmd_events, 'report': cmd_report, 'cluster': cmd_cluster, 'sheets': cmd_sheets}[a.stage](a)


if __name__ == '__main__':
    main()
