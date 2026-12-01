"""Ranked review of the effect matcher's calls (S4/D4, 2026-11-15), instead of tuning a classifier to zero false calls.

Effect lines in chapters 0-1 number in the hundreds, so a call costs review time, not correctness: per class (or per
`se` sound name) the best recording onsets go on a contact sheet, and accepted calls go to an overlay keyed by line key
(video, t) of `_src`, with their evidence. Nothing here writes published data.

  se [--se cutin_item01] [--with-command]   lines carrying that sound and no cut-in command (the `se` prior): every
                                            sighting's frames, the item picture matched against all 90 cut-in items
                                            (detect_cutin.py's measure, on every 2nd frame of the line), and the
                                            matcher's cut-in score -> archive/detect/fx_review_sheets/se_<name>_NN.jpg,
                                            archive/detect/fx_se_cutin.json (overlay, verdict per line)
  sounds [--top 4] [--review]               every other se name: its lines' onsets ranked by the matcher's lead
                                            (best effect class over the best no-effect class) -> sheets per name;
                                            --review: the lines whose best onset is a short effect class (lead >= 0.1)
                                            -> sounds_review_NN.jpg, archive/detect/fx_sound_review.json
  rank [--file F] [--top 16] [--classes ..] per effect class, the top onsets of a scan (fx_library.py scan) not on a
                                            known line -> sheets per class, and a ranked list
                                            archive/detect/fx_rank.json
  level                                     the level matcher's darkenings (fx_level.py scan), one row per event with
                                            library reference rows -> level_NN.jpg, archive/detect/fx_level_review.json
  foglabels                                 the first line of each labelled black-fog run (_src.effect), 3 s before to
                                            3.5 s after -> foglabels_NN.jpg, archive/detect/fx_foglabel_review.json
  flash [--cls fx_flash02]                  onsets of a class with lead >= 0.1 on lines with no known effect, with the
                                            whiteness of top bar, bubble, UI bar and picture -> flash_<cls>_NN.jpg,
                                            archive/detect/fx_flash_review.json

Every review subcommand takes --verdict key=verdict key#reason=text (kept across re-runs) and --reviewer.

usage: fx_review.py se | sounds | rank | level | foglabels | flash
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


# the chapters a review works on (--chapter N, repeatable; --all: None). flash, whites and sounds rewrite their whole
# overlay: with chapters set, they see only those chapters' lines and keep the other chapters' entries as they were
# (2026-11-22: run for chapter 2 they dropped chapter 1's 22 reviewed flashes). Other importers (fog_episodes.py,
# detect_quake.py) leave it at None: every line.
CHAPTERS = None


def given(a):
    """--verdict key=verdict key#reason=text, and --verdicts file.json {key: [verdict, reason]} (review_lines.py export);
    keys the subcommand does not have are ignored."""
    out = dict(v.split('=', 1) for v in a.verdict)
    if getattr(a, 'verdicts', None):
        for k, (v, why) in json.load(open(a.verdicts, encoding='utf-8')).items():
            out[k], out[k + '#reason'] = v, why
    return out


def in_chapters(section):
    return CHAPTERS is None or int(section[2:5]) in CHAPTERS


def merged(path, out, also=None):
    """The overlay's entries of other chapters (as they were) and this run's (out). also(entry): keep this entry of the
    run's chapters too (flash: another flash class's lines, which share the overlay)."""
    if not os.path.exists(path) or (CHAPTERS is None and also is None):
        return out
    kept = {k: v for k, v in json.load(open(path, encoding='utf-8'))['lines'].items()
            if k not in out and (not in_chapters(v['section']) or (also and also(v)))}
    print('kept', len(kept), 'entries of other chapters')
    return {**kept, **out}


def line_index():
    """[{section, scenario_id, key (line key video|t), se, command, sightings [sighting keys]}] of every rebuilt line
    (of CHAPTERS when set)."""
    out = []
    for f in sorted(glob.glob(os.path.join(ANN, 'ch*_s*.json'))):
        if f.endswith('.videos.json') or not in_chapters(os.path.basename(f)):
            continue
        for x in json.load(open(f, encoding='utf-8')):
            s = x.get('_src') or {}
            if s.get('t') is None:
                continue
            sights = [detect_fx.skey(c['video'], round(c['t'], 3)) for c in (s.get('copies') or [])]
            main = detect_fx.skey(s['video'], round(s['t'], 3))
            out.append({'section': os.path.basename(f), 'scenario_id': x['scenario_id'], 'key': f"{s['video']}|{s['t']}",
                        'se': x.get('se') or '', 'command': [c for c in x.get('command') or [] if c],
                        'text': x.get('msg_text', ''), 'effect': s.get('effect') or '', 'bg': x.get('bg_picture') or '',
                        'sightings': [main] + [k for k in sights if k != main]})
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
    if not rows:                # nothing to review (2026-11-22: chapter 3's first reviews stage)
        return paths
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
    verdicts = given(a)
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
        m = sm.get(r['key'])
        if m is None or r['key'] not in by_sight:   # a sighting no line holds now (01_72eR71cgL-o|413.500,
            continue                                  # 08_WvmNEhkuZVs|1065.667: 2026-11-24, after rebuilds)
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
    if a.review:
        sound_review(a, by)


OV_SOUND = os.path.join(ROOT, 'archive', 'detect', 'fx_sound_review.json')


def sound_review(a, by):
    """Every line (any se name) whose best onset is a short effect class (not a level class st_*: those darkenings are
    card and scene changes, see `level`) leading the no-effect classes by >= min_lead: a sheet row each and an overlay
    keyed by line key. The score and lead are the evidence; a sheet verdict on an effect other than a cut-in stays a
    candidate (no independent check like the item pictures)."""
    prev = json.load(open(OV_SOUND, encoding='utf-8'))['lines'] if os.path.exists(OV_SOUND) else {}
    verdicts = given(a)
    rows, out = [], {}
    cands = [(se, l, b) for se, xs in by.items() for l, b in xs
             if b and b[2] >= a.min_lead and not b[0].startswith(('st_', '('))]
    for n, (se, l, b) in enumerate(sorted(cands, key=lambda x: (x[0], -x[2][2]))):
        cls, v, ld, r = b
        row = _onset_row(r, f"#{n} [{se}] {l['section'][:-5]}:{l['scenario_id']} ")
        if row is None:
            continue
        rows.append(row)
        lk = l['key']
        review = (prev.get(lk) or {}).get('review')
        if lk in verdicts:
            review = {'verdict': verdicts[lk], 'reason': verdicts.get(lk + '#reason', ''), 'by': a.reviewer}
        # verdict 'accepted' keeps the matcher's class; 'fx_<name>' accepts the effect under the class the sheet shows
        acc = review and (review['verdict'] == 'accepted' or review['verdict'].startswith('fx_'))
        if review and review['verdict'].startswith('fx_'):
            cls = review['verdict']
        out[lk] = {'section': l['section'], 'scenario_id': l['scenario_id'], 'se': se, 'text': l['text'], 'n': n,
                   'class': cls, 'command': None, 'slot': None,
                   'candidate_command': f'playfx,adv_ef_{cls[3:]}' if cls.startswith('fx_') else None,
                   'evidence': {'rule': f'best onset of the line by lead over the no-effect classes, lead >= {a.min_lead}, '
                                        'short effect classes only', 'sighting': r['key'], 'onset': r['onset'],
                                'start': r['start'], 'score': round(v, 3), 'lead': round(ld, 3),
                                'top': sorted(r['cls'].items(), key=lambda kv: -kv[1])[:4]},
                   'review': review, 'status': review['verdict'] if review else 'unreviewed'}
        if acc:
            out[lk]['command'] = out[lk]['candidate_command']
        print(f"  #{n} [{se}] {l['section'][:-5]}:{l['scenario_id']} {r['key']} +{r['start']:.1f}s {cls} {v:.2f} lead {ld:+.2f}")
    sheets = _write_sheets(rows, 'sounds_review') if rows else []
    json.dump({'meta': {'script': 'analysis/scripts/fx_review.py sounds --review', 'sheets': sheets,
                        'note': 'not applied; keyed by line key. accepted = the sheet shows the effect the class names '
                                '(a candidate: no independent check); slot not established'}, 'lines': merged(OV_SOUND, out)},
              open(OV_SOUND, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('wrote', OV_SOUND, len(out), 'lines', collections.Counter(v['status'] for v in out.values()), sheets)


# --- the level matcher's darkenings (black fog's review queue) ---------------------------------------------------

OV_LEVEL = os.path.join(ROOT, 'archive', 'detect', 'fx_level_review.json')
LEVEL_AT = (-1.0, -0.3, 0.5, 1.0, 2.0, 3.5)    # s from the split: the sheet's frames
# regions of the 1/4-scale panel (204x270) for the level evidence: the fog darkens the sides and keeps the UI bar and
# the middle faintly lit; a black fade darkens everything (D4 survey, library cl_lib_b04)
REG = {'ui': (np.s_[244:270, :]), 'edge': (np.s_[60:240, list(range(0, 40)) + list(range(164, 204))]),
       'mid': (np.s_[60:240, 72:132]), 'top': (np.s_[0:20, :])}
LEVEL_REFS = [('cl_lib_b04', 103.7, 'ref st_black_fade (playfx)'), ('cl_lib_b04', 116.2, 'ref st_black_fade state 1'),
              ('cl_lib_b04', 141.8, 'ref st_black_fog (playfx)'), ('cl_lib_b04', 154.0, 'ref st_black_fog state 1')]


def level_stats(F, split, w0):
    """Log luminance ratio after / before per region (before: split -0.9..-0.2 s, after: +0.4..+2.4 s; medians), and
    the after picture's mean grey level per region."""
    g = F.astype(np.float32).mean(-1)
    i = lambda s: int(round((split + s - w0) * detect_fx.FPS))
    B = np.median(g[max(i(-0.9), 0):max(i(-0.2), 1)], axis=0)
    A = np.median(g[i(0.4):max(i(2.4), i(0.4) + 1)], axis=0)
    out = {}
    for k, r in REG.items():
        b, a = float(B[r].mean()), float(A[r].mean())
        out[k] = round(float(np.log((a + 8) / (b + 8))), 2)
        out[k + '_after'] = round(a, 1)
    return out


