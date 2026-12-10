"""Lines whose published background the frames contradict (2026-12-01).

The build measures a background where it can and carries the neighbour's elsewhere: on lines it inserted (hidden
bubbles), on rebuilt sections whose per-line detection did not run (`_src.bg_score` null), and where a wide card or a
glow covers the side strips. Chapters 1-5 had about 360 such lines (the white whale fight showed one picture behind
ninety lines of carriage and road).

For every line, the side strips of the frame store's samples (t + 0.5, 1.0, 1.5 s) are compared by absolute colour with
every background, still and picture, plain, sepia and negative (detect_tint.py's references). A line is listed as:
  flat    two samples are a flat black or white screen and the published image is another one;
  other   another image fits far better than the published one;
  far     the published image is far off on its strips and nothing else fits either (a wide card, a white vignette, an
          effect, or a wrong background: look).
`unmeasured` marks the lines no detector measured. These are candidates: wide cards (Ricardo, Rom, Marcos), light and
fog give false ones in numbers. Look at each run of lines on frames beside the proposed image.

Output archive/detect/bg_check_ch<N>.json [{section, scenario_id, kind, published, best, published_error, best_error,
profile, unmeasured, video, t}].

usage: check_backgrounds.py <chapter> [chapter...] [--inserted]
--inserted reads only the inserted lines (hidden bubbles, hand inserts): about a minute a chapter, to run after every
change of the line set. Writes bg_check_ch<N>_inserted.json.
"""
import collections, glob, json, os, sys
import numpy as np, cv2

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # python -I leaves the script's folder out
import detect_bg as bg  # noqa: E402
import detect_tint as dt  # noqa: E402

DET = os.path.join(dt.ROOT, 'archive', 'detect')
SAMPLES = (0.5, 1.0, 1.5)
OTHER = dict(published=14.0, ratio=0.65, best=28.0)      # `other`: published over 14, the best under 0.65 of it and under 28
FAR = 30.0                                               # `far`: the published image's middle sample error over this


def image_names():
    """Names in the order of detect_tint.references (a tall still counts twice: its two crops)."""
    out = []
    for p in sorted(glob.glob(os.path.join(bg.BG_DIR, 'adv_bg*.png'))) + sorted(glob.glob(os.path.join(bg.BG_DIR, 'adv_still_*.png'))):
        im = cv2.imread(p)
        if im.shape[0] >= 100:
            out += [os.path.basename(p)[:-4]] * (2 if im.shape[0] > im.shape[1] * 1.5 else 1)
    out += [os.path.basename(p)[:-4] for p in sorted(glob.glob(os.path.join(bg.PIC_DIR, 'adv_pic_*.png')))]
    return np.array(out)


def judge(pub, samples, flat, names):
    """(kind, details) of one line, or (None, None)."""
    for colour, n in collections.Counter(f for f in flat if f).most_common(1):
        if n >= 2 and colour not in pub:
            return 'flat', dict(best=f'adv_bg001_{colour}')
    if len(samples) < 2:
        return None, None
    mine = np.flatnonzero(names == pub)
    if not len(mine):
        return None, None
    got = []
    for errors in samples:
        pe = min(float(errors[p][mine].min()) for p in errors)
        profile = min(errors, key=lambda p: errors[p].min())
        k = int(errors[profile].argmin())
        got.append((pe, float(errors[profile][k]), str(names[k]), profile))
    off = [g for g in got if g[2] != pub and g[0] > OTHER['published'] and g[1] < OTHER['ratio'] * g[0] and g[1] < OTHER['best']]
    pe, be, name, profile = sorted(got, key=lambda g: g[0] - g[1])[len(got) // 2]
    d = dict(best=name, published_error=round(pe, 1), best_error=round(be, 1), profile=profile)
    if 2 * len(off) >= len(got) and name != pub:
        return 'other', d
    if sorted(g[0] for g in got)[len(got) // 2] > FAR:
        return 'far', d
    return None, None


def main():
    names, refs, store, matcher = image_names(), {}, dt.Store(), dt.Matcher()
    only = '--inserted' in sys.argv
    for c in (int(a) for a in sys.argv[1:] if not a.startswith('--')):
        out, hist = [], []
        for p in sorted(glob.glob(os.path.join(dt.ANN, f'ch{c:03d}_s*[0-9].json'))):
            for x in json.load(open(p, encoding='utf-8')):
                src = x.get('_src') or {}
                v, t, pub = src.get('video'), src.get('t'), x.get('bg_picture')
                if not v or t is None or x.get('video') or not pub or only and not (src.get('override') or {}).get('inserted'):
                    continue
                kind = 'st' if v.startswith(('st_', 'sega_')) else 'sb' if v.startswith('sb_') else 'k'
                if kind not in refs:
                    refs[kind] = dt.references(kind)
                R, strips = refs[kind]
                samples, flat = [], []
                for d in SAMPLES:
                    im = store.frame(v, t + d)
                    if im is None:
                        continue
                    q = dt.strips_of(im, strips)
                    if q.std() <= dt.FLAT:
                        m = float(q.mean())
                        flat.append('black' if m < 12 else 'white' if m > 242 else '')
                        continue
                    samples.append(matcher.errors(R, q))
                found, d = judge(pub, samples, flat, names)
                if samples:
                    mine = np.flatnonzero(names == pub)
                    if len(mine):
                        hist.append(float(np.median([min(float(e[k][mine].min()) for k in e) for e in samples])))
                if found:
                    out.append(dict(section=os.path.basename(p), scenario_id=x['scenario_id'], kind=found, published=pub,
                                    unmeasured=src.get('bg_score') is None, video=v, t=t, **d))
        path = os.path.join(DET, f"bg_check_ch{c}{'_inserted' if only else ''}.json")
        json.dump(out, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print(f'chapter {c}: published-image error histogram [0,4,8,14,20,30,50,300]:',
              np.histogram(hist, bins=[0, 4, 8, 14, 20, 30, 50, 300])[0].tolist())
        count = collections.Counter((o['kind'], 'unmeasured' if o['unmeasured'] else 'measured') for o in out)
        print(f'{len(out)} lines {dict(sorted(count.items()))} -> {os.path.relpath(path, dt.ROOT)}')


if __name__ == '__main__':
    main()
