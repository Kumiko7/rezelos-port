"""The line review run by a small local vision model (Ollama), driven step by step by this script.

    .venv/Scripts/python.exe -I -X utf8 analysis/scripts/local_review.py --chapter 3
    .venv/Scripts/python.exe -I -X utf8 analysis/scripts/local_review.py 3012 3057/2 --out archive/review_local/try2

Everything goes to one folder (default archive/review_local/<date>_<time>/):
  ws/<sid>/        the review workspace as a Claude reviewer leaves archive/review/<sid>/ (state.json, sheets,
                   overrides_proposed.json, escalated.json, *_verdicts.json): review_lines.py run with REVIEW_WS
  logs/<sec>.jsonl every model call: the question, the images (paths), the answer, the time
  q/               the composed images the model was shown
  summary.json, report.md
Nothing is applied: the results are candidates, merged like a Claude reviewer's after a look.

Why a script and not an agent (2026-11-24). qwen3.5:9b given the whole brief, tools and thinking looped: a flag call
thought for 30k tokens and answered nothing. So the model is only ever asked one small question, with no thinking
and a JSON answer (Ollama's structured output), and the script does the reasoning the brief describes:
  flags     the script text in chunks: which lines look wrong (text only, no images);
  text      read the recording's bubble (name tab and text); a different text is proposed as a fix and judged by
            the text check (the game's font rendered against the bubble), never by the model;
  same?     two crops side by side (recording | viewer): the same characters and clothes / face / background?
  pick      the recording's crop and up to 6 numbered candidates (a family's outfits, a model's faces): which one?
Per flagged line: compare the field; if it differs, pick a candidate, render it (review_lines fix + shots), compare
again, accept or escalate. A face whose best candidate still differs is kept as approx (closest). Music flags use
`music`'s AGREES; structure, voice and effect flags are escalated (nothing here can judge them).
The model: Ollama at http://127.0.0.1:11434, default qwen3.5:9b, models in E:\\ollama_models. `ollama serve` first.
"""
import argparse
import base64
import datetime
import glob
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import review_lines as RL      # noqa: E402  (helpers only: family, acts, crops; commands run as subprocesses)

PY = os.path.join(ROOT, '.venv', 'Scripts', 'python.exe')
RLPY = os.path.join(ROOT, 'analysis', 'scripts', 'review_lines.py')
ANN = os.path.join(ROOT, 'archive', 'rebuild', 'annotated')
OLLAMA = os.environ.get('OLLAMA_HOST', 'http://127.0.0.1:11434')
KINDS = ('text', 'speaker', 'cast', 'outfit', 'expression', 'bg', 'other')
FACE = RL.FACE_CROP          # head and shoulders of a centred card
BUBBLE = RL.BUBBLE           # the speech bubble with its name tab
SCREEN = 'local screen: every line is compared with the recording (cast, clothes, background)'
PICK_N = 6                   # candidates per pick question

ARGS = WS = LOGS = QDIR = None
STATS = {'calls': 0, 'prompt_tokens': 0, 'reply_tokens': 0, 'secs': 0.0, 'by_question': {}}


# ---- review_lines.py ----

def R(*a, timeout=1800):
    env = dict(os.environ, REVIEW_WS=WS, PYTHONIOENCODING='utf-8')
    r = subprocess.run([PY, '-I', '-X', 'utf8', RLPY, *map(str, a)], cwd=ROOT, env=env, capture_output=True,
                       text=True, encoding='utf-8', errors='replace', timeout=timeout)
    return (r.stdout + ('\n' + r.stderr if r.stderr.strip() else '')).strip()


def state(sid):
    return json.load(open(os.path.join(WS, str(sid), 'state.json'), encoding='utf-8'))


def line_state(sid, i):
    return state(sid)['lines'].get(str(i))


def shot(sid, name):
    return os.path.join(WS, str(sid), 'shots', name)


# ---- images ----

def crop(path, box, scale=1.0):
    from PIL import Image
    im = Image.open(path).convert('RGB').crop(box)
    if scale != 1.0:
        im = im.resize((int(im.width * scale), int(im.height * scale)), Image.LANCZOS)
    return im


