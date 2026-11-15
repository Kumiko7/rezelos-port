"""Ranked review of the effect matcher's calls (S4/D4, 2026-11-15), instead of tuning a classifier to zero false calls.

Effect lines in chapters 0-1 number in the hundreds, so a call costs review time, not correctness: per class (or per
`se` sound name) the best recording onsets go on a contact sheet, and accepted calls go to an overlay keyed by line key
(video, t) of `_src`, with their evidence. Nothing here writes published data.

  se [--se cutin_item01] [--with-command]   lines carrying that sound and no cut-in command (the `se` prior): every
                                            sighting's frames, the item picture matched against all 90 cut-in items
                                            (detect_cutin.py's measure, on every 2nd frame of the line), and the
                                            matcher's cut-in score -> archive/detect/fx_review_sheets/se_<name>_NN.jpg,
                                            archive/detect/fx_se_cutin.json (overlay, verdict per line)
  sounds [--top 4]                          every other se name: its lines' onsets ranked by the matcher's lead
                                            (best effect class over the best no-effect class) -> sheets per name
  rank [--file F] [--top 16] [--classes ..] per effect class, the top onsets of a scan (fx_library.py scan) not on a
                                            known line -> sheets per class, and a ranked list
                                            archive/detect/fx_rank.json

usage: fx_review.py se | sounds | rank
"""
import argparse, collections, glob, json, os, sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import detect_fx  # noqa: E402
import fx_library  # noqa: E402
import fx_proxy  # noqa: E402

ROOT = detect_fx.ROOT
ANN = detect_fx.ANN
SHEETS = os.path.join(ROOT, 'archive', 'detect', 'fx_review_sheets')       # git-ignored (archive/detect/*_sheets/)
OV_CUTIN = os.path.join(ROOT, 'archive', 'detect', 'fx_se_cutin.json')
RANK = os.path.join(ROOT, 'archive', 'detect', 'fx_rank.json')
TILE = (153, 203)                             # 3/4 of the 1/4-scale panel


def line_index():
    """[{section, scenario_id, key (line key video|t), se, command, sightings [sighting keys]}] of every rebuilt line."""
    out = []
    for f in sorted(glob.glob(os.path.join(ANN, 'ch*_s*.json'))):
        if f.endswith('.videos.json'):
            continue
        for x in json.load(open(f, encoding='utf-8')):
            s = x.get('_src') or {}
            if s.get('t') is None:
                continue
            sights = [detect_fx.skey(c['video'], round(c['t'], 3)) for c in (s.get('copies') or [])]
            main = detect_fx.skey(s['video'], round(s['t'], 3))
            out.append({'section': os.path.basename(f), 'scenario_id': x['scenario_id'], 'key': f"{s['video']}|{s['t']}",
                        'se': x.get('se') or '', 'command': [c for c in x.get('command') or [] if c],
                        'text': x.get('msg_text', ''), 'sightings': [main] + [k for k in sights if k != main]})
    return out


def _label(img, text, color=(0, 255, 255)):
    cv2.rectangle(img, (0, 0), (img.shape[1], 13), (0, 0, 0), -1)
    cv2.putText(img, text, (2, 10), cv2.FONT_HERSHEY_SIMPLEX, 0.33, color, 1)
    return img


