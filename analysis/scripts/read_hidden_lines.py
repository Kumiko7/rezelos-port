"""Read the bubbles find_line_gaps.py found that no line holds (2026-11-29) -> archive/detect/hidden_lines.json.

Each hidden bubble is a stable run of the bubble signal between two lines the build has (find_line_gaps.py, verdict
`bubble`). Most are short: dashes, ellipses, 「！？」, a gasp; the reader drops them because they have no letters it
keeps. Per bubble:
  - speaker: the OCR's name-tab row (archive/ocr_raw, box y 90-125, x 140-330) over the run's samples, the most common
    reading; none for a narration box;
  - text: the local vision model (text_qwen.ask, its prompt) on the bubble at the run's last frames, up to TRIES readings;
    a reading counts only when verify_text's comparator verifies it on those frames (a model's reading is a candidate,
    never evidence). Dash counts are what the comparator cannot tell apart (text_precision.json's `dash` class): a
    verified reading's dashes are settled as text_qwen.settle settles them (doubled where that fits);
  - cast: the neighbour's of the same speaker, else the line before's; the card matchers can redo it (rematch).

Output {"meta", "lines": {"video|start": {section, after {scenario_id, video, t}, before {...}, start, end, speaker,
text, cast, status, apply, tries}}}; apply_detections.py inserts the applied ones between their neighbours
(apply_hidden_lines). Entries already read for the same span are kept: a run can be stopped and started again.

usage: read_hidden_lines.py <line_gaps.json> ... [--workers 4] [--tries 3] [--limit N]
       read_hidden_lines.py report
"""
import collections, concurrent.futures, difflib, glob, json, os, re, sys, time, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np, cv2
import verify_text as V
import text_qwen as Q

ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(ROOT, 'archive', 'detect', 'hidden_lines.json')
ANN = os.path.join(ROOT, 'archive', 'rebuild', 'annotated')
NAME_BOX = (140, 330, 90, 125)          # x0, x1, y0, y1 of the name tab's reading in ocr_raw (panel pixels, 814 wide)
JUNK_NAME = re.compile(r'^[\d\W_A-Za-z]*$')


def sec_file(s):
    return 'ch000_s1.json' if s == 1 else f'ch{s // 1000:03d}_s{s}.json'


_RAW = {}


def raw_rows(video):
    if video not in _RAW:
        p = os.path.join(ROOT, 'archive', 'ocr_raw', video + '.jsonl')
        _RAW[video] = [json.loads(l) for l in open(p, encoding='utf-8')] if os.path.exists(p) else []
    return _RAW[video]


def speaker_of(video, t0, t1):
    names = collections.Counter()
    for r in raw_rows(video):
        if t0 <= r['t'] <= t1:
            for l in r['lines']:
                x, y = l['box'][:2]
                if NAME_BOX[0] <= x <= NAME_BOX[1] and NAME_BOX[2] <= y <= NAME_BOX[3]:
                    if re.fullmatch(r'[?？]{2,}', l['text']):       # the unnamed speaker: a bubble, not narration
                        names['???'] += 1          # as build_sections writes it (2026-12-01: 5041's stayed unread)
                    elif not JUNK_NAME.match(l['text']):
                        names[l['text']] += 1
    return names.most_common(1)[0][0] if names else ''


_LINES = {}


def line_of(sec, sid):
    if sec not in _LINES:
        _LINES[sec] = {x['scenario_id']: x for x in json.load(open(os.path.join(ANN, sec_file(sec)), encoding='utf-8'))}
    return _LINES[sec].get(sid)


def sighting(x, video):
    s = x.get('_src') or {}
    cs = s.get('copies') or [{'video': s.get('video'), 't': s.get('t')}]
    ts = [c['t'] for c in cs if c.get('video') == video]
    return ts[0] if ts else s.get('t')


# unheld OCR units (find_line_gaps.py, verdict `unheld`): text the reader saw that no line holds. Most are held after all
# under a reading that differs (another recording's copy), or are no line: a choice's options, a route label, a 「Complete」
# card, a tutorial or menu screen, a thought bracket's label, an anime subtitle (the clip's .videos.json has it). Taken:
# a gap with no choice, movie, battle or screen in it, a text of 4+ characters that is no label, and that shares under
# HELD_SHARE of its 5-grams with every line of chapters 0-8 (chapter 2-4 sample, 2026-11-29: 9 of 14 so taken are lines
# in no file, the others subtitles).
LABEL = re.compile(r'^(Com?p?l?e?te|Compl|本編|第.+[章話]|.ルート|「?.ルート)|ルート[:：]|^[（(].{1,8}[)）]?$|^\(|移行$')
HELD_SHARE = 0.4
SAVE_EVERY = 50
_GRAMS = None


