"""Align OCR units (segment_ocr.py) to server scenario lines.

For every unit, candidate server lines are scored by fuzzy text similarity.
A Viterbi pass then picks one candidate (or "unmatched") per unit, rewarding
consecutive units that land on consecutive lines of the same section, so a
short or garbled unit is placed by its neighbours rather than by its own text.

usage: align_units.py <out.json> <scenario_dir> <chapters,comma> <units.json>...
Output: per video, units annotated with {"sec", "idx", "score"} (idx = position
in that section's scenario_list) or sec=None when unmatched.
"""
import glob, json, os, re, sys
from rapidfuzz import fuzz, process

K = 12               # candidates kept per unit
MIN_SCORE = 45       # below this a unit can only be "unmatched"


def norm(s):
    s = s.replace('\n', '').replace(' ', '').replace('　', '')
    s = s.replace('!', '！').replace('?', '？')
    return re.sub(r'[―ー—–\-]+', '―', s)   # dash runs: OCR can't count them


def load_lines(scen_dir, chapters):
    lines = []
    for ch in chapters:
        for p in glob.glob(os.path.join(scen_dir, f'ch{ch:03d}_s*.json')):
            sid = int(re.findall(r'_s(\d+)', p)[0])
            for i, x in enumerate(json.load(open(p, encoding='utf-8'))):
                lines.append({'sec': sid, 'idx': i, 'text': norm(x['msg_text'])})
    return lines


def align(units, lines):
    texts = [l['text'] for l in lines]
    cands = []
    for u in units:
        t = norm(u['text'])
        hits = process.extract(t, texts, scorer=fuzz.ratio, limit=K) if len(t) >= 2 else []
        cands.append([(j, s) for _, s, j in hits if s >= MIN_SCORE])
    path = viterbi(cands, lines, {})
    # second pass: favour sections the first pass used a lot, so near-duplicate
    # copies of a scene (variant sections) don't steal individual lines
    counts = {}
    for j in path:
        if j is not None:
            counts[lines[j]['sec']] = counts.get(lines[j]['sec'], 0) + 1
    top = max(counts.values()) if counts else 1
    prior = {s: 15 * c / top for s, c in counts.items()}
    # keep only the sections this video really plays; stray hits into
    # variant copies of a scene become "unmatched" (= lines to insert)
    main = {s for s, c in counts.items() if c >= max(3, 0.1 * top)}
    cands = [[(j, s) for j, s in c if lines[j]['sec'] in main and (s >= 70 or len(units[i]['text']) <= 6)]
             for i, c in enumerate(cands)]
    path = viterbi(cands, lines, prior)
    out = []
    for u, j, c in zip(units, path, cands):
        u = dict(u)
        if j is None:
            u.update(sec=None, idx=None, score=0)
        else:
            u.update(sec=lines[j]['sec'], idx=lines[j]['idx'], score=round(dict(c)[j], 1))
        out.append(u)
    return out


def viterbi(cands, lines, prior):
    seclen = {}
    for l in lines:
        seclen[l['sec']] = max(seclen.get(l['sec'], 0), l['idx'] + 1)
    # Viterbi: state = candidate line index j, or None (unmatched, constant score)
    UNM = 30.0
    prev = {None: (0.0, None)}
    back = []
    for c in cands:
        cur = {}
        options = [(None, UNM)] + [(j, s + prior.get(lines[j]['sec'], 0)) for j, s in c]
        for j, s in options:
            best = None
            for pj, (ps, _) in prev.items():
                trans = 0.0
                if j is not None and pj is not None:
                    a, b = lines[pj], lines[j]
                    if a['sec'] == b['sec'] and 0 < b['idx'] - a['idx'] <= 3:
                        trans = 25 - 5 * (b['idx'] - a['idx'] - 1)
                    elif a['sec'] == b['sec'] and 0 < b['idx'] - a['idx'] <= 12:
                        trans = 0           # skipped a few lines (dash-only, missed)
                    elif a['sec'] == b['sec'] and b['idx'] == a['idx']:
                        trans = -5          # same line again (re-display)
                    elif b['idx'] <= 1 and a['idx'] >= seclen[a['sec']] - 6:
                        trans = 0           # finished a section, next one starts
                    else:
                        trans = -30
                v = ps + s + trans
                if best is None or v > best[0]:
                    best = (v, pj)
            cur[j] = best
        back.append(cur)
        prev = cur
    # backtrack
    j = max(prev, key=lambda k: prev[k][0])
    path = []
    for cur in reversed(back):
        path.append(j)
        j = cur[j][1]
    path.reverse()
    return path


def main():
    out, scen_dir, chs = sys.argv[1], sys.argv[2], [int(c) for c in sys.argv[3].split(',')]
    lines = load_lines(scen_dir, chs)
    res = {}
    for f in sys.argv[4:]:
        name = os.path.splitext(os.path.basename(f))[0]
        res[name] = align(json.load(open(f, encoding='utf-8')), lines)
        m = sum(1 for u in res[name] if u['sec'] is not None)
        print(f'{name}: {m}/{len(res[name])} units matched', flush=True)
    json.dump(res, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
