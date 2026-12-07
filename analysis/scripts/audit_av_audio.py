"""Automated Audio + Voice-Icon + Missing-Wipe Gap Auditor.

Compares published scenario JSONs (viewer/public/data/scenario/) against the real gameplay
recordings (archive/recordings/) and pre-decoded frame packs (archive/frames/*.pack):

1. voice_icon: Detects ic_tell_voice speaker badge in the recording frame (top-right of speech
   bubble) vs assigned advs_ story voice -> flags MISSING_ADVS_VOICE and EXTRA_ADVS_VOICE.
2. voice_audio: Cross-correlates every assigned voice (advs_ and vo_adv_ cues) against the
   recording's audio track in [t-0.8s, t+2.2s] (plus wide search [t-15s, t+15s]) -> flags
   WRONG_VOICE / WRONG_CUE / VOICE_OFFSET (skips recordings with muted voice channel).
3. missing_sfx: Detects sharp high-frequency transient spikes (punches, slashes, footsteps,
   impacts) both on lines and between lines where no se / se,<name> / voice is active.
4. missing_wipe: Checks BG transitions lacking a wipeout command for dark/black transition
   frames between prev_t and t in the recording.

Usage:
  python -I -X utf8 analysis/scripts/audit_av_audio.py --prefix ch006 --out scratch/audit_ch006_audio.json
"""
import argparse, bisect, collections, concurrent.futures, json, math, os, re, subprocess, sys, threading, time
from pathlib import Path
import numpy as np
import cv2
import av

ROOT = Path(__file__).resolve().parents[2]
SCENARIO_DIR = ROOT / 'viewer' / 'public' / 'data' / 'scenario'
FRAMES_DIR = ROOT / 'archive' / 'frames'
REC_DIR = ROOT / 'archive' / 'recordings'
VOICE_DIR = ROOT / 'viewer' / 'public' / 'voice'

SR = 16000
HOP = 160  # 10 ms envelope hop


def decode_ogg(path, sr=SR):
    """Fast in-process decode for small .ogg voice clips via PyAV (zero subprocess spawn)."""
    try:
        with av.open(str(path)) as container:
            streams = [s for s in container.streams if s.type == 'audio']
            if not streams:
                return None
            stream = streams[0]
            resampler = av.audio.resampler.AudioResampler(format='fltp', layout='mono', rate=sr)
            chunks = []
            for frame in container.decode(stream):
                for rf in resampler.resample(frame):
                    chunks.append(rf.to_ndarray()[0])
            for rf in resampler.resample(None):
                chunks.append(rf.to_ndarray()[0])
            return np.concatenate(chunks).astype(np.float32, copy=False) if chunks else None
    except Exception:
        return None


def decode_recording(path, sr=SR):
    """Fast native C ffmpeg decode for full MP4/MKV recordings (zero Python GIL contention)."""
    cmd = ['ffmpeg', '-v', 'error', '-vn', '-i', str(path), '-ac', '1', '-ar', str(sr), '-f', 'f32le', '-']
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    if r.returncode != 0 or not r.stdout:
        return None
    return np.frombuffer(r.stdout, dtype=np.float32)


_CLIP_CACHE = {}
_CLIP_LOCK = threading.Lock()


def get_clip_feat(vname):
    with _CLIP_LOCK:
        if vname in _CLIP_CACHE:
            return _CLIP_CACHE[vname]
    vp = VOICE_DIR / f'{vname}.ogg'
    if not vp.exists():
        val = (None, 0.0, False)
    else:
        cpcm = decode_ogg(vp, SR)
        if cpcm is None or len(cpcm) < 400:
            val = (None, 0.0, True)
        else:
            val = (envelope_log_mel(cpcm, SR, HOP), len(cpcm) / SR, True)
    with _CLIP_LOCK:
        _CLIP_CACHE[vname] = val
    return val


