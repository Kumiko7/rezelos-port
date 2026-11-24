"""Expected change in the residual pass rate from the D7-gaps proposals, on a fixed sample of spans.

Writes two scratch copies of the annotated lines (never the published files):
  before   AUDIO_ANN as given (a snapshot of archive/rebuild/annotated)
  after    the same with the proposals applied the way the apply rule would:
           voice   placed clips of archive/detect/voice_gaps.json (confidence in --conf) set as the
                   line's voice (a cue there is replaced: one voice field)
           music   archive/detect/music_fixes.json, if present: bg_music / stopbgm per line key
Then runs audio_mix.py on the recordings that show a changed line, once per copy, and compares the
judged spans (audio_report.judge) keyed by (video, t).

usage: estimate_audio_gaps.py <scratch_dir> [--conf high,medium] [--what voice,music]
"""
import collections, glob, json, os, re, shutil, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio_cache import ARCHIVE, ROOT                       # noqa: E402
from audio_report import judge                              # noqa: E402

PY = os.path.join(ROOT, '.venv', 'Scripts', 'python.exe')


def kuria_videos(ann):
    vids = set()
    for p in glob.glob(os.path.join(ann, 'ch00*_s*[0-9].json')):
        for x in json.load(open(p, encoding='utf-8')):
            s = x.get('_src') or {}
            for c in s.get('copies') or ([{'video': s['video']}] if s.get('t') is not None else []):
                if c['video'][:2].isdigit():
                    vids.add(c['video'])
    return vids


def restart_timeline(tl):
    """playback rule under test: a section's first line whose bg_music names the track already playing
    restarts it from position 0 (05 1002/1 at 593.8 s, 06 1029/1 at 454.2 s: both restart, fingerprints
    'fresh'). audio_mix.timeline keeps the track running when the name is the same."""
    import audio_mix as am
    D = am.load_data()
    sp = tl['spans']
    new = []
    for k, s in enumerate(sp):
        if k and sp[k - 1]['sec'] == s['sec']:
            continue
        x = D['secs'][s['sec']][s['i']]
        name = x['bg_music'].strip()
        if not name or 'stopbgm' in name:
            continue
        for e in tl['events']:
            if e['kind'] == 'bgm' and e['name'] == name and e['t'] < s['t0'] - 0.01 and (e['end'] is None or e['end'] > s['t0'] + 0.01):
                new.append({**e, 't': s['t0'], 'span': k, 'why': 'section restart'})
                e['end'] = s['t0']
    tl['events'] = sorted(tl['events'] + new, key=lambda e: e['t'])
    return tl


def _init(ann, restart):
    os.environ['AUDIO_ANN'] = ann
    os.environ.pop('AUDIO_PRE_OVERLAY', None)
    import audio_mix as am
    if restart:
        orig = am.timeline
        am.timeline = lambda v: restart_timeline(orig(v))


def _one(v):
    import audio_mix as am
    return am.one(v)


def mix_all(vids, ann, restart, workers=4):
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(workers, initializer=_init, initargs=(ann, restart)) as ex:
        return dict(ex.map(_one, vids))


