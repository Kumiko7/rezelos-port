"""D4 survey: what visible command traces (quake, wipe, fx, profile, wait, telop) are in the recordings.

Measures cheap per-frame signals on every recording once, then summarises them per line
window. It decides nothing: it writes raw measurements, histograms and contact sheets so
thresholds and detectors can be chosen from data. Nothing under archive/scenario or
archive/rebuild is read for writing; the only archive output is archive/detect/events_survey*.

Stages (all CPU):
  tracks   decode each recording once (ffmpeg -> 1/4 scale BGR, 204x270 of the 814x1080 panel at
           x=552) and store per-frame signals in scratch/tracks/<video>.npy
  features per-line features from the tracks -> archive/detect/events_survey.json
  report   histograms, candidate thresholds, counts, two-sighting agreement
  sheets   contact sheets (strongest / near threshold / random below) per signal
usage: survey_events.py tracks [--videos a,b] [--procs 4] | features | report | sheets [--signals a,b]
       survey_events.py all

Per-frame signal columns (COLS). Regions are panel coordinates /4 (the game panel is 814x1080):
  MID    x 200..614, y 250..950   the character card (Live2D: breathes, blinks; shake is far larger)
  STRIPS x 0..190 and 624..814, y 250..950   the background side strips the character never covers
         (same regions detect_bg.py uses); a card-only quake leaves them still
  UI     x 100..720, y 0..72      the memory-points bar: UI, never shakes. The reference
  BOX    x 150..700, y 90..225    the text bubble (it sits at the TOP of the panel in this UI)
  PANEL  y 0..960                 everything above the bottom buttons
"""
import argparse, collections, glob, json, os, random, subprocess, sys, time
import cv2
import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
REC = os.path.join(ROOT, 'archive', 'recordings')
ANN = os.path.join(ROOT, 'archive', 'rebuild', 'annotated')
DETECT = os.path.join(ROOT, 'archive', 'detect')
OUT_JSON = os.path.join(DETECT, 'events_survey.json')
SHEETS = os.path.join(DETECT, 'events_survey_sheets')
SCRATCH = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive', 'work', 'survey'))   # 2026-11-20: was an old session's temp folder; archive/work is git-ignored and kept
TRACKS = os.path.join(SCRATCH, 'tracks')
import shutil
FFMPEG = os.environ.get('FFMPEG') or shutil.which('ffmpeg') or 'ffmpeg'

PX, PW, PH = 552, 814, 1080
W4, H4 = 204, 270                      # 1/4 scale panel
FPS = 30.0

COLS = ['cdx', 'cdy', 'cresp', 'sdx', 'sdy', 'sresp', 'udx', 'udy', 'uresp',
        'sB', 'sG', 'sR', 'mB', 'mG', 'mR', 'pstd', 'ustd', 'bstd',
        'cov_black', 'cov_white', 'cov_red', 'cov_blue', 'cov_yellow',
        'e_strip', 'e_mid', 'e_all', 'txt', 'telop', 'band']
CI = {c: i for i, c in enumerate(COLS)}
COVERS = ['black', 'white', 'red', 'blue', 'yellow']

# regions at 1/4 scale: (y0, y1, x0, x1)
R_MID = (62, 237, 50, 153)
R_SL = (62, 237, 0, 47)
R_SR = (62, 237, 156, 204)
R_UI = (0, 18, 25, 180)
R_BOX = (22, 56, 37, 175)
R_TXT = (34, 54, 44, 160)              # the two text rows inside the bubble
R_PAN = (0, 240, 0, 204)
R_TELOP = (56, 70, 82, 124)            # search area of the 分岐発生 banner text (x 330..496, y 224..280)
R_BAND = (194, 211, 0, 204)            # the purple choice slider bar (y 775..845)
TELOP_PNG = 'iVBORw0KGgoAAAANSUhEUgAAACYAAAAMCAAAAAArYZAiAAABlElEQVQYGSXBPUjUYRwH8O/3ef7XC2FIJG2RHA2B1xDWEJQ31YFDDrZIFopTkhgNvU0RthiKOYlERWFkJg0RF52GUkvcEKJdREUvw1GhJtfJ1b/n903Oz4fNMgOEdYoIApAAmpDwJAFwDAIgoYqoIglIEAFPA1j2ABSMIAQXbzQQVSZzkclTAkv0ns9enP2SIoea9p5qbah/vaPncDlz4M/59MjThPMhBGMJPrKuM6m+5NHczJYjo1276meHG7d9PZR+398ycWHyck0IJlbg+CR3erUwcW5u/ld7fvlgJvu8Yyq/9GjkWOXGTUTQGv4FUUT6Zc+JzOjC4sWVK3eZyP6c7nvXXFws3mtbOekEE2MC8auHg8cHk8NzSwOX9nXHn241jvWX9oP5gfsQJRhjAt+u9o7npjZN7347j2y6N//gevv2j48LGwq3r93pTGkNy4D/sNP9qCSdUNxc+3u59vMet/q9bmsc6GDeBQXjG5JQFOBpooMcvQwBMIEkJDOwBQpxkOiiKKLgSJnhX2x09J4AHfUfzD/Ezz90q48AAAAASUVORK5CYII='
TELOP_TPL = None


def telop_template():
    global TELOP_TPL
    if TELOP_TPL is None:
        # 38x12 crop at 1/4 scale of the banner text, cut from 03_ec0zpaCmzBI at 307.5 s
        import base64
        TELOP_TPL = cv2.imdecode(np.frombuffer(base64.b64decode(TELOP_PNG), np.uint8), cv2.IMREAD_GRAYSCALE)
    return TELOP_TPL


def sl(r):
    return (slice(r[0], r[1]), slice(r[2], r[3]))


def win(r):
    return cv2.createHanningWindow((r[3] - r[2], r[1] - r[0]), cv2.CV_32F)


WINS = {k: win(r) for k, r in dict(mid=R_MID, sl=R_SL, sr=R_SR, ui=R_UI).items()}


def shift(prev, cur, r, w):
    """Phase correlation shift of region r between two gray float32 frames: (dx, dy, response)."""
    (dx, dy), resp = cv2.phaseCorrelate(prev[sl(r)], cur[sl(r)], w)
    return dx, dy, resp


def compensated(prev, cur, r, dx, dy):
    """Mean abs difference of region r after undoing a (dx, dy) shift of cur relative to prev."""
    a = prev[sl(r)]
    if abs(dx) + abs(dy) > 0.3:
        m = np.float32([[1, 0, -dx], [0, 1, -dy]])
        b = cv2.warpAffine(cur[sl(r)], m, (r[3] - r[2], r[1] - r[0]), borderMode=cv2.BORDER_REPLICATE)
    else:
        b = cur[sl(r)]
    return float(np.abs(a - b).mean())


