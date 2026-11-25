"""A local vision model (qwen3.5:9b, Ollama) reads the lines the text comparator flagged (docs/notes/text-qwen.md).

Text only (2026-11-25): the model is reliable at reading a bubble and at nothing else (docs/notes/local-review.md).
Work list: verify_text.py's `unresolved` lines and the corrections text_fix.py held for review. Per line the model
transcribes the text box; verify_text's comparator judges the reading, never the model. A reading that fails is asked
again with what failed (characters, unexplained ink, its own text drawn under the recording), up to --tries times.

  fixed      a reading other than the current text passes the comparator and its guards: applied (apply: true)
  agree      the model reads the current text, which the comparator does not pass: nothing changes, still flagged
  held       a reading passes the comparator but a guard or its edit class blocks it: still flagged
  failed     no reading passes: still flagged, with the tries

Output archive/detect/text_qwen.json {"lines": {"video|t": {text, final, apply, status, ...}}}; apply_detections.py applies
it after text_fix.json (apply_text: only while the line's text is `text`). `text` is the build's text, so the overlay never
depends on what it changes. A line already decided for the same text is skipped: a run can be stopped and started again.

Choices (verify_choices.py's results): each label and reply goes the same way. What the comparator verified or corrected
by itself is decided without the model (status `comparator`, applied when the guards pass and it differs from the data);
the rest is read by the model. Output archive/detect/choice_text.json, keyed "video|t|option|label or reply".

usage (.venv/Scripts/python.exe -I -X utf8):
  text_qwen.py choices <choice_verify.json> [--sections ...] [--out FILE] [--tries 4] [--workers 6]
  text_qwen.py run <verify.json> [--sections 3012,3021] [--out FILE] [--limit N] [--tries 4] [--workers 6]
  text_qwen.py report [--out FILE] [--sections ...]        counts, and each change
  text_qwen.py sheet <out.png> [--out FILE] [--status fixed] [--n 20] [--sections ...]    recording over old and new text
"""
import base64, collections, json, os, re, subprocess, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np, cv2
import verify_text as V
import verify_choices as VC
import text_fix as TF

ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
DETECT = os.path.join(ROOT, 'archive', 'detect')
BUILD = os.path.join(ROOT, 'archive', 'scenario_build')
OUT = os.path.join(DETECT, 'text_qwen.json')
OUT_CHOICES = os.path.join(DETECT, 'choice_text.json')
OLLAMA = 'http://127.0.0.1:11434'
OLLAMA_EXE = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Programs', 'Ollama', 'ollama.exe')
MODEL = 'qwen3.5:9b'
EARN_LOSE, EARN_MIN = 0.05, 0.2     # an edit's margin over its own reversal: put back below the first, unsettled below the second
MIN_FRAMES, MIN_CONFIRM = 2, 0.3      # the new text beats the old one by this on every late frame (text_fix level B's margin)
HOLD_CLASSES = {'dash', 'tail_del_other'}     # edit classes the comparator cannot tell apart (text_precision.json)


# ---- the model ----

def ensure_server():
    def up():
        try:
            urllib.request.urlopen(OLLAMA + '/api/tags', timeout=3).read()
            return True
        except Exception:
            return False
    if up():
        return
    if not os.path.exists(OLLAMA_EXE):
        sys.exit('Ollama is not installed (docs/notes/local-review.md)')
    env = dict(os.environ)
    env.setdefault('OLLAMA_MODELS', r'E:\ollama_models')
    subprocess.Popen([OLLAMA_EXE, 'serve'], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, creationflags=0x08000008)      # DETACHED_PROCESS | CREATE_NO_WINDOW
    for _ in range(60):
        time.sleep(1)
        if up():
            return
    sys.exit(f'no Ollama server at {OLLAMA}')


