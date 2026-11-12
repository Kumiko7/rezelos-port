"""Publish a rebuild: back up the OCR run, write clean section files into
archive/scenario, keep annotated copies, and write a Markdown report.

usage: finalize_rebuild.py <build_dir> [--out <dir>]

With --out the files go to <dir>/scenario and <dir>/rebuild/annotated instead of archive/, and
the OCR backup and REPORT.md are skipped (a scratch build; check_structure.py <dir>/scenario
then reads the annotated copies next to it).
"""
import glob, json, os, re, shutil, sys, time

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive')
STAMP = time.strftime('%Y%m%d')


def main():
    args = sys.argv[1:]
    out = None
    if '--out' in args:
        i = args.index('--out')
        out = args[i + 1]
        del args[i:i + 2]
    build = args[0]
    # 1. back up everything the OCR run produced
    bk = None
    if out is None:
        bk = os.path.join(ROOT, 'backup', f'ocr_run_{STAMP}')
        os.makedirs(bk, exist_ok=True)
        for d in ('ocr_raw', 'ocr_units'):
            shutil.copytree(os.path.join(ROOT, d), os.path.join(bk, d), dirs_exist_ok=True)
        for f in ('scene_cards.json', 'movie_matches.json', 'movie_subs.json', 'build_report.json', 'voice_report.json',
                  os.path.join('voice', 'asr_ch01.json')):
            shutil.copy2(os.path.join(ROOT, f), os.path.join(bk, os.path.basename(f)))
    # 2. annotated copies (with _src provenance) and clean files for the game
    scen = os.path.join(out, 'scenario') if out else os.path.join(ROOT, 'scenario')
    ann = os.path.join(out, 'rebuild', 'annotated') if out else os.path.join(ROOT, 'rebuild', 'annotated')
    os.makedirs(scen, exist_ok=True)
    shutil.copytree(build, ann, dirs_exist_ok=True)
    rebuilt = []
    for p in sorted(glob.glob(os.path.join(build, 'ch*_s*.json'))):
        name = os.path.basename(p)
        data = json.load(open(p, encoding='utf-8'))
        if not name.endswith('.videos.json'):
            for x in data:
                x.pop('_src', None)
            rebuilt.append(name)
        json.dump(data, open(os.path.join(scen, name), 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    if out is None:
        write_report(ann, rebuilt)
    print('published', len(rebuilt), 'sections to', scen, '; backup', bk)


def write_report(ann, rebuilt):
    build = json.load(open(os.path.join(ROOT, 'build_report.json'), encoding='utf-8'))
    voice = json.load(open(os.path.join(ROOT, 'voice_report.json'), encoding='utf-8'))
    base = json.load(open(os.path.join(ROOT, 'server', 'common_GetBaseData', 'type=Adv,key=0.decoded.json'), encoding='utf-8'))
    names = {s['id']: s for ch in base['AdventureSection'] for s in ch['section_list']}
    scenes = {s['section_id']: s['scene_list'] for s in base['AdventureScene']}
    L = ['# Chapter 0–1 rebuild from gameplay video', '',
         'Sections below were rebuilt from the recordings (video = source of truth for which lines exist, their order, '
         'speaker and text). Server data supplied background/music/character/motion and lines the OCR cannot see '
         '(dash-only bubbles, battle triggers). Originals: `archive/backup/scenario_20261028/`. '
         'Per-line provenance (`_src`): `archive/rebuild/annotated/`.', '',
         '| Section | Name | Route | Lines (server → rebuilt) | Scenes seen / total | Voices | Clips |', '|---|---|---|---|---|---|---|']
    for name in rebuilt:
        sec = int(re.findall(r'_s(\d+)', name)[0])
        b = build['sections'].get(str(sec), {})
        srv = glob.glob(os.path.join(ROOT, 'backup', 'scenario_20261028', f'ch*_s{sec}.json'))
        n_srv = len(json.load(open(srv[0], encoding='utf-8'))) if srv else 0
        new = json.load(open(os.path.join(ann, name), encoding='utf-8'))
        s = names.get(sec, {})
        total = len(scenes.get(sec, []))
        L.append(f"| {sec} | {s.get('name', '')} | {s.get('route_name', '')} | {n_srv} → {len(new)} | "
                 f"{len(b.get('scenes_seen', []))} / {total} | {sum(1 for x in new if x['voice'])} | {b.get('movies', 0)} |")
    L += ['', '## Route choices recovered', '']
    for p in sorted(glob.glob(os.path.join(ann, 'ch*_s*[0-9].json'))):
        d = json.load(open(p, encoding='utf-8'))
        for x in d:
            if len(x['branch_list']) > 1:
                opts = ' / '.join(f"「{b['msg_quote_subject'] or b['msg_quote']}」→ line {b['transition_list'][0]['next_scenario_id']}" for b in x['branch_list'])
                L.append(f"- {os.path.basename(p)} line {x['scenario_id']} 「{x['msg_text'][:20]}…」: {opts}")
    unseen = sorted(s for s in names if (s == 1 or 1000 < s < 2000) and f'_s{s}.json' not in ''.join(rebuilt))
    L += ['', '## Not in the recordings (left as server data, unverified)', '',
          ', '.join(f"{s} ({names[s]['name']} {names[s]['route_name']})" for s in unseen if s in names), '',
          '## Voice clips not placed', '',
          f"{len(voice['unplaced'])} clips in the rebuilt sections' packs did not match any rebuilt line "
          '(mostly route scenes not in the recordings). See `archive/voice_report.json`.']
    open(os.path.join(ROOT, 'rebuild', 'REPORT.md'), 'w', encoding='utf-8').write('\n'.join(L) + '\n')


if __name__ == '__main__':
    main()
