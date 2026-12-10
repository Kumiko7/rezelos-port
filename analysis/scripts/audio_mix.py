"""D7 timeline mixer and audio residual (completion plan 4.6).

For each recording, mix the timeline the data predicts, at the recording's own line
times: music (bg_music / stopbgm, looping at the .awb loop points, 1 s crossfade),
sound effects (se, *_loop until stopse), voices (straightbet only; cut when the next
line is set up), anime clips. Every source is fitted to the recording by a small
start-time search around the moment the data predicts, and one gain per source class
(per track for music) by non-negative least squares. The residual is the recording's
power the mix does not explain, per line span (a line's first sighting up to the next
sighting in the same recording).

Mixing is in the log-mel power domain (audio_cache.py): power adds between independent
sources, so the mix is sum(gain * 10^(dB/10)).

usage:
  audio_mix.py run [video...] [--out archive/detect/audio_residual.json]    (default: every recording)
  audio_mix.py summary [report.json]
Module use (tuning in memory): load_data(), timeline(video), mix(video, tl) -> Mix
"""
import collections, glob, json, os, re, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio_cache import load as cached, FPS, CACHE, ROOT, ARCHIVE   # noqa: E402

BGM_LOOPS = json.load(open(os.path.join(ROOT, 'viewer', 'public', 'bgm', 'loops.json'), encoding='utf-8'))
# D7 voice overlays a detection script must not see (its own output): AUDIO_PRE_OVERLAY=all (cues and
# residual-placed story clips; detect_barks.py) or grunts (only the residual-placed clips; locate_grunts.py)
PRE_OVERLAY = {'all': {'cue', 'residual'}, 'grunts': {'residual'}}.get(os.environ.get('AUDIO_PRE_OVERLAY', ''), set())
ANN = os.environ.get('AUDIO_ANN') or os.path.join(ARCHIVE, 'rebuild', 'annotated')   # annotated lines read (scratch runs)
XFADE = 1.0             # s: Sound.Player.CrossFade / StopBGM default duration
TAIL = 8.0              # s: span of a recording's last line
MAX_SPAN = 30.0         # s: longer spans are cut here (menus, battles, reloads between lines)
VOICE_LAG = 0.2         # s: voices start 0.14-0.31 s after OCR first sees their line (findings, Voices)
CHAR_S = 0.1                # typing at x1, s a character (slot2_waits.py)
SLOT2_SB = 2.0              # straightbet: a slot-2 effect's median onset after the line's start (D7, 2026-11-17)
SHIFT = {'bgm': (-1.0, 3.0), 'se': (-0.4, 1.0), 'voice': (-0.3, 0.8), 'bark': (-0.35, 0.6), 'movie': (-1.0, 1.0)}
FIT_S = {'bgm': 90.0, 'se': 4.0, 'voice': 6.0, 'bark': 1.5, 'movie': 10.0}


def has_cmd(x, name):
    return any(l.split(',')[0].strip() == name for c in x['command'] for l in c.lower().split('<br>'))


_DATA = None


def load_data():
    """sections {sec: lines} and sightings {video: [sighting]} from the annotated files."""
    global _DATA
    if _DATA:
        return _DATA
    secs, seen = {}, collections.defaultdict(list)
    for p in sorted(glob.glob(os.path.join(ANN, 'ch*_s*[0-9].json'))):
        sec = int(re.findall(r'_s(\d+)\.json$', p)[0])
        lines = json.load(open(p, encoding='utf-8'))
        secs[sec] = lines
        for i, x in enumerate(lines):
            s = x.get('_src') or {}
            copies = s.get('copies') or ([{'video': s['video'], 't': s['t']}] if s.get('t') is not None else [])
            for c in copies:
                seen[c['video']].append({'t': float(c['t']), 'sec': sec, 'i': i, 'next': c.get('next')})
    for v in seen:
        seen[v].sort(key=lambda s: s['t'])
    movies = collections.defaultdict(list)
    for f in ('movie_matches.json', 'movie_matches_sb.json'):
        p = os.path.join(ARCHIVE, f)
        if os.path.exists(p):
            for m in json.load(open(p, encoding='utf-8')):
                movies[m['video']].append(m)
    hits = json.load(open(os.path.join(ARCHIVE, 'detect', 'voice_hits.json'), encoding='utf-8'))
    # D7 overlays not yet in the published data: voice cues (detect_barks.py decide) and story voices
    # placed on the residual (locate_grunts.py); the mixer plays them as if applied
    pending = {'cue': {}, 'voice': {}}
    p = os.path.join(ARCHIVE, 'detect', 'voice_cues.json')
    if os.path.exists(p):
        for v in json.load(open(p, encoding='utf-8')).values():
            pending['cue'][(v['sec'], v['sid'])] = v
    p = os.path.join(ARCHIVE, 'detect', 'voice_grunts.json')
    if os.path.exists(p):
        for v in json.load(open(p, encoding='utf-8'))['placed']:
            pending['voice'][(v['sec'], v['sid'])] = v['clip']
    cards = collections.defaultdict(list)          # scene and CLEAR card times per recording
    for f in ('scene_cards.json', 'scene_cards_sb.json'):
        p = os.path.join(ARCHIVE, f)
        if os.path.exists(p):
            for v, cs in json.load(open(p, encoding='utf-8')).items():
                cards[v] += sorted(c['start'] for c in cs)
    _DATA = {'secs': secs, 'seen': dict(seen), 'movies': movies, 'voice_hits': hits, 'pending': pending,
             'cards': dict(cards)}
    return _DATA


