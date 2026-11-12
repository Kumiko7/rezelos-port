"""Contact sheet of a recording around a choice: the game panel (x=552, 814 px wide) at the given offsets.

usage: choice_sheet.py <video> <t> <out.png> [offsets s, comma separated, default 0.5,2,4,6,8,10] [--cols N]
The recordings are archive/recordings/<video>.mp4 (30 fps panels). Frames are cropped to the panel's upper
two thirds (the points bar sits at the top, the +N cells and portraits below it) and scaled to 0.5.
"""
import os, sys
import cv2
import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
PANEL_X, PW = 552, 814


def sheet(video, t, offsets, out, cols=3, rows=(0, 760), scale=0.5):
    cap = cv2.VideoCapture(os.path.join(ROOT, 'archive', 'recordings', video + '.mp4'))
    tiles = []
    for dt in offsets:
        cap.set(cv2.CAP_PROP_POS_MSEC, (t + dt) * 1000)
        ok, im = cap.read()
        if not ok:
            im = np.zeros((rows[1] - rows[0], PW, 3), np.uint8)
        else:
            im = im[rows[0]:rows[1], PANEL_X:PANEL_X + PW].copy()
        im = cv2.resize(im, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        cv2.putText(im, f'{video[:10]} {t + dt:.1f}s (+{dt})', (4, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1)
        tiles.append(im)
    while len(tiles) % cols:
        tiles.append(np.zeros_like(tiles[0]))
    grid = np.vstack([np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)])
    cv2.imwrite(out, grid)
    return out


if __name__ == '__main__':
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    cols = int(sys.argv[sys.argv.index('--cols') + 1]) if '--cols' in sys.argv else 3
    if '--cols' in sys.argv:
        a.remove(sys.argv[sys.argv.index('--cols') + 1])
    offs = [float(x) for x in a[3].split(',')] if len(a) > 3 else [0.5, 2, 4, 6, 8, 10]
    print(sheet(a[0], float(a[1]), offs, a[2], cols))
