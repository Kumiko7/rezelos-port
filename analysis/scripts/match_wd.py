import os
"""Matcher experiment: wd-eva02-large-tagger-v3 tag probabilities for frames and renders (venv python, onnxruntime).
match_wd.py speed | cards | frames | motions. Writes E:/.../match_test/wd_*.npz (logits, float16, every tag)."""
import json, os, sys, time, numpy as np, cv2
import onnxruntime as ort
try: ort.preload_dlls()
except Exception as e: print('preload', e)
OUT = os.environ.get('MATCH_TEST', 'archive/match_test').rstrip('/\\') + '/'
J = lambda p: json.load(open(p, encoding='utf8'))
H, W = 416, 328
so = ort.SessionOptions()
S = ort.InferenceSession(OUT + 'models/wd_eva02.onnx', so, providers=['CUDAExecutionProvider', 'CPUExecutionProvider'])
inp = S.get_inputs()[0].name
print(S.get_providers(), S.get_inputs()[0].shape, flush=True)
def prep(rgb): return cv2.resize(rgb[56:384], (448, 448), interpolation=cv2.INTER_CUBIC)[..., ::-1].astype(np.float32)
def run(imgs, bs=8):
    out = []
    for i in range(0, len(imgs), bs):
        p = S.run(None, {inp: np.stack([prep(x) for x in imgs[i:i + bs]])})[0]
        out.append(np.log(p.clip(1e-7, 1 - 1e-7) / (1 - p.clip(1e-7, 1 - 1e-7))).astype(np.float16))
    return np.concatenate(out)
def load(name, bg, n):
    fs = [f'archive/detect/md_{name}_{bg}_{k}.bin' for k in range((n + 59) // 60)]
    return np.concatenate([np.fromfile(f, np.uint8) for f in fs]).reshape(n, H, W, 4)
GA = np.load(OUT + 'gains.npz')
def comp(x, b, bg): a = x[..., 3:] / 255.; return (np.clip(x[..., :3] * GA[bg][:, None], 0, 255) * a + b[..., :3] * (1 - a) + .5).astype(np.uint8)
def bgof(b): return np.fromfile(f'archive/detect/md_bg_{b}_0.bin', np.uint8).reshape(H, W, 4)
fr = np.load(OUT + 'frames.npy', mmap_mode='r'); mode = sys.argv[1]
if mode == 'speed':
    run([fr[0]] * 8); t = time.time(); run([fr[k] for k in range(64)]); print('img/s', 64 / (time.time() - t))
if mode == 'frames':
    np.save(OUT + 'wd_frames.npy', run([fr[k] for k in range(len(fr))]))
if mode == 'cards':                       # every model's default pose + up to 4 held acts, on the two main backgrounds
    jobs = [j for j in J('viewer/public/data/md_A.json')]
    for b in sys.argv[2:]:
        B = bgof(b); own, im = [], []
        for j in jobs:
            if not j['id']: continue
            n = len(j['poses']); x = load(j['name'], b, n); ks = sorted({0, *np.linspace(1, n - 1, min(4, n - 1)).astype(int)}) if n > 1 else [0]
            for k in ks: own.append((j['id'], int(k))); im.append(comp(x[k], B, b))
        z = run(im); np.savez(OUT + f'wd_cards_{b}.npz', z=z, own=np.array(own), bg=run([B[..., :3]])); print(b, len(im), flush=True)
if mode == 'motions' and os.path.exists(OUT + 'dumpC.done'):
    for j in J('viewer/public/data/md_C.json'):
        b = j['bgs'][0]; x = load(j['name'], b, len(j['poses'])); B = bgof(b)
        # every state settled (g 1.0 and 4.0; loops at 1.0 and 2.5; faces at 2.0), no nuisance
        ks = [k for k, p in enumerate(j['poses']) if not p[2] and ((len(p) > 3 and p[1] == 2.0) or (len(p) == 3 and p[1] in ((1.0, 2.5) if p[0].endswith('_w') else (1.0, 4.0))))]
        np.savez(OUT + f"wd_{j['name']}_{b}.npz", z=run([comp(x[k], B, b) for k in ks]), k=np.array(ks)); print(j['name'], len(ks), flush=True)
