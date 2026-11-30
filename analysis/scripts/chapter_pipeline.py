"""Chapter pipeline (2026-11-19): the automated, processing-heavy stages for one chapter after build_chapter.sh.

batch.sh's chapter lane runs it chapter by chapter; it can also be run by hand. Stages and order (each needs those
before the arrow; the three chains run in parallel, GPU stages one at a time):

  publish ─> backgrounds ─> frame_store ─> cards ─> tags, variants ─> motions ─> states ─┐   GPU chain (frame store itself is CPU)
          ├> audio ─> voices ───────────────────────────────────────────────┤   CPU chain 1
          └> effects ─> text, commands (also after cards) ─> reviews ──────┴> final

  publish      backup (archive/backup/ch<N>_publish_<stamp>/), the chapter's staged build (archive/scenario_build_chN)
               copied into archive/scenario_build, apply_detections.py (its lock stops on any chapter 0-1 change),
               build_data.py, check_structure.py --chapter N
  backgrounds  detect_bg.py on the chapter's sections (bg.json, merged per section), detect_points.py on the same
               sections (points.json, merged), check_detect.py --bg --points, apply
  frame_store  frame_store.py build <the chapter's recordings>
  cards        run.mjs detect placement=keep (cards_ch<N>.json; check_detect.py runs inside), merged into cards.json;
               check_empty_settled.py; apply
  variants     the act variant tables (run.mjs detect motions=traj&variants=1&only=...) of the chapter's cards that no
               table has yet, then motion_variants.py groups (motion_groups.json). The groups only change how the
               apply scores a motion's lead (apply_detections.d6_class), not the detection, so they come before the
               motions' apply and the motions never run twice
  motions      run.mjs detect motions=traj ... sightings=all (motions_ch<N>.json; motion_traj.py check runs inside),
               merged into motions_d6.json; apply
  tags         the card matcher (detect_tags.py, wd-eva02 tagger; card_tags.json); apply (matcher_rules.py: it wins over cards)
  states       the face / motion / option matcher (detect_states.py; states.json); apply
  audio        audio_cache.py rec, detect_bgm.py and detect_sfx.py on the chapter's recordings (applied files, merged
               per recording), detect_sfx_residual.py, score_voice_gaps.py cache (inputs of the manual D7 steps)
  effects      survey_events.py tracks, fx_proxy.py build, detect_fx.py events, detect_quake.py scan, fx_library.py scan
               (fx_scan_ch<N>.json) on the chapter's recordings: the inputs of the reviews
  voices       D7, decided by their measured thresholds (no per-item review): detect_barks.py on the chapter's
               recordings and decide (voice_cues.json), locate_grunts.py (voice_grunts.json), score_voice_gaps.py score
               and decide (voice_gaps.json); all chapters' reports, earlier chapters' results come out the same
  commands     D4 detectors that decide by their own validated thresholds: detect_commands.py detect (setjunction,
               wipes), detect_cutin.py commands (item cut-ins); only the chapter's entries of commands.json are taken,
               the others kept; check_detect.py
  reviews      the reviewed command classes, per chapter (every other chapter's entries kept), with their measured rules:
               detect_quake.py review --band (quake band, clip lines rejected), fx_review.py flash --auto (whole-panel
               flash02) for fx_flash02 and fx_flash01, whites --auto (title transitions), sounds --review (candidates),
               fog_episodes.py, fog_states.py, review_commands.py --chapter N. What no rule decides waits for the
               Haiku stage (review_lines.py) after the lock
  text         verify_text.py run --sections (text_verify_ch<N>.json), text_fix.py build with
               archive/detect/text_precision.json (chapter 1's measured table) into text_fix_ch<N>.json, review sheets
               in archive/detect/text_review_ch<N>/, then text_fix.py merge into text_fix.json (the lines held for
               review stay unapplied until the Haiku stage decides them)
  textq        the flagged text read by a local model (docs/notes/text-qwen.md): verify_choices.py (choice labels and
               replies against the recordings), then text_qwen.py on the lines the comparator flagged
               (text_verify_ch<N>.json) and on the choices it did not pass; what passes is applied (text_qwen.json,
               choice_text.json), the rest stays flagged. Runs last: the model wants the GPU to itself
  final        apply, build_data.py, check_structure.py, diff_fields.py against the backup (summary in the log)

What stays manual is in docs/notes/x4-chapter-pipeline.md. State: archive/detect/batch/ch<N>/<stage>.done and
<stage>.log; a stage that is done is skipped, a failed stage stops the stages after it (fix, then run again).

usage: chapter_pipeline.py run <N> [--sections 2011,2711] [--only stage,stage] [--verbose]
       chapter_pipeline.py rematch <01|N>  a finished chapter (01: chapters 0-1): tags and states only, published (see rematch)
       chapter_pipeline.py retext <01|N>   a finished chapter: the textq stage only, published
       chapter_pipeline.py motions01      chapters 0-1: their motions only (lock open for motions; see motions01)
         --sections: a test on some sections; state in ch<N>_test/, outputs named *_ch<N>_test*, backup kept for
                     restore
       chapter_pipeline.py restore <backup dir>     undo a publish (a test): the files backed up come back, the
                                                    section files it added go, build_data.py runs
       chapter_pipeline.py status <N>
"""
import datetime, glob, json, os, re, shutil, subprocess, sys, threading, time

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
A = os.path.join(ROOT, 'archive')
D = os.path.join(A, 'detect')
PY = [os.path.join(ROOT, '.venv', 'Scripts', 'python.exe'), '-I', '-X', 'utf8']
SYS_PY = ['python', '-I', '-X', 'utf8']            # audio_fp.py needs scipy, which the venv does not have
VERBOSE = False                                     # --verbose: each command and its result's last lines on stdout
S = os.path.join(ROOT, 'analysis', 'scripts')
GPU_JOBS = r'text_qwen|asr_voices|extract_home_voices|ocr_video|detect_tags|detect_states|run\.mjs'     # other GPU work to wait for (not --by batch OCR)
STAGES = {        # stage: stages it needs
    'publish': [], 'backgrounds': ['publish'], 'frame_store': ['backgrounds'], 'cards': ['frame_store'],
    'variants': ['cards'], 'motions': ['variants', 'frame_store'],   # (motions reads the frames: directly, so a
    # redone frame store runs first even when cards and variants stay done; 2026-11-22, ch2's rerun read packs mid-rewrite)
    'tags': ['cards'], 'states': ['tags', 'motions'],
    'audio': ['publish'], 'voices': ['audio'],
    'effects': ['publish'], 'text': ['effects'], 'commands': ['effects', 'cards'], 'reviews': ['commands'],
    'textq': ['text', 'states', 'voices', 'reviews'],
    'final': ['textq'],
}
PUBLISH_LOCK = threading.Lock()     # apply_detections / build_data and the writers of applied files, one at a time
GPU_LOCK = threading.Lock()