def envelope_log_mel(pcm, sr=SR, hop=HOP):
    """Fast 4-band log-energy feature (100Hz-6kHz) at 100 Hz frame rate for robust voice matching."""
    n = len(pcm)
    win = 400  # 25 ms
    if n < win:
        return None
    n_frames = 1 + (n - win) // hop
    # Strided framing
    stride = pcm.strides[0]
    frames = np.lib.stride_tricks.as_strided(pcm, shape=(n_frames, win), strides=(stride * hop, stride))
    w = np.hanning(win).astype(np.float32)
    spec = np.abs(np.fft.rfft(frames * w, axis=1)) ** 2  # (T, 201), df = 40 Hz
    # 6 voice-focused log-energy bands: 160-400, 400-800, 800-1400, 1400-2400, 2400-3800, 3800-6000 Hz
    edges = [4, 10, 20, 35, 60, 95, 150]
    feats = np.empty((n_frames, len(edges) - 1), dtype=np.float32)
    for i in range(len(edges) - 1):
        feats[:, i] = np.log1p(spec[:, edges[i]:edges[i + 1]].mean(axis=1) * 1e4)
    return feats


def match_clip_feat(rec_feat, clip_feat, center_idx, half_win):
    """Vectorized normalized 2D cross-correlation via sliding FFT (100x faster than Python loop)."""
    L = len(clip_feat)
    T = len(rec_feat)
    if L < 5 or T < L:
        return 0.0, 0
    lo = max(0, center_idx - half_win)
    hi = min(T - L, center_idx + half_win)
    if hi < lo:
        return 0.0, 0
    tpl = clip_feat - clip_feat.mean()
    tnorm = float(np.linalg.norm(tpl))
    if tnorm < 1e-5:
        return 0.0, 0
    tpl = tpl / tnorm
    win_end = hi + L
    seg = rec_feat[lo:win_end]  # (W, C)
    W, C = seg.shape
    M = hi - lo + 1
    # FFT cross-correlation summed over frequency bands C
    nfft = 1 << (W + L - 1).bit_length()
    F_seg = np.fft.rfft(seg, n=nfft, axis=0)
    F_tpl = np.fft.rfft(tpl[::-1], n=nfft, axis=0)
    num = np.fft.irfft((F_seg * F_tpl).sum(axis=1), n=nfft)[L - 1:L - 1 + M]
    # Sliding variance of seg over length L across all C bands (tpl is zero-mean so sum(seg * tpl) == sum((seg - mean) * tpl))
    row_sum = seg.sum(axis=1)
    row_sq = (seg * seg).sum(axis=1)
    cs = np.concatenate([[0.0], np.cumsum(row_sum)])
    cs2 = np.concatenate([[0.0], np.cumsum(row_sq)])
    w_sum = cs[L:L + M] - cs[:M]
    w_sq = cs2[L:L + M] - cs2[:M]
    var = np.maximum(w_sq - (w_sum * w_sum) / (L * C), 1.0)
    corrs = np.clip(num / np.sqrt(var), -1.0, 1.0)
    bi = int(np.argmax(corrs))
    return float(corrs[bi]), lo + bi


def hf_flux(pcm, sr=SR, hop=800):
    """50 ms hop high-frequency (>1200 Hz) positive spectral flux + RMS for transient SFX detection."""
    win = 1024
    if len(pcm) < win:
        return None, None
    n_frames = 1 + (len(pcm) - win) // hop
    stride = pcm.strides[0]
    frames = np.lib.stride_tricks.as_strided(pcm, shape=(n_frames, win), strides=(stride * hop, stride))
    w = np.hanning(win).astype(np.float32)
    spec = np.abs(np.fft.rfft(frames * w, axis=1))  # df = 15.625 Hz
    hf = np.log1p(spec[:, 75:450] * 100.0)           # ~1.2 kHz .. 7.0 kHz
    diff = np.maximum(0.0, hf[1:] - hf[:-1]).mean(axis=1)
    flux = np.concatenate([[0.0], diff]).astype(np.float32)
    rms = np.sqrt((frames ** 2).mean(axis=1) + 1e-12).astype(np.float32)
    return flux, rms