def music_at(lines, i):
    """the data's music at line i in file order: latest bg_music, None after a stopbgm."""
    for x in reversed(lines[:i + 1]):
        if x['bg_music'] and 'stopbgm' not in x['bg_music']:
            return x['bg_music']
        if has_cmd(x, 'stopbgm') or 'stopbgm' in x['bg_music']:
            return None
    return None


def timeline(video):
    """line spans and source events the data predicts for one recording.

    span:  {key: (video, t), sec, sid, i, t0, t1, jump}
    event: {kind, name, t (predicted start, s), end (s or None), loop (bool), span (index), why}
    """
    D = load_data()
    sl = D['seen'].get(video, [])
    voiced = video.startswith(('sb_', 'st_', 'sega_'))
    spans, events = [], []
    cur = None                  # (track, event index)
    loops = []                  # running *_loop effects (event indices)
    for k, s in enumerate(sl):
        lines = D['secs'][s['sec']]
        x = lines[s['i']]
        nt = sl[k + 1]['t'] if k + 1 < len(sl) else s['t'] + TAIL
        prev = sl[k - 1] if k else None
        if prev is None or prev['sec'] != s['sec']:
            jump = True
        else:
            px = lines[prev['i']]
            nxt = {t['next_scenario_id'] for b in px['branch_list'] for t in b['transition_list']}
            jump = prev['next'] != x['scenario_id'] and x['scenario_id'] not in nxt
        spans.append({'key': [video, s['t']], 'sec': s['sec'], 'sid': x['scenario_id'], 'i': s['i'],
                      't0': s['t'], 't1': min(nt, s['t'] + MAX_SPAN), 'jump': jump})
        si = len(spans) - 1
        t = s['t']
        # music
        if jump:
            want = music_at(lines, s['i'])
        elif x['bg_music'] and 'stopbgm' not in x['bg_music']:
            want = x['bg_music']
        elif has_cmd(x, 'stopbgm') or 'stopbgm' in x['bg_music']:
            want = None
        else:
            want = cur[0] if cur else None
        if (cur[0] if cur else None) != want:
            if cur:
                events[cur[1]]['end'] = t
            cur = None
            if want:
                events.append({'kind': 'bgm', 'name': want, 't': t, 'end': None, 'loop': True, 'span': si,
                               'why': 'jump' if jump and not x['bg_music'] else 'bg_music'})
                cur = (want, len(events) - 1)
        # sound effects
        if jump or has_cmd(x, 'stopse') or 'stopse' in x['se']:
            for e in loops:
                if events[e]['end'] is None:
                    events[e]['end'] = t
            loops = []
        se = x['se'].strip().replace('"', '')
        if se and 'stopse' not in se:
            loop = 'loop' in se
            events.append({'kind': 'se', 'name': se.split(',')[0], 't': t, 'end': None, 'loop': loop, 'span': si})
            if loop:
                loops.append(len(events) - 1)
        for slot, c in enumerate(x['command']):
            # command[2] starts when the typing ends (0.1 s a character at x1); its waits count in the x1
            # recordings, speed mode (straightbet) skips them and the player taps: SLOT2_SB after the start
            ts = t if slot < 2 else (t + SLOT2_SB if video.startswith('sb_') else
                                     t + CHAR_S * len(re.sub(r'\s', '', x.get('msg_text') or '')))
            for l in c.lower().replace('"', '').split('<br>'):
                a = [p.strip() for p in l.split(',')]
                if a[0] == 'wait' and len(a) > 1 and slot == 2 and not video.startswith('sb_'):
                    ts += float(a[1]) / 1000
                if a[0] == 'se' and len(a) > 1:
                    loop = 'loop' in a[2:] or a[1].endswith('_loop')
                    events.append({'kind': 'se', 'name': a[1], 't': min(ts, nt), 'end': None, 'loop': loop, 'span': si})
                    if loop:
                        loops.append(len(events) - 1)
        # voices: from the line's setup to the next line's setup (HcaPlayer.Stop in SetLive2DChara).
        # Story voices (advs_) only where voices are on (straightbet); a voice cue (vo_adv) on lines
        # without a story voice, and in the くりあ recordings (older client) also on story-voiced lines
        # The data's voice: a story clip (advs_) or a cue (`vo_adv_<bank>,<cue>`, apply_detections D7).
        # PRE_OVERLAY (detection scripts): the voice before the D7 overlays (_src.voice_pre), so what
        # they find never comes from what they published; overlays not applied yet are mixed as pending
        key = (s['sec'], x['scenario_id'])
        src = x.get('_src') or {}
        how = (src.get('voice_overlay') or {}).get('how')
        voice = (src.get('voice_pre', '') if how in PRE_OVERLAY else x['voice']).strip()
        cue = None if 'cue' in PRE_OVERLAY else D['pending']['cue'].get(key)
        if not voice and 'residual' not in PRE_OVERLAY and voiced:
            voice = D['pending']['voice'].get(key, '')
        if voice and 'advs_' not in voice:                   # a cue in the data: both clients play it
            sheet, name = voice.split(',', 1) if ',' in voice else ('vo_adv_' + voice.split('_')[1], voice)
            events.append({'kind': 'bark', 'name': sheet[len('vo_adv_'):] + '__' + name.strip(), 't': t + VOICE_LAG,
                           'end': nt, 'loop': False, 'span': si})
        elif voiced and voice:
            for v in filter(None, re.split(r'[\n,]', voice)):
                events.append({'kind': 'voice', 'name': v.strip(), 't': t + VOICE_LAG, 'end': nt, 'loop': False, 'span': si})
        elif cue and (cue['applied'] or not voiced):         # pending, or the older client's cue on a story-voiced line
            events.append({'kind': 'bark', 'name': cue['bank'] + '__' + cue['cue'], 't': t + VOICE_LAG, 'end': nt,
                           'loop': False, 'span': si})
    if cur:
        events[cur[1]]['end'] = spans[-1]['t1'] if spans else None
    for e in loops:
        if events[e]['end'] is None:
            events[e]['end'] = spans[-1]['t1']
    # a looping effect does not outlive its scene: in every recording the loops the data never stops
    # fall silent before the next scene card (くりあ 03/04/05/07, straightbet; D7 note). Whether the
    # original data had a stopse there or the client stops loops on leaving the scene is open
    cs = D['cards'].get(video, [])
    for e in events:
        if e['kind'] == 'se' and e['loop']:
            nc = next((c for c in cs if c > e['t']), None)
            if nc is not None and (e['end'] is None or e['end'] > nc):
                e['end'] = nc
                e['why_end'] = 'scene card'
    for m in D['movies'].get(video, []):
        events.append({'kind': 'movie', 'name': m['clip'], 't': m['start'], 'end': None, 'loop': False, 'span': None,
                       'match_end': m['end']})
    return {'video': video, 'spans': spans, 'events': events}