class Ctx:
    def __init__(self, n, sections):
        self.n, self.test = n, bool(sections)
        self.build = os.path.join(A, f'scenario_build_ch{n}')
        all_secs = sorted(int(re.search(r'_s(\d+)\.json$', p).group(1))
                          for p in glob.glob(os.path.join(self.build, f'ch{n:03d}_s*[0-9].json')))
        self.sections = [s for s in all_secs if not sections or s in sections]
        self.files = [f'ch{n:03d}_s{s}.json' for s in self.sections]
        self.tag = f'ch{n}_test' if self.test else f'ch{n}'
        self.state = os.path.join(D, 'batch', self.tag)
        os.makedirs(self.state, exist_ok=True)

    def videos(self):
        """The recordings that show the chapter's (or the test's) published lines."""
        vids = set()
        for f in self.files:
            p = os.path.join(A, 'rebuild', 'annotated', f)
            for x in json.load(open(p, encoding='utf-8')) if os.path.exists(p) else []:
                src = x.get('_src') or {}
                for c in src.get('copies') or ([{'video': src['video']}] if src.get('video') else []):
                    vids.add(c['video'])
        if not vids:
            raise RuntimeError('no recordings found for the sections (are they published?); '
                               'an empty list would make the scripts run on every recording')
        return sorted(vids)


FLAGGED = 3     # check_detect.py: only a few single items failed (its FLAG lines); the stage goes on


def flag(ctx, stage, lines):
    """Items a check flagged instead of failing: appended to the chapter's flags.txt for review (batch.sh status counts them).
    An item already listed is not added again (check_detect.py checks every result file, so a later stage re-flags it)."""
    p = os.path.join(ctx.state, 'flags.txt')
    have = {l.split(None, 3)[3].strip() for l in open(p, encoding='utf-8') if len(l.split(None, 3)) == 4} if os.path.exists(p) else set()
    lines = [l for l in lines if l.strip() not in have]
    if not lines:
        return
    with open(p, 'a', encoding='utf-8') as fh:
        for l in lines:
            fh.write(f'{datetime.datetime.now():%Y-%m-%d %H:%M}  {stage:12s} {l}\n')
    print(f'  {stage}: {len(lines)} item(s) flagged for review (flags.txt)', flush=True)


def run(ctx, stage, cmd, ok=(0,), env=None):
    """Run one command, its output appended to the stage's log; a failure raises. Exit FLAGGED (a check that flagged a few
    items) counts as success: its FLAG lines go to the chapter's flags.txt (2026-11-29)."""
    log = os.path.join(ctx.state, stage + '.log')
    with open(log, 'a', encoding='utf-8') as fh:
        fh.write(f'\n$ {" ".join(cmd)}   [{datetime.datetime.now():%H:%M:%S}]\n'); fh.flush()
        start = fh.tell()
        t = time.time()
        r = subprocess.run(cmd, cwd=ROOT, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                           env=dict(os.environ, PYTHONIOENCODING='utf-8',
                                    # check_detect.py flags only this chapter's items (2026-11-30)
                                    **({'REZ_CHAPTER': str(ctx.n)} if isinstance(getattr(ctx, 'n', None), int) else {}),
                                    **(env or {})))
        fh.write(f'[exit {r.returncode} after {time.time() - t:.0f} s]\n')
    if VERBOSE:
        i = next((k for k, c in enumerate(cmd) if c.endswith(('.py', '.mjs'))), 0)
        args = ' '.join(c if len(c) < 40 else c[:37] + '...' for c in cmd[i + 1:])
        print(f'    [{stage}] {os.path.basename(cmd[i])} {args[:110]}  -> exit {r.returncode}, {time.time() - t:.0f} s', flush=True)
        tail = [l for l in open(log, encoding='utf-8', errors='replace').read().splitlines() if l.strip()][-4:-1]
        for l in tail:
            print(f'        | {l[:160]}', flush=True)
    if r.returncode == FLAGGED and FLAGGED not in ok:
        with open(log, encoding='utf-8', errors='replace') as fh:
            fh.seek(start)
            got = [l.strip()[len('FLAG '):] for l in fh.read().splitlines() if l.strip().startswith('FLAG ')]
        flag(ctx, stage, got or [f'flagged items (see {os.path.relpath(log, ROOT)})'])
        return
    if r.returncode not in ok:
        raise RuntimeError(f'{os.path.basename(cmd[len(PY)] if cmd[0] == PY[0] else cmd[0])} exited {r.returncode} (see {os.path.relpath(log, ROOT)})')


def sys_py(script, *a):
    return SYS_PY + [os.path.join(S, script)] + list(a)


def py(script, *a):
    return PY + [os.path.join(S, script) if not os.path.isabs(script) and os.sep not in script and '/' not in script
                 else os.path.join(ROOT, script)] + list(a)


def open_quakes(ctx):
    """check_detect.py arguments for the chapters whose quake events may lack a verdict: this one, and every chapter
    whose lane finished its reviews stage (what no rule decided waits for its Haiku stage; chapter_report.py counts it).
    2026-11-23: chapter 4's backgrounds check failed on chapter 3's 105 events left for review.
    Another chapter that scanned its effects but has not finished its reviews stage (stopped, or not there yet) is
    open and unapplied too: nothing has decided or applied its events. 2026-11-30: chapter 919's backgrounds check
    failed on chapter 8's 340 events and 130 verdicts, left by its stopped reviews stage."""
    ch = lambda name: {int(m) for m in (os.path.basename(os.path.dirname(f))[2:] for f in
                                        glob.glob(os.path.join(D, 'batch', 'ch*', name))) if m.isdigit()}
    reviewed = ch('reviews.done')
    pending = ch('effects.done') - reviewed - {ctx.n}
    return [a for c in sorted({ctx.n} | reviewed | pending) for a in ('--open', str(c))] + \
        [a for c in sorted(pending) for a in ('--unapplied', str(c))]


