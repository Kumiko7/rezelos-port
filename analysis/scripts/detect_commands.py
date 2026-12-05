"""D4 command detectors: setjunction (分岐発生 banner) and wipeout/wipein (black screen wipes).

Reads the per-frame tracks that survey_events.py makes (survey_events.py tracks; stored in its scratch folder,
not in the repo) and the annotated sections, writes
  archive/detect/commands_detect.json  raw per-sighting / per-line measurements and histograms
  archive/detect/commands.json         the overlay apply_detections.py reads (keyed by line key "video|t" of _src)
Nothing under archive/scenario or archive/rebuild is touched here. docs/notes/d4-junction-wipes.md has the evidence.

stages (all CPU):
  python detect_commands.py detect     measure, classify, write both files
  python detect_commands.py sheets     montages of 20 random positives and 20 near-threshold negatives per detector
  python detect_commands.py fit        wipe length fit / validation (printed)

setjunction. The banner's template (survey_events.telop_template) is matched per frame. A banner run is a union of
the 1.2 s pulses (gaps up to 1.5 s). A choice line shows it when a run of at least BANNER_FRAMES frames above
BANNER_CORR starts within -1..8 s of the line's key t (the first OCR read of its text). Single frames above the
threshold on other lines are template blips. Slot 2 (docs/notes/d4-junction-wipes.md: the client only sets a flag,
View.ShowUI draws the telop together with the choice UI).

wipe. A cover frame is >= 85% of the panel near black with the points bar flat (survey_events). A black run is
>= WIPE_MIN s of cover frames (gaps of 2 frames closed). Between two consecutive line sightings A -> B of one
recording (<= MAX_GAP s apart) a run that starts after A's text began (+0.5 s) and before B's text (+0.3 s)
belongs to line B: the wipe starts when the player has finished A (the auto interval), i.e. when B starts, so it
is B's command[0] (wipeout); the picture comes back with B's card already in place, command[1] (wipein).
Contexts: clip (B is a movie line), after_clip, scene (B opens a new scene or section) and mid. Only mid fades are
commands: clip lead-ins and scene changes are the engine's (docs/notes/d4-junction-wipes.md).
"""
import argparse, bisect, collections, glob, json, os, random, subprocess, sys
import numpy as np
import cv2

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import survey_events as se

ROOT = se.ROOT
DETECT = se.DETECT
CI = se.CI
FPS = 30.0
SCRATCH = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive', 'work', 'commands'))   # 2026-11-20: was an old session's temp folder; archive/work is git-ignored and kept

BANNER_CORR = 0.6          # survey_events THRESH['telop']
BANNER_FRAMES = 30         # frames above it in one run (1 s); the template blips on other lines are 1-2 frames
BANNER_GAP = 45            # frames (1.5 s) between pulses of one run
BANNER_WIN = (-1.0, 8.0)   # s from the line's t in which the run must start

WIPE_MIN = 0.7             # s of full cover: the card change's own dim is < 0.5 s (histogram in the note)
WIPE_GAP = 2               # frames closed inside a run
MAX_GAP = {'k': 20.0, 'sb': 15.0}   # s between two sightings still treated as neighbours (the 99.5th percentile of the
                                    # gaps of mid-scene boundaries is 16 s at x1 and 15 s at x5): a longer gap hides a line the OCR missed
START_AFTER = 0.5          # s after A's t before a run counts (A's own card dim)
START_BEFORE = 0.3         # s after B's t
FULL = 0.85
SWEEP_STD = 0.3
HELD_MIN = 0.18            # s of full cover over the card view with the text bubble still drawn: a wipe lies under the text panel (0.2-0.63 s
                           # measured), the engine's fades (card change, clip lead-in, scene change) take the bubble along (0.0-0.17 s)
RAMP_MIN = 0.3             # s: a wipe's ramp (cover rising to full before the run, or falling after it) is at least this long at
                           # x1 (measured 0.33-0.57 s); a hard cut to black (anime pictures, the prologue) has none (0.0-0.07 s)


def runs_of(mask, gap=0):
    idx = np.nonzero(mask)[0]
    out = []
    for i in idx:
        if out and i - out[-1][1] <= gap + 1:
            out[-1][1] = i
            out[-1][2] += 1
        else:
            out.append([i, i, 1])
    return out


_tr = {}


def track(v):
    if v not in _tr:
        _tr[v] = np.load(os.path.join(se.TRACKS, v + '.npy'))
    return _tr[v]


def line_key(l):
    s = l['_src']
    return f"{s['video']}|{s['t']}"


def fam(v):
    return 'k' if v[0].isdigit() else 'sb'


def is_phone(v):
    # the story channel's phone captures (chapters 5-8): that client shows choices as a swipe picker and never draws the
    # 分岐発生 banner (2026-11-27: max template correlation 0.47-0.50 on all 24 route sightings, none on the frames)
    return v.startswith('st_')