def covers(bgr):
    """Share of the panel (above the buttons) near each wipe colour."""
    b, g, r = bgr[..., 0], bgr[..., 1], bgr[..., 2]
    mx = bgr.max(2)
    mn = bgr.min(2)
    n = float(b.size)
    black = mx < 24
    white = mn > 228
    red = (r > 180) & (g < 70) & (b < 70)
    blue = (b > 180) & (r < 70) & (g < 90)
    yellow = (r > 200) & (g > 200) & (b < 80)
    return [black.sum() / n, white.sum() / n, red.sum() / n, blue.sum() / n, yellow.sum() / n]


def frame_row(bgr, gray, prev):
    row = np.zeros(len(COLS), np.float32)
    if prev is not None:
        row[0:3] = shift(prev, gray, R_MID, WINS['mid'])
        a = shift(prev, gray, R_SL, WINS['sl'])
        b = shift(prev, gray, R_SR, WINS['sr'])
        wa, wb = max(a[2], 1e-6), max(b[2], 1e-6)
        row[3] = (a[0] * wa + b[0] * wb) / (wa + wb)
        row[4] = (a[1] * wa + b[1] * wb) / (wa + wb)
        row[5] = (a[2] + b[2]) / 2
        row[6:9] = shift(prev, gray, R_UI, WINS['ui'])
        sdx, sdy = row[3], row[4]
        row[23] = (compensated(prev, gray, R_SL, sdx, sdy) + compensated(prev, gray, R_SR, sdx, sdy)) / 2
        row[24] = compensated(prev, gray, R_MID, row[0], row[1])
        row[25] = float(np.abs(prev[sl(R_PAN)] - gray[sl(R_PAN)]).mean())
    s = np.concatenate([bgr[sl(R_SL)].reshape(-1, 3), bgr[sl(R_SR)].reshape(-1, 3)])
    row[9:12] = s.mean(0)
    row[12:15] = bgr[sl(R_MID)].reshape(-1, 3).mean(0)
    row[15] = gray[sl(R_PAN)].std()
    row[16] = gray[sl(R_UI)].std()
    row[17] = gray[sl(R_BOX)].std()
    row[18:23] = covers(bgr[sl(R_PAN)])
    t = gray[sl(R_TXT)]
    row[26] = float(np.abs(t - cv2.blur(t, (5, 5))).mean())
    row[27] = float(cv2.matchTemplate(gray[sl(R_TELOP)], telop_template().astype(np.float32), cv2.TM_CCOEFF_NORMED).max())
    bb = bgr[sl(R_BAND)].astype(np.int16)
    row[28] = float(((bb[..., 0] - bb[..., 1] >= 18) & (bb[..., 2] - bb[..., 1] >= 8) & (bb[..., 0] > 150)).mean())
    return row


def track_video(name, max_sec=None, start=0.0):
    """All per-frame signals of one recording, shape (frames, len(COLS))."""
    path = os.path.join(REC, name + '.mp4')
    cmd = [FFMPEG, '-v', 'error', '-ss', str(start), '-i', path]
    if max_sec:
        cmd += ['-t', str(max_sec)]
    cmd += ['-vf', f'crop={PW}:{PH}:{PX}:0,scale={W4}:{H4}:flags=area', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-']
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=W4 * H4 * 3 * 8)
    rows, prev, fsz = [], None, W4 * H4 * 3
    while True:
        buf = p.stdout.read(fsz)
        if len(buf) < fsz:
            break
        bgr = np.frombuffer(buf, np.uint8).reshape(H4, W4, 3)
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
        rows.append(frame_row(bgr, gray, prev))
        prev = gray
    p.wait()
    return np.array(rows, np.float32)


def _track_job(a):
    name, = a
    out = os.path.join(TRACKS, name + '.npy')
    if os.path.exists(out):
        return name, 0, 0.0
    t0 = time.time()
    tr = track_video(name)
    np.save(out, tr)
    return name, len(tr), time.time() - t0


def cmd_tracks(args):
    os.makedirs(TRACKS, exist_ok=True)
    names = args.videos.split(',') if args.videos else [os.path.basename(p)[:-4] for p in sorted(glob.glob(os.path.join(REC, '*.mp4')))]
    # longest first so the pool stays busy
    names.sort(key=lambda n: -os.path.getsize(os.path.join(REC, n + '.mp4')))
    import multiprocessing as mp
    t0 = time.time()
    with mp.Pool(args.procs) as pool:
        for name, n, dt in pool.imap_unordered(_track_job, [(n,) for n in names]):
            print(f'{name}: {n} frames in {dt:.0f} s ({n / max(dt, 1e-9):.0f} fps)  [{time.time() - t0:.0f} s elapsed]', flush=True)


# ---------------------------------------------------------------------------------------------
# per-line windows and features
# ---------------------------------------------------------------------------------------------
PRE = 3.0            # s before the line key t that belong to the line (slots 0 and 1 run before the text; t is the
                     # first OCR read of the text, which is the typing start)
BODY_CAP = 6.0       # s of a display interval that are analysed for events (typing ends by ~4 s; a long
                     # interval usually hides an unmatched anime clip, which would show as effects)
SWING_H = 2.0        # px (full resolution) a swing must exceed
MAX_STEP = 6.0       # 1/4-px per frame above which a shift is a cut or a slide, not a shake
RUN_GAP = 10         # frames between two turning points of one shake run
FULL = 0.85          # share of the panel that makes a frame "covered" by a wipe colour
VALID_RESP = 0.5     # phase-correlation response below which a shift is junk (scene cut)


def fi(t):
    return int(round(t * FPS))


def zigzag(p, h):
    """Turning points (index, value) of series p whose swings exceed h."""
    turns, d = [], 0
    hi = lo = p[0]
    hi_i = lo_i = 0
    for i in range(len(p)):
        x = p[i]
        if d == 0:
            if x > hi:
                hi, hi_i = x, i
            if x < lo:
                lo, lo_i = x, i
            if hi - lo >= h:
                if hi_i > lo_i:
                    turns.append((lo_i, lo)); d = 1
                else:
                    turns.append((hi_i, hi)); d = -1
        elif d == 1:
            if x > hi:
                hi, hi_i = x, i
            elif hi - x >= h:
                turns.append((hi_i, hi)); d = -1; lo, lo_i = x, i
        else:
            if x < lo:
                lo, lo_i = x, i
            elif x - lo >= h:
                turns.append((lo_i, lo)); d = 1; hi, hi_i = x, i
    return turns


