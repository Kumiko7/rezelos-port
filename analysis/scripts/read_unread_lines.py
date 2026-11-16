"""Read the bodies of the lines find_unread_lines.py found (speaker tab read, body not: ――。 …… ――ッ！).

The body row is binarised (ink = darker than the bubble's median by 60) and cut into connected components. In the
normalised recordings the first row starts at crop x = 33 (panel x 183) and one full-width cell is 22.5 px (measured on
published lines: "――" is one 45 x 2 bar, "……" six 4 x 4 dots over 2 cells). Then
  bar  (h <= 4, w >= 15, mid-row)   -> "―" x round(w / 22.5)
  dots (<= 5 x 5, mid-row)          -> "…" x round(n / 3)
  the rest (the tail: っ！ え？ 徽章)  -> meikiocr on the body with the bars and dots painted out, x2; if it reads nothing, a rule for the common
                                       punctuation (！ ？ 。) from the component shapes, else "?" (unread)
The frame is taken just before the run ends, when the typing is over. A second row or ink past cell 16 gives no reading.

usage: read_unread_lines.py                 read archive/detect/unread_lines.json in place (adds 'text', 'how')
       read_unread_lines.py --validate      run the same reader on published lines of this shape and score it
"""
import glob, json, os, re, sys
import cv2
import numpy as np
import onnxruntime

onnxruntime.preload_dlls()
from meikiocr import MeikiOCR  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from segment_ocr import norm, split_name  # noqa: E402

PANEL_X = 552
CROP = (135, 225, 150, 660)        # y0, y1, x0, x1 in the panel
X0, PITCH = 33, 22.5               # first cell and cell width, crop coordinates
ROW = (25, 60)                     # first text row (component centre y), crop coordinates
ROW2 = (62, 90)
MID = (38, 47)                     # centre y of bars and ellipsis dots
_ocr = None


def frame(video, t):
    cap = cv2.VideoCapture(f'archive/recordings/{video}.mp4')
    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
    ok, f = cap.read()
    return f if ok else None


def components(img):
    y0, y1, x0, x1 = CROP
    g = cv2.cvtColor(img[y0:y1, PANEL_X + x0:PANEL_X + x1], cv2.COLOR_BGR2GRAY).astype(np.float32)
    ink = (g < np.median(g) - 60).astype(np.uint8)
    n, _, st, _ = cv2.connectedComponentsWithStats(ink, 8)
    out = []
    for x, y, w, h, a in (st[i] for i in range(1, n)):
        if a < 3 or x < X0 - 8 or x > 470:
            continue                          # the icons at the bubble's left and right
        out.append((int(x), int(y), int(w), int(h), y + h / 2))
    return sorted(out)


def ocr_lines(img):
    global _ocr
    _ocr = _ocr or MeikiOCR()
    res = _ocr.run_ocr(img)
    return res if isinstance(res, list) else []


def tail_ocr(img, comps):
    """meikiocr on the body crop with the leading bars and dots (comps) painted over in the bubble's grey, x2 (on the tail
    alone it reads nothing, with the bars left in it drops a dash). A bar inside the tail is a long vowel (どーも) and stays."""
    y0, y1, x0, x1 = CROP
    body = img[y0:y1, PANEL_X + x0:PANEL_X + x1].copy()
    grey = int(np.median(cv2.cvtColor(body, cv2.COLOR_BGR2GRAY)))
    for c in comps:
        if is_bar(c) or is_dot(c):
            body[max(0, c[1] - 2):c[1] + c[3] + 2, max(0, c[0] - 2):c[0] + c[2] + 2] = grey
    big = cv2.copyMakeBorder(cv2.resize(body, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC), 40, 40, 40, 40,
                             cv2.BORDER_REPLICATE)
    return ''.join(r.get('text') or '' for r in ocr_lines(big))


def punct(cell):
    """The common one-cell tails from their components (crop coordinates)."""
    tall = [c for c in cell if c[3] >= 12 and c[2] <= 5]
    dot_low = [c for c in cell if c[2] <= 5 and c[3] <= 4 and c[4] > MID[1]]
    ring = [c for c in cell if 7 <= c[2] <= 12 and 7 <= c[3] <= 12 and c[4] > MID[1]]
    hook = [c for c in cell if c[2] >= 12 and c[3] >= 12]
    if len(tall) == 1 and len(dot_low) == 1 and len(cell) == 2:
        return '！'
    if len(hook) == 1 and len(dot_low) == 1 and len(cell) == 2:
        return '？'
    if len(ring) == 1 and len(cell) == 1:
        return '。'
    return None


SMALL = dict(zip('つツあいうえおアイウエオやゆよャュョ', 'っッぁぃぅぇぉァィゥェォゃゅょャュョ'))