def publish_step(ctx, stage):
    """apply_detections.py from the build and the overlays, then the viewer's data."""
    with PUBLISH_LOCK:
        run(ctx, stage, py('apply_detections.py'))
        run(ctx, stage, py('viewer/tools/build_data.py'))


def merge(name, part):
    """Merge a chapter's result file (keyed by section file or recording) into the applied file."""
    p, q = os.path.join(D, name), os.path.join(D, part)
    full = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}
    full.update(json.load(open(q, encoding='utf-8')))
    json.dump(full, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def gpu_others():
    ps = ("@(Get-CimInstance Win32_Process | ? { $_.Name -match '^(python|node)' -and $_.CommandLine -match '%s' "
          "-and $_.CommandLine -notmatch '--by batch' } | %% { $_.ProcessId }).Count" % GPU_JOBS)
    r = subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, text=True)
    return int((r.stdout or '0').strip() or 0)


def wait_gpu(ctx, stage):
    while gpu_others():
        note(ctx, f'{stage}: waiting for the GPU (another job runs)')
        time.sleep(120)


def note(ctx, msg):
    open(os.path.join(ctx.state, 'now'), 'w', encoding='utf-8').write(msg + '\n')


# ---- stages
def place(src, name):
    """A staged section file into the build, and an annotated copy: apply_detections.py publishes the sections that
    have one (finalize_rebuild.py used to make it). Clip subtitles (.videos.json) also go to archive/scenario."""
    shutil.copy2(src, os.path.join(A, 'scenario_build', name))
    shutil.copy2(src, os.path.join(A, 'rebuild', 'annotated', name))
    if name.endswith('.videos.json'):
        shutil.copy2(src, os.path.join(A, 'scenario', name))


def st_publish(ctx):
    rec = os.path.join(ctx.state, 'backup')
    if os.path.exists(rec) and os.path.isdir(open(rec).read().strip()):
        # a publish cut off or failed after its backup: the backup holds the state before it, keep that one
        bk = open(rec).read().strip()
        m = json.load(open(os.path.join(bk, 'manifest.json'), encoding='utf-8'))
        for f in ctx.files:
            for name in (f, f[:-5] + '.videos.json'):
                if os.path.exists(os.path.join(ctx.build, name)):
                    place(os.path.join(ctx.build, name), name)
        publish_step(ctx, 'publish')
        run(ctx, 'publish', py('check_structure.py', 'archive/scenario', '--sections', ','.join(map(str, ctx.sections)),
                               '--json', f'archive/detect/structure_{ctx.tag}_published.json'), ok=(0, 1))
        return
    stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M')
    bk = os.path.join(A, 'backup', f'{ctx.tag}_publish_{stamp}')
    os.makedirs(bk)
    shutil.copytree(os.path.join(A, 'rebuild', 'annotated'), os.path.join(bk, 'annotated'))
    for sub in ('scenario', 'scenario_build'):
        os.makedirs(os.path.join(bk, sub))
        for p in glob.glob(os.path.join(A, sub, f'ch{ctx.n:03d}_s*')):
            shutil.copy2(p, os.path.join(bk, sub))
    os.makedirs(os.path.join(bk, 'detect'))
    for p in glob.glob(os.path.join(D, '*.json')):
        shutil.copy2(p, os.path.join(bk, 'detect'))
    added = []
    for f in ctx.files:
        for name in (f, f[:-5] + '.videos.json'):
            src = os.path.join(ctx.build, name)
            if os.path.exists(src):
                if not os.path.exists(os.path.join(A, 'scenario_build', name)):
                    added.append(name)
                place(src, name)
    json.dump({'chapter': ctx.n, 'sections': ctx.sections, 'test': ctx.test, 'added_to_scenario_build': added,
               'outputs': [], 'made': stamp}, open(os.path.join(bk, 'manifest.json'), 'w', encoding='utf-8'), indent=1)
    open(os.path.join(ctx.state, 'backup'), 'w').write(bk)
    publish_step(ctx, 'publish')
    run(ctx, 'publish', py('check_structure.py', 'archive/scenario', '--sections', ','.join(map(str, ctx.sections)),
                           '--json', f'archive/detect/structure_{ctx.tag}_published.json'), ok=(0, 1))


def outputs(ctx, *names):
    """Record the files a test writes, for restore."""
    bk = open(os.path.join(ctx.state, 'backup')).read().strip()
    m = json.load(open(os.path.join(bk, 'manifest.json'), encoding='utf-8'))
    m['outputs'] = sorted(set(m['outputs']) | set(names))
    json.dump(m, open(os.path.join(bk, 'manifest.json'), 'w', encoding='utf-8'), indent=1)


def st_backgrounds(ctx):
    ann = [os.path.join('archive', 'rebuild', 'annotated', f) for f in ctx.files]
    mark = os.path.join(ctx.state, 'backgrounds.detected')   # detection done: a failed check reruns only the check
    if not os.path.exists(mark):
        with PUBLISH_LOCK:
            run(ctx, 'backgrounds', py('detect_bg.py', *ann))
            run(ctx, 'backgrounds', py('detect_points.py', *ann))   # the chapter's choice points, merged into points.json
        open(mark, 'w').write(time.strftime('%Y-%m-%d %H:%M'))
    run(ctx, 'backgrounds', py('check_detect.py', '--bg', 'archive/detect/bg.json', '--points', 'archive/detect/points.json',
                               *open_quakes(ctx)))
    publish_step(ctx, 'backgrounds')


def st_frame_store(ctx):
    # room first: a full disk fails each recording only at its end (2026-11-29, chapter 8: E: full, 39 of 56 failed after
    # 29 minutes). About 0.5 GB a recording (story channel packs 0.46-0.52 GB), with a margin
    store = os.path.join(A, 'frames')
    todo = [v for v in ctx.videos() if not os.path.exists(os.path.join(store, v + '.json'))]
    need, free = 0.6 * len(todo), shutil.disk_usage(store).free / 1e9
    if need and free < need:
        raise RuntimeError(f'frame store: {len(todo)} recordings to build need about {need:.0f} GB, '
                           f'{os.path.realpath(store)} has {free:.0f} GB free')
    run(ctx, 'frame_store', py('frame_store.py', 'build', *ctx.videos(), '--workers', '4'))


