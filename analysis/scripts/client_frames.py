"""Frames of a real-client capture on one clock (S4, 2026-11-15).

client_capture.py records back-to-back screenrecord chunks that overlap by a few seconds (a screenrecord file is capped
at 3 minutes; starting the next one before the last ends leaves no gap). Each chunk's frames carry their own timestamps
from 0 (variable frame rate). `align` places chunk k+1 on chunk k's clock by matching their frames in the overlap; the
host start times only seed the search (adb start-up latency varies by seconds). Chunk k is used up to where chunk k+1
begins to show new frames; overlapping frames come from chunk k.

Capture time 0 = the first frame of chunk 0.
"""
import json, os

import cv2
import numpy as np

THUMB = (54, 72)                  # thumbnail of the 1080x1440 picture used for alignment


def _thumbs(path, until=None, since=None):
    cap = cv2.VideoCapture(path)
    ts, th = [], []
    while True:
        ok = cap.grab()
        if not ok:
            break
        t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
        if since is not None and t < since:
            continue
        if until is not None and t > until:
            break
        ok, fr = cap.retrieve()
        ts.append(t)
        th.append(cv2.resize(cv2.cvtColor(fr[:1440], cv2.COLOR_BGR2GRAY), THUMB, interpolation=cv2.INTER_AREA)
                  .astype(np.float32))
    return np.array(ts), np.array(th)


def _at(ts, th, t):
    """The frame showing at time t (the latest at or before t)."""
    i = np.searchsorted(ts, t, side='right') - 1
    return th[max(i, 0)]


def align(cap_dir, meta):
    """Set part['t0'] (start on the capture clock) and part['use_from'] (local time from which the part is used) for
    every part. Returns the per-boundary match residuals, for checking."""
    parts = [p for p in meta['parts'] if os.path.exists(os.path.join(cap_dir, p['file']))]
    parts[0]['t0'], parts[0]['use_from'] = 0.0, 0.0
    report = []
    for a, b in zip(parts, parts[1:]):
        guess = b['host_start'] - a['host_start']                    # b's start on a's local clock, roughly
        ta, tha = _thumbs(os.path.join(cap_dir, a['file']), since=guess - 8)
        tb, thb = _thumbs(os.path.join(cap_dir, b['file']), until=(ta[-1] if len(ta) else 180) - guess + 8)
        best = None
        if len(ta) < 2 or len(tb) < 2:
            # a still screen in the overlap: screenrecord writes no frames, nothing to match. The host start times
            # (accurate to ~0.1 s where both could be compared, s1002_r1) place the part.
            b['t0'] = round(a['t0'] + guess, 4)
            b['use_from'] = round(max((ta[-1] if len(ta) else 0) - guess, 0), 4)
            report.append({'part': b['file'], 'offset_vs_host': 0, 'residual': None, 'overlap': 0, 'by': 'host'})
            continue
        for off in np.arange(guess - 6, guess + 6, 1 / 60):
            lo, hi = max(ta[0], off + tb[0]), min(ta[-1], off + tb[-1])
            if hi - lo < 2:
                continue
            grid = np.arange(lo, hi, 1 / 15)
            d = np.mean([np.abs(_at(ta, tha, t) - _at(tb, thb, t - off)).mean() for t in grid])
            if best is None or d < best[0]:
                best = (d, off, hi)
        d, off, hi = best
        b['t0'] = round(a['t0'] + off, 4)
        b['use_from'] = round(hi - off, 4)        # b takes over where a's frames end
        report.append({'part': b['file'], 'offset_vs_host': round(off - guess, 3), 'residual': round(float(d), 3),
                       'overlap': round(hi - max(ta[0], off), 2)})
    return report


def frames(cap_dir, meta, stop=1e9):
    """(capture time, frame) for the whole capture, in order."""
    parts = [p for p in meta['parts'] if os.path.exists(os.path.join(cap_dir, p['file']))]
    for k, p in enumerate(parts):
        end = parts[k + 1]['t0'] + parts[k + 1]['use_from'] if k + 1 < len(parts) else 1e9
        cap = cv2.VideoCapture(os.path.join(cap_dir, p['file']))
        while True:
            ok = cap.grab()
            if not ok:
                break
            local = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
            t = p['t0'] + local
            if local < p['use_from'] - 1e-6:
                continue
            if t >= end or t > stop:
                break
            ok, fr = cap.retrieve()
            yield t, fr
        if p['t0'] > stop:
            break


class FrameAt:
    """Random access: the frame showing at capture time t."""
    def __init__(self, cap_dir, meta):
        self.cap_dir = cap_dir
        self.parts = [p for p in meta['parts'] if os.path.exists(os.path.join(cap_dir, p['file']))]

    def __call__(self, t):
        for k, p in enumerate(self.parts):
            end = self.parts[k + 1]['t0'] + self.parts[k + 1]['use_from'] if k + 1 < len(self.parts) else 1e9
            if p['t0'] + p['use_from'] <= t < end:
                cap = cv2.VideoCapture(os.path.join(self.cap_dir, p['file']))
                cap.set(cv2.CAP_PROP_POS_MSEC, (t - p['t0']) * 1000)
                ok, fr = cap.read()
                return fr if ok else None
        return None


def load_meta(cap_dir):
    meta = json.load(open(os.path.join(cap_dir, 'meta.json'), encoding='utf-8'))
    if any('t0' not in p for p in meta['parts']):
        raise SystemExit(f'{cap_dir}: parts not aligned (run client_capture.py --align-only <name>)')
    return meta