def compose(panels, name, cols=None):
    """panels: [(label, PIL image)] side by side (or in a grid) with a label over each; saved under q/."""
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype('meiryo.ttc', 26)
    cols = cols or len(panels)
    w = max(p.width for _, p in panels)
    h = max(p.height for _, p in panels)
    rows = (len(panels) + cols - 1) // cols
    img = Image.new('RGB', (cols * (w + 10), rows * (h + 40)), (40, 40, 40))
    dr = ImageDraw.Draw(img)
    for k, (lab, p) in enumerate(panels):
        x, y = (k % cols) * (w + 10), (k // cols) * (h + 40)
        dr.text((x + 6, y + 4), lab, fill=(255, 230, 120), font=font)
        img.paste(p, (x, y + 40))
    out = os.path.join(QDIR, name)
    img.save(out, quality=90)
    return out


def b64(path):
    from PIL import Image
    im = Image.open(path).convert('RGB')
    s = 1400 / max(im.size)
    if s < 1:
        im = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, 'JPEG', quality=90)
    return base64.b64encode(b.getvalue()).decode()


# ---- the model: one question, a JSON answer ----

def ask(qname, prompt, schema, images=(), log=None):
    body = {'model': ARGS.model, 'stream': False, 'think': False, 'format': schema, 'keep_alive': '30m',
            'options': {'num_ctx': ARGS.ctx, 'temperature': 0, 'num_predict': 1500},
            'messages': [{'role': 'user', 'content': prompt, **({'images': [b64(p) for p in images]} if images else {})}]}
    t = time.time()
    res = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(OLLAMA + '/api/chat', data=json.dumps(body).encode(),
                                         headers={'Content-Type': 'application/json'})
            res = json.load(urllib.request.urlopen(req, timeout=600))
            ans = json.loads(res['message']['content'])
            break
        except Exception as e:
            ans = None
            if attempt == 2:
                print(f'    {qname}: no answer ({e})')
            time.sleep(2)
    dt = time.time() - t
    STATS['calls'] += 1
    STATS['secs'] += dt
    if res:
        STATS['prompt_tokens'] += res.get('prompt_eval_count') or 0
        STATS['reply_tokens'] += res.get('eval_count') or 0
    q = STATS['by_question'].setdefault(qname, [0, 0.0])
    q[0] += 1
    q[1] += dt
    if log:
        with open(log, 'a', encoding='utf-8') as f:
            f.write(json.dumps({'q': qname, 'prompt': prompt, 'images': [os.path.relpath(p, ARGS.out) for p in images],
                                'answer': ans, 'secs': round(dt, 1)}, ensure_ascii=False) + '\n')
    return ans


S = {'type': 'string'}
B = {'type': 'boolean'}


def obj(**props):
    return {'type': 'object', 'properties': props, 'required': list(props)}


def q_same(a, b, what, ignore, name, log):
    img = compose([('A: recording', a), ('B: viewer', b)], name)
    r = ask('same', f'Image: two screenshots side by side, A (left) and B (right). Question: is {what} the same in A '
            f'and B? {ignore} Answer same=true only if it is clearly the same; describe any difference in a few words.',
            obj(same=B, difference=S), [img], log)
    return (r or {}).get('same'), (r or {}).get('difference', ''), img


def q_pick(target, cands, what, name, log):
    """target: PIL crop; cands: [(label, PIL crop)]. A knockout in rounds of PICK_N; returns a label or None."""
    pool = list(cands)
    rnd = 0
    while len(pool) > 1 or rnd == 0:
        winners = []
        for k in range(0, len(pool), PICK_N):
            grp = pool[k:k + PICK_N]
            img = compose([('target', target)] + [(f'{n + 1}', c) for n, (_, c) in enumerate(grp)], f'{name}_r{rnd}_{k}.jpg',
                          cols=min(4, len(grp) + 1))
            r = ask('pick', f'Image: the first picture (labelled "target") and {len(grp)} numbered candidates. Which '
                    f'numbered candidate shows {what} most like the target? Answer its number; 0 if none is close.',
                    obj(number={'type': 'integer'}, reason=S), [img], log)
            n = (r or {}).get('number') or 0
            if 1 <= n <= len(grp):
                winners.append(grp[n - 1])
        rnd += 1
        if not winners:
            return None
        if len(winners) == len(pool):      # nothing knocked out (one per group): stop
            break
        pool = winners
    return pool[0][0] if pool else None


