"""D4 quake detector (2026-11-16): `quake,cardquake` events in the x1 recordings, a review overlay keyed by line key.

The client's quake (docs/client-spec.md section 7, `CardQuakeController`) offsets the card image along one axis by an
animator curve. In the effect library (cl_lib_b06, make_fx_library.py batch 06) `cardquake` is a damped oscillation of
about 0.3 s (6-10 frames at 30 fps), `cardquakemiddle` about 1 s (19-29 frames). The proxies (15 fps) alias it away, so
this decodes the 1/4-scale frames at 30 fps.

Signal: the card region (rows 60:240, columns 32:172 of the 204x270 frame, resized to 70x90) is phase-correlated with
the previous frame. An event: within 6 frames, at least two frames with |shift| >= A on one axis, of both signs, with a
correlation response > 0.2, and the picture back where the frame before the window was (|shift| < 1, response > 0.3)
within RET frames after the window (at x5 the swings last about 9 frames, so the frame right after a 6-frame window can
still be mid-swing: sb_dPJL3kF3aGI 103.0 was missed that way). A card that slides in or out moves one way and is not back; a card change dims the picture (low response).

Calibration (`calib`, numbers in the overlay's meta): over the eight library captures (cl_lib_b00..b07, 49 effect
cases each batch) the detector fires 17 times: 16 on quake lines (13 of the 14 one-shot `cardquake` /
`cardquakemiddle` lines; S,V missed) and once on a cut-in slide (adv_cutin_item006). Over the real client playing
ch001_s1002 without any quake command (cl_s1002_r1, 12.8 min) it fires 0 times.

Stages
  scan     events in the story recordings (01_..08_, sb_*; with --calib also the client captures) -> archive/detect/quake_events.json
  calib    the library / client precision from the stored events
  review   events inside a line's window (t - LEAD .. t + body of a sighting, fx_review._sight_lines) with their
           peak-to-peak displacement and duration; kymograph sheets (one band of the panel per frame, stacked in time:
           a horizontal quake is a zigzag) and the overlay archive/detect/quake_review.json:
             {meta, lines: {line key: {section, scenario_id, command, events: [{event, sighting, t, start, ax, amp, p2p,
                                                                               nframes, review}]}}}
           A line gets `command` when at least one of its events is accepted.

Size and direction. Every reviewed event is horizontal and lasts 7-14 frames: the plain `cardquake` (H is its default
direction). The library's peak-to-peak (in 70x90 pixels) is S 8.3, M 9.5 and 5.5 (two M,H lines), L 14.0, so the
scale cannot be read from one sighting; the command is written with the defaults (`quake,cardquake` = M,H) and the
measured peak-to-peak kept in the evidence.

usage: detect_quake.py scan [--workers 4] [--calib]
       detect_quake.py calib
       detect_quake.py review --chapter N | --all [--band] [--unreviewed] [--verdict event_key=accept|reject|hold
                              event_key#reason=text ...] [--verdicts file.json] [--reviewer text] [--no-sheets]
"""
import argparse, glob, json, os, sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import cv2

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import detect_fx  # noqa: E402

ROOT = detect_fx.ROOT
D = detect_fx.DETECT
EVENTS = os.path.join(D, 'quake_events.json')
OV = os.path.join(D, 'quake_review.json')
LIB = os.path.join(ROOT, 'archive', 'calibration', 'fx_library_events.json')
REG30 = np.s_[60:240, 32:172]
SIZE = (70, 90)
A = 2.0                  # |shift| (70x90 px per frame) that counts as a swing
WIN = 6                  # frames
RET = 6                  # the picture may settle up to this many frames after the window (x5: the swings last ~9 frames)
DT = 1 / 30
CMD = 'quake,cardquake'
SLOT2_FROM = 0.3         # as review_commands.py: an onset before t + 0.3 s -> slot 1
SEPARATE = 0.5           # accepted events this far apart on one sighting are separate quakes
# an event this long before a line's text belongs to it (slot 1: the quake starts before the text box animates in; the
# accepted events bunch up to 1.0 s before the next text at x1, none at 1.0-1.2 s, and to 0.4 s at x5 - the same
# game time, e.g. s1028:113 at -0.84 s in 07_ and -0.17 s in sb_a6Bpg-wIB5k)
LEAD = {'x1': 1.0, 'x5': 0.45}
CLIENT_NEG = ['cl_s1002_r1', 'cl_cal_cards']   # real-client captures with no quake command (s1002 played; 39 card motions)