def shake(v, resp, f0):
    """Oscillation of one shift axis. v: per-frame shift in 1/4 px, resp: phase-correlation response.
    Returns the longest run of alternating swings: swing count, largest swing (px at full resolution),
    run start/end (frame index into the track) and the frames covered by runs of 3+ swings."""
    v = np.where((resp >= VALID_RESP) & (np.abs(v) < MAX_STEP), v, 0.0) * 4.0
    p = np.cumsum(v)
    turns = zigzag(p, SWING_H)
    out = dict(n=0, amp=0.0, i0=None, i1=None, cover=0, n_runs3=0)
    if len(turns) < 2:
        return out
    run, runs = [], []
    for k in range(1, len(turns)):
        sw = abs(turns[k][1] - turns[k - 1][1])
        gap = turns[k][0] - turns[k - 1][0]
        if gap <= RUN_GAP:
            run.append((turns[k - 1][0], turns[k][0], sw))
        else:
            if run:
                runs.append(run)
            run = []
    if run:
        runs.append(run)
    if not runs:
        return out
    best = max(runs, key=lambda r: len(r))
    out['n'] = len(best)
    out['amp'] = max(x[2] for x in best)
    out['i0'] = f0 + best[0][0]
    out['i1'] = f0 + best[-1][1]
    out['cover'] = sum(r[-1][1] - r[0][0] for r in runs if len(r) >= 3)
    out['n_runs3'] = sum(1 for r in runs if len(r) >= 3)
    return out


def runmed(x, k):
    """Running median of odd width k, edges replicated."""
    h = k // 2
    xp = np.pad(x, h, mode='edge')
    return np.median(np.lib.stride_tricks.sliding_window_view(xp, k), axis=1)


def rl(x, k=3):
    return None if x is None else round(float(x), k)


def lab_of(bgr):
    a = np.uint8([[[int(round(min(max(c, 0), 255))) for c in bgr]]])
    return cv2.cvtColor(a, cv2.COLOR_BGR2LAB)[0, 0].astype(np.float32)


def longest_run(mask):
    best = cur = 0
    for m in mask:
        cur = cur + 1 if m else 0
        best = max(best, cur)
    return best


def load_lines():
    """Every line sighting: the line and its neighbours in the same recording."""
    lines = []
    for f in sorted(glob.glob(os.path.join(ANN, 'ch*_s*.json'))):
        if f.endswith('.videos.json'):
            continue
        sec = os.path.basename(f)
        for idx, l in enumerate(json.load(open(f, encoding='utf-8'))):
            s = l['_src']
            cp = s.get('copies') or ([{'video': s['video'], 't': s['t']}] if s.get('t') is not None else [])
            lines.append(dict(sec=sec, idx=idx, line=l, sights=[(c['video'], round(c['t'], 3)) for c in cp]))
    by_video = collections.defaultdict(dict)       # video -> {t: line record}
    for L in lines:
        for v, t in L['sights']:
            by_video[v].setdefault(t, L)
    return lines, by_video


def skey(v, t):
    return f'{v}|{t:.3f}'


