"""What a chapter still needs after its automatic stages (2026-11-22): one report the chapter pipeline's final stage
writes, and the manual and Haiku steps start from (docs/notes/x4-chapter-pipeline.md).

Sections of the report:
  structure       check_structure.py's hard errors for the chapter (from its json)
  dead ends       find_dead_ends.py on the chapter: gaps (a FINISH no recording carried on) and route ends
  progression     build_data.py's checks for the chapter: route conditions no reachable END meets, choice keys that
                  lock no option (viewer-locks-chart.md)
  wrong section   lines filed under a section none of whose recordings shows them: every sighting comes from
                  recordings whose playlist title names another section (2026-11-22: 2013 held 65 lines of 2012's
                  使用人の日々; chapter 3's 第12話 recordings read as 3047 / 3049). A rebuild fixes these, not an override
  left to review  what no measured rule decided: quake events without a verdict, flash / white / sound entries
                  unreviewed or unclear, text fixes held for review, fog labels with no fog decision. These go to the
                  the manual pass's step 6 (review_lines.py events / effects, x4-chapter-pipeline.md)

usage: chapter_report.py <N> [--out archive/detect/batch/ch<N>/report.txt]
       chapter_report.py wrong-sections <annotated dir> <N>      the wrong-section check alone (any annotated copy)
"""
import collections, glob, importlib.util, json, os, re, subprocess, sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
A = os.path.join(ROOT, 'archive')
D = os.path.join(A, 'detect')
BASE = os.path.join(A, 'server', 'common_GetBaseData', 'type=Adv,key=0.decoded.json')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # python -I leaves the script's folder out
import rec_source  # noqa: E402

PY = [os.path.join(ROOT, '.venv', 'Scripts', 'python.exe'), '-I', '-X', 'utf8']


def clean(s):
    return re.sub(r'\[♪\]|[♪\s]', '', s or '')


def playlist_sections(n, src=None):
    """{video: {section ids}} from the chapter's playlist titles: 「【…】<route> 第N話[-前編] <title>【…】」 matched to the master
    data's (route_name, name). A title naming two routes (「本編（IFルート：監獄王）」) maps to both; an unmatched title
    to nothing (its lines are not judged)."""
    base = json.load(open(BASE, encoding='utf-8'))
    secs = [s for c in base['AdventureSection'] if c['chapter_id'] == n for s in c['section_list']]
    by = collections.defaultdict(set)
    for s in secs:
        by[(clean(s['route_name']), clean(s['name']))].add(s['id'])
    src = src or rec_source.chapter_source(n)
    if src == 'st':          # its titles word routes their own way: the X1 map (map_sources.py) has them matched
        out = collections.defaultdict(set)
        mine = {s['id'] for s in secs}
        for sid, e in json.load(open(os.path.join(A, 'sources.json'), encoding='utf-8'))['sections'].items():
            if int(sid) in mine:
                for x in e['sources']:
                    if x['channel'] == 'rezeros_story':
                        out['st_' + x['id']].add(int(sid))
        return dict(out)
    pl = rec_source.playlist(n, src)
    out = {}
    for row in open(pl, encoding='utf-8') if os.path.exists(pl) else []:
        parts = row.rstrip('\n').split('|')
        if len(parts) < 3:
            continue
        vid, title = 'sb_' + parts[0], parts[2]
        m = re.search(r'】\s*(.+?)\s+(第\d+話(?:-[前後]編)?)', title)
        if not m:
            continue
        routes = [r for r in re.split(r'[（）()]', m[1]) if r.strip()]
        hit = set()
        for r in routes:
            hit |= by.get((clean(r), clean(m[2])), set())
        if hit:
            out[vid] = hit
    return out


def wrong_sections(ann, n):
    """[(section, [ids], {sections the recordings are titled})] of lines none of whose recordings belongs to the section."""
    vsec = playlist_sections(n)
    out = []
    for p in sorted(glob.glob(os.path.join(ann, f'ch{n:03d}_s*[0-9].json'))):
        sid = int(re.search(r'_s(\d+)\.json$', p)[1])
        bad, where = [], set()
        for x in json.load(open(p, encoding='utf-8')):
            src = x.get('_src') or {}
            vids = {c['video'] for c in src.get('copies') or []} | ({src['video']} if src.get('video') else set())
            known = [v for v in vids if v in vsec]
            if known and len(known) == len(vids) and not any(sid in vsec[v] for v in known):
                bad.append(x['scenario_id'])
                for v in known:
                    where |= vsec[v]
        if bad:
            out.append((sid, bad, sorted(where)))
    return out


def ranges(ids):
    ids, out = sorted(ids), []
    for i in ids:
        if out and i == out[-1][1] + 1:
            out[-1][1] = i
        else:
            out.append([i, i])
    return ', '.join(f'{a}' if a == b else f'{a}-{b}' for a, b in out)


def progression_issues(n):
    spec = importlib.util.spec_from_file_location('build_data', os.path.join(ROOT, 'viewer', 'tools', 'build_data.py'))
    bd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bd)
    import io, contextlib
    base = json.load(open(BASE, encoding='utf-8'))
    rebuilt = {os.path.basename(p) for p in glob.glob(os.path.join(A, 'rebuild', 'annotated', 'ch*_s*.json'))}
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        bd.progression(base, rebuilt)
    lines = buf.getvalue().splitlines()
    # the chapter's lines: a section id (3042) or a scene id (3041 0031, in the keys' lines)
    mine = [l.strip() for l in lines[1:] if re.search(rf'\b{n}\d{{3}}(\d{{4}})?\b', l)]
    return mine