def _small(F):
    return np.stack([cv2.resize(f, SIZE, interpolation=cv2.INTER_AREA)
                     for f in F.mean(-1)[(slice(None),) + REG30].astype(np.float32)])


def frames30(video):
    fs = detect_fx.FrameStream(video)
    out, t = [], 0.0
    while True:
        F = fs.window(t, 60.0)
        if not len(F):
            break
        out.append(_small(F))
        t += 60.0
        if len(F) < 1790:
            break
    fs.close()
    return np.concatenate(out)


def shifts(G):
    win = cv2.createHanningWindow(G[0].shape[::-1], cv2.CV_32F)
    sh = np.zeros((len(G), 2)); rs = np.zeros(len(G))
    for i in range(1, len(G)):
        (dx, dy), r = cv2.phaseCorrelate(G[i - 1], G[i], win)
        sh[i] = dx, dy; rs[i] = r
    return sh, rs, win


def events(video):
    G = frames30(video)
    sh, rs, win = shifts(G)
    out, i = [], 1
    while i < len(G) - WIN:
        hit = None
        for ax in (0, 1):
            w = sh[i:i + WIN, ax]
            big = np.abs(w) >= A
            if big.sum() >= 2 and (w[big] > 0).any() and (w[big] < 0).any() and rs[i:i + WIN][big].min() > 0.2:
                back = [cv2.phaseCorrelate(G[max(i - 1, 0)], G[min(j, len(G) - 1)], win)
                        for j in range(i + WIN, i + WIN + RET + 1)]
                if any(abs(b[0][ax]) < 1.0 and b[1] > 0.3 for b in back):
                    hit = [round(i * DT, 2), 'HV'[ax], round(float(np.abs(w).max()), 1), round(float(min((b for b in back if abs(b[0][ax]) < 1.0 and b[1] > 0.3), key=lambda b: abs(b[0][ax]))[1]), 2)]
                    break
        if hit:
            out.append(hit)
            i += WIN
        else:
            i += 1
    return out


def _one(v):
    return v, events(v)


def measure(video, t, ax):
    """Peak-to-peak of the cumulative shift over the burst that starts near t, and its length in frames."""
    t0 = max(t - 0.4, 0)
    G = _small(detect_fx.decode(video, t0, 1.8, None))
    sh, _, _ = shifts(G)
    s = sh[1:, 'HV'.index(ax)]
    big = np.flatnonzero(np.abs(s) >= 1.5)
    if not len(big):
        return 0.0, 0
    a, end = big[0], big[0]
    for x in big[1:]:
        if x - end > 4:
            break
        end = x
    pos = np.concatenate([[0], np.cumsum(s[a:end + 1])])
    return round(float(pos.max() - pos.min()), 1), int(end - a + 1)


def recordings():
    """The story recordings: くりあ x1 (01_..08_) and straightbet x5 (sb_*; at x5 a quake still lasts 4-5 frames at 30 fps,
    e.g. sb_dPJL3kF3aGI 103.0, sb_a6Bpg-wIB5k 430.2, sb_2t1DbGJ84E4 418.3)."""
    rec = os.path.join(ROOT, 'archive', 'recordings')
    return sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(rec, '0[1-8]_*.mp4')) + glob.glob(os.path.join(rec, 'sb_*.mp4'))
                  + glob.glob(os.path.join(rec, 'st_*.mp4')))


