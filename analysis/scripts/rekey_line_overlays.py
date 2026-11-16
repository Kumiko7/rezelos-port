"""Re-key the scenario ids in overlays keyed by line key ("video|t", optionally "#suffix") after a rebuild renumbered
the lines (D1 unread lines, 2026-11-16).

The review overlays (fx_*_review.json, fx_rank_cutin.json, fx_se_cutin.json, ...) are keyed by the line's sighting,
which survives a rebuild, but each entry also stores the scenario_id (and section) it was made for, and the scripts that
read them (detect_cutin.py commands, review_commands.py, apply_detections.py) treat a different id as a changed line.
This translates each entry's id to the line that now holds that sighting as its _src (video, t) in the annotated copy.
Verdicts and evidence are not touched. An entry whose sighting is no longer a line's _src is left alone and listed.

usage: rekey_line_overlays.py <overlay.json>...    (in place; take a backup first)
"""
import collections, glob, json, os, sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))


def line_index():
    out = {}
    for p in glob.glob(os.path.join(ROOT, 'archive', 'rebuild', 'annotated', '*.json')):
        if p.endswith('.videos.json'):
            continue
        sec = os.path.basename(p)
        for x in json.load(open(p, encoding='utf-8')):
            s = x.get('_src') or {}
            if s.get('video') and s.get('t') is not None:
                out[f"{s['video']}|{s['t']}"] = (sec, x['scenario_id'])
    return out


def main():
    idx = line_index()
    for path in sys.argv[1:]:
        d = json.load(open(path, encoding='utf-8'))
        c, gone = collections.Counter(), []
        for k, v in d['lines'].items():
            if not isinstance(v, dict) or 'scenario_id' not in v:
                continue
            hit = idx.get(k.split('#')[0])
            if hit is None:
                gone.append(k)
                c['not a line now'] += 1
                continue
            sec, sid = hit
            if v.get('section') not in (None, sec):
                gone.append(k)
                c['other section'] += 1
                continue
            if v['scenario_id'] == sid:
                c['same'] += 1
                continue
            v['scenario_id'] = sid
            c['re-keyed'] += 1
        d.setdefault('meta', {})['rekeyed'] = dict(script='analysis/scripts/rekey_line_overlays.py', counts=dict(c))
        json.dump(d, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print(os.path.basename(path), dict(c), gone[:5])


if __name__ == '__main__':
    main()
