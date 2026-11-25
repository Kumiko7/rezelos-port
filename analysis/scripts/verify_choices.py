"""The text comparator on choices: each option's reply bubble and label against the recording (docs/notes/text-qwen.md).

verify_text.py checked dialogue only; replies and labels were whatever the OCR read (half of chapters 1-4's replies carry
half-width ! and ?). Both use the dialogue's font, so verify_text's renderer judges them in their own panels.

Where they are seen comes from the OCR samples of every recording of the choice line (minor_choices.py's):
  label  samples with both labels at rest over the portraits (the slider untouched)
  reply  samples with the second bubble's text at rest. Which option's: the data's reply it resembles, else the option
         whose label is hidden (the one under the slider)

  run <out.json> [--chapter N | --sections 3011,..] [--workers 8]
      {"video|t|option|label or reply": result}: verify_text's fields, plus text (the build's), tried (that text in the
      font's characters, ! as ！), times, branch. Verdict 'unread': no sample shows it (a reply nobody picked).
  report <out.json>           counts and changes
  sheet <out.json> <out.png> [--verdict corrected] [--what reply] [--n 30]

usage: .venv/Scripts/python.exe -I -X utf8 analysis/scripts/verify_choices.py <command> ...
"""
import collections, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np, cv2
from rapidfuzz import fuzz
import verify_text as V
import minor_choices as M

ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
BUILD = os.path.join(ROOT, 'archive', 'scenario_build')
# where the texts rest, in the OCR's panel px (814 x 1080)
LABEL_ROW, LABEL_X = (682, 702), ((225, 300), (515, 590))      # the labels' centres: y; x of the left and the right one
REPLY_LEFT, REPLY_MID = (166, 192), 347                        # the reply's left edge; its block's middle
MAX_TIMES = 8


def tidy(s):
    """A reading in the font's characters (the OCR writes ! ? ( ) ~ half-width and dots singly)."""
    s = re.sub(r'\.{2,3}|・{3}', '…', (s or '').replace('\r', ''))
    for a, b in (('!', '！'), ('?', '？'), ('~', '〜'), ('～', '〜'), ('(', '（'), (')', '）'), ('—', '―'), ('─', '―')):
        s = s.replace(a, b)
    return s.strip('\n ').replace(' ', '　')          # the game's space is full-width


def mid(l):
    b = l['box']
    return (b[0] + b[2]) / 2, (b[1] + b[3]) / 2


def spread(ts, n=MAX_TIMES):
    ts = sorted(set(ts))
    return ts if len(ts) <= n else [ts[round(k * (len(ts) - 1) / (n - 1))] for k in range(n)]


def sightings(x):
    s = x.get('_src') or {}
    return [(c['video'], c['t']) for c in s.get('copies') or []] or ([(s['video'], s['t'])] if s.get('video') else [])