def q_read(img_path, name, log):
    img = compose([('bubble', crop(img_path, BUBBLE, 1.5))], name)
    return ask('read', 'Image: a speech bubble from a Japanese visual novel. Transcribe it exactly. "name": the '
               'speaker name in the small tab at the top left ("" if there is none). "text": the text of the bubble, '
               'character by character, with \\n where a printed line ends. Keep every punctuation mark as printed '
               '(、。！？…―「」『』). Do not correct or translate anything.', obj(name=S, text=S), [img], log)


# ---- step 1: flags from the text ----

FLAG_RULES = """Below are lines of a Japanese visual-novel script (Re:Zero) that a detector read from gameplay videos.
Find the lines with a likely DATA ERROR. Kinds:
text = an OCR slip in the dialogue (wrong kanji, lost dakuten, stray letters or digits, 一 where ―― is meant, 」 where
  ！ is meant, cut-off or repeated sentence);
speaker = the name does not fit the line, or is garbled;
cast = the character drawn [in brackets] is not the one talking or not in the scene;
outfit = a costume that does not fit (bunny, swimsuit, nightwear), or a change of clothes mid-scene (>OUTFIT);
  a ヘータロー (Hetaro) line drawn with a tibby_* card;
expression = the act in brackets clearly contradicts the line (laughing at bad news);
bg = the background contradicts the scene's place or time, or flips for one line and back;
other = a line marked "!!", the same line twice, a voice owner who is not the speaker.
Most lines are fine: a typical block of 20 lines has 0 to 3 errors. Flag only clear ones."""

FLAG_SCHEMA = {'type': 'object', 'properties': {'flags': {'type': 'array', 'items': obj(
    id={'type': 'integer'}, kind={'type': 'string', 'enum': list(KINDS)}, why=S)}}, 'required': ['flags']}


def script_entries(text):
    head, ents, cur = [], [], None
    for ln in text.splitlines():
        m = re.match(r'#(\d+) ', ln)
        if m:
            cur = [int(m.group(1)), [ln]]
            ents.append(cur)
        elif cur is not None and not ln.startswith('== '):
            cur[1].append(ln)
        elif cur is None:
            head.append(ln)
    return '\n'.join(head), [(i, '\n'.join(b)) for i, b in ents]


def flag_pass(sec, head, ents, log):
    speakers = next((l for l in head.splitlines() if l.startswith('# speakers')), '')
    drawn = next((l for l in head.splitlines() if l.startswith('# models drawn')), '')
    n = 0
    for k in range(0, len(ents), ARGS.chunk):
        part = ents[k:k + ARGS.chunk]
        ids = {i for i, _ in part}
        r = ask('flags', FLAG_RULES + f'\n\n{speakers}\n{drawn}\n\nLines:\n' + '\n'.join(b for _, b in part) +
                '\n\nAnswer {"flags": [{"id": <line number>, "kind": <kind>, "why": "<the error>"}]} ([] if none).',
                FLAG_SCHEMA, (), log)
        seen = set()
        for f in (r or {}).get('flags', [])[:6]:
            if f.get('id') not in ids or (f['id'], f.get('kind')) in seen:
                continue
            seen.add((f['id'], f['kind']))
            R('flag', sec, f['id'], f['kind'], (f.get('why') or 'looks wrong')[:300])
            n += 1
    return n


# ---- steps 2-4: each flagged line, the script deciding ----

def cards(x_char):
    return [c.strip() for c in (x_char or '').split('\n') if c.strip()]


