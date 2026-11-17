"""Make a real-client capture usable as the viewer's comparison reference (S4/V*, 2026-11-15).

After client_capture.py and client_lines.py (whose found line count must equal the expected path, less the lines lost
before a late capture start and after a stall; the partial first line is left out), this writes:
  archive/recordings/cl_<name>.mp4                  the capture in recording geometry (client_as_recording.py)
  archive/calibration/reference/cl_<name>.json      the reference timeline (viewer/public/data/reference format):
                                                    one entry per line, t = line start (its first ink, else the
                                                    boundary), end = last settled frame,
                                                    text and speaker from the served scenario
  archive/calibration/annotated/<cal file>          for a calibration scenario: its lines with _src {video, t}
build_data.py copies both into the viewer's data; then `run.mjs compare 9901` compares the viewer with the client.

usage: client_reference.py <capture name>
"""
import json, os, subprocess, sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
CAPS = os.path.join(ROOT, 'archive', 'client_caps')
CAL = os.path.join(ROOT, 'archive', 'calibration')


def main():
    name = sys.argv[1]
    cap_dir = os.path.join(CAPS, name)
    meta = json.load(open(os.path.join(cap_dir, 'meta.json'), encoding='utf-8'))
    lines = json.load(open(os.path.join(cap_dir, 'lines.json'), encoding='utf-8'))
    path, found = lines['expected_path'][lines.get('skipped', 0):], lines['found']
    if len(found) > len(path) or (len(found) < len(path) and not lines.get('stalled') and len(found) + lines.get('cut_end', 0) != len(path)):
        sys.exit(f'{len(found)} lines found for {len(path)} expected: fix the segmentation first (client_lines.py)')
    scen = meta['play']['scenario']
    data = json.load(open(os.path.join(ROOT, scen), encoding='utf-8'))
    by_id = {x['scenario_id']: x for x in data}
    video = f'cl_{name}'
    os.makedirs(os.path.join(CAL, 'reference'), exist_ok=True)
    ref = {'video': video, 'cards': [],
           'lines': [{'t': round(f.get('first_ink', f['start']), 3), 'end': round(f['end'], 3), 'name': by_id[sid]['msg_character'],
                      'text': by_id[sid]['msg_text'].replace('\n', ''), 'box': [0, 0], 'extras': [], 'scenario_id': sid}
                     for sid, f in zip(path, found) if not f.get('partial')]}
    json.dump(ref, open(os.path.join(CAL, 'reference', video + '.json'), 'w', encoding='utf-8'), ensure_ascii=False,
              indent=1)
    if os.path.normpath(os.path.dirname(os.path.join(ROOT, scen))) == os.path.normpath(CAL):
        t = {sid: f.get('first_ink', f['start']) for sid, f in zip(path, found) if not f.get('partial')}
        for x in data:
            if x['scenario_id'] in t:
                x['_src'] = {'video': video, 't': round(t[x['scenario_id']], 3), 'kind': 'client'}
        os.makedirs(os.path.join(CAL, 'annotated'), exist_ok=True)
        json.dump(data, open(os.path.join(CAL, 'annotated', os.path.basename(scen)), 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=1)
    r = subprocess.run([sys.executable, '-I', '-X', 'utf8', os.path.join(ROOT, 'analysis', 'scripts',
                                                                         'client_as_recording.py'), name])
    sys.exit(r.returncode)


if __name__ == '__main__':
    main()
