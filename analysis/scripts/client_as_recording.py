"""Turn a real-client capture into a recording in the pipeline's geometry (S4, 2026-11-15).

client_capture.py leaves variable-frame-rate 1080x1920 chunks (the 1080x1440 picture in the top rows) that overlap;
client_frames joins them on one clock. This writes archive/recordings/cl_<name>.mp4: 30 fps, the picture scaled to the 814x1080 panel at x=552
of a 1920x1080 frame (as normalize_recording.py does for straightbet), each output frame showing the latest client frame
at or before its time (gaps hold the last frame). Time 0 = capture start, the same clock as lines.json, so the line
starts found there are the `_src.t` of this recording.

usage: client_as_recording.py <capture name>
"""
import json, os, subprocess, sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client_frames  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
CAPS = os.path.join(ROOT, 'archive', 'client_caps')
PANEL_X, PW, PH, FPS = 552, 814, 1080, 30


def main():
    name = sys.argv[1]
    cap_dir = os.path.join(CAPS, name)
    meta = client_frames.load_meta(cap_dir)
    out = os.path.join(ROOT, 'archive', 'recordings', f'cl_{name}.mp4')
    ff = subprocess.Popen(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', '1920x1080',
                           '-r', str(FPS), '-i', '-', '-c:v', 'libx264', '-preset', 'medium', '-crf', '18',
                           '-pix_fmt', 'yuv420p', out], stdin=subprocess.PIPE)
    canvas = np.zeros((PH, 1920, 3), np.uint8)
    k, n = 0, 0
    for t, fr in client_frames.frames(cap_dir, meta):
        while k / FPS < t:                            # frames before this client frame show the previous one
            ff.stdin.write(canvas.tobytes())
            k += 1
        canvas[:, PANEL_X:PANEL_X + PW] = cv2.resize(fr[:1440], (PW, PH), interpolation=cv2.INTER_AREA)
        n += 1
    ff.stdin.write(canvas.tobytes())
    ff.stdin.close()
    ff.wait()
    print(f'wrote {out}: {k + 1} frames ({(k + 1) / FPS:.1f} s) from {n} client frames')


if __name__ == '__main__':
    main()