# ---------------------------------------------------------------- mixing

def source_frames(kind, name, n, loop=False):
    """power (n, NMEL) of a source played from its start for n frames (looping if asked), or None."""
    L = cached(kind, name)
    if L is None:
        return None
    P = 10 ** (L / 10)
    if len(P) >= n:
        return P[:n]
    if not loop:
        return np.vstack([P, np.zeros((n - len(P), P.shape[1]), P.dtype)])
    if kind == 'bgm' and name in BGM_LOOPS:
        a, b = int(BGM_LOOPS[name]['start'] * FPS), int(BGM_LOOPS[name]['end'] * FPS)
        b = min(b, len(P))
    else:
        a, b = 0, len(P)
    idx = np.arange(n)
    over = idx >= b
    idx[over] = a + (idx[over] - b) % max(1, b - a)
    return P[idx]


FLOOR = -60.0           # dB: log spectra are clamped here for alignment (track silence is -120,
                        # the recording's AAC floor about -90: unclamped, silence decides the correlation)


def _corr_shift(Xdb, Sdb, f0, lo, hi, nfit):
    """best start frame in [f0+lo, f0+hi] for a source whose log spectrum is Sdb, by correlation of
    mean-removed clamped log spectra over nfit frames; returns (frame, corr, corr at f0)."""
    best = (f0, -2.0)
    at0 = -2.0
    S = np.maximum(Sdb[:nfit], FLOOR)
    S = S - S.mean(0)
    for f in range(max(0, f0 + lo), f0 + hi + 1):
        Xs = np.maximum(Xdb[f:f + len(S)], FLOOR)
        if len(Xs) < len(S) // 2 or len(Xs) < 4:
            continue
        Ss = S[:len(Xs)]
        Xm = Xs - Xs.mean(0)
        c = float((Xm * Ss).sum() / (np.linalg.norm(Xm) * np.linalg.norm(Ss) + 1e-9))
        if c > best[1]:
            best = (f, c)
        if f == f0:
            at0 = c
    return best[0], best[1], at0


