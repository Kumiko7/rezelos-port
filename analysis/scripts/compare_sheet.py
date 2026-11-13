"""Contact sheet of a partial comparison report (viewer ?compare=<section>:<from>-<to>):
each line's viewer frame next to the recording's, with its scene / bubble scores.

usage: compare_sheet.py <report.json> <out.png> [columns]
"""
import base64, io, json, sys
from PIL import Image, ImageDraw

COLS = int(sys.argv[3]) if len(sys.argv) > 3 else 6


def main():
    r = json.load(open(sys.argv[1], encoding='utf-8'))
    rows = [x for x in r['rows'] if x.get('thumbs')]
    tw, th = Image.open(io.BytesIO(base64.b64decode(rows[0]['thumbs'][0].split(',', 1)[1]))).size
    cw, ch = 2 * tw + 6, th + 16
    sheet = Image.new('RGB', (COLS * cw, ((len(rows) + COLS - 1) // COLS) * ch), (40, 40, 40))
    d = ImageDraw.Draw(sheet)
    for i, x in enumerate(rows):
        ox, oy = (i % COLS) * cw, (i // COLS) * ch
        for j, t in enumerate(x['thumbs']):
            im = Image.open(io.BytesIO(base64.b64decode(t.split(',', 1)[1])))
            sheet.paste(im, (ox + j * tw, oy + 16))
        c = x['checks']
        # (a merged report names each line's section and keeps the recording; row.fit: scene on the part both views hold, at framing 1 / zoomed)
        fit = x.get('fit') or {}
        d.text((ox + 2, oy + 2), f"{x.get('section', '')}:{x['id']} sc {c.get('scene', {}).get('value')} bu {c.get('bubble', {}).get('value')}"
               + (f" fit z{max(fit, key=fit.get)}:{max(fit.values())}" if fit else '') + f" {(x.get('ref') or {}).get('video', '')[:5]}", fill=(255, 255, 255))
    sheet.save(sys.argv[2])


if __name__ == '__main__':
    main()