def rl(x, k=2):
    return None if x is None else round(float(x), k)


def is_movie(l):
    return bool(l.get('video')) or l.get('scenario_type') != 1


# ---------------------------------------------------------------------------------------------
# setjunction
# ---------------------------------------------------------------------------------------------
def banner_runs(v):
    te = track(v)[:, CI['telop']]
    return [(a / FPS, b / FPS, n) for a, b, n in runs_of(te >= BANNER_CORR, BANNER_GAP)]


def junction(lines, by_video):
    runs = {v: banner_runs(v) for v in by_video}
    out = {}
    all_choice_sights = collections.defaultdict(list)
    attributed = set()
    for L in lines:
        l = L['line']
        s = l['_src']
        if not (s.get('choices') or s.get('choice')) or s.get('t') is None:
            continue
        ch = s.get('choice')
        rec = dict(key=line_key(l), section=L['sec'], idx=L['idx'], scenario_id=l['scenario_id'],
                   has_choice_record=bool(ch), route=bool((ch or {}).get('route')), branches=len(l['branch_list']),
                   next_ids=len({b['transition_list'][0]['next_scenario_id'] for b in l['branch_list']}), sightings=[])
        for v, t in L['sights']:
            tr = track(v)
            n_here = [(a, b, n) for a, b, n in runs[v] if BANNER_WIN[0] <= a - t <= BANNER_WIN[1]]
            best = max(n_here, key=lambda r: r[2]) if n_here else None
            for a, b, n in runs[v]:
                if BANNER_WIN[0] <= a - t <= BANNER_WIN[1] and n >= BANNER_FRAMES:
                    attributed.add((v, round(a, 2)))
            i0, i1 = max(int((t - 1) * FPS), 0), min(int((t + 16) * FPS), len(tr))
            te = tr[i0:i1, CI['telop']]
            sg = dict(video=v, t=t, frames=best[2] if best else 0, run_start=rl(best[0] - t) if best else None,
                      run_len=rl(best[1] - best[0]) if best else None, max_corr=rl(te.max() if len(te) else 0, 3),
                      banner=bool(best and best[2] >= BANNER_FRAMES), fam=fam(v), phone=is_phone(v))
            rec['sightings'].append(sg)
        out[rec['key']] = rec
    unattributed = [dict(video=v, start=rl(a), frames=n) for v, R in runs.items() for a, b, n in R
                    if n >= BANNER_FRAMES and (v, round(a, 2)) not in attributed]
    return out, unattributed, runs


def junction_slot_evidence(lines, by_video, jn):
    """For the sightings in the auto-mode recordings (x1): when the banner starts relative to the text finishing
    (the text-energy plateau) and to the choice UI opening (the purple slider bar)."""
    rows = []
    for rec in jn.values():
        for sg in rec['sightings']:
            if not sg['banner'] or sg['fam'] != 'k':
                continue
            tr = track(sg['video'])
            t = sg['t']
            i0, i1 = int((t - 1) * FPS), int((t + 16) * FPS)
            if i1 > len(tr):
                continue
            tx, bd = tr[i0:i1, CI['txt']], tr[i0:i1, CI['band']]
            mx = tx[30:].max()
            hit = np.nonzero(tx[30:] >= 0.9 * mx)[0]
            plateau = hit[0] / FPS if len(hit) else None
            # the slider band (purple share > 0.1) first seen at or after the text plateau
            lo = int(((plateau or 0)) * FPS) + 30 - 15
            bidx = np.nonzero(bd[max(lo, 0):] > 0.1)[0]
            band_t = (bidx[0] + max(lo, 0)) / FPS - 1 if len(bidx) else None
            rows.append(dict(video=sg['video'], t=t, banner_start=sg['run_start'], text_done=rl(plateau), ui_open=rl(band_t),
                             banner_minus_ui=rl(sg['run_start'] - band_t) if band_t is not None else None,
                             banner_minus_text_done=rl(sg['run_start'] - plateau) if plateau is not None else None))
    return rows


# ---------------------------------------------------------------------------------------------
# wipes
# ---------------------------------------------------------------------------------------------
def black_runs(v):
    tr = track(v)
    # phone captures (st_*) keep bottom UI buttons drawn over black wipes (ustd ~ 72), so only require ustd < 6 on desktop captures
    full = (tr[:, CI['cov_black']] >= FULL) if is_phone(v) else ((tr[:, CI['cov_black']] >= FULL) & (tr[:, CI['ustd']] < 6))
    return [(a / FPS, (b - a + 1) / FPS) for a, b, n in runs_of(full, WIPE_GAP)]