def sight_features(tr, t, t_prev, t_next, L, prevL, nonadv):
    n = len(tr)
    l = L['line']
    s = l['_src']
    body_end = t + BODY_CAP if t_next is None else min(t_next, t + BODY_CAP)
    b0, b1 = fi(t), min(fi(body_end), n)
    w0 = max(fi(max(t - PRE, t_prev if t_prev is not None else 0)), 1)
    F = {}
    F['dur'] = rl(t_next - t, 2) if t_next is not None else None
    F['body'] = rl((b1 - b0) / FPS, 2)
    F['pre'] = rl((b0 - w0) / FPS, 2)
    F['chars'] = len(''.join((l.get('msg_text') or '').split()))
    F['voiced'] = bool(l.get('voice'))
    F['movie'] = bool(l.get('video'))
    F['choice'] = bool(s.get('choices') or s.get('choice'))
    F['bg'] = s.get('data_bg') or l.get('bg_picture')
    F['bg_score'] = s.get('bg_score')
    F['card'] = s.get('card')
    F['bg_changed'] = bool(prevL and (prevL['line']['_src'].get('data_bg') != s.get('data_bg')))
    F['card_changed'] = bool(prevL and (prevL['line']['_src'].get('card') != s.get('card')))
    # anime clips and the battle scene are not ADV card view: their own motion must not count
    if nonadv[w0:b0].any():
        last = np.nonzero(nonadv[w0:b0])[0][-1] + w0 + 1
        w0 = last
        F['pre'] = rl((b0 - w0) / FPS, 2)
    F['nonadv_body'] = rl(nonadv[b0:b1].mean(), 3) if b1 > b0 else 0.0
    if b1 - b0 < 4 or F['nonadv_body'] > 0.2:
        return F
    seg = tr[w0:b1]
    segc = tr[b0:b1]
    # ---- a. card shake ----------------------------------------------------------------------
    sh = {}
    for name, (cx, cy, cr) in dict(card=(0, 1, 2), strips=(3, 4, 5), ui=(6, 7, 8)).items():
        for ax, c in (('x', cx), ('y', cy)):
            sh[name + '_' + ax] = shake(seg[:, c], seg[:, cr], w0)
    for k, o in sh.items():
        F['sh_' + k] = [o['n'], rl(o['amp'], 1), rl((o['i0'] - b0) / FPS, 2) if o['i0'] is not None else None,
                        rl((o['i1'] - o['i0']) / FPS, 2) if o['i0'] is not None else 0, o['cover'], o['n_runs3']]
    F['loop_frac'] = rl(max(sh['card_x']['cover'], sh['card_y']['cover']) / max(len(seg), 1), 3)
    vv = np.where(seg[:, 2:3] >= VALID_RESP, seg[:, [0, 1]], 0)
    F['cmax'] = rl(np.abs(vv).max() * 4, 1)
    # ---- b. fades and wipes -----------------------------------------------------------------
    pre_a, pre_b = max(b0 - fi(1.5), w0) - w0, b0 - w0
    head_b = min(b0 + fi(1.5), b1) - w0
    # the tail is the real last second of the line (the next line's transition), whatever the cap
    if t_next is not None and t_next - t <= 20:
        tail_a = max(fi(t_next) - fi(1.0), b0) - w0
        tail_b = min(fi(t_next), n) - w0
    else:
        tail_a = tail_b = len(seg)
    fade = {}
    tail_extra = tail_a >= len(seg) and tail_b > tail_a
    for cn in COVERS:
        col = CI['cov_' + cn]
        c = seg[:, col]
        ct = tr[w0 + tail_a:w0 + tail_b, col] if tail_b > tail_a else np.zeros(0)
        call = np.concatenate([c, ct]) if tail_extra else c
        uf = seg[:, CI['ustd']] < 6          # the points bar is flat too: the wipe covers the UI, it is not a dark scene
        if tail_extra:
            uf = np.concatenate([uf, tr[w0 + tail_a:w0 + tail_b, CI['ustd']] < 6])
        tim = np.concatenate([(np.arange(len(c)) + w0 - b0) / FPS,
                              (np.arange(len(ct)) + w0 + tail_a - b0) / FPS]) if tail_extra else (np.arange(len(c)) + w0 - b0) / FPS
        full = (call >= FULL) & uf
        fade[cn] = [rl(c[pre_a:pre_b].max() if pre_b > pre_a else 0, 2),
                    rl(c[pre_b:head_b].max() if head_b > pre_b else 0, 2),
                    rl(ct.max() if len(ct) else 0, 2),
                    rl(full.sum() / FPS, 2),
                    rl(full[pre_b:].mean() if len(call) > pre_b else 0, 2),
                    rl(((call > 0.1) & (call < FULL)).sum() / FPS, 2),
                    rl(tim[int(np.argmax(call))], 2)]
    F['fade'] = fade
    bh = seg[:, CI['bstd']]
    F['box_hidden_s'] = rl((bh < 8).sum() / FPS, 2)
    F['box_hidden_run'] = rl(longest_run(bh < 8) / FPS, 2)
    F['ui_hidden_s'] = rl((seg[:, CI['ustd']] < 4).sum() / FPS, 2)
    # ---- c. colour --------------------------------------------------------------------------
    c0, c1 = b0 + fi(0.6), min(b0 + fi(4.0), b1)
    cs = tr[c0:c1] if c1 - c0 >= 3 else segc
    ok = (cs[:, CI['cov_black']] < FULL) & (cs[:, CI['cov_white']] < FULL)
    cs2 = cs[ok] if ok.sum() >= 3 else cs
    F['col_s'] = [rl(x, 1) for x in np.median(cs2[:, 9:12], axis=0)]
    F['col_m'] = [rl(x, 1) for x in np.median(cs2[:, 12:15], axis=0)]
    F['lum_std'] = rl(cs2[:, 9:12].mean(1).std(), 2)
    F['red_std'] = rl((cs2[:, 11] - (cs2[:, 9] + cs2[:, 10]) / 2).std(), 2)
    F['pstd'] = rl(np.median(cs2[:, CI['pstd']]), 1)
    # ---- d. overlay energy and flashes --------------------------------------------------------
    e0, e1 = b0 + fi(0.4), min(b0 + fi(1.5), b1)
    es = tr[e0:e1] if e1 - e0 >= 2 else segc
    F['e_strip_head'] = [rl(es[:, CI['e_strip']].max(), 3), rl(np.percentile(es[:, CI['e_strip']], 90), 3)]
    F['e_mid_head'] = [rl(es[:, CI['e_mid']].max(), 3), rl(np.percentile(es[:, CI['e_mid']], 90), 3)]
    bs = tr[b0 + fi(0.4):b1] if b1 - b0 > fi(0.5) else segc
    F['e_strip_body'] = [rl(bs[:, CI['e_strip']].mean(), 4), rl(np.percentile(bs[:, CI['e_strip']], 95), 3), rl(bs[:, CI['e_strip']].max(), 3)]
    F['e_mid_body'] = [rl(bs[:, CI['e_mid']].mean(), 4), rl(np.percentile(bs[:, CI['e_mid']], 95), 3), rl(bs[:, CI['e_mid']].max(), 3)]
    pre_e = tr[max(b0 - fi(1.5), w0):b0]
    F['e_strip_pre'] = rl(pre_e[:, CI['e_strip']].max(), 3) if len(pre_e) else None
    # flash = a brief peak (or dip) against the frames 0.27 s on either side: a fade is not a flash
    lw0, lw1 = max(b0 - fi(1.5), 1), min(b0 + fi(6), b1)
    if lw1 - lw0 > 20:
        K = 8
        res = []
        for cols in ((9, 12), (12, 15)):
            lum = tr[lw0:lw1, cols[0]:cols[1]].mean(1)
            a_, c_, m_ = lum[:-2 * K], lum[2 * K:], lum[K:-K]
            res += [float(np.max(m_ - np.maximum(a_, c_))), float(np.max(np.minimum(a_, c_) - m_))]
            if cols[0] == 9:
                tpk = (int(np.argmax(m_ - np.maximum(a_, c_))) + K + lw0 - b0) / FPS
        F['flash'] = [rl(x, 1) for x in res] + [rl(tpk, 2)]
    # ---- e. text, telop, waits ----------------------------------------------------------------
    tb = max(b0 - fi(PRE), 1)
    tx = tr[tb:b1, CI['txt']]
    off = b0 - tb
    F['txt_zero_run'] = rl(longest_run(tx[:off + fi(0.3)] < 6) / FPS, 2)
    mx = float(tx[off:].max()) if len(tx) > off else 0.0
    F['txt_max'] = rl(mx, 1)
    if mx > 8:
        hit = np.nonzero(tx[off:] >= 0.9 * mx)[0]
        F['txt_plateau_t'] = rl(hit[0] / FPS, 2) if len(hit) else None
        lo_ = np.nonzero(tx[:off + fi(2)] < 6)[0]
        F['txt_low_end'] = rl((lo_[-1] + tb - b0) / FPS, 2) if len(lo_) else None
    tw = tr[w0:b1]
    te = tw[:, CI['telop']]
    F['telop'] = [rl(te.max(), 2), rl((te >= 0.6).sum() / FPS, 2),
                  rl((int(np.argmax(te >= 0.6)) + w0 - b0) / FPS, 2) if (te >= 0.6).any() else None,
                  rl(tw[:, CI['band']].max(), 2)]
    return F


def nonadv_mask(video, n, by_t):
    """Frames that are not ADV card view: matched anime clips, movie lines, the battle scene."""
    m = np.zeros(n + 1, bool)
    ivs = []
    for f in ('movie_matches.json', 'movie_matches_sb.json'):
        for x in json.load(open(os.path.join(ROOT, 'archive', f), encoding='utf-8')):
            if x['video'] == video:
                ivs.append((x['start'] - 0.2, x['end'] + 0.2))
    ts = sorted(by_t)
    for k, t in enumerate(ts):
        l = by_t[t]['line']
        if l.get('video') or l.get('scenario_type') != 1 or l['_src'].get('kind') == 'movie':
            ivs.append((t, ts[k + 1] if k + 1 < len(ts) else t + 30))
    for a, b in ivs:
        m[max(fi(a), 0):min(fi(b), n) + 1] = True
    return m


def anchors_of(l):
    s = l['_src']
    a = []
    if s.get('effect'):
        a.append('fx:' + s['effect'])
    a += ['cmd:' + c.split(',')[0] for c in l.get('command', []) if c]
    if s.get('choices') or s.get('choice'):
        a.append('choice')
        a.append('choice:route' if (s.get('choice') or {}).get('route') else 'choice:dialogue')
    if s.get('kind'):
        a.append('kind:' + s['kind'])
    return a


