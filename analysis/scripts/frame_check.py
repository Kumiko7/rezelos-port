"""Which recording frame the browser shows at a seek time, and how close the frame store comes to it (F4).

  frame_check.py list <cards_a.json> <cards_b.json> <out.txt> [N]   moments to check: lines whose picks differ
                                                                     between two detection runs, plus N others
  frame_check.py score <out.txt>                                     after viewer/tools/frame_check.mjs <out.txt>

score: for each moment, the browser's frame (archive/snaps/fc_<k>.png) against ffmpeg's decoded frames i-1, i, i+1
(i = floor(t * fps), the store's rule; ffmpeg converts BT.709 limited range as the browser does) and against the
stored JPEG: which index matches best, and the mean absolute difference in grey levels.
"""
import json, math, os, random, subprocess, sys
import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from frame_store import STORE, RECORDINGS, frame_index, probe   # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
SNAPS = os.path.join(ROOT, 'archive', 'snaps')


def ffmpeg_frame(video, i, fps):
    """Frame number i of the recording, panel crop, RGB via the same colour path as frame_store (but lossless)."""
    t0 = max(0.0, (i - 30) / fps)
    r = subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-ss', f'{t0:.4f}', '-i', os.path.join(RECORDINGS, video + '.mp4'),
                        '-vf', f"select='gte(n\\,0)',crop=814:1080:552:0,scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgb24",
                        '-frames:v', '61', '-f', 'rawvideo', '-'], capture_output=True, check=True)
    frames = np.frombuffer(r.stdout, np.uint8).reshape(-1, 1080, 814, 3)
    # -ss before -i seeks to the keyframe and decodes forward; the output starts at the frame at t0
    start = round(t0 * fps)
    return {start + k: frames[k] for k in range(len(frames))}


def stored(video, i):
    ix = json.load(open(os.path.join(STORE, video + '.json'), encoding='utf-8'))
    hit = ix['frames'].get(str(i))
    if not hit:
        return None
    with open(os.path.join(STORE, video + '.pack'), 'rb') as f:
        f.seek(hit[0])
        b = f.read(hit[1])
    return cv2.cvtColor(cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)


def main():
    if sys.argv[1] == 'list':
        a, b = (json.load(open(p, encoding='utf-8')) for p in sys.argv[2:4])
        n_other = int(sys.argv[5]) if len(sys.argv) > 5 else 20
        ann = {}
        diff, same = [], []
        for f in sorted(set(a) & set(b)):
            vid = {x['scenario_id']: (x.get('_src') or {}).get('video') for x in
                   json.load(open(os.path.join(ROOT, 'archive', 'rebuild', 'annotated', f), encoding='utf-8'))}
            bb = {round(r['t'], 2): r for r in b[f] if r.get('t') is not None}
            for r in a[f]:
                s = bb.get(round(r['t'], 2)) if r.get('t') is not None else None
                if not s or not vid.get(r['scenario_id']):
                    continue
                key = f"{vid[r['scenario_id']]}|{r['t'] + 1.0:.3f}"
                (diff if (r.get('card'), r.get('motion')) != (s.get('card'), s.get('motion')) else same).append(key)
        random.seed(0)
        keys = diff + random.sample(same, min(n_other, len(same)))
        keys.sort()
        open(sys.argv[4], 'w', encoding='utf-8').write('\n'.join(keys) + '\n')
        print(f'{len(diff)} differing + {len(keys) - len(diff)} others -> {sys.argv[4]}')
        return
    keys = [l.split('|') for l in open(sys.argv[2], encoding='utf-8').read().split('\n') if l]
    fps_of = {}
    best_at = {}
    rows = []
    for k, (video, t) in enumerate(keys):
        t = float(t)
        fps = fps_of.setdefault(video, probe(os.path.join(RECORDINGS, video + '.mp4'))[0])
        shown = cv2.cvtColor(cv2.imread(os.path.join(SNAPS, f'fc_{k}.png')), cv2.COLOR_BGR2RGB).astype(np.float32)
        i = frame_index(t, fps)
        dec = ffmpeg_frame(video, i, fps)
        d = {o: float(np.abs(dec[i + o].astype(np.float32) - shown).mean()) for o in (-1, 0, 1) if i + o in dec}
        best = min(d, key=d.get)
        best_at[best] = best_at.get(best, 0) + 1
        st = stored(video, i)
        ds = float(np.abs(st.astype(np.float32) - shown).mean()) if st is not None else None
        rows.append((video, t, best, d, ds))
    for video, t, best, d, ds in rows:
        print(f'{video} {t:9.3f}  best {best:+d}  ' + '  '.join(f'{o:+d}:{v:5.2f}' for o, v in sorted(d.items()))
              + (f'  store:{ds:5.2f}' if ds is not None else '  store: -'))
    print('best offset from floor(t*fps):', best_at)
    print('mean |store - shown|:', np.mean([r[4] for r in rows if r[4] is not None]).round(2),
          ' mean |ffmpeg best - shown|:', np.mean([r[3][r[2]] for r in rows]).round(2))


if __name__ == '__main__':
    main()
