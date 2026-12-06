"""Shared by the card and face matchers (2026-11-25, docs/notes/match-algorithms.md): detect_tags.py (which card, by the
wd-eva02 tagger) and detect_states.py (which face / motion). Lines and their recording frames, and the viewer's renders.

  lines(files)        the published lines a matcher reads (archive/rebuild/annotated): recording, time, end, background
  frames(video)       the frame store's frames of a recording, at the matchers' scale (half the panel)
  dump(jobs, ...)     renders from the viewer (run.mjs detect matchdump=<job>; viewer/src/match_dump.js)

Caches (atlases, tags, the tagger's weights) are in CACHE; everything there but models/ can be rebuilt."""
import glob, json, os, re, subprocess, sys, time
import numpy as np, cv2

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
ANN = os.path.join(ROOT, 'archive', 'rebuild', 'annotated')
DETECT = os.path.join(ROOT, 'archive', 'detect')
FRAMES = os.path.join(ROOT, 'archive', 'frames')
REF = os.path.join(ROOT, 'viewer', 'public', 'data', 'reference')
DATA = os.path.join(ROOT, 'viewer', 'public', 'data')
CACHE = os.environ.get('MATCH_CACHE', os.path.join(ROOT, 'archive', 'match_cache'))
PW, PH, CX, CY, CW, CH = 407, 540, 40, 80, 328, 416          # match_dump.js
MOMENTS = (0.3, 0.5, 0.55, 0.8, 1.0, 1.1, 1.4, 1.5, 1.8, 2.0, 2.3, 3.0, 3.8, 4.8, 6.0, 7.5)    # frame_store.py's, s into the line


def jload(p):
    with open(p, encoding='utf-8') as f:
        return json.load(f)


_models = None


def models():
    """Story models (the interface's ui_* ones are not cards), and their motions."""
    global _models
    if _models is None:
        m = jload(os.path.join(ROOT, 'viewer', 'public', 'live2d', 'index.json'))
        _models = {k: v for k, v in m.items() if not k.startswith('ui_')}
    return _models


def family(cid):                # as apply_detections.family
    if re.match(r'(citizen|villager|yubisaki)_', cid):
        return re.sub(r'\d+$', '', cid)
    return re.match(r'[a-z]+', cid).group()


def write_json(path, obj):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


_ends = {}


def line_end(video, t):
    if video not in _ends:
        p = os.path.join(REF, video + '.json')
        _ends[video] = {round(l['t'], 2): l.get('end') for l in jload(p)['lines']} if os.path.exists(p) else {}
    return _ends[video].get(round(t, 2))


def lines(files):
    """Lines that can show a card: not clips, not story stills or anime pictures (nobody is drawn over those)."""
    out = []
    for f in files:
        p = os.path.join(ANN, f)
        if not os.path.exists(p):
            continue
        for x in jload(p):
            s = x.get('_src') or {}
            if not s.get('video') or s.get('t') is None or x.get('video') or x.get('scenario_type') == 4:
                continue
            if not x['bg_picture'] or re.match(r'adv_(pic|still)_', x['bg_picture']):
                continue
            more = [(c['video'], c['t']) for c in s.get('copies') or [] if c.get('video') and c.get('t') is not None]
            out.append(dict(file=f, sid=x['scenario_id'], key=f"{s['video']}|{s['t']}", scene=s.get('scene'), bg=x['bg_picture'],
                            speaker=x['msg_character'], character=x['character'],
                            sights=list(dict.fromkeys([(s['video'], s['t'])] + more))))
    return out


class Frames:
    """Frame store reader: frame(t) -> RGB crop at half the panel ([CH][CW][3]); None when it is not stored."""
    def __init__(self, video):
        p = os.path.join(FRAMES, video + '.json')
        self.ix = jload(p) if os.path.exists(p) else None
        self.f = open(os.path.join(FRAMES, video + '.pack'), 'rb') if self.ix else None

    def frame(self, t):
        hit = self.ix and self.ix['frames'].get(str(int(t * self.ix['fps'] + 1e-6)))
        if not hit:
            return None
        self.f.seek(hit[0])
        im = cv2.imdecode(np.frombuffer(self.f.read(hit[1]), np.uint8), cv2.IMREAD_COLOR)
        if im is None:
            return None
        return cv2.resize(im, (PW, PH), interpolation=cv2.INTER_AREA)[CY:CY + CH, CX:CX + CW, ::-1]


def moments(t, end):
    """Seconds into the line of the stored moments inside it: before the next line's transition."""
    r = [g for g in MOMENTS if end is None or t + g <= end - 0.1]
    return r or [0.3]


_open = {}


def frames(video):
    if video not in _open:
        if len(_open) > 30:
            for v in list(_open)[:10]:
                o = _open.pop(v)
                if o.f:
                    o.f.close()
        _open[video] = Frames(video)
    return _open[video]


_built = [False]


def dump(jobs, tag, workers=3):
    """Render the jobs (match_dump.js); read the files with parts()."""
    name = f'md_{tag}.json'
    path = os.path.join(DATA, name)
    with open(path, 'w') as f:
        json.dump(jobs, f)
    cmd = ['node', os.path.join('viewer', 'tools', 'run.mjs'), 'detect', f'matchdump={name}', '--port',
           os.environ.get('MATCH_PORT', '5191'), '--workers', str(min(workers, len(jobs))), '--timeout', '240']
    if _built[0]:
        cmd.append('--no-build')
    try:
        for attempt in range(2):
            r = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                               encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL)
            if r.returncode == 0:
                break
            time.sleep(10)
        else:
            raise RuntimeError('render dump failed: ' + r.stdout[-1500:])
        _built[0] = True
    finally:
        os.remove(path)


def parts(job, bg):
    """The bytes of one (job, background); the files are deleted."""
    n, per = len(job['poses']), 400 if job.get('half') else 60
    out = []
    for k in range((n + per - 1) // per):
        name = re.sub(r'[^\w.-]', '_', f"md_{job['name']}@{bg}@{k}.bin")
        p = os.path.join(DETECT, name)
        out.append(np.fromfile(p, np.uint8))
        os.remove(p)
    return np.concatenate(out)


def chapter_files(n):
    return sorted(os.path.basename(p) for p in glob.glob(os.path.join(ANN, f'ch{n:03d}_s*.json'))
                  if re.search(r'_s\d+\.json$', p))


def plain_args():
    """The command line's section / chapter arguments: not flags, not a flag's value."""
    a = sys.argv[1:]
    return [x for i, x in enumerate(a) if not x.startswith('--') and (i == 0 or a[i - 1] != '--keys')]


def only_keys():
    """--keys <file.json> (a list of line keys): the matchers score these lines only and write only their entries
    (2026-11-29: the lines read_hidden_lines.py added; match_new_lines.py). None without it."""
    if '--keys' not in sys.argv:
        return None
    return set(jload(sys.argv[sys.argv.index('--keys') + 1]))


def merge_overlay(name, files, entries, doc):
    """Replace these sections' entries of an overlay (keyed by line key); every other section's stay. With --keys:
    only those lines' entries are written, every other entry stays as it was."""
    p = os.path.join(DETECT, name)
    old = jload(p)['lines'] if os.path.exists(p) else {}
    keys = only_keys()
    if keys is not None:
        keep = old
        entries = {k: e for k, e in entries.items() if k in keys}
    else:
        mine = set(files)
        keep = {k: e for k, e in old.items() if e['section'] not in mine}
    write_json(p, {'_doc': doc, 'lines': dict(sorted({**keep, **entries}.items()))})