def render_fix(sec, sid, i, fields, why):
    out = R('fix', sec, i, *[f'{k}={v}' for k, v in fields.items()], '--why', why)
    if not re.search(r'fix \d+ for', out):
        return None, out
    R('shots', sec)
    e = line_state(sid, i)
    return e['fixes'][-1], out


def accept(sec, i, note):
    return R('decide', sec, i, 'accept', note)


def review_line(sec, sid, i, x, log):
    e = line_state(sid, i)
    kinds = [f['kind'] for f in e['flags']]
    if any(f['why'] == SCREEN for f in e['flags']):
        kinds.append('bg')
    why_all = ' '.join(f['why'] for f in e['flags'])
    rec = shot(sid, f'rec_{i}_full.png')
    rec_e = shot(sid, f'rec_{i}_early.png')
    now = shot(sid, f'orig_{i}_full.png')
    if not os.path.exists(rec) or not os.path.exists(now):
        R('decide', sec, i, 'escalate', 'local review: no sheet for this line (no recording time, or a video line)')
        return 'escalate'
    escal, oks, accepted = [], [], []

    # text and speaker: read the bubble; the text check judges a text fix
    pend = e['fixes'][-1] if e['fixes'] and e['fixes'][-1]['status'] == 'proposed' else None
    if pend and 'msg_text' in pend['set']:          # the pipeline's own held fix: the text check has judged it
        tc = pend.get('text_check') or {}
        if RL.text_check_ok(tc):
            accept(sec, i, f'the text check passes ({RL.text_check_note(tc)})')
            accepted.append('text (pipeline fix)')
        else:
            kinds.append('text')
    if 'text' in kinds or 'speaker' in kinds:
        r = q_read(rec, f'{sid}_{i}_bubble.jpg', log) or {}
        cur_t, cur_n = x['msg_text'], x['msg_character']
        t, nm = (r.get('text') or '').strip(), (r.get('name') or '').strip()
        norm = lambda s: re.sub(r'\s|<br>|／', '', s or '')
        fields = {}
        if 'text' in kinds and t and norm(t) != norm(cur_t):
            fields['msg_text'] = t.replace('\n', '\\n')
        if 'speaker' in kinds and nm and nm != cur_n:
            fields['msg_character'] = nm
        if not fields:
            oks.append('the bubble reads as the data has it' if t else '')
        else:
            f, out = render_fix(sec, sid, i, fields, 'the recording\'s bubble as read by the local model')
            tc = (f or {}).get('text_check') or {}
            if f and ('msg_text' not in fields or RL.text_check_ok(tc)):
                accept(sec, i, f'bubble read: {json.dumps(fields, ensure_ascii=False)}'
                       + (f'; text check: {RL.text_check_note(tc)}' if 'msg_text' in fields else ''))
                accepted.append('text/speaker')
            else:
                escal.append(f'text/speaker: read {json.dumps(fields, ensure_ascii=False)}; '
                             + (f'text check fails ({RL.text_check_note(tc)})' if tc else out[-200:]))

    cs = cards(x['character'])
    # cast and outfit: same characters and clothes?
    if 'cast' in kinds or 'outfit' in kinds:
        same, diff, _ = q_same(crop(rec, (0, 0, 814, 1080), 0.5), crop(now, (0, 0, 814, 1080), 0.5),
                               'who is drawn (the characters and the clothes they wear)',
                               'Ignore the speech bubble, buttons, facial expression, slight zoom and lighting effects (glows, sparkles).',
                               f'{sid}_{i}_cast.jpg', log)
        if same:
            oks.append('the same characters and clothes as the recording')
        elif len(cs) == 1:
            fam = RL.family(cs[0])
            R('outfits', fam)
            ms = [m for m in sorted(RL.models()) if RL.family(m) == fam]
            cands = [(m, crop(os.path.join(RL.ATLAS, f'{m}__idle.png'), RL.BODY_CROP, 0.4)) for m in ms
                     if os.path.exists(os.path.join(RL.ATLAS, f'{m}__idle.png'))]
            pick = q_pick(crop(rec, RL.BODY_CROP, 0.4), cands, 'the same character in the same clothes',
                          f'{sid}_{i}_outfit', log) if len(cands) > 1 else None
            if pick and pick != cs[0]:
                f, out = render_fix(sec, sid, i, {'character': pick}, f'the recording\'s outfit: {diff}')
                ok, d2, _ = q_same(crop(rec, (0, 0, 814, 1080), 0.5), crop(shot(sid, f'fix{f["n"]}_{i}_full.png'), (0, 0, 814, 1080), 0.5),
                                   'who is drawn (the characters and the clothes they wear)',
                                   'Ignore the speech bubble, buttons, facial expression and slight zoom.',
                                   f'{sid}_{i}_cast_fix.jpg', log) if f else (False, out, None)
                if ok:
                    accept(sec, i, f'character {pick}: the clothes now match ({diff})')
                    accepted.append('outfit')
                    cs = [pick]
                else:
                    escal.append(f'cast/outfit: {diff}; tried {pick}, still differs ({d2})')
            else:
                escal.append(f'cast/outfit: {diff}' + ('' if pick else ' (no outfit of the family picked)'))
        else:
            escal.append(f'cast/outfit ({len(cs)} cards): {diff}')

    # expression: the face
    approx_n = None
    if 'expression' in kinds:
        ign = 'Ignore blinks (eyes closed for a moment), a mouth open from talking, clothes and position.'
        if len(cs) != 1:
            escal.append(f'expression with {len(cs)} cards: not judged locally')
        else:
            cur = shot(sid, f'orig_{i}_full.png')
            last = line_state(sid, i)['fixes']
            if last and last[-1]['status'] == 'accepted':
                cur = shot(sid, f'fix{last[-1]["n"]}_{i}_full.png')
            same, diff, _ = q_same(crop(rec, FACE, 0.6), crop(cur, FACE, 0.6), 'the facial expression (eyes, eyebrows, mouth)',
                                   ign, f'{sid}_{i}_face.jpg', log)
            if same:
                oks.append('the face matches')
            else:
                m = cs[0]
                R('faces', m)
                names = [(f"{m}__idle", '')] + [(n, n) for n in RL.acts(m)]
                cands = []
                for fn, mot in names:
                    p = os.path.join(RL.ATLAS, fn + ('' if fn.endswith('__idle') else '__held') + '.png')
                    if os.path.exists(p):
                        cands.append((mot, crop(p, FACE, 0.5)))
                pick = q_pick(crop(rec, FACE, 0.5), cands, 'the same facial expression (eyes, eyebrows, mouth)',
                              f'{sid}_{i}_faces', log)
                if pick is None:
                    escal.append(f'expression: {diff}; no face picked')
                else:
                    f, out = render_fix(sec, sid, i, {'motion': pick}, f'the recording\'s face: {diff}')
                    if not f:
                        escal.append(f'expression: {pick or "idle"} refused: {out[-200:]}')
                    else:
                        ok, d2, _ = q_same(crop(rec, FACE, 0.6), crop(shot(sid, f'fix{f["n"]}_{i}_full.png'), FACE, 0.6),
                                           'the facial expression (eyes, eyebrows, mouth)', ign, f'{sid}_{i}_face_fix.jpg', log)
                        if ok:
                            accept(sec, i, f'motion {pick or "idle"}: the face now matches')
                            accepted.append('face')
                        else:
                            escal.append(f'expression: {diff}; tried {pick or "idle"} (fix {f["n"]}), still differs: {d2}')

    if 'bg' in kinds:
        same, diff, _ = q_same(crop(rec, (0, 0, 814, 1080), 0.5), crop(now, (0, 0, 814, 1080), 0.5),
                               'the background scene (the place behind the characters, and its time of day)',
                               'Ignore the characters, the speech bubble, the buttons, and lighting effects (glows, '
                               'sparkles, flashes, fades).', f'{sid}_{i}_bg.jpg', log)
        (oks if same else escal).append('the background matches' if same else f'bg: {diff}')

    if 'other' in kinds:
        if re.search(r'music|bgm|BGM', why_all):
            m = R('music', sec, i)
            if 'AGREES' in m:
                oks.append('music: ' + next((l for l in m.splitlines() if '=' in l), 'agrees'))
            else:
                escal.append('music: ' + m.splitlines()[-1][:200])
        else:
            escal.append('other: ' + '; '.join(f['why'] for f in e['flags'] if f['kind'] == 'other')[:300])

    # the decision
    e = line_state(sid, i)
    if e.get('decision') and not escal and approx_n is None:
        return e['decision']['what']
    has_acc = any(f['status'] == 'accepted' for f in e['fixes'])
    if escal:
        pre = '' if has_acc or not any(f.get('shot') for f in e['fixes']) else 'none matched: '
        R('decide', sec, i, 'escalate', pre + 'local review: ' + ' | '.join(escal))
        return 'escalate'
    if approx_n:
        R('decide', sec, i, 'approx', approx_n[1], '--fix', approx_n[0])
        return 'approx'
    note = '; '.join(o for o in oks if o) or 'matches the recording'
    out = R('decide', sec, i, 'ok', 'local review: ' + note + (f' (accepted: {", ".join(accepted)})' if accepted else ''))
    return 'ok' if not accepted else 'accept'


