"""Decode-once audio cache for the D7 mixer (audio_mix.py): log-mel spectrograms.

Every recording that shows a chapter 0-1 line, and every source the data can name
(BGM tracks, ADV sound effects, voice clips, anime clips), is decoded once to mono
22.05 kHz and stored as a log-mel power spectrogram (dB, float16; 64 bands 60 Hz -
8 kHz, hop 256 = 86.1 frames/s). Mixing then happens on these arrays: power adds
between independent sources, so the predicted mix of a timeline is the sum of
gain * 10^(dB/10) of its sources, shifted to their start frames.

archive/audio_cache/rec/<video>.npy        recordings (archive/recordings/<video>.mp4)
archive/audio_cache/{bgm,se,voice,movie}/<name>.npy
archive/audio_cache/bark/<bank>__<cue>.npy   vo_adv_<bank> cue sheets (archive/voice/vo_adv/<bank>/<cue>.wav)

usage: audio_cache.py [--workers N] [--force] [kind...]     kinds: rec bgm se voice movie bark
"""
import glob, json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
ARCHIVE = os.path.join(ROOT, 'archive')
CACHE = os.path.join(ARCHIVE, 'audio_cache')
import shutil
FFMPEG = os.environ.get('FFMPEG') or shutil.which('ffmpeg') or 'ffmpeg'
SR, NFFT, HOP, NMEL, FMIN, FMAX = 22050, 1024, 256, 64, 60.0, 8000.0
FPS = SR / HOP
FLOOR_DB = -120.0


def mel_bank():
    def hz2mel(f): return 2595 * np.log10(1 + f / 700)
    def mel2hz(m): return 700 * (10 ** (m / 2595) - 1)
    edges = mel2hz(np.linspace(hz2mel(FMIN), hz2mel(FMAX), NMEL + 2))
    freqs = np.fft.rfftfreq(NFFT, 1 / SR)
    W = np.zeros((NMEL, len(freqs)), np.float32)
    for i in range(NMEL):
        lo, c, hi = edges[i:i + 3]
        W[i] = np.clip(np.minimum((freqs - lo) / (c - lo), (hi - freqs) / (hi - c)), 0, None)
    return W


MEL = mel_bank()


def decode(path):
    cmd = [FFMPEG, '-v', 'error', '-i', path, '-vn', '-ac', '1', '-ar', str(SR), '-f', 's16le', '-']
    return np.frombuffer(subprocess.run(cmd, capture_output=True).stdout, np.int16).astype(np.float32) / 32768


def logmel(x):
    """(frames, NMEL) dB; frame k covers samples [k*HOP, k*HOP + NFFT)."""
    if len(x) < NFFT:
        x = np.pad(x, (0, NFFT - len(x)))
    win = np.hanning(NFFT).astype(np.float32)
    out = []
    step = 20000                                         # frames per chunk (memory)
    fr_all = np.lib.stride_tricks.sliding_window_view(x, NFFT)[::HOP]
    for a in range(0, len(fr_all), step):
        P = np.abs(np.fft.rfft(fr_all[a:a + step] * win, axis=1)) ** 2
        out.append(10 * np.log10(P @ MEL.T + 1e-12))
    return np.maximum(np.concatenate(out), FLOOR_DB).astype(np.float16)


def recordings():
    vids = set()
    for p in glob.glob(os.path.join(ARCHIVE, 'rebuild', 'annotated', 'ch*_s*[0-9].json')):     # every rebuilt chapter
        for x in json.load(open(p, encoding='utf-8')):
            src = x.get('_src') or {}
            for c in src.get('copies') or ([{'video': src['video']}] if src.get('t') is not None else []):
                vids.add(c['video'])
    return {v: os.path.join(ARCHIVE, 'recordings', v + '.mp4') for v in sorted(vids)}


def sources(kind):
    if kind == 'rec':
        return recordings()
    if kind == 'bgm':
        return {os.path.basename(p)[:-4]: p for p in glob.glob(os.path.join(ROOT, 'viewer', 'public', 'bgm', '*.ogg'))}
    if kind == 'se':
        return {os.path.basename(p)[:-4]: p for p in glob.glob(os.path.join(ARCHIVE, 'sfx', '*.wav'))}
    if kind == 'voice':
        return {os.path.basename(p)[:-4]: p for p in glob.glob(os.path.join(ARCHIVE, 'voice', 'wav', '*', '*.wav'))}
    if kind == 'bark':                 # vo_adv_<bank> cue sheets (advg_/advk_ cues), decoded by vgmstream
        return {os.path.basename(os.path.dirname(p)) + '__' + os.path.basename(p)[:-4]: p
                for p in glob.glob(os.path.join(ARCHIVE, 'voice', 'vo_adv', '*', '*.wav'))}
    if kind == 'movie':
        return {os.path.basename(p)[:-4]: p for p in glob.glob(os.path.join(ARCHIVE, 'movies', '*.mkv'))}
    raise SystemExit('unknown kind ' + kind)


def load(kind, name):
    """cached log-mel (frames, NMEL) as float32 dB, or None."""
    p = os.path.join(CACHE, kind, name + '.npy')
    return np.load(p).astype(np.float32) if os.path.exists(p) else None


def main():
    args = sys.argv[1:]
    workers, force = 4, '--force' in args
    if '--workers' in args:
        workers = int(args[args.index('--workers') + 1])
    kinds = [a for a in args if a in ('rec', 'bgm', 'se', 'voice', 'movie', 'bark')] or ['bgm', 'se', 'voice', 'movie', 'rec']
    todo = []
    for k in kinds:
        os.makedirs(os.path.join(CACHE, k), exist_ok=True)
        for name, path in sources(k).items():
            out = os.path.join(CACHE, k, name + '.npy')
            if force or not os.path.exists(out):
                todo.append((k, name, path, out))

    def one(job):
        k, name, path, out = job
        x = decode(path)
        np.save(out + '.tmp.npy', logmel(x))
        os.replace(out + '.tmp.npy', out)
        return k, name, len(x) / SR

    done = {k: 0 for k in kinds}
    secs = 0.0
    with ThreadPoolExecutor(workers) as ex:
        for k, name, dur in ex.map(one, todo):
            done[k] += 1
            secs += dur
    print('cached', done, f'{secs / 3600:.1f} h of audio', flush=True)


if __name__ == '__main__':
    main()
