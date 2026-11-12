"""Sanity checks for detection results, run after every detection pass.

A broken render or a failed load does not crash detection: it quietly gives every
candidate the same score and the first one wins (2026-11: 'bikkuri' on 1,142 of
1,366 lines). These checks look at the shape of the results instead:

  cards   - per section: share of the most common motion (> MAX_SHARE, or MAX_IDLE for
            no new motion, is suspect), share of confident cards (< MIN_CONFIDENT fails),
            lines whose motions rendered alike (motion_suspect), card confidence
  bg      - per section: lines without evidence, background switches per line
  points  - readings per section, rejected readings
  arrows  - (detect_arrows.py) frames with an up and a down arrow on one stat must be 0; histogram of the
            patterns of the sightings; at least MIN_ARROW_SIGHTS of the sightings must show an arrow

usage: check_detect.py [cards.json] [--bg bg.json] [--points points.json] [--arrows arrows.json]
exit status 1 when any check fails.
"""
import collections, json, os, re, sys

ARCHIVE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive')
MAX_SHARE = 0.4          # one act motion on more lines than this: the renders probably broke
MAX_IDLE = 0.7           # (no new motion is often right: only flag it when nearly universal)
# motion_suspect (motions rendered alike) fails a section above 1% of its lines (at least 2):
# the 2026-11 breakage hit 1,142 lines; one glitched line in 249 is not the renders breaking
MIN_CARD = 0.6           # apply_detections.CARD_MIN
MIN_CONFIDENT = 0.3      # share of lines with a confident card: below it the renders don't match
                         # the recordings at all (2026-11-04: cards run before the backgrounds
                         # were applied, so characters were lit for the wrong scene: 0-20%)
MAX_SWITCH_RATE = 0.25   # background changes per line


def motion_name(r):
    return 'idle' if r.get('idle') else re.sub(r'^ac_.*?_(act|face)_', '', r['motion'])


def check_cards(cards):
    ok = True
    for f, rs in sorted(cards.items()):
        lines = [r for r in rs if not r.get('skipped')]
        moved = [r for r in lines if r.get('motion')]
        names = collections.Counter(motion_name(r) for r in moved)
        top, count = names.most_common(1)[0] if names else ('-', 0)
        share = count / len(moved) if moved else 0
        suspect = sum(1 for r in moved if r.get('motion_suspect'))
        weak = sum(1 for r in lines if (r.get('card_score') or 0) < MIN_CARD)
        bad = share > (MAX_IDLE if top == 'idle' else MAX_SHARE) or suspect > max(2, 0.01 * len(moved)) or (lines and 1 - weak / len(lines) < MIN_CONFIDENT)
        ok &= not bad
        print(f"{'FAIL' if bad else 'ok  '} {f:20s} {len(lines):4d} lines  top motion {top} {share:.0%}"
              f"  suspect {suspect}  weak cards {weak}")
    return ok


def check_bg(bg):
    ok = True
    for f, rs in sorted(bg.items()):
        seen = [r for r in rs if r.get('t') is not None]
        none = sum(1 for r in seen if r.get('score') is None)
        switches = sum(1 for a, b in zip(seen, seen[1:]) if a['best'] != b['best'])
        rate = switches / max(1, len(seen))
        bad = rate > MAX_SWITCH_RATE
        ok &= not bad
        print(f"{'FAIL' if bad else 'ok  '} {f:20s} {len(seen):4d} lines  no evidence {none}  switches {switches} ({rate:.0%})")
    return ok


def check_points(points):
    ok = True
    for f, rs in sorted(points.items()):
        rejected = sum(1 for r in rs if any(v is None or v > 999 for v in r['points']))
        bad = rs and rejected > len(rs) / 2
        ok &= not bad
        print(f"{'FAIL' if bad else 'ok  '} {f:20s} {len(rs):4d} readings  rejected {rejected}")
    return ok


MIN_ARROW_SIGHTS = 0.3   # share of sightings (a choice is open in them) with some arrow pattern: 2026-11-12 run 0.93


def check_arrows(arrows):
    """archive/detect/arrows.json: {frames, both_up_and_down_on_one_stat, readings: {video@t: {sighting: {pattern: frames}}}}"""
    hist, sights, with_arrow = collections.Counter(), 0, 0
    for per in arrows['readings'].values():
        for pats in per.values():
            sights += 1
            seen = [p for p, n in pats.items() if n >= 2 and p != '----']
            with_arrow += bool(seen)
            hist.update(seen)
    both = arrows['both_up_and_down_on_one_stat']
    share = with_arrow / max(1, sights)
    bad = both > 0 or share < MIN_ARROW_SIGHTS
    print(f"{'FAIL' if bad else 'ok  '} arrows: {arrows['frames']} frames, up+down on one stat {both}, {with_arrow}/{sights} sightings with an arrow ({share:.0%})")
    print('     patterns:', ', '.join(f'{p} {n}' for p, n in hist.most_common(12)), '...')
    return not bad


def main():
    args = sys.argv[1:]
    opt = lambda k, d: args[args.index(k) + 1] if k in args else d
    paths = [a for i, a in enumerate(args) if not a.startswith('--') and (i == 0 or not args[i - 1].startswith('--'))]
    load = lambda p: json.load(open(p, encoding='utf-8')) if os.path.exists(p) else None
    ok = True
    cards = load(paths[0] if paths else os.path.join(ARCHIVE, 'detect', 'cards.json'))
    if cards:
        print('== cards'); ok &= check_cards(cards)
    bg = load(opt('--bg', os.path.join(ARCHIVE, 'detect', 'bg.json')))
    if bg:
        print('== backgrounds'); ok &= check_bg(bg)
    points = load(opt('--points', os.path.join(ARCHIVE, 'detect', 'points.json')))
    if points:
        print('== points'); ok &= check_points(points)
    arrows = load(opt('--arrows', os.path.join(ARCHIVE, 'detect', 'arrows.json')))
    if arrows:
        print('== arrows'); ok &= check_arrows(arrows)
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
