"""Lines that are only another line caught while it typed (2026-12-01, chapter 5).

The story channel records AUTO play, so every line types out on screen. segment_ocr.drop_typing joins the readings of
one bubble while it types, but only neighbouring ones: a stray reading of a screen icon (「C1」, 「N」), or a reading of
the bubble's second row alone, breaks the chain, and the first half stays a unit of its own. The build then keeps it as
a line (chapter 5: 「無事な者の」 before 「無事な者の半数も連れていくといい…」), often with a false fork where the other
recording went straight to the full line.

A line goes when every one of its sightings is, in its own recording, followed without a break (GAP s between readings)
by a longer reading that begins with it, through nothing but junk and readings that are parts of that longer one; and
the longer reading is another line of the section. The evidence is the recording's own reading timeline, so a real line
that a later one merely repeats (「――スバル？」 before 「スバルなの？」: the bubble closes between, and the shorter one does
not begin the longer with its 「？」) stays.

Reads archive/scenario_build (the build, which this does not change) and archive/ocr_units. Writes
archive/detect/partial_typed.json {lines: {"section|video|t": {section, video, t, scenario_id, text, full, to}}}, one
chapter's entries replaced per run; apply_detections.py takes those lines out as a `remove` override would.

usage: detect_partial.py <chapter> [--show]
"""
import collections, glob, json, os, re, sys, unicodedata
from rapidfuzz import fuzz

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive'))
BUILD = os.path.join(ROOT, 'scenario_build')
OUT = os.path.join(ROOT, 'detect', 'partial_typed.json')
GAP = 0.5           # s: readings of one bubble; between two lines the bubble closes for longer
RATIO = 85          # the longer reading begins with the shorter one
SPAN = 25.0         # s: the longest a line takes to type
TWIN = 75           # two readings of one line in two recordings
TWIN_SHORT = 50     # ... of four characters or fewer (「矜特よ」 / 「矜侍よ」, 「――黙れ」 / 「――戦れ」)
TAB_Y = 130         # a unit whose text starts above this is the name tab (a text row starts at 150, three rows at 120)
HOLD = 0.5          # s: over the typing time (0.25 s a character, segment_ocr.drop_typing's rate), measured below
JP = re.compile(r'[぀-ヿ㐀-鿿]')


SMALL = str.maketrans('ぁぃぅぇぉっゃゅょァィゥェォッャュョ', 'あいうえおつやゆよアイウエオツヤユヨ')


def lead(t):
    """A reading without what the OCR adds, drops or confuses: spaces, dashes, dots, brackets, voiced marks, small
    kana (「ちょっと待てえええ」 is 「ちょっと待てぇぇぇえ！」 half typed)."""
    t = ''.join(c for c in unicodedata.normalize('NFD', t or '') if c not in '゙゚')
    return re.sub(r'[\s　―ー一\-….、「」『』()\[\]（）]', '', unicodedata.normalize('NFC', t)).translate(SMALL)


def junk(u):
    """No Japanese and short: a screen icon or the ANIME tag read as text."""
    return not JP.search(u['text']) and len(u['text'].strip()) <= 6


def rows_of(t):
    return [lead(r) for r in (t or '').splitlines()]


def doubled(t):
    """A bubble the reader gave twice over, row under row (「しかし / しかし――」, 「――さよな / さよな」)."""
    rows = rows_of(t)
    return any(a and b and fuzz.ratio(a, b) >= 80 for a, b in zip(rows, rows[1:]))


def once(t):
    """The text with such a repeat left out."""
    out = []
    for r in rows_of(t):
        if not (out and r and fuzz.ratio(out[-1], r) >= 80):
            out.append(r)
    return ''.join(out)


def typed(u, a):
    """The reading lasted no longer than typing it takes: a line shown whole is held for its voice (「ああ……」 3.5 s
    before 「ああ、ああ、嗚呼。」 is a line of its own)."""
    return u['end'] - u['start'] <= 0.25 * len(a) + HOLD


