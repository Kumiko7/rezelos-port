"""Bracket style of every inner-thought line, read from the recordings: whether the later rows start with a
(the indent some thoughts have and others do not), whether a line that only closes a thought lost its （, and
whether one that opens a thought lost its ）.

Each style the text may have (thought_text.variants) is rendered with verify_text.py's renderer (the game's font
laid out as the client lays it out) on the frame where the line is fully typed; the variant that fits best wins.
Output: archive/detect/thought_brackets.json, keyed by the line key "video|t": {opener, indent (one bool per
later row), closer, margin, text, final}. margin is pair_margin of the winner against the runner-up (> 0: the frame prefers the winner; the
decision is kept only when it is at least MIN_MARGIN). apply_detections.py writes the decided style over
whatever text the line has at the end (text fixes and overrides included), so the overlay holds decisions,
not texts: 'text' / 'final' are for reading only.

usage: thought_brackets.py run [--sections 3022,1002] [--workers 4] [--out archive/detect/thought_brackets.json]
       thought_brackets.py lines <section:index> ...       print the scores of single lines
"""
import json, os, sys, collections
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import verify_text as vt
from thought_text import variants, is_thought

ROOT = vt.ROOT
OUT = os.path.join(ROOT, 'archive', 'detect', 'thought_brackets.json')
MIN_MARGIN = 0.05


def candidates(sections=None):
    out = []
    for ln in vt.load_lines(sections):
        if not ln['clip'] and is_thought(ln['text']):
            out.append(ln)
    return out


def judge(ln):
    key = f"{ln['video']}|{ln['t']}"
    base = dict(section=ln['section'], index=ln['index'], text=ln['text'])
    try:
        native = ln['video'].startswith('sb_') and os.path.exists(os.path.join(vt.REC_SB, ln['video'][3:] + '.mp4'))
        if not vt.unit_at(ln['video'], ln['t']):
            return key, dict(base, skipped='no reading unit')
        bf = vt.best_frame(dict(ln, text=vt.plain(ln['text'])), native)
        if bf is None:
            return key, dict(base, skipped='no frame')
        fr = bf[0].fr
        vs = variants(ln['text'])
        fits = {k: vt.Fit(fr, vt.plain(t)) for k, t in vs.items()}
        order = sorted(fits, key=lambda k: fits[k].E)
        best, second = order[0], (order[1] if len(order) > 1 else order[0])
        # one style only (a one-row line whose （ an earlier apply restored): it is the frame's style, as decided
        # before; judged all the same so the overlay comes out the same from the text before and after apply
        m = vt.pair_margin(fr, vt.plain(vs[best]), vt.plain(vs[second])) if len(order) > 1 else 1.0
        ncc = vt.ncc(fr.ink, fits[best].R)
        # stored as what the line is, not what to add: opens with （, closes with ）. The same decisions come out of
        # the text before and after apply_detections styled it (the overlay must not depend on what it changes)
        final = vs[best]
        return key, dict(base, opener=final[:1] == '（', indent=best[1], closer=final.rstrip()[-1:] == '）', margin=round(m, 3), ncc=round(ncc, 3),
                         runner_up=list(second), final=final, native=native)
    except Exception as e:
        return key, dict(base, skipped=f'error: {str(e)[:80]}')


def arg(args, name, default=None):
    return args[args.index(name) + 1] if name in args else default


def cmd_run(args):
    secs = arg(args, '--sections')
    secs = {int(s) for s in secs.split(',')} if secs else None
    out = arg(args, '--out', OUT)
    if '--ann' in args:                 # read another copy of the annotated files (the reproducibility check: a backup)
        vt.ANNOTATED = arg(args, '--ann')
    lines = candidates(secs)
    print(len(lines), 'thought lines', flush=True)
    with Pool(int(arg(args, '--workers', 1))) as pool:
        res = dict(pool.imap_unordered(judge, lines, chunksize=4))
    res = dict(sorted(res.items(), key=lambda kv: (kv[1]['section'], kv[1]['index'])))
    for r in res.values():
        r['decided'] = 'skipped' not in r and r['margin'] >= MIN_MARGIN and r['ncc'] >= vt.TAU_LINE
    doc = {'_doc': __doc__.split('\n\n')[0] + ' Made by analysis/scripts/thought_brackets.py; MIN_MARGIN '
                   f'{MIN_MARGIN}, ncc >= {vt.TAU_LINE}.', 'lines': res}
    vt_json = json.dumps(doc, ensure_ascii=False, indent=1)
    open(out, 'w', encoding='utf-8').write(vt_json)
    histogram(res)


def histogram(res):
    c = collections.Counter()
    ms = []
    for r in res.values():
        if 'skipped' in r:
            c['skipped: ' + r['skipped'].split(':')[0]] += 1
            continue
        c[f"{'decided' if r['decided'] else 'undecided'}: opener={r['opener']} indent={r['indent']} closer={r['closer']}"] += 1
        ms.append(r['margin'])
    for k, v in sorted(c.items()):
        print(f'{v:5d}  {k}')
    if ms:
        ms.sort()
        q = lambda p: ms[min(len(ms) - 1, int(p * len(ms)))]
        print('margin p05/p25/p50/p75:', q(.05), q(.25), q(.5), q(.75), ' below 0.05:', sum(m < MIN_MARGIN for m in ms))


def cmd_lines(args):
    want = [tuple(int(v) for v in a.split(':')) for a in args]
    lines = [ln for ln in vt.load_lines({s for s, _ in want}) if (ln['section'], ln['index']) in want]
    for ln in lines:
        print(ln['section'], ln['index'], variants(ln['text']))
        print('  ', judge(ln)[1])


if __name__ == '__main__':
    {'run': cmd_run, 'lines': cmd_lines}[sys.argv[1]](sys.argv[2:])