def detect_query(ctx, query, out, stage, files=None):
    files = files or ctx.files
    workers = str(min(4, len(files)))
    with GPU_LOCK:
        wait_gpu(ctx, stage)
        note(ctx, f'{stage}: run.mjs detect')
        run(ctx, stage, ['node', 'viewer/tools/run.mjs', 'detect', f'{query}&files={",".join(files)}&out={out}',
                         '--workers', workers], env={'CHECK_DETECT_ARGS': ' '.join(open_quakes(ctx))})


def st_cards(ctx):
    out = f'cards_{ctx.tag}.json'
    mark = os.path.join(ctx.state, 'cards.detected')     # detection and its check passed: a failed apply reruns only that
    if not (os.path.exists(mark) and os.path.exists(os.path.join(D, out))):
        outputs(ctx, out)
        detect_query(ctx, 'placement=keep', out, 'cards')
        open(mark, 'w').write(datetime.datetime.now().isoformat() + '\n')
    with PUBLISH_LOCK:
        merge('cards.json', out)
        run(ctx, 'cards', py('check_empty_settled.py', *ctx.files))     # the chapter's readings only, merged
    publish_step(ctx, 'cards')


def st_variants(ctx):
    tables = set()
    for p in glob.glob(os.path.join(D, 'motion_variants.shard*.json')):
        if not p.endswith('.timing.json'):
            tables |= set(json.load(open(p, encoding='utf-8')))
    cards = json.load(open(os.path.join(D, f'cards_{ctx.tag}.json'), encoding='utf-8'))
    new = sorted({r['card'] for rows in cards.values() for r in rows if r.get('card')} - tables)
    if new:
        out = f'motion_variants.shard_{ctx.tag}.json'
        outputs(ctx, out, 'motion_groups.json')
        with GPU_LOCK:
            wait_gpu(ctx, 'variants')
            note(ctx, f'variants: run.mjs detect ({len(new)} cards)')
            run(ctx, 'variants', ['node', 'viewer/tools/run.mjs', 'detect',
                                  f'motions=traj&variants=1&ss=1&ssres=0.5&smooth=high&only={",".join(new)}&out={out}'])
    with PUBLISH_LOCK:
        run(ctx, 'variants', py('motion_variants.py', 'groups'))


def st_voices(ctx):
    # only this chapter's lines and clips: the scripts keep the other chapters' entries (their line ids move under a
    # locked chapter's overrides, so re-deciding them would move published voices)
    v, env = ctx.videos(), {'VOICE_CHAPTER': str(ctx.n)}
    run(ctx, 'voices', sys_py('detect_barks.py', *v))
    with PUBLISH_LOCK:
        run(ctx, 'voices', sys_py('detect_barks.py', 'decide', '--chapter', str(ctx.n)))
    with PUBLISH_LOCK:
        run(ctx, 'voices', sys_py('locate_grunts.py'), env=env)
    run(ctx, 'voices', sys_py('score_voice_gaps.py', 'score'), env=env)
    with PUBLISH_LOCK:
        run(ctx, 'voices', sys_py('score_voice_gaps.py', 'decide'), env=env)