def norm(t):
    return re.sub(r'[\s　]', '', unicodedata.normalize('NFKC', t or ''))


def held_somewhere(text):
    global _GRAMS
    if _GRAMS is None:
        _GRAMS = set()
        for f in glob.glob(os.path.join(ROOT, 'archive', 'scenario', '*.json')):
            try:
                L = json.load(open(f, encoding='utf-8'))
            except ValueError:
                continue
            for x in L if isinstance(L, list) else []:
                t = norm(x.get('msg_text')) if isinstance(x, dict) else ''
                _GRAMS.update(t[i:i + 5] for i in range(len(t) - 4))
    t = norm(text)
    grams = [t[i:i + 5] for i in range(len(t) - 4)]
    return not grams or sum(g in _GRAMS for g in grams) / len(grams) >= HELD_SHARE


def typing(t, g):
    """The unit is a neighbour's line half typed out (1001, 「おお―一」 of B's 「おお――っ、よく…」)."""
    for x in (g['a'], g['b']):
        y = norm(x.get('text'))
        if y and difflib.SequenceMatcher(None, t, y[:len(t)]).ratio() >= 0.6:
            return True
    return False


def unit_taken(g, u):
    t = norm(u['text'])
    return (not typing(t, g) and not ({'battle', 'movie', 'choice', 'screen'} & set(g['why'])) and len(t) >= 4
            and not LABEL.search(t) and not LABEL.search(norm(u.get('name'))) and not held_somewhere(u['text']))


def jobs_from(paths):
    out = []
    for p in paths:
        for g in json.load(open(p, encoding='utf-8'))['candidates']:
            if g['verdict'] == 'bubble':
                for k, (s, e) in enumerate(g['hidden']):
                    out.append(dict(video=g['video'], start=s, end=e, a=g['a'], b=g['b'], n=len(g['hidden']), k=k))
            elif g['verdict'] == 'unheld':
                us = [u for u in g['unheld'] if unit_taken(g, u)]
                for k, u in enumerate(us):
                    out.append(dict(video=g['video'], start=u['start'], end=u['end'], a=g['a'], b=g['b'], n=len(us), k=k,
                                    ocr=u['text'], ocr_name=u.get('name') or ''))
    return out


def snap_speaker(sp, sec):
    """The section's speaker nearest the read name (the OCR reads スバル as スパル), or the read name."""
    if not sp:
        return sp
    _ = line_of(sec, None)
    names = {x['msg_character'] for x in _LINES[sec].values() if x.get('msg_character')}
    if sp in names:
        return sp
    near = difflib.get_close_matches(sp, sorted(names), n=1, cutoff=0.6)
    return near[0] if near else sp


# short texts (2026-11-29): the comparator's line threshold (TAU_LINE 0.6) is for full lines; a 2-4 character bubble has
# too little ink to reach it even when right. Measured on chapter 0-2 bubbles: the right text fits best with no ink left
# unexplained (「――っ！」 0.55 against 「――っ」 0.47; 「――」 0.42 against 「――――」 0.29, so the dash count is told apart).
# A short text is taken when it is the best of the model's readings and these patterns, explains all the ink, fits at
# least SHORT_NCC and beats the runner-up by SHORT_MARGIN.
SHORT_NCC, SHORT_MARGIN, SHORT_LEN = 0.4, 0.05, 6
SHORT_NCC_RUN = 0.28
RUN = re.compile('[―…]+')
KANA = str.maketrans('ッ', 'っ')
# Runs of 1-8 dashes and 1-6 ellipses, a trailing 。 (――――。 is common); no `…` suffix, which made 「―――…」 a near tie
# of 「――――」 and listed 「………」 twice (2026-11-29: the narrower list read 4-ellipsis bubbles as 5).
SHORT = sorted({p + c + x for p in [''] + ['―' * n for n in range(1, 9)] + ['…' * n for n in range(1, 7)]
                for c in ('', 'っ', 'ッ', 'ん') for x in ('', '！', '？', '！？', '！！', '。')} - {''})
# A bubble is pale grey-white: the text area's 90th-percentile saturation is 9-30 on bubbles, 93+ where a sprite fading
# in over the scenery made the stable run (chapter 0-2 sample, 45 runs). The narration box is saturated too (navy, 65-144)
# but dark (mean value 50-75, the scenery 246): no bubble is saturated and bright.
BUBBLE_SAT, BUBBLE_DARK = 60, 150


def is_bubble(fr):
    c = fr.crop
    if c.ndim != 3:
        return True
    hsv = cv2.cvtColor(c, cv2.COLOR_BGR2HSV)
    return float(np.percentile(hsv[..., 1], 90)) < BUBBLE_SAT or float(hsv[..., 2].mean()) < BUBBLE_DARK