def add_group_baselines(out):
    """Colour and overlay-energy references per (background, recording family); each sighting's deviation."""
    groups = collections.defaultdict(list)
    for k, F in out.items():
        if 'col_s' not in F or F.get('movie') or not F.get('bg'):
            continue
        F['fam'] = 'k' if F['video'][:2].isdigit() else 'sb'
        groups[(F['bg'], F['fam'])].append(k)

    def sat(c):
        return float(cv2.cvtColor(np.uint8([[[int(c[0]), int(c[1]), int(c[2])]]]), cv2.COLOR_BGR2HSV)[0, 0, 1])
    for g, ks in groups.items():
        if len(ks) < 4:
            continue
        labs = np.array([lab_of(out[k]['col_s']) for k in ks])
        med = np.median(labs, 0)
        d = np.linalg.norm(labs - med, axis=1)
        mad = float(np.median(np.abs(d - np.median(d)))) * 1.4826
        ss = np.array([sat(out[k]['col_s']) for k in ks])
        ls = np.array([np.mean(out[k]['col_s']) for k in ks])
        esh = float(np.median([out[k]['e_strip_head'][1] for k in ks]))
        esb = float(np.median([out[k]['e_strip_body'][1] for k in ks]))
        emm = float(np.median([out[k]['e_mid_body'][1] for k in ks]))
        for k, dd, a, b in zip(ks, d, ss, ls):
            F = out[k]
            F['grp_n'] = len(ks)
            F['dE'] = rl(dd, 2)
            F['dE_z'] = rl((dd - np.median(d)) / (mad + 2.0), 2)
            F['sat_ratio'] = rl((a + 8) / (np.median(ss) + 8), 3)
            F['lum_ratio'] = rl((b + 8) / (np.median(ls) + 8), 3)
            # energy against the same background's usual energy (same statistic), floored: static backgrounds sit near 0.01
            F['e_strip_head_ratio'] = rl((F['e_strip_head'][1] + 0.05) / (esh + 0.05), 2)
            F['e_strip_body_ratio'] = rl((F['e_strip_body'][1] + 0.05) / (esb + 0.05), 2)
            F['e_mid_ratio'] = rl((F['e_mid_body'][1] + 0.3) / (emm + 0.3), 2)


def cmd_features(args):
    lines, by_video = load_lines()
    out, miss = {}, set()
    for v, d in sorted(by_video.items()):
        path = os.path.join(TRACKS, v + '.npy')
        if not os.path.exists(path):
            miss.add(v)
            continue
        tr = np.load(path)
        nonadv = nonadv_mask(v, len(tr), d)
        ts = sorted(d)
        for k, t in enumerate(ts):
            t_prev = ts[k - 1] if k else None
            t_next = ts[k + 1] if k + 1 < len(ts) else None
            L = d[t]
            F = sight_features(tr, t, t_prev, t_next, L, d[t_prev] if t_prev is not None else None, nonadv)
            nL = d[t_next] if t_next is not None else None
            F['scene_end'] = bool(nL and nL['line']['_src'].get('scene') != L['line']['_src'].get('scene'))
            F['next_movie'] = bool(nL and (nL['line'].get('video') or nL['line'].get('scenario_type') != 1))
            F.update(video=v, t=t, section=L['sec'], scenario_id=L['line']['scenario_id'],
                     partners=[skey(*x) for x in L['sights'] if x != (v, t)], anchors=anchors_of(L['line']))
            if F['scene_end']:
                F['anchors'].append('scene_end')
            if F['next_movie']:
                F['anchors'].append('before_movie')
            out[skey(v, t)] = F
    if miss:
        print('no tracks for', sorted(miss))
    add_group_baselines(out)
    meta = dict(cols=COLS, pre_s=PRE, body_cap_s=BODY_CAP, swing_h_px=SWING_H, full_cover=FULL, n=len(out),
                regions_panel_px=dict(MID=[200, 250, 614, 950], STRIPS=[[0, 250, 190, 950], [624, 250, 814, 950]],
                                      UI=[100, 0, 720, 72], BOX=[150, 90, 700, 225], PANEL=[0, 0, 814, 960]),
                fields=dict(
                    sh_='[swings in longest run, largest swing px (full res), run start s rel. to t, run length s, frames in runs of 3+ swings, runs of 3+]',
                    fade='per colour: [max cover pre 1.5 s, head 1.5 s, tail 1 s, seconds covered (>=85%), share of body covered, seconds of partial cover, time of max rel. to t]',
                    telop='[max template correlation, seconds >=0.6, first time >=0.6 rel. to t, max purple slider bar share]',
                    flash='[strips lum peak prominence +, dip -, card peak +, dip -, time of strips peak rel. to t]'))
    json.dump(dict(meta=meta, sightings=out), open(OUT_JSON, 'w', encoding='utf-8'), ensure_ascii=False)
    print('wrote', OUT_JSON, len(out), 'sightings')


# ---------------------------------------------------------------------------------------------
# contact sheets
# ---------------------------------------------------------------------------------------------
TILE_W, TILE_H = 271, 360          # 1/3 scale panel


