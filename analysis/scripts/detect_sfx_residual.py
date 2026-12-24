"""Sound effects on the audio residual (D7, completion plan 4.6).

detect_sfx.py fingerprints the ADV effects against the whole recording, where music and voices
cover them (79% cross-source agreement). Here every effect of the library (se_adv, 235 cues) is
searched at each line start on the residual of a mix *without* effects (audio_mix.py: music,
story voices, voice cues, anime clips removed), with clamped log-mel correlation like the voice
cues (detect_barks.search, lags LAG). The same search inside the line (NULL_AT s in) is the null.

Output: archive/detect/sfx_residual.json
  {video: [{"t", "sec", "sid", "effect", "corr", "lag", "second", "second_corr", "null", "top", "data_se"}]}
  keyed by (video, t) of the sighting; data_se is the line's published se field.
usage: detect_sfx_residual.py [video...] [--workers N]
       detect_sfx_residual.py scan [video...] [--workers N]   (anywhere in the recording -> sfx_scan.json)
       detect_sfx_residual.py scan_check
       detect_sfx_residual.py check          (agreement across recordings and with the data)
"""
import collections, itertools, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audio_mix as am                                   # noqa: E402
import detect_barks as db                                # noqa: E402
from audio_cache import FPS, ARCHIVE                     # noqa: E402

LAG = (-0.25, 1.2)      # s: the se field plays at line setup, se commands in a later slot
NULL_AT = 1.8
OUT = os.path.join(ARCHIVE, 'detect', 'sfx_residual.json')


def one(video):
    D = am.load_data()
    mx = am.Mix(video, classes=('bgm', 'voice', 'bark', 'movie'))
    Rdb = db.residual_db(mx)
    rows = []
    for s in mx.tl['spans']:
        x = D['secs'][s['sec']][s['i']]
        f0 = int(round(s['t0'] * FPS))
        r = db.search(Rdb, f0, '*se', top=5, lag=LAG)
        if not r:
            continue
        nl = None
        if s['t1'] - s['t0'] >= NULL_AT + 1.5:
            n = db.search(Rdb, f0 + int(NULL_AT * FPS), '*se', top=1, lag=(0, 0.3))
            nl = n[0][0] if n else None
        sec = next((y for y in r[1:] if y[1] != r[0][1]), (None, None, None))
        rows.append({'t': s['t0'], 'sec': s['sec'], 'sid': s['sid'], 'effect': r[0][1], 'corr': r[0][0], 'lag': r[0][2],
                     'second': sec[1], 'second_corr': sec[0], 'null': nl, 'top': [list(y) for y in r],
                     'data_se': x['se'].replace('"', '').split(',')[0].strip()})
    return video, rows


