"""Helpers for a chapter's manual pass (x4-chapter-pipeline.md, "What stays manual"), 2026-11-29.

Written from chapter 4's pass, where these were the steps that took the time: reading what a recording shows between
two lines, cutting frame sheets for a list of lines, and deciding the review items in bulk.

usage:
  manual_pass.py units <video> <t0> <t1>          the OCR reading units in a span: start-end, speaker tab, text. The
                                                  cheapest view of what a recording plays (a dead end's reload, a lost
                                                  line, a battle, a Complete screen), no frames needed
  manual_pass.py ends <N>                         every dead end of chapter N with its lines around it and the units of
                                                  the recording from the line to the next line it plays
  manual_pass.py sheet <out.png> <item> ...       one frame per item, tiled (DT=1.0 s after t, COLS=8, SCALE=0.3);
                                                  an item is "label|video|t", "<section>:<id>" or "<section>:<a>-<b>",
                                                  or @file with one item per line
  manual_pass.py fog <N> [out.png]                the chapter's fog labels with no decision, two lines either side
  manual_pass.py unmatched <N> [out.png]          the cards the matchers never ran on (states_report.txt), one frame each
  manual_pass.py junk <N>                         lines that are likely not lines, or carry a junk speaker: battle
                                                  screens (X.0 / X25 badges, WAVE, VICTORY), Complete / flow chart
                                                  screens, empty texts, a speaker on a narration box
  manual_pass.py stack <out.png> <sheet> ...      review sheets (review_lines.py events) stacked, scaled, labelled:
                                                  five sections' quake sheets in one look
  manual_pass.py verdicts <file>                  review_lines.py verdict for each line "<section> <#item> <verdict>
                                                  <note...>" (# optional); prints each result

Frames come from the recordings (review_lines.grab: one ffmpeg seek each, cached under archive/review/frames/).
"""
import collections, glob, json, os, re, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # python -I leaves the script's folder out
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
ANN = os.path.join(ROOT, 'archive', 'rebuild', 'annotated')
UNITS = os.path.join(ROOT, 'archive', 'ocr_units')
GRABS = os.path.join(ROOT, 'archive', 'review', 'frames', 'manual')
PY = [os.path.join(ROOT, '.venv', 'Scripts', 'python.exe'), '-I', '-X', 'utf8']
JP = re.compile(r'[\u3040-\u30ff\u3400-\u9fff]')


def sec_file(s):
    s = str(s)
    return s if s.endswith('.json') else ('ch000_s1.json' if s in ('0', '1') else f'ch{int(s) // 1000:03d}_s{s}.json')


def lines_of(sec):
    return json.load(open(os.path.join(ANN, sec_file(sec)), encoding='utf-8'))


def units(video, t0, t1):
    p = os.path.join(UNITS, video + '.json')
    return [u for u in json.load(open(p, encoding='utf-8')) if t0 <= u['start'] <= t1] if os.path.exists(p) else []


def show_units(video, t0, t1, out=print):
    for u in units(video, t0, t1):
        out(f"  {u['start']:8.2f}-{u['end']:8.2f} {u['name']}: {u['text']!r}")


def line_str(x):
    s = x.get('_src') or {}
    nxt = [t['next_scenario_label'] or t['next_scenario_id'] for b in x.get('branch_list') or []
           for t in (b.get('transition_list') or [])[:1]]
    return (f"{x['scenario_id']:4d} sc {s.get('scene')} {s.get('video')} {s.get('t')} {x['msg_character']}: "
            f"{x['msg_text'][:40]!r} | cast {x['character']!r} -> {nxt}")


