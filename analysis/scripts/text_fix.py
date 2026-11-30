"""Turn verify_text.py results into the text-correction overlay archive/detect/text_fix.json.

usage (run with .venv/Scripts/python.exe -I -X utf8):
  text_fix.py classes <results.json>                       histogram of edit classes of the corrected lines
  text_fix.py build   <results.json> <precision.json> <out.json> [--workers N] [--hold 'video|t=reason' ...]
  text_fix.py sheets  <text_fix.json> <outdir> [--per N]     review sheets of the corrected lines that are not applied
  text_fix.py merge   <chapter fix.json> <text_fix.json>      a chapter's lines into the applied overlay (the chapter
                                                            pipeline's text stage): its sections' entries are replaced,
                                                            every other section's stay; an entry already decided by a
                                                            review (a review note "visual: ..." / "held: ..." /
                                                            "review_lines: ...") is kept as it is

Edit classes. Every corrected line is split into character edits (verify_text.char_ops) and each edit gets a class:
the exact class for the ones that are frequent enough to have been measured on their own (CLASSES, e.g. 'ins:、',
'。>、', '」>！', 'del:…@end'), a family for the rest ('small_kana', 'dash', 'dakuten', 'width', 'mark_swap', ...).
A line whose final string came from another reading of the same line (an edit of kind 'src') has the one class 'src'.
`precision.json` holds the measured precision per class on a fresh sample (docs/notes/d2-text-fixes.md):
{class: {"n": sample size, "right": count, "all_checked": bool}}. A line is applied (apply: true) when every one of its
classes has precision >= 0.95 on n >= 20 samples (or every member of the class checked) and its evidence level is A or B; the rest goes to
review (`review`: the classes that block it), grouped by class in archive/detect/text_review/.

Evidence level of a corrected line:
  A  a second, independent sighting of the line (a recording other than the one the text came from) prefers the
     corrected string on at least two typed frames and none disagrees
  B  the corrected string beats the old one on three typed late frames of its own unit, each with margin >= 0.3
  C  anything weaker (fewer frames or a margin under 0.3)
"""
import json, os, re, sys, collections

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np, cv2
import verify_text as V

ROOT = os.path.join(HERE, '..', '..')
MIN_PRECISION, MIN_N = 0.95, 20

# exact classes that have their own measured precision (frequent in the first full run)
CLASSES = ['ins:、', '。>、', '」>！', 'del:…@end', '。>！', '~>〜', '、>！', 'ins:。', 'え>ぇ', 'ins:！', 'del:、', 'あ>ぁ', 'つ>っ',
           'del:。@end', 'del:…']

_SMALL = {}
for _p in V._SMALL:
    _SMALL[_p[0]] = _p[1]                    # ぁ -> あ
_VOICE = {}
for _g in V._VOICE_SETS:
    for _a in _g:
        for _b in _g:
            if _a != _b:
                _VOICE[(_a, _b)] = True
DASH = '一ー―－'
MARKS = '、。！？」』「『…・~〜～'


def family(op):
    """Class of one character edit: its exact class if measured on its own, else its family."""
    c = op['cls']
    if c in CLASSES:
        return c
    x, y = op['x'], op['y']
    if op['tag'] == 'delete':
        return 'tail_del_other' if op['end'] else 'del_other'
    if op['tag'] == 'insert':
        return 'ins_other'
    if op['tag'] == 'replace' and len(x) == len(y):
        pairs = list(zip(x, y))
        if all(_SMALL.get(a) == b or _SMALL.get(b) == a for a, b in pairs):
            return 'small_kana'
        if all(a in DASH and b in DASH for a, b in pairs):
            return 'dash'
        if all((a, b) in _VOICE for a, b in pairs):
            return 'dakuten'
        if all(a in '0123456789!?' and b in '０１２３４５６７８９！？' or b in '0123456789!?' and a in '０１２３４５６７８９！？' for a, b in pairs):
            return 'width'
        if all(a in MARKS and b in MARKS for a, b in pairs):
            return 'mark_swap'
        return 'sub_other'
    return 'rep_other'