def voice_file_of(voice_str):
    v = (voice_str or '').split('\n')[0].strip()
    if not v:
        return None, None
    if 'advs_' in v:
        return v, 'advs'
    if ',' in v:
        return v.split(',')[1].strip(), 'cue'
    return v, 'other'


def check_black_between(rec_path, t0, t1):
    """Sample up to 6 frames between t0 and t1 to detect a black wipe/fade transition."""
    span = t1 - t0
    if span < 0.2 or span > 15.0:
        return None
    # Sample from max(t0+0.2, t1-2.5) to t1-0.05 (wipes happen right before the new line starts)
    s0 = max(t0 + 0.15, t1 - 2.6)
    s1 = max(s0 + 0.05, t1 - 0.05)
    n = 6
    fps_out = n / max(0.3, s1 - s0)
    cmd = [
        'ffmpeg', '-v', 'error', '-ss', f'{s0:.3f}', '-to', f'{s1:.3f}',
        '-i', str(rec_path),
        '-vf', f'crop=814:1080:552:0,scale=160:212,fps={fps_out:.2f}',
        '-f', 'rawvideo', '-pix_fmt', 'gray', '-'
    ]
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    if r.returncode != 0 or not r.stdout:
        return None
    frame_sz = 160 * 212
    nf = len(r.stdout) // frame_sz
    if nf == 0:
        return None
    arr = np.frombuffer(r.stdout[:nf * frame_sz], dtype=np.uint8).reshape(nf, 212, 160)
    # Inspect middle scene strip (avoid top/bottom UI) y=60..175
    scene = arr[:, 60:175, 10:150]
    means = scene.mean(axis=(1, 2))
    p90s = np.percentile(scene, 90, axis=(1, 2))
    min_mean = float(means.min())
    min_p90 = float(p90s.min())
    # True black wipe: scene mean < 10 and 90th percentile < 20
    if min_mean < 10.0 and min_p90 < 22.0:
        return {'min_mean': round(min_mean, 1), 'min_p90': round(min_p90, 1), 'n_black': int((means < 12.0).sum())}
    return None