def seen_at(x):
    """{(branch index, 'label'|'reply'): [(video, kind, [times])]} of a choice line, best recording first."""
    br = x['branch_list'][:2]
    labels, replies = [tidy(b['msg_quote_subject']) for b in br], [tidy(b['msg_quote']) for b in br]
    out = collections.defaultdict(list)
    for video, t in sightings(x):
        u = V.unit_at(video, t)
        if not u or not os.path.exists(os.path.join(M.ARCHIVE, 'ocr_raw', video + '.jsonl')):
            continue
        rows = M.samples(video, u['start'], u['end'] + 2.5)
        both, side_reads, rep = [], [[], []], [[], []]
        for r in rows:
            at = [next((l['text'] for l in r['lines'] if LABEL_ROW[0] <= mid(l)[1] <= LABEL_ROW[1] and a <= mid(l)[0] <= b), None) for a, b in LABEL_X]
            if all(at):
                both.append(r['t'])
                for i in range(2):
                    side_reads[i].append(tidy(at[i]))
        # the branch each side is: the pairing whose labels read more alike
        pair = lambda o: sum(max([fuzz.ratio(labels[o[i]], q) for q in side_reads[i]] or [0]) for i in range(2))
        order = [1, 0] if any(labels) and pair([1, 0]) > pair([0, 1]) + 30 else [0, 1]          # order[side] = branch
        if len(both) >= 2:
            for side in range(2):
                out[(order[side], 'label')].append((video, 'label_' + 'lr'[side], spread(both), side_reads[side]))
        for r in rows:
            ls = sorted((l for l in r['lines'] if M.REPLY_Y[0] <= l['box'][1] <= M.REPLY_Y[1] and l['box'][3] - l['box'][1] >= 17
                         and not M.TUTORIAL.search(l['text'])), key=lambda l: l['box'][1])
            ls = [l for l in ls if REPLY_LEFT[0] <= l['box'][0] <= REPLY_LEFT[1] + (24 if l is not ls[0] else 0)]
            if not ls or abs((ls[0]['box'][1] + ls[-1]['box'][3]) / 2 - REPLY_MID) > 5:
                continue
            text = tidy('\n'.join(l['text'] for l in ls))
            if len(text) < 2 or '開放条件' in text:
                continue
            sc = [fuzz.ratio(text, q) if q else 0 for q in replies]
            vis = [i for i in range(2) if labels[i] and any(M.LABEL_Y[0] <= l['box'][1] <= M.LABEL_Y[1] and fuzz.ratio(tidy(l['text']), labels[i]) >= 80
                                                            for l in r['lines'])]
            if max(sc) >= 50 and abs(sc[0] - sc[1]) >= 10:
                i = int(sc[1] > sc[0])
            elif len(vis) == 1 and not replies[1 - vis[0]]:
                i = 1 - vis[0]                             # the hidden label's option, whose reply the data lacks
            else:
                continue
            rep[i].append((r['t'], text))
        for i in range(2):
            if rep[i]:
                m = max(len(q) for _, q in rep[i])
                ts = [t_ for t_, q in rep[i] if len(q) >= 0.9 * m]
                if len(ts) >= 2:
                    out[(i, 'reply')].append((video, 'reply', spread(ts), [q for _, q in rep[i]]))
    return out


def items(sections=None):
    out = []
    for fn in sorted(os.listdir(BUILD)):
        m = re.fullmatch(r'ch\d+_s(\d+)\.json', fn)
        if not m or (sections and int(m.group(1)) not in sections):
            continue
        for x in json.load(open(os.path.join(BUILD, fn), encoding='utf8')):
            s = x.get('_src') or {}
            if len(x.get('branch_list') or []) < 2 or not s.get('video') or x.get('video'):
                continue
            if not any(b['msg_quote_subject'] for b in x['branch_list']):
                continue                                   # a fork, not a choice
            seen = seen_at(x)
            for i, b in enumerate(x['branch_list'][:2]):
                for what, text in (('label', b['msg_quote_subject']), ('reply', b['msg_quote'])):
                    it = dict(video=s['video'], t=s['t'], section=int(m.group(1)), line=x['scenario_id'], branch=i, what=what, text=text)
                    ss = sorted(seen.get((i, what), []), key=lambda q: -len(q[2]))
                    if ss:
                        v, kind, times, _ = max(ss, key=lambda q: (q[0].startswith('sb_'), len(q[2])))
                        reads = collections.Counter(q for s_ in ss for q in s_[3])      # the OCR's readings, the likeliest first
                        it.update(seen_video=v, kind=kind, times=times, reads=[q for q, _ in reads.most_common(4)])
                    out.append(it)
    return out


def key(it):
    return f"{it['video']}|{it['t']}|{it['branch']}|{it['what']}"


def line_of(it, text):
    """The item as verify_text takes a line: its own frame times and panel."""
    return dict(video=it['seen_video'], t=it['t'], section=it['section'], index=it['line'], text=text, speaker='', clip=False, alts=[],
                kind=it['kind'], times=it['times'], native=it['seen_video'].startswith(('sb_', 'st_')))


