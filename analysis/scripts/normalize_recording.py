"""Bring a recording from another source into the geometry the pipeline expects.

The original recordings (archive/recordings/0N_*.mp4) show the 3:4 game screen as an
814x1080 panel at x=552 of a 1920x1080 frame; OCR, background and card detection,
clip matching and the viewer's comparison all assume that. Other sources (e.g. the
straightbet8095 uploads: the game screen alone, 1080x1440 at 60 fps) are scaled and
padded into the same frame at 30 fps, so every tool works on them unchanged.

Output: archive/recordings/<prefix><id>.mp4 (prefix 'sb_' for straightbet8095).
Recordings from such sources advance lines by tapping, not on auto, so their line
timing is not comparable with the viewer's (compare.js skips timing for them).

usage: normalize_recording.py <prefix> <video>...
"""
import os, subprocess, sys

ARCHIVE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive')
PANEL_X, PW, PH = 552, 814, 1080


def main():
    prefix, videos = sys.argv[1], sys.argv[2:]
    for v in videos:
        out = os.path.join(ARCHIVE, 'recordings', prefix + os.path.splitext(os.path.basename(v))[0] + '.mp4')
        if os.path.exists(out):
            print('exists', out)
            continue
        vf = f'fps=30,scale={PW}:{PH}:flags=lanczos,pad=1920:{PH}:{PANEL_X}:0:black'
        subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-i', v, '-vf', vf, '-c:v', 'libx264', '-preset', 'medium',
                        '-crf', '18', '-pix_fmt', 'yuv420p', '-c:a', 'copy', out], check=True)
        print('wrote', out)


if __name__ == '__main__':
    main()
