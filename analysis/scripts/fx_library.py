"""The real client's effect library as labelled events, and recording events matched against it (S4/D4, 2026-11-15).

make_fx_library.py writes one small section per effect case; client_capture.py plays a queue of them in the real
client; client_lines.py times their lines. This runs D4's event extractor (detect_fx.process_video: frames unexplained
by both the line's settled picture and the previous line's) over the capture in recording geometry
(client_as_recording.py -> archive/recordings/cl_<capture>.mp4), so every library event has exactly the features of a
recording event (archive/detect/fx_events.json), labelled with the command that caused it.

  extract <capture> [...]   -> archive/calibration/fx_library_events.json (merged; keyed by case and line)
  report                    per case: events on the effect lines vs the base / after lines (a clean case has events
                            only where the command runs)
  Frames for templates / negatives / scan / devset come from the decode-once proxies (fx_proxy.py build), not from a
  decode per run: a full scan takes 5 minutes in one process.
  templates                 residual signature of every library event -> archive/calibration/fx_templates.npz
  scan [--known-only]       every recording event's residual against every template
                            -> archive/detect/fx_residual_match.json (git-ignored; 29 MB, regenerated in 5 min)
  negatives                 no-effect templates from plain card changes in every other recording
                            -> archive/calibration/fx_negatives.npz (scan --holdout then skips those recordings)
  devset [--cards 500]      onset stacks of the development set (known cut-in and fog lines, 500 held-out plain card
                            changes) -> archive/calibration/fx_devset.npz
  validate [--file F]       the development set scored against the current templates, in memory (20 s), per source
                            (kuria x1 / straightbet x5); --file: a scan's output instead
  Review of the calls: fx_review.py (sheets, overlays); persistent effects: fx_level.py.
  match [--k 3]             (superseded: D4 features do not transfer) every recording event against the library (detect_fx.feature_matrix, standardised over
                            both sets): nearest library events and distances -> archive/detect/fx_library_match.json,
                            a histogram of distances, and the count per matched command

usage: fx_library.py extract lib_b00 | report | templates | negatives | scan | devset | validate
"""
import argparse, collections, json, os, sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import detect_fx  # noqa: E402
import fx_proxy  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
CAPS = os.path.join(ROOT, 'archive', 'client_caps')
OUT = os.path.join(ROOT, 'archive', 'calibration', 'fx_library_events.json')
MATCH = os.path.join(ROOT, 'archive', 'detect', 'fx_library_match.json')


def lines_of(capture):
    """[(case file, scenario line, found segment)] in play order."""
    cap_dir = os.path.join(CAPS, capture)
    meta = json.load(open(os.path.join(cap_dir, 'meta.json'), encoding='utf-8'))
    L = json.load(open(os.path.join(cap_dir, 'lines.json'), encoding='utf-8'))
    if len(L['expected_path']) != len(L['found']):
        sys.exit(f'{capture}: {len(L["found"])} lines found for {len(L["expected_path"])} expected (fix client_lines first)')
    files = meta['play'].get('queue') or [meta['play']['scenario']]
    data = {f: {x['scenario_id']: x for x in json.load(open(os.path.join(ROOT, f), encoding='utf-8'))} for f in files}
    owners = {}
    for f in files:                                   # library batches: {scenario_id: case} beside the section file
        side = os.path.join(ROOT, f[:-5] + '.cases.json')
        owners[f] = {int(k): v for k, v in json.load(open(side, encoding='utf-8')).items()} if os.path.exists(side) else {}
    out = []
    for p, seg in zip(L['expected_path'], L['found']):
        k, sid = p if isinstance(p, list) else (0, p)
        out.append((owners[files[k]].get(sid, os.path.basename(files[k])[:-5]), data[files[k]][sid], seg))
    return out