def _work(it):
    if not it.get('times'):
        return dict(it, verdict='unread')
    tried, first = tidy(it['text']), None
    # the data's text, then the OCR's other readings of it: the first one that passes
    for text in dict.fromkeys([t for t in [tried] + it['reads'] if t]):
        line = line_of(it, text)
        line['alts'] = [t for t in it['reads'] if t != text]
        try:
            r = V.verify_line(line, line['native'])
        except Exception as e:
            return dict(it, tried=tried, verdict='error', why=repr(e)[:200])
        if r['verdict'] in ('verified', 'corrected'):
            return {**r, **it, 'tried': tried, 'verdict': 'verified' if r['final'] == tried else 'corrected'}
        first = first or r
    return {**(first or dict(verdict='unresolved', reasons=['empty'])), **it, 'tried': tried}


def arg(a, name, default=None):
    return a[a.index(name) + 1] if name in a else default


def cmd_run(a):
    secs = {int(s) for s in arg(a, '--sections').split(',')} if arg(a, '--sections') else None
    if arg(a, '--chapter'):
        secs = {int(re.search(r'_s(\d+)', f).group(1)) for f in os.listdir(BUILD) if re.fullmatch(r'ch%03d_s\d+\.json' % int(arg(a, '--chapter')), f)}
    its = items(secs)
    import multiprocessing as mp
    with mp.Pool(int(arg(a, '--workers', 8))) as pool:
        res = pool.map(_work, its, chunksize=2)
    json.dump({key(r): r for r in res}, open(a[0], 'w', encoding='utf8'), ensure_ascii=False, indent=1)
    cmd_report([a[0], '--brief'])


def cmd_report(a):
    R = json.load(open(a[0], encoding='utf8'))
    for what in ('label', 'reply'):
        rs = [r for r in R.values() if r['what'] == what]
        print(what, len(rs), dict(collections.Counter(r['verdict'] for r in rs)), 'reasons',
              dict(collections.Counter(q for r in rs if r['verdict'] == 'unresolved' for q in r.get('reasons', [])).most_common(8)))
    if '--brief' not in a:
        for r in R.values():
            if r['verdict'] != 'unread' and (r['verdict'] != 'verified' or r['text'] != r['tried']):
                print(r['section'], r['line'], r['branch'], r['what'], r['verdict'], repr(r['text']), '->', repr(r.get('final')), r.get('reasons') or '')


def cmd_sheet(a):
    R, verdict, what, n, tiles = json.load(open(a[0], encoding='utf8')), arg(a, '--verdict', 'corrected'), arg(a, '--what'), int(arg(a, '--n', 30)), []
    for r in R.values():
        if r['verdict'] != verdict or (what and r['what'] != what) or len(tiles) >= n or not r.get('times'):
            continue
        line = line_of(r, r.get('final') or r['tried'] or '？')
        bf = V.best_frame(line, line['native'])
        if not bf:
            continue
        fr = bf[0].fr
        img = np.vstack([fr.crop, V.overlay(fr, bf[0], 1)])
        w = 700 if r['what'] == 'reply' else 420
        img = cv2.resize(img, (w, int(img.shape[0] * w / img.shape[1])))
        img = cv2.copyMakeBorder(img, 0, 0, 0, 700 - w, cv2.BORDER_CONSTANT, value=(255, 255, 255))
        tiles.append(np.vstack([img, V.label([(f"{r['section']}:{r['line']} {r['what']} {r['branch']} {r.get('reasons') or ''}", (90, 90, 90)),
                                              ('data ' + r['text'].replace('\n', '／'), (180, 0, 0)), ('new  ' + (r.get('final') or '').replace('\n', '／'), (0, 110, 0))], 700, 17)]))
    cols = [np.vstack(tiles[i::2]) for i in range(2) if tiles[i::2]]
    h = max(c.shape[0] for c in cols)
    V.Image.fromarray(np.hstack([cv2.copyMakeBorder(c, 0, h - c.shape[0], 0, 10, cv2.BORDER_CONSTANT, value=(255, 255, 255)) for c in cols])[..., ::-1]).save(a[1])
    print(a[1], len(tiles))


if __name__ == '__main__':
    cmds = dict(run=cmd_run, report=cmd_report, sheet=cmd_sheet)
    if len(sys.argv) < 2 or sys.argv[1] not in cmds:
        sys.exit(__doc__)
    cmds[sys.argv[1]](sys.argv[2:])