def left_to_review(n):
    pre = f'ch{n:03d}_'
    out = collections.Counter()
    q = json.load(open(os.path.join(D, 'quake_review.json'), encoding='utf-8'))['lines']
    for v in q.values():
        if v['section'].startswith(pre):
            for e in v['events']:
                if not (e.get('review') or {}).get('verdict'):
                    out['quake events without a verdict'] += 1
                elif e['review']['verdict'] == 'hold':
                    out['quake events held'] += 1
    for name, label, open_states in (('fx_flash_review.json', 'flash candidates', ('unreviewed',)),
                                     ('fx_white_review.json', 'white sweeps', ('unreviewed', 'unclear')),
                                     ('fx_sound_review.json', 'sound-effect lines', ('unreviewed',))):
        p = os.path.join(D, name)
        for v in (json.load(open(p, encoding='utf-8'))['lines'] if os.path.exists(p) else {}).values():
            if v['section'].startswith(pre) and v.get('status') in open_states:
                out[f'{label} {v["status"]}'] += 1
    tf = json.load(open(os.path.join(D, 'text_fix.json'), encoding='utf-8'))['lines']
    for v in tf.values():
        if str(v.get('section', ''))[:1] == str(n) and len(str(v.get('section', ''))) == 4 and not v['apply']:
            rv = v.get('review') or []
            if not any(isinstance(r, str) and ':' in r for r in rv) and 'dash' not in rv:
                out['text fixes held for review (' + '+'.join(r for r in rv if ':' not in r) + ')'] += 1
    fog = json.load(open(os.path.join(D, 'fog.json'), encoding='utf-8'))['lines']
    for p in glob.glob(os.path.join(A, 'rebuild', 'annotated', f'{pre}s*[0-9].json')):
        for x in json.load(open(p, encoding='utf-8')):
            src = x.get('_src') or {}
            if 'black_fog' in str(src.get('effect', '')) and f"{src.get('video')}|{src.get('t')}" not in fog:
                out['fog labels with no fog decision'] += 1
    return out


def report(n):
    rows = [f'Chapter {n}: what the automatic stages leave (chapter_report.py)', '']
    sj = os.path.join(D, 'structure_ch01.json' if n <= 1 else f'structure_ch{n}.json')
    if os.path.exists(sj):
        st = json.load(open(sj, encoding='utf-8'))
        hard = {k: v for k, v in st['totals'].items() if k in ('c1_ids', 'c1_trans', 'c2_unreach', 'c2_cycle', 'c3a_replay') and v}
        rows.append(f'structure: hard {hard or "none"}')
    secs = ','.join(sorted({re.search(r'_s(\d+)\.json$', p)[1] for p in glob.glob(os.path.join(A, 'rebuild', 'annotated', f'ch{n:03d}_s*[0-9].json'))}))
    de = subprocess.run(PY + [os.path.join(ROOT, 'analysis', 'scripts', 'find_dead_ends.py'), '--sections', secs],
                        capture_output=True, text=True, encoding='utf-8', cwd=ROOT).stdout.splitlines()
    gaps = [l for l in de if not l.startswith('{') and (' gap' in l or 'unreachable' in l)]
    rows.append(f'dead ends: {de[-1] if de else "?"}')
    rows += [f'  {l}' for l in gaps]
    prog = progression_issues(n)
    rows.append(f'progression: {len(prog)} issue(s)')
    rows += [f'  {l}' for l in prog]
    ws = wrong_sections(os.path.join(A, 'rebuild', 'annotated'), n)
    rows.append(f'wrong section: {sum(len(b) for _, b, _ in ws)} line(s)')
    rows += [f'  {s}: lines {ranges(b)} only in recordings titled {w}' for s, b, w in ws]
    # story clips no published line plays (2026-11-23): place_slot_clips.py places what the numbering and speech decide;
    # the rest are mostly breaths and grunts, or belong to lines the build lost
    asr_p = os.path.join(A, 'voice', f'asr_ch{n:02d}.json')
    if os.path.exists(asr_p):
        clips = set(json.load(open(asr_p, encoding='utf-8')))
        used = set()
        for p in glob.glob(os.path.join(A, 'scenario', f'ch{n:03d}_s*[0-9].json')):
            for x in json.load(open(p, encoding='utf-8')):
                for v in [x.get('voice') or ''] + [b.get('quote_voice') or '' for b in x.get('branch_list', [])]:
                    used |= {c.strip() for c in v.replace('\n', ',').split(',') if c.strip()}
        rows.append(f'story voice clips played nowhere: {len(clips - used)} of {len(clips)} (place_slot_clips.py --chapter {n})')
    lt = left_to_review(n)
    rows.append(f'left to review (manual pass, x4 step 6): {sum(lt.values())}')
    rows += [f'  {k}: {v}' for k, v in sorted(lt.items())]
    return rows


def main():
    a = sys.argv[1:]
    if a and a[0] == 'wrong-sections':
        for s, b, w in wrong_sections(a[1], int(a[2])):
            print(f'{s}: {len(b)} lines ({ranges(b)}) only in recordings titled {w}')
        return
    if not a:
        sys.exit(__doc__)
    n = int(a[0])
    out = a[a.index('--out') + 1] if '--out' in a else os.path.join(D, 'batch', f'ch{n}', 'report.txt')
    rows = report(n)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, 'w', encoding='utf-8').write('\n'.join(rows) + '\n')
    print('\n'.join(rows))
    print('wrote', out)


if __name__ == '__main__':
    main()
