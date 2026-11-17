"""Sound effects on the audio residual (D7, completion plan 4.6).

detect_sfx.py fingerprints the ADV effects against the whole recording, where music and voices
cover them (79% cross-source agreement). Here every effect of the library (se_adv, 235 cues) is
searched at each line start on the residual of a mix *without* effects (audio_mix.py: music,
story voices, voice cues, anime clips removed), with clamped log-mel correlation like the voice
cues (detect_barks.search, lags LAG). The same search inside the line (NULL_AT s in) is the null.

Output: archive/detect/sfx_residual.json
  {video: [{"t", "sec", "sid", "effect", "corr", "lag", "second", "second_corr", "null", "top", "data_se"}]}
  keyed by (video, t) of the sighting; data_se is the line's published se field.
usage: detect_sfx_residual.py [video...] [--workers N]
       detect_sfx_residual.py scan [video...] [--workers N]   (anywhere in the recording -> sfx_scan.json)
       detect_sfx_residual.py scan_check
       detect_sfx_residual.py check          (agreement across recordings and with the data)
"""
import collections, itertools, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audio_mix as am                                   # noqa: E402
import detect_barks as db                                # noqa: E402
from audio_cache import FPS, ARCHIVE                     # noqa: E402

LAG = (-0.25, 1.2)      # s: the se field plays at line setup, se commands in a later slot
NULL_AT = 1.8
OUT = os.path.join(ARCHIVE, 'detect', 'sfx_residual.json')


def one(video):
    D = am.load_data()
    mx = am.Mix(video, classes=('bgm', 'voice', 'bark', 'movie'))
    Rdb = db.residual_db(mx)
    rows = []
    for s in mx.tl['spans']:
        x = D['secs'][s['sec']][s['i']]
        f0 = int(round(s['t0'] * FPS))
        r = db.search(Rdb, f0, '*se', top=5, lag=LAG)
        if not r:
            continue
        nl = None
        if s['t1'] - s['t0'] >= NULL_AT + 1.5:
            n = db.search(Rdb, f0 + int(NULL_AT * FPS), '*se', top=1, lag=(0, 0.3))
            nl = n[0][0] if n else None
        sec = next((y for y in r[1:] if y[1] != r[0][1]), (None, None, None))
        rows.append({'t': s['t0'], 'sec': s['sec'], 'sid': s['sid'], 'effect': r[0][1], 'corr': r[0][0], 'lag': r[0][2],
                     'second': sec[1], 'second_corr': sec[0], 'null': nl, 'top': [list(y) for y in r],
                     'data_se': x['se'].replace('"', '').split(',')[0].strip()})
    return video, rows