def fit_score(fr, text):
    f = V.Fit(fr, text)
    return float(V.ncc(fr.ink, f.R)), float(f.leftover()), float(f.blob())


def short_pick(fr, cands, model=()):
    """The best short text for the frame, or None, with the scores. model: the model's own readings (a tie breaker)."""
    sc = []
    for c in dict.fromkeys(cands):
        n, left, blob = fit_score(fr, c)
        if left <= V.TAU_LEFT and blob <= V.TAU_BLOB:
            sc.append((n, c))
    sc.sort(reverse=True)
    # a bubble of dashes or ellipses only has the least ink of all: 「……」 fits at 0.30-0.36 where it is right (31 of
    # chapters 0-4's unread, the only near candidate 「……。」, which adds ink); such a pick needs SHORT_NCC_RUN
    if not sc or sc[0][0] < (SHORT_NCC_RUN if RUN.fullmatch(sc[0][1]) else SHORT_NCC):
        return None, sc[:3]
    # a runner-up that is the pick with more after it (――――。, ―――――) is no rival: its extra ink is not on the frame, and
    # had it been, the pick would leave ink unexplained (2026-11-29: 328 of 407 unread were this tie, margins 0.03-0.05)
    rivals = [(n, c) for n, c in sc[1:] if not c.startswith(sc[0][1])]
    if rivals and sc[0][0] - rivals[0][0] < SHORT_MARGIN:
        # っ and ッ fit alike at this size: the model's reading decides between them, when it read one of the two
        pair = {sc[0][1], rivals[0][1]}
        if sc[0][1].translate(KANA) == rivals[0][1].translate(KANA):
            got = [c for c in pair if c in model]
            if len(got) == 1:
                return got[0], sc[:3]
        return None, sc[:3]
    return sc[0][1], sc[:3]


def read(job, tries):
    v, s, e = job['video'], job['start'], job['end']
    native = v.startswith('sb_') and os.path.exists(os.path.join(V.REC_SB, v[3:] + '.mp4'))
    sp = snap_speaker(speaker_of(v, s, e) or job.get('ocr_name', ''), job['a']['sec'])
    times = [round(s + (e - s) * f, 3) for f in (0.5, 0.7, 0.85)]      # mid-run: the run's end can be the fade out
    line = dict(video=v, t=s, section=job['a']['sec'], index=0, speaker=sp, alts=[], times=times, clip=False)
    a, b = line_of(job['a']['sec'], job['a']['id']), line_of(job['b']['sec'], job['b']['id'])
    cast = (a if a and a['msg_character'] == sp else b if b and b['msg_character'] == sp else a or b or {}).get('character', '')
    out = dict(section=sec_file(job['a']['sec']), start=s, end=e, speaker=sp, cast=cast, native=native, tries=[],
               after=dict(scenario_id=job['a']['id'], video=v, t=sighting(a, v) if a else None),
               before=dict(scenario_id=job['b']['id'], video=v, t=sighting(b, v) if b else None),
               order=job['k'], of=job['n'], text='', apply=False)
    geom = V.geometry(v, native)
    frs = [V.Frame(im, V.kind_of(line), geom) for im in V.grab(v, times, native) if im is not None]
    if not frs:
        return dict(out, status='no frame')
    best = max(frs, key=lambda f: float(f.ink.sum()))
    if not is_bubble(best):
        return dict(out, status='no bubble')
    crop = best.crop
    hint = ''
    readings = []
    if job.get('ocr'):          # an unheld unit: its own reading first
        raw = job['ocr'].strip()
        r = V.verify_line(dict(line, text=raw), native)
        out['tries'].append(dict(read=raw, source='ocr', verdict=r['verdict']))
        if r['verdict'] in ('verified', 'corrected') and r['final'].strip():
            # the comparator cannot tell 、 from 。 (4052, 2026-11-29): a correction that only swaps them keeps the OCR's
            final = raw if r['final'].replace('。', '、') == raw.replace('。', '、') else r['final']
            text = Q.settle(dict(line, text=final), final, final, native)
            return dict(out, text=text, apply=True, status='verified' if r['verdict'] == 'verified' else 'corrected', unit=True)
        out['unit'] = True
    for k in range(tries):
        raw = Q.tidy(Q.ask([Q.big(crop, 2)], Q.PROMPT + hint, 0 if k == 0 else 0.4))
        rec = dict(read=raw)
        out['tries'].append(rec)
        if not raw:
            rec['why'] = 'no text'
            continue
        readings.append(raw)
        if len(raw.replace(chr(10), '')) <= SHORT_LEN:
            continue                # short: decided below against the patterns
        r = V.verify_line(dict(line, text=raw), native)
        rec['verdict'] = r['verdict']
        if r['verdict'] in ('verified', 'corrected') and r['final'].strip():
            text = Q.settle(dict(line, text=r['final']), r['final'], r['final'], native)
            return dict(out, text=text, apply=True, status='verified' if r['verdict'] == 'verified' else 'corrected')
        rec['why'] = r.get('reasons') or r.get('why')
        hint = (f'\n\nAn earlier transcription was:\n{raw}\nIt does not match the image when printed with the same font. '
                'Transcribe the image again; short lines are often only dashes (―), ellipses (…) and ！？.')
    if job.get('ocr'):
        # an unheld unit has letters: a short fit there is a dash bubble beside it or a choice screen (2058, 2026-11-29)
        return dict(out, status='unread')
    shorts = [r for r in readings if r and len(r.replace(chr(10), '')) <= SHORT_LEN]
    pick, top = short_pick(best, shorts + SHORT, shorts)
    out['short_top'] = [(round(n, 3), c) for n, c in top]
    if pick:
        return dict(out, text=pick, apply=True, status='short fit')
    return dict(out, status='unread')


