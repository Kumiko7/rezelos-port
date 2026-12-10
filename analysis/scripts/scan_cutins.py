"""Item cut-ins in whole recordings, by their picture and their sound (2026-12-01).

detect_cutin.py reads the strips of detect_fx.py's events; on chapter 5's phone captures it found 7 of the 16 lines that
show an item card. This scan looks at every recording of a chapter:
  picture  every 0.5 s the card's lavender frame is tested at its two places for the recording's layout; where both are
           there, the 90 item pictures are matched (a real card scores 0.95 or more, a false one under 0.85);
  sound    the cue cutin_item01 is correlated against the recording's whole sound track (normalised waveform
           correlation, 200-5000 Hz): 0.79-0.99 where it plays, 0.1-0.2 elsewhere. Some cards play none.

Each hit is placed against the published lines of its recording. How to write it (docs/notes/ch6-onwards.md):
  - the line's bubble still up while the card shows: slot 2 of that line, `playfx,adv_cutin_item<NNN>`, behind
    `wait,<ms>` when the card comes later than the typing (0.101 s a character) by more than about 1 s;
  - the bubble gone when the card shows: it opens the next line (slot 0 when the old card is gone too, else slot 1);
  - with the sound: `se,cutin_item01` before the playfx (the cut-in holds the commands after it).
Look at every new one on frames before writing it.

Output archive/detect/cutin_scan_ch<N>.json {cards: [...], sounds: [...]}, and a listing: published lines that already
show the item are marked `published`.

usage: scan_cutins.py <chapter> [chapter...] [--no-sound] [--workers 4]
"""
import collections, concurrent.futures as cf, glob, json, os, re, subprocess, sys
import numpy as np, cv2

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # python -I leaves the script's folder out
import detect_cutin as dc  # noqa: E402
import find_line_gaps as gaps  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
import shutil
FFMPEG = os.environ.get('FFMPEG') or shutil.which('ffmpeg') or 'ffmpeg'
REC = os.path.join(ROOT, 'archive', 'recordings')
ANN = os.path.join(ROOT, 'archive', 'rebuild', 'annotated')
DET = os.path.join(ROOT, 'archive', 'detect')
SE = os.path.join(ROOT, 'viewer', 'public', 'se', 'cutin_item01.ogg')
BORDER = {'st': (178, 632), 'sb': (208, 605), 'k': (235, 578)}      # x of the card's frame in the 814-wide panel, y 540
CARD, SOUND, SR = 0.9, 0.55, 16000


def kind_of(v):
    return 'st' if v.startswith(('st_', 'sega_')) else 'sb' if v.startswith('sb_') else 'k'


def lavender(p):
    h, s, v = cv2.cvtColor(p.reshape(1, -1, 3), cv2.COLOR_BGR2HSV)[0].mean(0)
    return 110 <= h <= 148 and 18 <= s <= 80 and v > 190