def extension(units, k, a):
    """The reading that completes reading k (its lead text `a`), or None."""
    last, mids = units[k]['end'], []
    best = None
    for u in units[k + 1:]:
        if u['start'] - last > GAP or u['start'] - units[k]['start'] > SPAN:
            break
        last = max(last, u['end'])
        if junk(u):
            continue
        b = lead(u['text'])
        mine = units[k]['name'] in ('', u['name']) or b.startswith(lead(units[k]['name']))
        if mine and len(b) > len(a) and fuzz.ratio(a, b[:len(a)]) >= RATIO \
                and all(fuzz.partial_ratio(m, b) >= 80 for m in mids):
            best = u
            mids = []
            continue
        if best is not None:                 # what follows the completed line is the next one
            break
        if b:
            mids.append(b)
    return best


def sightings(x):
    s = x.get('_src') or {}
    cs = s.get('copies') or ([{'video': s['video'], 't': s['t']}] if s.get('t') is not None else [])
    return [(c['video'], float(c['t'])) for c in cs]


def rewire(lines, found):
    """Where the lines that led to a partial one continue. Normally at its successor, as a `remove` override does; the
    entry gets `into` where that would skip the line: a path that ended on the half line (a recording cut there), or one
    that went on past the full line."""
    by = {x['scenario_id']: x for x in lines}
    gone = {e['scenario_id']: e['to'] for e in found}

    def after(i):                      # the one line after i; None at a FINISH or a fork
        ts = [(b.get('transition_list') or [{}])[0] for b in by[i]['branch_list']]
        nxt = {None if t.get('next_scenario_label') else t.get('next_scenario_id') for t in ts}
        return nxt.pop() if len(nxt) == 1 else None
    for e in found:
        i = e['scenario_id']
        n, seen = after(i), {i}
        while n in gone and n not in seen:
            seen.add(n)
            n = after(n)
        full = e['to']
        seen = {i}
        while full in gone and full not in seen:
            seen.add(full)
            full = gone[full]
        if n == full or (n is not None and lead(by[n]['msg_text']).startswith(lead(e['text']))):
            continue
        s = by[full]['_src']
        e['into'] = {'scenario_id': full, 'video': s['video'], 't': s['t']}


def twins(lines, found):
    """The second kind: one line read twice, once in each recording of a choice pair (「矜特よ」 / 「矜侍よ」), which the
    build left as the two arms of an unlabelled fork. Both arms are one line, by the same speaker, read alike (TWIN),
    never both in one recording, and go on to the same line: the second goes into the first. Judged on the graph the
    partial lines have left."""
    by = {x['scenario_id']: x for x in lines}
    gone = {e['scenario_id']: (e.get('into') or {}).get('scenario_id') for e in found}

    def real(i):                       # the line a transition to i ends at once the half lines are out
        seen = set()
        while i in gone and i not in seen:
            seen.add(i)
            if gone[i] is not None:
                i = gone[i]
                continue
            ts = [(b.get('transition_list') or [{}])[0].get('next_scenario_id') for b in by[i]['branch_list']]
            if len(set(ts)) != 1:
                break
            i = ts[0]
        return i

    def succ(x):
        out = []
        for b in x['branch_list']:
            t = (b.get('transition_list') or [{}])[0]
            if t.get('next_scenario_id') in by and not t.get('next_scenario_label'):
                out.append(real(t['next_scenario_id']))
        return out
    taken = []
    for p in lines:
        if p['scenario_id'] in gone or len(p['branch_list']) < 2 or any(b.get('msg_quote_subject') for b in p['branch_list']):
            continue
        arms = list(dict.fromkeys(succ(p)))
        for j, b in enumerate(arms[1:], 1):
            a = arms[0]
            x, y = by[a], by[b]
            va, vb = {v for v, _ in sightings(x)}, {v for v, _ in sightings(y)}
            sp = {x['msg_character'], y['msg_character']} - {''}
            ka, kb = once(x['msg_text']), once(y['msg_text'])
            if b in gone or a in gone or va & vb or len(sp) > 1 or not ka or not kb                     or fuzz.ratio(ka, kb) < (TWIN_SHORT if min(len(ka), len(kb)) <= 4 else TWIN):
                continue
            na, nb = set(succ(x)), set(succ(y))
            if len(na) != 1 or na != nb:
                continue
            if doubled(x['msg_text']) and not doubled(y['msg_text']):       # the clean reading stays
                a, b, x, y = b, a, y, x
                arms[0] = a
            s, k = y['_src'], x['_src']
            taken.append({'section': found[0]['section'] if found else None, 'video': s['video'], 't': s['t'],
                          'scenario_id': b, 'text': y['msg_text'], 'full': x['msg_text'], 'to': a, 'kind': 'twin',
                          'into': {'scenario_id': a, 'video': k['video'], 't': k['t']}})
            gone[b] = a
    return taken


