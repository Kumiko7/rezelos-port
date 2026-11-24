"""Group per-sample OCR (ocr_video.py output) into displayed text units.

A unit is one dialogue line as shown on screen: it types out over several
samples, holds, then is replaced. For each unit we keep the speaker name (the
small tab above the body), the final body text, and start/end times.

Lines whose body is only dashes and dots come back from the OCR as the tab alone; with --unread, the readings of
read_unread_lines.py (archive/detect/unread_lines.json, categories missing and sighting) fill those samples, and the
unit carries `unread` (the run's key) (D1, 2026-11-16).

usage: segment_ocr.py <ocr.jsonl> <out.json> [--unread archive/detect/unread_lines.json]
"""
import json, os, re, sys
from difflib import SequenceMatcher

TOP_HUD = 70          # branch-points bar / home HUD live above this
POINTS_VALUE = re.compile(r"[0-9]{1,4}")
VOICE_ICON = re.compile(r"[(（][1lI|)）]?|[1lI|]")
# the "ANIME" tag on anime clips and pictures, top-left of the clip square; OCR reads it as
# ANIME, ANME, ANIE, ... so it is matched by place and shape: a few Latin capitals at the left edge
ANIME_TAG = re.compile(r'[A-Z1l]{2,6}')


def is_anime_tag(l):
    return l['box'][0] < 80 and bool(ANIME_TAG.fullmatch(l['text'].replace(' ', '')))


def norm(s):
    return s.replace(' ', '').replace('!', '！').replace('?', '？')


def is_voice_icon(l):
    return l['box'][0] >= 550 and l['box'][1] < 140 and bool(VOICE_ICON.fullmatch(l['text'].replace(' ', '')))


def is_name_tab(l):
    """The speaker tab: a short, small line at the bubble's top-left."""
    h = l['box'][3] - l['box'][1]
    return len(l['text']) <= 16 and h <= 21


def split_name(lines):
    """Return (name, body_lines, extras).

    body is the tight block of lines under the name (same left edge, small
    vertical gaps); anything elsewhere on screen (choice buttons, battle UI)
    goes to extras.
    """
    # the newer version's (straightbet) voice icon at the right of the tab's row, read as
    # "(1", "(", "(I": dropped, or it sorts before the tab and is taken for it, which chops
    # the line into fragments too short to keep
    lines = sorted((l for l in lines if l['box'][1] >= TOP_HUD and not is_anime_tag(l) and not is_voice_icon(l)),
                   key=lambda l: l['box'][1])
    # a bare number on top is a points value, not the tab: in some straightbet recordings
    # the bar's digits reach below TOP_HUD and were taken for the name, pushing the line
    # to extras
    if lines and lines[0]['box'][1] < 100 and POINTS_VALUE.fullmatch(lines[0]['text'].replace(' ', '')):
        lines = lines[1:]
    name = ''
    if lines and is_name_tab(lines[0]):
        a = lines[0]
        # the line after the tab is the first one below it: the newer version (straightbet)
        # draws a voice icon on the tab's own row, read as "(1", which made the tab look like
        # the text and pushed the real line into extras (124 units)
        below = [l for l in lines[1:] if l['box'][1] >= a['box'][3]]
        nxt = below[0] if below else None
        if nxt is None:
            if a['box'][1] < 140:       # tab shown before the body types out
                return norm(a['text']), [], []
        elif nxt['box'][1] - a['box'][3] >= 8 and a['box'][0] <= nxt['box'][0] + 12:
            name, lines = norm(a['text']), below          # (icons on the tab's row are dropped)
    if not lines:
        return name, [], []
    body, extras = [lines[0]], []
    for l in lines[1:]:
        prev = body[-1]
        if l['box'][1] - prev['box'][3] < 20 and abs(l['box'][0] - body[0]['box'][0]) < 60:
            body.append(l)
        else:
            extras.append(l)
    return name, body, extras


def same_unit(cur, new):
    if not cur or not new:
        return False
    if new.startswith(cur[:max(1, len(cur) - 2)]) or cur.startswith(new[:max(1, len(new) - 2)]):
        return True
    return SequenceMatcher(None, cur, new).ratio() >= 0.75


# auto play at x1 (the story channel) shows each line while it types: what the samples catch of that is not a line
def drop_typing(units):
    lead = lambda x: re.sub(r'[―ー一\-、.…\s]', '', x)
    out = []
    for u in units:
        while out and u['start'] - out[-1]['end'] <= 0.6:
            p = out[-1]
            b = lead(u['text'])
            # (the same speaker, or the first reading's speaker was the line's own first letters)
            mine = p['name'] in ('', u['name']) or b.startswith(lead(p['name']))
            if not (mine and any(a and len(a) < len(b) and SequenceMatcher(None, a, b[:len(a)]).ratio() >= 0.85
                                 and p['end'] - p['start'] <= 0.25 * len(a) + 1 for a in (lead(p['name'] + p['text']), lead(p['text'])))):
                break
            u = dict(u, start=p['start'], samples=u['samples'] + p['samples'], extras=u['extras'] or p['extras'])
            out.pop()
        out.append(u)
    return out