def cmd_scan(a):
    vids = a.videos or recordings()
    if a.calib:
        lib = json.load(open(LIB, encoding='utf-8'))
        vids += sorted({e['video'] for e in lib.values()}) + CLIENT_NEG
    old = json.load(open(EVENTS, encoding='utf-8')) if os.path.exists(EVENTS) else {'videos': {}}
    with ProcessPoolExecutor(a.workers) as ex:
        for v, ev in ex.map(_one, vids):
            old['videos'][v] = ev
            print(v, len(ev), flush=True)
    old['meta'] = dict(script='analysis/scripts/detect_quake.py', A=A, window=WIN, region='rows 60:240, cols 32:172 of '
                       'the 1/4-scale panel, 70x90', fps=30, event='[t, axis, max |shift|, return response]')
    json.dump(old, open(EVENTS, 'w', encoding='utf-8'), indent=0)


def calib():
    ev = json.load(open(EVENTS, encoding='utf-8'))['videos']
    lib = json.load(open(LIB, encoding='utf-8'))
    rows, quake_lines = [], set()
    for e in lib.values():
        if e['video'] in ev and 'quake,' in '|'.join(e['command']) and 'loop' not in '|'.join(e['command']):
            quake_lines.add((e['video'], e['scenario_id']))
    found = set()
    for v in sorted({e['video'] for e in lib.values()}):
        if v not in ev:
            continue
        lines = sorted((e for e in lib.values() if e['video'] == v), key=lambda e: e['t'])
        for t, ax, amp, br in ev[v]:
            ln = [e for e in lines if e['t'] - 0.6 <= t < e['t'] + e['dur']]
            ln = ln[-1] if ln else None
            ok = bool(ln) and ln['case'] == 'quake'
            if ok:
                found.add((v, ln['scenario_id']))
            rows.append(dict(video=v, t=t, ax=ax, amp=amp, case=ln and ln['case'], text=ln and ln['text'], quake=ok))
    neg = {v: len(ev.get(v, [])) for v in CLIENT_NEG if v in ev}
    res = dict(library_events=len(rows), on_quake_lines=sum(r['quake'] for r in rows),
               false=[f"{r['video']}|{r['t']} {r['case']}: {r['text']}" for r in rows if not r['quake']],
               one_shot_quake_lines=len(quake_lines), one_shot_found=len(found & quake_lines),
               missed=sorted(f'{v}:{i}' for v, i in quake_lines - found), client_without_quakes=neg)
    return res


def cmd_calib(a):
    print(json.dumps(calib(), indent=1))


def _kymo(video, t, ax, b=0.4, after=1.0):
    F = detect_fx.decode(video, max(t - b, 0), b + after, None)
    rows = [f[95:105].mean(0) for f in F] if ax == 'H' else [f[:, 97:107].mean(1) for f in F]
    K = np.stack(rows).astype(np.float32)
    lo, hi = np.percentile(K, 1), np.percentile(K, 99.5)          # stretched: night scenes are near black
    K = np.clip((K - lo) / max(hi - lo, 1) * 255, 0, 255).astype(np.uint8)
    K = cv2.resize(np.repeat(K, 3, axis=0), None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)
    y = int(min(t, b) * 30 * 6)
    K[y:y + 2, :6] = (255, 0, 0)
    return K


def _sheet(items, path, per=4):
    tiles = []
    for v, t, ax, lab in items:
        k = _kymo(v, t, ax)
        pad = np.full((22, k.shape[1], 3), 255, np.uint8)
        cv2.putText(pad, lab[:60], (2, 15), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 0), 1, cv2.LINE_AA)
        tiles.append(np.vstack([pad, k]))
    h = max(x.shape[0] for x in tiles); w = max(x.shape[1] for x in tiles)
    tiles = [cv2.copyMakeBorder(x, 0, h - x.shape[0], 0, w - x.shape[1] + 6, cv2.BORDER_CONSTANT, value=(255, 255, 255))
             for x in tiles]
    while len(tiles) % per:
        tiles.append(np.full_like(tiles[0], 255))
    img = np.vstack([np.hstack(tiles[i:i + per]) for i in range(0, len(tiles), per)])
    cv2.imwrite(path, cv2.cvtColor(img, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 85])
    return os.path.relpath(path, ROOT).replace('\\', '/')


