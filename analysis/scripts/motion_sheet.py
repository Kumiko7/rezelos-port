"""Contact sheet of motion decisions (viewer motion_run.js &sheet=, 2026-11-18): per line, at each moment, the recording
next to the decided motion and the runner-up of another class, rendered as detection renders them.

usage: motion_sheet.py <sheet output.json> <out.png> [columns] [scale]
"""
import base64, io, json, sys
from PIL import Image, ImageDraw, ImageFont

COLS = int(sys.argv[3]) if len(sys.argv) > 3 else 2
SCALE = float(sys.argv[4]) if len(sys.argv) > 4 else 1.5


def img(u):
    return Image.open(io.BytesIO(base64.b64decode(u.split(',', 1)[1]))).convert('RGB')


def main():
    E = json.load(open(sys.argv[1], encoding='utf-8'))['entries']
    tw, th = img(E[0]['imgs'][0][0]).size
    tw, th = int(tw * SCALE), int(th * SCALE)
    try:
        font = ImageFont.truetype('C:/Windows/Fonts/meiryo.ttc', 14)
    except OSError:
        font = ImageFont.load_default()
    head, gap = 40, 10
    cw = 2 * (3 * tw) + gap * 3                  # two moments x (recording, pick, runner-up)
    ch = head + th + 18
    rows = (len(E) + COLS - 1) // COLS
    sheet = Image.new('RGB', (COLS * cw, rows * ch), (30, 30, 30))
    d = ImageDraw.Draw(sheet)
    for i, e in enumerate(E):
        ox, oy = (i % COLS) * cw, (i // COLS) * ch
        p, s = e['picks'], e['scores']
        d.text((ox + 4, oy + 2), f"{e['file'].replace('.json', '')}:{e['sid']}  {e['video'][:14]} t={e['t']}  {e['card']}  {e['how']}  lead {e['lead']}", fill=(255, 255, 255), font=font)
        d.text((ox + 4, oy + 20), f"pick {p[0].replace('act_', '')} {s[0]}   runner-up {p[1].replace('act_', '')} {s[1]}", fill=(255, 220, 120), font=font)
        for j, row in enumerate(e['imgs']):
            bx = ox + j * (3 * tw + gap)
            for k, u in enumerate(row):
                if u:
                    sheet.paste(img(u).resize((tw, th), Image.LANCZOS), (bx + k * tw, oy + head))
            for k, lab in enumerate(('recording', 'pick', 'runner-up')):
                d.text((bx + k * tw + 3, oy + head + th + 2), f"{lab} g{e['g'][j]:.1f}", fill=(170, 170, 170), font=font)
    sheet.save(sys.argv[2])
    print(f'{len(E)} lines -> {sys.argv[2]} ({sheet.size[0]}x{sheet.size[1]})')


if __name__ == '__main__':
    main()