# ---- step 5: effect items, one question each ----

def effect_items(sec, sid, log):
    n = 0
    out = R('effects', sec)
    names = re.search(r'or a library effect: (.*)$', out, re.M)
    lib = [x.strip() for x in names.group(1).split(',')] if names else []
    for m in re.finditer(r'^#(\d+)\s+(\w+)\s+line (\d+)\s+(\S+)\s+(.*?)\n(\S+\.png)', out, re.M):
        num, kind, lid, key, what, strip = m.groups()
        if kind == 'fog':
            opts, how = ['fog', 'black'], ('"fog": the scene stays faintly visible through a black haze, darkest at the '
                                           'sides. "black": a plain black screen (a character on black, or nothing).')
        elif kind == 'fogstate':
            opts, how = ['light', 'dense', 'black'], ('At the last frames: "light": the scene and the characters still '
                                                      'show through the dark; "dense": it closes to black and swallows the '
                                                      'characters; "black": a character lit on a plain black screen.')
        else:
            opts = ['flash02', 'title transition', 'battle', 'none', 'unclear'] + lib
            how = ('"flash02": a white flash of the whole screen; "title transition": a white wash into a title card; '
                   '"battle": a battle screen; "none": nothing happens; "unclear"; or a named effect (fx_...).')
        r = ask(f'effect_{kind}', f'Image: 12 frames of a game video in time order (left to right, then the next row). '
                f'{how} Which is it?', obj(verdict={'type': 'string', 'enum': opts}, note=S), [strip], log)
        if r:
            R('verdict', sec, f'#{num}', r['verdict'], 'local: ' + (r.get('note') or r['verdict']))
            n += 1
    return n