def pictures(video, sets):
    """[(first time, last time, item, score)] of one recording."""
    k = kind_of(video)
    p = subprocess.Popen([FFMPEG, '-v', 'error', '-hwaccel', 'auto', '-i', os.path.join(REC, video + '.mp4'), '-vf',
                          'fps=2,crop=814:1080:552:0,scale=407:540', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-'],
                         stdout=subprocess.PIPE)
    xs = [x // 2 for x in BORDER[k]]
    hits, n, last, res = [], 0, None, None
    while True:
        buf = p.stdout.read(407 * 540 * 3)
        if len(buf) < 407 * 540 * 3:
            break
        f = np.frombuffer(buf, np.uint8).reshape(540, 407, 3)
        t, n = n / 2, n + 1
        if not all(lavender(f[262:278, x - 1:x + 2]) for x in xs):
            continue
        thumb = cv2.resize(f[150:390, 90:320], (24, 24), interpolation=cv2.INTER_AREA).astype(np.float32)
        if last is None or np.abs(thumb - last).mean() > 4:      # match once per new card
            small = cv2.resize(f, (204, 270), interpolation=cv2.INTER_AREA)
            res = max((max(float(cv2.matchTemplate(small, t_, cv2.TM_CCOEFF_NORMED).max()) for t_ in ts), name)
                      for name, ts in sets[k].items())
            last = thumb
        if res[0] >= CARD:
            if hits and t - hits[-1][1] <= 1.01 and hits[-1][2] == res[1]:
                hits[-1][1], hits[-1][3] = t, max(hits[-1][3], round(res[0], 3))
            else:
                hits.append([t, t, res[1], round(res[0], 3)])
    p.wait()
    return hits


def audio(path):
    b = subprocess.run([FFMPEG, '-v', 'error', '-i', path, '-vn', '-ac', '1', '-ar', str(SR), '-f', 's16le', '-'],
                       stdout=subprocess.PIPE, check=True).stdout
    return np.frombuffer(b, np.int16).astype(np.float64)


def band(x):
    n = 1 << int(np.ceil(np.log2(len(x) + 1)))
    X = np.fft.rfft(x, n)
    f = np.fft.rfftfreq(n, 1 / SR)
    X[(f < 200) | (f > 5000)] = 0
    return np.fft.irfft(X, n)[:len(x)]


def sounds(video, clip, lead):
    x = band(audio(os.path.join(REC, video + '.mp4')))
    n, m = len(clip), len(x)
    size = 1 << int(np.ceil(np.log2(m + n)))
    num = np.fft.irfft(np.fft.rfft(x, size) * np.conj(np.fft.rfft(clip, size)), size)[:m - n]
    cs = np.concatenate([[0], np.cumsum(x * x)])
    r = num / (np.sqrt(np.maximum(cs[n:m] - cs[:m - n], 1e-9)) * np.linalg.norm(clip))
    out = []
    while True:
        i = int(np.argmax(r))
        if r[i] < SOUND:
            return sorted(out)
        out.append((round(i / SR - lead, 2), round(float(r[i]), 3)))
        r[max(0, i - SR):i + SR] = -9


def lines_by_video(chapters):
    seen, lines = collections.defaultdict(list), {}
    for c in chapters:
        for p in sorted(glob.glob(os.path.join(ANN, f'ch{c:03d}_s*[0-9].json'))):
            sec = int(re.search(r'_s(\d+)\.json$', p)[1])
            for x in json.load(open(p, encoding='utf-8')):
                s = x.get('_src') or {}
                lines[sec, x['scenario_id']] = x
                for v, t in gaps.sightings(x):
                    seen[v].append((t, sec, x['scenario_id']))
    for v in seen:
        seen[v].sort()
    return seen, lines


def place(video, t, seen, lines):
    before = [e for e in seen[video] if e[0] <= t + 0.3]
    after = [e for e in seen[video] if e[0] > t + 0.3]
    if not before:
        return None
    t0, sec, sid = before[-1]
    x = lines[sec, sid]
    return dict(section=sec, scenario_id=sid, after_s=round(t - t0, 2),
                typing_s=round(0.101 * len(x['msg_text'].replace('\n', '')), 2), text=x['msg_text'].replace('\n', '/'),
                command=x.get('command'), se=x.get('se'),
                next=[after[0][2], round(after[0][0] - t, 2)] if after else None)


def main():
    a = sys.argv[1:]
    workers = int(a[a.index('--workers') + 1]) if '--workers' in a else 4
    chapters = [int(x) for i, x in enumerate(a) if x.isdigit() and (i == 0 or a[i - 1] != '--workers')]
    if not glob.glob(os.path.join(dc.TEX, 'ADV_cutin_item*.png')):
        dc.extract()
    sets = {k: dc.load_items(dc.PHONE_SCALES if k == 'st' else dc.SCALES) for k in BORDER}
    seen, lines = lines_by_video(chapters)
    videos = sorted(seen)
    print(len(videos), 'recordings', flush=True)
    cards, heard = [], []
    with cf.ThreadPoolExecutor(workers) as ex:
        for v, hits in zip(videos, ex.map(lambda v: pictures(v, sets), videos)):
            for t0, t1, item, score in hits:
                cards.append(dict(video=v, t=t0, end=t1, item=item, score=score, line=place(v, t0, seen, lines)))
            print(v, 'cards', len(hits), flush=True)
    if '--no-sound' not in a:
        c = band(audio(SE))
        e = np.abs(c) > 0.02 * np.abs(c).max()
        i, j = int(np.argmax(e)), len(e) - int(np.argmax(e[::-1]))
        for v in videos:                    # one at a time: a recording's sound takes about 1 GB here
            for t, r in sounds(v, c[i:j], i / SR):
                heard.append(dict(video=v, t=t, corr=r, line=place(v, t + 0.3, seen, lines)))
            print(v, 'sounds', sum(h['video'] == v for h in heard), flush=True)
    for h in cards:
        h['sound'] = max([s['corr'] for s in heard if s['video'] == h['video'] and -1.0 <= s['t'] - h['t'] <= 0.5], default=None)
    name = '-'.join(map(str, chapters))
    json.dump(dict(cards=cards, sounds=heard), open(os.path.join(DET, f'cutin_scan_ch{name}.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('cards per item', dict(sorted(collections.Counter(h['item'] for h in cards).items())))
    done = set()
    for h in cards:
        ln = h['line']
        if not ln or (ln['section'], ln['scenario_id'], h['item']) in done:
            continue
        done.add((ln['section'], ln['scenario_id'], h['item']))
        mark = 'published' if f'adv_cutin_item{h["item"]}' in ' '.join(ln['command'] or []) else 'NEW?'
        print(f"{mark:9s} {ln['section']}:{ln['scenario_id']} item{h['item']} +{ln['after_s']} s (typing {ln['typing_s']}) "
              f"sound {h['sound']} next {ln['next']} {ln['command']} {ln['text'][:24]}")
    alone = [s for s in heard if not any(h['video'] == s['video'] and -1.0 <= s['t'] - h['t'] <= 0.5 for h in cards)]
    for s in alone:
        print(f"sound without a card: {s['video']} {s['t']} s corr {s['corr']} line {s['line'] and (s['line']['section'], s['line']['scenario_id'])}")
    print(f"{len(cards)} cards, {len(heard)} sounds, {len(alone)} sounds without a card")


if __name__ == '__main__':
    main()