def run(videos, workers):
    from concurrent.futures import ProcessPoolExecutor
    res = json.load(open(OUT, encoding='utf-8')) if os.path.exists(OUT) else {}
    with ProcessPoolExecutor(workers) as ex:
        for v, rows in ex.map(one, videos):
            res[v] = rows
    json.dump(res, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print(f'sfx residual: {sum(len(r) for r in res.values())} line sightings in {len(res)} recordings -> {OUT}', flush=True)


def check():
    res = json.load(open(OUT, encoding='utf-8'))
    allc = np.array([r['corr'] for rows in res.values() for r in rows])
    nul = np.array([r['null'] for rows in res.values() for r in rows if r['null'] is not None])
    print('corr q', np.percentile(allc, [50, 90, 95, 99]).round(2), 'null q', np.percentile(nul, [50, 90, 95, 99, 99.9]).round(2))
    by = collections.defaultdict(list)
    for v, rows in res.items():
        for r in rows:
            by[(r['sec'], r['sid'])].append((v, r))
    for th in (0.6, 0.7, 0.75, 0.8, 0.85, 0.9):
        n = agree = 0
        for sights in by.values():
            for (va, a), (vb, b) in itertools.combinations(sights, 2):
                if min(a['corr'], b['corr']) >= th:
                    n += 1
                    agree += a['effect'] == b['effect']
        hits = [r for rows in res.values() for r in rows if r['corr'] >= th]
        withdata = [r for r in hits if r['data_se']]
        same = sum(r['effect'] == r['data_se'] or r['data_se'] in r['effect'] for r in withdata)
        datase = [r for rows in res.values() for r in rows if r['data_se']]
        found = sum(any(y[1] == r['data_se'] and y[0] >= th for y in r['top']) for r in datase)
        print(f'corr >= {th}: {len(hits)} sightings ({np.mean(nul >= th) * 100:.1f}% of nulls); pairs {n} same effect '
              f'{agree / max(n, 1):.2f}; on lines with a data se, same effect {same}/{len(withdata)}; data se re-found {found}/{len(datase)}')


def _main():
    a = sys.argv[1:]
    workers = 4
    if '--workers' in a:
        workers = int(a[a.index('--workers') + 1])
        a = a[:a.index('--workers')] + a[a.index('--workers') + 2:]
    if a and a[0] == 'check':
        check()
    elif a and a[0] == 'scan':
        scan(a[1:] or sorted(am.load_data()['seen']), workers)
    elif a and a[0] == 'scan_check':
        scan_check()
    else:
        run(a or sorted(am.load_data()['seen']), workers)


# ---------------------------------------------------------------- scan mode: anywhere in the recording
SCAN_OUT = os.path.join(ARCHIVE, 'detect', 'sfx_scan.json')
SCAN_LEN = 3.0          # s of each effect compared
SCAN_Z, SCAN_CORR = 6.0, 0.5
SEP = 1.0               # s: peaks of one effect closer than this are one hearing


def scan_one(video):
    """every effect against every frame of the residual (no effects in the mix); robust z of each
    effect's correlation series over the whole recording; peaks -> the line on screen."""
    import glob
    from locate_grunts import sliding_corr
    from audio_cache import CACHE
    D = am.load_data()
    mx = am.Mix(video, classes=('bgm', 'voice', 'bark', 'movie'))
    Rdb = db.residual_db(mx)
    sl = D['seen'].get(video, [])
    hits = []
    for p in sorted(glob.glob(os.path.join(CACHE, 'se', '*.npy'))):
        name = os.path.basename(p)[:-4]
        E = np.maximum(np.load(p).astype(np.float32)[:int(SCAN_LEN * FPS)], db.FLOOR)
        if len(E) < 8 or E.std() < 1.0:
            continue
        cc = sliding_corr(Rdb, E)
        med = float(np.median(cc))
        mad = float(np.median(np.abs(cc - med))) * 1.4826 + 1e-6
        z = (cc - med) / mad
        cand = np.nonzero((z >= SCAN_Z) & (cc >= SCAN_CORR))[0]
        kept = []
        for k in cand[np.argsort(-cc[cand])]:
            if any(abs(k - h) < SEP * FPS for h in kept):
                continue
            kept.append(int(k))
            t = k / FPS
            on = [s for s in sl if s['t'] <= t + 0.3]
            s = on[-1] if on else None
            hits.append({'effect': name.split(';')[0].strip(), 't_at': round(t, 2), 'corr': round(float(cc[k]), 3),
                         'z': round(float(z[k]), 1), 'line_t': s['t'] if s else None,
                         'sec': s['sec'] if s else None,
                         'sid': D['secs'][s['sec']][s['i']]['scenario_id'] if s else None})
    return video, sorted(hits, key=lambda h: h['t_at'])


def scan(videos, workers):
    from concurrent.futures import ProcessPoolExecutor
    res = json.load(open(SCAN_OUT, encoding='utf-8')) if os.path.exists(SCAN_OUT) else {}
    with ProcessPoolExecutor(workers) as ex:
        for v, hits in ex.map(scan_one, videos):
            res[v] = hits
    json.dump(res, open(SCAN_OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print(f'sfx scan: {sum(len(h) for h in res.values())} hits in {len(res)} recordings -> {SCAN_OUT}', flush=True)


def scan_check():
    D = am.load_data()
    res = json.load(open(SCAN_OUT, encoding='utf-8'))
    # (sec, sid) -> recordings that show the line
    shows = collections.defaultdict(set)
    for v, sl in D['seen'].items():
        if v in res:
            for s in sl:
                shows[(s['sec'], D['secs'][s['sec']][s['i']]['scenario_id'])].add(v)
    data = {}
    for sec, lines in D['secs'].items():
        for x in lines:
            if x['se'].strip():
                data[(sec, x['scenario_id'])] = x['se'].replace('"', '').split(',')[0].strip()
    for zt, ct in ((6, 0.5), (8, 0.55), (10, 0.6), (12, 0.65), (15, 0.7)):
        got = collections.defaultdict(lambda: collections.defaultdict(set))   # line -> effect -> recordings
        for v, hits in res.items():
            for h in hits:
                if h['z'] >= zt and h['corr'] >= ct and h['sid'] is not None:
                    got[(h['sec'], h['sid'])][h['effect']].add(v)
        n = agree = 0
        for line, effs in got.items():
            vids = shows[line]
            kk = [v for v in vids]
            if len(kk) < 2:
                continue
            for e, vs in effs.items():
                n += 1
                agree += len(vs) >= 2
        refound = sum(1 for line, e in data.items() if e in got.get(line, {}))
        print(f'z>={zt} corr>={ct}: {sum(len(e) for e in got.values())} (line, effect); on lines shown twice {n}, '
              f'heard in >=2 recordings {agree / max(n, 1):.2f}; data se re-found {refound}/{len(data)}')


if __name__ == '__main__':
    _main()