def track(name):
    """(power frames, loop start frame, loop end frame) of a BGM track."""
    P = 10 ** (cached('bgm', name) / 10)
    if name in BGM_LOOPS:
        a, b = int(BGM_LOOPS[name]['start'] * FPS), min(len(P), int(BGM_LOOPS[name]['end'] * FPS))
    else:
        a, b = 0, len(P)
    return P, a, b


def track_index(q, a, b):
    """frames of the track at positions q (array; < 0: not started -> -1), looping [a, b)."""
    q = np.asarray(q).copy()
    over = q >= b
    q[over] = a + (q[over] - b) % max(1, b - a)
    q[q < 0] = -1
    return q


def _pearson(A, B):
    A = A - A.mean(0)
    B = B - B.mean(0)
    return float((A * B).sum() / (np.linalg.norm(A) * np.linalg.norm(B) + 1e-9))


CELL_T, CELL_B, CELL_FLOOR = 0.25, 4, -30.0   # judged cells: 0.25 s x 4 mel bands, clamped at -30 dB
CHUNK = 20.0           # s: music position re-checked per chunk (jumps: upload edits, resumed tracks)
JUMP_CORR, JUMP_GAIN = 0.5, 0.15   # a chunk re-anchors when its free fit reaches JUMP_CORR and beats continuing by JUMP_GAIN
GAIN_RANGE = (0.01, 3.0)   # music gain per chunk, relative to the recording's shared music gain
TRACK_OWN = 0.8        # music alignment corr from which a track keeps its own fitted gain
MUSIC_GOOD = 0.6       # music alignment corr above which a track informs the shared music gain
SE_GOOD = 0.5          # effect alignment corr above which an effect event informs the effect gain
SE_GAIN = {'kuria': 0.12, 'sb': 0.074}   # effect gain where a recording has too few well-aligned effects: the median
                        # of the gains fitted where it could be (くりあ 03/04/07: 0.021, 0.117, 0.84; straightbet,
                        # 13 recordings: 0.002-0.21, median 0.074). A 1.0 fallback played effects 10-30x too loud
SE_RANGE = (0.25, 4.0)  # a fitted effect gain is bounded to this range around SE_GAIN
PRE = 5.0               # s: a track may have started this long before the line the data puts it on
WIN = 40.0              # s: recording window the track position is fitted on


def align_bgm(Xdb, name, f_line, f_stop):
    """track position at the line's frame (q0, frames) from the recording.

    Two hypotheses: reset (the track starts within -PRE..+3 s of the line, position 0 then) and free (any
    position: the client resuming a track, Sound.Player.Play(reset=False)). Scores are the Pearson
    correlation of clamped log spectra over the window. Returns dict(q0, corr, reset_q0, reset_corr, mode)."""
    P, a, b = track(name)
    Tdb = np.maximum(10 * np.log10(P + 1e-12), FLOOR)
    w0 = max(0, f_line - int(PRE * FPS))
    w1 = min(len(Xdb), max(f_stop, f_line + int(3 * FPS)), f_line + int(WIN * FPS))
    R = np.maximum(Xdb[w0:w1], FLOOR)
    nR = len(R)
    if nR < int(2 * FPS):
        return {'q0': 0, 'corr': None, 'reset_q0': 0, 'reset_corr': None, 'mode': 'short'}

    def score(q0):
        idx = track_index(np.arange(w0, w1) - f_line + q0, a, b)
        T = np.where(idx[:, None] >= 0, Tdb[np.maximum(idx, 0)], FLOOR)
        return _pearson(R, T)
    # reset: the track's position-0 frame within [f_line - PRE, f_line + 3 s]
    cand = range(-int(3 * FPS), int(PRE * FPS) + 1, 2)
    rs = [(score(q0), q0) for q0 in cand]
    rc, rq = max(rs)
    rq = max((score(q), q) for q in range(rq - 2, rq + 3))[1]
    rc = score(rq)
    # free: FFT cross-correlation of z-normalised spectra over every position of the looped track
    L = b + nR
    idx = track_index(np.arange(L), a, b)
    T = Tdb[idx]
    Rz = (R - R.mean(0)) / (R.std(0) + 1e-6)
    Tz = (T - T.mean(0)) / (T.std(0) + 1e-6)
    nfft = 1 << int(np.ceil(np.log2(L + nR)))
    xc = np.fft.irfft(np.conj(np.fft.rfft(Rz, nfft, axis=0)) * np.fft.rfft(Tz, nfft, axis=0), nfft, axis=0).sum(1)[:b]
    best = None
    for k in np.argsort(xc)[::-1][:5]:             # position at the window start
        q0 = int(k) + (f_line - w0)
        c = score(q0)
        if best is None or c > best[0]:
            best = (c, q0)
    fc, fq = best
    mode = 'free' if fc > rc + 0.1 and fc > 0.3 else 'reset'
    return {'q0': fq if mode == 'free' else rq, 'corr': round(fc if mode == 'free' else rc, 3),
            'reset_q0': rq, 'reset_corr': round(rc, 3), 'free_q0': fq, 'free_corr': round(fc, 3), 'mode': mode}


