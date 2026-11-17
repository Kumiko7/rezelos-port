"""Convert story media to browser formats under viewer/public.

  bg/<name>.png        adv_bg*.png / adv_still*.png Unity bundles (Texture2D)
  bgm/<name>.ogg       bgm_adv*.acb (+.awb) via vgmstream -> Opus
  voice/<clip>.ogg     decoded voice WAVs (archive/voice/wav/**) -> Opus
  voice/<cue>.ogg      vo_adv cue sheets (archive/voice/vo_adv/<bank>/<cue>.wav) -> Opus
  movie/<clip>.webm    decrypted adv_movie mkv: VP9 copied, audio -> Opus

Existing outputs are skipped, so the script can be re-run.
usage: convert_media.py
"""
import glob, json, os, re, subprocess, sys
import UnityPy

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
ASSETS = os.path.join(ROOT, 'archive', 'files', 'AssetBundle', 'assets')
OUT = os.path.join(ROOT, 'viewer', 'public')
FFMPEG = r'C:\D\Programs\mpv\ffmpeg.exe'
VGM = os.path.join(ROOT, 'tools', 'vgmstream', 'vgmstream-cli.exe')


def todo(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return not os.path.exists(path)


def backgrounds(pattern='adv_bg*.png'):
    n = 0
    for f in sorted(glob.glob(os.path.join(ASSETS, pattern))):
        out = os.path.join(OUT, 'bg', os.path.basename(f))
        if not todo(out):
            continue
        env = UnityPy.load(f)
        tex = [o.read() for o in env.objects if o.type.name == 'Texture2D']
        if tex:
            max(tex, key=lambda t: t.m_Width * t.m_Height).image.save(out)
            n += 1
    print(pattern, n)


def stills():
    backgrounds('adv_still_*.png')


def bgm():
    """The .acb cue sheets hold no audio; the .awb stream archive does, with loop points."""
    n, loops = 0, {}
    lp = os.path.join(OUT, 'bgm', 'loops.json')
    if os.path.exists(lp):
        loops = json.load(open(lp))
    for f in sorted(glob.glob(os.path.join(ASSETS, 'bgm_*.awb'))):     # adv, battle and the rest (scenes play battle music too)
        name = os.path.basename(f)[:-4]
        out = os.path.join(OUT, 'bgm', name + '.ogg')
        if not todo(out):
            continue
        meta = subprocess.run([VGM, '-m', f], capture_output=True, text=True).stdout
        rate = re.search(r'sample rate: (\d+)', meta)
        ls, le = re.search(r'loop start: (\d+)', meta), re.search(r'loop end: (\d+)', meta)
        if rate and ls and le:
            loops[name] = {'start': int(ls.group(1)) / int(rate.group(1)), 'end': int(le.group(1)) / int(rate.group(1))}
        wav = out[:-4] + '.wav'
        subprocess.run([VGM, '-i', '-o', wav, f], capture_output=True)    # -i: play once, loop handled by the viewer
        subprocess.run([FFMPEG, '-v', 'error', '-y', '-i', wav, '-c:a', 'libopus', '-b:a', '128k', out])
        if os.path.exists(wav):
            os.remove(wav)
        n += 1
    json.dump(loops, open(lp, 'w'), indent=1)
    print('bgm', n)


def se():
    """ADV sound effects (se_adv.acb, decoded per cue into archive/sfx by vgmstream)."""
    n = 0
    for f in sorted(glob.glob(os.path.join(ROOT, 'archive', 'sfx', '*.wav'))):
        name = os.path.basename(f)[:-4]
        if ';' in name:                  # streams shared by several cues: named by the first
            name = name.split(';')[0].strip()
        out = os.path.join(OUT, 'se', name + '.ogg')
        if todo(out):
            subprocess.run([FFMPEG, '-v', 'error', '-y', '-i', f, '-c:a', 'libopus', '-b:a', '96k', out])
            n += 1
    print('se', n)


def voices():
    n = 0
    for f in sorted(glob.glob(os.path.join(ROOT, 'archive', 'voice', 'wav', '*', '*.wav'))):
        out = os.path.join(OUT, 'voice', os.path.basename(f)[:-4] + '.ogg')
        if todo(out):
            subprocess.run([FFMPEG, '-v', 'error', '-y', '-i', f, '-c:a', 'libopus', '-b:a', '64k', out])
            n += 1
    print('voices', n)


def cues():
    """vo_adv_<bank> cue sheets (archive/voice/vo_adv/<bank>/<cue>.wav, D7): a line's voice `vo_adv_<bank>,<cue>`
    plays voice/<cue>.ogg (cue names are unique across the 87 banks)"""
    n = 0
    for f in sorted(glob.glob(os.path.join(ROOT, 'archive', 'voice', 'vo_adv', '*', '*.wav'))):
        out = os.path.join(OUT, 'voice', os.path.basename(f)[:-4] + '.ogg')
        if todo(out):
            subprocess.run([FFMPEG, '-v', 'error', '-y', '-i', f, '-c:a', 'libopus', '-b:a', '64k', out])
            n += 1
    print('cues', n)


def movies():
    n = 0
    for f in sorted(glob.glob(os.path.join(ROOT, 'archive', 'movies', '*.mkv'))):
        out = os.path.join(OUT, 'movie', os.path.basename(f)[:-4] + '.webm')
        if todo(out):
            subprocess.run([FFMPEG, '-v', 'error', '-y', '-i', f, '-c:v', 'copy', '-c:a', 'libopus', '-b:a', '128k', out])
            n += 1
    print('movies', n)


if __name__ == '__main__':
    for step in (sys.argv[1:] or ['backgrounds', 'stills', 'bgm', 'se', 'voices', 'cues', 'movies']):
        globals()[step]()