def small_kana(text, rest):
    """meikiocr reads small っ / ッ / ぁ as the full-size kana. Full-width glyphs take one cell each, so the k-th character of
    the tail sits in the k-th cell from the tail's first: a kana whose cell's ink is at most 15 px tall and starts below the
    row's top + 4 is the small one (っ in くっ is 14 px from y 39, full あ 21 px from 33)."""
    if not rest:
        return text
    cells = {}
    for c in rest:
        cells.setdefault(cell_of(c), []).append(c)
    first, top = min(cells), min(c[1] for c in rest)
    out = []
    for k, ch in enumerate(text):
        cc = cells.get(first + k)
        if ch in SMALL and cc:
            y0, y1 = min(c[1] for c in cc), max(c[1] + c[3] for c in cc)
            if y1 - y0 <= 15 and y0 >= top + 4:
                ch = SMALL[ch]
        out.append(ch)
    return ''.join(out)


def is_bar(c):
    return c[3] <= 4 and c[2] >= 15 and MID[0] <= c[4] <= MID[1]


def is_dot(c):
    return c[2] <= 5 and c[3] <= 5 and MID[0] <= c[4] <= MID[1]


def cell_of(c):
    return int((c[0] + c[2] / 2 - X0) // PITCH)


def read(img):
    comps = components(img)
    if not comps:
        return '', 'empty'
    if any(ROW2[0] <= c[4] <= ROW2[1] and c[3] >= 6 for c in comps):
        return None, 'two rows'
    row = [c for c in comps if ROW[0] <= c[4] <= ROW[1]]
    if any(cell_of(c) > 16 for c in row):
        return None, 'long'
    text, i, how = '', 0, []
    while i < len(row):
        c = row[i]
        if is_bar(c):
            n = max(1, round(c[2] / PITCH))
            text += '―' * n
            how.append(f'bar{n}')
            i += 1
            continue
        if is_dot(c):
            j = i
            while j < len(row) and is_dot(row[j]):
                j += 1
            n = max(1, round((j - i) / 3))
            text += '…' * n
            how.append(f'dots{j - i}')
            i = j
            continue
        rest = row[i:]
        t = tail_ocr(img, row[:i]).replace('!', '！').replace('?', '？')
        t = re.sub(r'^[―ー—\-…・.]+', '', t)
        t = small_kana(t, rest)
        cells = {}
        for r in rest:
            cells.setdefault(cell_of(r), []).append(r)
        ps = [punct(v) for _, v in sorted(cells.items())]
        if all(ps):
            # every tail cell is ！ ？ or 。 by shape: the OCR reads a lone 。 as C or 0
            t = ''.join(ps)
            how.append('punct')
        elif t:
            # trailing ellipsis dots after the tail (え……, うぅ……): counted, the OCR gives …. or ..
            k = len(rest)
            while k and is_dot(rest[k - 1]):
                k -= 1
            if k < len(rest):
                t = re.sub(r'[…・.．]+$', '', t) + '…' * max(1, round((len(rest) - k) / 3))
            how.append('ocr')
        else:
            return text + '?', '+'.join(how + ['unread tail'])
        text += t
        break
    return text, '+'.join(how)


def last_full_sample(video, t, tail):
    """The last OCR sample near a sighting whose body reads as the line's tail (the line is fully typed and still up)."""
    path = f'archive/ocr_raw/{video}.jsonl'
    if not os.path.exists(path):
        return None
    best = None
    for row in map(json.loads, open(path, encoding='utf-8')):
        if row['t'] < t - 1 or row['t'] > t + 6:
            continue
        _, body, _ = split_name(row['lines'])
        if re.sub(r'[―ー—\-…・.]', '', norm(''.join(l['text'] for l in body))) == tail:
            best = row['t']
    return best


def validate():
    """Published one-row lines that start with ― or … and have a tail the line OCR read (the OCR samples give the frame)."""
    ok = bad = 0
    for f in sorted(glob.glob('archive/rebuild/annotated/ch001_s*.json')):
        if f.endswith('.videos.json'):
            continue
        for l in json.load(open(f, encoding='utf-8')):
            m = (l.get('msg_text') or '').replace(' ', '')
            if '\n' in m or not re.match(r'^[―…]+.{1,3}$', m):
                continue
            tail = re.sub(r'[―ー—\-…・.]', '', norm(m))
            s = l['_src']
            for c in [s] + [c for c in s.get('copies') or [] if isinstance(c, dict)]:
                if not c.get('video') or c.get('t') is None:
                    continue
                t = last_full_sample(c['video'], c['t'], tail)
                img = frame(c['video'], t) if t is not None else None
                if img is None:
                    continue
                got, how = read(img)
                good = got == m
                ok += good
                bad += not good
                if not good:
                    print(f'{m!r:14} read {got!r:14} {how:26} {c["video"]} {t:.1f}')
    print(f'validate: {ok} right, {bad} wrong')


def main():
    if '--validate' in sys.argv:
        return validate()
    path = 'archive/detect/unread_lines.json'
    d = json.load(open(path, encoding='utf-8'))
    hows = {}
    for r in d['runs']:
        if not r['bubble']:
            continue
        img = frame(r['video'], max(r['start'], r['end'] - 0.1))
        r['text'], r['how'] = read(img) if img is not None else (None, 'no frame')
        k = re.sub(r'\d+', '', r['how'])
        hows[k] = hows.get(k, 0) + 1
    d['meta']['read_how'] = dict(sorted(hows.items(), key=lambda x: -x[1]))
    json.dump(d, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps(d['meta']['read_how'], ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