def _level_row(video, split, head, extra_at=None):
    w0 = max(split + LEVEL_AT[0] - 0.95, 0)
    F = detect_fx.decode(video, w0, LEVEL_AT[-1] - LEVEL_AT[0] + 1.2, None)
    if not len(F):
        return None, None
    st = level_stats(F, split, w0)
    tiles = [_tile(F[min(max(int(round((split + dt - w0) * detect_fx.FPS)), 0), len(F) - 1)], f'{dt:+.1f}s')
             for dt in (extra_at or LEVEL_AT)]
    head = head + f"  | ui {st['ui']:+.2f} edge {st['edge']:+.2f} mid {st['mid']:+.2f} (after ui {st['ui_after']:.0f} " \
                  f"edge {st['edge_after']:.0f} mid {st['mid_after']:.0f})"
    return _label(np.hstack(tiles), head), st


def _sight_lines(lines, sm):
    """video -> [(t, body, line, sighting key)] sorted by t."""
    out = collections.defaultdict(list)
    for l in lines:
        for k in l['sightings']:
            video, t = k.rsplit('|', 1)
            m = sm.get(k) or {}
            out[video].append((float(t), min(m.get('dur') or fx_library.BODY, fx_library.BODY), l, k))
    for v in out.values():
        v.sort(key=lambda x: x[0])
    return out