def _tile(f, text=''):
    t = cv2.resize(f, TILE, interpolation=cv2.INTER_AREA)
    if text:
        cv2.putText(t, text, (2, TILE[1] - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.33, (0, 255, 255), 1)
    return t


def _write_sheets(rows, name, per=10):
    os.makedirs(SHEETS, exist_ok=True)
    paths = []
    w = max(r.shape[1] for r in rows)
    rows = [np.hstack([r, np.zeros((r.shape[0], w - r.shape[1], 3), np.uint8)]) if r.shape[1] < w else r for r in rows]
    for k in range(0, len(rows), per):
        p = os.path.join(SHEETS, f'{name}_{k // per:02d}.jpg')
        cv2.imwrite(p, np.vstack(rows[k:k + per]), [cv2.IMWRITE_JPEG_QUALITY, 88])
        paths.append(os.path.relpath(p, ROOT).replace('\\', '/'))
    return paths


# --- the se prior: cut-in sound without a cut-in command ---------------------------------------------------------

CUT_MIN = 0.85                                # check_detect.MIN_CUTIN_SCORE: a picture this good is the item; a
                                              # runner-up this good would make it ambiguous (item005 against item033,
                                              # the coins, reaches 0.82)


def _items():
    import detect_cutin
    items = detect_cutin.load_items()
    if not items:
        sys.exit(f'no cut-in item pictures in {detect_cutin.TEX}: run detect_cutin.py --extract')
    return items


def item_scan(F, items, every=2):
    """Best item picture per frame (every 2nd): [(frame index, score, item, runner-up item, runner-up score)].
    detect_cutin.py's measure (TM_CCOEFF_NORMED, 3 scales) over the whole line instead of two strip frames."""
    out = []
    for i in range(0, len(F), every):
        sc = sorted(((max(float(cv2.matchTemplate(F[i], t, cv2.TM_CCOEFF_NORMED).max()) for t in ts), n)
                     for n, ts in items.items()), reverse=True)
        out.append((i, sc[0][0], sc[0][1], sc[1][1], sc[1][0]))
    return out


def _matcher(bank, key, t, body):
    """The residual matcher's onsets on one sighting, scored (fx_library.Bank)."""
    video = key.rsplit('|', 1)[0]
    px = fx_proxy.Proxy(video)
    st = [(key, t, o, p, R) for o, p, R in fx_library._line_stacks(px, t, body, fx_library.PAD)]
    px.close()
    return bank.score(st)


def cmd_se(a):
    ev = json.load(open(detect_fx.OUT_EVENTS, encoding='utf-8'))
    sm = ev['sight_meta']
    out_path = a.out or OV_CUTIN
    if a.keys:                                   # lines named by one of their sightings (e.g. from the rank sheets)
        lines = [l for l in line_index() if set(l['sightings']) & set(a.keys)]
        name = 'keys'
        print(len(lines), 'lines from', len(a.keys), 'sighting keys')
    else:
        lines = [l for l in line_index() if l['se'] == a.se and (a.with_command or not any('cutin' in c for c in l['command']))]
        name = f'se_{a.se}'
        print(len(lines), f'lines with se {a.se}' + ('' if a.with_command else ' and no cut-in command'))
    items = _items()
    bank = fx_library.Bank()
    rows, ov = [], {}
    prev = json.load(open(out_path, encoding='utf-8'))['lines'] if os.path.exists(out_path) else {}
    verdicts = dict(v.split('=', 1) for v in a.verdict)
    for l in lines:
        sights = []
        if a.reuse and l['key'] in prev:             # verdicts again from the stored evidence, no decode
            sights = prev[l['key']]['evidence']['sightings']
        for k in ([] if a.reuse and l['key'] in prev else l['sightings']):
            m = sm.get(k)
            video, t = k.rsplit('|', 1)
            t = float(t)
            body = min((m or {}).get('dur') or fx_library.BODY, fx_library.BODY)
            w0 = max(t - 0.3, 0)
            F = detect_fx.decode(video, w0, body + 1.8, None)
            if not len(F):
                continue
            sc = item_scan(F, items)
            i, s, it, it2, s2 = max(sc, key=lambda r: r[1])
            # the runner-up among other items, at the best frame of the best item (a picture match, not a per-frame max)
            on = _matcher(bank, k, t, body)
            cut = max(on, key=lambda r: r['cls'].get('cutin', 0)) if on else None
            sights.append({'key': k, 'measured': m is not None, 'item': it, 'score': round(s, 3), 'second': it2,
                           'score2': round(s2, 3), 'at': round(w0 + i / detect_fx.FPS - t, 2),
                           'frames_with_item': sum(1 for r in sc if r[2] == it and r[1] >= 0.85),
                           'matcher': None if cut is None else {
                               'onset': cut['start'], 'cutin': cut['cls'].get('cutin'), 'lead': fx_library.lead(cut, 'cutin')[2],
                               'top': fx_library.lead(cut)[:2], 'call': fx_library.decide(cut, 0.5, 0.05)}})
            # sheet row: the line at fixed moments, the best item frame, the item picture
            tiles = [_tile(F[min(int(dt * detect_fx.FPS), len(F) - 1)], f'+{dt - 0.3:.1f}s')
                     for dt in np.linspace(0.3, (len(F) - 1) / detect_fx.FPS, 6)]
            tiles.append(_tile(F[i], f'best +{w0 + i / detect_fx.FPS - t:.1f}s'))
            pic = cv2.resize(items[it][1], (TILE[0], TILE[0]))
            tiles.append(np.vstack([pic, np.zeros((TILE[1] - TILE[0], TILE[0], 3), np.uint8)]))
            mt = sights[-1]['matcher']
            rows.append(_label(np.hstack(tiles),
                               f"{l['section'][:-5]}:{l['scenario_id']} {k}  item{it} {s:.2f} (next item{it2} {s2:.2f}, "
                               f"{sights[-1]['frames_with_item']} frames >=.85)  matcher cutin "
                               f"{mt['cutin'] if mt else '-'} lead {mt['lead'] if mt else '-'}"))
            print(f"  {l['section']}:{l['scenario_id']} {k}: item{it} {s:.3f} (item{it2} {s2:.3f}) at +{sights[-1]['at']} s; "
                  f"matcher {mt}", flush=True)
        pos = [x for x in sights if x['score'] >= CUT_MIN and x['score2'] < CUT_MIN]
        names = sorted({x['item'] for x in pos})
        auto = 'accepted' if len(names) == 1 else 'conflict' if len(names) > 1 else 'no picture'
        # a sheet review entered with --verdict is kept across re-runs; without one the line has only the rule's call
        review = prev.get(l['key'], {}).get('review') or None
        if l['key'] in verdicts:
            review = {'verdict': verdicts[l['key']], 'reason': verdicts.get(l['key'] + '#reason', ''),
                      'by': a.reviewer}
        ov[l['key']] = {
            'section': l['section'], 'scenario_id': l['scenario_id'], 'se': l['se'], 'text': l['text'],
            'class': 'playfx_cutin', 'command': f'playfx,adv_cutin_item{names[0]}' if len(names) == 1 else None, 'slot': 2,
            'evidence': {'rule': f'item picture >= {CUT_MIN} with the runner-up item < {CUT_MIN} (check_detect.py '
                                 'playfx bounds), one item across the sightings that show one',
                         'sightings': sights, 'auto': auto},
            'review': review,
            'status': review['verdict'] if review else auto}
    sheets = _write_sheets(rows, a.sheet or name) if rows else (prev and json.load(open(out_path, encoding='utf-8'))['meta']['sheets'])
    json.dump({'meta': {'script': 'analysis/scripts/fx_review.py se', 'se': None if a.keys else a.se, 'keys': a.keys,
                        'sheets': sheets,
                        'note': 'not applied; keyed by line key (video|t of _src)'}, 'lines': ov},
              open(out_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('wrote', out_path, collections.Counter(v['status'] for v in ov.values()), sheets)


# --- ranked onsets per class --------------------------------------------------------------------------------------

def _onset_row(r, extra=''):
    video, t = r['key'].rsplit('|', 1)
    on = float(r['onset'])
    F = detect_fx.decode(video, max(on - 0.5, 0), 2.2, None)
    if not len(F):
        return None
    tiles = [_tile(F[min(int((dt + 0.5) * detect_fx.FPS), len(F) - 1)], f'{dt:+.1f}s')
             for dt in (-0.4, 0.0, 0.2, 0.4, 0.7, 1.0, 1.4)]
    k, v, ld = fx_library.lead(r)
    best = r['best'][0]
    return _label(np.hstack(tiles), f"{extra}{r['key']} +{r['start']:.1f}s  {k} {v:.2f} lead {ld:+.2f}  "
                                    f"best tpl {best[0].split('|')[0]}|{best[0].split('|')[1]} {best[1]:.2f}")


def cmd_rank(a):
    res = json.load(open(a.file, encoding='utf-8'))['events']
    ev = json.load(open(detect_fx.OUT_EVENTS, encoding='utf-8'))
    sm = ev['sight_meta']
    known = fx_library._known()
    by = collections.defaultdict(list)
    for r in res:
        m = sm[r['key']]
        if (m['section'], m['scenario_id']) in known:
            continue
        k, v, ld = fx_library.lead(r)
        by[k].append((ld, v, r))
    out = {}
    order = sorted(by, key=lambda k: -len([x for x in by[k] if x[0] >= a.min_lead]))
    for k in (a.classes or order):
        top = sorted(by[k], key=lambda x: (-x[0], -x[1]))[:a.top]
        out[k] = [{'key': r['key'], 'section': sm[r['key']]['section'], 'scenario_id': sm[r['key']]['scenario_id'],
                   'onset': r['onset'], 'start': r['start'], 'score': v, 'lead': ld} for ld, v, r in top]
        n = sum(1 for x in by[k] if x[0] >= a.min_lead)
        print(f'{k:36s} onsets with lead >= {a.min_lead}: {n:5d}; top lead {top[0][0] if top else "-"}')
    for k in (a.classes or order[:a.sheets]):
        rows = [x for x in (_onset_row(r, f"{sm[r['key']]['section'][:-5]}:{sm[r['key']]['scenario_id']} ")
                            for _, _, r in sorted(by[k], key=lambda x: (-x[0], -x[1]))[:a.top]) if x is not None]
        if rows:
            print(' ', k, _write_sheets(rows, f'rank_{k}'))
    json.dump({'meta': {'script': 'analysis/scripts/fx_review.py rank', 'file': os.path.relpath(a.file, ROOT),
                        'note': 'onsets on lines with no known effect, ranked by lead over the best no-effect class; '
                                'candidates for review, not calls'}, 'classes': out},
              open(RANK, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('wrote', RANK)


def cmd_sounds(a):
    """Per se name (other than cutin_item01): its lines' onsets from a scan, best effect class and lead; a sheet of
    the a.top lines per name with the highest lead."""
    res = json.load(open(a.file, encoding='utf-8'))['events']
    on = collections.defaultdict(list)
    for r in res:
        on[r['key']].append(r)
    lines = [l for l in line_index() if l['se'] and l['se'] != 'cutin_item01']
    by = collections.defaultdict(list)
    for l in lines:
        best = max((fx_library.lead(r) + (r,) for k in l['sightings'] for r in on.get(k, [])),
                   key=lambda x: x[2], default=None)
        by[l['se']].append((l, best))
    summary = {}
    for se, rows in sorted(by.items(), key=lambda kv: -len(kv[1])):
        cls = collections.Counter(b[0] for _, b in rows if b and b[2] >= a.min_lead)
        summary[se] = {'lines': len(rows), 'with_lead': sum(cls.values()), 'classes': cls.most_common(5)}
        print(f'{se:26s} {len(rows):3d} lines, {sum(cls.values()):3d} with an effect lead >= {a.min_lead}: {cls.most_common(4)}')
    sheet_rows = []
    for se, rows in sorted(by.items(), key=lambda kv: -len(kv[1])):
        top = sorted((x for x in rows if x[1]), key=lambda x: -x[1][2])[:a.top]
        for l, b in top:
            row = _onset_row(b[3], f"[{se}] {l['section'][:-5]}:{l['scenario_id']} ")
            if row is not None:
                sheet_rows.append(row)
    print('sheets', _write_sheets(sheet_rows, 'sounds'))
    json.dump(summary, open(os.path.join(SHEETS, 'sounds.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('se'); s.add_argument('--se', default='cutin_item01')
    s.add_argument('--with-command', action='store_true', help='also lines that have a cut-in command (a check)')
    s.add_argument('--verdict', nargs='*', default=[], help='line_key=verdict and line_key#reason=text, from the sheet')
    s.add_argument('--keys', nargs='*', help='sighting keys (video|t) instead of the se prior')
    s.add_argument('--out', help=f'overlay (default {os.path.relpath(OV_CUTIN, ROOT)})'); s.add_argument('--sheet')
    s.add_argument('--reviewer', default='model review of the contact sheet (a candidate until a human confirms)')
    s.add_argument('--reuse', action='store_true', help='keep the stored evidence and sheets; recompute verdicts only')
    r = sub.add_parser('rank'); r.add_argument('--file', default=fx_library.RMATCH); r.add_argument('--top', type=int, default=16)
    r.add_argument('--classes', nargs='*'); r.add_argument('--min-lead', type=float, default=0.1)
    r.add_argument('--sheets', type=int, default=8, help='classes with a sheet (most onsets over min-lead first)')
    so = sub.add_parser('sounds'); so.add_argument('--file', default=fx_library.RMATCH); so.add_argument('--top', type=int, default=3)
    so.add_argument('--min-lead', type=float, default=0.1)
    a = ap.parse_args()
    {'se': cmd_se, 'rank': cmd_rank, 'sounds': cmd_sounds}[a.cmd](a)


if __name__ == '__main__':
    main()
