"""Phase-coherent waveform NCC verifier for residual SFX (sfx_residual_hits.json) and voice cues (voice_cues.json).

Spectrogram/log-mel detectors can mistake unsubtracted BGM (e.g. bgm_adv_heartwarm02_cd1_21 solo piano -> notice01,
comical03/every07 -> weapon_clash01) for SFX, emit echo/sidelobe duplicates of long SFX, or let ~0.24s short voice
grunts (e.g. advk_subaru_kirare) match a single syllable inside a longer spoken cue. Game recordings digitally mix the
exact deterministic audio asset waveforms, preserving phase through YouTube AAC/Opus encoding, so normalized waveform
cross-correlation produces a sharp peak (z >> 15) on true matches and noise (z ~ 4-9) on false positives.

Usage:
  python analysis/scripts/verify_audio_wav.py [--video VID ...] [--chapter N] [--sfx] [--barks] [--bgm] [--workers 6] [--apply]

Without --apply, prints a dry-run report of false-positive SFX, echo/sidelobe duplicates, wrong voice cues, and late-intro BGMs.
With --apply, updates archive/detect/sfx_residual_hits.json, voice_cues.json, and/or bgm_music.json in place.
"""
import argparse, collections, glob, json, os, subprocess, sys, time, wave
from concurrent.futures import ProcessPoolExecutor
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio_cache import ARCHIVE  # noqa: E402

SR_FAST = 8000
SR_FULL = 22050
NFFT_V = 32768  # 4.096 s at 8 kHz

# Non-loop SFX whose own waveform has strong autocorrelation sidelobes at dt >= 0.8 s
SIDELOBE_EFFS = {
    'large_bell01', 'warn_bell01', 'notice01', 'insect_one01', 'magic_heal01',
    'rem_transform01', 'insect_mass01', 'whitewhale_vo_howl01', 'drawbridge_move01',
    'door_open01', 'whitewhale_vo_damage01', 'witchcult_away01', 'whitewhale_vo_cry01',
    'rem_arm_trail01', 'whitewhale_vo_roar01', 'elsa_attack02',
}


def find_video(vid):
    for c in (
        os.path.join(ARCHIVE, 'recordings', f'{vid}.mp4'),
        os.path.join(ARCHIVE, 'recordings_st', f'{vid[3:]}.mp4') if vid.startswith('st_') else '',
        os.path.join(ARCHIVE, 'recordings_sb', f'{vid[3:]}.mp4') if vid.startswith('sb_') else '',
        os.path.join(ARCHIVE, 'recordings_sega', f'{vid[5:]}.mp4') if vid.startswith('sega_') else '',
    ):
        if c and os.path.exists(c):
            return c
    return None


def decode_mono(path, sr=SR_FAST, ss=None, dur=None):
    cmd = ['ffmpeg', '-v', 'error']
    if ss is not None:
        cmd += ['-ss', str(max(0.0, ss))]
    if dur is not None:
        cmd += ['-t', str(dur)]
    cmd += ['-i', path, '-vn', '-ac', '1', '-ar', str(sr), '-f', 'f32le', '-']
    p = subprocess.run(cmd, capture_output=True, check=True)
    return np.frombuffer(p.stdout, dtype=np.float32)


