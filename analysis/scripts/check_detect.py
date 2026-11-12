"""Sanity checks for detection results, run after every detection pass.

A broken render or a failed load does not crash detection: it quietly gives every
candidate the same score and the first one wins (2026-11: 'bikkuri' on 1,142 of
1,366 lines). These checks look at the shape of the results instead:

  cards   - per section: share of the most common motion (> MAX_SHARE, or MAX_IDLE for
            no new motion, is suspect), share of confident cards (< MIN_CONFIDENT fails),
            lines whose motions rendered alike (motion_suspect), card confidence
  bg      - per section: lines without evidence, background switches per line
  points  - readings per section, rejected readings
  commands - (detect_commands.py) setjunction: the banner on the choice lines that are routes (>= MIN_ROUTE_BANNER) and not on
            the dialogue choices that have a choice record (<= MAX_DIALOGUE_BANNER), template blips (1-29 frames) at most
            MAX_BLIPS of the sightings; wipes: at most MAX_WIPE_SHARE of the mid-scene boundaries carry one, the long
            black runs are bimodal (the 0.5-0.7 s bin is smaller than the 0.7-1.0 s bin), at least MIN_WIPES applied
  arrows  - (detect_arrows.py) frames with an up and a down arrow on one stat must be 0; histogram of the
            patterns of the sightings; at least MIN_ARROW_SIGHTS of the sightings must show an arrow

usage: check_detect.py [cards.json] [--bg bg.json] [--points points.json] [--arrows arrows.json] [--commands commands_detect.json]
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


MIN_ROUTE_BANNER = 0.9   # share of route-choice lines (with a read choice record) that show the banner: 2026-11-12 run 11 of 11
MAX_DIALOGUE_BANNER = 0.02   # share of dialogue choices (record, not route) that show it: 0 of 243
MAX_BLIPS = 0.10         # sightings whose best banner run is 1-29 frames (template blips on the choice UI): 19 of 647
MAX_WIPE_SHARE = 0.02    # mid-scene boundaries with a black run of 0.7 s or more: 0.6% at x1, 0.3% at x5
MAX_GAP_SHARE = 0.30     # share of black runs >= 0.2 s that fall in the 0.5-0.9 s gap between the two modes: 16% at x1, 20% at x5
MIN_WIPES = 3            # wipe-like mid-scene sightings at x1 (the detector must still find the ones seen: 5)


def check_commands(raw):
    ok = True
    J, W = raw['junction'], raw['wipes']
    route = [r for r in J['lines'].values() if r['has_choice_record'] and r['route']]
    dial = [r for r in J['lines'].values() if r['has_choice_record'] and not r['route']]
    share = lambda rs: sum(all(s['banner'] for s in r['sightings']) for r in rs) / max(1, len(rs))
    sights = [s for r in J['lines'].values() for s in r['sightings']]
    blips = sum(1 for s in sights if 0 < s['frames'] < 30) / max(1, len(sights))
    bad = share(route) < MIN_ROUTE_BANNER or share(dial) > MAX_DIALOGUE_BANNER or blips > MAX_BLIPS
    ok &= not bad
    print(f"{'FAIL' if bad else 'ok  '} setjunction: banner on {share(route):.0%} of {len(route)} route lines, {share(dial):.1%} of {len(dial)} dialogue choices, blips {blips:.1%} of {len(sights)} sightings")
    ctx = W['boundaries_by_context']
    for fam in ('k', 'sb'):
        c = ctx.get(fam + '|mid', {})
        sh = c.get('fade', 0) / max(1, c.get('all', 0))
        h = W['run_hist'][fam]                  # every black run of the recordings: short (card change) and long (wipes, clips, loads)
        e = h['edges']
        cnt = lambda lo, hi: sum(n for a, n in zip(e, h['counts']) if lo <= a < hi)
        gap = cnt(0.5, 0.9) / max(1, cnt(0.2, 100))
        bad = sh > MAX_WIPE_SHARE or gap > MAX_GAP_SHARE
        ok &= not bad
        print(f"{'FAIL' if bad else 'ok  '} wipes {fam}: {c.get('fade', 0)} of {c.get('all', 0)} mid boundaries have a black run >= 0.7 s ({sh:.1%}); runs of 0.5-0.9 s are {gap:.0%} of those >= 0.2 s (bimodal: card-change dims below, long fades above)")
    wl = [s for r in W['lines'].values() if r['cls'] == 'mid' for s in r['sightings'] if s.get('wipe_like') and s['fam'] == 'k']
    bad = len(wl) < MIN_WIPES
    ok &= not bad
    print(f"{'FAIL' if bad else 'ok  '} wipes: {len(wl)} wipe-like mid-scene sightings at x1 (>= {MIN_WIPES})")
    return ok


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
    commands = load(opt('--commands', os.path.join(ARCHIVE, 'detect', 'commands_detect.json')))
    if commands:
        print('== commands'); ok &= check_commands(commands)
    arrows = load(opt('--arrows', os.path.join(ARCHIVE, 'detect', 'arrows.json')))
    if arrows:
        print('== arrows'); ok &= check_arrows(arrows)
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