def cmd_ends(n):
    secs = sorted(int(re.search(r'_s(\d+)\.json$', p)[1]) for p in glob.glob(os.path.join(ANN, f'ch{n:03d}_s*[0-9].json')))
    r = subprocess.run(PY + [os.path.join(ROOT, 'analysis', 'scripts', 'find_dead_ends.py'), '--sections',
                             ','.join(map(str, secs))], capture_output=True, text=True, encoding='utf-8')
    for row in r.stdout.splitlines():
        m = re.match(r'(\d+):(\d+) .* gap ', row)
        print(row)
        if not m:
            continue
        L = {x['scenario_id']: x for x in lines_of(m[1])}
        x = L[int(m[2])]
        s = x['_src']
        for i in range(int(m[2]) - 3, int(m[2]) + 2):
            if i in L:
                print('   ', line_str(L[i]))
        if s.get('video'):
            later = sorted(y['_src']['t'] for y in L.values() if (y.get('_src') or {}).get('video') == s['video']
                           and y['_src'].get('t') and y['_src']['t'] > s['t'])
            show_units(s['video'], s['t'], (later[0] if later else s['t'] + 30) + 2, out=lambda t: print('   ' + t))


def items_of(args):
    out = []
    for a in args:
        if a.startswith('@'):
            out += items_of([l.strip() for l in open(a[1:], encoding='utf-8') if l.strip()])
        elif '|' in a:
            lab, v, t = a.split('|')
            out.append((lab, v, float(t)))
        else:
            sec, ids = a.split(':')
            a0, a1 = (ids.split('-') + [ids])[:2]
            for x in lines_of(sec):
                s = x.get('_src') or {}
                if int(a0) <= x['scenario_id'] <= int(a1) and s.get('video'):
                    out.append((f"{sec}:{x['scenario_id']}", s['video'], float(s['t'])))
    return out