def bubble_held(tr, a_s, d_s):
    """Seconds in [run start - 0.4 s, run end + 0.4 s] where the card view is black (>= 85% near black) and the text bubble
    region still has contrast (grey std >= 15)."""
    i0, i1 = int(round(a_s * FPS)), int(round((a_s + d_s) * FPS))
    seg = tr[max(i0 - 12, 0):i1 + 12]
    return float(((seg[:, CI['cov_black']] >= FULL) & (seg[:, CI['bstd']] >= 15)).sum() / FPS)


def ramp_times(tr, a_s, d_s):
    """Length of the wipe-out (from the first frame the cover leaves its level before the run to the first full
    frame) and of the wipe-in (from the last full frame to the frame the cover settles), in s. Cover is the share of
    near-black pixels (cov_black); the level before / after is the median of 0.8 s that are 0.3-1.1 s outside the run."""
    cov = tr[:, CI['cov_black']]
    i0, i1 = int(round(a_s * FPS)), int(round((a_s + d_s) * FPS))
    pre = np.median(cov[max(i0 - 33, 0):max(i0 - 9, 1)]) if i0 > 10 else 0.0
    post = np.median(cov[min(i1 + 20, len(cov) - 1):min(i1 + 44, len(cov))]) if i1 + 21 < len(cov) else pre
    j = i0 - 1
    while j > 0 and cov[j] > pre + 0.04 and i0 - j < 60:
        j -= 1
    out_len = (i0 - j - 1) / FPS
    k = i1
    while k < len(cov) - 1 and cov[k] > post + 0.04 and k - i1 < 90:
        k += 1
    in_len = (k - i1) / FPS
    return out_len, in_len, pre, post