REFS = [('cl_lib_b06', 32.63, 'H', 'REF cardquake S,H'), ('cl_lib_b06', 41.67, 'H', 'REF cardquake M,H'),
        ('cl_lib_b06', 50.83, 'H', 'REF cardquake L,H'), ('cl_lib_b06', 70.17, 'H', 'REF cardquakemiddle M,H'),
        ('cl_lib_b07', 15.77, 'H', 'REF false: cut-in item006'), ('cl_lib_b06', 29.9, 'H', 'REF no quake')]


def _verdicts(items):
    out = {}
    for x in items:
        k, v = x.split('=', 1)
        if '#' in k:
            k, f = k.split('#', 1)
            out.setdefault(k, {})[f] = v
        else:
            out.setdefault(k, {})['verdict'] = v
    return out


# the band a quake event is accepted in without a sheet (--band): fitted on chapter 1's reviewed straightbet events
# (96% accepted inside it: 327 of 339 with p2p <= 11 and 6-11 frames), checked on a random 24 of chapter 2's (23
# quakes; the miss was a one-frame event, hence the 6-frame floor). Measured on straightbet (x1) recordings only.
BAND = dict(p2p=11, nmin=6, nmax=11)


def clip_lines(sections):
    """Line keys of the sections' lines that play an anime clip (the `video` field): an event on them is the clip's own
    footage jittering, not a card quake (chapter 2: 2033:43, 2042:126, 2055:167 and the frames after them)."""
    out = set()
    for sec in sections:
        p = os.path.join(ROOT, 'archive', 'rebuild', 'annotated', sec)
        for x in json.load(open(p, encoding='utf-8')) if os.path.exists(p) else []:
            src = x.get('_src') or {}
            if x.get('video') and src.get('video'):
                out.add(f"{src['video']}|{src['t']}")
    return out


