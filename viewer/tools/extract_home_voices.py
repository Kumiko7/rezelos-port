"""Home-screen voices for the shell's home character (docs/notes/launcher.md), as the client's home plays them
(Stella.Scenes.Home2.Voice: TriggerType Touch / IdleTime / OnHome; each action a voice cue with its line in the balloon).

The client got each action's cue and text from the Home server response (HttpRequest.Home.CharaAction: motion, voice,
msg), which was never cached. What is local: each card's voice bank vo_sim_<sound_name>.awb (BattleCard.sound_name in the
cached master data) holding the home cues by name. So:

  1. home models (viewer/src/shell/characters.js ids) -> the cards using that model (BattleCard.live2d_filename) -> their
     banks; a model with none borrows the banks of its family's first model that has some
  2. the cues used (CUES: every home_* cue of the bank: touch, idle, the hour's greeting, the dated greetings, present),
     decoded with vgmstream into archive/voice/vo_sim_home/<bank>__<cue>.wav and as Opus into viewer/public/voice/home/
  3. the balloon text: a Whisper transcript of each clip (analysis/scripts/asr_voices.py, GPU; a candidate, not the
     client's msg), archive/voice/vo_sim_home/asr.json, then the hand fixes in viewer/tools/home_voice_fixes.json
     ({clip: text}: misheard words, punctuation), which win
  4. viewer/public/data/home_voices.json: {model: {<kind>: [{v: <file>, t: <text>}]}} (kinds: CUES), text_src asr

Each step skips what exists. usage: extract_home_voices.py [--no-asr] [--limit N]
"""
import argparse, base64, glob, gzip, json, os, re, shutil, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
ASSETS = os.path.join(ROOT, 'archive', 'files', 'AssetBundle', 'assets')
MASTER = os.path.join(ROOT, 'archive', 'server', 'common_GetBaseData', 'type=Card,key=0.json')
WAVS = os.path.join(ROOT, 'archive', 'voice', 'vo_sim_home')
OUT = os.path.join(ROOT, 'viewer', 'public', 'voice', 'home')
DATA = os.path.join(ROOT, 'viewer', 'public', 'data', 'home_voices.json')
CHARS = os.path.join(ROOT, 'viewer', 'src', 'shell', 'characters.js')
VGM = os.path.join(ROOT, 'tools', 'vgmstream', 'vgmstream-cli.exe')
FFMPEG = r'C:\D\Programs\mpv\ffmpeg.exe'
ASR = os.path.join(ROOT, 'analysis', 'scripts', 'asr_voices.py')
FIXES = os.path.join(ROOT, 'viewer', 'tools', 'home_voice_fixes.json')
# Every home cue a card's bank holds (vo_sim_*.acb: 37 cues, 28 of them home_*). The client's server picked among them
# (likeup ones after the bond level rose, growup ones for an awakened card, the dated ones on their day); everything is
# unlocked here, so a touch draws from nrm + likeup + growup, the idle from ignore_nrm + ignore_growup, a greeting from the
# hour's nrm + likeup, and on a dated day its cue greets instead (home_birthday: the player's birthday, a setting).
CUES = {'touch': ['home_nrm01', 'home_nrm02', 'home_nrm03', 'home_likeup01', 'home_likeup02', 'home_likeup03',
                  'home_growup01', 'home_growup02'],
        'idle': ['home_ignore_nrm', 'home_ignore_growup01', 'home_ignore_growup02'],
        'morning': ['home_morning_nrm', 'home_morning_likeup'], 'noon': ['home_noon_nrm', 'home_noon_likeup'],
        'night': ['home_night_nrm', 'home_night_likeup'], 'present': ['home_present'],
        **{d: [f'home_{d}'] for d in ['newyear', 'setsubun', 'valentine', 'whiteday', 'aprilfool', 'tanabata', 'halloween',
                                      'christmas', 'newyeareve', 'birthday']}}
