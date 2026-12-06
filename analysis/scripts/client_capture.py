"""Capture the real client playing one scenario file (S4, 2026-11-15).

Needs: BlueStacks running with the game, `wm size 1440x1080` (1080x1440 portrait capture), redirect_on.ps1 run, and
rz_local_server.py running on 209.25.140.16. Writes archive/client_caps/play.json (what the server serves), boots the
client into the ADV player (Login at tutorial step 3), turns on AUTO and records the screen with Android's screenrecord in
chunks that overlap by 10 s (one file is capped at 3 minutes; client_frames.align joins them on one clock) until the
client reports the section's end (AdventureFinish), the screen stops changing for 60 s, or --minutes is reached.

Output archive/client_caps/<name>/: part_NN.mp4 (1080x1920 frames, the 1080x1440 picture in the top rows; variable frame
rate with real timestamps), meta.json (play config, per-part host start time, the server requests seen during capture).

--speed taps SPEED (x5.0) after AUTO, as straightbet played (D6, 2026-11-17); the button's colour before and after the
tap goes to meta.json (speed_button), and the line intervals in lines.json show whether it took.

usage: client_capture.py <scenario.json> <name> [--route N] [--choices '{"12": 1}'] [--minutes M] [--speed]
"""
import argparse, json, os, subprocess, sys, time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client_frames  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
CAPS = os.path.join(ROOT, 'archive', 'client_caps')
ADB = [os.environ.get('ADB', 'adb'), '-s', os.environ.get('ADB_SERIAL', 'emulator-5554')]
LOG = os.path.join(CAPS, 'server_log.jsonl')
CHUNK = 175                                          # seconds per screenrecord file (limit 180)
OVERLAP = 30                                         # seconds the next chunk starts before this one ends (the loop can block ~15 s)
TAP_NOTICE, TAP_START, TAP_AGREE, TAP_AUTO = (540, 1000), (540, 700), (740, 1250), (330, 1380)
TAP_SPEED = (457, 1362)                              # SPEED x5.0, right of AUTO


def adb(*args, **kw):
    return subprocess.run(ADB + list(args), capture_output=True, **kw)


def tap(xy):
    adb('shell', 'input', 'tap', str(xy[0]), str(xy[1]))


def screenshot():
    png = adb('exec-out', 'screencap', '-p').stdout
    return cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)


def log_lines():
    return open(LOG, encoding='utf-8').read().splitlines() if os.path.exists(LOG) else []


def boot(n0):
    adb('shell', 'am', 'force-stop', 'com.sega.stella')
    adb('shell', 'monkey', '-p', 'com.sega.stella', '-c', 'android.intent.category.LAUNCHER', '1')
    time.sleep(40); tap(TAP_NOTICE); time.sleep(12); tap(TAP_START); time.sleep(10); tap(TAP_AGREE)
    for _ in range(60):                               # wait for the resume answer carrying our scenario
        if any('+play:' in l for l in log_lines()[n0:]):
            return True
        time.sleep(1)
    return False


def box():
    g = screenshot()
    return None if g is None else cv2.resize(g[120:330], (270, 52)).astype(int)


def first_line():
    """Wait for the first line's text to settle (the scene loads for a few seconds after the resume answer; a tap
    during loading is lost). Returns the settled text box."""
    prev = None
    for _ in range(60):
        b = box()
        if prev is not None and b is not None and b.std() > 20 and np.abs(b - prev).mean() < 1.0:
            return b
        prev = b
        time.sleep(1)
    return prev


def auto_on():
    """The AUTO button is pink while auto mode is on (BGR ~176,135,238) and grey when off (~135,134,132)."""
    png = adb('exec-out', 'screencap', '-p').stdout
    im = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
    if im is None:
        return None
    b, g, r = im[1355:1405, 305:355].reshape(-1, 3).mean(0)
    return r - g > 60


def speed_colour():
    """Mean BGR of the SPEED button's face (grey-white and translucent while off)."""
    png = adb('exec-out', 'screencap', '-p').stdout
    im = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
    return None if im is None else [round(float(v), 1) for v in im[1330:1395, 425:490].reshape(-1, 3).mean(0)]