def line_classes(r):
    """Classes of a corrected line (see the header) and its character edits."""
    text = V.plain(r['text'])
    if any(e['kind'] == 'src' for e in r['edits']):
        ops = V.char_ops(text, r['final'])
        # a dash difference inside a whole-string reading cannot be told apart in the frame: not applied
        return sorted({'src'} | ({'dash'} if any(family(o) == 'dash' for o in ops) else set())), ops
    ops = V.char_ops(text, r['final'])
    return sorted({family(o) for o in ops}), ops


def cmd_classes(argv):
    R = json.load(open(argv[0], encoding='utf8'))
    c, lines = collections.Counter(), collections.Counter()
    for r in R.values():
        if r['verdict'] != 'corrected':
            continue
        cl, ops = line_classes(r)
        for k in cl:
            lines[k] += 1
        if 'src' not in cl:
            for o in ops:
                c[o['cls']] += 1
    print('lines per class:', dict(lines.most_common()))
    print('exact op classes:')
    for k, n in c.most_common(60):
        print(f'  {n:5d} {k}')


# ---- evidence ------------------------------------------------------------------------------------
def _independent_copies(src, video, t):
    return [c for c in (src.get('copies') or []) if not (c['video'] == video and abs(c['t'] - t) < 2.0)]


def _evidence_work(a):
    key, r, speaker, copies = a
    out = dict(confirm=r.get('confirm') or [], copies=[])
    text, final = V.plain(r['text']), r['final']
    for c in copies:
        u = V.unit_at(c['video'], c['t'])
        if not u:
            continue
        nat = c['video'].startswith(('sb_', 'st_'))
        ts = V.late_times(u)
        g = V.geometry(c['video'], nat)
        ms = []
        for t, im in zip(ts, V.grab(c['video'], ts, nat)):
            if im is None:
                continue
            fr = V.Frame(im, 'chara' if speaker else 'system', g)
            a_, b_ = V.Fit(fr, final), V.Fit(fr, text)
            if max(V.ncc(fr.ink, a_.R), V.ncc(fr.ink, b_.R)) < 0.5:
                continue
            ms.append(round(V.pair_margin(fr, final, text), 2))
        out['copies'].append(dict(video=c['video'], t=c['t'], margins=ms))
    return key, out


def level(ev):
    cp = [m for c in ev['copies'] for m in c['margins']]
    if len(cp) >= 2 and min(cp) >= 0.1 and sum(1 for m in cp if m >= 0.3) >= 2:
        return 'A'
    cf = ev['confirm']
    if len(cf) >= 3 and min(cf) >= 0.3:
        return 'B'
    return 'C'


