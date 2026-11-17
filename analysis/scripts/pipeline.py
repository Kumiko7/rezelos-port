"""Pipeline status (F3, 2026-11-17): which stages are stale, i.e. have an input newer than their output.

The stage table follows docs/findings.md "Re-running the pipeline". A stage is stale when an input is newer than the
stage's last run: its stamp (archive/.pipeline/<stage>.stamp, written by the scripts that write their outputs only when
the content changes: apply_detections.py, build_data.py, frame_store.py), else its oldest output. This only reports;
the stages are run by hand in the order listed (several need the GPU or a review step). Since F2 the publish step
(apply_detections.py) always starts from archive/scenario_build, so running it again is always safe; finalize_rebuild.py
only backs up the OCR run and writes the report (publish overwrites what it copies). Generated viewer files are written
only when their content changes (build_data.py write_json), so their times mean something. A code edit counts as a
change: a stage whose script was edited shows as stale even if its results would not move.

usage: pipeline.py [status] [-v]      (-v: name the inputs that are newer than the output)
"""
import glob, os, sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
S = 'analysis/scripts/'

# name, how to run it, inputs, outputs (paths relative to the repo; globs allowed)
STAGES = [
    ('build', 'build_sections.py archive/scenario_build archive/build_report.json; minor_choices.py; apply_voices.py',
     ['archive/ocr_units/*.json', 'analysis/overrides/*.json', S + 'build_sections.py', S + 'minor_choices.py', S + 'apply_voices.py'],
     ['archive/scenario_build/ch*_s*[0-9].json']),
    ('viewer data', 'viewer/tools/build_data.py',
     ['archive/rebuild/annotated/ch*_s*[0-9].json', 'viewer/tools/build_data.py', 'archive/detect/speakers_learned.json'],
     ['viewer/public/data/index.json']),
    ('frame store', 'frame_store.py build',
     ['viewer/public/data/reference/*.json', S + 'frame_store.py'], ['archive/frames/*.json']),
    ('backgrounds', 'detect_bg.py', ['archive/scenario_build/ch*_s*[0-9].json', S + 'detect_bg.py'], ['archive/detect/bg.json']),
    ('points', 'detect_points.py', [S + 'detect_points.py'], ['archive/detect/points.json']),
    ('music', 'detect_bgm.py', [S + 'detect_bgm.py'], ['archive/detect/bgm_music.json']),
    ('cards (GPU)', 'node viewer/tools/run.mjs detect "placement=keep" [--workers N]',
     ['viewer/src/detect.js', 'viewer/public/data/index.json'], ['archive/detect/cards.json']),
    ('empty screens', 'check_empty_settled.py', ['archive/detect/cards.json', S + 'check_empty_settled.py'], ['archive/detect/empty_settled.json']),
    ('wiki choices', 'reconcile_choices.py --arrows archive/detect/arrows.json (reads _src.pre_wiki from the publish step)',
     ['archive/detect/arrows.json', 'archive/external/*', S + 'reconcile_choices.py'], ['archive/detect/choices_wiki.json']),
    ('text fixes', 'verify_text.py run ...; text_fix.py build ...', [S + 'verify_text.py', S + 'text_fix.py'], ['archive/detect/text_fix.json']),
    ('commands', 'detect_commands.py detect; detect_cutin.py commands; fog_episodes.py; review_commands.py',
     ['archive/detect/commands_detect.json', 'archive/detect/fx_*_review.json', S + 'review_commands.py'], ['archive/detect/commands.json']),
    ('publish', 'apply_detections.py (from archive/scenario_build)',
     ['archive/scenario_build/ch*_s*.json', 'archive/detect/bg.json', 'archive/detect/fog.json', 'archive/detect/cards.json',
      'archive/detect/points.json', 'archive/detect/bgm_music.json', 'archive/detect/choices_wiki.json', 'archive/detect/sfx_hits.json',
      'archive/detect/text_fix.json', 'archive/detect/commands.json', 'archive/detect/slot2_waits.json', 'archive/detect/empty_settled.json',
      'archive/detect/speakers_learned.json', S + 'apply_detections.py'],
     ['archive/rebuild/annotated/ch*_s*[0-9].json']),
]


STAMPS = os.path.join(ROOT, 'archive', '.pipeline')


def stamp(stage):
    """Called by a stage's script when it finishes: the stage ran now (its outputs are written only when they change,
    so their own times do not say when it last ran)."""
    os.makedirs(STAMPS, exist_ok=True)
    open(os.path.join(STAMPS, stage + '.stamp'), 'w').close()


def files(patterns):
    out = []
    for p in patterns:
        out += [f for f in glob.glob(os.path.join(ROOT, p)) if os.path.isfile(f)]
    return out


def main():
    verbose = '-v' in sys.argv
    print(f"{'stage':14s} {'state':8s} how")
    for name, how, ins, outs in STAGES:
        i, o = files(ins), files(outs)
        sp = os.path.join(STAMPS, name + '.stamp')
        if not o:
            state, newer = 'missing', []
        else:
            oldest = os.path.getmtime(sp) if os.path.exists(sp) else min(os.path.getmtime(f) for f in o)
            newer = [f for f in i if os.path.getmtime(f) > oldest]
            state = 'stale' if newer else 'ok'
        print(f'{name:14s} {state:8s} {how}')
        if verbose and newer:
            for f in sorted(newer, key=os.path.getmtime, reverse=True)[:5]:
                print(f'{"":24s}newer: {os.path.relpath(f, ROOT)}')


if __name__ == '__main__':
    main()