def decode_window(v, start, dur):
    """Panel frames (204x270 BGR) of [start, start+dur) at 30 fps."""
    cmd = [se.FFMPEG, '-v', 'error', '-ss', f'{max(start, 0):.3f}', '-i', os.path.join(se.REC, v + '.mp4'), '-t', f'{dur:.3f}',
           '-vf', f'crop={se.PW}:{se.PH}:{se.PX}:0,scale={se.W4}:{se.H4}:flags=area', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-']
    raw = subprocess.run(cmd, stdout=subprocess.PIPE).stdout
    fsz = se.W4 * se.H4 * 3
    return np.frombuffer(raw[:len(raw) // fsz * fsz], np.uint8).reshape(-1, se.H4, se.W4, 3)


CARD = (62, 237, 0, 204)       # card view rows (1/4 scale); the bubble and the bars are left out


def wipe_type(v, a, d):
    """What the transition looks like, from the frames of the wipe-out and wipe-in in which 25-75% of the card view is
    black. sweep: the black share per column is a step (an edge moving across, with streaks): the median column-share
    std over those frames is >= SWEEP_STD (a step is 0.5, random patches or a uniform fade are below 0.3).
    other: patchy or fade (not told apart: patches keep the picture's brightness but the polygons have grey levels, so
    brightness does not separate them). unknown: fewer than 2 such frames (the x5 recordings step through a wipe in 3-5 frames)."""
    fr = decode_window(v, a - 1.0, d + 2.6)
    if len(fr) < 10:
        return dict(type='unknown', frames=0)
    y0, y1, x0, x1 = CARD
    black = fr[:, y0:y1, x0:x1].max(3) < 24
    cover = black.mean((1, 2))
    stds, dirs = [], []
    for j in range(len(fr)):
        if 0.25 <= cover[j] <= 0.75:
            p = black[j].mean(0)
            stds.append(float(p.std()))
            dirs.append(float(p[-30:].mean() - p[:30].mean()))
    if len(stds) < 2:
        return dict(type='unknown', frames=len(stds))
    cs = float(np.median(stds))
    return dict(type='sweep' if cs >= SWEEP_STD else 'other', col_std=rl(cs, 3), edge_dir=rl(np.median(dirs), 2), frames=len(stds))


def boundaries(lines, by_video):
    """Per recording, per consecutive pair of line sightings A -> B: context and the longest black run that starts
    between them."""
    out = []
    for v, D in sorted(by_video.items()):
        ts = sorted(D)
        runs = black_runs(v)
        starts = np.array([a for a, _ in runs]) if runs else np.zeros(0)
        for i in range(len(ts) - 1):
            LA, LB = D[ts[i]], D[ts[i + 1]]
            sa, sb = LA['line']['_src'], LB['line']['_src']
            gap = ts[i + 1] - ts[i]
            if gap > MAX_GAP[fam(v)]:
                continue
            lo, hi = ts[i] + START_AFTER, ts[i + 1] + START_BEFORE
            inside = [(a, d) for a, d in runs if lo <= a <= hi]
            long_ = [r for r in inside if r[1] >= WIPE_MIN]
            best = max(inside, key=lambda r: r[1]) if inside else None
            new_scene = LA['sec'] != LB['sec'] or sa.get('scene') != sb.get('scene')
            ctx = 'clip' if is_movie(LB['line']) else ('after_clip' if is_movie(LA['line']) else ('scene' if new_scene else 'mid'))
            out.append(dict(video=v, tA=ts[i], tB=ts[i + 1], gap=rl(gap, 1), ctx=ctx, keyB=line_key(LB['line']),
                            lineB=(LB['sec'], LB['idx']), lineA=(LA['sec'], LA['idx']),
                            chars=len(''.join((LA['line'].get('msg_text') or '').split())), voiced=bool(LA['line'].get('voice')),
                            choiceA=bool(sa.get('choices') or sa.get('choice')),
                            run=[rl(long_[0][0]), rl(long_[0][1])] if long_ else None, n_long=len(long_),
                            max_run=rl(best[1]) if best else 0.0, max_run_at=rl(best[0]) if best else None))
    return out


def wait_model(bnds):
    """Auto-mode interval (the survey's wait model): the time from A's t to the end of A's wait is
    a * chars + b; fitted here on mid boundaries without a wipe in the x1 recordings (voiced lines and choices out)."""
    rows = [(b['chars'], b['tB'] - b['tA']) for b in bnds if b['ctx'] == 'mid' and fam(b['video']) == 'k' and not b['run']
            and not b['voiced'] and not b['choiceA'] and b['chars'] > 0 and b['gap'] < 20]
    c = np.array([r[0] for r in rows], float)
    du = np.array([r[1] for r in rows])
    A = np.vstack([c, np.ones_like(c)]).T
    coef = np.linalg.lstsq(A, du, rcond=None)[0]
    for _ in range(5):
        r = du - A @ coef
        m = np.abs(r) < 2 * np.median(np.abs(r)) * 1.4826 + 0.5
        coef = np.linalg.lstsq(A[m], du[m], rcond=None)[0]
    return float(coef[0]), float(coef[1]), len(rows)


def line_class(bs):
    """A line is judged by its strongest context over all sightings: a line that follows a clip in the data is a
    clip lead-in wherever it is seen (the x5 recordings do not show every clip as a line, so there the clip's fade sits
    between two ordinary lines)."""
    c = {b['ctx'] for b in bs}
    for k in ('clip', 'after_clip', 'mid', 'scene'):
        if k in c:
            return k
    return 'mid'


def wipes(lines, by_video, bnds):
    """Per line B: fade evidence over its sightings (only lines with a fade in at least one sighting)."""
    a_, b_, n_ = wait_model(bnds)
    per = collections.defaultdict(list)
    for b in bnds:
        per[b['keyB']].append(b)
    out = {}
    for key, bs in per.items():
        if not any(b['run'] for b in bs):
            continue
        rec = dict(key=key, lineB=bs[0]['lineB'], cls=line_class(bs), sightings=[])
        for b in bs:
            tr = track(b['video'])
            sg = dict(video=b['video'], tB=b['tB'], tA=b['tA'], ctx=b['ctx'], fam=fam(b['video']), run=b['run'], max_run=b['max_run'],
                      lineA=b['lineA'])
            if b['run']:
                a, d = b['run']
                o, i, pre, post = ramp_times(tr, a, d)
                held = bubble_held(tr, a, d)
                sg.update(out_len=rl(o), in_len=rl(i), kind='ramp' if max(o, i) >= RAMP_MIN else 'cut', bubble_held=rl(held),
                          wipe_like=bool(max(o, i) >= RAMP_MIN and held >= HELD_MIN), start_after_A=rl(a - b['tA']),
                          start_vs_wait=rl(a - b['tA'] - (a_ * b['chars'] + b_)) if not b['voiced'] and not b['choiceA'] else None,
                          t_end_to_B=rl(b['tB'] - a - d))
            rec['sightings'].append(sg)
        rec['ctxs'] = sorted({b['ctx'] for b in bs})
        out[key] = rec
    return out, dict(a=a_, b=b_, n=n_)


def unattributed_runs(by_video, bnds):
    """Black runs >= WIPE_MIN that no boundary window holds (before the first line, after the last, in a gap too long
    to attribute, or in a window of a pair that was dropped)."""
    held = collections.defaultdict(list)
    for b in bnds:
        held[b['video']].append((b['tA'] + START_AFTER, b['tB'] + START_BEFORE))
    out = collections.Counter()
    for v in by_video:
        for a, d in black_runs(v):
            if d >= WIPE_MIN and not any(lo <= a <= hi for lo, hi in held[v]):
                out[fam(v)] += 1
    return dict(out)


# ---------------------------------------------------------------------------------------------
# detect: write the raw file and the overlay
# ---------------------------------------------------------------------------------------------
def hist(vals, edges):
    h, e = np.histogram(vals, bins=edges)
    return dict(edges=[float(x) for x in e], counts=[int(x) for x in h])


def cmd_detect(args):
    lines, by_video = se.load_lines()
    jn, unattributed, _ = junction(lines, by_video)
    slot_rows = junction_slot_evidence(lines, by_video, jn)
    bnds = boundaries(lines, by_video)
    wp, model = wipes(lines, by_video, bnds)
    # histogram inputs
    j_scores = [sg['frames'] for r in jn.values() for sg in r['sightings']]
    run_lens = {f: [d for v in by_video if fam(v) == f for a, d in black_runs(v)] for f in ('k', 'sb')}
    # wipe types of the mid-context fades
    ctx_count = collections.defaultdict(lambda: collections.Counter())
    for b in bnds:
        ctx_count[(fam(b['video']), b['ctx'])]['all'] += 1
        ctx_count[(fam(b['video']), b['ctx'])]['fade'] += bool(b['run'])
    for key, rec in wp.items():
        for sg in rec['sightings']:
            if sg['run'] and sg['ctx'] == 'mid' and rec['cls'] == 'mid' and sg.get('wipe_like'):
                sg['wipe'] = wipe_type(sg['video'], *sg['run'])
        for sg in rec['sightings']:
            sg['cls'] = rec['cls']
    raw = dict(
        params=dict(BANNER_CORR=BANNER_CORR, BANNER_FRAMES=BANNER_FRAMES, BANNER_GAP=BANNER_GAP, BANNER_WIN=BANNER_WIN, WIPE_MIN=WIPE_MIN,
                    MAX_GAP=MAX_GAP, START_AFTER=START_AFTER, START_BEFORE=START_BEFORE, FULL=FULL),
        junction=dict(lines=jn, unattributed_runs=unattributed, slot_evidence=slot_rows,
                      hist_frames=hist(j_scores, [0, 1, 2, 3, 5, 10, 20, 30, 60, 100, 200])),
        wipes=dict(lines=wp, wait_model=model, unattributed_runs=unattributed_runs(by_video, bnds), boundaries_by_context={f'{k[0]}|{k[1]}': dict(v) for k, v in ctx_count.items()},
                   run_hist={f: hist(v, [0, .1, .2, .3, .4, .5, .6, .7, .8, 1, 1.5, 2, 3, 5, 100]) for f, v in run_lens.items()},
                   max_run_hist_mid={f: hist([b['max_run'] for b in bnds if b['ctx'] == 'mid' and fam(b['video']) == f],
                                             [0, .01, .1, .2, .3, .4, .5, .6, .7, .8, 1, 1.5, 2, 3, 5, 100]) for f in ('k', 'sb')}),
        boundaries=bnds)
    json.dump(raw, open(os.path.join(DETECT, 'commands_detect.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    overlay = build_overlay(lines, jn, wp)
    json.dump(overlay, open(os.path.join(DETECT, 'commands.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    report(raw, overlay)


def jn_decision(rec):
    """(apply, confidence, note) of setjunction on one choice line from its sightings."""
    sg = [s for s in rec['sightings'] if not s.get('phone')]
    if not sg:
        # seen on phone captures only, which cannot show the banner: a route choice gets it from its choice record (the
        # banner was on 61 of 61 route sightings and 2 of 1,084 dialogue-choice sightings of straightbet and くりあ)
        if rec['has_choice_record'] and rec['route']:
            return True, 'medium', 'phone captures only (no banner in that client): a route choice record'
        return None
    yes = [s for s in sg if s['banner']]
    no = [s for s in sg if not s['banner']]
    if not yes:
        return None
    ks = [s for s in sg if s['fam'] == 'k']
    if no:
        return False, 'low', f'{len(yes)} of {len(sg)} sightings show the banner'
    conf = 'high' if len(sg) >= 2 else 'medium'
    return True, conf, f'{len(yes)} of {len(sg)} sightings show the banner' + (f', {len(ks)} at x1' if ks else '')


def wipe_decision(rec):
    """(apply, confidence, note) of wipeout/wipein on line B. Only mid-scene lines, and only black runs with a ramp (a hard
    cut to black is not a wipe). Agreeing sightings: all of >= 2 is high; a single sighting (most lines are seen once at x1)
    or a clear majority (>= 2 and at least twice the dissenting ones) is medium; anything else is not applied."""
    if rec['cls'] != 'mid':
        return None
    mids = [s for s in rec['sightings'] if s['ctx'] == 'mid']
    yes = [s for s in mids if s.get('wipe_like')]
    no = [s for s in mids if s not in yes]
    if not yes:
        return None
    if not no:
        return True, ('high' if len(mids) >= 2 else 'medium'), f'{len(yes)} of {len(mids)} sightings show the fade'
    note = f'{len(yes)} of {len(mids)} sightings show the fade, the others do not'
    return (len(yes) >= 2 and len(yes) >= 2 * len(no)), 'medium' if len(yes) >= 2 and len(yes) >= 2 * len(no) else 'low', note


def build_overlay(lines, jn, wp):
    by_key = {}
    for L in lines:
        s = L['line']['_src']
        if s.get('t') is not None:
            by_key[line_key(L['line'])] = L
    out = {}
    for key, rec in jn.items():
        d = jn_decision(rec)
        if d is None:
            continue
        ok, conf, note = d
        e = out.setdefault(key, dict(scenario_id=rec['scenario_id'], section=rec['section'], commands=[]))
        e['commands'].append(dict(slot=2, command='setjunction', **{'class': 'setjunction'},
                                  evidence=dict(note=note, sightings=[dict(video=s['video'], t=s['t'], frames=s['frames'], run_start=s['run_start'], run_len=s['run_len']) for s in rec['sightings']],
                                                has_choice_record=rec['has_choice_record'], route=rec['route'], branches=rec['branches'], next_ids=rec['next_ids'],
                                                prefab='adv_appearance_branch (BranchTelop)'),
                                  confidence=conf, apply=bool(ok)))
    for key, rec in wp.items():
        if key not in by_key or rec['cls'] != 'mid':
            continue
        d = wipe_decision(rec)
        if d is None:
            # black runs that have a ramp but take the bubble along (or hard cuts): kept as unapplied evidence
            rs = [x for x in rec['sightings'] if x['ctx'] == 'mid' and x['run'] and x.get('kind') == 'ramp']
            if not rs:
                continue
            L = by_key[key]
            e = out.setdefault(key, dict(scenario_id=L['line']['scenario_id'], section=L['sec'], commands=[]))
            e['commands'].append(dict(slot=0, command='wipeout', **{'class': 'fade_mid_other'},
                                      evidence=dict(note='black run with a ramp but the text bubble goes with it (not separable from the engine fades)',
                                                    sightings=[dict(video=x['video'], tB=x['tB'], run=x['run'], bubble_held=x.get('bubble_held'), out_len=x.get('out_len'), in_len=x.get('in_len')) for x in rs]),
                                      confidence='low', apply=False))
            continue
        ok, conf, note = d
        L = by_key[key]
        e = out.setdefault(key, dict(scenario_id=L['line']['scenario_id'], section=L['sec'], commands=[]))
        mids = [s for s in rec['sightings'] if s['ctx'] == 'mid']
        types = collections.Counter(s['wipe']['type'] for s in mids if s.get('wipe'))
        ev = dict(note=note, context='mid', wipe_types=dict(types), prefab=None, wipein_slot_note='slot 1: the picture comes back with the new card already in place (docs/notes/d4-junction-wipes.md)',
                  prefab_note='not assigned: black fade assumed; the recordings show sweep / patchy / fade looks, none matched to a prefab',
                  sightings=[dict(video=s['video'], tB=s['tB'], run=s['run'], kind=s.get('kind'), bubble_held=s.get('bubble_held'), out_len=s.get('out_len'), in_len=s.get('in_len'),
                                  start_vs_wait=s.get('start_vs_wait'), type=(s.get('wipe') or {}).get('type')) for s in mids])
        # the recordings' sweep (black in from the right, out to the right) is the client's built-in wipe_side_l (client probe
        # probe_wipe W7, 2026-11-16); a bare wipeout draws nothing in the client. Other looks keep the bare command.
        prefab = 'wipe_side_l' if types and types.most_common(1)[0][0] == 'sweep' else ''
        if prefab:
            ev['prefab'] = prefab
            ev['prefab_note'] = 'wipe_side_l: the sweep matches the client built-in transition (probe_wipe W7, docs/findings.md, Wipes)'
        for slot, name in ((0, 'wipeout'), (1, 'wipein')):
            e['commands'].append(dict(slot=slot, command=f'{name},{prefab}' if prefab else name, **{'class': 'wipe_mid'}, evidence=ev,
                                      confidence=conf, apply=bool(ok)))
    return dict(meta=dict(script='analysis/scripts/detect_commands.py', params=dict(BANNER_FRAMES=BANNER_FRAMES, BANNER_CORR=BANNER_CORR,
                                                                                   WIPE_MIN=WIPE_MIN), key='_src.video|_src.t of the line the command belongs to'),
                lines=out)


def report(raw, overlay):
    J, W = raw['junction'], raw['wipes']
    print('== setjunction')
    print(f"  choice lines {len(J['lines'])}, sightings {sum(len(r['sightings']) for r in J['lines'].values())}")
    tab = collections.Counter()
    for r in J['lines'].values():
        cls = ('record' if r['has_choice_record'] else 'choices-only', 'route' if r['route'] else '-', f"br{r['branches']}", f"next{r['next_ids']}")
        yes = sum(s['banner'] for s in r['sightings'])
        tab[cls + ('all' if yes == len(r['sightings']) else 'none' if yes == 0 else 'some',)] += 1
    for k, v in sorted(tab.items()):
        print('  ', k, v)
    print('  unattributed banner runs:', len(J['unattributed_runs']))
    print('  frames histogram', J['hist_frames'])
    print('== wipes')
    print('  wait model', W['wait_model'])
    for k, v in sorted(W['boundaries_by_context'].items()):
        print('  ', k, v)
    print('  unattributed long runs', W['unattributed_runs'])
    cc = collections.Counter(r['cls'] for r in W['lines'].values())
    print('  lines with a fade in some sighting, by class', dict(cc))
    ty = collections.Counter(s.get('wipe', {}).get('type') for r in W['lines'].values() if r['cls'] == 'mid' for s in r['sightings'] if s['run'] and s['ctx'] == 'mid' and s.get('wipe_like'))
    print('  mid wipes (ramp + bubble held), by look', dict(ty))
    kd = collections.Counter((s['fam'], 'wipe' if s.get('wipe_like') else s['kind'] + ' (bubble taken along)' if s['kind'] == 'ramp' else 'hard cut') for r in W['lines'].values() if r['cls'] == 'mid' for s in r['sightings'] if s['run'] and s['ctx'] == 'mid')
    print('  mid black runs >= 0.7 s by what they are', dict(kd))
    for f in ('k', 'sb'):
        print('  runs', f, list(zip(W['run_hist'][f]['edges'], W['run_hist'][f]['counts'])))
    print('== overlay', {c: sum(1 for e in overlay['lines'].values() for x in e['commands'] if x['command'] == c and x['apply']) for c in ('setjunction', 'wipeout', 'wipein', 'wipeout,wipe_side_l', 'wipein,wipe_side_l')},
          'applied; total entries', sum(len(e['commands']) for e in overlay['lines'].values()))


# ---------------------------------------------------------------------------------------------
# contact sheets
# ---------------------------------------------------------------------------------------------
TW, TH = 120, 160


def row_tiles(v, start, rate, n):
    cmd = [se.FFMPEG, '-v', 'error', '-ss', f'{max(start, 0):.3f}', '-i', os.path.join(se.REC, v + '.mp4'),
           '-vf', f'crop={se.PW}:{se.PH}:{se.PX}:0,fps={rate},scale={TW}:{TH}:flags=area', '-frames:v', str(n), '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-']
    raw = subprocess.run(cmd, stdout=subprocess.PIPE).stdout
    fsz = TW * TH * 3
    t = [np.frombuffer(raw[k * fsz:(k + 1) * fsz], np.uint8).reshape(TH, TW, 3).copy() for k in range(len(raw) // fsz)]
    while len(t) < n:
        t.append(np.zeros((TH, TW, 3), np.uint8))
    return t


def montage(rows, path, per_image=10):
    """rows: list of (label, start, rate, video). One image per `per_image` rows, 8 frames each."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    made = []
    for g in range(0, len(rows), per_image):
        strips = []
        for k, (label, v, start, rate) in enumerate(rows[g:g + per_image]):
            tl = row_tiles(v, start, rate, 8)
            for j, t in enumerate(tl):
                cv2.putText(t, f'{start + j / rate:.1f}', (3, TH - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1, cv2.LINE_AA)
            head = np.zeros((16, TW * 8, 3), np.uint8)
            cv2.putText(head, f'#{g + k} {label}', (3, 12), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1, cv2.LINE_AA)
            strips += [head, np.hstack(tl)]
        p = path.replace('.jpg', f'_{g // per_image}.jpg')
        cv2.imwrite(p, np.vstack(strips), [cv2.IMWRITE_JPEG_QUALITY, 70])
        made.append(p)
    return made


def cmd_sheets(args):
    raw = json.load(open(os.path.join(DETECT, 'commands_detect.json'), encoding='utf-8'))
    rng = random.Random(11)
    out = os.path.join(SCRATCH, 'sheets_final')
    # setjunction: positives are sightings with the banner, negatives the choice sightings without it that come
    # closest (most frames above the threshold, then the highest correlation)
    pos, neg = [], []
    for r in raw['junction']['lines'].values():
        for s in r['sightings']:
            (pos if s['banner'] else neg).append((r, s))
    P = rng.sample(pos, min(20, len(pos)))
    neg.sort(key=lambda x: (-x[1]['frames'], -x[1]['max_corr']))
    N = neg[:20]
    mk = lambda items, tag: [(f"{tag} {s['video'][:8]} t={s['t']} frames={s['frames']} corr={s['max_corr']} route={r['route']}", s['video'],
                              s['t'] + (s['run_start'] if s['run_start'] is not None and s['banner'] else 3.0) - 0.4, 3) for r, s in items]
    print(montage(mk(P, 'POS'), os.path.join(out, 'junction_pos.jpg')))
    print(montage(mk(N, 'NEG'), os.path.join(out, 'junction_neg.jpg')))
    json.dump(dict(pos=[(s['video'], s['t']) for r, s in P], neg=[(s['video'], s['t'], s['frames'], s['max_corr']) for r, s in N]),
              open(os.path.join(out, 'junction_sheets.json'), 'w'))
    # wipes: positives = mid-class sightings with a black run that has a ramp (the lines apply_detections gets, plus the
    # ones left out), negatives = mid-class boundaries without one, longest black run first (0.3-0.7 s: just under WIPE_MIN)
    per = collections.defaultdict(list)
    for b in raw['boundaries']:
        per[b['keyB']].append(b)
    cls = {k: line_class(v) for k, v in per.items()}
    sg = {(x['video'], x['tB']): x for r in raw['wipes']['lines'].values() for x in r['sightings']}
    mid = [b for b in raw['boundaries'] if cls[b['keyB']] == 'mid' and b['ctx'] == 'mid']
    pos = [b for b in mid if sg.get((b['video'], b['tB']), {}).get('wipe_like')]
    # negatives near the threshold: black runs >= 0.7 s that are not wipes (highest bubble_held first), then the longest runs below
    n1 = sorted([b for b in mid if b['run'] and not sg.get((b['video'], b['tB']), {}).get('wipe_like')],
                key=lambda b: -sg.get((b['video'], b['tB']), {}).get('bubble_held', 0))
    n2 = sorted([b for b in mid if not b['run'] and 0.2 <= b['max_run'] < WIPE_MIN], key=lambda b: -b['max_run'])
    neg = n1 + n2
    P = rng.sample(pos, min(20, len(pos)))
    N = neg[:20]
    mk = lambda items, tag: [(f"{tag} {b['video'][:8]} A={b['tA']} B={b['tB']} run={b['run'] or (b['max_run_at'], b['max_run'])}", b['video'],
                              (b['run'][0] if b['run'] else b['max_run_at']) - 0.7, 4) for b in items]
    print(montage(mk(P, 'POS'), os.path.join(out, 'wipe_pos.jpg')))
    print(montage(mk(N, 'NEG'), os.path.join(out, 'wipe_neg.jpg')))
    json.dump(dict(pos=[(b['video'], b['tA'], b['tB'], b['run']) for b in P], neg=[(b['video'], b['tA'], b['tB'], b['max_run']) for b in N]),
              open(os.path.join(out, 'wipe_sheets.json'), 'w'))


def cmd_fit(args):
    """Numbers the note quotes: when the banner starts against the choice UI and the text, and the length of the wipes."""
    raw = json.load(open(os.path.join(DETECT, 'commands_detect.json'), encoding='utf-8'))
    rows = raw['junction']['slot_evidence']
    f = lambda k: np.array([r[k] for r in rows if r[k] is not None], float)
    print(f'banner at x1: {len(rows)} sightings')
    for k in ('banner_minus_ui', 'banner_minus_text_done'):
        v = f(k)
        print(f'  {k}: n={len(v)} median {np.median(v):.2f} min {v.min():.2f} max {v.max():.2f}')
    print('  banner start after the line key t:', np.round(sorted(f('banner_start')), 2).tolist())
    ws = [(r['lineB'], s) for r in raw['wipes']['lines'].values() if r['cls'] == 'mid' for s in r['sightings'] if s.get('wipe_like')]
    print('wipes (ramp + bubble held):')
    for (lb, s) in sorted(ws, key=lambda x: (x[1]['fam'], x[1]['video'], x[1]['tB'])):
        print(f"  {s['fam']:2s} {s['video'][:12]:12s} B={s['tB']:8.2f} run {s['run']} out {s['out_len']} in {s['in_len']} held {s['bubble_held']} look {s.get('wipe', {}).get('type')} start-vs-wait {s.get('start_vs_wait')}")
    for fam_ in ('k', 'sb'):
        o = [s['out_len'] for _, s in ws if s['fam'] == fam_]
        i = [s['in_len'] for _, s in ws if s['fam'] == fam_]
        if o:
            print(f'  {fam_}: out mean {np.mean(o):.2f} (n={len(o)}), in mean {np.mean(i):.2f}')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('stage', choices=['detect', 'sheets', 'fit'])
    a = ap.parse_args()
    {'detect': cmd_detect, 'sheets': cmd_sheets, 'fit': cmd_fit}[a.stage](a)