def cmd_extract(a):
    lib = json.load(open(OUT, encoding='utf-8')) if os.path.exists(OUT) else {}
    for capture in a.captures:
        video = f'cl_{capture}'
        if not os.path.exists(os.path.join(ROOT, 'archive', 'recordings', video + '.mp4')):
            sys.exit(f'{video}.mp4 missing: run client_as_recording.py {capture}')
        lines = lines_of(capture)
        if capture.startswith('cal_'):
            lines = [('cal_cards' if capture == 'cal_cards' else capture, x, seg) for _, x, seg in lines]
        sights = {round(seg['start'], 3): {'dur': round(seg['end'] - seg['start'], 3)} for _, _, seg in lines}
        _, out, dt = detect_fx.process_video({'video': video, 'sights': sights})
        for case, x, seg in lines:
            rec = out.get(detect_fx.skey(video, round(seg['start'], 3)), {})
            lib[f'{case}|{x["scenario_id"]}'] = {
                'case': case, 'scenario_id': x['scenario_id'], 'text': x['msg_text'], 'command': x['command'],
                'role': next((r for r in ('base', 'after', 'cardout') if x['msg_text'].endswith(' ' + r)), 'effect'),
                'capture': capture, 'video': video, 't': round(seg['start'], 3), 'dur': round(seg['end'] - seg['start'], 3),
                'events': rec.get('events', []), 'skipped': rec.get('skipped')}
        print(f'{capture}: {len(lines)} lines, {sum(len(v["events"]) for k, v in lib.items() if v["capture"] == capture)} '
              f'events, {dt:.0f} s')
    json.dump(lib, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('wrote', OUT, len(lib))


def cmd_report(a):
    lib = json.load(open(OUT, encoding='utf-8'))
    by = collections.defaultdict(list)
    for v in lib.values():
        by[v['case']].append(v)
    clean = 0
    for case, rows in sorted(by.items()):
        rows.sort(key=lambda r: r['scenario_id'])
        # leftovers: events on the after line once it has settled (its first second is the card coming back in)
        stray = sum(1 for r in rows if r['role'] == 'after' for e in r['events'] if e['start'] > 1.0)
        eff = [r for r in rows if r['role'] == 'effect']
        cells = ' '.join(f"{len(r['events'])}" + (f"({max(e['area_peak'] for e in r['events']):.2f})" if r['events'] else '')
                         for r in eff)
        clean += stray == 0 and all(r['events'] for r in eff)
        print(f'{case:40s} effect lines: {cells:40s} stray events (after lines): {stray}')
    print(f'{clean}/{len(by)} cases clean: events on every effect line, none after')


def cmd_match(a):
    lib = json.load(open(OUT, encoding='utf-8'))
    # every library event, labelled: the effect cases by case, the card leaving / returning and line changes by role
    # (the class that swamped D4's residuals: card changes)
    L = [(k, i, e) for k, v in lib.items() for i, e in enumerate(v['events'])]
    data = json.load(open(detect_fx.OUT_EVENTS, encoding='utf-8'))
    R = detect_fx.owned_events(data)
    XL, XR = detect_fx.feature_matrix(L), detect_fx.feature_matrix(R)
    mu, sd = np.concatenate([XL, XR]).mean(0), np.concatenate([XL, XR]).std(0) + 1e-6
    ZL, ZR = (XL - mu) / sd, (XR - mu) / sd
    # nearest library events per recording event; the library's own nearest-other-case distance sets the scale
    D = np.sqrt(((ZR[:, None, :] - ZL[None, :, :]) ** 2).sum(-1))
    DL = np.sqrt(((ZL[:, None, :] - ZL[None, :, :]) ** 2).sum(-1))
    cases = [lib[k]['case'] if lib[k]['role'] == 'effect' else f"({lib[k]['role']})" for k, _, _ in L]
    other = [min(DL[i, j] for j in range(len(L)) if cases[j] != cases[i]) for i in range(len(L))]
    print('library: nearest event of another case, distance quartiles', np.percentile(other, [25, 50, 75]).round(2))
    out, counts = [], collections.Counter()
    for r, (key, i, ev) in enumerate(R):
        order = np.argsort(D[r])[:a.k]
        best = [{'lib': L[j][0], 'event': L[j][1], 'case': cases[j], 'command': lib[L[j][0]]['command'],
                 'dist': round(float(D[r, j]), 3)} for j in order]
        out.append({'key': key, 'event': i, 'start': ev['start'], 'dur': ev['dur'], 'best': best})
        if best[0]['dist'] < np.median(other):
            counts[best[0]['case']] += 1
    # known answers in the recordings: D4's item cut-ins (command), black fog (_src.effect), plain card changes
    known = {}
    for f in os.listdir(os.path.join(ROOT, 'archive', 'rebuild', 'annotated')):
        if f.startswith('ch') and f.endswith('.json'):
            for x in json.load(open(os.path.join(ROOT, 'archive', 'rebuild', 'annotated', f), encoding='utf-8')):
                if any('adv_cutin' in (c or '') for c in x.get('command') or []):
                    known[(f, x['scenario_id'])] = 'cutin'
                elif ((x.get('_src') or {}).get('effect') or '').startswith('adv_ef_black_fog'):
                    known[(f, x['scenario_id'])] = 'st_black_fog'
    sm = data.get('sight_meta', {})
    conf = collections.defaultdict(collections.Counter)
    for o in out:
        m = sm.get(o['key']) or {}
        truth = known.get((m.get('section'), m.get('scenario_id')))
        if truth is None and m.get('card_changed') and not m.get('bg_changed'):
            truth = 'card change'
        if truth:
            got = o['best'][0]['case']
            conf[truth]['right' if (got == truth or truth == 'card change' and got.startswith('(')) else got] += 1
    print('validation (recording events of known lines -> nearest library label):')
    for truth, c in conf.items():
        n = sum(c.values())
        print(f'  {truth:14s} {c["right"]}/{n} right; wrong as {[(k, v) for k, v in c.most_common(6) if k != "right"]}')
    d0 = np.array([o['best'][0]['dist'] for o in out])
    print('recording events', len(R), 'nearest-library distance quartiles', np.percentile(d0, [10, 25, 50, 75]).round(2))
    print('closer than the library median between cases:', sum(counts.values()))
    for c, n in counts.most_common(40):
        print(f'  {c:40s} {n}')
    json.dump({'library_other_median': float(np.median(other)), 'events': out}, open(MATCH, 'w', encoding='utf-8'),
              ensure_ascii=False)
    print('wrote', MATCH)


def cmd_sheet(a):
    """Contact sheet per capture: each effect line at fixed moments after its start (client frames, scaled)."""
    import cv2
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import client_frames
    lib = json.load(open(OUT, encoding='utf-8'))
    for capture in a.captures:
        cap_dir = os.path.join(CAPS, capture)
        frame_at = client_frames.FrameAt(cap_dir, client_frames.load_meta(cap_dir))
        rows = []
        for v in sorted((v for v in lib.values() if v['capture'] == capture and v['role'] == 'effect'), key=lambda v: v['t']):
            tiles = []
            for dt in (0.3, 0.7, 1.2, 2.0, 3.0, 4.5):
                f = frame_at(v['t'] + dt)
                tiles.append(cv2.resize(f[:1440], (135, 180)) if f is not None else np.zeros((180, 135, 3), np.uint8))
            row = np.hstack(tiles)
            cv2.rectangle(row, (0, 0), (row.shape[1], 14), (0, 0, 0), -1)
            cv2.putText(row, f"{v['case']}  {' '.join(c for c in v['command'] if c)[:70]}", (3, 11),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.38, (0, 255, 255), 1)
            rows.append(row)
        for k in range(0, len(rows), 8):
            path = os.path.join(cap_dir, f'effects_{k // 8:02d}.jpg')
            cv2.imwrite(path, np.vstack(rows[k:k + 8]), [cv2.IMWRITE_JPEG_QUALITY, 85])
            print('wrote', path)


TPL = os.path.join(ROOT, 'archive', 'calibration', 'fx_templates.npz')    # git-ignored
RMATCH = os.path.join(ROOT, 'archive', 'detect', 'fx_residual_match.json')
NEG = os.path.join(ROOT, 'archive', 'calibration', 'fx_negatives.npz')       # git-ignored
DEV = os.path.join(ROOT, 'archive', 'calibration', 'fx_devset.npz')          # git-ignored
# Residual signatures. D4's global features describe the whole changed area, background included, so they do not carry
# over from the library's street to the story's scenes (cmd_match: 0/107 cut-ins, 0/95 black fog). An additive effect's
# own contribution -- the frames minus the picture just before it began -- is largely the same on any background, so
# events are compared as residual image sequences. Panel at 1/16 (51x68), 15 fps, the text bubble and buttons masked.
# Frames come from the decode-once proxies (fx_proxy.py: FrameStream, then _small), not from a decode per scan.
TW, TH = fx_proxy.TW, fx_proxy.TH
STEP = fx_proxy.STEP                          # 30 fps -> 15 fps
FPS15 = fx_proxy.FPS
PRE_REF = (-0.8, -0.35)                       # reference picture: median over this span before the event onset
SIG = (-0.2, 1.4)                             # template span around its onset
SHIFT = 3                                     # recording onset tolerance, frames at 15 fps (+-0.2 s)
MASK = np.ones((TH, TW, 1), np.float32)
MASK[:int(TH * 232 / 1080)] = 0               # points bar and text bubble (detect_fx.V)
MASK[int(TH * 960 / 1080):] = 0               # buttons


def _small(F):
    """The matcher's resize path from FrameStream frames (fx_proxy.py stores exactly this, frames 0, 2, 4, ...)."""
    import cv2
    return np.stack([cv2.resize(f, (TW, TH), interpolation=cv2.INTER_AREA) for f in F[::STEP]]).astype(np.float32)


def _norm(x):
    x = x.reshape(len(x), -1) if x.ndim > 2 else x
    return x / (np.linalg.norm(x, axis=-1, keepdims=True) + 1e-6)


LAGS = (5, 15)                                # onset detectors: frames back (15 fps: 0.33 s, 1 s) a frame is compared
                                              # with; the slow one catches fades (black fog: 4/15 lines with the fast
                                              # one alone)
ONSET_T = 3.0                                 # mean abs change (0-255, masked) that starts a change (lib_b00: line changes
                                              # peak at <= 2.1, effects at 6-79)
ONSET_GAP = 0.5                               # s: onsets closer than this are one
BODY = 8.0                                    # s of a line searched for onsets (as detect_fx.BODY_CAP)


def _lines(rows):
    """[(key, video, t, dur)] of usable lines."""
    return [(k, v, t, min(d or BODY, BODY)) for k, v, t, d in rows if d is None or d > 0.3]


def _onset_energy(S):
    """Per frame: mean masked abs change against the frame LAGS earlier (the slow lag scaled down), the max over lags."""
    n = len(S)
    valid = MASK.sum() * 3
    E = np.zeros(n)
    for lag in LAGS:
        if n > lag:
            e = (np.abs(S[lag:] - S[:-lag]) * MASK).reshape(n - lag, -1).sum(1) / valid * LAGS[0] / lag
            E[lag:] = np.maximum(E[lag:], e)
    return E


def _line_stacks(px, t, body, pad):
    """Onsets in a line and a residual stack per onset. Onsets: frames where the masked picture starts to differ from
    the one LAGF frames earlier by ONSET_T (rising edge), from 0.2 s before the text to the line's end. D4's events do
    not mark these: a run of change can hold several (an item cut-in appeared 2.5 s into a run that began with the
    line change, sb_yeVhNXSE5Fo 238.8)."""
    w0 = t + PRE_REF[0] - 0.2
    w1 = t + body + SIG[1] + pad + 0.1
    if w0 < 0:
        return []
    S, s0 = px.window(w0, w1 - w0)
    fps = FPS15
    if len(S) < (w1 - w0) * fps * 0.9:
        return []
    n = len(S)
    E = _onset_energy(S)
    out, last = [], -1e9
    nref = int(round((PRE_REF[1] - PRE_REF[0]) * fps))
    for i in range(1, n):
        ti = s0 + i / fps
        if not (t - 0.2 <= ti <= t + body):
            continue
        if E[i] >= ONSET_T and E[i - 1] < ONSET_T and ti - last >= ONSET_GAP:
            last = ti
            r0 = i - int(round((-PRE_REF[0]) * fps))            # reference span start
            a = i + int(round((SIG[0]) * fps)) - SHIFT * (pad > 0)
            b = a + int(round((SIG[1] - SIG[0]) * fps)) + 2 * SHIFT * (pad > 0)
            if r0 < 0 or b > n:
                continue
            ref = np.median(S[r0:r0 + nref], axis=0)
            out.append((round(ti, 3), float(E[i:i + int(fps)].max()), (S[a:b] - ref) * MASK))
    return out


PAD = SHIFT * STEP / detect_fx.FPS            # s of extra frames a scored onset carries for the shift search


def onsets_of(items, pad=PAD, log=None):
    """[(key, t, onset, peak, R)] for line items [(key, video, t, body)], one proxy open at a time."""
    by = collections.defaultdict(list)
    for it in items:
        by[it[1]].append(it)
    out = []
    for video in sorted(by):
        px = fx_proxy.Proxy(video)
        for key, _, t, body in sorted(by[video], key=lambda r: r[2]):
            out += [(key, t, onset, peak, R) for onset, peak, R in _line_stacks(px, t, body, pad)]
        px.close()
        if log:
            log(video, len(by[video]))
    return out


REC_K = 3                                     # the recording no-effect class scores by its 3rd-best template: one
                                              # unscreened effect among the samples cannot carry it


def _templates(neg=True):
    """Library templates plus, when made, the no-effect templates from recordings (cmd_negatives)."""
    T = np.load(TPL)
    names, sig = list(T['names']), [T['sig'].astype(np.float32)]
    if neg and os.path.exists(NEG):
        N = np.load(NEG)
        names += list(N['names'])
        sig.append(N['sig'].astype(np.float32))
    return names, np.concatenate(sig)


class Bank:
    """The templates as one matrix; score() gives each onset its best templates and its score per class."""

    def __init__(self, neg=True):
        self.names, self.TM = _templates(neg)
        self.nt = self.TM.shape[1] // (TW * TH * 3)
        cls = [n.split('|')[0] for n in self.names]
        self.classes = sorted(set(cls))
        self.members = [np.array([j for j, c in enumerate(cls) if c == k]) for k in self.classes]

    def score(self, stacks, chunk=24):
        out = []
        for c0 in range(0, len(stacks), chunk):
            part = stacks[c0:c0 + chunk]
            Ws = [np.stack([R[d:d + self.nt].reshape(-1) for d in range(2 * SHIFT + 1) if d + self.nt <= len(R)])
                  for _, _, _, _, R in part]
            C_all = _norm(np.concatenate(Ws).astype(np.float32)) @ self.TM.T        # [shifts of all, templates]
            i = 0
            for (key, t, onset, peak, _), W in zip(part, Ws):
                C = C_all[i:i + len(W)]
                i += len(W)
                best = C.max(0)
                order = np.argsort(-best)[:8]
                out.append({'key': key, 'onset': onset, 'start': round(onset - t, 3), 'peak': round(peak, 2),
                            'best': [[self.names[j], round(float(best[j]), 3), int(C[:, j].argmax()) - SHIFT]
                                     for j in order],
                            'cls': {k: round(float(np.sort(best[m])[-min(REC_K, len(m)) if k == '(rec)' else -1]), 3)
                                    for k, m in zip(self.classes, self.members)}})
        return out


def _split(videos):
    """Videos whose plain card changes give no-effect templates (every other one, sorted), and the rest."""
    v = sorted(videos)
    return set(v[0::2]), set(v[1::2])


def _plain_card_changes(data, known):
    """{video: [(key, video, t, dur)]} of plain card-change sightings: a card change, no background change, no
    known effect."""
    sm = data['sight_meta']
    by = collections.defaultdict(list)
    for k, v in data['sightings'].items():
        m = sm[k]
        if v.get('skipped') or 'events' not in v or (m['section'], m['scenario_id']) in known:
            continue
        if m['card_changed'] and not m['bg_changed']:
            video, t = k.rsplit('|', 1)
            by[video].append((k, video, float(t), m.get('dur')))
    return by


def cmd_negatives(a):
    """No-effect templates from the recordings themselves: onsets on plain card-change lines (no known effect, no
    background change) of every other recording. A non-speaking card dimming at a line start, the commonest false
    call (as a tutorial-arrow dimmer), has few examples in the library. Effects are rare on such lines, so the few a
    random sample may hold weigh little against the margin. Validation then uses only the other recordings (scan
    --holdout)."""
    import random
    data = json.load(open(detect_fx.OUT_EVENTS, encoding='utf-8'))
    by = _plain_card_changes(data, _known())
    train, _ = _split(by)
    rnd = random.Random(1)
    res = []
    for video in sorted(train):
        lines = sorted(rnd.sample(by[video], min(a.lines, len(by[video]))), key=lambda r: r[2])
        res.append([(k, o, p, R.astype(np.float16)) for k, _, o, p, R in onsets_of(_lines(lines), pad=0)])
    # screen: a 'plain' line can hold an effect the data lacks (the first sample held an item cut-in,
    # sb_yeVhNXSE5Fo 739.3 s, which then out-scored the cut-in templates on 39 of 51 cut-in lines); drop samples that
    # clearly match a library effect. Not lower: at 0.6, 208 samples went, among them the card dims that are the
    # point of these templates (they score ~0.6-0.7 against the tutorial dimmers)
    T = np.load(TPL)
    eff = np.array([not n.startswith('(') for n in T['names']])
    TE = T['sig'][eff].astype(np.float32)
    names, sigs, dropped = [], [], []
    for part in res:
        rnd.shuffle(part)
        kept = 0
        for key, onset, peak, R in part:
            x = _norm(R.astype(np.float32).reshape(1, -1))[0]
            sc = float((TE @ x).max())
            if sc >= a.screen:
                dropped.append((key, onset, round(sc, 2)))
                continue
            if kept < a.per_video:
                names.append(f"(rec)|{key}|{onset:.2f}|plain card change")
                sigs.append(x)
                kept += 1
    out = a.out or NEG
    np.savez_compressed(out, names=np.array(names), sig=np.stack(sigs).astype(np.float16),
                        videos=np.array(sorted(train)))
    print('wrote', out, len(names), 'no-effect templates from', len(train), 'recordings;', len(dropped),
          f'samples dropped as effect-like (>= {a.screen}):', dropped[:20])


def label_of(v):
    """Template class of a library line. Cases whose lines show no effect in the client are no-effect classes:
    every wipe variant (none renders in the tutorial-mode client; lib_b06, lib_b07), wipe_bg (a background change),
    misc (setjunction is its one visible effect), and the cards calibration capture (cards entering, leaving,
    changing)."""
    cmd = ' '.join(c for c in v['command'] if c)
    if v['role'] != 'effect':
        return f"({v['role']})"
    if v['case'] == 'cal_cards':
        return '(card)'
    if v['case'] == 'wipe_bg':
        return '(bg change)'
    if v['case'] == 'wipe':
        return '(line)'
    if v['case'] == 'misc':
        return 'setjunction' if 'setjunction' in cmd else '(cardout)' if 'cardout' in cmd else '(line)'
    return v['case']


def cmd_templates(a):
    """A signature per onset in every library line: effect lines by case; base, cardout and after lines kept as the
    no-effect classes (the card leaving or coming back, a line change)."""
    lib = json.load(open(OUT, encoding='utf-8'))
    items = _lines([(k, v['video'], v['t'], v['dur']) for k, v in lib.items()])
    names, sigs, peaks = [], [], []
    for key, _, onset, peak, R in onsets_of(items, pad=0):
        v = lib[key]
        label = label_of(v)
        names.append(f"{label}|{v['scenario_id']}|{onset - v['t']:+.2f}|{' '.join(c for c in v['command'] if c)}")
        sigs.append(R.astype(np.float32).reshape(-1))
        peaks.append(peak)
    S = _norm(np.stack(sigs)).astype(np.float16)
    out = a.out or TPL
    np.savez_compressed(out, names=np.array(names), sig=S, peak=np.array(peaks))
    cnt = collections.Counter(n.split('|')[0] for n in names)
    eff = {c for c in cnt if not c.startswith('(')}
    cases = {label_of(v) for v in lib.values()} - {c for c in cnt if c.startswith('(')}
    print('wrote', out, len(names), 'templates;', len(eff), 'of', len(cases), 'effect classes have an onset; none:',
          sorted(cases - eff), '; no-effect:', {c: n for c, n in cnt.items() if c.startswith('(')})


def _known():
    """Recording lines whose effect is known: item cut-ins (D4 command) and the black fog (_src.effect)."""
    known = {}
    ann = os.path.join(ROOT, 'archive', 'rebuild', 'annotated')
    for f in os.listdir(ann):
        if f.startswith('ch') and f.endswith('.json') and not f.endswith('.videos.json'):
            prev_fog = False
            for x in json.load(open(os.path.join(ann, f), encoding='utf-8')):
                if any('adv_cutin' in (c or '') for c in x.get('command') or []):
                    known[(f, x['scenario_id'])] = 'cutin'
                elif ((x.get('_src') or {}).get('effect') or '').startswith('adv_ef_black_fog'):
                    # the fog stays on over several lines; only the line it comes in on has an event
                    if not prev_fog:
                        known[(f, x['scenario_id'])] = 'st_black_fog'
                prev_fog = ((x.get('_src') or {}).get('effect') or '').startswith('adv_ef_black_fog')
    return known


def _scan_rows(a, data):
    sm = data['sight_meta']
    rows = []
    for k, v in data['sightings'].items():
        video, t = k.rsplit('|', 1)
        if a.videos and video not in a.videos or v.get('skipped') or 'events' not in v:
            continue
        rows.append((k, video, float(t), sm[k].get('dur')))
    if a.holdout and os.path.exists(NEG):
        train = set(np.load(NEG)['videos'])
        rows = [r for r in rows if r[1] not in train]
    items = _lines(rows)
    if a.known_only:
        known = _known()
        items = [it for it in items if (sm[it[0]]['section'], sm[it[0]]['scenario_id']) in known
                 or sm[it[0]]['card_changed'] and not sm[it[0]]['bg_changed']]
    return items


def cmd_scan(a):
    """Every onset in every recording line (lines and durations from archive/detect/fx_events.json) scored against every
    template, from the proxies (fx_proxy.py build)."""
    import time
    t0 = time.time()
    data = json.load(open(detect_fx.OUT_EVENTS, encoding='utf-8'))
    items = _scan_rows(a, data)
    by = collections.defaultdict(list)
    for it in items:
        by[it[1]].append(it)
    print(len(items), 'lines in', len(by), 'videos')
    bank = Bank(neg=not a.no_neg)
    res = []
    for video in sorted(by):
        st = onsets_of(by[video])
        res += bank.score(st)
        print(f'  {video}: {len(by[video])} lines, {len(st)} onsets  ({time.time() - t0:.0f} s)', flush=True)
    out = a.out or RMATCH
    json.dump({'meta': {'script': 'analysis/scripts/fx_library.py scan', 'templates': os.path.relpath(TPL, ROOT),
                        'negatives': os.path.relpath(NEG, ROOT) if not a.no_neg and os.path.exists(NEG) else None,
                        'frames': 'archive/proxy (fx_proxy.py)', 'size': [TW, TH], 'step': STEP, 'pre_ref': PRE_REF,
                        'sig': SIG, 'shift': SHIFT, 'lags': LAGS, 'onset_t': ONSET_T, 'onset_gap': ONSET_GAP,
                        'body': BODY, 'seconds': round(time.time() - t0)}, 'events': res},
              open(out, 'w', encoding='utf-8'), ensure_ascii=False)
    print('wrote', out, len(res), f'onsets, {time.time() - t0:.0f} s')
    report(*_truths(res))


THR, MARGIN = 0.6, 0.1                        # decision: effect score and lead over the best no-effect class (validate)


def decide(r, thr=THR, margin=MARGIN):
    """(label, score) of an onset, or None: the best effect class if it scores >= thr and beats every no-effect class
    (a line change, a card coming or going, a background change) by margin."""
    eff = [(v, k) for k, v in r['cls'].items() if not k.startswith('(')]
    non = max([v for k, v in r['cls'].items() if k.startswith('(')] or [0])
    if not eff:
        return None
    v, k = max(eff)
    return (k, v) if v >= thr and v - non >= margin else None


def lead(r, cls=None):
    """(effect class, its score, its lead over the best no-effect class): the ranking key for review. cls: that
    class, else the best effect class."""
    v, k = (r['cls'][cls], cls) if cls else max((v, k) for k, v in r['cls'].items() if not k.startswith('('))
    non = max([v for k, v in r['cls'].items() if k.startswith('(')] or [0])
    return k, v, round(v - non, 3)


def line_calls(onsets, thr=THR, margin=MARGIN):
    """The labels a line's onsets get, best first."""
    calls = [d for d in (decide(r, thr, margin) for r in onsets) if d]
    return sorted(calls, key=lambda d: -d[1])


def _truths(res):
    data = json.load(open(detect_fx.OUT_EVENTS, encoding='utf-8'))
    sm = data['sight_meta']
    known = _known()
    by = collections.defaultdict(list)
    for r in res:
        by[r['key']].append(r)
    train = set(np.load(NEG)['videos']) if os.path.exists(NEG) else set()
    truth = {}
    for k in by:
        m = sm[k]
        t = known.get((m['section'], m['scenario_id']))
        if t is None and m['card_changed'] and not m['bg_changed'] and k.rsplit('|', 1)[0] not in train:
            t = 'card change'                 # only in recordings the no-effect templates were not taken from
        if t:
            truth[k] = t
    return by, truth


def source_of(key):
    """kuria (01_-08_: auto mode x1) or sb (straightbet, sb_: tapped, x5)."""
    v = key.rsplit('|', 1)[0]
    return 'kuria' if v[:2].isdigit() else 'sb' if v.startswith(('sb_', 'st_')) else 'other'


def report(by, truth, thrs=(0.5, 0.6, 0.7), margins=(0.0, 0.05, 0.1, 0.15, 0.2), point=(THR, MARGIN)):
    """Known lines under the decision rule: item cut-ins and black-fog onset lines should get their label, plain card
    changes none. A sweep over thr and margin, per source (kuria x1 / straightbet x5), then the confusions at one point."""
    n = collections.Counter((source_of(k), t) for k, t in truth.items())
    srcs = sorted({s for s, _ in n})
    print('known lines:', {f'{s}:{t}': c for (s, t), c in sorted(n.items())})
    print('  thr  margin  ' + '  '.join(f'{s + ": cutin":>11s} {"fog":>9s} {"card called fx":>20s}' for s in srcs))
    sweep = {}
    for thr in thrs:
        for margin in margins:
            ok = collections.Counter()
            for k, t in truth.items():
                calls = line_calls(by[k], thr, margin)
                ok[(source_of(k), t)] += bool(calls) if t == 'card change' else any(c[0] == t for c in calls)
            sweep[(thr, margin)] = ok
            cells = []
            for s in srcs:
                nc = n[(s, 'card change')]
                cells.append(f'{ok[(s, "cutin")]:5d}/{n[(s, "cutin")]:<5d} {ok[(s, "st_black_fog")]:4d}/{n[(s, "st_black_fog")]:<4d}'
                             f' {ok[(s, "card change")]:6d}/{nc:<6d}({ok[(s, "card change")] / max(nc, 1):4.0%})')
            print(f'  {thr:.2f} {margin:5.2f}  ' + '  '.join(cells))
    conf = collections.defaultdict(collections.Counter)
    for k, t in truth.items():
        calls = line_calls(by[k], *point)
        conf[t][calls[0][0] if calls else '-'] += 1
    print(f'at thr {point[0]}, margin {point[1]}: top call per known line')
    for t, c in conf.items():
        print(f'  {t:12s} {c.most_common(10)}')
    return sweep


def dev_items(n_card=500, seed=1):
    """The development set: every sighting of a known cut-in line or black-fog onset line, and n_card plain card
    changes from the recordings the no-effect templates were not taken from. [(key, video, t, body, truth)]"""
    import random
    data = json.load(open(detect_fx.OUT_EVENTS, encoding='utf-8'))
    sm = data['sight_meta']
    known = _known()
    train = set(np.load(NEG)['videos']) if os.path.exists(NEG) else set()
    pos = []
    for k, v in data['sightings'].items():
        m = sm[k]
        t = known.get((m['section'], m['scenario_id']))
        if t and not v.get('skipped') and 'events' in v:
            video, ts = k.rsplit('|', 1)
            pos += [(it, t) for it in _lines([(k, video, float(ts), m.get('dur'))])]
    cards = [r for video, rows in _plain_card_changes(data, known).items() if video not in train for r in rows]
    cards = random.Random(seed).sample(sorted(cards), min(n_card, len(cards)))
    neg = [(it, 'card change') for it in _lines(cards)]
    return [(*it, t) for it, t in sorted(pos + neg)]


def cmd_devset(a):
    """Onset stacks of the development set, from the proxies -> archive/calibration/fx_devset.npz."""
    import time
    t0 = time.time()
    rows = dev_items(a.cards)
    truth = {r[0]: r[4] for r in rows}
    st = onsets_of([r[:4] for r in rows])
    lens = np.array([len(R) for *_, R in st])
    np.savez(DEV, keys=np.array([s[0] for s in st]), t=np.array([s[1] for s in st]),
             onset=np.array([s[2] for s in st]), peak=np.array([s[3] for s in st]), lens=lens,
             R=np.concatenate([R.astype(np.float16) for *_, R in st]),
             lines=np.array(list(truth)), truth=np.array([truth[k] for k in truth]))
    print('wrote', DEV, len(truth), 'lines', collections.Counter(truth.values()), len(st), f'onsets, {time.time() - t0:.0f} s')


def load_dev():
    """(stacks [(key, t, onset, peak, R)], truth {key: label}) of the development set, held in memory."""
    D = np.load(DEV)
    R = D['R'].astype(np.float32)
    ends = np.cumsum(D['lens'])
    st = [(str(k), float(t), float(o), float(p), R[e - n:e]) for k, t, o, p, n, e in
          zip(D['keys'], D['t'], D['onset'], D['peak'], D['lens'], ends)]
    return st, dict(zip(map(str, D['lines']), map(str, D['truth'])))


def cmd_validate(a):
    """Known recording lines under the decision rule (decide). Default: the development set in memory (cmd_devset),
    scored against the current templates; --file: a scan's output."""
    import time
    t0 = time.time()
    if a.file:
        res = json.load(open(a.file, encoding='utf-8'))['events']
        report(*_truths(res))
        return
    if not os.path.exists(DEV):
        cmd_devset(argparse.Namespace(cards=500))
    st, truth = load_dev()
    t1 = time.time()
    res = Bank(neg=not a.no_neg).score(st)
    by = collections.defaultdict(list)
    for r in res:
        by[r['key']].append(r)
    for k in truth:
        by.setdefault(k, [])                  # a line with no onset gets no call
    print(f'dev set: {len(truth)} lines, {len(st)} onsets; loaded {t1 - t0:.1f} s, scored {time.time() - t1:.1f} s')
    report(by, truth)
    if a.out:
        json.dump({'meta': {'script': 'fx_library.py validate (dev set)'}, 'events': res},
                  open(a.out, 'w', encoding='utf-8'), ensure_ascii=False)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    e = sub.add_parser('extract'); e.add_argument('captures', nargs='+')
    sub.add_parser('report')
    m = sub.add_parser('match'); m.add_argument('--k', type=int, default=3)
    c = sub.add_parser('sheet'); c.add_argument('captures', nargs='+')
    t = sub.add_parser('templates'); t.add_argument('--out')
    sc = sub.add_parser('scan'); sc.add_argument('--videos', nargs='*')
    sc.add_argument('--known-only', action='store_true'); sc.add_argument('--out')
    sc.add_argument('--holdout', action='store_true', help='only recordings not used by negatives')
    sc.add_argument('--no-neg', action='store_true', help='library templates only')
    ng = sub.add_parser('negatives'); ng.add_argument('--out')
    ng.add_argument('--lines', type=int, default=60); ng.add_argument('--per-video', type=int, default=14)
    ng.add_argument('--screen', type=float, default=0.75)
    dv = sub.add_parser('devset'); dv.add_argument('--cards', type=int, default=500)
    v = sub.add_parser('validate'); v.add_argument('--file'); v.add_argument('--out')
    v.add_argument('--no-neg', action='store_true')
    a = ap.parse_args()
    {'extract': cmd_extract, 'report': cmd_report, 'match': cmd_match, 'sheet': cmd_sheet, 'templates': cmd_templates,
     'scan': cmd_scan, 'validate': cmd_validate, 'negatives': cmd_negatives, 'devset': cmd_devset}[a.cmd](a)


if __name__ == '__main__':
    main()