def cmd_build(argv):
    res, prec_p, out = argv[0], argv[1], argv[2]
    workers = int(argv[argv.index('--workers') + 1]) if '--workers' in argv else 1
    R = json.load(open(res, encoding='utf8'))
    prec = json.load(open(prec_p, encoding='utf8'))
    lines = {f"{l['video']}|{l['t']}": l for l in V.load_lines()}
    ann = {}
    for fn in os.listdir(V.ANNOTATED):
        if re.fullmatch(r'ch\d+_s\d+\.json', fn):
            for l in json.load(open(os.path.join(V.ANNOTATED, fn), encoding='utf8')):
                s = l.get('_src') or {}
                if s.get('video'):
                    ann[f"{s['video']}|{s['t']}"] = s
    # lines held back by hand: --hold 'video|t=reason' (e.g. a fix that makes check_structure's hard check c3a fail)
    hold = dict(a.split('=', 1) for i, a in enumerate(argv) if i and argv[i - 1] == '--hold')
    corrected = {k: r for k, r in R.items() if r['verdict'] == 'corrected'}
    jobs = [(k, r, lines[k]['speaker'], _independent_copies(ann[k], r['video'], r['t'])) for k, r in corrected.items()]
    if workers > 1:
        import multiprocessing as mp
        with mp.Pool(workers) as pool:
            evs = dict(pool.map(_evidence_work, jobs, chunksize=4))
    else:
        evs = dict(_evidence_work(j) for j in jobs)

    def ok_class(c):
        p = prec.get(c)
        return bool(p) and p['n'] > 0 and p['right'] / p['n'] >= MIN_PRECISION and (p['n'] >= MIN_N or bool(p.get('all_checked')))
    fixes = {}
    for k, r in corrected.items():
        cl, ops = line_classes(r)
        blocked = [c for c in cl if not ok_class(c)]
        plain_text = V.plain(r['text'])
        if plain_text != r['text']:
            blocked.append('markup')            # the verifier saw the text without its tags: do not rewrite it
        if k in hold:
            blocked.append(hold[k])
        if level(evs[k]) == 'C':
            blocked.append('weak_evidence')     # fewer than three typed frames at margin 0.3: a person looks first
        fixes[k] = dict(text=r['text'], final=r['final'], classes=cl, edits=[o['cls'] for o in ops], evidence=level(evs[k]),
                        evidence_detail=evs[k], apply=not blocked, review=blocked or None, section=r['section'], index=r['index'],
                        video=r['video'], t=r['t'], native=r['native'])
    meta = dict(source=os.path.basename(res), class_precision=prec, min_precision=MIN_PRECISION, min_n=MIN_N,
                counts=dict(corrected=len(fixes), apply=sum(1 for f in fixes.values() if f['apply']),
                            review=sum(1 for f in fixes.values() if not f['apply']),
                            evidence=dict(collections.Counter(f['evidence'] for f in fixes.values()))))
    json.dump(dict(meta=meta, lines=fixes), open(out, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
    print(meta['counts'])


# ---- review sheets -------------------------------------------------------------------------------
W = 760


def _tile(fx, nframes=2, half=7):
    video, t = fx['video'], fx['t']
    A, B = fx['final'], V.plain(fx['text'])
    ops = V.char_ops(B, A)
    o = ops[0]
    nat = fx['native'] and video.startswith(('sb_', 'st_'))
    g = V.geometry(video, nat)
    line = [l for l in V.load_lines({fx['section']}) if l['video'] == video and l['t'] == t][0]
    kind = 'chara' if line['speaker'] else 'system'
    S_ = B if len(B) > len(A) else A
    j = o['i1'] if S_ is B else o['j1']
    gl, _, _ = V.layout(S_, kind)
    q = gl[min(len(S_[:j].replace('\n', '')), len(gl) - 1)]
    size = 30 * g.f
    x0, x1 = int(g.ox + q.x * g.fx - half * size), int(g.ox + q.x * g.fx + half * size)
    cy = g.oy + q.y * g.fy
    y0, y1 = int(cy - 0.6 * size), int(cy + 1.7 * size)
    u = V.unit_at(video, t)
    ts = V.late_times(u, nframes)
    rows = []
    for tt, im in zip(ts, V.grab(video, ts, nat)):
        if im is None:
            continue
        c = im[max(y0, 0):y1, max(x0, 0):x1]
        sc = W / max(x1 - x0, 1)
        rows.append(cv2.resize(c, (W, max(int(c.shape[0] * sc), 1)), interpolation=cv2.INTER_CUBIC))
    ctx = lambda s: (s[max(j - 6, 0):j] + '[' + s[j:j + 3] + ']' + s[j + 3:j + 9]).replace('\n', '/')
    hd = V.label([(f"{video}|{t} {','.join(fx['classes'])} ev {fx['evidence']}", (0, 0, 0)), ('final: ' + ctx(A), (0, 110, 0)),
                  ('old  : ' + ctx(B), (120, 0, 0))], W, 17)
    return np.vstack([hd] + rows + [np.full((4, W, 3), 255, np.uint8)])


def cmd_sheets(argv):
    fx_all = json.load(open(argv[0], encoding='utf8'))['lines']
    outdir = argv[1]
    per = int(argv[argv.index('--per') + 1]) if '--per' in argv else 10
    os.makedirs(outdir, exist_ok=True)
    by = collections.defaultdict(list)
    for k, f in fx_all.items():
        if not f['apply']:
            by[(f['review'] or ['?'])[0]].append(f)
    index = {}
    for cls, lst in sorted(by.items(), key=lambda kv: -len(kv[1])):
        name = re.sub(r'[^0-9A-Za-z_]+', '_', cls.encode('unicode_escape').decode()).strip('_')[:40]
        files = []
        for i in range(0, len(lst), per):
            tiles = []
            for f in lst[i:i + per]:
                try:
                    tiles.append(_tile(f))
                except Exception as e:                       # one bad tile must not stop the sheet
                    print('tile failed', f['video'], f['t'], repr(e)[:80])
            if not tiles:
                continue
            h = max(t.shape[0] for t in tiles)
            rows = []
            for a in range(0, len(tiles), 2):
                row = [np.pad(t, ((0, h - t.shape[0]), (0, 8), (0, 0)), constant_values=255) for t in tiles[a:a + 2]]
                while len(row) < 2:
                    row.append(np.full((h, W + 8, 3), 255, np.uint8))
                rows.append(np.hstack(row))
            p = os.path.join(outdir, f'{name}_{i // per:02d}.png')
            cv2.imwrite(p, np.vstack(rows))
            files.append(os.path.basename(p))
        index[cls] = dict(n=len(lst), sheets=files, keys=[f"{f['video']}|{f['t']}" for f in lst])
    json.dump(index, open(os.path.join(outdir, 'index.json'), 'w', encoding='utf8'), ensure_ascii=False, indent=1)
    print({c: v['n'] for c, v in index.items()})


def decided(entry):
    """A line a reviewer has settled (the sheet read by eye, or the Haiku stage): a re-merge must not undo it."""
    return any(isinstance(r, str) and r.split(':', 1)[0] in ('visual', 'held', 'review_lines') for r in entry.get('review') or [])


def cmd_merge(argv):
    src, dst = argv[0], argv[1]
    new = json.load(open(src, encoding='utf8'))['lines']
    full = json.load(open(dst, encoding='utf8'))
    secs = {v['section'] for v in new.values()}
    if not secs:        # no line corrected (2026-11-30, chapter 920: 6 lines, none corrected): nothing to merge
        print(f'{os.path.basename(src)}: no lines, nothing merged')
        return
    old = full['lines']
    kept = {k: v for k, v in old.items() if v.get('section') not in secs or (k in new and decided(v))}
    out = {**{k: v for k, v in new.items()}, **kept}
    n_dec = sum(1 for k, v in kept.items() if v.get('section') in secs)
    full['lines'] = out
    full.setdefault('meta', {}).setdefault('merged', []).append(
        f"{os.path.basename(src)}: sections {min(secs)}-{max(secs)} ({len(new)} lines, {sum(v['apply'] for v in new.values())} "
        f"applied by class precision; {n_dec} kept as decided by a review), text_fix.py merge")
    json.dump(full, open(dst, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
    print(f'merged {len(new)} lines of {len(secs)} sections; {n_dec} decided entries kept; '
          f'{len(old) - len([k for k, v in old.items() if v.get("section") in secs])} entries of other sections kept')


if __name__ == '__main__':
    cmds = dict(classes=cmd_classes, build=cmd_build, sheets=cmd_sheets, merge=cmd_merge)
    if len(sys.argv) < 2 or sys.argv[1] not in cmds:
        sys.exit(__doc__)
    cmds[sys.argv[1]](sys.argv[2:])
