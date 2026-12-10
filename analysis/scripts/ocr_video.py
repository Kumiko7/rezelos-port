"""OCR a gameplay recording, sample by sample.

Crops the portrait game panel, samples at FPS, runs meikiocr on each sample and
writes one JSON line per sample:
  {"t": seconds, "lines": [{"text", "box": [x0,y0,x1,y1], "conf"}...]}
plus <name>.thumbs.npy: a 48x48 grayscale thumbnail per sample (for matching
anime clips later). UI buttons (LOG/AUTO/SPEED bottom-left, the bottom button bar) are dropped.

Line cache (2026-11-19): a text line whose detected box is the same as in the previous sample and whose pixels differ
by at most --cache (max abs difference, default 6) reuses that sample's recognition. Detection still runs on every
sample. On three straightbet recordings it changed no segmented unit (38/11/73 samples differ at all, 6-9 by text);
at 12 one unit changed. -1 turns it off (the output is then the pre-cache output exactly).
--by NAME only labels the process (batch.sh tells its own OCR apart from other GPU jobs by it).

usage: ocr_video.py <video> <out_dir> [fps] [--cache T] [--by NAME]
"""
import argparse, json, os, subprocess, sys, time
import numpy as np, cv2
import onnxruntime
onnxruntime.preload_dlls()
from meikiocr import MeikiOCR

# cuDNN's default exhaustive algo search re-benchmarks every new input shape
# (~400 ms each); recognition batch shapes vary per frame, so use heuristics.
_Session = onnxruntime.InferenceSession


def _session(path, sess_options=None, providers=None, **kw):
    providers = [('CUDAExecutionProvider', {'cudnn_conv_algo_search': 'HEURISTIC'}) if p == 'CUDAExecutionProvider'
                 else p for p in (providers or [])]
    return _Session(path, sess_options=sess_options, providers=providers, **kw)


onnxruntime.InferenceSession = _session

# Recognition batches are 1..max_batch_size crops; every new batch size costs a
# slow first run on CUDA. Pad each batch to the full size so there is one shape.
_rec = MeikiOCR._run_recognition_inference


def _rec_fixed(self, batch, is_vertical):
    n = len(batch)
    if n < self.max_batch_size:
        batch = np.concatenate([batch, np.zeros((self.max_batch_size - n,) + batch.shape[1:], batch.dtype)])
    return [o[:n] for o in _rec(self, batch, is_vertical)]


MeikiOCR._run_recognition_inference = _rec_fixed

import shutil
FFMPEG = os.environ.get('FFMPEG') or shutil.which('ffmpeg') or 'ffmpeg'
X0, X1, H = 552, 1366, 1080          # game panel in the 1920x1080 recording
W = X1 - X0
UI = (0, 960, 300, 1080)             # LOG/AUTO/SPEED buttons, panel coords
UI_BAR = 985                         # button labels below this anywhere (later versions add SKIP and move
                                     # SPEED right; MENU sits bottom right); clip subtitles end above ~975


# the story channel's normalised frames (st_, normalize_recording.py) carry the rows of a choice's reply bubble in the left
# margin: read for REPLY_AFTER s after text was in the option buttons' zone, and put where the 3:4 screen shows them
REPLY = (0, 0, 550, 188)             # margin crop x0, y0, x1, y1
REPLY_AT = (132, 232)                # its place in the panel
OPTION_ZONE = (560, 880)
REPLY_AFTER = 4.0
# the phone draws the option buttons 113 px lower than the 3:4 screen (the rest of the middle where it has it): their rows
# are moved up by 108, which keeps them off a 40 px bin edge segment_ocr.py orders the buttons by (793/686 -> 681/573 on one choice)
OPTION_ROWS, OPTION_LIFT = (650, 850), 108


def as_panel(lines):
    """A story-channel sample's lines where the 3:4 screen has them; the small 既読 tags, read as 既島 and the like, whole."""
    for l in lines:
        if OPTION_ROWS[0] <= l['box'][1] <= OPTION_ROWS[1]:
            l['box'][1] -= OPTION_LIFT
            l['box'][3] -= OPTION_LIFT
            if len(l['text']) <= 3 and l['text'].startswith('既') and l['box'][3] - l['box'][1] <= 18:
                l['text'] = '既読'
    return lines


def in_ui(box):
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return (UI[0] <= cx <= UI[2] and UI[1] <= cy <= UI[3]) or cy >= UI_BAR


