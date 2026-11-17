"""Frames for the emulator-vs-recordings check (fidelity.js &xcheck=1, 2026-11-17).

Straightbet recordings (the same client version as the emulator: CLIENT_FRAME) where Subaru (subaru01) is the card on
the street background (adv_bg012a_street, the background of the calibration captures): every stored moment of those
lines (frame_store.py moments: t + MOTION_G / 5 while the line is up). Pose candidates: the moments of cl_mlong_x1's
act lines, with the time shift fidelity.js found for each (archive/detect/fidelity_ease.json), so the viewer renders
each candidate as close to the emulator's pose as it can.

Writes viewer/public/data/xcheck.json {recordings: [{video, r, file, sid}], candidates: [{video, r, sid, truth, g}]}.
"""
import glob, json, os, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
DATA = os.path.join(ROOT, 'viewer', 'public', 'data')
MOTION_G = (0.3, 0.55, 0.8, 1.1, 1.4, 1.8, 2.3, 3.0)


def main():
    recs = []
    for f in sorted(glob.glob(os.path.join(DATA, 'scenario', 'ch*_s*.json'))):
        if f.endswith('.videos.json'):
            continue
        for x in json.load(open(f, encoding='utf-8')):
            s = x.get('_src') or {}
            if s.get('card') != 'subaru01' or x.get('bg_picture') != 'adv_bg012a_street' or x.get('video'):
                continue
            for c in s.get('copies') or [{'video': s.get('video'), 't': s.get('t')}]:
                if not (c.get('video') or '').startswith('sb_'):
                    continue
                store = os.path.join(ROOT, 'archive', 'frames', c['video'] + '.json')
                if not os.path.exists(store):
                    continue
                idx = json.load(open(store, encoding='utf-8'))['frames']
                for g in MOTION_G:
                    r = c['t'] + g / 5
                    i = int(r * 30 + 1e-6)
                    if str(i) in idx:
                        recs.append({'video': c['video'], 'r': round(i / 30 + 0.5 / 30, 4), 'file': os.path.basename(f), 'sid': x['scenario_id']})
    fid = json.load(open(os.path.join(ROOT, 'archive', 'detect', 'fidelity_ease.json'), encoding='utf-8'))['entries']
    ev = {(e['video'], e['sid']): e for e in json.load(open(os.path.join(DATA, 'mtraj_eval.json'), encoding='utf-8'))}
    cands = []
    for e in fid:
        if e['video'] != 'cl_mlong_x1':
            continue
        src = ev[(e['video'], e['sid'])]
        speed = 1
        for m in e['moments']:
            i = int((src['t'] + MOTION_G[m['k']] / speed) * 30 + 1e-6)
            cands.append({'video': e['video'], 'r': round(i / 30 + 0.5 / 30, 4), 'sid': e['sid'], 'truth': e['truth'],
                          'g': round(m['g'] + m['d'], 3), 'card': e['card'], 'bg': src['bg'], 'tw': e.get('talks')})
    lines = len({(r['file'], r['sid'], r['video']) for r in recs})
    print(f'{len(recs)} recording frames ({lines} sightings, {len({r["video"] for r in recs})} videos); {len(cands)} candidates')
    json.dump({'recordings': recs, 'candidates': cands}, open(os.path.join(DATA, 'xcheck.json'), 'w', encoding='utf-8'))


if __name__ == '__main__':
    main()