# ---- sections ----

def sections_of(args):
    ids = []
    if args.chapter is not None:
        ids += [re.search(r'_s(\d+)', f).group(1) for f in sorted(glob.glob(os.path.join(ANN, f'ch{args.chapter:03d}_s*.json')))]
    ids += args.sections
    secs = []
    for s in ids:
        if '/' in s:
            secs.append(s)
        else:
            ps = re.findall(r'^\s+(\d+/\d+):', R('parts', s), re.M)
            secs += ps or [s]
    return secs


def review_section(sec):
    sid = sec.split('/')[0]
    log = os.path.join(LOGS, sec.replace('/', '_') + '.jsonl')
    t0 = time.time()
    print(f'== {sec}', flush=True)
    R('prefill', sec)
    R('script', sec)
    head, ents = script_entries(open(os.path.join(WS, sid, 'script.txt'), encoding='utf-8').read())
    nflags = flag_pass(sec, head, ents, log)
    if ARGS.screen:
        flagged = set(state(sid)['lines'])
        for i, _ in ents:
            if str(i) not in flagged:
                R('flag', sec, i, 'cast', SCREEN)
    R('shots', sec)
    name, _, lines = RL.section(sid)
    by = {x['scenario_id']: x for x in lines}
    todo = sorted(int(k) for k, e in state(sid)['lines'].items() if not e.get('decision') and int(k) in dict(ents))
    print(f'  {nflags} flags from the text, {len(todo)} lines to check', flush=True)
    for i in todo:
        try:
            d = review_line(sec, sid, i, by[i], log)
        except Exception as ex:
            d = 'failed'
            R('decide', sec, i, 'escalate', f'none matched: local review failed ({type(ex).__name__}: {ex})')
        print(f'  #{i}: {d}', flush=True)
    nitems = 0 if ARGS.no_effects else effect_items(sec, sid, log)
    st = R('status', sec)
    R('export', sec)
    counts = next((l for l in st.splitlines() if l.startswith('counts:')), '')
    print(f'  {counts} | {nitems} effect verdicts | {time.time() - t0:.0f} s', flush=True)
    s = state(sid)
    return {'section': sec, 'counts': counts, 'flags_from_text': nflags, 'effect_verdicts': nitems,
            'secs': round(time.time() - t0),
            'lines': {k: {'flags': [f'{f["kind"]}: {f["why"]}' for f in e['flags']], 'decision': e.get('decision'),
                          'accepted': [f['set'] for f in e['fixes'] if f['status'] == 'accepted']}
                      for k, e in s['lines'].items()}}


