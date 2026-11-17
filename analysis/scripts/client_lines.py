"""Line timing in a real-client capture (S4, 2026-11-15).

A capture (client_capture.py) is screen video only. Line starts are found from the text rows of the box at the top of
the 1080x1440 picture (TEXT: below the speaker name, above the 分岐発生 banner, left of the next-page icon). Text is
"ink": dark glyphs on the light speech bubble, light glyphs on the dark narration box (chosen per frame by the region's
median). Typing only adds ink; a new line removes the old line's ink (or the whole box goes). So a line boundary is a
frame where many ink pixels of LAG frames earlier are gone (after a 1-pixel dilation against compression jitter).
Boundaries closer than MERGE seconds are one (box animations). A whole-frame diff, used first, missed text replaced
inside an unchanged bubble (two lines of one speaker): the old text is a small part of the region.
The expected sequence of lines comes from the served scenario with the server's branch rules (rz_local_server.play),
so the count can be checked.

usage: client_lines.py <capture name> [--skip N]      -> archive/client_caps/<name>/lines.json
"""
import json, os, sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client_frames  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
CAPS = os.path.join(ROOT, 'archive', 'client_caps')
TEXT = (150, 290, 220, 840)   # y0, y1, x0, x1 in the 1080x1440 picture: the text rows of box and bubble
SCALE = 2                      # downscale of the text region
LAG = 3                        # frames back that ink is compared with (~0.1 s at 30 fps)
REMOVED = 40                   # ink pixels (at 1/SCALE) gone that make a boundary
MERGE = 0.5                    # seconds: boundaries closer than this are one
CONTINUE = 0.7                # ink kept across a boundary (share of the settled text): a reflow, not a new line
STALL = 60                     # seconds: a piece this long is a line the client never left (the capture ran out on it)
MIN_LINE = 0.85                # seconds: a shorter piece belongs to the next line (box animating in: <= 0.80 s over 65
                               # pieces in s1002_r1; the shortest real line, 'cardout' with no wait: 0.87 s, lib_b07)