WANT = {c for cs in CUES.values() for c in cs}
family = lambda i: re.match(r'[a-z]+', i).group(0)


def banks_by_model():
    o = json.loads(gzip.decompress(base64.b64decode(json.load(open(MASTER, encoding='utf-8'))['data'])))
    have = {n[7:-4] for n in os.listdir(ASSETS) if n.startswith('vo_sim_') and n.endswith('.awb')}
    by = {}
    for c in sorted(o['BattleCard'], key=lambda c: c['id']):
        m = (c.get('live2d_filename') or '').split('AC_')[-1].lower()
        if c.get('sound_name') in have and c['sound_name'] not in by.setdefault(m, []):
            by[m].append(c['sound_name'])
    models = re.findall(r"id: '([a-z0-9_]+)'", open(CHARS, encoding='utf-8').read())
    out = {}
    for m in models:
        b = by.get(m) or next((by[x] for x in models if family(x) == family(m) and by.get(x)), [])
        if b:
            out[m] = b
    return out


def decode(bank):
    """the wanted cues of one bank -> WAVS/<bank>__<cue>.wav"""
    if all(os.path.exists(os.path.join(WAVS, f'{bank}__{c}.wav')) for c in WANT):
        return
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([VGM, '-S', '0', '-o', os.path.join(tmp, '?n.wav'), os.path.join(ASSETS, f'vo_sim_{bank}.awb')],
                       capture_output=True)
        for c in WANT:
            src = os.path.join(tmp, c + '.wav')
            if os.path.exists(src):
                shutil.move(src, os.path.join(WAVS, f'{bank}__{c}.wav'))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--no-asr', action='store_true')
    ap.add_argument('--limit', type=int, default=0)
    a = ap.parse_args()
    os.makedirs(WAVS, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    models = banks_by_model()
    if a.limit:
        models = dict(list(models.items())[:a.limit])
    banks = sorted({b for bs in models.values() for b in bs})
    print(f'-- {len(models)} home models, {len(banks)} voice banks', flush=True)
    for b in banks:
        decode(b)
    wavs = sorted(f for f in glob.glob(os.path.join(WAVS, '*.wav')) if os.path.basename(f).split('__')[0] in banks)
    for w in wavs:
        ogg = os.path.join(OUT, os.path.basename(w)[:-4] + '.ogg')
        if not os.path.exists(ogg):
            subprocess.run([FFMPEG, '-v', 'error', '-y', '-i', w, '-c:a', 'libopus', '-b:a', '64k', ogg], check=True)
    print(f'-- {len(wavs)} clips decoded', flush=True)
    asr_file = os.path.join(WAVS, 'asr.json')
    if not a.no_asr:
        # only this script's clips (the folder can hold others): asr_voices.py skips what asr.json already has
        subprocess.run([sys.executable, '-I', '-X', 'utf8', ASR, asr_file, WAVS], check=True)
    asr = json.load(open(asr_file, encoding='utf-8')) if os.path.exists(asr_file) else {}
    fixes = json.load(open(FIXES, encoding='utf-8')) if os.path.exists(FIXES) else {}
    text = lambda k: fixes.get(k, asr.get(k, {}).get('text', ''))
    data = {}
    for m, bs in models.items():
        e = {}
        for kind, cues in CUES.items():
            e[kind] = [{'v': f'{b}__{c}', 't': text(f'{b}__{c}')}
                       for b in bs for c in cues if os.path.exists(os.path.join(OUT, f'{b}__{c}.ogg'))]
        if any(e.values()):
            data[m] = e
    json.dump({'text_src': 'asr', 'models': data}, open(DATA, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    n = sum(len(v) for e in data.values() for v in e.values())
    blank = sum(1 for e in data.values() for v in e.values() for x in v if not x['t'])
    print(f'-- home_voices.json: {len(data)} models, {n} clips, {blank} without text', flush=True)


if __name__ == '__main__':
    main()