def main():
    global ARGS, WS, LOGS, QDIR
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('sections', nargs='*', help='section ids, or <sid>/<n> parts (long sections are split by themselves)')
    ap.add_argument('--chapter', type=int)
    ap.add_argument('--out', default=os.path.join(ROOT, 'archive', 'review_local', datetime.datetime.now().strftime('%Y%m%d_%H%M')))
    ap.add_argument('--model', default='qwen3.5:9b')
    ap.add_argument('--ctx', type=int, default=8192)
    ap.add_argument('--chunk', type=int, default=20, help='script lines per flagging question')
    ap.add_argument('--no-effects', action='store_true')
    ap.add_argument('--screen', action=argparse.BooleanOptionalAction, default=False,
                    help='also compare every line with the recording (cast, clothes, background). Off: on 3012 the '
                         'model called 100 of 128 lines different (blinks, glows, the points bar) and swapped a '
                         'correct card (docs/notes/local-review.md)')
    ARGS = ap.parse_args()
    if ARGS.chapter is None and not ARGS.sections:
        ap.error('give --chapter N or section ids')
    ARGS.out = os.path.abspath(ARGS.out)
    WS, LOGS, QDIR = (os.path.join(ARGS.out, d) for d in ('ws', 'logs', 'q'))
    for d in (WS, LOGS, QDIR):
        os.makedirs(d, exist_ok=True)
    os.environ['REVIEW_WS'] = WS
    try:
        urllib.request.urlopen(OLLAMA + '/api/tags', timeout=5)
    except Exception:
        sys.exit(f'no Ollama server at {OLLAMA}: start it (ollama serve)')
    results = []
    for sec in sections_of(ARGS):
        results.append(review_section(sec))
        json.dump({'model': ARGS.model, 'stats': STATS, 'sections': results},
                  open(os.path.join(ARGS.out, 'summary.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    with open(os.path.join(ARGS.out, 'report.md'), 'w', encoding='utf-8') as f:
        f.write(f'# Local review ({ARGS.model})\n\n{STATS["calls"]} questions, {STATS["secs"] / 60:.0f} min of model time\n\n')
        for r in results:
            f.write(f"## {r['section']}\n\n{r['counts']}; {r['effect_verdicts']} effect verdicts; {r['secs']} s\n\n")
            for k, e in sorted(r['lines'].items(), key=lambda kv: int(kv[0])):
                d = e['decision'] or {}
                f.write(f"- #{k} {d.get('what', 'open')}: {d.get('note', '')}  (flags: {' / '.join(e['flags'])[:200]})\n")
            f.write('\n')
    print('done:', ARGS.out)


if __name__ == '__main__':
    main()