def st_commands(ctx):
    # detect_commands.py reads every published recording's survey tracks: fill in any that are missing (the eight
    # くりあ tracks were lost with an old temp folder, 2026-11-20), and the cut-in item textures detect_cutin.py matches
    sys.path.insert(0, S)
    import survey_events
    vids = set()
    for p in glob.glob(os.path.join(A, 'rebuild', 'annotated', 'ch*_s*[0-9].json')):
        for x in json.load(open(p, encoding='utf-8')):
            src = x.get('_src') or {}
            for c in src.get('copies') or ([{'video': src['video']}] if src.get('video') else []):
                vids.add(c['video'])
    missing = sorted(v for v in vids if not os.path.exists(os.path.join(survey_events.TRACKS, v + '.npy'))
                     and os.path.exists(os.path.join(A, 'recordings', v + '.mp4')))
    if missing:
        run(ctx, 'commands', py('survey_events.py', 'tracks', '--videos', ','.join(missing), '--procs', '4'))
    import detect_fx
    if not glob.glob(os.path.join(detect_fx.SCRATCH, 'cutin', 'ADV_cutin_item*.png')):     # the item textures only
        run(ctx, 'commands', PY + ['-c', f'import sys; sys.path.insert(0, {S!r}); import detect_cutin; detect_cutin.extract()'])
    # the detectors rewrite commands.json for every published section; only this chapter's entries are taken, every
    # other entry stays as it was (a locked chapter's lines carry scenario ids its overrides have since moved, and its
    # reviewed classes come from review_commands.py, which only re-merges those reviews: 2026-11-20, a full rewrite left
    # 94 of chapter 1's 514 entries). review_commands.py is part of the manual review step.
    p = os.path.join(D, 'commands.json')
    mark = os.path.join(ctx.state, 'commands.detected')   # detected and merged: a failed check reruns only the check
    if os.path.exists(mark):                               # (2026-11-23: the cut-in scan alone takes 40 minutes)
        run(ctx, 'commands', py('check_detect.py', *open_quakes(ctx), '--unapplied', str(ctx.n)))
        return
    with PUBLISH_LOCK:
        before = json.load(open(p, encoding='utf-8'))
        try:
            run(ctx, 'commands', py('detect_commands.py', 'detect'))
            run(ctx, 'commands', py('detect_cutin.py'))              # item scores of new events (fx_cutin.json, merged)
            run(ctx, 'commands', py('detect_cutin.py', 'commands'))
            new = json.load(open(p, encoding='utf-8'))
        finally:
            after = json.load(open(p, encoding='utf-8'))
            mine = set(ctx.files)
            keep = {k: e for k, e in before['lines'].items() if e.get('section') not in mine}
            got = {k: e for k, e in after['lines'].items() if e.get('section') in mine}
            json.dump({**before, 'lines': {**keep, **got}}, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        note(ctx, f'commands: {len(got)} lines of the chapter, {len(keep)} others kept')
        open(mark, 'w').write(datetime.datetime.now().isoformat() + '\n')
    # the chapter's quake verdicts are decided and applied in the reviews stage, after this one
    run(ctx, 'commands', py('check_detect.py', *open_quakes(ctx), '--unapplied', str(ctx.n)))


def st_motions(ctx):
    out = f'motions_{ctx.tag}.json'
    outputs(ctx, out)
    mark = os.path.join(ctx.state, 'motions.detected')   # detection done: a failed check reruns only the check
    query = 'motions=traj&placement=keep&sightings=all&ss=1&ssres=0.5&smooth=high'
    if not os.path.exists(mark):
        # a run cut off halfway leaves its pages' shards, each holding the sections that page finished (it saves after
        # every section): detect only the rest, then merge. 2026-11-27: chapter 5's two pages died with "Failed to
        # fetch" after 70 minutes, 21 of 23 sections done; the two left ran clean on their own
        found = sorted(glob.glob(os.path.join(D, out[:-5] + '*.shard*.json')))
        shards = [q for q in found if not q.endswith('.timing.json')]
        done = {}
        for q in shards:
            done.update(json.load(open(q, encoding='utf-8')))
        rest = [f for f in ctx.files if f not in done]
        if done:
            note(ctx, f'motions: resuming, {len(done)} sections kept from the cut-off run, {len(rest)} to detect')
            part = out[:-5] + '.rest.json'
            if rest:
                detect_query(ctx, query, part, 'motions', files=rest)
                done.update(json.load(open(os.path.join(D, part), encoding='utf-8')))
            json.dump(done, open(os.path.join(D, out), 'w', encoding='utf-8'), indent=1)
            for q in found + [os.path.join(D, part), os.path.join(D, part[:-5] + '.timing.json')]:
                if os.path.exists(q):
                    os.remove(q)
            open(mark, 'w').write(datetime.datetime.now().isoformat())
            run(ctx, 'motions', py('motion_traj.py', 'check', f'archive/detect/{out}'))
        else:
            detect_query(ctx, query, out, 'motions')
            open(mark, 'w').write(datetime.datetime.now().isoformat())
    else:
        run(ctx, 'motions', py('motion_traj.py', 'check', f'archive/detect/{out}'))
    with PUBLISH_LOCK:
        merge('motions_d6.json', out)
    publish_step(ctx, 'motions')


def matcher(ctx, stage, cmd):
    with GPU_LOCK:
        wait_gpu(ctx, stage)
        note(ctx, f'{stage} running')
        run(ctx, stage, cmd + ctx.files)


def st_tags(ctx):
    mark = os.path.join(ctx.state, 'tags.detected')          # scored: a failed check or apply reruns only the decision
    if os.path.exists(mark):
        with PUBLISH_LOCK:
            run(ctx, 'tags', py('detect_tags.py', 'decide', *ctx.files))
    else:
        matcher(ctx, 'tags', py('detect_tags.py'))
        open(mark, 'w').write(datetime.datetime.now().isoformat())
    publish_step(ctx, 'tags')


def st_states(ctx):
    mark = os.path.join(ctx.state, 'states.detected')
    if not os.path.exists(mark):
        matcher(ctx, 'states', sys_py('detect_states.py'))
        open(mark, 'w').write(datetime.datetime.now().isoformat())
    publish_step(ctx, 'states')


def rematch(tag):
    """A finished chapter's characters and motions again, by the matchers (2026-11-25): nothing else of it runs. '01' is
    chapters 0-1. Locked chapters: the apply takes the lock again by itself when only characters and motions changed.
    Stages in archive/detect/batch/ch<tag>/ (<stage>.done / .log): rematch_save (archive/backup/ch<tag>_rematch_<stamp>/),
    rematch_frames, tags, states, rematch (check_structure.py, diff_fields.py, states_report.py)."""
    if tag == '01':
        ctx = Ctx01()
        ctx.n = 1
    else:
        ctx = Ctx(int(tag), set())
        ctx.files = sorted(os.path.basename(p) for p in glob.glob(os.path.join(A, 'rebuild', 'annotated', f'ch{ctx.n:03d}_s*[0-9].json')))
    done = lambda s: os.path.exists(os.path.join(ctx.state, s + '.done'))
    mark = lambda s: open(os.path.join(ctx.state, s + '.done'), 'w').write(datetime.datetime.now().isoformat())
    rec = os.path.join(ctx.state, 'rematch_backup')

    def backup():
        bk = os.path.join(A, 'backup', f'{ctx.tag}_rematch_{datetime.datetime.now():%Y%m%d_%H%M}')
        for sub, src in (('scenario', 'scenario'), ('annotated', os.path.join('rebuild', 'annotated'))):
            os.makedirs(os.path.join(bk, sub), exist_ok=True)
            for f in ctx.files:
                if os.path.exists(os.path.join(A, src, f)):
                    shutil.copy2(os.path.join(A, src, f), os.path.join(bk, sub, f))
        for p in (os.path.join(D, 'card_tags.json'), os.path.join(D, 'states.json'),
                  os.path.join(ROOT, 'analysis', 'overrides', 'ch1_lock.json')):
            if os.path.exists(p):
                shutil.copy2(p, bk)
        open(rec, 'w').write(bk)

    def final():
        bk = open(rec).read().strip()
        run(ctx, 'rematch', py('check_structure.py', 'archive/scenario', '--json', f'archive/detect/structure_{ctx.tag}.json'), ok=(0, 1))
        now_dir = os.path.join(ctx.state, 'annotated_now')
        shutil.rmtree(now_dir, ignore_errors=True)
        os.makedirs(now_dir)
        for f in ctx.files:
            if os.path.exists(os.path.join(A, 'rebuild', 'annotated', f)):
                shutil.copy2(os.path.join(A, 'rebuild', 'annotated', f), now_dir)
        run(ctx, 'rematch', py('diff_fields.py', os.path.join(bk, 'annotated'), now_dir), ok=(0, 1))
        run(ctx, 'rematch', py('states_report.py', tag, '--out', os.path.join(ctx.state, 'states_report.txt')))

    print(f'rematch {ctx.tag}: {len(ctx.files)} sections; state {os.path.relpath(ctx.state, ROOT)}', flush=True)
    for stage, go in (('rematch_save', backup),
                      ('rematch_frames', lambda: run(ctx, 'rematch_frames', py('frame_store.py', 'build', *ctx.videos(), '--workers', '4'))),
                      ('tags', lambda: st_tags(ctx)), ('states', lambda: st_states(ctx)), ('rematch', final)):
        if done(stage):
            continue
        t = time.time()
        note(ctx, f'{stage} running')
        try:
            go()
        except Exception as e:
            note(ctx, f'stopped: {stage}: {e}')
            print(f'  {stage} FAILED: {e}', flush=True)
            return 1
        mark(stage)
        print(f'  {stage} done in {(time.time() - t) / 60:.1f} min', flush=True)
    note(ctx, 'finished (characters and motions re-matched)')
    return 0


def st_audio(ctx):
    v = ctx.videos()
    # every kind: the residuals subtract the chapter's voice clips and anime clips, so those must be decoded too
    # (2026-11-20: chapter 2's 0 voice clips were cached, its residuals kept its story voices)
    run(ctx, 'audio', py('audio_cache.py', '--workers', '4', 'rec', 'voice', 'movie', 'se', 'bgm', 'bark'))
    with PUBLISH_LOCK:        # bgm_music.json and sfx_hits.json are read by every apply
        run(ctx, 'audio', sys_py('detect_bgm.py', *v))
        run(ctx, 'audio', sys_py('detect_sfx.py', *v))
    run(ctx, 'audio', sys_py('detect_sfx_residual.py', *v, '--workers', '4'))
    run(ctx, 'audio', sys_py('score_voice_gaps.py', 'cache', '--workers', '4'))


def st_effects(ctx):
    v = ctx.videos()
    run(ctx, 'effects', py('survey_events.py', 'tracks', '--videos', ','.join(v), '--procs', '4'))
    # the per-line survey (events_survey.json) detect_fx.py takes its sightings from: without it a new chapter gets no
    # effect events, strips or cut-ins (2026-11-20: chapter 2's first run wrote none)
    run(ctx, 'effects', py('survey_events.py', 'features'))
    run(ctx, 'effects', py('fx_proxy.py', 'build', '--videos', *v, '--procs', '4'))
    run(ctx, 'effects', py('detect_fx.py', 'events', '--videos', ','.join(v), '--procs', '4'))
    run(ctx, 'effects', py('detect_quake.py', 'scan', '--videos', *v, '--workers', '4'))
    # the effect library scan the flash and sound reviews read (2026-11-22: a few minutes from the proxies)
    run(ctx, 'effects', py('fx_library.py', 'scan', '--videos', *v, '--out', f'archive/detect/fx_scan_{ctx.tag}.json'))


def st_text(ctx):
    res, fix = f'archive/detect/text_verify_{ctx.tag}.json', f'archive/detect/text_fix_{ctx.tag}.json'
    outputs(ctx, os.path.basename(res), os.path.basename(fix))
    run(ctx, 'text', py('verify_text.py', 'run', res, '--sections', ','.join(map(str, ctx.sections)), '--native',
                        '--workers', '8'))
    run(ctx, 'text', py('text_fix.py', 'build', res, 'archive/detect/text_precision.json', fix, '--workers', '8'))
    run(ctx, 'text', py('text_fix.py', 'sheets', fix, f'archive/detect/text_review_{ctx.tag}'))
    if not ctx.test:           # the applied overlay: the chapter's sections replaced, the others and reviewed lines kept
        with PUBLISH_LOCK:
            run(ctx, 'text', py('text_fix.py', 'merge', fix, 'archive/detect/text_fix.json'))


def st_reviews(ctx):
    """The reviewed command classes for this chapter only, with the rules measured on chapters 1-2; every other
    chapter's entries of the overlays stay as they were (the tools refuse to run without --chapter)."""
    if ctx.test:
        note(ctx, 'reviews: skipped in a test (the overlays are per chapter, not per section)')
        return
    n, scan = str(ctx.n), f'archive/detect/fx_scan_{ctx.tag}.json'
    if not os.path.exists(os.path.join(ROOT, scan)):          # a chapter whose effects stage ran before the scan joined it
        run(ctx, 'reviews', py('fx_library.py', 'scan', '--videos', *ctx.videos(), '--out', scan))
    with PUBLISH_LOCK:
        run(ctx, 'reviews', py('detect_quake.py', 'review', '--chapter', n, '--band', '--unreviewed'))
        for cls in ('fx_flash02', 'fx_flash01'):
            run(ctx, 'reviews', py('fx_review.py', 'flash', '--chapter', n, '--file', scan, '--cls', cls, '--auto'))
        run(ctx, 'reviews', py('fx_review.py', 'whites', '--chapter', n, '--auto'))
        run(ctx, 'reviews', py('fx_review.py', 'sounds', '--chapter', n, '--file', scan, '--review'))
        run(ctx, 'reviews', py('fog_episodes.py', '--chapter', n))
        run(ctx, 'reviews', py('fog_states.py'))
        run(ctx, 'reviews', py('review_commands.py', '--chapter', n))
        run(ctx, 'reviews', py('check_detect.py', *open_quakes(ctx)))   # applied in full; what no rule decided is left open


def st_textq(ctx):
    if ctx.test:
        note(ctx, 'textq: skipped in a test (its overlays hold whole chapters)')
        return
    verify = 'archive/detect/text_verify.json' if ctx.n == 1 else f'archive/detect/text_verify_ch{ctx.n}.json'
    choices = [(n, f'archive/detect/choice_verify_ch{n}.json') for n in ([0, 1] if ctx.n == 1 else [ctx.n])]
    for n, out in choices:
        run(ctx, 'textq', py('verify_choices.py', 'run', out, '--chapter', str(n), '--workers', '8'))
    with GPU_LOCK:
        wait_gpu(ctx, 'textq')
        note(ctx, 'textq running')
        run(ctx, 'textq', py('text_qwen.py', 'run', verify))
        for _, out in choices:
            run(ctx, 'textq', py('text_qwen.py', 'choices', out))


def retext(tag):
    """A finished chapter's textq stage, once (2026-11-25; a chapter built since runs it inside the pipeline). Locked
    chapters: the apply takes the lock again by itself when only texts changed. Backup archive/backup/ch<tag>_retext_<stamp>/
    (its place in retext_backup), then check_structure.py and diff_fields.py; textq.done at the end."""
    if tag == '01':
        ctx = Ctx01()
        ctx.n, ctx.test = 1, False
    else:
        ctx = Ctx(int(tag), set())
    ctx.files = [f for f in sorted(os.path.basename(p) for p in glob.glob(os.path.join(A, 'scenario', 'ch*_s*.json')))
                 if re.fullmatch(r'ch00[01]_s\d+\.json' if tag == '01' else r'ch%03d_s\d+\.json' % ctx.n, f)
                 and os.path.exists(os.path.join(A, 'rebuild', 'annotated', f))]
    mark = os.path.join(ctx.state, 'textq.done')
    if os.path.exists(mark):
        return 0
    rec, t = os.path.join(ctx.state, 'retext_backup'), time.time()
    print(f'retext {ctx.tag}: {len(ctx.files)} sections; state {os.path.relpath(ctx.state, ROOT)}', flush=True)
    try:
        st_textq(ctx)
        bk = open(rec).read().strip() if os.path.exists(rec) else ''
        if not bk:
            bk = os.path.join(A, 'backup', f'{ctx.tag}_retext_{datetime.datetime.now():%Y%m%d_%H%M}')
            for sub, src in (('scenario', 'scenario'), ('annotated', os.path.join('rebuild', 'annotated'))):
                os.makedirs(os.path.join(bk, sub), exist_ok=True)
                for f in ctx.files:
                    shutil.copy2(os.path.join(A, src, f), os.path.join(bk, sub, f))
            shutil.copy2(os.path.join(ROOT, 'analysis', 'overrides', 'ch1_lock.json'), bk)
            open(rec, 'w').write(bk)
        publish_step(ctx, 'textq')
        run(ctx, 'textq', py('check_structure.py', 'archive/scenario', '--json', f'archive/detect/structure_{ctx.tag}.json'), ok=(0, 1))
        now_dir = os.path.join(ctx.state, 'annotated_now')
        shutil.rmtree(now_dir, ignore_errors=True)
        os.makedirs(now_dir)
        for f in ctx.files:
            shutil.copy2(os.path.join(A, 'rebuild', 'annotated', f), now_dir)
        run(ctx, 'textq', py('diff_fields.py', os.path.join(bk, 'annotated'), now_dir), ok=(0, 1))
    except Exception as e:
        note(ctx, f'stopped: textq: {e}')
        print(f'  textq FAILED: {e}', flush=True)
        return 1
    open(mark, 'w').write(datetime.datetime.now().isoformat())
    note(ctx, 'finished (flagged texts re-read)')
    print(f'  textq done in {(time.time() - t) / 60:.1f} min', flush=True)
    return 0


def st_final(ctx):
    publish_step(ctx, 'final')
    run(ctx, 'final', py('check_structure.py', 'archive/scenario', '--sections', ','.join(map(str, ctx.sections)),
                         '--json', f'archive/detect/structure_{ctx.tag}.json'), ok=(0, 1))
    bk = open(os.path.join(ctx.state, 'backup')).read().strip()
    run(ctx, 'final', py('diff_fields.py', os.path.join(bk, 'annotated'), 'archive/rebuild/annotated'), ok=(0, 1))
    if not ctx.test:           # what the automatic stages leave: structure, dead ends, progression, wrong sections, reviews
        run(ctx, 'final', py('chapter_report.py', str(ctx.n), '--out', os.path.join(ctx.state, 'report.txt')))
        run(ctx, 'final', py('states_report.py', str(ctx.n), '--out', os.path.join(ctx.state, 'states_report.txt')))


def run_chapter(n, sections, only):
    ctx = Ctx(n, sections)
    if not ctx.files:
        sys.exit(f'chapter {n}: no staged build in {ctx.build} (build_chapter.sh {n} first)')
    print(f'chapter {n}{" (test)" if ctx.test else ""}: {len(ctx.files)} sections; state {os.path.relpath(ctx.state, ROOT)}',
          flush=True)
    done = lambda s: os.path.exists(os.path.join(ctx.state, s + '.done'))
    failed, started, threads = {}, set(), []
    lock = threading.Lock()

    def work(stage):
        t = time.time()
        try:
            globals()['st_' + stage](ctx)
            open(os.path.join(ctx.state, stage + '.done'), 'w').write(datetime.datetime.now().isoformat())
            print(f'  {stage} done in {(time.time() - t) / 60:.1f} min', flush=True)
        except Exception as e:
            with lock:
                failed[stage] = str(e)
            print(f'  {stage} FAILED: {e}', flush=True)

    while True:
        with lock:
            blocked = set(failed)
        ready = [s for s in STAGES if not done(s) and s not in started and (not only or s in only)
                 and all(done(d) or (only and d not in only) for d in STAGES[s])]
        for s in ready:
            started.add(s)
            note(ctx, f'{s} running')
            th = threading.Thread(target=work, args=(s,))
            th.start(); threads.append(th)
        if not any(th.is_alive() for th in threads):
            break
        time.sleep(5)
    left = [s for s in STAGES if not done(s) and (not only or s in only)]
    note(ctx, 'finished' if not left else f'stopped: {", ".join(f"{s} failed" for s in failed) or "waiting"}; '
                                           f'not done: {", ".join(left)}')
    print('finished' if not left else f'not done: {", ".join(left)}', flush=True)
    return 0 if not left else 1


def restore(bk):
    m = json.load(open(os.path.join(bk, 'manifest.json'), encoding='utf-8'))
    n = m['chapter']
    for name in m['added_to_scenario_build']:
        p = os.path.join(A, 'scenario_build', name)
        if os.path.exists(p):
            os.remove(p)
    for sub in ('scenario', 'scenario_build'):
        for p in glob.glob(os.path.join(bk, sub, '*')):
            shutil.copy2(p, os.path.join(A, sub))
    ann = os.path.join(A, 'rebuild', 'annotated')
    for p in glob.glob(os.path.join(ann, f'ch{n:03d}_s*')):
        if not os.path.exists(os.path.join(bk, 'annotated', os.path.basename(p))):
            os.remove(p)
    shutil.copytree(os.path.join(bk, 'annotated'), ann, dirs_exist_ok=True)
    for p in glob.glob(os.path.join(bk, 'detect', '*.json')):
        shutil.copy2(p, D)
    for name in m['outputs']:
        p = os.path.join(D, name)
        if os.path.exists(p) and not os.path.exists(os.path.join(bk, 'detect', name)):
            os.remove(p)
    subprocess.run(py('viewer/tools/build_data.py'), cwd=ROOT, check=True)
    print('restored from', bk)


def status(n):
    for tag in (f'ch{n}', f'ch{n}_test'):
        st = os.path.join(D, 'batch', tag)
        if not os.path.isdir(st):
            continue
        now = open(os.path.join(st, 'now'), encoding='utf-8').read().strip() if os.path.exists(os.path.join(st, 'now')) else ''
        print(f'{tag}: {now}')
        for s in STAGES:
            print(f'  {s:12s} {"done" if os.path.exists(os.path.join(st, s + ".done")) else "-"}')


class Ctx01:
    """Chapters 0-1 (locked, rebuilt by hand): only their motions are redone (motions01)."""
    def __init__(self):
        self.tag = 'ch01'
        self.state = os.path.join(D, 'batch', 'ch01')
        os.makedirs(self.state, exist_ok=True)
        self.files = sorted(os.path.basename(p) for p in glob.glob(os.path.join(A, 'scenario', 'ch00[01]_s*.json'))
                            if not p.endswith('.videos.json'))      # (the sections' clip lists are not sections)

    def videos(self):
        v = set()
        for f in self.files:
            p = os.path.join(A, 'rebuild', 'annotated', f)
            for x in json.load(open(p, encoding='utf-8')) if os.path.exists(p) else []:
                s = x.get('_src') or {}
                v.update(c['video'] for c in (s.get('copies') or [{'video': s.get('video')}]) if c.get('video'))
        return sorted(x for x in v if os.path.exists(os.path.join(A, 'frames', x + '.json'))
                      or os.path.exists(os.path.join(A, 'recordings', x + '.mp4')))


def motions01():
    """Redo chapters 0-1's motions only (2026-11-20, docs/notes/d6-x1-faces.md): their D6 motions were read with
    straightbet at x5. The chapter-1 lock is opened for the motion field only (apply_detections.py --open-motions), so
    the apply stops if anything else would change; relock by hand afterwards (--relock, after checking the diff).
    Stages, each skipped once done (archive/detect/batch/ch01/<stage>.done; logs <stage>.log):
      backup       archive/backup/ch01_motions_<stamp>/ (published and annotated chapter 0-1 files, motions_d6.json)
      frame_store  the recordings' frame stores (straightbet's x1 moments)
      motions      run.mjs detect motions=traj ... over every chapter 0-1 section -> motions_ch01.json, merged
      apply        apply_detections.py --open-motions, build_data.py
      final        check_structure.py on chapters 0-1; diff_fields.py chapter 0-1 annotated files against the backup
    """
    ctx = Ctx01()
    done = lambda s: os.path.exists(os.path.join(ctx.state, s + '.done'))
    mark = lambda s: open(os.path.join(ctx.state, s + '.done'), 'w').write(datetime.datetime.now().isoformat())
    print(f'chapters 0-1 motions: {len(ctx.files)} sections; state {os.path.relpath(ctx.state, ROOT)}', flush=True)
    try:
        if not done('backup'):
            bk = os.path.join(A, 'backup', f'ch01_motions_{datetime.datetime.now():%Y%m%d_%H%M}')
            for sub_, src in (('scenario', os.path.join(A, 'scenario')), ('annotated', os.path.join(A, 'rebuild', 'annotated'))):
                os.makedirs(os.path.join(bk, sub_), exist_ok=True)
                for f in ctx.files:
                    if os.path.exists(os.path.join(src, f)):
                        shutil.copy2(os.path.join(src, f), os.path.join(bk, sub_, f))
            shutil.copy2(os.path.join(D, 'motions_d6.json'), os.path.join(bk, 'motions_d6.json'))
            open(os.path.join(ctx.state, 'backup'), 'w').write(bk)
            mark('backup')
        if not done('frame_store'):
            note(ctx, 'frame_store running')
            run(ctx, 'frame_store', py('frame_store.py', 'build', *ctx.videos(), '--workers', '4'))
            mark('frame_store')
        if not done('motions'):
            out = 'motions_ch01.json'
            with GPU_LOCK:
                wait_gpu(ctx, 'motions')
                note(ctx, 'motions: run.mjs detect')
                run(ctx, 'motions', ['node', 'viewer/tools/run.mjs', 'detect',
                                     f'motions=traj&placement=keep&sightings=all&ss=1&ssres=0.5&smooth=high'
                                     f'&files={",".join(ctx.files)}&out={out}', '--workers', '4'])
            with PUBLISH_LOCK:
                merge('motions_d6.json', out)
            mark('motions')
        if not done('apply'):
            note(ctx, 'apply running')
            with PUBLISH_LOCK:
                run(ctx, 'apply', py('apply_detections.py', '--open-motions'))
                run(ctx, 'apply', py('viewer/tools/build_data.py'))
            mark('apply')
        if not done('final'):
            note(ctx, 'final running')
            bk = open(os.path.join(ctx.state, 'backup')).read().strip()
            run(ctx, 'final', py('check_structure.py', 'archive/scenario', '--json', 'archive/detect/structure_ch01.json'), ok=(0, 1))
            now_dir = os.path.join(ctx.state, 'annotated_now')
            shutil.rmtree(now_dir, ignore_errors=True)
            os.makedirs(now_dir)
            for f in ctx.files:
                p = os.path.join(A, 'rebuild', 'annotated', f)
                if os.path.exists(p):
                    shutil.copy2(p, os.path.join(now_dir, f))
            run(ctx, 'final', py('diff_fields.py', os.path.join(bk, 'annotated'), now_dir), ok=(0, 1))
            mark('final')
        note(ctx, 'finished: motions redone; check final.log (diff_fields), then relock: apply_detections.py --relock')
        print('finished', flush=True)
        return 0
    except Exception as e:
        note(ctx, f'stopped: {e}')
        print(f'FAILED: {e}', flush=True)
        return 1


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    global VERBOSE
    VERBOSE = '--verbose' in a
    if a[0] == 'run':
        secs = {int(x) for x in a[a.index('--sections') + 1].split(',')} if '--sections' in a else set()
        only = set(a[a.index('--only') + 1].split(',')) if '--only' in a else set()
        sys.exit(run_chapter(int(a[1]), secs, only))
    if a[0] == 'rematch':
        sys.exit(rematch(a[1]))
    if a[0] == 'retext':
        sys.exit(retext(a[1]))
    if a[0] == 'motions01':
        sys.exit(motions01())
    if a[0] == 'restore':
        return restore(a[1])
    if a[0] == 'status':
        return status(int(a[1]))
    sys.exit(__doc__)


if __name__ == '__main__':
    main()