def run(videos, workers):
    from concurrent.futures import ProcessPoolExecutor
    res = json.load(open(OUT, encoding='utf-8')) if os.path.exists(OUT) else {}
    with ProcessPoolExecutor(workers) as ex:
        for v, rows in ex.map(one, videos):
            res[v] = rows
    json.dump(res, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print(f'sfx residual: {sum(len(r) for r in res.values())} line sightings in {len(res)} recordings -> {OUT}', flush=True)


def check():
    res = json.load(open(OUT, encoding='utf-8'))
    allc = np.array([r['corr'] for rows in res.values() for r in rows])
    nul = np.array([r['null'] for rows in res.values() for r in rows if r['null'] is not None])
    print('corr q', np.percentile(allc, [50, 90, 95, 99]).round(2), 'null q', np.percentile(nul, [50, 90, 95, 99, 99.9]).round(2))
    by = collections.defaultdict(list)
    for v, rows in res.items():
        for r in rows:
            by[(r['sec'], r['sid'])].append((v, r))
    for th in (0.6, 0.7, 0.75, 0.8, 0.85, 0.9):
        n = agree = 0
        for sights in by.values():
            for (va, a), (vb, b) in itertools.combinations(sights, 2):
                if min(a['corr'], b['corr']) >= th:
                    n += 1
                    agree += a['effect'] == b['effect']
        hits = [r for rows in res.values() for r in rows if r['corr'] >= th]
        withdata = [r for r in hits if r['data_se']]
        same = sum(r['effect'] == r['data_se'] or r['data_se'] in r['effect'] for r in withdata)
        datase = [r for rows in res.values() for r in rows if r['data_se']]
        found = sum(any(y[1] == r['data_se'] and y[0] >= th for y in r['top']) for r in datase)
        print(f'corr >= {th}: {len(hits)} sightings ({np.mean(nul >= th) * 100:.1f}% of nulls); pairs {n} same effect '
              f'{agree / max(n, 1):.2f}; on lines with a data se, same effect {same}/{len(withdata)}; data se re-found {found}/{len(datase)}')


def _main():
    a = sys.argv[1:]
    workers = 4
    if '--workers' in a:
        workers = int(a[a.index('--workers') + 1])
        a = a[:a.index('--workers')] + a[a.index('--workers') + 2:]
    out = None
    if '--out' in a:
        out = a[a.index('--out') + 1]
        a = a[:a.index('--out')] + a[a.index('--out') + 2:]
    if a and a[0] == 'check':
        check()
    elif a and a[0] == 'scan':
        scan(a[1:] or sorted(am.load_data()['seen']), workers, out or SCAN_OUT)
    elif a and a[0] == 'scan_check':
        scan_check(out or SCAN_OUT)
    elif a and a[0] == 'decide':
        decide(out or SCAN_OUT)
    else:
        run(a or sorted(am.load_data()['seen']), workers)


# ---------------------------------------------------------------- scan mode: anywhere in the recording (fdiff block-FFT)
SCAN_OUT = os.path.join(ARCHIVE, 'detect', 'sfx_scan_v2.json')
SCAN_LEN = 2.0          # s: max active template window compared
NFFT = 4096             # overlap-save block FFT size (~47.5 s at 86.1 fps)
PRE_Z, PRE_CORR = 5.5, 0.16   # generous pre-filter (calibration + VFX->SE paired lookup)
SEP = 0.8               # s: per-effect NMS window
WTA_WIN = 0.45          # s: cross-effect winner-takes-all clustering window
SE_REACH = 15.0         # s: max time after line start to attribute to that line

# UI / system sounds: kept in WTA competition so they absorb themselves and never false-match scenario SEs,
# then flagged is_ui=True so apply_sfx skips them.
UI_SE = {
    'point_get1', 'point_get2', 'point_get3', 'card_draw', 'card_discard',
    'branch_in01', 'challenge_clear', 'battle_start', 'gage_burst', 'gage_move',
    'panel_open', 'scene_title', 'zone_title', 'zone_result',
}

_W_TEMPLATES = None


def _prep_templates():
    """Load all SE templates trimmed to active envelope, frequency-differenced (fdiff), pre-FFT'd for overlap-save."""
    import glob
    from audio_cache import CACHE
    out = []
    for p in sorted(glob.glob(os.path.join(CACHE, 'se', '*.npy'))):
        raw_name = os.path.basename(p)[:-4]
        if raw_name == 'walk01_loop':
            continue  # 100.0% bit-identical to walk01; avoid self-tie in WTA
        E = np.maximum(np.load(p).astype(np.float32), db.FLOOR)
        fmax = E.max(1)
        pk = float(fmax.max())
        act = np.nonzero(fmax > max(pk - 35.0, db.FLOOR))[0]
        if not len(act):
            continue
        a0, a1 = int(act[0]), int(act[-1]) + 1
        E_trim = E[a0:min(a1, a0 + int(SCAN_LEN * FPS))]
        if len(E_trim) < 6 or float(E_trim.std()) < 1.0:
            continue
        T = np.diff(E_trim, axis=1).astype(np.float32)
        Tz = T - T.mean()
        nrm = float(np.linalg.norm(Tz))
        if nrm < 1e-6:
            continue
        Tz /= nrm
        Tf_conj = np.conj(np.fft.rfft(Tz, NFFT, axis=0)).astype(np.complex64)
        canon = raw_name.split(';')[0].strip()
        is_loop = canon.endswith('_loop')
        out.append((canon, a0, len(E_trim), round((a1 - a0) / FPS, 2), is_loop, Tf_conj, E_trim))
    return out


def _scan_worker_init():
    global _W_TEMPLATES
    _W_TEMPLATES = _prep_templates()


def scan_one(video, templates=None):
    """Frequency-differenced (fdiff) overlap-save block-FFT correlation of every SE against the full recording
    residual (BGM + story voices + Pass-1 barks + movies subtracted; NO SEs subtracted), followed by cross-effect
    winner-takes-all (WTA) clustering ranked by robust z-score."""
    from audio_cache import CACHE
    if not os.path.exists(os.path.join(CACHE, 'rec', video + '.npy')):
        return video, []
    templates = templates if templates is not None else (_W_TEMPLATES or _prep_templates())
    D = am.load_data()
    mx = am.Mix(video, classes=('bgm', 'voice', 'bark', 'movie'))
    Rdb = db.residual_db(mx)
    R_fd = np.diff(Rdb, axis=1).astype(np.float32)
    N, B = R_fd.shape
    if N < 32:
        return video, []
    s1 = np.concatenate([[0.0], np.cumsum(R_fd.astype(np.float64).sum(1))])
    s2 = np.concatenate([[0.0], np.cumsum((R_fd.astype(np.float64) ** 2).sum(1))])
    nmax = max(t[2] for t in templates)
    step = NFFT - nmax + 1
    blocks = []
    for pos in range(0, N, step):
        seg = R_fd[pos:pos + NFFT]
        Rf = np.fft.rfft(seg, NFFT, axis=0).astype(np.complex64)
        blocks.append((pos, Rf))
    raw_peaks = []
    stride = 8 if N > 5000 else 2
    for canon, a0, n, act_s, is_loop, Tf_conj, E_raw in templates:
        K = N - n + 1
        if K <= 0:
            continue
        num = np.empty(K, np.float32)
        for pos, Rf in blocks:
            if pos >= K:
                break
            c = np.fft.irfft((Rf * Tf_conj).sum(1), NFFT)
            take = min(step, K - pos)
            num[pos:pos + take] = c[:take]
        M = n * B
        m = (s1[n:n + K] - s1[:K]) / M
        var = np.maximum(s2[n:n + K] - s2[:K] - M * m ** 2, 0.0)
        cc = (num / np.sqrt(np.maximum(var, 1e-9))).astype(np.float32)
        cc[var < M * 0.25] = 0.0
        sub = cc[::stride]
        med = float(np.median(sub))
        mad = float(np.median(np.abs(sub - med))) * 1.4826 + 1e-6
        z = (cc - med) / mad
        cand = np.nonzero((z >= PRE_Z) & (cc >= PRE_CORR))[0]
        if not len(cand):
            continue
        kept = []
        for k in cand[np.argsort(-z[cand])]:
            ki = int(k)
            if any(abs(ki - h) < SEP * FPS for h in kept):
                continue
            kept.append(ki)
            seg_raw = Rdb[ki:ki + n]
            rc = am._pearson(seg_raw, E_raw) if len(seg_raw) == n else 0.0
            p90 = float(np.percentile(seg_raw, 90)) if len(seg_raw) else db.FLOOR
            t_at = (ki - a0) / FPS
            raw_peaks.append((float(z[ki]), float(cc[ki]), round(rc, 3), round(p90, 1),
                              round(t_at, 2), canon, act_s, is_loop))
    # Cross-effect Winner-Takes-All (WTA) clustering: highest z wins within +-WTA_WIN s
    # (keep unrelated ambient *_loop separate from one-shots, but merge same-stem foo / foo_loop pairs)
    raw_peaks.sort(key=lambda r: -r[0])
    events = []
    for pk in raw_peaks:
        zv, cv, rc, p90, t_at, canon, act_s, is_loop = pk
        stem = canon[:-5] if is_loop else canon
        matched = None
        for ev in events:
            ev_stem = ev['effect'][:-5] if ev['is_loop'] else ev['effect']
            if (ev['is_loop'] == is_loop or ev_stem == stem) and abs(t_at - ev['t_at']) <= WTA_WIN:
                matched = ev
                break
        if matched is None:
            events.append({
                'effect': canon, 't_at': t_at, 'z': round(zv, 1), 'corr': round(cv, 3),
                'raw_corr': rc, 'res_p90': p90, 'act_s': act_s, 'is_loop': is_loop,
                'is_ui': canon in UI_SE, 'runners': [],
            })
        elif (ev_stem != stem) and all(r[0] != canon for r in matched['runners']) and len(matched['runners']) < 3:
            matched['runners'].append([canon, round(zv, 1), round(cv, 3), rc])
    # Attribute each winning event to the line on screen
    sl = D['seen'].get(video, [])
    ts_arr = [s['t'] for s in sl]
    import bisect
    out = []
    for ev in sorted(events, key=lambda e: e['t_at']):
        t_at = ev['t_at']
        idx = bisect.bisect_right(ts_arr, t_at + 0.5) - 1
        s = sl[idx] if idx >= 0 and (t_at - sl[idx]['t']) <= SE_REACH else None
        runners = ev.pop('runners')
        sec_eff, sec_z, sec_c = (runners[0][0], runners[0][1], runners[0][2]) if runners else (None, 0.0, 0.0)
        ev['second'] = sec_eff
        ev['second_z'] = sec_z
        ev['z_margin'] = round(ev['z'] - sec_z, 1)
        if runners:
            ev['top'] = runners
        ev['line_t'] = s['t'] if s else None
        ev['dt'] = round(t_at - s['t'], 2) if s else None
        ev['sec'] = s['sec'] if s else None
        ev['sid'] = D['secs'][s['sec']][s['i']]['scenario_id'] if s else None
        out.append(ev)
    return video, out


def scan(videos, workers, out_path=SCAN_OUT):
    from concurrent.futures import ProcessPoolExecutor
    res = {}
    if workers > 1:
        with ProcessPoolExecutor(workers, initializer=_scan_worker_init) as ex:
            for i, (v, hits) in enumerate(ex.map(scan_one, videos), 1):
                res[v] = hits
                if i % 50 == 0 or i == len(videos):
                    print(f'  sfx_scan {i}/{len(videos)} ({v}: {len(hits)} events)', flush=True)
    else:
        tmpls = _prep_templates()
        for i, v in enumerate(videos, 1):
            _, hits = scan_one(v, tmpls)
            res[v] = hits
            if i % 25 == 0 or i == len(videos):
                print(f'  sfx_scan {i}/{len(videos)} ({v}: {len(hits)} events)', flush=True)
    json.dump(res, open(out_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print(f'sfx scan: {sum(len(h) for h in res.values())} WTA events in {len(res)} recordings -> {out_path}', flush=True)


def scan_check(out_path=SCAN_OUT):
    D = am.load_data()
    res = json.load(open(out_path, encoding='utf-8'))
    shows = collections.defaultdict(set)
    for v, sl in D['seen'].items():
        if v in res:
            for s in sl:
                shows[(s['sec'], D['secs'][s['sec']][s['i']]['scenario_id'])].add(v)
    data = {}
    for sec, lines in D['secs'].items():
        for x in lines:
            se = x['se'].replace('"', '').split(',')[0].strip()
            if se and (sec, x['scenario_id']) in shows:
                data[(sec, x['scenario_id'])] = se
    for zt, ct, zm, rc in (
        (7.0, 0.20, 2.0, 0.30),
        (8.0, 0.22, 2.5, 0.35),
        (9.0, 0.25, 3.0, 0.40),
        (10.0, 0.25, 3.5, 0.40),
        (12.0, 0.28, 4.0, 0.45),
    ):
        got = collections.defaultdict(lambda: collections.defaultdict(set))
        for v, hits in res.items():
            for h in hits:
                if h.get('is_ui') or h['sid'] is None:
                    continue
                if h['z'] >= zt and h['corr'] >= ct and h['z_margin'] >= zm and h['raw_corr'] >= rc:
                    got[(h['sec'], h['sid'])][h['effect']].add(v)
        n = agree = 0
        for line, effs in got.items():
            if len(shows[line]) < 2:
                continue
            for e, vs in effs.items():
                n += 1
                agree += len(vs) >= 2
        refound = sum(1 for line, e in data.items() if e in got.get(line, {}))
        print(f'z>={zt:4.1f} corr>={ct:.2f} zm>={zm:.1f} raw>={rc:.2f}: '
              f'{sum(len(e) for e in got.values()):5d} (line,eff); '
              f'multi-rec {agree}/{n} ({agree / max(n, 1):.2f}); '
              f'existing-se re-found {refound}/{len(data)} ({refound / max(len(data), 1):.2f})')


HITS_OUT = os.path.join(ARCHIVE, 'detect', 'sfx_residual_hits.json')

# Confirmed VFX -> expected SE families (for relaxed paired VFX->SE lookup when a playfx is already on screen)
VFX_SE_PAIRS = {
    'adv_ef_explosion01': {'explosion_l01', 'explosion_s01', 'exp_sky_l01', 'exp_sky_m01'},
    'adv_ef_magic_light': {'magic_heal01', 'magic_cmn01', 'magic_cmn02'},
    'adv_ef_premagic_normal_s': {'magic_iceshield01', 'magic_cmn01', 'magic_cmn02'},
    'adv_ef_premagic_enemy_s': {'magic_iceshield01', 'magic_cmn01', 'magic_cmn02'},
    'adv_ef_iceshield01': {'magic_iceshield01', 'ice_break01'},
    'adv_ef_protect01': {'weapon_clash01', 'weapon_protect01'},
    'adv_ef_on_fire': {'magic_fire01', 'magic_fire02'},
    'adv_ef_electric_shock01_s': {'elec_hit01', 'elec_hit02'},
    'adv_ef_windmagic01': {'magic_wind01', 'magic_wind02'},
    'adv_ef_mimimagic01': {'mimi_attack01'},
    'adv_ef_attack_01': {'rem_arm_hit_body01', 'slapping01', 'invisible_hand02', 'thump01', 'bump01', 'bump02', 'punch01'},
    'adv_ef_zangeki01': {'wilhelm_attack01', 'elsa_attack01', 'elsa_attack02', 'weapon_stab01', 'weapon_clash01', 'weapon_swing01', 'weapon_pose01', 'weapon_pose02', 'crush_slash01'},
    'adv_ef_zangeki02': {'wilhelm_attack01', 'elsa_attack01', 'elsa_attack02', 'weapon_stab01', 'weapon_clash01', 'weapon_swing01', 'crush_slash01', 'ice_break01'},
    'adv_ef_flash02': {'wilhelm_attack01', 'elsa_attack01', 'elsa_attack02', 'weapon_stab01', 'weapon_clash01', 'weapon_swing01', 'rem_arm_hit_wood01', 'dodge01', 'jump01', 'ia_flash01', 'invisible_hand02', 'special01_3'},
}


def _line_paired_ses(x):
    """Set of SE names expected from a line's existing playfx commands."""
    want = set()
    for c in x.get('command') or []:
        for tok in c.split('<br>'):
            t = tok.strip()
            if t.startswith('playfx,'):
                fx = t.split(',')[1].strip()
                if fx in VFX_SE_PAIRS:
                    want |= VFX_SE_PAIRS[fx]
                elif fx.startswith('adv_cutin_item'):
                    want.add('cutin_item01')
                    if fx == 'adv_cutin_item078':
                        want |= {'insect_mass01', 'insect_one01'}
                    elif fx == 'adv_cutin_item012':
                        want.add('vinyl_shake01')
    return want


def _passes_global(h):
    """Calibrated high-precision acceptance (~97-99% verified across 809 recordings)."""
    if h.get('is_ui') or h['sid'] is None:
        return False
    if h['act_s'] < 0.35:
        return h['z'] >= 12.0 and h['corr'] >= 0.40 and h['z_margin'] >= 5.0 and h['raw_corr'] >= 0.75
    return h['z'] >= 10.0 and h['corr'] >= 0.19 and h['z_margin'] >= 3.8 and h['raw_corr'] >= 0.35


def _passes_multi(h):
    """Relaxed threshold when corroborated in >=2 recordings on the same (sec, sid)."""
    if h.get('is_ui') or h['sid'] is None:
        return False
    if h['act_s'] < 0.35:
        return h['z'] >= 9.5 and h['corr'] >= 0.35 and h['z_margin'] >= 3.5 and h['raw_corr'] >= 0.65
    return h['z'] >= 8.5 and h['corr'] >= 0.18 and h['z_margin'] >= 3.0 and h['raw_corr'] >= 0.30


def decide(scan_path=SCAN_OUT, out_path=HITS_OUT):
    """Filter sfx_scan_v2.json into high-precision archive/detect/sfx_residual_hits.json for apply_detections.py."""
    import bisect
    D = am.load_data()
    res = json.load(open(scan_path, encoding='utf-8'))
    # Precompute inter-line span durations, scene card times, and line lookup
    span_dur = {}
    for v, sl in D['seen'].items():
        for i, s in enumerate(sl):
            nt = sl[i + 1]['t'] if i + 1 < len(sl) else s['t'] + 8.0
            span_dur[(v, s['t'])] = nt - s['t']
    by_ss = {(sec, x['scenario_id']): x for sec, ls in D['secs'].items() for x in ls}
    cards = D.get('cards') or {}
    # Count corroborating recordings per (sec, sid, effect)
    multi = collections.defaultdict(set)
    for v, hits in res.items():
        for h in hits:
            if _passes_multi(h):
                multi[(h['sec'], h['sid'], h['effect'])].add(v)
    out = {}
    stats = collections.Counter()
    for v, hits in res.items():
        v_cards = cards.get(v, [])
        kept = []
        for h in hits:
            if h.get('is_ui') or h['sid'] is None:
                continue
            # Reject hits that fall after a scene card between line_t and t_at, or deep inside a battle/menu gap
            lt, t_at = h['line_t'], h['t_at']
            if v_cards and lt is not None and t_at > lt:
                ci = bisect.bisect_right(v_cards, lt + 0.5)
                if ci < len(v_cards) and v_cards[ci] <= t_at + 0.3:
                    stats['dropped_after_card'] += 1
                    continue
            sd = span_dur.get((v, lt), 8.0)
            if sd > 15.0 and h['dt'] > 8.5:
                stats['dropped_battle_gap'] += 1
                continue
            x = by_ss.get((h['sec'], h['sid']))
            why = None
            if _passes_global(h):
                why = 'global'
            elif _passes_multi(h) and len(multi[(h['sec'], h['sid'], h['effect'])]) >= 2:
                why = 'multi_rec'
            elif x is not None:
                want = _line_paired_ses(x)
                if want:
                    # Check winner OR top runners for a VFX-paired SE
                    cands = [(h['effect'], h['z'], h['corr'], h['raw_corr'])]
                    for r in h.get('top') or []:
                        cands.append((r[0], r[1], r[2], r[3]))
                    for eff, zv, cv, rcv in cands:
                        if eff in want and zv >= 6.5 and cv >= 0.16 and rcv >= 0.30:
                            h = {**h, 'effect': eff, 'z': zv, 'corr': cv, 'raw_corr': rcv}
                            why = 'vfx_paired'
                            break
            if why:
                kept.append({
                    'effect': h['effect'], 't': h['t_at'], 'z': h['z'], 'corr': h['corr'],
                    'raw_corr': h['raw_corr'], 'z_margin': h['z_margin'], 'ok': True, 'why': why,
                })
                stats[why] += 1
        if kept:
            kept.sort(key=lambda r: r['t'])
            # Suppress self-sidelobe echo hits of non-loop SFX (e.g. notice01 at +0.82s, beat01 at +0.94s, large_bell01 at +2.62s)
            dedup = []
            for r in kept:
                if not r['effect'].endswith('_loop'):
                    if any(
                        p['effect'] == r['effect']
                        and 0.0 < r['t'] - p['t'] <= 1.2
                        and r['z'] < p['z'] * 0.95
                        and r['corr'] < p['corr'] * 0.85
                        for p in dedup
                    ):
                        stats['dropped_sidelobe'] += 1
                        continue
                dedup.append(r)
            out[v] = dedup
    json.dump(out, open(out_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'sfx residual hits: {sum(len(v) for v in out.values())} hits in {len(out)} recordings '
          f'({dict(stats)}) -> {out_path}', flush=True)


if __name__ == '__main__':
    _main()