def audit_video(args):
    vid, items, clip_cache_paths = args
    res = {
        'video': vid,
        'n_lines': len(items),
        'voice_icon_missing': [],
        'voice_icon_extra': [],
        'voice_audio_bad': [],
        'missing_sfx': [],
        'missing_wipe': [],
        'video_voice_median_corr': None,
    }
    # Sort items by time within this video
    items = sorted(items, key=lambda x: x['t'])

    # --- 1. Voice Icon check from archive/frames/<vid>.pack ---
    meta_p = FRAMES_DIR / f'{vid}.json'
    pack_p = FRAMES_DIR / f'{vid}.pack'
    if meta_p.exists() and pack_p.exists():
        meta = json.load(open(meta_p, encoding='utf-8'))
        fps = meta['fps']
        frames = meta['frames']
        ks = sorted(int(k) for k in frames)
        if ks:
            with open(pack_p, 'rb') as fp:
                for it in items:
                    if not it['spk']:
                        continue
                    # Sample at t + 1.0 s (and if bubble not clearly open, t + 0.5 s)
                    target = int((it['t'] + 1.0) * fps)
                    idx = bisect.bisect_left(ks, target)
                    bk = min((ks[c] for c in (idx - 1, idx) if 0 <= c < len(ks)),
                             key=lambda k: abs(k - target), default=None)
                    if bk is None or abs(bk - target) > int(1.5 * fps):
                        continue
                    off, length = frames[str(bk)]
                    fp.seek(off)
                    img = cv2.imdecode(np.frombuffer(fp.read(length), dtype=np.uint8), cv2.IMREAD_COLOR)
                    if img is None or img.shape[0] < 300 or img.shape[1] < 700:
                        continue
                    # First verify a speech bubble is actually visible at this frame (avoid fade/transition false flags)
                    # Normal white bubble: namebar/body bright (>170); dark monster bubble: purple-slate (45..135)
                    nb_mid = img[104:124, 380:540]
                    bd_mid = img[145:205, 480:620]
                    nb_luma = float(nb_mid.mean())
                    bd_luma = float(bd_mid.mean())
                    # Check if a speech bubble exists (either white bubble or monster bubble)
                    is_white_bubble = nb_luma > 180 and bd_luma > 165
                    is_monster_bubble = (45 <= bd_luma <= 135 and (float(bd_mid[:, :, 0].mean()) - float(bd_mid[:, :, 1].mean())) >= 12)
                    if not (is_white_bubble or is_monster_bubble):
                        continue
                    roi = img[100:124, 595:655]
                    b, g = roi[:, :, 0].astype(float), roi[:, :, 1].astype(float)
                    purple = float(((b - g) > 15).mean())
                    bg_diff = float((b - g).mean())
                    white_icon = float((roi.min(axis=2) > 225).mean())
                    icon_present = (purple >= 0.65 and bg_diff >= 20.0 and white_icon >= 0.04)
                    icon_absent = (purple <= 0.12 and bg_diff <= 12.0)
                    has_advs = 'advs_' in (it['voice'] or '')
                    if icon_present and not has_advs:
                        res['voice_icon_missing'].append({
                            'sec': it['sec'], 'sid': it['sid'], 't': it['t'], 'spk': it['spk'],
                            'voice': it['voice'], 'txt': it['txt'],
                            'purple': round(purple, 2), 'bg_diff': round(bg_diff, 1),
                        })
                    elif icon_absent and has_advs:
                        res['voice_icon_extra'].append({
                            'sec': it['sec'], 'sid': it['sid'], 't': it['t'], 'spk': it['spk'],
                            'voice': it['voice'], 'txt': it['txt'],
                            'purple': round(purple, 2), 'bg_diff': round(bg_diff, 1),
                        })

    # --- 2 & 3. Audio checks (Voice correlation + Unexplained SFX transients) ---
    recs = list(REC_DIR.glob(f'{vid}.*'))
    if not recs:
        return res
    rec_path = recs[0]
    pcm = decode_recording(rec_path, SR)
    if pcm is None or len(pcm) < SR:
        return res
    rec_feat = envelope_log_mel(pcm, SR, HOP)
    flux, rms = hf_flux(pcm, SR, hop=800)

    # Voice correlation check
    local_corrs = []
    voice_evals = []
    for it in items:
        vname, vkind = voice_file_of(it['voice'])
        if not vname:
            continue
        cfeat, cdur, exists = get_clip_feat(vname)
        if not exists:
            res['voice_audio_bad'].append({
                'kind': 'MISSING_FILE', 'sec': it['sec'], 'sid': it['sid'], 't': it['t'],
                'spk': it['spk'], 'voice': it['voice'], 'txt': it['txt'],
            })
            continue
        if cfeat is None or cdur < 0.18:
            continue
        # Local window: [t - 0.8 s, t + 2.2 s] -> center at t + 0.7 s, half_win = 150 frames (1.5 s)
        c_idx = int((it['t'] + 0.7) * 100)
        c_loc, i_loc = match_clip_feat(rec_feat, cfeat, c_idx, 150)
        if vkind == 'advs' and cdur >= 0.45:
            local_corrs.append(c_loc)
        voice_evals.append((it, vkind, cdur, cfeat, c_loc, i_loc / 100.0))

    med_corr = float(np.median(local_corrs)) if len(local_corrs) >= 5 else None
    res['video_voice_median_corr'] = round(med_corr, 3) if med_corr is not None else None

    # Only flag voice audio mismatches if this recording actually has audible voices (med_corr >= 0.50 or no advs baseline)
    voices_audible = (med_corr is None or med_corr >= 0.45)
    if voices_audible:
        for it, vkind, cdur, cfeat, c_loc, t_loc in voice_evals:
            thresh = 0.38 if (vkind == 'advs' and cdur >= 0.6) else 0.32
            if c_loc < thresh:
                # Wide search +-15 s to see if it played on a neighbor!
                c_wide, i_wide = match_clip_feat(rec_feat, cfeat, int(it['t'] * 100), 1500)
                t_wide = i_wide / 100.0
                if c_wide >= max(0.55, c_loc + 0.22) and abs(t_wide - it['t']) > 1.2:
                    kind = 'VOICE_OFFSET'
                else:
                    kind = 'WRONG_CUE' if vkind == 'cue' else 'WRONG_VOICE'
                res['voice_audio_bad'].append({
                    'kind': kind, 'sec': it['sec'], 'sid': it['sid'], 't': it['t'],
                    'spk': it['spk'], 'voice': it['voice'], 'txt': it['txt'],
                    'dur': round(cdur, 2), 'local_corr': round(c_loc, 3),
                    'wide_corr': round(c_wide, 3), 'wide_dt': round(t_wide - it['t'], 2),
                })

    # --- 3. Missing SFX transient check ---
    if flux is not None:
        med_flux = float(np.median(flux)) + 1e-4
        med_rms = float(np.median(rms)) + 1e-4
        # Build mask of times covered by our known voices or SEs
        covered = np.zeros(len(flux), dtype=bool)
        for it in items:
            t = it['t']
            has_se = bool(it['se']) or any('se,' in (c or '') for c in it['cmd'])
            has_v = bool(it['voice'])
            if has_se:
                a = max(0, int((t - 0.8) * 20))
                b = min(len(covered), int((t + 4.5) * 20))
                covered[a:b] = True
            if has_v:
                vname, _ = voice_file_of(it['voice'])
                dur = get_clip_feat(vname)[1] if vname else 2.0
                a = max(0, int((t - 0.4) * 20))
                b = min(len(covered), int((t + dur + 0.5) * 20))
                covered[a:b] = True
            # Also ignore choice/wipe transitions where UI click/whoosh plays
            if it['is_choice'] or any('wipe' in (c or '') for c in it['cmd']):
                a = max(0, int((t - 1.0) * 20))
                b = min(len(covered), int((t + 1.5) * 20))
                covered[a:b] = True

        # Scan each line's span [t - 0.3, min(next_t - 0.1, t + 6.0)]
        for i, it in enumerate(items):
            t0 = it['t']
            next_t = items[i + 1]['t'] if i + 1 < len(items) else t0 + 4.0
            span_end = min(next_t - 0.1, t0 + 7.0)
            if span_end <= t0 + 0.1:
                continue
            f0 = max(0, int((t0 - 0.25) * 20))
            f1 = min(len(flux), int(span_end * 20))
            if f1 <= f0:
                continue
            seg_f = flux[f0:f1]
            seg_r = rms[f0:f1]
            seg_cov = covered[f0:f1]
            # Find highest uncovered transient spike
            uncov = np.where(~seg_cov)[0]
            if len(uncov) == 0:
                continue
            pk = uncov[int(np.argmax(seg_f[uncov]))]
            f_ratio = float(seg_f[pk] / med_flux)
            r_ratio = float(seg_r[pk] / med_rms)
            # Strict threshold: sharp high-freq transient (>9x median flux AND >2.2x median RMS)
            if f_ratio >= 9.0 and r_ratio >= 2.2:
                pk_t = (f0 + pk) / 20.0
                dt = pk_t - t0
                where = 'between_lines' if dt > max(1.5, (next_t - t0) * 0.55) else 'on_line'
                res['missing_sfx'].append({
                    'sec': it['sec'], 'sid': it['sid'], 't': t0, 'pk_t': round(pk_t, 2),
                    'dt': round(dt, 2), 'where': where, 'flux_ratio': round(f_ratio, 1),
                    'rms_ratio': round(r_ratio, 1), 'spk': it['spk'], 'txt': it['txt'],
                })

    # --- 4. Missing wipe/black transition check on BG changes lacking wipeout ---
    for i in range(1, len(items)):
        prev, cur = items[i - 1], items[i]
        bg0, bg1 = prev['bg'], cur['bg']
        if not bg0 or not bg1 or bg0 == bg1:
            continue
        if bg0.startswith('adv_bg001_') or bg1.startswith('adv_bg001_'):
            continue
        if bg0.startswith('adv_still_') or bg1.startswith('adv_still_') or bg0.startswith('adv_pic_') or bg1.startswith('adv_pic_'):
            continue
        if any('wipe' in (c or '') for c in cur['cmd']) or any('wipe' in (c or '') for c in prev['cmd']):
            continue
        if cur['t'] - prev['t'] > 15.0 or cur['t'] - prev['t'] < 0.4:
            continue
        hit = check_black_between(rec_path, prev['t'], cur['t'])
        if hit:
            res['missing_wipe'].append({
                'sec': cur['sec'], 'sid': cur['sid'], 'prev_sid': prev['sid'],
                't': cur['t'], 'prev_t': prev['t'], 'bg_from': bg0, 'bg_to': bg1,
                'txt': cur['txt'], **hit,
            })

    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--prefix', default='ch006', help='Scenario filename prefix (e.g. ch006, ch912, or empty for all)')
    ap.add_argument('--workers', type=int, default=6)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()

    t0 = time.time()
    by_vid = collections.defaultdict(list)
    n_secs = 0
    for p in sorted(SCENARIO_DIR.glob(f'{args.prefix}*.json')):
        if p.name.endswith('.videos.json'):
            continue
        n_secs += 1
        lines = json.load(open(p, encoding='utf-8'))
        for l in lines:
            src = l.get('_src') or {}
            vid, lt = src.get('video'), src.get('t')
            if not vid or lt is None:
                continue
            by_vid[vid].append({
                'sec': p.name, 'sid': l['scenario_id'], 't': float(lt),
                'spk': l.get('msg_character') or '',
                'txt': (l.get('msg_text') or '').replace('\n', '/')[:35],
                'bg': l.get('bg_picture') or '',
                'voice': l.get('voice') or '',
                'se': l.get('se') or '',
                'cmd': l.get('command') or ['', '', ''],
                'is_choice': len(l.get('branch_list') or []) > 1,
            })

    print(f'Auditing {n_secs} sections across {len(by_vid)} videos with {args.workers} workers...', flush=True)
    results = []
    done = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(audit_video, (vid, items, None)) for vid, items in sorted(by_vid.items())]
        for fut in concurrent.futures.as_completed(futs):
            results.append(fut.result())
            done += 1
            if done % 25 == 0 or done == len(futs):
                print(f'  [{done}/{len(futs)}] videos audited in {time.time()-t0:.1f}s', flush=True)

    agg = {
        'prefix': args.prefix,
        'n_sections': n_secs,
        'n_videos': len(by_vid),
        'elapsed_s': round(time.time() - t0, 1),
        'voice_icon_missing': [],
        'voice_icon_extra': [],
        'voice_audio_bad': [],
        'missing_sfx': [],
        'missing_wipe': [],
        'video_medians': {},
    }
    for r in results:
        agg['video_medians'][r['video']] = r['video_voice_median_corr']
        for k in ('voice_icon_missing', 'voice_icon_extra', 'voice_audio_bad', 'missing_sfx', 'missing_wipe'):
            for e in r[k]:
                e['video'] = r['video']
                agg[k].append(e)

    # Sort each bucket by strongest signal first
    agg['voice_audio_bad'].sort(key=lambda e: (e.get('kind') != 'VOICE_OFFSET', e.get('local_corr', 1.0)))
    agg['missing_sfx'].sort(key=lambda e: -e.get('flux_ratio', 0))
    agg['missing_wipe'].sort(key=lambda e: e.get('min_mean', 99))

    out_p = Path(args.out)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    json.dump(agg, open(out_p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'Done in {agg["elapsed_s"]}s -> {out_p}')
    for k in ('voice_icon_missing', 'voice_icon_extra', 'voice_audio_bad', 'missing_sfx', 'missing_wipe'):
        print(f'  {k:22s}: {len(agg[k])}')


if __name__ == '__main__':
    main()