def _line_at(by_video, video, split):
    """The sighting whose [t, t + body] contains the split, else the latest starting before it."""
    rows = by_video.get(video, [])
    inside = [r for r in rows if r[0] <= split <= r[0] + r[1]]
    if inside:
        return max(inside, key=lambda r: r[0])
    before = [r for r in rows if r[0] <= split]
    return before[-1] if before else None


def cmd_level(a):
    import fx_level
    lm = json.load(open(fx_level.OUT, encoding='utf-8'))['lines']
    ev = json.load(open(detect_fx.OUT_EVENTS, encoding='utf-8'))
    sm = ev['sight_meta']
    lines = line_index()
    pos = {(l['section'], l['scenario_id']): i for i, l in enumerate(lines)}
    by_video = _sight_lines(lines, sm)
    own = {r[3]: r for rs in by_video.values() for r in rs}
    calls = [(k, e['dark']) for k, e in lm.items() if fx_level.decide(e, a.thr, a.margin, a.dmin)]
    events = []                                   # one darkening: calls in one video whose splits lie within 0.5 s
    for k, r in sorted(calls, key=lambda x: (x[0].rsplit('|', 1)[0], x[1]['split'])):
        video = k.rsplit('|', 1)[0]
        if not (events and events[-1]['video'] == video and r['split'] - events[-1]['split'] <= 0.5):
            events.append({'video': video, 'split': r['split'], 'sightings': []})
        s, ld = fx_level.family(r)
        events[-1]['sightings'].append({'key': k, 'split': r['split'], 'd': r['d'], 'family': round(s, 3),
                                        'lead': round(ld, 3), 'top': sorted(r['cls'].items(), key=lambda kv: -kv[1])[:3]})
    print(len(calls), 'sightings called,', len(events), 'distinct events (splits within 0.5 s merged; by (video, split '
          'to 0.1 s):', len({(c[0].rsplit('|', 1)[0], round(c[1]['split'], 1)) for c in calls}), ')')
    rows, out = [], {}
    prev = json.load(open(OV_LEVEL, encoding='utf-8'))['lines'] if os.path.exists(OV_LEVEL) else {}
    verdicts = given(a)
    for n, e in enumerate(events):
        hit = _line_at(by_video, e['video'], e['split'])
        if hit is None:                           # before the video's first line: the calling sighting's own line
            hit = own[max(e['sightings'], key=lambda s: s['lead'])['key']]
        t, body, l, sk = hit
        i = pos[(l['section'], l['scenario_id'])]
        prv = lines[i - 1] if i and lines[i - 1]['section'] == l['section'] else None
        fog_here = 'fog' in l['effect']
        fog_near = [f"{x['section'][:-5]}:{x['scenario_id']}" for x in lines[max(i - 3, 0):i + 4]
                    if x['section'] == l['section'] and 'fog' in x['effect'] and x is not l]
        best = max(e['sightings'], key=lambda s: s['lead'])
        head = (f"#{n} {l['section'][:-5]}:{l['scenario_id']} {e['video']}|{e['split']:.1f} (line +{e['split'] - t:.1f}s) "
                f"d {best['d']:+.2f} fam {best['family']:.2f} lead {best['lead']:+.2f} "
                f"{' '.join(c.split(':')[0][:14] + f' {v:.2f}' for c, v in best['top'])}"
                f"{'  FOG-LABEL' if fog_here else ''}{'  fog near ' + ','.join(fog_near) if fog_near else ''}"
                f"{'  bg ' + prv['bg'] + '>' + l['bg'] if prv and prv['bg'] != l['bg'] else ''}")
        row, st = _level_row(e['video'], e['split'], head)
        if row is None:
            continue
        rows.append(row)
        lk = l['key']
        ek = f"{e['video']}|{e['split']:.1f}"     # event key: verdicts are given per event
        old = {x['key']: x.get('review') for x in (prev.get(lk, {}).get('evidence') or {}).get('events', [])}
        rv = old.get(ek)
        if ek in verdicts:
            rv = {'verdict': verdicts[ek], 'reason': verdicts.get(ek + '#reason', ''), 'by': a.reviewer}
        evd = {'key': ek, 'event': n, 'video': e['video'], 'split': e['split'], 'split_from_line': round(e['split'] - t, 2),
               'sighting': sk, 'sightings': e['sightings'], 'levels': st, 'review': rv}
        if lk in out:                             # a second darkening on the same line (another copy, or later on)
            out[lk]['evidence']['events'].append(evd)
            print(f"  {head}", flush=True)
            continue
        out[lk] = {'section': l['section'], 'scenario_id': l['scenario_id'], 'text': l['text'],
                   'class': 'playfxstate_fog', 'command': None, 'slot': None,
                   'evidence': {'rule': f'fx_level.decide(entry, {a.thr}, {a.margin}, {a.dmin}); calls within 0.5 s in one '
                                        'video are one event; assigned to the sighting whose [t, t + body] holds the split, '
                                        'else the latest line starting before it, else the calling sighting\'s line',
                                'events': [evd], 'fog_label_here': fog_here, 'fog_label_near': fog_near,
                                'bg_change': bool(prv and prv['bg'] != l['bg'])},
                   'review': None, 'status': None}
        print(f"  {head}", flush=True)
    for v in out.values():                        # the line's review: its events' verdicts (fog wins: it is the class)
        rs = [x['review'] for x in v['evidence']['events'] if x['review']]
        vs = sorted({r['verdict'] for r in rs})
        v['review'] = None if not rs else {'verdict': 'fog' if 'fog' in vs else '/'.join(vs),
                                           'reason': ' | '.join(f"{x['key']}: {x['review']['verdict']}: {x['review']['reason']}"
                                                                for x in v['evidence']['events'] if x['review']),
                                           'by': rs[0]['by']}
        v['status'] = v['review']['verdict'] if v['review'] else 'unreviewed'
    for video, at, name in LEVEL_REFS:
        row, st = _level_row(video, at, name)
        if row is not None:
            rows.append(row)
            print(f'  {name}: {st}')
    sheets = _write_sheets(rows, 'level')
    json.dump({'meta': {'script': 'analysis/scripts/fx_review.py level', 'sheets': sheets,
                        'note': 'not applied; keyed by line key (video|t of _src); the playfxstate state number (0/1/2) '
                                'is not established, so command stays null. Reference rows (cl_lib_b04) at the end '
                                'of the last sheet.'}, 'lines': out},
              open(OV_LEVEL, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('wrote', OV_LEVEL, len(out), 'lines', collections.Counter(v['status'] for v in out.values()), sheets)


def cmd_foglabels(a):
    """The labelled black-fog runs (_src.effect): each run's first line, every sighting, frames from 3 s before the line
    to 3.5 s after, with the level split found on that sighting."""
    import fx_level
    lm = json.load(open(fx_level.OUT, encoding='utf-8'))['lines']
    lines = line_index()
    rows, runs = [], []
    for i, l in enumerate(lines):
        if 'fog' in l['effect'] and not (i and lines[i - 1]['section'] == l['section'] and 'fog' in lines[i - 1]['effect']):
            n = 1
            while i + n < len(lines) and lines[i + n]['section'] == l['section'] and 'fog' in lines[i + n]['effect']:
                n += 1
            runs.append((l, n))
    print(len(runs), 'fog runs')
    out = []
    for l, n in runs:
        for k in l['sightings']:
            video, t = k.rsplit('|', 1)
            t = float(t)
            r = (lm.get(k) or {}).get('dark')
            sp = '-' if not r else '%+.1fs d %+.2f' % (r['start'], r['d'])
            head = f"{l['section'][:-5]}:{l['scenario_id']} (run of {n}) {k}  split {sp}"
            row, st = _level_row(video, t, head, extra_at=(-3.0, -2.0, -1.0, -0.3, 0.5, 1.5, 3.5))
            if row is None:
                continue
            rows.append(row)
            out.append({'line': l['key'], 'section': l['section'], 'scenario_id': l['scenario_id'], 'run': n,
                        'sighting': k, 'split_start': r and r['start'], 'd': r and r['d'], 'levels_at_t': st})
            print(' ', head, st, flush=True)
    sheets = _write_sheets(rows, 'foglabels')
    path = os.path.join(ROOT, 'archive', 'detect', 'fx_foglabel_review.json')
    prev = json.load(open(path, encoding='utf-8'))['lines'] if os.path.exists(path) else {}
    verdicts = given(a)
    ov = {}
    for l, n in runs:
        lk = l['key']
        review = prev.get(lk, {}).get('review')
        if lk in verdicts:
            review = {'verdict': verdicts[lk], 'reason': verdicts.get(lk + '#reason', ''), 'by': a.reviewer}
        ov[lk] = {'section': l['section'], 'scenario_id': l['scenario_id'], 'effect': l['effect'], 'run': n,
                  'evidence': {'sightings': [x for x in out if x['line'] == lk]}, 'review': review,
                  'status': review['verdict'] if review else 'unreviewed'}
    json.dump({'meta': {'script': 'analysis/scripts/fx_review.py foglabels', 'sheets': sheets,
                        'note': 'the first line of each labelled black-fog run (_src.effect): is the fog onset there? '
                                'verdicts: on time, late (the fog enters on an earlier line), continuation (the fog is '
                                'already on screen: the run is split by unlabelled lines), wrong (no fog)'}, 'lines': ov},
              open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('wrote', path, collections.Counter(v['status'] for v in ov.values()), sheets)


# --- white flashes (fx_flash02 onsets) ---------------------------------------------------------------------------

OV_FLASH = os.path.join(ROOT, 'archive', 'detect', 'fx_flash_review.json')
# the client's adv_ef_flash02 (library cl_lib_b01 42.7 s): the whole panel goes white (top bar 143 -> 235, UI bar
# 148 -> 218, bubble 72 -> 235) at the line's start and fades in about 0.4 s; flash01 / flash03 are a starburst over the
# middle that leaves the top bar and the UI bar as they were
WREG = {'top': np.s_[0:20, 20:185], 'bubble': np.s_[22:56, 30:180], 'ui': np.s_[244:270, :], 'mid': np.s_[60:240, 72:132],
        'edge': np.s_[60:240, list(range(0, 40)) + list(range(164, 204))]}


def flash_stats(F, i0):
    """Per region: grey level before (median of the 0.5 s before the onset) and at the brightest frame after it."""
    g = F.astype(np.float32).mean(-1)
    whole = np.stack([g[(slice(None),) + r].reshape(len(g), -1).mean(1) for r in WREG.values()], 1)
    pk = i0 + int(np.argmax(whole[i0:i0 + 30].mean(1)))
    b = np.median(whole[max(i0 - 15, 0):max(i0, 1)], axis=0)
    return pk, {k: [round(float(b[j])), round(float(whole[pk, j]))] for j, k in enumerate(WREG)}


def cmd_flash(a):
    res = json.load(open(a.file, encoding='utf-8'))['events']
    sm = json.load(open(detect_fx.OUT_EVENTS, encoding='utf-8'))['sight_meta']
    known = fx_library._known()
    lines = line_index()
    by_sight = {k: l for l in lines for k in l['sightings']}
    cands = []
    for r in res:
        m = sm.get(r['key'])
        if m is None or r['key'] not in by_sight:   # a sighting no line holds now (01_72eR71cgL-o|413.500,
            continue                                  # 08_WvmNEhkuZVs|1065.667: 2026-11-24, after rebuilds)
        if (m['section'], m['scenario_id']) in known:
            continue
        k, v, ld = fx_library.lead(r)
        if k == a.cls and ld >= a.min_lead:
            cands.append((ld, v, r))
    cands.sort(key=lambda x: (-x[0], -x[1]))
    print(len(cands), f'onsets of {a.cls} with lead >= {a.min_lead} on lines with no known effect')
    prev = json.load(open(OV_FLASH, encoding='utf-8'))['lines'] if os.path.exists(OV_FLASH) else {}
    verdicts = given(a)
    rows, out = [], {}
    for n, (ld, v, r) in enumerate(cands):
        video = r['key'].rsplit('|', 1)[0]
        on = float(r['onset'])
        w0 = max(on - 0.6, 0)
        F = detect_fx.decode(video, w0, 2.4, None)
        if not len(F):
            continue
        i0 = int(round((on - w0) * detect_fx.FPS))
        pk, st = flash_stats(F, i0)
        l = by_sight[r['key']]
        whole = all(st[k][1] - st[k][0] >= a.rise for k in ('top', 'bubble', 'ui', 'mid'))
        tiles = [_tile(F[min(max(pk + d, 0), len(F) - 1)], f'{(pk + d) / detect_fx.FPS + w0 - on:+.2f}s')
                 for d in (-9, -2, 0, 3, 6, 12, 24)]
        rows.append(_label(np.hstack(tiles), f"#{n} {l['section'][:-5]}:{l['scenario_id']} {r['key']} +{r['start']:.1f}s lead "
                                             f"{ld:+.2f} se {l['se'] or '-'} | " +
                                             ' '.join(f"{k} {b}>{p}" for k, (b, p) in st.items())))
        lk = l['key']
        ek = f"{r['key']}@{r['start']:.1f}"
        old = {x['key']: x.get('review') for x in (prev.get(lk, {}).get('evidence') or {}).get('onsets', [])}
        rv = old.get(ek)
        if ek in verdicts:
            rv = {'verdict': verdicts[ek], 'reason': verdicts.get(ek + '#reason', ''), 'by': a.reviewer}
        elif rv is None and a.auto and a.cls == 'fx_flash02' and whole:
            # every whole-panel fx_flash02 onset reviewed so far was the client's flash02 (chapter 1: 24 of 24; chapter 2:
            # 2 of 2; the one not whole-panel was a lamp brightening). Only flash02 whitens the bars too (cl_lib_b01)
            rv = {'verdict': 'flash02', 'reason': 'whole-panel white (top bar, bubble, UI bar and picture each brighten by '
                                                  f'>= {a.rise} grey levels)', 'by': 'rule: whole-panel fx_flash02 (fx_review.py flash --auto)'}
        evd = {'key': ek, 'n': n, 'sighting': r['key'], 'onset': on, 'start': r['start'], 'score': v, 'lead': round(ld, 3),
               'levels': st, 'whole_panel': whole, 'review': rv}
        e = out.setdefault(lk, {'section': l['section'], 'scenario_id': l['scenario_id'], 'se': l['se'], 'text': l['text'],
                                'class': 'playfx_flash', 'command': None, 'slot': 2,
                                'evidence': {'rule': f'{a.cls} onset leading the no-effect classes by >= {a.min_lead}; '
                                                     f'whole panel = top bar, bubble, UI bar and middle all brighten '
                                                     f'by >= {a.rise} grey levels at the peak (the client\'s flash02 does)',
                                             'onsets': []}, 'review': None, 'status': None})
        e['evidence']['onsets'].append(evd)
        print(f"  #{n} {l['section'][:-5]}:{l['scenario_id']} {r['key']} start {r['start']:+.1f} lead {ld:+.2f} se "
              f"{l['se'] or '-'} whole {whole} {st}", flush=True)
    for v in out.values():
        rs = [x['review'] for x in v['evidence']['onsets'] if x['review']]
        vs = sorted({x['verdict'] for x in rs})
        v['review'] = None if not rs else {'verdict': '/'.join(vs), 'by': rs[0]['by'],
                                           'reason': ' | '.join(f"{x['key']}: {x['review']['verdict']}: {x['review']['reason']}"
                                                                for x in v['evidence']['onsets'] if x['review'])}
        v['status'] = v['review']['verdict'] if v['review'] else 'unreviewed'
        acc = [x for x in v['evidence']['onsets'] if x['review'] and x['review']['verdict'] == 'flash02']
        v['command'] = 'playfx,adv_ef_flash02' if acc else None
    sheets = _write_sheets(rows, f'flash_{a.cls}')
    json.dump({'meta': {'script': 'analysis/scripts/fx_review.py flash', 'file': os.path.relpath(a.file, ROOT),
                        'sheets': sheets, 'note': 'not applied; keyed by line key (video|t of _src). Slot 2: the flash comes with the text already on screen (1-8 s into the line), which is after command[1]; a wait before it is likely and not measured. The slot and the '
                                                  'moment in the line (the flash comes at the line start in the client) '
                                                  'are not checked against the recordings'}, 'lines': merged(OV_FLASH, out, also=lambda v: not v['evidence']['rule'].startswith(a.cls + ' '))},
              open(OV_FLASH, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('wrote', OV_FLASH, len(out), 'lines', collections.Counter(v['status'] for v in out.values()), sheets)


# --- whole-panel white runs from the proxies (the flash02 sweep) --------------------------------------------------

OV_WHITE = os.path.join(ROOT, 'archive', 'detect', 'fx_white_review.json')
# WREG on the 51x68 proxy (1/4 of the 204x270 frame in each direction)
PREG = {'top': np.s_[0:5, 5:46], 'bubble': np.s_[6:14, 8:45], 'ui': np.s_[61:68, :], 'mid': np.s_[15:60, 18:33],
        'edge': np.s_[15:60, list(range(0, 10)) + list(range(41, 51))]}
WHITE = 200                                   # every region at least this grey: the client's flash02 peaks at 218-254
WHITE_MAX_RUN = 5                             # proxy frames (15 fps): flash02 is white for 0.1-0.2 s; longer runs are
                                              # fades, title cards and battle screens
WHITE_BASE = 150                              # the picture before it is darker than this (a flash, not a white scene)


def white_runs(video):
    """[(time of the first white proxy frame, run length, baseline grey, peak darkest-region grey)] of one recording."""
    px = fx_proxy.Proxy(video)
    S, s0 = px.window(0, px.n * fx_proxy.STEP / detect_fx.FPS + 1)
    px.close()
    g = S.mean(-1)
    reg = np.stack([g[(slice(None),) + r].reshape(len(g), -1).mean(1) for r in PREG.values()], 1)
    lo = reg.min(1)
    out, i = [], 0
    dt = fx_proxy.STEP / detect_fx.FPS
    while i < len(lo):
        if lo[i] < WHITE:
            i += 1
            continue
        j = i
        while j < len(lo) and lo[j] >= WHITE:
            j += 1
        base = float(np.median(reg[max(i - 8, 0):max(i - 1, 1)].mean(1)))
        out.append((round(s0 + i * dt, 3), j - i, round(base, 1), round(float(lo[i:j].max()), 1)))
        i = j
    return out


# a white run whose scene card starts this soon after it is the wash into the scene title (chapters 1-2's reviewed
# sweeps: 55 of 55 called so were title transitions, 2 titles fall outside; at 2 s one flash02 comes in)
TITLE_AFTER = 1.5
BEFORE_TEXT = 1.8                             # s: a white this soon before a line's text is that line's


def scene_card_starts():
    """{video: [start of each scene card or CLEAR card]} from every scene_cards file (scene_cards.py)."""
    out = collections.defaultdict(list)
    for p in [os.path.join(ROOT, 'archive', 'scene_cards.json'), os.path.join(ROOT, 'archive', 'scene_cards_sb.json')] + \
            sorted(glob.glob(os.path.join(ROOT, 'archive', 'scene_cards_s[bt]_ch*.json'))):
        if os.path.exists(p):
            for v, evs in json.load(open(p, encoding='utf-8')).items():
                out[v] += [e['start'] for e in evs]
    return out


def cmd_whites(a):
    sm = json.load(open(detect_fx.OUT_EVENTS, encoding='utf-8'))['sight_meta']
    lines = line_index()
    own = {k: l for l in lines for k in l['sightings']}
    by_video = collections.defaultdict(list)          # video -> [(t, end, sighting key)] of non-movie sightings
    for k, m in sm.items():
        if k in own and not m.get('movie'):
            v, t = k.rsplit('|', 1)
            by_video[v].append((float(t) - 0.3, float(t) + (m.get('dur') or 0) + 0.2, k))
    # lines inserted after the survey (hidden bubbles) have no sight_meta: their window runs to the next line's text
    starts = collections.defaultdict(list)            # video -> [(t, sighting key)] of every line sighting
    for k in own:
        v, t = k.rsplit('|', 1)
        starts[v].append((float(t), k))
    for v, xs in starts.items():
        xs.sort()
        for i, (t, k) in enumerate(xs):
            if k not in sm:
                nxt = xs[i + 1][0] if i + 1 < len(xs) else t + fx_library.BODY
                by_video[v].append((t - 0.3, min(nxt - 0.3, t + fx_library.BODY), k))
    done = set()
    for f in (OV_FLASH, OV_SOUND):
        if os.path.exists(f):
            done |= {lk for lk, v in json.load(open(f, encoding='utf-8'))['lines'].items() if v.get('command')}
    vids = sorted(v for v in fx_proxy.videos_all() if not v.startswith('cl_'))
    if CHAPTERS is not None:            # the chapter's recordings only (another chapter's may have no proxies yet)
        seen = {k.rsplit('|', 1)[0] for k in own}
        vids = [v for v in vids if v in seen]
    hist = collections.Counter()
    cand = collections.defaultdict(list)
    n_runs = 0
    for v in vids:
        for t, run, base, peak in white_runs(v):
            n_runs += 1
            hist[(min(run, 8), base < WHITE_BASE)] += 1
            if run > WHITE_MAX_RUN or base >= WHITE_BASE:
                continue
            # a flash just before a bubble's text belongs to that line (the client plays it before the text), whatever
            # window of the line before still covers it (chapter 6: the white and the slashes between two bubbles)
            soon = [(t1, k) for t1, k in starts[v] if -0.1 <= t1 - t <= BEFORE_TEXT]
            hit = [k for a0, a1, k in by_video[v] if a0 <= t <= a1]
            if soon:
                k = min(soon)[1]
            elif hit:
                k = max(hit, key=lambda k: float(k.rsplit('|', 1)[1]))
            else:
                hist['outside a line'] += 1
                continue
            cand[own[k]['key']].append({'sighting': k, 't': t, 'start': round(t - float(k.rsplit('|', 1)[1]), 2),
                                        'run': run, 'base': base, 'peak': peak})
    print(f'{n_runs} white runs; (run length capped at 8, darker baseline): count', sorted(
        (k, c) for k, c in hist.items() if k != 'outside a line'), '; short runs outside any line window:',
        hist['outside a line'])
    print(len(cand), 'lines with a short white run inside a line window;', len(set(cand) & done),
          'of them already have a reviewed effect command')
    prev = json.load(open(OV_WHITE, encoding='utf-8'))['lines'] if os.path.exists(OV_WHITE) else {}
    verdicts = given(a)
    lpos = {l['key']: l for l in lines}
    rows, out = [], {}
    cards = scene_card_starts() if a.auto else {}
    order = sorted(cand, key=lambda lk: (lpos[lk]['section'], lpos[lk]['scenario_id']))
    for n, lk in enumerate(order):
        l, runs = lpos[lk], cand[lk]
        r0 = runs[0]
        video = r0['sighting'].rsplit('|', 1)[0]
        w0 = max(r0['t'] - 0.6, 0)
        F = detect_fx.decode(video, w0, 2.2, None)
        if len(F):
            i0 = int(round((r0['t'] - w0) * detect_fx.FPS))
            tiles = [_tile(F[min(max(i0 + d, 0), len(F) - 1)], f'{(i0 + d) / detect_fx.FPS + w0 - r0["t"]:+.2f}s')
                     for d in (-12, -2, 1, 5, 9, 18, 36)]
            rows.append(_label(np.hstack(tiles), f"#{n} {l['section'][:-5]}:{l['scenario_id']} {r0['sighting']} +{r0['start']:.1f}s "
                                                 f"run {r0['run']} base {r0['base']:.0f} se {l['se'] or '-'} sightings with white "
                                                 f"{len({x['sighting'] for x in runs})}/{len(l['sightings'])}"
                                                 f"{'  REVIEWED' if lk in done else ''}"))
        review = (prev.get(lk) or {}).get('review')
        if lk in verdicts:
            review = {'verdict': verdicts[lk], 'reason': verdicts.get(lk + '#reason', ''), 'by': a.reviewer}
        elif review is None and a.auto and any(0 <= c - r0['t'] <= TITLE_AFTER for c in cards.get(video, [])):
            review = {'verdict': 'title transition', 'reason': f'a scene card starts within {TITLE_AFTER} s after the white run',
                      'by': 'rule: white run before a scene card (fx_review.py whites --auto)'}
        out[lk] = {'section': l['section'], 'scenario_id': l['scenario_id'], 'se': l['se'], 'text': l['text'], 'n': n,
                   'class': 'playfx_flash', 'already_reviewed': lk in done,
                   'command': 'playfx,adv_ef_flash02' if review and review['verdict'].startswith('flash02') else None,
                   'evidence': {'rule': f'every region of the proxy >= {WHITE} grey for <= {WHITE_MAX_RUN} frames (15 fps) '
                                        f'after a picture darker than {WHITE_BASE}, inside [t - 0.3, t + dur + 0.2] of a '
                                        'non-movie sighting', 'runs': runs},
                   'review': review, 'status': review['verdict'] if review else 'unreviewed'}
    sheets = _write_sheets(rows, 'whites', per=12)
    json.dump({'meta': {'script': 'analysis/scripts/fx_review.py whites', 'sheets': sheets,
                        'note': 'not applied by itself; review_commands.py reads verdicts flash02*. Keyed by line key'},
               'lines': merged(OV_WHITE, out)}, open(OV_WHITE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('wrote', OV_WHITE, len(out), 'lines', collections.Counter(v['status'] for v in out.values()), sheets)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('se'); s.add_argument('--se', default='cutin_item01')
    s.add_argument('--with-command', action='store_true', help='also lines that have a cut-in command (a check)')
    s.add_argument('--verdict', nargs='*', default=[], help='line_key=verdict and line_key#reason=text, from the sheet')
    s.add_argument('--verdicts', help='JSON file {key: [verdict, reason]} (review_lines.py export: effect_verdicts.json)')
    s.add_argument('--keys', nargs='*', help='sighting keys (video|t) instead of the se prior')
    s.add_argument('--out', help=f'overlay (default {os.path.relpath(OV_CUTIN, ROOT)})'); s.add_argument('--sheet')
    s.add_argument('--reviewer', default='model review of the contact sheet (a candidate until a human confirms)')
    s.add_argument('--reuse', action='store_true', help='keep the stored evidence and sheets; recompute verdicts only')
    r = sub.add_parser('rank'); r.add_argument('--file', default=fx_library.RMATCH); r.add_argument('--top', type=int, default=16)
    r.add_argument('--classes', nargs='*'); r.add_argument('--min-lead', type=float, default=0.1)
    r.add_argument('--sheets', type=int, default=8, help='classes with a sheet (most onsets over min-lead first)')
    so = sub.add_parser('sounds'); so.add_argument('--file', default=fx_library.RMATCH); so.add_argument('--top', type=int, default=3)
    so.add_argument('--min-lead', type=float, default=0.1)
    so.add_argument('--review', action='store_true', help='also a sheet and overlay of the lines with a short-effect lead')
    so.add_argument('--verdict', nargs='*', default=[], help='line_key=verdict and line_key#reason=text, from the sheet')
    so.add_argument('--verdicts', help='JSON file {key: [verdict, reason]} (review_lines.py export: effect_verdicts.json)')
    so.add_argument('--reviewer', default='model review of the contact sheet (a candidate until a human confirms)')
    lv =sub.add_parser('level'); lv.add_argument('--thr', type=float, default=0.5)
    lv.add_argument('--margin', type=float, default=0.05); lv.add_argument('--dmin', type=float, default=0.5)
    lv.add_argument('--verdict', nargs='*', default=[], help='line_key=verdict and line_key#reason=text, from the sheet')
    lv.add_argument('--verdicts', help='JSON file {key: [verdict, reason]} (review_lines.py export: effect_verdicts.json)')
    lv.add_argument('--reviewer', default='model review of the contact sheet (a candidate until a human confirms)')
    f2 = sub.add_parser('flash'); f2.add_argument('--file', default=fx_library.RMATCH)
    f2.add_argument('--cls', default='fx_flash02'); f2.add_argument('--min-lead', type=float, default=0.1)
    f2.add_argument('--rise', type=float, default=30, help='grey levels every region must brighten for a whole-panel flash')
    f2.add_argument('--verdict', nargs='*', default=[], help='onset_key=verdict and onset_key#reason=text (key video|t@start)')
    f2.add_argument('--verdicts', help='JSON file {key: [verdict, reason]} (review_lines.py export: effect_verdicts.json)')
    f2.add_argument('--reviewer', default='model review of the contact sheet (a candidate until a human confirms)')
    wh = sub.add_parser('whites')
    wh.add_argument('--verdict', nargs='*', default=[], help='line_key=verdict and line_key#reason=text, from the sheet')
    wh.add_argument('--verdicts', help='JSON file {key: [verdict, reason]} (review_lines.py export: effect_verdicts.json)')
    wh.add_argument('--reviewer', default='model review of the contact sheet (a candidate until a human confirms)')
    fl = sub.add_parser('foglabels')
    fl.add_argument('--verdict', nargs='*', default=[], help='line_key=verdict and line_key#reason=text, from the sheet')
    fl.add_argument('--verdicts', help='JSON file {key: [verdict, reason]} (review_lines.py export: effect_verdicts.json)')
    fl.add_argument('--reviewer', default='model review of the contact sheet (a candidate until a human confirms)')
    for q in (f2, wh):
        q.add_argument('--auto', action='store_true', help='apply the measured rules to unreviewed entries (flash: whole-panel '
                                                           'fx_flash02 -> flash02; whites: before a scene card -> title transition)')
    for q in (so, f2, wh):
        q.add_argument('--chapter', type=int, action='append', help="only this chapter's lines (repeatable); the others are kept")
        q.add_argument('--all', action='store_true', help='every chapter (rewrites a locked chapter\'s entries too)')
    a = ap.parse_args()
    global CHAPTERS
    if a.cmd in ('sounds', 'flash', 'whites'):
        if not a.all and not a.chapter:
            sys.exit('give --chapter N (or --all): this review rewrites its whole overlay')
        CHAPTERS = None if a.all else set(a.chapter)
    {'se': cmd_se, 'rank': cmd_rank, 'sounds': cmd_sounds, 'level': cmd_level, 'foglabels': cmd_foglabels,
     'flash': cmd_flash, 'whites': cmd_whites}[a.cmd](a)


if __name__ == '__main__':
    main()