def sheet(out, items):
    import review_lines as rl
    from PIL import Image, ImageDraw, ImageFont
    dt, scale, cols = float(os.environ.get('DT', '1.0')), float(os.environ.get('SCALE', '0.3')), int(os.environ.get('COLS', '8'))
    os.makedirs(GRABS, exist_ok=True)
    font = ImageFont.truetype('C:/Windows/Fonts/meiryo.ttc', 16)
    tiles = []
    for lab, v, t in items:
        p = os.path.join(GRABS, f'{v}_{t + dt:.3f}.png')
        rl.grab(v, t + dt, p)
        im = Image.open(p).convert('RGB') if os.path.exists(p) else Image.new('RGB', (814, 1080))
        im = im.resize((int(im.width * scale), int(im.height * scale)))
        c = Image.new('RGB', (im.width, im.height + 26), 'white')
        c.paste(im, (0, 26))
        ImageDraw.Draw(c).text((3, 3), lab, fill='black', font=font)
        tiles.append(c)
    if not tiles:
        print('nothing to show')
        return
    w, h = tiles[0].size
    S = Image.new('RGB', (w * min(cols, len(tiles)), h * ((len(tiles) + cols - 1) // cols)), 'gray')
    for i, c in enumerate(tiles):
        S.paste(c, ((i % cols) * w, (i // cols) * h))
    S.save(out)
    print(out, len(tiles), 'frames')


def cmd_fog(n, out):
    fog = json.load(open(os.path.join(ROOT, 'archive', 'detect', 'fog.json'), encoding='utf-8'))['lines']
    items = []
    for p in sorted(glob.glob(os.path.join(ANN, f'ch{n:03d}_s*[0-9].json'))):
        L = json.load(open(p, encoding='utf-8'))
        sec = re.search(r'_s(\d+)\.json$', p)[1]
        for i, x in enumerate(L):
            s = x['_src']
            if 'black_fog' in str(s.get('effect', '')) and f"{s.get('video')}|{s.get('t')}" not in fog:
                print(f"{sec}:{x['scenario_id']} {s.get('video')}|{s.get('t')} {x['msg_text'][:30]!r} cast {x['character']!r}")
                for y in L[max(i - 2, 0):i + 3]:
                    ys = y.get('_src') or {}
                    if ys.get('video') and (f"{sec}:{y['scenario_id']}", ys['video'], float(ys['t'])) not in items:
                        items.append((f"{sec}:{y['scenario_id']}" + (' *' if y is x else ''), ys['video'], float(ys['t'])))
    sheet(out, items)


def cmd_unmatched(n, out):
    p = os.path.join(ROOT, 'archive', 'detect', 'batch', 'ch01' if n <= 1 else f'ch{n}', 'states_report.txt')
    text = open(p, encoding='utf-8').read().split('== card the matchers never ran on')[-1]
    items = []
    for row in text.splitlines():
        m = re.match(r'ch\d+_s(\d+)\.json (\d+) .*?(\S+)\|([\d.]+)', row)
        if m:
            print(row)
            items.append((f'{m[1]}:{m[2]}', m[3], float(m[4])))
    sheet(out, items)


BATTLE = re.compile(r'^[Xx]\s?[\d.]+$|^[Xx]\d')
SCREEN = re.compile(r'WAVE|VICTORY|TARGET|Compl|フローチャート|次に進む|プレイ進行')


def cmd_junk(n):
    for p in sorted(glob.glob(os.path.join(ANN, f'ch{n:03d}_s*[0-9].json'))):
        sec = re.search(r'_s(\d+)\.json$', p)[1]
        for x in json.load(open(p, encoding='utf-8')):
            sp, tx, s = x.get('msg_character') or '', x.get('msg_text') or '', x.get('_src') or {}
            why = []
            if BATTLE.search(sp) or BATTLE.search(s.get('data_speaker', '')):
                why.append('battle badge as speaker')
            if SCREEN.search(sp + ' ' + tx):
                why.append('a screen, not a line')
            if not tx.strip() and not x.get('video'):
                why.append('empty text')
            if s.get('data_speaker'):
                why.append(f"speaker cleared ({s['data_speaker']!r})")
            if why:
                print(f"{sec}:{x['scenario_id']} {s.get('video')}|{s.get('t')} {sp!r}: {tx[:30]!r}  <- {', '.join(why)}")


def cmd_stack(out, paths):
    from PIL import Image, ImageDraw, ImageFont
    font, sc, ims = ImageFont.truetype('C:/Windows/Fonts/meiryo.ttc', 16), 0.55, []
    for p in paths:
        im = Image.open(p).convert('RGB')
        im = im.resize((int(im.width * sc), int(im.height * sc)))
        c = Image.new('RGB', (im.width, im.height + 24), 'yellow')
        c.paste(im, (0, 24))
        ImageDraw.Draw(c).text((4, 2), os.path.relpath(p, ROOT), fill='black', font=font)
        ims.append(c)
    S = Image.new('RGB', (max(i.width for i in ims), sum(i.height for i in ims)), 'gray')
    y = 0
    for i in ims:
        S.paste(i, (0, y))
        y += i.height
    S.save(out)
    print(out, S.size)


def cmd_verdicts(path):
    for row in open(path, encoding='utf-8'):
        f = row.split(None, 3)
        if len(f) < 3 or row.lstrip().startswith('//'):
            continue
        sec, item, verdict, note = f[0], '#' + f[1].lstrip('#'), f[2].replace('title_transition', 'title transition'), (f[3].strip() if len(f) > 3 else '')
        r = subprocess.run(PY + [os.path.join(ROOT, 'analysis', 'scripts', 'review_lines.py'), 'verdict', sec, item,
                                 verdict, note], capture_output=True, text=True, encoding='utf-8')
        print(sec, (r.stdout.strip().splitlines() or [r.stderr.strip()[-200:]])[-1])


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return
    c = a[0]
    if c == 'units':
        show_units(a[1], float(a[2]), float(a[3]))
    elif c == 'ends':
        cmd_ends(int(a[1]))
    elif c == 'sheet':
        sheet(a[1], items_of(a[2:]))
    elif c == 'fog':
        cmd_fog(int(a[1]), a[2] if len(a) > 2 else os.path.join(GRABS, f'fog_ch{a[1]}.png'))
    elif c == 'unmatched':
        cmd_unmatched(int(a[1]), a[2] if len(a) > 2 else os.path.join(GRABS, f'unmatched_ch{a[1]}.png'))
    elif c == 'junk':
        cmd_junk(int(a[1]))
    elif c == 'stack':
        cmd_stack(a[1], a[2:])
    elif c == 'verdicts':
        cmd_verdicts(a[1])
    else:
        print(__doc__)


if __name__ == '__main__':
    main()