def start_auto(prev):
    """Tap AUTO and check that the text box changes; tap again if it does not."""
    for _ in range(3):
        tap(TAP_AUTO)
        for _ in range(20):
            time.sleep(1)
            b = box()
            if b is not None and np.abs(b - prev).mean() > 6:
                return True
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('scenario'); ap.add_argument('name')
    ap.add_argument('--route', type=int, default=0)
    ap.add_argument('--choices', default='{}')
    ap.add_argument('--minutes', type=float, default=40)
    ap.add_argument('--align-only', action='store_true', help='only (re)align the parts of an existing capture')
    ap.add_argument('--speed', action='store_true', help='speed mode (x5) on before AUTO')
    a = ap.parse_args()
    out = os.path.join(CAPS, a.name)
    if a.align_only:
        return finish(out, json.load(open(os.path.join(out, 'meta.json'), encoding='utf-8')))
    os.makedirs(out, exist_ok=True)
    src = os.path.relpath(os.path.join(ROOT, a.scenario) if not os.path.isabs(a.scenario) else a.scenario,
                          ROOT).replace(os.sep, '/')
    cfg = {'route': a.route, 'decide_choices': True, 'choices': json.loads(a.choices)}
    manifest = json.load(open(os.path.join(ROOT, src), encoding='utf-8'))
    if isinstance(manifest, dict) and 'queue' in manifest:   # a queue of sections, played one after another
        cfg['queue'] = manifest['queue']
    else:
        cfg['scenario'] = src
    n_sections = len(cfg.get('queue', [None]))
    json.dump(cfg, open(os.path.join(CAPS, 'play.json'), 'w', encoding='utf-8'))
    n0 = len(log_lines())
    if not boot(n0):
        sys.exit('the client never asked for the scenario (is the server running? see server_log.jsonl)')
    settled = first_line()
    meta = {'play': cfg, 'parts': []}
    recs = []

    def record(k):
        """Start chunk k. Chunks overlap by OVERLAP s, so there is no gap; client_frames.align joins them."""
        t0 = time.time()
        recs.append(subprocess.Popen(ADB + ['shell', 'screenrecord', '--time-limit', str(CHUNK), '--bit-rate',
                                            '12000000', f'/sdcard/rz_cap_{k:02d}.mp4']))
        meta['parts'].append({'file': f'part_{k:02d}.mp4', 'host_start': t0})
        print(f'part {k + 1} started', flush=True)

    record(0)
    meta['started'] = meta['parts'][0]['host_start']
    time.sleep(2)                                     # line 1 is on screen and recorded; now start AUTO
    if not start_auto(settled):
        adb('shell', 'pkill', '-INT', 'screenrecord')
        sys.exit('AUTO did not take: the first line never advanced')
    if a.speed:
        # after AUTO: turning AUTO on resets speed mode (UIController.ResetAutoSpeedMode; the first try, SPEED before
        # AUTO, played at x1). The button is pink while on (BGR ~186,143,250), grey-white while off (~224,223,222).
        before = speed_colour()
        tap(TAP_SPEED)
        time.sleep(1.0)
        after = speed_colour()
        meta['speed_button'] = {'before': before, 'after': after}
        print('speed button', meta['speed_button'], flush=True)
        if not after or after[2] - after[1] < 60:
            adb('shell', 'pkill', '-INT', 'screenrecord')
            sys.exit('SPEED did not take')
    last, still, why, sections_seen = None, 0, 'time limit', 0
    last_box, box_still = None, 0
    deadline = time.time() + a.minutes * 60
    while time.time() < deadline:
        time.sleep(5)
        if time.time() - meta['parts'][-1]['host_start'] >= CHUNK - OVERLAP:
            record(len(meta['parts']))
        g = screenshot()
        g = cv2.resize(g, (135, 240)).astype(int) if g is not None else None
        still = still + 5 if last is not None and g is not None and np.abs(g - last).mean() < 1.0 else 0
        last = g if g is not None else last
        # the section's end: the client reports AdventureFinish, then asks for the next section, which play mode would
        # answer with the same scenario again (it loops)
        done = sum('AdventureFinish' in l for l in log_lines()[n0:])
        if done >= n_sections:
            why = 'section finished' if n_sections == 1 else f'{done} sections finished'
            break
        if done > sections_seen:                      # the next queued section starts: auto mode may not carry over
            sections_seen = done
            # a new section's first line waits for input even with auto on (lib_test, 2026-11-15: AUTO pink, line 1
            # held for minutes; the same when 1002 looped). Toggling AUTO off and on starts its timer; a tap on the
            # scene advances the line if it still holds.
            settled_next = first_line()
            if auto_on():
                tap(TAP_AUTO)
                time.sleep(1)
            tap(TAP_AUTO)
            time.sleep(1)
            if not auto_on():
                tap(TAP_AUTO)
            for _ in range(10):
                time.sleep(1)
                b = box()
                if b is not None and settled_next is not None and np.abs(b - settled_next).mean() > 6:
                    break
            else:
                print('section start still holding after AUTO off/on: tapping the scene', flush=True)
                tap(TAP_NOTICE)
        if still >= 60:
            why = 'screen still for 60 s'
            break
        # a hang that keeps animating (the scene moves, the line never changes): the text box unchanged for 45 s
        bx = box()
        if bx is not None and last_box is not None and np.abs(bx - last_box).mean() < 2:
            box_still += 5
        else:
            box_still, last_box = 0, bx
        if box_still >= 45:
            why = 'hung: the same line for 45 s'
            break
    time.sleep(3)
    adb('shell', 'pkill', '-INT', 'screenrecord')
    for r in recs:
        r.wait()
    adb('shell', 'am', 'force-stop', 'com.sega.stella')
    print('stopped:', why, flush=True)
    time.sleep(2)
    for p in meta['parts']:                           # pulled at the end: a pull during recording delays the next start
        adb('pull', '/sdcard/rz_cap_' + p['file'][5:], os.path.join(out, p['file']))
    adb('shell', 'rm', '-f', '/sdcard/rz_cap_*.mp4')
    meta['stopped'] = why
    meta['server_requests'] = [json.loads(l) for l in log_lines()[n0:]]
    fin = [r for r in meta['server_requests'] if r.get('endpoint') == 'AdventureFinish.do']
    if fin:                                           # the section's end on the capture clock (server log, whole s)
        meta['finished_at'] = time.mktime(time.strptime(fin[-1]['time'], '%Y-%m-%d %H:%M:%S')) - meta['started']
    finish(out, meta)


def finish(out, meta):
    meta['alignment'] = client_frames.align(out, meta)
    print('alignment', meta['alignment'])
    json.dump(meta, open(os.path.join(out, 'meta.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('wrote', out)


if __name__ == '__main__':
    main()
