"""Find where each anime clip (adv_movie_*) plays in the gameplay recordings.

Clip thumbnails: 48x48 grayscale of the full square clip at 6 fps.
Recording thumbnails (ocr_video.py): 48x48 grayscale of the whole 814x1080
game panel at 6 fps. Clips are drawn at different sizes/positions (e.g. an
814px square centred, or 960px from the top with the sides cropped), so each
clip is rendered into panel coordinates for every candidate GEOMETRY and the
middle band of the panel is compared (bubbles cover the top, subtitles the
bottom).

usage: match_movies.py <clip_thumbs.npz> <out.json> <recording.thumbs.npy>...
"""
import json, os, sys
import numpy as np, cv2

PANEL_W, PANEL_H = 814, 1080
# (displayed square size px, top px) in the 814x1080 panel; horizontally centred
GEOMETRY = [(814, 133), (960, 0), (880, 100), (1080, 0), (814, 0), (960, 60)]
BAND = slice(14, 34)          # panel thumb rows compared (≈ y 315-765 px)
WIN = 12                      # frames per comparison window (2 s)


# the story channel's phone captures show a clip 611 px wide, the panel's sides beyond it filled (normalize_recording.py)
ST_GEOMETRY, ST_COLS = [(611, 235), (722, 0), (662, 209)], slice(7, 41)


def feat(frames):
    """(n,h,w) -> (n,d) zero-mean, unit-norm vectors, plus per-frame contrast."""
    f = frames.reshape(len(frames), -1).astype(np.float32)
    f -= f.mean(1, keepdims=True)
    n = np.linalg.norm(f, axis=1, keepdims=True)
    return f / np.maximum(n, 1e-6), n[:, 0]


def render(frames, size, top):
    """Clip frames (n,48,48) -> what the panel thumb's BAND would show."""
    s = size / PANEL_W * 48                          # displayed size in thumb px (x scale)
    sy = size / PANEL_H * 48                         # y scale differs: thumb squashes 1080 -> 48
    x0 = (48 - s) / 2
    y0 = top / PANEL_H * 48
    # affine: clip px (48 grid) -> thumb px
    M = np.float32([[s / 48, 0, x0], [0, sy / 48, y0]])
    out = np.stack([cv2.warpAffine(f.astype(np.float32), M, (48, 48), flags=cv2.INTER_LINEAR,
                                   borderMode=cv2.BORDER_CONSTANT, borderValue=-1) for f in frames])
    return out[:, BAND, :]


def best_offset(R, C, cn):
    """Vote over clip windows for the recording sample where the clip starts."""
    win = min(WIN, len(C))                            # short clips: one window of their own length
    if win < 6:
        return []
    starts = [s for s in range(0, max(1, len(C) - win + 1), max(1, win // 2)) if cn[s:s + win].mean() > 60][:6]
    votes = []
    for s in starts:
        w = C[s:s + win]
        if len(w) < win or len(R) < win:
            continue
        sim = R @ w.T
        score = np.zeros(len(R) - win + 1)
        for k in range(win):
            score += sim[k:k + len(score), k]
        score /= win
        i = int(score.argmax())
        votes.append((float(score[i]), i - s))
    return votes


def main():
    clips = dict(np.load(sys.argv[1]))
    out = []
    for rec in sys.argv[3:]:
        name = os.path.basename(rec).replace('.thumbs.npy', '')
        st = name.startswith('st_')
        cols = ST_COLS if st else slice(None)
        R, _ = feat(np.load(rec)[:, BAND, cols])
        for cname, frames in clips.items():
            found = None
            for size, top in ST_GEOMETRY if st else GEOMETRY:
                r = render(frames, size, top)[:, :, cols]
                if (r < 0).mean() > 0.3:               # band mostly outside the clip
                    continue
                C, cn = feat(np.where(r < 0, r[r >= 0].mean() if (r >= 0).any() else 0, r))
                votes = best_offset(R, C, cn)
                good = [v for v in votes if v[0] >= 0.85]
                ok = (len(good) >= 2 and len(good) >= len(votes) // 2) or (len(votes) == 1 and len(good) == 1)
                if not ok:
                    continue
                offs = [o for _, o in good]
                med = int(np.median(offs))
                if sum(abs(o - med) <= 3 for o in offs) < len(good) * 0.6:
                    continue
                score = float(np.mean([v[0] for v in good]))
                if found is None or score > found['score']:
                    found = {'clip': cname, 'video': name, 'geometry': [size, top], 'start': round(med / 6, 2),
                             'end': round((med + len(frames)) / 6, 2), 'score': round(score, 3), 'windows': len(good)}
            if found:
                out.append(found)
        print(name, sum(1 for o in out if o['video'] == name), 'clips found', flush=True)
    out.sort(key=lambda o: (o['video'], o['start']))
    json.dump(out, open(sys.argv[2], 'w', encoding='utf-8'), indent=1)


if __name__ == '__main__':
    main()