def post(body, timeout=300):
    req = urllib.request.Request(OLLAMA + '/api/chat', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
    return json.load(urllib.request.urlopen(req, timeout=timeout))


def unload():
    try:
        post(dict(model=MODEL, messages=[], keep_alive=0), 30)
    except Exception:
        pass


SCHEMA = {'type': 'object', 'properties': {'text': {'type': 'string'}}, 'required': ['text']}
PROMPT = ('The image is the text box of a Japanese visual novel. Transcribe its text exactly, character by character. Put a '
          'line break where the image has one. Keep every mark as printed: 、。！？…―〜「」『』（）. Distinguish small kana '
          '(っゃゅょぁぃぅぇぉ) from large, and dakuten (が/か, ば/ぱ). Do not correct, complete or translate anything. '
          'If there is no text, answer an empty string.')


def ask(images, prompt, temperature):
    ims = [base64.b64encode(cv2.imencode('.png', im)[1].tobytes()).decode() for im in images]
    for attempt in range(3):
        try:
            r = post(dict(model=MODEL, stream=False, think=False, format=SCHEMA, keep_alive='10m',
                          options=dict(num_ctx=4096, temperature=temperature, num_predict=400),
                          messages=[dict(role='user', content=prompt, images=ims)]))
            return json.loads(r['message']['content'])['text']
        except (json.JSONDecodeError, KeyError):
            return ''                        # cut off by num_predict: a loop, not a reading
        except Exception:
            if attempt == 2:
                raise
            time.sleep(5)


def tidy(s):
    """The font's characters for what a model writes half-width or spelled another way."""
    s = s.replace('\r', '').strip('\n ').replace('\\n', '\n')
    s = re.sub(r'\.{3}|・{3}|。{3}', '…', s)
    for a, b in (('!', '！'), ('?', '？'), ('~', '〜'), ('～', '〜'), ('(', '（'), (')', '）'), ('—', '―'), ('─', '―'), ('⋯', '…')):
        s = s.replace(a, b)
    return '\n'.join(l.rstrip(' 　').replace(' ', '　') for l in s.split('\n'))


def with_breaks(text, like):
    """`text` with the line breaks of `like` (by the characters they follow), when its own differ."""
    import difflib
    a, b = like.replace('\n', ''), text.replace('\n', '')
    pos, n = [], 0
    for ch in like:
        if ch == '\n':
            pos.append(n)
        else:
            n += 1
    out = []
    for p in pos:
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
            if i1 <= p <= i2:
                out.append(j1 + min(p - i1, j2 - j1))
                break
    for p in reversed(out):
        b = b[:p] + '\n' + b[p:]
    return b


# ---- the comparator ----

def judge(line, cand, current, native):
    """(passes the comparator, text, verify result, why not): the candidate, or the comparator's own correction of it,
    verified with the current text as its rival."""
    for _ in range(2):
        r = V.verify_line(dict(line, text=cand, alts=[current] if current.strip() and current != cand else []), native)
        if r['verdict'] == 'verified':
            return True, cand, r, None
        if r['verdict'] != 'corrected' or not r['final'].strip():
            break
        cand = r['final']
    return False, cand, r, r.get('reasons') or [r.get('why', r['verdict'])]


def fits_alone(line, text, native):
    """Nothing to beat (a reply the data lacks): the text's own fit in each frame, 0 where it does not explain the ink."""
    geom, conf = V.geometry(line['video'], native), []
    for im in V.grab(line['video'], line.get('times') or [], native):
        if im is not None:
            f = V.Fit(V.Frame(im, V.kind_of(line), geom), text)
            n = V.ncc(f.fr.ink, f.R)
            if n >= 0.8 and f.blob() <= V.TAU_BLOB:          # (a frame mid-animation does not count against it)
                conf.append(round(n, 2))
    return conf


SAME = str.maketrans('ト力口二工夕八ヘベペー', '卜カロニエタハへべぺ一')      # glyphs drawn alike: one of each pair


def settle(line, text, current, native):
    """What no picture decides, put as the data has it (2026-11-25): a glyph's near-identical twin (へ/ヘ) keeps the current
    one; and a lone ― is a ―― the panel's edge or the typing cut (the script writes them in twos): doubled where that fits."""
    import difflib
    a, b, out = current.translate(SAME), text.translate(SAME), list(text)
    for i, j, n in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        out[j:j + n] = current[i:i + n]
    text = ''.join(out)
    two = re.sub('(?<!―)―(?!―)', '――', text)
    return two if two != text and judge(line, two, current, native)[:2] == (True, two) else text


SPACE = re.compile('([！？]+)(?=[^！？\n　」』）、。…―〜ー])')


def spaced(text):
    """The script writes a full-width space after ！ or ？ inside a row; the model never does (2026-11-25)."""
    return SPACE.sub(lambda m: m.group(1) + '　', text)


JUNK_TAIL = set('ぐ、」|$~.。')      # what the OCR makes of the page arrow and the bubble's edge after a line's end


def junk_tail(current, ops):
    """Every deletion at the end is one such mark, or the last row written twice (the OCR's overlap): tail_seen then
    decides alone. Chapter 1: real final 、 」 。 have 0.64-0.98 of their ink, these 0-0.63; cut words (これで) stay held."""
    for o in ops:
        if not (o['end'] and o['x'].strip()):
            continue
        x, rest = o['x'].strip('\n 　'), current[:o['i1']].rstrip('\n 　')
        if len(x) == 1 and x in JUNK_TAIL and not (x == '」' and current.count('「') >= current.count('」')):
            continue
        if len(x) >= 4 and rest.endswith('\n' + x):
            continue
        return False
    return True


def lone_dash(text, current):
    return len(re.findall('(?<!―)―(?!―)', text)) > len(re.findall('(?<!―)―(?!―)', current))


def earn(line, text, current, native):
    """Each edit must earn its place (2026-11-25): with the old characters put back for that edit alone, the new text must
    still fit the late frames better. An edit that loses, or draws the same (a line break where the box wraps anyway), is
    put back; the rest stays. Without it a wrong character rode in with a large right edit (3041 521.0: the rows' indent
    restored, and いかねぇんだ read いかねんた; 3041 5.333: ―― restored, 突如 read 突然). (text, edits not settled)."""
    geom, kind = V.geometry(line['video'], native), V.kind_of(line)
    ts = (line.get('times') or V.late_times(V.unit_at(line['video'], line['t'])))[:4 if line.get('times') else 3]
    frs = [V.Frame(im, kind, geom) for im in V.grab(line['video'], ts, native) if im is not None]
    frs = [f for f in frs if V.ncc(f.ink, V.Fit(f, text).R) >= 0.5]
    if not frs:
        return text, ['no typed frame']
    for _ in range(4):                     # an edit put back moves the ones after it: again until nothing changes
        before, open_ = text, []
        for op in reversed(V.char_ops(current, text)):       # from the end: the positions before it stay
            back = text[:op['j1']] + op['x'] + text[op['j2']:]
            if not back.strip():
                continue
            m = sorted(V.pair_margin(f, text, back) for f in frs)
            med = m[len(m) // 2]
            if med < EARN_LOSE:
                text = back
            elif med < EARN_MIN:
                open_.append(op['cls'])
        # edits close together also as one: in a transposition (ここどこ read ことここ) each alone breaks the alignment
        ops = V.char_ops(current, text)
        k = len(ops) - 1
        while k > 0:
            if ops[k]['j1'] - ops[k - 1]['j2'] <= 4:
                a, b = ops[k - 1], ops[k]
                back = text[:a['j1']] + a['x'] + text[a['j2']:b['j1']] + b['x'] + text[b['j2']:]
                m = sorted(V.pair_margin(f, text, back) for f in frs) if back.strip() else [1]
                if m[len(m) // 2] < EARN_LOSE:
                    text = back
                    break
            k -= 1
        if text == before:
            break
    return text, open_


def guards(line, text, current, native):
    """What verify_line asks of its own edits, asked of a whole new reading: [] when it may replace the current text."""
    bad = []
    ops = V.char_ops(current, text)
    classes = sorted({TF.family(o) for o in ops})
    conf = V.confirm(line, current, text, native) if current.strip() else fits_alone(line, text, native)
    if len(conf) < MIN_FRAMES:
        bad.append('few_frames')
    elif min(conf) < MIN_CONFIRM:
        bad.append('weak_margin')
    for o in ops:
        if o['end'] and o['x'].strip():
            n = len([c for c in o['x'] if c not in ' 　\t\n'])
            if V.tail_seen(line, current, n, native) >= V.TAU_TAIL_SEEN:
                bad.append('tail_seen')
    bf = V.best_frame(dict(line, text=text), native)
    if bf:
        for o in ops:
            if o['y'] and all(ch in V.LOW_INK for ch in o['y']):
                for k in range(len(o['y'])):
                    gi = len(text[:o['j1'] + k].replace('\n', ''))
                    if gi < len(bf[0].gl) and V.presence(bf[0], gi) < V.TAU_PRESENCE:
                        bad.append('low_ink')
    # a swap of near-identical glyphs (一/ー, 口/ロ) passes with either: only text decides it, so not from a picture
    if any(o['tag'] == 'replace' and len(o['x']) == len(o['y']) and all(a in V.LOOKALIKE and b in V.LOOKALIKE for a, b in zip(o['x'], o['y']))
           for o in ops):
        bad.append('lookalike')
    if lone_dash(text, current):
        bad.append('lone_dash')
    bad += [c for c in classes if c in HOLD_CLASSES and not (c == 'tail_del_other' and junk_tail(current, ops))]
    return sorted(set(bad)), classes, conf


def big(im, k=2):
    return cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC)


def explain(line, cand, r, native):
    """What the comparator found wrong with a reading, in words, and the reading drawn under the recording."""
    bf = V.best_frame(dict(line, text=cand), native) if cand.strip() else None
    if bf is None:
        return '', []
    fit, fr = bf[0], bf[0].fr
    chars = [c for c in cand if c != '\n']
    msgs = []
    for gi, fl in sorted((r.get('flags') or {}).items(), key=lambda kv: int(kv[0]))[:5]:
        gi = int(gi)
        if gi >= len(chars):
            continue
        near = ''.join(chars[max(0, gi - 3):gi]) + '[' + chars[gi] + ']' + ''.join(chars[gi + 1:gi + 4])
        alt = next((f[2].split('>')[1] for f in fl if len(f) > 2 and f[2]), None)
        msgs.append(f'{near}: the character in [] does not match the image' + (f' (maybe {alt})' if alt else ''))
    if fit.blob() > V.TAU_BLOB or fit.leftover() > V.TAU_LEFT:
        k = max(3, int(round(2.5 * fr.g.f)) * 2 + 1)
        near = cv2.dilate((fit.R > 0.15).astype(np.uint8), np.ones((k, k), np.uint8)) > 0
        m = ((fr.ink > 0.4) & fr.box & ~near).astype(np.uint8)
        n, _, st, cen = cv2.connectedComponentsWithStats(m, connectivity=8)
        if n > 1:
            x, y = cen[1 + int(st[1:, cv2.CC_STAT_AREA].argmax())]
            row = 'first' if y < fr.ink.shape[0] / 3 else 'last' if y > fr.ink.shape[0] * 2 / 3 else 'middle'
            msgs.append(f'the image has something your text lacks, about {100 * x / fr.ink.shape[1]:.0f}% from the left, in the '
                        f'{row} third of the box (a missing character or mark, or shifted text)')
    draw = np.repeat(((1 - np.clip(fit.R, 0, 1)) * 255).astype(np.uint8)[..., None], 3, axis=2)
    return '; '.join(msgs), [np.vstack([fr.crop, np.full((8, fr.crop.shape[1], 3), 128, np.uint8), draw])]


def crop_of(line, current, native):
    bf = V.best_frame(dict(line, text=current), native)
    if bf is None:
        return None
    fr = bf[0].fr
    if V.ncc(fr.ink, bf[0].R) < 0.3:          # the current text is nothing like the frame: the late frame with most ink
        geom = V.geometry(line['video'], native)
        ts = line.get('times') or V.late_times(V.unit_at(line['video'], line['t']))
        frs = [V.Frame(im, fr.kind, geom) for im in V.grab(line['video'], ts, native) if im is not None]
        fr = max(frs, key=lambda f: float(f.ink.sum())) if frs else fr
    return fr.crop


def read_line(job):
    line, tries = job
    t0 = time.time()
    native, current = line['native'], V.plain(line['text'])
    out = dict(key=line['key'], text=line['text'], final=line['text'], apply=False, section=line['section'], video=line['video'], t=line['t'],
               native=native, was=line['was'], tries=[], **{k: line[k] for k in ('kind', 'times', 'index') if k in line})
    try:
        if line.get('passed') is not None:                  # a choice's text the comparator settled by itself
            new = settle(line, line['passed'], current, native)
            if new == current:
                return dict(out, status='same')
            earned, unsettled = earn(line, new, current, native) if current.strip() else (new, [])
            if earned == current:
                return dict(out, status='same')
            if earned != new:
                new = earned if judge(line, earned, current, native)[0] else new
            bad, classes, conf = guards(line, new, current, native)
            bad += ['edit ' + u for u in unsettled] + (['edit lost'] if earned != new else [])
            return dict(out, final=new if not bad else line['text'], reading=new, apply=not bad, status='held' if bad else 'comparator',
                        why=bad or None, classes=classes, evidence='C', confirm=conf)
        if current != line['text']:
            return dict(out, status='failed', why='markup')
        img = crop_of(line, current, native)
        if img is None:
            return dict(out, status='failed', why='no frame')
        seen, hint, extra, agreed = set(), '', [], False
        for k in range(tries):
            z = 3 if line.get('kind', '').startswith('label') else 2
            raw = tidy(ask([big(img, z)] + [big(e, z) for e in extra], PROMPT + hint, 0 if k == 0 else 0.4))
            if z == 3:                     # a label read before carries the 既読 badge
                raw = raw.replace('既読', '').strip()
            rec = dict(read=raw)
            out['tries'].append(rec)
            if not raw:
                rec['why'] = 'no text'
                if k:
                    break
                continue
            if raw == current:                   # it reads what the data has: another try never found anything else
                agreed = True                    # (2026-11-25: none of the 7 fixes a retry made began like this)
            cands = [c for c in dict.fromkeys([raw, with_breaks(raw, current) if current else raw, spaced(raw), spaced(with_breaks(raw, current) if current else raw)]) if c not in seen]
            if not cands:
                rec['why'] = 'same as an earlier try'
                if sum(t.get('why') == 'same as an earlier try' for t in out['tries']) > 1:
                    break
                continue
            for c in cands:
                seen.add(c)
                ok, text, r, why = judge(line, c, current, native)
                if not ok:
                    continue
                text = settle(line, text, current, native)
                if text == current:
                    return dict(out, status='agree', why='the current text passes', secs=round(time.time() - t0, 1))
                unsettled = []
                if current.strip():
                    earned, unsettled = earn(line, text, current, native)
                    if earned != text:
                        rec['earned'] = earned
                        if earned == current:
                            return dict(out, status='agree', why='no edit fits better than the current text', secs=round(time.time() - t0, 1))
                        ok, text, r, why = judge(line, earned, current, native)
                        if not ok or text == current:
                            continue
                bad, classes, conf = guards(line, text, current, native)
                bad += ['edit ' + u for u in unsettled]
                rec.update(passes=text, why=bad or None)
                return dict(out, final=text if not bad else line['text'], reading=text, apply=not bad, status='held' if bad else 'fixed',
                            why=bad or None, classes=classes, evidence='Q', confirm=conf, secs=round(time.time() - t0, 1))
            rec['why'] = why
            if agreed:
                break
            msg, extra = explain(line, cands[0], r, native)
            hint = (f'\n\nAn earlier transcription was:\n{cands[0]}\nIt does not match the image when it is printed with the same '
                    f'font. {msg}. The second image shows the box (top) and that transcription printed (bottom): look for '
                    'where they differ, then transcribe the first image again.')
        return dict(out, status='agree' if agreed else 'failed', secs=round(time.time() - t0, 1))
    except Exception as e:
        return dict(out, status='error', why=repr(e)[:200])


# ---- commands ----

def arg(a, name, default=None):
    return a[a.index(name) + 1] if name in a else default


def secs_of(a):
    s = arg(a, '--sections')
    return {int(x) for x in s.split(',')} if s else None


def work_list(verify, sections):
    R = json.load(open(verify, encoding='utf8'))
    fx = json.load(open(os.path.join(DETECT, 'text_fix.json'), encoding='utf8'))['lines']
    build = {}
    for fn in os.listdir(BUILD):
        if re.fullmatch(r'ch\d+_s\d+\.json', fn):
            for x in json.load(open(os.path.join(BUILD, fn), encoding='utf8')):
                s = x.get('_src') or {}
                if s.get('video'):
                    build[f"{s['video']}|{s['t']}"] = x
    out = []
    for k, r in R.items():
        if sections and r['section'] not in sections:
            continue
        x, f = build.get(k), fx.get(k)
        held = r['verdict'] == 'corrected' and f and not f['apply'] and not TF.decided(f)
        if not x or x.get('video') or not (r['verdict'] == 'unresolved' or held):
            continue
        if f and f['apply']:
            continue
        out.append(dict(video=r['video'], t=r['t'], section=r['section'], index=r['index'], text=x['msg_text'],
                        speaker=x['msg_character'], clip=False, alts=[], key=k, native=bool(r.get('native')) and
                        r['video'].startswith(('sb_', 'st_')), was='held' if held else 'unresolved'))
    return out


def choice_list(verify, sections):
    out = []
    for k, r in json.load(open(verify, encoding='utf8')).items():
        if (sections and r['section'] not in sections) or not r.get('times') or r['verdict'] == 'error':
            continue
        line = VC.line_of(r, r['text'])
        out.append(dict(line, key=k, was='choice ' + r['what'],
                        passed=V.plain(r['final']) if r['verdict'] in ('verified', 'corrected') else None))
    return out


def cmd_run(a, choices=False):
    out = arg(a, '--out', OUT_CHOICES if choices else OUT)
    lines = (choice_list if choices else work_list)(a[0], secs_of(a))
    done = json.load(open(out, encoding='utf8'))['lines'] if os.path.exists(out) else {}
    todo = [l for l in lines if (d := done.get(l['key'])) is None or d['text'] != l['text'] or d['status'] == 'error']
    if arg(a, '--limit'):
        todo = todo[:int(arg(a, '--limit'))]
    print(f'{len(lines)} flagged lines, {len(todo)} to read', flush=True)
    if not todo:
        return

    def save():
        tmp = out + '.tmp'
        json.dump(dict(meta=dict(model=MODEL, guard=[MIN_FRAMES, MIN_CONFIRM]), lines=done), open(tmp, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
        os.replace(tmp, out)
    ensure_server()
    tries, t0 = int(arg(a, '--tries', 4)), time.time()
    import multiprocessing as mp
    c = collections.Counter()
    try:
        with mp.Pool(int(arg(a, '--workers', 6))) as pool:
            for n, r in enumerate(pool.imap_unordered(read_line, [(l, tries) for l in todo]), 1):
                done[r['key']] = r
                c[r['status']] += 1
                if n % 25 == 0:
                    save()
    finally:
        save()
        unload()
    print(f'{len(todo)} lines {dict(c)} in {(time.time() - t0) / 60:.1f} min', flush=True)
    if c['error'] > max(3, 0.05 * len(todo)):
        sys.exit(f"{c['error']} lines failed with an error")


def cmd_report(a):
    L = json.load(open(arg(a, '--out', OUT), encoding='utf8'))['lines']
    s = secs_of(a)
    L = {k: r for k, r in L.items() if not s or r['section'] in s}
    print(len(L), 'lines', dict(collections.Counter((r['was'], r['status']) for r in L.values())))
    print('held by', dict(collections.Counter(w for r in L.values() if r['status'] == 'held' for w in r['why'])))
    for k, r in sorted(L.items(), key=lambda kv: (kv[1]['section'], kv[0])):
        if r['status'] in ('fixed', 'held', 'comparator'):
            print(r['section'], k, r['status'], repr(r['text']), '->', repr(r['reading']), r['why'] or '', r['confirm'])


def cmd_sheet(a):
    dst, st, n = a[0], arg(a, '--status', 'fixed'), int(arg(a, '--n', 20))
    L, s, tiles = json.load(open(arg(a, '--out', OUT), encoding='utf8'))['lines'], secs_of(a), []
    ann = {f"{l['video']}|{l['t']}": l for l in V.load_lines(s)}
    for k, r in sorted(L.items(), key=lambda kv: (kv[1]['section'], kv[0])):
        if r['status'] != st or (s and r['section'] not in s) or (k not in ann and not r.get('times')) or len(tiles) >= n:
            continue
        line = dict(ann[k], text=r['text']) if not r.get('times') else dict(video=r['video'], t=r['t'], speaker='', kind=r['kind'], times=r['times'])
        img = crop_of(line, r.get('reading') or r['text'], r['native'])
        if img is None:
            continue
        img = cv2.resize(img, (700, int(img.shape[0] * 700 / img.shape[1])))
        new = r.get('reading') or (r['tries'][-1]['read'] if r['tries'] else '')
        tiles.append(np.vstack([img, V.label([(f"{r['section']} {k} {r.get('why') or ''}", (90, 90, 90)), ('old ' + r['text'].replace('\n', '／'), (180, 0, 0)),
                                              ('new ' + new.replace('\n', '／'), (0, 110, 0))], 700, 17)]))
    cols = [np.vstack(tiles[i::2]) for i in range(2) if tiles[i::2]]
    if not cols:
        sys.exit('none')
    h = max(c.shape[0] for c in cols)
    V.Image.fromarray(np.hstack([cv2.copyMakeBorder(c, 0, h - c.shape[0], 0, 10, cv2.BORDER_CONSTANT, value=(255, 255, 255)) for c in cols])[..., ::-1]).save(dst)
    print(dst, len(tiles))


if __name__ == '__main__':
    cmds = dict(run=cmd_run, choices=lambda a: cmd_run(a, True), report=cmd_report, sheet=cmd_sheet)
    if len(sys.argv) < 2 or sys.argv[1] not in cmds:
        sys.exit(__doc__)
    cmds[sys.argv[1]](sys.argv[2:])
