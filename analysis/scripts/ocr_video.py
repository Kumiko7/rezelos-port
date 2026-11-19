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

FFMPEG = r'C:\D\Programs\mpv\ffmpeg.exe'
X0, X1, H = 552, 1366, 1080          # game panel in the 1920x1080 recording
W = X1 - X0
UI = (0, 960, 300, 1080)             # LOG/AUTO/SPEED buttons, panel coords
UI_BAR = 985                         # button labels below this anywhere (later versions add SKIP and move
                                     # SPEED right; MENU sits bottom right); clip subtitles end above ~975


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
    p = subprocess.Popen([FFMPEG, '-v', 'error', '-i', video, '-vf', f'fps={fps},crop={W}:{H}:{X0}:0',
                          '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-'], stdout=subprocess.PIPE)
    thumbs, n, t0 = [], 0, time.time()
    with open(os.path.join(out_dir, name + '.jsonl'), 'w', encoding='utf-8') as out:
        while True:
            buf = p.stdout.read(W * H * 3)
            if len(buf) < W * H * 3:
                break
            img = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
            lines = []
            for l in cached.run(img):
                if not l['text'] or not l['chars']:
                    continue
                bx = [c['bbox'] for c in l['chars']]
                box = [min(b[0] for b in bx), min(b[1] for b in bx), max(b[2] for b in bx), max(b[3] for b in bx)]
                if in_ui(box):
                    continue
                conf = float(np.mean([c['conf'] for c in l['chars']]))
                lines.append({'text': l['text'], 'box': box, 'conf': round(conf, 3)})
            out.write(json.dumps({'t': round(n / fps, 3), 'lines': lines}, ensure_ascii=False) + '\n')
            thumbs.append(cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (48, 48), interpolation=cv2.INTER_AREA))
            n += 1
            if n % 600 == 0:
                print(f'{name}: {n / fps / 60:.1f} min done, {n / (time.time() - t0):.1f} samples/s', flush=True)
    np.save(os.path.join(out_dir, name + '.thumbs.npy'), np.array(thumbs))
    print(f'{name}: {n} samples', flush=True)


if __name__ == '__main__':
    main()