class LineCache:
    """meikiocr's run_ocr, with recognition reused for unchanged lines of the previous sample."""

    def __init__(self, ocr, tol):
        self.ocr, self.tol, self.prev = ocr, tol, {}

    def run(self, img):
        if self.tol < 0:
            return self.ocr.run_ocr(img)
        boxes = self.ocr.run_detection(img, 0.5)
        results = [{'text': '', 'chars': [], 'is_vertical': False} for _ in boxes]
        cur, todo_h, todo_v = {}, [], []
        for i, tb in enumerate(boxes):
            x1, y1, x2, y2 = tb['bbox']
            if x2 <= x1 or y2 <= y1:
                continue
            crop, hit = img[y1:y2, x1:x2], self.prev.get((x1, y1, x2, y2))
            if hit is not None and int(np.abs(hit[0].astype(np.int16) - crop).max()) <= self.tol:
                results[i] = hit[1]
                cur[(x1, y1, x2, y2)] = hit
            else:
                (todo_v if y2 - y1 > x2 - x1 else todo_h).append(i)
        if todo_h:
            self.ocr._process_recognition_pipeline(img, boxes, todo_h, results, 0.1, 1.0, False)
        if todo_v:
            self.ocr._process_recognition_pipeline(img, boxes, todo_v, results, 0.1, 1.0, True)
        for i in todo_h + todo_v:
            x1, y1, x2, y2 = boxes[i]['bbox']
            cur[(x1, y1, x2, y2)] = (img[y1:y2, x1:x2].copy(), results[i])
        self.prev = cur
        return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('video'); ap.add_argument('out_dir'); ap.add_argument('fps', nargs='?', type=float, default=6)
    ap.add_argument('--cache', type=int, default=6); ap.add_argument('--by', default='')
    a = ap.parse_args()
    video, out_dir, fps = a.video, a.out_dir, a.fps
    os.makedirs(out_dir, exist_ok=True)
    name = os.path.splitext(os.path.basename(video))[0]
    ocr = MeikiOCR()
    cached = LineCache(ocr, a.cache)
    st = name.startswith('st_')
    cached2, last_option = LineCache(ocr, a.cache), -99.0
    grab, gx = (f'crop={X1}:{H}:0:0', X0) if st else (f'crop={W}:{H}:{X0}:0', 0)
    fw = W + gx
    p = subprocess.Popen([FFMPEG, '-v', 'error', '-i', video, '-vf', f'fps={fps},{grab}',
                          '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-'], stdout=subprocess.PIPE)
    thumbs, n, t0 = [], 0, time.time()
    with open(os.path.join(out_dir, name + '.jsonl'), 'w', encoding='utf-8') as out:
        while True:
            buf = p.stdout.read(fw * H * 3)
            if len(buf) < fw * H * 3:
                break
            whole = np.frombuffer(buf, np.uint8).reshape(H, fw, 3)
            img = whole[:, gx:]

            def read(cache, im, dx=0, dy=0):
                out_ = []
                for l in cache.run(im):
                    if not l['text'] or not l['chars']:
                        continue
                    bx = [c['bbox'] for c in l['chars']]
                    box = [min(b[0] for b in bx) + dx, min(b[1] for b in bx) + dy, max(b[2] for b in bx) + dx, max(b[3] for b in bx) + dy]
                    if in_ui(box):
                        continue
                    conf = float(np.mean([c['conf'] for c in l['chars']]))
                    out_.append({'text': l['text'], 'box': box, 'conf': round(conf, 3)})
                return out_
            lines = read(cached, img)
            if st:
                t = n / fps
                # option buttons: text left and right of the middle at once, or one button while the handle moves
                if any(OPTION_ZONE[0] <= l['box'][1] <= OPTION_ZONE[1] and len(l['text']) >= 2 for l in lines):
                    last_option = t
                if t - last_option <= REPLY_AFTER:
                    x0, y0, x1, y1 = REPLY
                    rep = read(cached2, whole[y0:y1, x0:x1].copy(), *REPLY_AT)
                    if rep:
                        lines = [l for l in lines if not REPLY_AT[1] - 8 <= l['box'][1] <= REPLY_AT[1] + (y1 - y0)] + rep
            if st:
                lines = as_panel(lines)
            out.write(json.dumps({'t': round(n / fps, 3), 'lines': lines}, ensure_ascii=False) + '\n')
            thumbs.append(cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (48, 48), interpolation=cv2.INTER_AREA))
            n += 1
            if n % 600 == 0:
                print(f'{name}: {n / fps / 60:.1f} min done, {n / (time.time() - t0):.1f} samples/s', flush=True)
    np.save(os.path.join(out_dir, name + '.thumbs.npy'), np.array(thumbs))
    print(f'{name}: {n} samples', flush=True)


if __name__ == '__main__':
    main()