def load_wav(path, sr=SR_FAST, max_s=2.0, trim_thresh=0.04):
    with wave.open(path, 'rb') as wf:
        in_sr, ch, sw, raw = wf.getframerate(), wf.getnchannels(), wf.getsampwidth(), wf.readframes(wf.getnframes())
    if sw != 2:
        y = decode_mono(path, sr=sr)
    else:
        y = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        if ch > 1:
            y = y.reshape(-1, ch).mean(1)
        if in_sr != sr:
            n_out = int(round(len(y) * float(sr) / in_sr))
            y = np.fft.irfft(np.fft.rfft(y)[:n_out // 2 + 1], n=n_out).astype(np.float32) * (n_out / len(y))
    full_dur = len(y) / sr
    amp = np.abs(y)
    mx = float(amp.max()) if len(y) else 0.0
    if mx <= 0:
        return np.zeros(0, np.float32), 0.0, full_dur
    act = np.nonzero(amp > mx * trim_thresh)[0]
    a0 = int(act[0]) if len(act) else 0
    a1 = min(int(act[-1]) + 1, a0 + int(max_s * sr)) if len(act) else len(y)
    return y[a0:a1].copy(), a0 / sr, full_dur


def ncc_one(sig, tmpl, lo_i=0, hi_i=None):
    t = tmpl - tmpl.mean()
    tn = float(np.linalg.norm(t))
    L = len(t)
    if len(sig) < L + 320 or tn < 1e-9:
        return 0.0, 0.0, 0
    n = 1 << (len(sig) + L - 1).bit_length()
    cc = np.fft.irfft(np.fft.rfft(sig, n) * np.fft.rfft(t[::-1], n), n)[L - 1:len(sig)]
    cs = np.concatenate([[0.0], np.cumsum(sig.astype(np.float64) ** 2)])
    en = np.sqrt(np.maximum(cs[L:] - cs[:-L], 1e-12))
    ncc = np.abs(cc / (en * tn))
    med = float(np.median(ncc))
    mad = float(np.median(np.abs(ncc - med))) * 1.4826 + 1e-6
    lo_i = max(0, lo_i)
    hi_i = len(ncc) if hi_i is None else min(len(ncc), hi_i)
    if hi_i <= lo_i:
        return 0.0, 0.0, 0
    idx = lo_i + int(np.argmax(ncc[lo_i:hi_i]))
    pk = float(ncc[idx])
    return pk, (pk - med) / mad, idx


_SE = {}
_SE_FULL = {}
_BANKS = {}


def _get_se(name, sr=SR_FAST):
    cache = _SE if sr == SR_FAST else _SE_FULL
    if name not in cache:
        ps = glob.glob(os.path.join(ARCHIVE, 'sfx', f'{name}.wav')) + glob.glob(os.path.join(ARCHIVE, 'sfx', f'{name};*.wav'))
        cache[name] = load_wav(ps[0], sr=sr, max_s=2.0, trim_thresh=0.04) if ps else (None, 0.0, 0.0)
    return cache[name]


def _get_bank(bank):
    if bank not in _BANKS:
        entries = []
        for p in sorted(glob.glob(os.path.join(ARCHIVE, 'voice', 'vo_adv', bank, '*.wav'))):
            y, a0, dur = load_wav(p, sr=SR_FAST, max_s=2.5, trim_thresh=0.03)
            if len(y) < 320:
                continue
            t = y - y.mean()
            tn = float(np.linalg.norm(t))
            if tn < 1e-9:
                continue
            t = (t / tn).astype(np.float32)
            tf = np.fft.rfft(t[::-1], NFFT_V).astype(np.complex64)
            entries.append((os.path.basename(p)[:-4], len(t), a0, dur, tf))
        _BANKS[bank] = entries
    return _BANKS[bank]


def score_bank(sig, bank, ss_off, lag_lo=-0.25, lag_hi=0.90):
    entries = _get_bank(bank)
    if not entries or len(sig) < 4000:
        return []
    sf = np.fft.rfft(sig, NFFT_V).astype(np.complex64)
    cs = np.concatenate([[0.0], np.cumsum(sig.astype(np.float64) ** 2)])
    N = len(sig)
    out = []
    for cname, L, a0, dur, tf in entries:
        if N < L + 320:
            continue
        cc = np.fft.irfft(sf * tf, NFFT_V)[L - 1:N]
        en = np.sqrt(np.maximum(cs[L:] - cs[:-L], 1e-12))
        ncc = np.abs(cc / en)
        med = float(np.median(ncc))
        mad = float(np.median(np.abs(ncc - med))) * 1.4826 + 1e-6
        lo = max(0, int((ss_off + lag_lo + a0) * SR_FAST))
        hi = min(len(ncc), int((ss_off + lag_hi + a0) * SR_FAST))
        if hi <= lo:
            continue
        idx = lo + int(np.argmax(ncc[lo:hi]))
        pk = float(ncc[idx])
        out.append(((pk - med) / mad, pk, cname, round(idx / SR_FAST - ss_off - a0, 3), round(dur, 3)))
    out.sort(reverse=True)
    return out


def _process_video(task):
    vid, sfx_list, vc_list = task
    vp = find_video(vid)
    if not vp:
        return vid, [], []
    audio = decode_mono(vp, sr=SR_FAST)
    N = len(audio)

    sfx_out = []
    for h in sfx_list:
        eff = h['effect']
        if eff.endswith('_loop') or ';' in eff:
            sfx_out.append({**h, 'wav_pk': None, 'wav_z': None, 'wav_t': None, 'is_loop': True})
            continue
        y, a0, dur = _get_se(eff, SR_FAST)
        if y is None or len(y) < 240:
            sfx_out.append({**h, 'wav_pk': None, 'wav_z': None, 'wav_t': None})
            continue
        t0 = max(0.0, h['t'] - 1.2)
        seg = audio[int(t0 * SR_FAST):min(N, int((h['t'] + 3.0) * SR_FAST))]
        pk, z, idx = ncc_one(seg, y)
        exact_t = round(t0 + idx / SR_FAST - a0, 3)
        row = {**h, 'wav_pk': round(pk, 4), 'wav_z': round(z, 2), 'wav_t': exact_t, 'se_dur': round(dur, 2)}
        # Full-band 22.05 kHz check for low-8k hits (saves high-frequency SFX like water_drops_jail01)
        if z < 20.0 and pk < 0.25:
            y22, _, _ = _get_se(eff, SR_FULL)
            if y22 is not None and len(y22) >= 500:
                seg22 = decode_mono(vp, sr=SR_FULL, ss=h['t'] - 1.2, dur=4.0)
                pk22, z22, _ = ncc_one(seg22, y22)
                row['pk22'] = round(pk22, 4)
                row['z22'] = round(z22, 2)
        sfx_out.append(row)

    vc_out = []
    for key, v in vc_list:
        t = v['t']
        t0 = max(0.0, t - 0.5)
        s0 = int(t0 * SR_FAST)
        seg = audio[s0:min(N, s0 + int(3.0 * SR_FAST))]
        scored = score_bank(seg, v['bank'], t - t0)
        if not scored:
            continue
        top1 = scored[0]
        cur = next((x for x in scored if x[2] == v['cue']), None)
        vc_out.append({
            'key': key, 'sec': v['sec'], 'sid': v['sid'], 'bank': v['bank'],
            'old_cue': v['cue'], 'old_z': round(cur[0], 1) if cur else 0.0, 'old_pk': round(cur[1], 3) if cur else 0.0,
            'top1_cue': top1[2], 'top1_z': round(top1[0], 1), 'top1_pk': round(top1[1], 3), 'top1_lag': top1[3],
        })
    return vid, sfx_out, vc_out


def find_sfx_drops(sfx_scored):
    fp_keys, dup_keys = set(), set()
    for v, hs in sfx_scored.items():
        for h in hs:
            if 'z22' in h and h['z22'] < 13.5 and h['pk22'] < 0.20:
                fp_keys.add((v, h['effect'], h['t']))
        surv = [h for h in hs if (v, h['effect'], h['t']) not in fp_keys and not h.get('is_loop') and h.get('wav_t') is not None]
        surv.sort(key=lambda h: h['t'])
        kept = []
        for h in surv:
            is_dup = False
            for prev in kept:
                if prev['effect'] != h['effect']:
                    continue
                dt = h['t'] - prev['t']
                if dt <= 0 or dt > 4.0:
                    continue
                if abs(h['wav_t'] - prev['wav_t']) <= 0.25 and abs(h['t'] - h['wav_t']) > 0.35 and abs(prev['t'] - prev['wav_t']) <= 0.35:
                    dup_keys.add((v, h['effect'], h['t']))
                    is_dup = True
                    break
                if h['effect'] in SIDELOBE_EFFS and dt < min(prev.get('se_dur', 3.0), 3.5) and h['wav_pk'] < prev['wav_pk'] * 0.92:
                    dup_keys.add((v, h['effect'], h['t']))
                    is_dup = True
                    break
            if not is_dup:
                kept.append(h)
    return fp_keys, dup_keys


def find_vc_replacements(vc_scored):
    return [
        x for x in vc_scored
        if x['old_cue'] != x['top1_cue']
        and x['top1_z'] >= 25.0 and x['top1_pk'] >= 0.35
        and x['top1_z'] >= x['old_z'] * 1.8 and x['top1_pk'] >= x['old_pk'] + 0.12
    ]


def verify_late_bgm(bm, vids, apply_fix=False):
    """Waveform-verify late-intro BGM segments (40 <= pos <= 65 after a quiet gap) and back-date confirmed starts."""
    bgm_dir = os.path.join(os.path.dirname(ARCHIVE), 'viewer', 'public', 'bgm')
    intros = {}
    hits = []
    for vid in vids:
        d = bm.get(vid)
        if not d:
            continue
        segs, quiet = d.get('segments', []), d.get('quiet', [])
        for i, s in enumerate(segs):
            prev_end = segs[i - 1]['end'] if i > 0 else 0.0
            gap = s['start'] - prev_end
            if s.get('fresh') or not (40.0 <= s.get('pos', 0) <= 65.0) or gap < s['pos'] - 2.0 or s['start'] - s['pos'] < 0:
                continue
            tr = s['track']
            if tr not in intros:
                bp = os.path.join(bgm_dir, f'{tr}.ogg')
                intros[tr] = decode_mono(bp, sr=SR_FAST, ss=0.0, dur=20.0) if os.path.exists(bp) else None
            y, vp = intros[tr], find_video(vid)
            if y is None or not vp:
                continue
            t0_est = max(0.0, s['start'] - s['pos'])
            t_win = max(0.0, t0_est - 2.0)
            seg = decode_mono(vp, sr=SR_FAST, ss=t_win, dur=24.0)
            pk, z, idx = ncc_one(seg, y)
            t0_wav = round(t_win + idx / SR_FAST, 2)
            if z >= 18.0 and pk >= 0.25 and abs(t0_wav - t0_est) <= 2.0:
                hits.append((vid, tr, s['start'], t0_wav, round(pk, 3), round(z, 1)))
                if apply_fix:
                    old_start = s['start']
                    s['start'], s['fresh'], s['pos'] = t0_wav, True, 0.0
                    s['intro_backdated'] = {'old_start': old_start, 'pk': round(pk, 3), 'z': round(z, 1)}
                    d['quiet'] = [
                        q if (q['end'] <= t0_wav or q['start'] >= old_start) else {**q, 'end': t0_wav}
                        for q in d.get('quiet', [])
                        if q['end'] <= t0_wav or q['start'] >= old_start or (q['start'] < t0_wav and t0_wav - q['start'] >= 6.0)
                    ]
    return hits


def main():
    ap = argparse.ArgumentParser(description='Waveform-NCC audit/cleanup for residual SFX, voice cues, and late-intro BGMs.')
    ap.add_argument('--video', nargs='*', help='Limit to specific recording IDs')
    ap.add_argument('--chapter', type=int, help='Limit voice cues / videos to one chapter number (e.g. 915)')
    ap.add_argument('--sfx', action='store_true', help='Audit sfx_residual_hits.json')
    ap.add_argument('--barks', action='store_true', help='Audit voice_cues.json')
    ap.add_argument('--bgm', action='store_true', help='Audit late-intro starts in bgm_music.json')
    ap.add_argument('--workers', type=int, default=6)
    ap.add_argument('--apply', action='store_true', help='Write verified fixes back to archive/detect/*.json')
    args = ap.parse_args()
    any_flag = args.sfx or args.barks or args.bgm
    do_sfx = args.sfx or not any_flag
    do_barks = args.barks or not any_flag
    do_bgm = args.bgm

    sfx_path = os.path.join(ARCHIVE, 'detect', 'sfx_residual_hits.json')
    vc_path = os.path.join(ARCHIVE, 'detect', 'voice_cues.json')
    bm_path = os.path.join(ARCHIVE, 'detect', 'bgm_music.json')
    sfx_data = json.load(open(sfx_path, encoding='utf-8')) if do_sfx and os.path.exists(sfx_path) else {}
    vc_data = json.load(open(vc_path, encoding='utf-8')) if do_barks and os.path.exists(vc_path) else {}
    bm_data = json.load(open(bm_path, encoding='utf-8')) if do_bgm and os.path.exists(bm_path) else {}

    by_vid_vc = collections.defaultdict(list)
    for k, v in vc_data.items():
        if not v.get('applied'):
            continue
        if args.chapter is not None and v['sec'] // 1000 != args.chapter:
            continue
        by_vid_vc[v['video']].append((k, v))

    if args.video:
        vids = sorted(set(args.video))
    elif args.chapter is not None:
        vids = sorted(set(by_vid_vc) | ({v for v in sfx_data if v in by_vid_vc}))
    else:
        vids = sorted((set(sfx_data) if do_sfx else set()) | set(by_vid_vc) | (set(bm_data) if do_bgm else set()))

    if do_sfx or do_barks:
        tasks = [(v, sfx_data.get(v, []) if do_sfx else [], by_vid_vc.get(v, [])) for v in vids if (do_sfx and v in sfx_data) or v in by_vid_vc]
        t0 = time.time()
        print(f'Verifying {len(tasks)} videos ({sum(len(t[1]) for t in tasks)} SFX, {sum(len(t[2]) for t in tasks)} voice cues)...', flush=True)

        sfx_scored, vc_scored = {}, []
        if args.workers > 1 and len(tasks) > 1:
            with ProcessPoolExecutor(max_workers=args.workers) as ex:
                for i, (v, so, vo) in enumerate(ex.map(_process_video, tasks, chunksize=2), 1):
                    if so:
                        sfx_scored[v] = so
                    vc_scored.extend(vo)
                    if i % 100 == 0 or i == len(tasks):
                        print(f'  [{i}/{len(tasks)}] {time.time() - t0:.1f}s', flush=True)
        else:
            for task in tasks:
                v, so, vo = _process_video(task)
                if so:
                    sfx_scored[v] = so
                vc_scored.extend(vo)

        if do_sfx:
            fp_keys, dup_keys = find_sfx_drops(sfx_scored)
            print(f'SFX: {len(fp_keys)} false positives, {len(dup_keys)} echo/sidelobe duplicates')
            if fp_keys:
                print('  FP by effect:', collections.Counter(e for _, e, _ in fp_keys).most_common(15))
            if dup_keys:
                print('  Dup by effect:', collections.Counter(e for _, e, _ in dup_keys).most_common(15))
            if args.apply and (fp_keys or dup_keys):
                drop = fp_keys | dup_keys
                for v in list(sfx_data):
                    if v in sfx_scored:
                        sfx_data[v] = [h for h in sfx_data[v] if (v, h['effect'], h['t']) not in drop]
                        if not sfx_data[v]:
                            del sfx_data[v]
                json.dump(sfx_data, open(sfx_path + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
                os.replace(sfx_path + '.tmp', sfx_path)
                print(f'  Applied SFX cleanup -> {sfx_path}')

        if do_barks:
            reps = find_vc_replacements(vc_scored)
            print(f'Voice cues: {len(reps)} high-confidence replacements')
            if reps:
                print('  Old cues:', collections.Counter((x['bank'], x['old_cue']) for x in reps).most_common(15))
            if args.apply and reps:
                for x in reps:
                    e = vc_data[x['key']]
                    e['wav_fix'] = {'was': x['old_cue'], 'old_z': x['old_z'], 'old_pk': x['old_pk'],
                                    'new_z': x['top1_z'], 'new_pk': x['top1_pk']}
                    e['cue'] = x['top1_cue']
                    e['lag'] = x['top1_lag']
                json.dump(vc_data, open(vc_path + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
                os.replace(vc_path + '.tmp', vc_path)
                print(f'  Applied voice cue replacements -> {vc_path}')

    if do_bgm:
        hits = verify_late_bgm(bm_data, vids, apply_fix=args.apply)
        print(f'Late-intro BGM: {len(hits)} waveform-confirmed starts')
        if hits:
            print('  By track:', collections.Counter(x[1] for x in hits).most_common(15))
        if args.apply and hits:
            json.dump(bm_data, open(bm_path + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
            os.replace(bm_path + '.tmp', bm_path)
            print(f'  Applied BGM back-dating -> {bm_path}')


if __name__ == '__main__':
    main()