def expected_path(cfg):
    """Scenario ids in play order; for a queue, [file index, scenario id] pairs over all its files."""
    if cfg.get('queue'):
        return [[k, sid] for k, f in enumerate(cfg['queue']) for sid in expected_path(dict(cfg, queue=None, scenario=f))]
    lines = {x['scenario_id']: x for x in json.load(open(os.path.join(ROOT, cfg['scenario']), encoding='utf-8'))}
    picks = {int(k): v for k, v in (cfg.get('choices') or {}).items()}
    path, sid, seen = [], min(lines), set()
    while sid in lines and sid not in seen:
        seen.add(sid)
        x = lines[sid]
        path.append(sid)
        bl = x.get('branch_list') or []
        if not bl:
            break
        if len(bl) > 1 and not any(b.get('msg_quote') or b.get('msg_quote_subject') for b in bl):
            b = bl[min(cfg.get('route', 0), len(bl) - 1)]
        else:
            b = bl[min(picks.get(sid, 0), len(bl) - 1)] if len(bl) > 1 else bl[0]
        tl = b.get('transition_list') or []
        if not tl or tl[0].get('next_scenario_label') in ('FINISH', 'FAILD', 'FAILED'):
            break
        nxt = tl[0]['next_scenario_id']
        if tl[0].get('next_section_id') not in (0, None, x['uniq_id'] // 10**8):
            break
        sid = nxt
    return path


def expected_texts(cfg):
    """Character counts (no whitespace) of the expected lines, in path order."""
    import re
    if cfg.get('queue'):
        return [n for f in cfg['queue'] for n in expected_texts(dict(cfg, queue=None, scenario=f))]
    lines = {x['scenario_id']: x for x in json.load(open(os.path.join(ROOT, cfg['scenario']), encoding='utf-8'))}
    return [len(re.sub(r'\s', '', lines[sid].get('msg_text') or '')) for sid in expected_path(cfg)]


def ink(fr):
    y0, y1, x0, x1 = TEXT
    g = cv2.cvtColor(fr[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
    g = cv2.resize(g, (g.shape[1] // SCALE, g.shape[0] // SCALE), interpolation=cv2.INTER_AREA)
    return (g < 110) if np.median(g) > 128 else (g > 170)


def finished_at(meta):
    """Capture time of the section's end: the client's AdventureFinish request (server log time, whole seconds; the
    finish follows the last line's wait, so the second's rounding cuts no line)."""
    import time
    if 'finished_at' in meta:
        return meta['finished_at'] + 3
    fin = [r for r in meta.get('server_requests', []) if r.get('endpoint') == 'AdventureFinish.do']
    return time.mktime(time.strptime(fin[-1]['time'], '%Y-%m-%d %H:%M:%S')) - meta['started'] + 3 if fin else 1e9


def box_signal(cap_dir, meta, masks=None):
    """Per frame: capture time, ink pixel count, ink pixels removed since LAG frames before (and, given a list, each
    frame's ink mask, bit-packed)."""
    ts, counts, removed = [], [], []
    hist = []
    kernel = np.ones((3, 3), np.uint8)
    for t, fr in client_frames.frames(cap_dir, meta, stop=finished_at(meta)):
        m = ink(fr)
        near = cv2.dilate(m.astype(np.uint8), kernel) > 0
        removed.append(int((hist[-LAG] & ~near).sum()) if len(hist) >= LAG else 0)
        hist = (hist + [m])[-LAG:]
        counts.append(int(m.sum()))
        ts.append(t)
        if masks is not None:
            masks.append(np.packbits(m))
    return np.array(ts), np.array(counts), np.array(removed)


def segment(ts, counts, removed):
    """Lines between boundaries. A line's start is the first frame after its boundary cluster; its end the last frame
    before the next boundary."""
    hits = np.nonzero(removed >= REMOVED)[0]
    bounds = []                                       # [first, last] frame index of each boundary cluster
    for i in hits:
        if bounds and ts[i] - ts[bounds[-1][1]] < MERGE:
            bounds[-1][1] = i
        else:
            bounds.append([i, i])
    starts = [0] + [b[1] + 1 for b in bounds]
    ends = [b[0] - 1 for b in bounds] + [len(ts) - 1]
    lines = []
    for a, e in zip(starts, ends):
        a, e = min(a, len(ts) - 1), max(e, 0)
        if counts[a:e + 1].max(initial=0) == 0:      # no text at all between two boundaries (a box animation)
            continue
        lines.append({'start': float(ts[a]), 'end': float(ts[e]), 'ink': int(counts[a:e + 1].max())})
    return lines


def first_ink(found, ts, masks, shape):
    """A line's first ink (V2, 2026-11-16): the boundary dates a line from the end of the old text's removal, which on a card
    or background change comes well before the new box (blur and dimming read as ink removed and added). The first ink is
    the first frame after the previous line's end where ink matching the line's settled text (its mask 0.1 s before the
    end, dilated) is present, with little ink elsewhere (no background texture read as ink), after a frame with less."""
    kernel = np.ones((3, 3), np.uint8)
    unpack = lambda i: np.unpackbits(masks[i])[:shape[0] * shape[1]].reshape(shape).astype(bool)
    for k, l in enumerate(found):
        if l.get('partial'):
            continue
        ie = max(0, int(np.searchsorted(ts, l['end'] - 0.1)))
        final = cv2.dilate(unpack(ie).astype(np.uint8), kernel) > 0
        need = max(6, int(0.02 * final.sum()))
        i0 = int(np.searchsorted(ts, found[k - 1]['end'])) + 1 if k else 0
        low = False
        for i in range(i0, ie):
            m = unpack(i)
            on, off = int((m & final).sum()), int((m & ~final).sum())
            if on < need:
                low = True
            elif low and off <= max(20, 0.3 * on):
                l['first_ink'] = float(ts[i])
                break


def carry_short(lines):
    """Pieces shorter than MIN_LINE go to the next line."""
    # a piece shorter than MIN_LINE is the box or bubble animating in (or a title card): part of the next line
    out = []
    for k, l in enumerate(lines):
        if out and out[-1].get('carry'):
            l = dict(l, start=out.pop()['start'])
        if l['end'] - l['start'] < MIN_LINE and k + 1 < len(lines):
            l = dict(l, carry=True)
        out.append(l)
    return out


def continuations(lines, ts, counts):
    """Join a piece to the one before when the box never emptied between them. A new line clears the box before typing
    (ink at the boundary falls to <= 0.1 of the settled text); a long word wrapping onto the next row while it types
    moves the text instead, which reads as ink removed but keeps it all (ratio ~1.0). lib_b01: 4 such splits,
    s1002_r1: 26 (181 pieces for 155 lines); nothing between 0.6 and 0.9 in either."""
    out = []
    for l in lines:
        if out:
            ia = int(np.searchsorted(ts, out[-1]['end'] - 0.2))
            ib = int(np.searchsorted(ts, l['start']))
            if counts[ia] > 30 and counts[ia:ib + 4].min() / counts[ia] >= CONTINUE:
                out[-1] = dict(out[-1], end=l['end'], ink=max(out[-1]['ink'], l['ink']),
                               joined=out[-1].get('joined', 0) + 1)
                continue
        out.append(l)
    return out


def segment_speed(ts, counts, bare=5000, bubble=2500, merge=0.2):
    """Speed mode (D6, 2026-11-17, mlong_x5): lines come every 0.467 s, and each one's bubble is up only ~0.1 s of it.
    Without the bubble the text region's median is dark, so ink() counts the bright background (~6,800 pixels on
    adv_bg012a_street); with it, the glyphs (~1,500). A line starts where the count falls under `bubble` after frames
    over `bare`; a second fall within `merge` s is the bubble flickering, not a line. (Thresholds are for this
    background: check the histogram on another one.)"""
    falls = [i for i in range(3, len(counts)) if counts[i] < bubble and counts[i - 3:i].max() > bare and counts[i - 1] >= bubble]
    starts = []
    for i in falls:
        if not starts or ts[i] - ts[starts[-1]] >= merge:
            starts.append(i)
    return [{'start': float(ts[a]), 'first_ink': float(ts[a]), 'end': float(ts[b - 1]) if b else float(ts[-1]),
             'ink': int(counts[a:b].max() if b else counts[a:].max())}
            for a, b in zip(starts, starts[1:] + [None])]


def main():
    name = sys.argv[1]
    cap_dir = os.path.join(CAPS, name)
    meta = client_frames.load_meta(cap_dir)
    path = expected_path(meta['play'])
    # speed mode (client_capture.py --speed): the box animations and the auto wait run on game time, five times faster
    # (D6, 2026-11-17: x5 lines last ~0.7 s, under MIN_LINE, and were all carried into the next one)
    global MIN_LINE, MERGE
    speed = 5 if meta.get('speed_button') else 1
    MIN_LINE, MERGE = MIN_LINE / speed, MERGE / speed
    masks = []
    ts, counts, removed = box_signal(cap_dir, meta, masks)
    # reflow joins first: a reflow's tail can be shorter than MIN_LINE and belongs to the line before, not the next
    # (lib_b04: 'adv_ef_on_fire_parmanent01 cardout' wrapped 0.8 s before its line ended)
    found = (segment_speed(ts, counts) if speed > 1 else
             carry_short(continuations(segment(ts, counts, removed), ts, counts)))
    # what starts after the section's end (AdventureFinish, logged in whole seconds) is the empty scene left behind
    end = finished_at(meta) - 3
    after = [f for f in found if f['start'] > end - 1]
    found = [f for f in found if f['start'] <= end - 1]
    if after:
        print('dropped', len(after), 'segment(s) after the section end at', round(end, 1))
    # a capture that starts with a line already on screen (the boot took longer than the first lines) has lost the lines
    # before it: the first piece is marked partial (its start is the capture's start). A line the client never leaves (a
    # movie that does not load waits on its SKIP button) ends the capture: pieces from there on are dropped. The path is
    # then aligned by duration: the offset whose expected in-line times (0.1 s x characters + 1.5) fit the pieces best.
    if found and len(ts) and found[0]['start'] <= float(ts[0]) + 0.05:
        found[0]['partial'] = True
    texts = expected_texts(meta['play'])
    stall = next((k for k, f in enumerate(found) if f['end'] - f['start'] > STALL), None)
    if stall is not None:
        print('stalled: piece', stall, 'lasts', round(found[stall]['end'] - found[stall]['start']), 's; it and',
              len(found) - stall - 1, 'later piece(s) dropped')
        found = found[:stall]
    def cost(off):
        return sum(min(2.0, abs(f['end'] - f['start'] - (0.1 * texts[off + k] + 1.5) / speed))
                   for k, f in enumerate(found) if not f.get('partial') and off + k < len(texts))
    offsets = range(0, max(0, len(path) - len(found)) + 1)
    # speed mode: the auto wait is not (0.1 s x characters + 1.5) / 5 (mlong_x5: 0.467 s for every 48-character line), so
    # the path is aligned from the section's end, where the capture stops
    skipped = min(offsets, key=cost) if speed == 1 else offsets[-1]
    if '--skip' in sys.argv:
        # set by hand from evidence on the frames (mlong_x5: the card switch to Emilia, the one longer interval, falls
        # before found line 37 = path line 38, so 1 line was before the capture and its last 3 lines were cut)
        skipped = int(sys.argv[sys.argv.index('--skip') + 1])
    if len(offsets) > 1:
        print('alignment: offset', skipped, 'of', list(offsets), 'costs', [round(cost(o), 1) for o in offsets])
    y0, y1, x0, x1 = TEXT
    if speed == 1:
        first_ink(found, ts, masks, ((y1 - y0) // SCALE, (x1 - x0) // SCALE))
    late = [round(f['first_ink'] - f['start'], 2) for f in found if 'first_ink' in f]
    print('first ink found for', len(late), 'of', len(found), 'lines; first ink - start, histogram',
          np.histogram(late, bins=[-5, -0.2, -0.05, 0.05, 0.2, 0.5, 1, 5])[0].tolist() if late else [])
    print('joined', sum(f.get('joined', 0) for f in found), 'piece(s) to the line before (box never emptied)')
    hist = np.histogram(removed, bins=[0, 5, 10, 20, 40, 80, 160, 320, 640, 10**6])
    print('frames', len(ts), 'duration', round(float(ts[-1] - ts[0]), 1) if len(ts) else 0)
    print('ink removed per frame, histogram', list(zip(hist[1][:-1].tolist(), hist[0].tolist())))
    print('lines expected', len(path), 'found', len(found), f'(+{skipped} before the capture)' if skipped else '')
    np.savez_compressed(os.path.join(cap_dir, 'ink.npz'), ts=ts, counts=counts, removed=removed)
    cut_end = max(0, len(path) - skipped - len(found)) if '--skip' in sys.argv else 0   # lines after the capture's stop
    json.dump({'expected_path': path, 'skipped': skipped, 'stalled': stall is not None, 'cut_end': cut_end, 'found': found, 'params': {'text': TEXT, 'scale': SCALE, 'lag': LAG,
                                                                 'removed': REMOVED, 'merge': MERGE, 'min_line': MIN_LINE, 'speed': speed}},
              open(os.path.join(cap_dir, 'lines.json'), 'w', encoding='utf-8'), indent=1)


if __name__ == '__main__':
    main()