def finalize(u):
    texts = u.pop('texts')
    m = max(len(t.replace('\n', '')) for t in texts)
    full = [t for t in texts if len(t.replace('\n', '')) >= m * 0.95]
    u['text'] = max(dict.fromkeys(full), key=full.count)
    names = [n for n in u.pop('names') if n]
    u['name'] = max(dict.fromkeys(names), key=names.count) if names else ''
    u['samples'] = len(texts)
    # a narration line whose first letters were taken for a tab (auto play): most of its samples have no tab of their own
    own, auto = u.pop('own'), u.pop('auto')
    if auto and u['name'] and own < 0.3 * len(texts) and u['text'].replace('\n', '').startswith(u['name'][:1]):
        u['name'] = ''
    ex = u.pop('extras')
    # keep extras that were on screen for a good part of the unit (choice
    # buttons), ordered top-to-bottom then left-to-right like the buttons
    words = [e[0] for e in ex]
    keep = {w for w in words if words.count(w) >= max(2, len(texts) // 4)}
    pos = {}
    for w, x, y in ex:
        if w in keep and w not in pos:
            pos[w] = (y // 40, x)
    u['extras'] = sorted(keep, key=lambda w: (pos[w], w))     # (ties by text: a set's order varies per run)
    return u


def segment(rows, reads=(), auto=False):
    """reads: (start, end, text, key, name) of name-only runs read by read_unread_lines.py: their samples get the reading as
    their body (a line of dashes and dots the OCR returns empty), so the run becomes a unit."""
    units, cur, pending_name = [], None, ''
    for r in rows:
        name, body, extras = split_name(r['lines'])
        text = norm(''.join(l['text'] for l in body))
        # inside a read run every sample is the tab alone (that is how the run was found); match the run's name among
        # the sample's lines, since split_name misses the tab under the points HUD or when it reads tall (5 runs)
        read = next((x for x in reads if x[0] - 0.01 <= r['t'] <= x[1] + 0.01
                     and any(norm(l['text']) == x[4] for l in r['lines'])), None)
        if read:
            name, body, extras, text = read[4], [], [], norm(read[2].replace('\n', ''))
        elif not text and name:
            pending_name = name          # bubble tab visible, body not typed yet
            continue
        own = bool(name)
        name = name or pending_name
        ex = [(norm(l['text']), l['box'][0], l['box'][1]) for l in extras]
        shown = '\n'.join(norm(l['text']) for l in body) if not read else norm(read[2])   # bubble line breaks kept
        if cur and same_unit(cur['texts'][-1].replace('\n', ''), text) and r['t'] - cur['end'] <= 0.5:
            cur['texts'].append(shown); cur['names'].append(name); cur['end'] = r['t']; cur['extras'] += ex
            cur['own'] += own
            if read:
                cur.setdefault('unread', read[3])     # the body was caught typing, then read no more
            continue
        if cur:
            units.append(finalize(cur))
            cur = None
        if text:
            pending_name = ''
            cur = {'start': r['t'], 'end': r['t'], 'texts': [shown], 'names': [name], 'extras': ex, 'own': own, 'auto': auto,
                   'box': [min(l['box'][0] for l in body), min(l['box'][1] for l in body)] if body else [183, 150]}
            if read:
                cur['unread'] = read[3]
    if cur:
        units.append(finalize(cur))
    return units


READ_CATEGORIES = ('missing', 'sighting')       # find_unread_lines.py: a line not in the data / a sighting it lacks


OVERRIDES = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'overrides', 'unread_text.json')


def load_reads(path, video):
    runs = json.load(open(path, encoding='utf-8'))['runs']
    fix = {k: v['text'] for k, v in json.load(open(OVERRIDES, encoding='utf-8')).items() if not k.startswith('_')}
    out = []
    for x in runs:
        key = f"{x['video']}|{x['start']}"
        if x['video'] == video and x['category'] in READ_CATEGORIES and x.get('text'):
            out.append((x['start'], x['end'], fix.get(key, x['text']), key, norm(x['name'])))
    return out


def main():
    rows = [json.loads(l) for l in open(sys.argv[1], encoding='utf-8')]
    reads = []
    if '--unread' in sys.argv:
        reads = load_reads(sys.argv[sys.argv.index('--unread') + 1], os.path.basename(sys.argv[1])[:-len('.jsonl')])
    auto = os.path.basename(sys.argv[1]).startswith('st_')
    units = segment(rows, reads, auto)
    if auto:
        units = drop_typing(units)
    json.dump(units, open(sys.argv[2], 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(len(units), 'units')


if __name__ == '__main__':
    main()