def main():
    a = sys.argv[1:]
    old = json.load(open(OUT, encoding='utf-8'))['lines'] if os.path.exists(OUT) else {}
    if a and a[0] == 'rescore':          # unread entries again, from their stored readings (no model)
        todo = [k for k, e in old.items() if e['status'] == 'unread']
        def again(k):
            e = old[k]
            v = k.split('|')[0]
            times = [round(e['start'] + (e['end'] - e['start']) * f, 3) for f in (0.5, 0.7, 0.85)]
            line = dict(video=v, t=e['start'], section=0, index=0, speaker=e['speaker'], alts=[], times=times, clip=False)
            frs = [V.Frame(im, V.kind_of(line), V.geometry(v, e['native'])) for im in V.grab(v, times, e['native']) if im is not None]
            if not frs:
                return e
            best = max(frs, key=lambda f: float(f.ink.sum()))
            if not is_bubble(best):
                return dict(e, status='no bubble', apply=False)
            reads = [t['read'] for t in e['tries'] if t.get('read') and len(t['read'].replace(chr(10), '')) <= SHORT_LEN]
            pick, top = short_pick(best, reads + SHORT, reads)
            e = dict(e, short_top=[(round(n, 3), c) for n, c in top])
            return dict(e, text=pick, apply=True, status='short fit') if pick else e
        with concurrent.futures.ThreadPoolExecutor(int(a[a.index('--workers') + 1]) if '--workers' in a else 4) as ex:
            for k, e in zip(todo, ex.map(again, todo)):
                old[k] = e
        tmp = OUT + '.tmp'
        json.dump(dict(meta=dict(about=__doc__.split(chr(10))[0], read=time.strftime('%Y-%m-%d %H:%M')), lines=old),
                  open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        os.replace(tmp, OUT)
        print(collections.Counter(e['status'] for e in old.values()))
        return
    if a and a[0] == 'report':
        print(collections.Counter(e['status'] for e in old.values()))
        print(collections.Counter(e['section'][:5] for e in old.values() if e['apply']))
        return
    workers = int(a[a.index('--workers') + 1]) if '--workers' in a else 4
    tries = int(a[a.index('--tries') + 1]) if '--tries' in a else 3
    limit = int(a[a.index('--limit') + 1]) if '--limit' in a else None
    paths = [x for i, x in enumerate(a) if x.endswith('.json') and (i == 0 or a[i - 1] not in ('--workers', '--tries', '--limit'))]
    jobs = [j for j in jobs_from(paths) if f"{j['video']}|{j['start']}" not in old][:limit]
    Q.ensure_server()
    print(len(jobs), 'bubbles to read,', len(old), 'kept', flush=True)
    t0, done = time.time(), dict(old)

    def save():
        tmp = OUT + '.tmp'
        json.dump(dict(meta=dict(about=__doc__.split(chr(10))[0], read=time.strftime('%Y-%m-%d %H:%M')), lines=done),
                  open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        os.replace(tmp, OUT)
    # saved every SAVE_EVERY bubbles: a long run's progress is in the file, and a stopped run keeps what it read
    with concurrent.futures.ThreadPoolExecutor(workers) as ex:
        for n, (j, r) in enumerate(zip(jobs, ex.map(lambda j: read(j, tries), jobs)), 1):
            done[f"{j['video']}|{j['start']}"] = r
            if n % SAVE_EVERY == 0:
                save()
    save()
    print(collections.Counter(e['status'] for e in done.values()), f'{time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