def main():
    a = sys.argv[1:]
    out = a[0]
    conf = set((a[a.index('--conf') + 1] if '--conf' in a else 'high,medium').split(','))
    what = set((a[a.index('--what') + 1] if '--what' in a else 'voice,music').split(','))
    src = os.environ.get('AUDIO_ANN') or os.path.join(ARCHIVE, 'rebuild', 'annotated')
    before, after = os.path.join(out, 'before'), os.path.join(out, 'after')
    for d in (before, after):
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
        for p in glob.glob(os.path.join(src, 'ch00*_s*[0-9].json')):
            shutil.copy(p, d)
    secs = {int(re.findall(r'_s(\d+)\.json$', p)[0]): p for p in glob.glob(os.path.join(after, 'ch00*_s*[0-9].json'))}
    data = {s: json.load(open(p, encoding='utf-8')) for s, p in secs.items()}
    changed = set()                                    # (sec, sid)
    if 'voice' in what:
        for p in json.load(open(os.path.join(ARCHIVE, 'detect', 'voice_gaps.json'), encoding='utf-8'))['placed']:
            if p['confidence'] not in conf:
                continue
            x = next(x for x in data[p['sec']] if x['scenario_id'] == p['sid'])
            assert [x['_src']['video'], x['_src']['t']] == p['key'] or p['key'] in [[c['video'], c['t']] for c in x['_src'].get('copies', [])]
            x['voice'] = p['clip']
            changed.add((p['sec'], p['sid']))
    mf = os.path.join(ARCHIVE, 'detect', 'music_fixes.json')
    if 'music' in what and os.path.exists(mf):
        for f in json.load(open(mf, encoding='utf-8'))['fixes']:
            x = next(x for x in data[f['sec']] if x['scenario_id'] == f['sid'])
            if f['set'] == 'stopbgm':
                if 'stopbgm' not in x['command'][1].lower():
                    x['command'][1] = ('stopbgm<br>' + x['command'][1]) if x['command'][1] else 'stopbgm'
                x['bg_music'] = ''
            else:
                x['bg_music'] = f['set']
            changed.add((f['sec'], f['sid']))
    for s, p in secs.items():
        json.dump(data[s], open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    vids = set()
    for s, lines in data.items():
        for x in lines:
            if (s, x['scenario_id']) in changed:
                src_ = x.get('_src') or {}
                for c in src_.get('copies') or [{'video': src_.get('video')}]:
                    if c.get('video'):
                        vids.add(c['video'])
    vids = sorted(vids)
    restart = '--restart-at-section' in a
    if restart:                                      # a playback rule: every recording with a section change is affected
        vids = sorted({v for v in vids} | {v for v in kuria_videos(src)})
    print(len(changed), 'lines changed, in', len(vids), 'recordings', '(+ section restart rule)' if restart else '', flush=True)
    res = {}
    for name, d in (('before', before), ('after', after)):
        rep = os.path.join(out, name + '.json')
        if os.path.exists(rep):
            os.remove(rep)
        res[name] = mix_all(vids, d, restart and name == 'after')
        json.dump(res[name], open(rep, 'w', encoding='utf-8'), ensure_ascii=False)
    tab = collections.Counter()
    moved = []
    for v in vids:
        b = {tuple(s['key']): s for s in res['before'][v]['spans']}
        af = {tuple(s['key']): s for s in res['after'][v]['spans']}
        kind = 'sb' if v.startswith(('sb_', 'st_')) else 'kuria'
        for k, s in b.items():
            if k not in af:
                continue
            j0, j1 = judge(s), judge(af[k])
            if j0 is None:
                continue
            tab[kind + ' spans'] += 1
            tab[kind + ' pass before'] += j0
            tab[kind + ' pass after'] += j1
            hit = (s['sec'], s['sid']) in changed
            if hit:
                tab[kind + ' changed-line spans'] += 1
                tab[kind + ' changed-line pass before'] += j0
                tab[kind + ' changed-line pass after'] += j1
            if j0 != j1:
                moved.append({'key': list(k), 'sec': s['sec'], 'sid': s['sid'], 'changed_line': hit, 'before': s['mad_db'],
                              'after': af[k]['mad_db'], 'pass_after': j1})
    summ = {'conf': sorted(conf), 'what': sorted(what), 'lines_changed': len(changed), 'recordings': vids,
            'counts': dict(tab), 'moved': moved}
    json.dump(summ, open(os.path.join(out, 'estimate.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps(dict(tab), ensure_ascii=False))
    print('spans that flipped:', collections.Counter((m['changed_line'], m['pass_after']) for m in moved))


if __name__ == '__main__':
    main()
