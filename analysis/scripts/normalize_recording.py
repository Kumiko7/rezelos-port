"""Bring a recording from another source into the geometry the pipeline expects.

The original recordings (archive/recordings/0N_*.mp4) show the 3:4 game screen as an
814x1080 panel at x=552 of a 1920x1080 frame; OCR, background and card detection,
clip matching and the viewer's comparison all assume that. Other sources (e.g. the
straightbet8095 uploads: the game screen alone, 1080x1440 at 60 fps) are scaled and
padded into the same frame at 30 fps, so every tool works on them unchanged.

Output: archive/recordings/<prefix><id>.mp4 (prefix 'sb_' for straightbet8095).
Recordings from such sources advance lines by tapping, not on auto, so their line
timing is not comparable with the viewer's (compare.js skips timing for them).

The story channel's phone captures (prefix 'st_', 9:20, 864x1920 or 1080x2400) are laid out for the tall screen, so a
plain scaling does not do. Measured on chapter 4, which both channels show (2026-11-24, docs/notes/x5-story-channel.md):
relative to straightbet's 3:4 screen the phone draws text and characters at one scale, about the middle of the game
area (below the phone's 78/2400 status bar), with the top bar and bubble anchored to the top edge and the buttons to the
bottom corners. The output puts each where the 3:4 screen has it: the middle at straightbet's text/character scale, the
top strip and the two button groups laid over it. What the phone cannot show (the panel's sides, x < 102 and x > 712) is
filled with the edge column. A choice's reply bubble hangs below the top strip, over rows the middle shows elsewhere: those
rows (ST_REPLY) go into the frame's empty left margin, at (0, 0), where ocr_video.py reads them. Backgrounds come out ST_BG (1.0645) larger than straightbet's, anime clips 0.75 of theirs.

usage: normalize_recording.py <prefix> <video>... [--from S] [--secs S] [--out DIR]     (a part of it, for tests)
"""
import argparse, os, subprocess

ARCHIVE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive')
PANEL_X, PW, PH = 552, 814, 1080


# the phone screen at 810x1800, where its unit is straightbet's canvas pixel (1080x1440 = 1440 units high at 0.75)
ST_W, ST_H, ST_BAR = 810, 1800, 58.5            # ... and the height of its status bar
CW, CH = 1080, 1440                             # straightbet's screen
# the aspect (setsar): straightbet's recordings come out with SAR 405:407, which frame_store.py and the browser handle the same;
# straightbet's colours are BT.709 and the tools assume it; the phone captures are BT.601, tagged so
ST_TAGS = ['-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv']
ST_TOP = 310                                    # rows of the top strip: points bar and bubble (panel y 0..232)
ST_REPLY = (730, 250)                           # the rows below the top strip, where a choice's reply bubble comes
ST_LEFT, ST_RIGHT = (520, 136), (180, 176)      # width, height of the button groups: LOG..SPEED, MENU


def st_filter():
    mid = round((ST_BAR + ST_H) / 2 - CH / 2)
    x = (CW - ST_W) // 2
    smear = f'pad={CW}:ih:{x}:0:black,fillborders=left={x}:right={x}:mode=smear'
    lw, lh = ST_LEFT
    rw, rh = ST_RIGHT
    rep_w, rep_h = ST_REPLY
    y1, y2 = CH - rh, CH - lh          # the rows where MENU, then LOG..SPEED begin
    # pieces stacked (overlay converts every frame to alpha and back: 7 times slower)
    return (f'fps=30,scale={ST_W}:{ST_H}:flags=lanczos:out_color_matrix=bt709:out_range=tv,format=yuv444p,split=5[a][b][c][d][e];'
            f'[a]crop={ST_W}:{CH}:0:{mid},{smear},split=3[m1][m2][m3];'
            f'[b]crop={ST_W}:{ST_TOP}:0:{round(ST_BAR)},{smear}[p1];'
            f'[m1]crop={CW}:{y1 - ST_TOP}:0:{ST_TOP}[p2];'
            f'[d]crop={rw}:{rh}:{ST_W - rw}:{ST_H - rh},split=2[r1][r2];[r1]crop={rw}:{y2 - y1}:0:0[r3];[r2]crop={rw}:{lh}:0:{y2 - y1}[r4];'
            f'[m2]crop={CW - rw}:{y2 - y1}:0:{y1}[m4];[m4][r3]hstack[p3];'
            f'[c]crop={lw}:{lh}:0:{ST_H - lh}[l];[m3]crop={CW - lw - rw}:{lh}:{lw}:{y2}[m5];[l][m5][r4]hstack=3[p4];'
            f'[p1][p2][p3][p4]vstack=4,setsar=1,scale={PW}:{PH}:flags=lanczos,setsar=1,pad={1920 - PANEL_X}:{PH}:0:0:black[p];'
            f'[e]crop={rep_w}:{rep_h}:{(ST_W - rep_w) // 2}:{round(ST_BAR) + ST_TOP},'
            f'scale={round(rep_w * PW / CW)}:{round(rep_h * PH / CH)}:flags=lanczos,setsar=1,pad={PANEL_X}:{PH}:0:0:black[r];'
            f'[r][p]hstack,setsar=405/407:max=1000')



# SEGA official YouTube captures (prefix 'sega_', 9:16, 1080x1920, 30 fps, BT.709, AUTO x5):
# Uniform affine match to st_ normalized canvas (SIFT fit: scale=0.7350 -> 794x1412 at (143, 28) inside 1080x1440).
SEGA_W, SEGA_H, SEGA_Y = 794, 1412, 28


def sega_filter():
    x = (CW - SEGA_W) // 2
    return (f'fps=30,scale={SEGA_W}:{SEGA_H}:flags=lanczos:out_color_matrix=bt709:out_range=tv,'
            f'pad={CW}:{CH}:{x}:{SEGA_Y}:black,'
            f'fillborders=left={x}:right={CW - SEGA_W - x}:top={SEGA_Y}:mode=smear,'
            f'setsar=1,scale={PW}:{PH}:flags=lanczos,setsar=1,'
            f'pad=1920:{PH}:{PANEL_X}:0:black,setsar=405/407:max=1000')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('prefix'); ap.add_argument('videos', nargs='+')
    ap.add_argument('--from', dest='start', type=float, default=0); ap.add_argument('--secs', type=float)
    ap.add_argument('--out', default=os.path.join(ARCHIVE, 'recordings'))
    a = ap.parse_args()
    prefix = a.prefix
    cut = (['-ss', str(a.start)] if a.start else []) + (['-t', str(a.secs)] if a.secs else [])
    for v in a.videos:
        base = os.path.splitext(os.path.basename(v))[0]
        out = os.path.join(a.out, (base if base.startswith(prefix) else prefix + base) + '.mp4')
        if os.path.exists(out):
            print('exists', out)
            continue
        vf = (st_filter() if prefix == 'st_' else sega_filter() if prefix == 'sega_' else f'fps=30,scale={PW}:{PH}:flags=lanczos,pad=1920:{PH}:{PANEL_X}:0:black')
        subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', *cut, '-i', v, '-vf', vf, '-c:v', 'libx264', '-preset', 'medium',
                        '-crf', '18', '-pix_fmt', 'yuv420p', *(ST_TAGS if prefix in ('st_', 'sega_') else []), '-c:a', 'copy', out], check=True)
        print('wrote', out)


if __name__ == '__main__':
    main()