def nnls(A, b, iters=300):
    """min |Ax - b|, x >= 0 (projected gradient with exact line search; few columns)."""
    AtA, Atb = A.T @ A, A.T @ b
    x = np.maximum(np.linalg.lstsq(A, b, rcond=None)[0], 0)
    for _ in range(iters):
        g = AtA @ x - Atb
        g[(x <= 0) & (g > 0)] = 0
        d = g @ AtA @ g
        if d <= 1e-30:
            break
        x = np.maximum(x - (g @ g) / d * g, 0)
    return x


class Mix:
    """The recording, the fitted mix and its residual (all power, frames x bands)."""

    def __init__(self, video, tl=None, align=True, classes=('bgm', 'se', 'voice', 'bark', 'movie')):
        self.video = video
        self.tl = tl or timeline(video)
        Xdb = cached('rec', video)
        if Xdb is None:
            raise SystemExit('no cache for ' + video)
        self.Xdb = Xdb
        self.X = 10 ** (Xdb / 10)
        n = len(self.X)
        self.n = n
        self.layers = {}                     # column name -> power (n, NMEL)
        self.placed = []                     # events with their fitted start
        evs = [e for e in self.tl['events'] if e['kind'] in classes and int(round(e['t'] * FPS)) < n]
        # music: align every instance first (its start may precede its line), then lay them out
        mus = [e for e in evs if e['kind'] == 'bgm']
        for e in mus:
            fl = int(round(e['t'] * FPS))
            fe = n if e.get('end') is None else min(n, int(round(e['end'] * FPS)))
            if cached('bgm', e['name']) is None:
                e['_al'] = None
                continue
            al = align_bgm(Xdb, e['name'], fl, fe) if align else {'q0': 0, 'mode': 'reset', 'corr': None}
            fs = fl - al['q0'] if al['mode'] in ('reset', 'short') else fl - int(PRE * FPS)
            e['_al'] = {**al, 'fl': fl, 'fe': fe, 'fs': max(0, fs, fl - int(PRE * FPS))}
        for j, e in enumerate(mus):
            al = e['_al']
            if al is None:
                self.placed.append({**e, 'missing': True})
                continue
            stop = al['fe']
            if j + 1 < len(mus) and mus[j + 1].get('_al') and abs(mus[j + 1]['t'] - (e.get('end') or -1)) < 1e-6:
                stop = min(stop, max(al['fs'] + 1, mus[j + 1]['_al']['fs']))
            P, la, lb = track(e['name'])
            xf = int(XFADE * FPS)
            f = np.arange(al['fs'], min(n, stop + xf))
            q = f - al['fl'] + al['q0']
            # re-anchor the position where the recording's track jumps (an edit in the upload, or the
            # client resuming the track): per CHUNK s, if the free fit beats continuing clearly
            reanchors = []
            if align:
                Tdb = np.maximum(10 * np.log10(P + 1e-12), FLOOR)
                ch = int(CHUNK * FPS)
                for c in range(al['fl'] + ch, stop - ch // 2, ch):
                    k = c - al['fs']
                    if k <= 0 or k + ch > len(f):
                        continue
                    R = np.maximum(Xdb[c:c + ch], FLOOR)
                    ii = track_index(q[k:k + ch], la, lb)
                    cont = _pearson(R, np.where(ii[:, None] >= 0, Tdb[np.maximum(ii, 0)], FLOOR))
                    fr = align_bgm(Xdb, e['name'], c, c + ch)
                    if fr.get('free_corr') is not None and fr['free_corr'] >= JUMP_CORR and fr['free_corr'] > cont + JUMP_GAIN:
                        # the jump happened somewhere in the chunk before c: the switch frame that fits
                        # best (old position before it, new after), by per-frame correlation over bands
                        k0 = max(0, k - ch)
                        newq = f[k0:k + ch] - c + fr['free_q0']
                        R2 = np.maximum(Xdb[f[k0]:f[k0] + len(newq)], FLOOR)
                        def frame_corr(qq):
                            ii = track_index(qq, la, lb)
                            T = np.where(ii[:, None] >= 0, Tdb[np.maximum(ii, 0)], FLOOR)
                            A, B = R2 - R2.mean(1, keepdims=True), T - T.mean(1, keepdims=True)
                            return (A * B).sum(1) / (np.linalg.norm(A, axis=1) * np.linalg.norm(B, axis=1) + 1e-9)
                        co, cn = frame_corr(q[k0:k + ch]), frame_corr(newq)
                        gain_at = np.concatenate([[0], np.cumsum(cn - co)])     # switching at j adds sum(cn - co)[j:]
                        j = int(np.argmax(gain_at[-1] - gain_at[:-1]))
                        sw = k0 + j
                        q[sw:] = f[sw:] - c + fr['free_q0']
                        reanchors.append([round(f[sw] / FPS, 2), round(fr['free_q0'] / FPS, 2), round(cont, 2), fr['free_corr']])
            idx = track_index(q, la, lb)
            env = np.ones(len(f), np.float32)
            if al['mode'] != 'free':
                k = min(len(f), xf)
                env[:k] = np.linspace(0, 1, k) ** 2
            out = f >= stop
            if e.get('end') is not None or stop < al['fe']:
                env[out] = np.linspace(1, 0, out.sum()) ** 2 if out.any() else env[out]
            else:
                env[out] = 0
            env[idx < 0] = 0
            lay = self.layers.setdefault(e['name'], np.zeros_like(self.X))
            lay[f] += P[np.maximum(idx, 0)] * env[:, None]
            self.placed.append({**{k: v for k, v in e.items() if k != '_al'}, 'f': int(al['fs']), 'frames': len(f),
                                'corr': al.get('corr'), 'mode': al['mode'], 'q0': round(al['q0'] / FPS, 2),
                                'reset_corr': al.get('reset_corr'), 'free_corr': al.get('free_corr'),
                                'free_q0': round(al.get('free_q0', 0) / FPS, 2), 'col': e['name'], 'reanchors': reanchors})
        for e in evs:
            if e['kind'] == 'bgm':
                continue
            f0 = int(round(e['t'] * FPS))
            end = n if e.get('end') is None else min(n, int(round(e['end'] * FPS)))
            dur = end - f0 + int(SHIFT[e['kind']][1] * FPS) + 1
            if e['kind'] == 'movie':
                dur = len(cached('movie', e['name'])) if cached('movie', e['name']) is not None else 1
            S = source_frames(e['kind'], e['name'], max(dur, 1), loop=e['loop'])
            if S is None:
                self.placed.append({**e, 'missing': True})
                continue
            f, c, c0 = f0, None, None
            if align:
                lo, hi = (int(v * FPS) for v in SHIFT[e['kind']])
                if e['kind'] == 'movie':                     # the match window is somewhere inside the clip
                    lo, hi = -len(S) + int(1 * FPS), int(1 * FPS)
                f, c, c0 = _corr_shift(Xdb, 10 * np.log10(S + 1e-12), f0, lo, hi, int(FIT_S[e['kind']] * FPS))
                f = max(0, f)
            stop = n if e.get('end') is None or e['kind'] == 'movie' else min(n, int(round(e['end'] * FPS)))
            if e['kind'] in ('voice', 'bark'):
                stop = min(n, stop + int(0.15 * FPS))
            m = min(len(S), n - f, max(0, stop - f))
            if m <= 0:
                continue
            col = e['kind']
            lay = self.layers.setdefault(col, np.zeros_like(self.X))
            lay[f:f + m] += S[:m]
            self.placed.append({**e, 'f': f, 'frames': m, 'corr': c, 'corr0': c0, 'col': col})
        self.fit()

    def fit(self):
        """Robust gains: one EQ curve per recording (the recording chain's frequency response, from
        cells where music alone is modelled) and one scalar per column (median ratio over cells the
        column dominates). Medians, so unmodelled sounds on top (the residual this is about) don't pull
        the gains up the way least squares does."""
        cols = sorted(self.layers)
        self.eq = np.ones(self.X.shape[1], np.float32)
        if not cols:
            self.gain, self.M = {}, np.zeros_like(self.X)
            return
        tot = sum(self.layers.values())
        rows = np.arange(0, self.n, 2)
        T = tot[rows]
        X = self.X[rows]
        music = [c for c in cols if c.startswith('bgm_')]
        if music:
            Mu = sum(self.layers[c][rows] for c in music)
            ok = (Mu.sum(1) >= 0.95 * T.sum(1)) & (Mu.max(1) > 0)
            if ok.sum() > 200:
                with np.errstate(divide='ignore', invalid='ignore'):
                    r = np.log(X[ok] + 1e-12) - np.log(Mu[ok] + 1e-12)
                v = Mu[ok] > Mu[ok].max(1, keepdims=True) * 1e-4      # cells the track actually has energy in
                eq = np.array([np.median(r[:, k][v[:, k]]) if v[:, k].sum() > 50 else np.nan for k in range(r.shape[1])])
                eq = np.where(np.isnan(eq), np.nanmedian(eq), eq)
                self.eq = np.exp(eq - np.median(eq)).astype(np.float32)
        self.gain = {}
        good = np.zeros(self.n, bool)                     # frames of effects that aligned well
        for e in self.placed:
            if e['kind'] == 'se' and not e.get('missing') and (e.get('corr') or 0) >= SE_GOOD:
                good[e['f']:e['f'] + min(e['frames'], int(3 * FPS))] = True
        for c in cols:
            L = self.layers[c][rows] * self.eq
            dom = (L.sum(1) >= 0.8 * (T * self.eq).sum(1)) & (L.sum(1) > 0)
            if c == 'se':
                dom &= good[rows]
                if dom.sum() < 20:                        # too few well-aligned effects in this recording
                    self.gain[c] = SE_GAIN['sb' if self.video.startswith(('sb_', 'st_', 'sega_')) else 'kuria']
                    continue
            if dom.sum() < 20:
                dom = L.sum(1) > 0
            Ld, Xd = L[dom], X[dom]
            v = Ld > Ld.max(1, keepdims=True) * 1e-3
            self.gain[c] = float(np.exp(np.median(np.log(Xd[v] + 1e-12) - np.log(Ld[v] + 1e-12)))) if v.any() else 0.0
            if c == 'se':
                ref = SE_GAIN['sb' if self.video.startswith(('sb_', 'st_', 'sega_')) else 'kuria']
                self.gain[c] = min(max(self.gain[c], ref * SE_RANGE[0]), ref * SE_RANGE[1])
        # one music gain per recording: every correctly placed track gets the same gain (one BGM volume;
        # 02: 0.075-0.089 over six tracks), so a per-track gain would only absorb a wrong or silent track.
        # The shared gain is the median over tracks whose instances aligned well
        mus = [c for c in cols if c.startswith('bgm_')]
        if mus:
            good = [self.gain[c] for c in mus
                    if any(e['kind'] == 'bgm' and e.get('col') == c and (e.get('corr') or 0) >= MUSIC_GOOD for e in self.placed)]
            shared = float(np.median(good if good else [self.gain[c] for c in mus]))
            self.track_gain = {c: self.gain[c] for c in mus}
            for c in mus:
                best = max((e.get('corr') or 0 for e in self.placed if e['kind'] == 'bgm' and e.get('col') == c), default=0)
                # a track whose shape the recording confirms keeps its own gain: most tracks sit within
                # 0.5 dB of the shared gain, but some play about 10 dB off it (01 comical03 +10, every07,
                # only03; every05 -14), though their decoded files are mastered like the rest (a cue
                # volume in the BGM cue sheets, not read yet). A wrong track aligns poorly and gets the shared gain
                self.gain[c] = self.track_gain[c] if best >= TRACK_OWN else shared
        self.M = sum(self.gain[c] * self.layers[c] for c in cols) * self.eq
        # the music volume can change inside a recording (04: about 20 dB down from 290 to 586 s, with the
        # track's shape intact, chunk corr 0.8): the music gain follows per CHUNK s, a median over the
        # cells music dominates, bounded to GAIN_RANGE around the shared gain. The track and its position
        # still have to be right: the wrong-track control fails as before (D7 note)
        self.music_curve = None
        if mus:
            Mu = sum(self.gain[c] * self.layers[c] for c in mus) * self.eq
            other = self.M - Mu
            curve = np.ones(self.n, np.float32)
            ch = int(CHUNK * FPS)
            for a in range(0, self.n, ch):
                b = min(self.n, a + ch)
                m, x, o = Mu[a:b], self.X[a:b], other[a:b]
                dom = (m.sum(1) > 4 * o.sum(1)) & (m.sum(1) > 0)
                if dom.sum() < 3 * FPS:
                    continue
                v = m[dom] > m[dom].max(1, keepdims=True) * 1e-3
                r = float(np.exp(np.median(np.log(x[dom][v] + 1e-12) - np.log(m[dom][v] + 1e-12))))
                curve[a:b] = min(max(r, GAIN_RANGE[0]), GAIN_RANGE[1])
            self.music_curve = curve
            self.M = other + Mu * curve[:, None]

    def span_stats(self, f0, f1, M=None):
        M = self.M if M is None else M
        X = self.X[f0:f1]
        Mm = M[f0:f1]
        if len(X) == 0:
            return None
        ex = np.maximum(X - Mm, 0).sum()
        de = np.maximum(Mm - X, 0).sum()
        tot = X.sum()
        nb = X.size
        # the judged measure: dB difference of recording and mix on cells of CELL_T s x CELL_B bands,
        # both clamped at CELL_FLOOR dB (silence against silence is no difference). Median over the
        # span's cells: |dB| (mad_db) and signed (+: the recording is louder, something unmodelled)
        kt = min(len(X), int(round(CELL_T * FPS)))
        n = (len(X) // kt) * kt
        a = X[:n].reshape(-1, kt, X.shape[1]).mean(1).reshape(-1, X.shape[1] // CELL_B, CELL_B).mean(2)
        b = Mm[:n].reshape(-1, kt, X.shape[1]).mean(1).reshape(-1, X.shape[1] // CELL_B, CELL_B).mean(2)
        d = np.maximum(10 * np.log10(a + 1e-12), CELL_FLOOR) - np.maximum(10 * np.log10(b + 1e-12), CELL_FLOOR)
        return {'level': round(float(10 * np.log10(tot / nb + 1e-12)), 1),
                'model_level': round(float(10 * np.log10(Mm.sum() / nb + 1e-12)), 1),
                'res_level': round(float(10 * np.log10(ex / nb + 1e-12)), 1),
                'excess': round(float(ex / (tot + 1e-12)), 3),
                'deficit': round(float(de / (Mm.sum() + 1e-12)), 3) if Mm.sum() > 0 else None,
                'mad_db': round(float(np.median(np.abs(d))), 2), 'signed_db': round(float(np.median(d)), 2),
                'p90_db': round(float(np.percentile(np.abs(d), 90)), 2)}


def one(v):
    """report rows for one recording (worker process)."""
    mx = Mix(v)
    rows = []
    kinds = collections.defaultdict(set)
    for e in mx.placed:
        if e.get('missing') or e.get('f') is None:
            continue
        for k, sp in enumerate(mx.tl['spans']):
            f0, f1 = int(sp['t0'] * FPS), int(sp['t1'] * FPS)
            if e['f'] < f1 and e['f'] + e['frames'] > f0:
                kinds[k].add(e['kind'])
    for k, s in enumerate(mx.tl['spans']):
        f0, f1 = int(s['t0'] * FPS), int(s['t1'] * FPS)
        st = mx.span_stats(f0, f1)
        if st:
            rows.append({**s, **st, 'sources': sorted(kinds[k])})
    se_good = [e for e in mx.placed if e['kind'] == 'se' and (e.get('corr') or 0) >= SE_GOOD]
    return v, {'gain': mx.gain, 'eq': [round(float(x), 3) for x in mx.eq], 'se_good': len(se_good), 'spans': rows,
               'events': [{k: (round(e[k], 3) if isinstance(e.get(k), float) else e.get(k))
                           for k in ('kind', 'name', 't', 'end', 'span', 'f', 'corr', 'mode', 'q0', 'reset_corr',
                                     'free_corr', 'free_q0', 'reanchors', 'missing')} for e in mx.placed]}


def run(videos, out, workers=4):
    from concurrent.futures import ProcessPoolExecutor
    res = json.load(open(out, encoding='utf-8')) if os.path.exists(out) else {}
    with ProcessPoolExecutor(workers) as ex:
        for v, r in ex.map(one, videos):
            res[v] = r
    json.dump(res, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print(f'audio residual: {len(videos)} recordings -> {out}', flush=True)


if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == 'run':
        out = os.path.join(ARCHIVE, 'detect', 'audio_residual.json')
        if '--out' in a:
            out = a[a.index('--out') + 1]
            a = a[:a.index('--out')] + a[a.index('--out') + 2:]
        workers = 4
        if '--workers' in a:
            workers = int(a[a.index('--workers') + 1])
            a = a[:a.index('--workers')] + a[a.index('--workers') + 2:]
        vids = a[1:] or sorted(load_data()['seen'])
        run(vids, out, workers)
