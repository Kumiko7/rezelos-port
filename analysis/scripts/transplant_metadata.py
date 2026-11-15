"""RETIRED 2026-11-15: apply_detections.py now reproduces the published data from the build and the overlays (outfits are
decided per scene, docs/notes/d5-outfits.md). Kept for reference; do not run it in the pipeline.

Carry the published line metadata over a rebuild, line by line.

This exists because the published motion, character (and the other detected) values come from runs the
overlays in archive/detect no longer reproduce: re-applying the overlays to a fresh build gives about 200
different `motion` and 35 different `character` fields (apply_detections.py is only a fixpoint of the
published state), and lines without a server donor inherit their metadata in depth-first order, which a
structure fix changes. Only structure (ids, transitions, branch labels, replies, points, faces) should
change in such a rebuild, so each line that exists in both the old and the new annotated files, matched by
(_src.video, _src.t) (server_pos for the invisible lines), gets the old values of METADATA, and the old
detection fields of its `_src`. Retire it when a clean re-detection replaces the published values.

Writes the annotated files in place and rewrites the clean copies in the scenario directory from them
(what apply_detections.py does). EXEMPT lists the lines whose voice is allowed to differ.

msg_text is restored like the other fields, except on a line whose _src.text_fix is set: that is a detection
result (archive/detect/text_fix.json, applied by apply_detections.py) and the old value is the text it
replaced, so restoring it would undo the fix. `_src.text_fix` itself is not in SRC_FIELDS for the same
reason (the loop below drops _src fields the old line lacks).

command is restored from the old file like the other fields, then the commands detect_commands.py put on the line
(`_src.commands`, applied by apply_detections.py from archive/detect/commands.json; the old annotated files predate
them, so their `command` lacks them) are joined back into their slots. `_src.commands` / `_src.data_command` are not in
SRC_FIELDS, so they stay as apply_detections.py wrote them. If the old files already carry them, nothing is added twice.

usage: transplant_metadata.py <old annotated dir> [<annotated dir> [<scenario dir>]]
"""
import collections, glob, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))      # python -I does not put the script's folder on the path
from apply_detections import join_command

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive')
METADATA = ('bg_picture', 'bg_music', 'se', 'character', 'character_image', 'motion', 'voice', 'video',
            'talk_chara', 'command', 'position', 'msg_text', 'msg_character')
# detection results in _src that describe those fields (choice, copies, points, reward_from are structure)
SRC_FIELDS = ('bg_score', 'effect', 'data_bg', 'card', 'card_score', 'card_motion', 'card_idle', 'data_character',
              'data_motion', 'data_msg_character', 'data_bg_music', 'data_se', 'se_heard', 'music')
EXEMPT = {('06_aoO02XVDRhw', 726.0, 'voice'), ('06_aoO02XVDRhw', 728.83, 'voice')}   # 1029/40, 41 gain a voice


def key(x):
    s = x.get('_src') or {}
    if s.get('t') is not None:
        return (s.get('video'), round(s['t'], 2))
    return ('server', tuple(s.get('server_pos') or ()))


def main():
    old_dir = sys.argv[1]
    ann = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, 'rebuild', 'annotated')
    scen = sys.argv[3] if len(sys.argv) > 3 else os.path.join(ROOT, 'scenario')
    changed, total = collections.Counter(), 0
    for p in sorted(glob.glob(os.path.join(ann, 'ch*_s*[0-9].json'))):
        name = os.path.basename(p)
        op = os.path.join(old_dir, name)
        if not os.path.exists(op):
            continue
        old = {key(x): x for x in json.load(open(op, encoding='utf-8'))}
        lines = json.load(open(p, encoding='utf-8'))
        for x in lines:
            o = old.get(key(x))
            if o is None:
                continue
            total += 1
            for f in METADATA:
                if f == 'msg_text' and (x.get('_src') or {}).get('text_fix'):
                    continue                    # corrected by the rendered-text check: keep the fix
                if f in o and x.get(f) != o[f] and not (key(x) + (f,)) in EXEMPT:
                    if f == 'command' and (x.get('_src') or {}).get('commands'):
                        new = list(o[f])
                        for c in x['_src']['commands']:
                            join_command(new, c['slot'], c['command'])
                        if x.get(f) == new:
                            continue
                        x[f] = new
                    else:
                        x[f] = o[f]
                    changed[f] += 1
            xs, os_ = x.setdefault('_src', {}), o.get('_src') or {}
            for f in SRC_FIELDS:
                if f in os_:
                    xs[f] = os_[f]
                else:
                    xs.pop(f, None)
        json.dump(lines, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
        for x in lines:
            x.pop('_src', None)
        json.dump(lines, open(os.path.join(scen, name), 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    print(f'{total} matching lines; fields put back: {dict(changed)}')


if __name__ == '__main__':
    main()