def grab_tiles(video, start, rate, frames):
    """`frames` panel frames at 1/3 scale from `start` s at `rate` frames/s."""
    start = max(start, 0.0)
    cmd = [FFMPEG, '-v', 'error', '-ss', f'{start:.3f}', '-i', os.path.join(REC, video + '.mp4'),
           '-vf', f'crop={PW}:{PH}:{PX}:0,fps={rate},scale={TILE_W}:{TILE_H}:flags=area',
           '-frames:v', str(frames), '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-']
    raw = subprocess.run(cmd, stdout=subprocess.PIPE).stdout
    fsz = TILE_W * TILE_H * 3
    return [np.frombuffer(raw[k * fsz:(k + 1) * fsz], np.uint8).reshape(TILE_H, TILE_W, 3).copy() for k in range(len(raw) // fsz)]


def make_sheet(video, start, rate, label, out, frames=8, extra=None):
    """One image: `frames` panel frames from `start` s at `rate` frames/s, 4 per row, with a header.
    extra: optional list of (label, bgr image 271x360) put in front (a reference frame)."""
    start = max(start, 0.0)
    tiles = grab_tiles(video, start, rate, frames)
    names = [f'{start + k / rate:.2f}s' for k in range(len(tiles))]
    if extra:
        for lab, im in reversed(extra):
            tiles.insert(0, im)
            names.insert(0, lab)
    while len(tiles) % 4:
        tiles.append(np.zeros((TILE_H, TILE_W, 3), np.uint8))
        names.append('')
    for t, nm in zip(tiles, names):
        cv2.putText(t, nm, (4, 346), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1, cv2.LINE_AA)
    rows = [np.hstack(tiles[k:k + 4]) for k in range(0, len(tiles), 4)]
    img = np.vstack(rows)
    head = np.zeros((22, img.shape[1], 3), np.uint8)
    cv2.putText(head, label, (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    cv2.imwrite(out, np.vstack([head, img]), [cv2.IMWRITE_JPEG_QUALITY, 72])



# ---------------------------------------------------------------------------------------------
# signals, histograms, thresholds, agreement
# ---------------------------------------------------------------------------------------------
def _fade(c, steady_ok=False):
    def f(F):
        if 'fade' not in F:
            return None
        v = F['fade'][c]
        if v[4] > 0.9 and not steady_ok:           # covered for the whole body: a plain-colour background line
            return 0.0, None
        return v[3], v[6]
    return f


def _shake(axis, mode):
    """mode 'quake': card region and background strips oscillate together (same swing run, similar size) while the
    UI bar stays still: the whole card shakes. mode 'motion': the card oscillates and the strips do not (character
    motion, card-in bounce)."""
    def f(F):
        if 'sh_card_x' not in F:
            return None
        c, st, u = F['sh_card_' + axis], F['sh_strips_' + axis], F['sh_ui_' + axis]
        if c[0] < 3 or u[0] >= 3:
            return 0.0, None
        together = (st[0] >= 3 and st[1] >= 4 and 0.6 <= c[1] / max(st[1], 1e-6) <= 1.6
                    and abs((c[2] or 0) - (st[2] or 0)) < 0.4)
        if mode == 'quake':
            return (min(c[1], st[1]), c[2]) if together else (0.0, None)
        return (c[1], c[2]) if (not together and st[0] < 3) else (0.0, None)
    return f


def _get(key, idx=None, t_rel=None):
    def f(F):
        v = F.get(key)
        if v is None:
            return None
        if idx is not None:
            v = v[idx]
        return (0.0 if v is None else v), t_rel
    return f


# name -> (function, sheet rate fps, sheet start offset before the event, description)
SIGNALS = collections.OrderedDict([
    ('shake_x', (_shake('x', 'quake'), 15, 0.15, 'card AND background strips oscillate together horizontally (3+ alternating swings, overlapping runs), UI bar still; score = largest swing px')),
    ('shake_y', (_shake('y', 'quake'), 15, 0.15, 'same, vertical')),
    ('motion_x', (_shake('x', 'motion'), 15, 0.15, 'card oscillates horizontally while the background strips stay still (character motion, card-in)')),
    ('motion_y', (_shake('y', 'motion'), 15, 0.15, 'same, vertical')),
    ('fade_black', (_fade('black'), 5, 1.0, 'share of panel near black in the 1.5 s before / after the key t or the last second (not whole-body black)')),
    ('fade_white', (_fade('white'), 5, 1.0, 'same, white')),
    ('fade_red', (_fade('red'), 5, 1.0, 'same, red')),
    ('fade_blue', (_fade('blue'), 5, 1.0, 'same, blue')),
    ('fade_yellow', (_fade('yellow'), 5, 1.0, 'same, yellow')),
    ('profile_dE_z', (lambda F: None if (F.get('choice') or F.get('bg_changed') or F.get('dE_z') is None) else (F['dE_z'], 1.0), 2, 0.0, 'colour of the background strips against the same background in other lines (robust z of CIELAB distance); choice lines and lines that change background are left out (the choice bar and the fade recolour the strips)')),
    ('flash', (lambda F: None if 'flash' not in F else (F['flash'][0], F['flash'][4]), 10, 0.4, 'brightest short peak of the background strips luminance against the frames 0.27 s either side (card-only peaks are character lighting and are kept in the raw flash field)')),
    ('overlay_strip', (_get('e_strip_head_ratio', None, 0.9), 10, 0.5, 'frame-difference energy of the background strips 0.4-1.5 s into the line, against that background elsewhere')),
    ('overlay_mid', (_get('e_mid_ratio', None, 0.9), 10, 0.5, 'frame-difference energy of the card region over the line, against all lines')),
    ('telop', (_get('telop', 0, None), 3, 0.5, 'template match of the 分岐発生 banner text')),
    ('wait_gap', (_get('txt_zero_run', None, None), 2, 3.0, 'longest run (s) without any text in the bubble, 3 s before to 1.5 s after the key t')),
])


def table(sightings):
    """signal -> {key: (score, t_rel)} over sightings that were measured (and are card view)."""
    tab = {n: {} for n in SIGNALS}
    for k, F in sightings.items():
        if F.get('movie') or F.get('nonadv_body', 0) > 0.2:
            continue
        for n, (fn, _, _, _) in SIGNALS.items():
            r = fn(F)
            if r is not None and r[0] is not None:
                tab[n][k] = r
    return tab


def ascii_hist(vals, edges, width=40):
    h, _ = np.histogram(vals, bins=edges)
    mx = max(h.max(), 1)
    lines = []
    for i, c in enumerate(h):
        lo, hi = edges[i], edges[i + 1]
        lines.append(f'  [{lo:>8.3g}, {hi:>8.3g})  {c:>6d}  ' + '#' * int(round(width * np.log1p(c) / np.log1p(mx))))
    return '\n'.join(lines)



# thresholds read off the histograms (see docs/notes/d4-event-survey.md): score >= value counts as an event
THRESH = {
    'shake_x': 6.0, 'shake_y': 6.0, 'motion_x': 8.0, 'motion_y': 8.0,
    'fade_black': 0.7, 'fade_white': 0.6, 'fade_red': 0.1, 'fade_blue': 0.1, 'fade_yellow': 0.1,
    'profile_dE_z': 5.0, 'flash': 40.0, 'overlay_strip': 32.0, 'overlay_mid': 3.0,
    'telop': 0.6, 'wait_gap': 1.5, 'dur_resid': 1.0,
}
HIST_EDGES = {
    'shake_x': [0, 0.001, 4, 6, 8, 12, 16, 24, 32, 48, 100], 'shake_y': [0, 0.001, 4, 6, 8, 12, 16, 24, 32, 48, 100],
    'motion_x': [0, 0.001, 4, 6, 8, 12, 16, 24, 32, 48, 100], 'motion_y': [0, 0.001, 4, 6, 8, 12, 16, 24, 32, 48, 100],
    'fade_black': [0, 0.001, .05, .1, .15, .2, .4, .7, 1, 2, 4, 10], 'fade_white': [0, 0.001, .1, .2, .4, .6, .7, 1, 2, 5],
    'fade_red': [0, 0.001, .1, 1], 'fade_blue': [0, 0.001, .1, 1], 'fade_yellow': [0, 0.001, .1, 1],
    'profile_dE_z': [-5, 0, 1, 2, 3, 5, 8, 13, 20, 50], 'flash': [0, 2, 5, 10, 20, 40, 80, 160, 300],
    'overlay_strip': [0, .5, 1, 2, 4, 8, 16, 32, 64, 400], 'overlay_mid': [0, .5, .8, 1.2, 1.6, 2, 3, 5, 16],
    'telop': [-1, .3, .5, .6, .7, .8, .9, 1.01], 'wait_gap': [0, .05, .1, .2, .4, .7, 1, 1.5, 2, 3, 3.01],
    'dur_resid': [-30, -2, -1, -.5, -.25, .25, .5, 1, 2, 4, 8, 40],
}
SHEET_SIGNALS = ['shake_x', 'shake_y', 'fade_black', 'fade_white', 'profile_dE_z', 'flash', 'overlay_strip',
                 'overlay_mid', 'telop', 'wait_gap', 'dur_resid']


def add_wait_model(out):
    """Duration against text length on the auto-mode recordings: dur = a * chars + b, residual per line."""
    for F in out.values():
        F.pop('dur_resid', None)
    rows = [(k, F['chars'], F['dur']) for k, F in out.items()
            if F.get('fam') == 'k' and F.get('dur') is not None and not F['movie'] and not F['choice']
            and F['chars'] > 0 and F['dur'] < 40 and not F['voiced'] and F.get('nonadv_body', 0) <= 0.2
            and not F.get('scene_end') and not F.get('next_movie')]
    if len(rows) < 50:
        return None
    c = np.array([r[1] for r in rows], float)
    du = np.array([r[2] for r in rows])
    A = np.vstack([c, np.ones_like(c)]).T
    coef = np.linalg.lstsq(A, du, rcond=None)[0]
    for _ in range(5):
        r = du - A @ coef
        m = np.abs(r) < 2 * np.median(np.abs(r)) * 1.4826 + 0.5
        coef = np.linalg.lstsq(A[m], du[m], rcond=None)[0]
    r = du - A @ coef
    for (k, _, _), x in zip(rows, r):
        out[k]['dur_resid'] = rl(x, 2)
    return dict(a=float(coef[0]), b=float(coef[1]), mad=float(np.median(np.abs(r - np.median(r))) * 1.4826), n=len(rows))


def all_signals(out):
    tab = table(out)
    tab['dur_resid'] = {k: (F['dur_resid'], 0.0) for k, F in out.items() if 'dur_resid' in F}
    return tab


def flagged(tab, name, k):
    r = tab[name].get(k)
    return None if r is None else r[0] >= THRESH[name]


def line_id(F):
    return (F['section'], F['scenario_id'])


def pair_stats(out, tab, name):
    """Agreement of the event flag between two sightings of the same line."""
    res = {}
    seen = set()
    for kind in ('all', 'k-sb', 'sb-sb', 'k-k'):
        res[kind] = dict(pairs=0, first=0, second=0, both=0, either=0)
    xs, ys = [], []
    for k, F in out.items():
        for p in F['partners']:
            if p not in out or (p, k) in seen:
                continue
            seen.add((k, p))
            f1, f2 = flagged(tab, name, k), flagged(tab, name, p)
            if f1 is None or f2 is None:
                continue
            fa, fb = F.get('fam'), out[p].get('fam')
            kind = '-'.join(sorted([fa, fb], key=lambda x: (x != 'k', x))) if fa and fb else None
            for kk in ('all', kind):
                if kk in res:
                    r = res[kk]
                    r['pairs'] += 1; r['first'] += f1; r['second'] += f2; r['both'] += f1 and f2; r['either'] += f1 or f2
            xs.append(tab[name][k][0]); ys.append(tab[name][p][0])
    for r in res.values():
        r['jaccard'] = rl(r['both'] / r['either'], 3) if r['either'] else None
        n_flag = r['first'] + r['second']
        r['p_second_given_first'] = rl(2 * r['both'] / n_flag, 3) if n_flag else None
    if len(xs) > 5:
        from math import isnan
        rx = np.argsort(np.argsort(xs)); ry = np.argsort(np.argsort(ys))
        res['spearman'] = rl(np.corrcoef(rx, ry)[0, 1], 3)
    return res


def cmd_report(args):
    data = json.load(open(OUT_JSON, encoding='utf-8'))
    out = data['sightings']
    model = add_wait_model(out)
    tab = all_signals(out)
    rep = dict(wait_model=model, thresholds=THRESH, signals={})
    lines = []
    pr = lambda *a: lines.append(' '.join(str(x) for x in a))
    n_ok = len(tab['shake_x'])
    pr(f'sightings measured as ADV card view: {n_ok} of {len(out)} (rest: anime clips / battle / no frames)')
    fam_n = collections.Counter(out[k].get('fam') for k in tab['shake_x'])
    pr('by recording family:', dict(fam_n))
    if model:
        pr(f"wait model on the auto-mode recordings: dur = {model['a']:.3f} * chars + {model['b']:.2f} s (MAD {model['mad']:.2f}, {model['n']} lines)")
    for name in SIGNALS.keys() | {'dur_resid'}:
        pass
    for name in list(SIGNALS) + ['dur_resid']:
        t = tab[name]
        if not t:
            continue
        v = np.array([x[0] for x in t.values()], float)
        thr = THRESH[name]
        above = [k for k in t if t[k][0] >= thr]
        byfam = collections.Counter(out[k].get('fam') for k in above)
        lines_above = len({line_id(out[k]) for k in above})
        ps = pair_stats(out, tab, name)
        h, e = np.histogram(v, bins=HIST_EDGES[name])
        rep['signals'][name] = dict(n=len(v), threshold=thr, above=len(above), above_by_family=dict(byfam),
                                    lines_above=lines_above, hist_edges=[float(x) for x in e], hist=[int(x) for x in h],
                                    pair_agreement=ps)
        pr(f'\n== {name}: {SIGNALS[name][3] if name in SIGNALS else "sighting duration minus the text-length model (auto-mode recordings only), s"}')
        pr(f'   n={len(v)}  threshold {thr}  above: {len(above)} sightings ({lines_above} distinct lines), by family {dict(byfam)}')
        pr(ascii_hist(v, HIST_EDGES[name]))
        for kind in ('all', 'k-sb', 'sb-sb'):
            r = ps[kind]
            if r['pairs']:
                pr(f"   two sightings ({kind}): {r['pairs']} pairs, flagged first {r['first']} second {r['second']} both {r['both']}, "
                   f"agreement (both/either) {r['jaccard']}, P(other flagged | one flagged) {r['p_second_given_first']}")
        if 'spearman' in ps:
            pr(f"   score rank correlation between the two sightings: {ps['spearman']}")
    # anchors
    pr('\n== anchors (rate of each flag on lines with the known command or effect, against all lines)')
    anchors = collections.defaultdict(list)
    for k, F in out.items():
        for a in F['anchors']:
            anchors[a].append(k)
    base = {n: np.mean([flagged(tab, n, k) for k in tab[n]]) for n in tab if tab[n]}
    pr('   anchor                          n  ' + '  '.join(f'{n[:11]:>11}' for n in tab if tab[n]))
    pr('   all measured lines             ' + f'{n_ok:>5}  ' + '  '.join(f'{base[n]:>11.3f}' for n in tab if tab[n]))
    rep['anchors'] = {}
    for a, ks in sorted(anchors.items()):
        ks = [k for k in ks if k in tab['shake_x']]
        if not ks:
            continue
        row = {}
        for n in tab:
            fl = [flagged(tab, n, k) for k in ks if k in tab[n]]
            row[n] = rl(np.mean(fl), 3) if fl else None
        rep['anchors'][a] = dict(n=len(ks), rates=row)
        pr(f'   {a[:30]:<30} {len(ks):>5}  ' + '  '.join(f'{(row[n] if row[n] is not None else float("nan")):>11.3f}' for n in tab if tab[n]))
    # flags into the survey json
    for k, F in out.items():
        F['sig'] = {n: [rl(tab[n][k][0], 3), rl(tab[n][k][1], 2) if tab[n][k][1] is not None else None] for n in tab if k in tab[n]}
        F['flags'] = [n for n in tab if k in tab[n] and tab[n][k][0] >= THRESH[n]]
    data['meta']['thresholds'] = THRESH
    data['meta']['wait_model'] = model
    json.dump(data, open(OUT_JSON, 'w', encoding='utf-8'), ensure_ascii=False)
    json.dump(rep, open(os.path.join(DETECT, 'events_survey_report.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    txt = '\n'.join(lines)
    open(os.path.join(SCRATCH, 'report.txt'), 'w', encoding='utf-8').write(txt)
    print(txt)


def event_time(name, k, F, tab):
    """Absolute time (s in the recording) to centre a sheet on."""
    t = F['t']
    r = tab[name].get(k)
    if name == 'telop':
        return t + (F['telop'][2] if F['telop'][2] is not None else 0)
    if name == 'wait_gap':
        return t
    if name == 'dur_resid':
        return t
    if name == 'overlay_strip':
        return t + 0.9
    if name == 'overlay_mid':
        return t + 1.0
    if name == 'profile_dE_z':
        return t + 1.0
    return t + (r[1] if r and r[1] is not None else 0.0)


def sheet_params(name, F, t_ev):
    """(start s, rate fps) of the 8 frames."""
    if name in ('shake_x', 'shake_y', 'motion_x', 'motion_y'):
        return t_ev - 0.15, 15
    if name.startswith('fade'):
        return t_ev - 0.8, 5
    if name == 'flash':
        return t_ev - 0.4, 10
    if name in ('overlay_strip', 'overlay_mid'):
        return t_ev - 0.5, 10
    if name == 'telop':
        return t_ev - 0.3, 3
    if name == 'profile_dE_z':
        return F['t'], 2
    if name == 'wait_gap':
        return F['t'] - 3.0, 8 / 4.5
    if name == 'dur_resid':
        span = min(F['dur'] or 8, 12)
        return F['t'], 8 / max(span, 1)
    return t_ev, 5


def cmd_sheets(args):
    data = json.load(open(OUT_JSON, encoding='utf-8'))
    out = data['sightings']
    add_wait_model(out)
    tab = all_signals(out)
    rng = random.Random(7)
    names = args.signals.split(',') if args.signals else SHEET_SIGNALS
    index = {}
    for name in names:
        thr = THRESH[name]
        items = sorted(((r[0], k) for k, r in tab[name].items()), reverse=True)
        seen, dedup = set(), []
        for sc, k in items:
            lid = line_id(out[k])
            if lid in seen:
                continue
            seen.add(lid)
            dedup.append((sc, k))
        above = [x for x in dedup if x[0] >= thr]
        strong = above[:15]
        taken = {k for _, k in strong}
        rest = [x for x in dedup if x[1] not in taken]
        near = sorted(rest, key=lambda x: abs(x[0] - thr))[:15]
        taken |= {k for _, k in near}
        below = [x for x in dedup if x[0] < thr and x[1] not in taken]
        rnd = rng.sample(below, min(15, len(below)))
        index[name] = {}
        for grp, sel in (('strongest', strong), ('threshold', sorted(near, reverse=True)), ('below', rnd)):
            index[name][grp] = []
            for i, (sc, k) in enumerate(sel):
                F = out[k]
                t_ev = event_time(name, k, F, tab)
                start, rate = sheet_params(name, F, t_ev)
                fn = os.path.join(SHEETS, name, f'{grp}_{i:02d}_{F["video"]}_{F["t"]:.1f}.jpg')
                extra = None
                if name == 'profile_dE_z':
                    extra = ref_tile(out, F)
                label = f'{name} {grp} score {sc:.3g} | {k} sec {F["section"][:-5]} id {F["scenario_id"]} bg {F["bg"]}'
                make_sheet(F['video'], start, rate, label, fn, extra=extra)
                index[name][grp].append(dict(key=k, score=sc, file=os.path.relpath(fn, DETECT).replace('\\', '/')))
        print(name, {g: len(v) for g, v in index[name].items()}, flush=True)
    path = os.path.join(SHEETS, 'index.json')
    old = json.load(open(path, encoding='utf-8')) if os.path.exists(path) else {}
    old.update(index)
    json.dump(old, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def ref_tile(out, F):
    """A frame of the same background from the sighting closest to the group's median colour."""
    best, bd = None, 1e9
    for k, G in out.items():
        if G.get('bg') == F['bg'] and G.get('fam') == F.get('fam') and G.get('dE') is not None and G is not F and not G.get('movie'):
            if G['dE'] < bd:
                best, bd = G, G['dE']
    if best is None:
        return None
    tiles = grab_tiles(best['video'], best['t'] + 1.0, 1, 1)
    return [('ref ' + best['video'][:10] + f" {best['t']:.0f}s", tiles[0])] if tiles else None


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('stage')
    ap.add_argument('--videos')
    ap.add_argument('--procs', type=int, default=4)
    ap.add_argument('--signals')
    a = ap.parse_args()
    if a.stage == 'tracks':
        cmd_tracks(a)
    elif a.stage == 'features':
        cmd_features(a)
    elif a.stage == 'report':
        cmd_report(a)
    elif a.stage == 'sheets':
        cmd_sheets(a)
    elif a.stage == 'all':
        cmd_tracks(a)
        cmd_features(a)
        cmd_report(a)
        cmd_sheets(a)