def find(path, units_of):
    lines = json.load(open(path, encoding='utf-8'))
    section = os.path.basename(path)
    out = {}
    for x in lines:
        a = lead(x['msg_text'])
        seen = sightings(x)
        if not a or not seen or x.get('is_root') or any(b.get('msg_quote_subject') for b in x['branch_list']):
            continue
        # a bubble of dashes shows the reader its name tab only, and the name comes out as a narration line's text
        # (5033:76 「魔女教徒たち」 over 「――――」, its text box where the tab is): a real line, put right by override
        tab = next((u['box'][1] for u in units_of(x['_src'].get('video')) if abs(u['start'] - (x['_src'].get('t') or -9)) < 0.02), 999)
        if not x['msg_character'] and '\n' not in x['msg_text'] and tab < TAB_Y:
            continue
        full = None
        for v, t in seen:
            units = units_of(v)
            k = next((i for i, u in enumerate(units) if abs(u['start'] - t) < 0.02), None)
            u = extension(units, k, a) if k is not None and typed(units[k], a) else None
            if u is None:
                full = None
                break
            full = full or u
        if full is None:
            continue
        b = lead(full['text'])
        others = [(fuzz.ratio(b, lead(y['msg_text'])), y) for y in lines
                  if y is not x and len(lead(y['msg_text'])) > len(a)]
        score, y = max(others, key=lambda z: z[0], default=(0, None))
        if score < RATIO:
            continue
        s = x['_src']
        out[f"{section}|{s['video']}|{s['t']}"] = {
            'section': section, 'video': s['video'], 't': s['t'], 'scenario_id': x['scenario_id'], 'text': x['msg_text'],
            'full': y['msg_text'], 'to': y['scenario_id'], 'sightings': len(seen)}
    rewire(lines, list(out.values()))
    for e in twins(lines, list(out.values())):
        e['section'] = section
        out[f"{section}|{e['video']}|{e['t']}"] = e
    return out


def main():
    n = int(sys.argv[1])
    cache = {}

    def units_of(v):
        if v not in cache:
            p = os.path.join(ROOT, 'ocr_units', v + '.json')
            cache[v] = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else []
        return cache[v]

    prefix = f'ch{n:03d}_'
    got = {}
    for p in sorted(glob.glob(os.path.join(BUILD, prefix + 's*[0-9].json'))):
        got.update(find(p, units_of))
    old = json.load(open(OUT, encoding='utf-8'))['lines'] if os.path.exists(OUT) else {}
    lines = {k: e for k, e in old.items() if not e['section'].startswith(prefix)}
    lines.update(got)
    json.dump({'_doc': __doc__.split('\n\n')[0], 'lines': lines}, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if '--show' in sys.argv:
        for e in got.values():
            print(f"{e['section'][7:11]}:{e['scenario_id']}->{e['to']} {e.get('kind', 'partial')} {e['text']!r}  //  {e['full'][:44]!r}")
    kinds = collections.Counter(e.get('kind', 'partial') for e in got.values())
    print(dict(kinds), 'lines taken out in chapter', n)


if __name__ == '__main__':
    main()