def cmd_review(a):
    import fx_review
    if not a.all and not a.chapter:
        sys.exit("give --chapter N (or --all to rebuild every chapter): a full run re-attaches every chapter's events to "
                 "today's lines and moves a locked chapter (2026-11-22)")
    mine = (lambda sec: True) if a.all else (lambda sec: int(sec[2:5]) in set(a.chapter))
    ev = json.load(open(EVENTS, encoding='utf-8'))['videos']
    sm = json.load(open(detect_fx.OUT_EVENTS, encoding='utf-8'))['sight_meta']
    lines = [l for l in fx_review.line_index() if mine(l['section'])]
    by_video = fx_review._sight_lines(lines, sm)
    clips = clip_lines({l['section'] for l in lines})
    old = json.load(open(OV, encoding='utf-8'))['lines'] if os.path.exists(OV) else {}
    known = {e['event']: e for v in old.values() for e in v['events']}
    given = _verdicts(a.verdict)
    if a.verdicts:
        for k, (v, why) in json.load(open(a.verdicts, encoding='utf-8')).items():
            given[k] = {'verdict': v, 'reason': why}
    out, items = {}, []
    for video in recordings():
        for t, ax, amp, br in ev.get(video, []):
            lead = LEAD['x5' if video.startswith('sb_') else 'x1']
            rows = [r for r in by_video.get(video, []) if r[0] - lead <= t <= r[0] + r[1]]
            if not rows:
                continue
            st, body, l, sk = max(rows, key=lambda r: r[0])
            key = f'{video}|{t:.2f}'
            prev = known.get(key)
            if prev and prev.get('p2p') is not None:
                p2p, nf = prev['p2p'], prev['nframes']
            else:
                p2p, nf = measure(video, t - 0.1, ax)
            rv = (prev or {}).get('review')
            if not rv and a.band:
                # on a clip line only a long event is the clip's footage (chapter 2's: 20-50 frames); a short one can be a
                # real quake of the card shown after the clip, inside the clip line's window (2011:53 at 308.2 s)
                if l['key'] in clips and nf is not None and nf > BAND['nmax']:
                    rv = dict(verdict='reject', reason='the line plays an anime clip: its footage, not a card quake',
                              by='rule: clip line (detect_quake.py review --band)')
                elif p2p is not None and p2p <= BAND['p2p'] and BAND['nmin'] <= nf <= BAND['nmax']:
                    rv = dict(verdict='accept', reason=f"inside the band p2p <= {BAND['p2p']}, {BAND['nmin']}-{BAND['nmax']} frames",
                              by='rule: band fitted on chapter 1 straightbet verdicts (detect_quake.py review --band)')
            if key in given:
                g = given[key]
                rv = dict(verdict=g.get('verdict', (rv or {}).get('verdict')), reason=g.get('reason', (rv or {}).get('reason', '')),
                          by=a.reviewer)
            e = dict(event=key, sighting=sk, t=t, start=round(t - st, 2), ax=ax, amp=amp, back=br, p2p=p2p, nframes=nf,
                     review=rv)
            o = out.setdefault(l['key'], dict(section=l['section'], scenario_id=l['scenario_id'], se=l['se'], command=None,
                                               events=[]))
            o['events'].append(e)
            if not (a.unreviewed and rv):
                items.append((video, t, ax, f"{key} {l['section'][5:-5]}:{l['scenario_id']} p{p2p} n{nf}"))
    for o in out.values():
        acc = [e for e in o['events'] if (e['review'] or {}).get('verdict') == 'accept']
        o['command'] = CMD if acc else None
    if not a.all:                                  # the other chapters' entries, as they were
        kept = {k: v for k, v in old.items() if not mine(v['section'])}
        print('kept', len(kept), 'lines of other chapters')
        out = {**kept, **out}
    if not a.no_sheets:
        os.makedirs(fx_review.SHEETS, exist_ok=True)
        name = 'quake_new' if a.unreviewed else 'quake'
        sheets = [_sheet(REFS, os.path.join(fx_review.SHEETS, 'quake_ref.jpg'))]
        for i in range(0, len(items), 12):
            sheets.append(_sheet(items[i:i + 12], os.path.join(fx_review.SHEETS, f'{name}_{i // 12:02d}.jpg')))
        print('sheets', sheets)
    n = len([e for o in out.values() for e in o['events']])
    verdicts = [((e['review'] or {}).get('verdict') or 'none') for o in out.values() for e in o['events']]
    meta = dict(script='analysis/scripts/detect_quake.py', events_file='archive/detect/quake_events.json',
                calibration=calib(), command=CMD, slot_rule=f'onset before t + {SLOT2_FROM} s -> slot 1, else 2',
                verdicts={v: verdicts.count(v) for v in sorted(set(verdicts))},
                note='keyed by line key; a verdict is a model reading of the kymograph sheet (a candidate)')
    json.dump({'meta': meta, 'lines': out}, open(OV, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('events in line windows', n, 'lines', len(out), 'with command', sum(1 for o in out.values() if o['command']),
          meta['verdicts'])


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('scan'); s.add_argument('--workers', type=int, default=4); s.add_argument('--calib', action='store_true')
    s.add_argument('--videos', nargs='*', help='only these (default: every story recording)')
    sub.add_parser('calib')
    r = sub.add_parser('review')
    r.add_argument('--verdict', nargs='*', default=[], help='event_key=accept|reject|hold and event_key#reason=text')
    r.add_argument('--reviewer', default='model review of the kymograph sheet (a candidate until a human confirms)')
    r.add_argument('--verdicts', help='JSON file {event_key: [verdict, reason]} (as --verdict, for long lists)')
    r.add_argument('--no-sheets', action='store_true')
    r.add_argument('--unreviewed', action='store_true', help='sheets of the events without a verdict only (quake_new_NN.jpg)')
    r.add_argument('--chapter', type=int, action='append', help="only this chapter's lines (repeatable); the others are kept")
    r.add_argument('--all', action='store_true', help="every chapter (re-attaches a locked chapter's events too)")
    r.add_argument('--band', action='store_true', help='accept unreviewed events inside BAND, reject those on clip lines')
    a = ap.parse_args()
    {'scan': cmd_scan, 'calib': cmd_calib, 'review': cmd_review}[a.cmd](a)


if __name__ == '__main__':
    main()
