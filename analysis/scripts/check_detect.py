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
  playfx  - (detect_cutin.py) item cut-ins: a clean gap in the picture-match scores, no ambiguous matches, a small share of the
            sightings, at least MIN_CUTIN_ITEMS different items, none on the black-fog sightings
  quake   - (detect_quake.py) the stored calibration: at least MIN_QUAKE_LIB of the library events on quake lines, at least
            MIN_QUAKE_ONESHOT of the 14 one-shot quake lines found, 0 events on the client captures without quakes; the
            review: every event inside a line window has a verdict, accepted events at most MAX_QUAKE_LINE_SHARE of the
            lines, every line with a command in commands.json (class quake) and no other
  arrows  - (detect_arrows.py) frames with an up and a down arrow on one stat must be 0; histogram of the
            patterns of the sightings; at least MIN_ARROW_SIGHTS of the sightings must show an arrow

usage: check_detect.py [cards.json] [--bg bg.json] [--points points.json] [--arrows arrows.json] [--commands commands_detect.json]
                       [--quake quake_review.json] [--open N] [--unapplied N]
       --open N: chapter N's quake events may lack a verdict (left for review); --unapplied N: chapter N's quake
       verdicts are not applied yet (the commands stage, before the reviews stage's review_commands.py)
exit status 1 when any check fails; 3 (FLAGGED) when only a few single items failed (FLAG lines: kept, listed for review).
"""
import collections, json, os, re, sys

ARCHIVE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive')

# A check that fails on a few single items (sections, events, lines) flags them instead of failing the run: the results
# are kept, the items are printed as FLAG lines, and the exit status is FLAGGED. chapter_pipeline.py lists them in the
# chapter's flags.txt for review and goes on. More items than this, or a run-wide check, still fails (2026-11-29: one
# section's points or two cut-in scores stopped the batch for hours).
MINOR_ITEMS = 2
FLAGGED = 3
FLAGS = []


_VIDEO_CHAPTER = None


def chapter_of(item):
    """The chapter an item belongs to: its section (ch008_s8057, 8057:12), or its recording through the scene cards
    (st_x|26.167#0). None when it cannot be told."""
    global _VIDEO_CHAPTER
    m = re.match(r'ch(\d{3})_s', item) or re.match(r'(\d{4,6})\b', item)
    if m:
        return int(m.group(1)) if len(m.group(1)) == 3 else int(m.group(1)) // 1000
    m = re.match(r'((?:st|sb|cl)_[^|\s]+)\|', item)
    if not m:
        return None
    if _VIDEO_CHAPTER is None:
        import glob
        _VIDEO_CHAPTER = {}
        for p in glob.glob(os.path.join(ARCHIVE, 'scene_cards_s[bt]_ch*.json')):
            n = re.search(r'_ch(\d+)\.json$', p)
            if n:
                for v in json.load(open(p, encoding='utf-8')):
                    _VIDEO_CHAPTER[v] = int(n.group(1))
    return _VIDEO_CHAPTER.get(m.group(1))


def minor(check, items):
    """items: the failing items of one check. True (go on) when there are none, or few enough to flag.
    Run for one chapter (REZ_CHAPTER, set by chapter_pipeline.py), another chapter's few items are that chapter's,
    flagged by its own check: printed as notes, not counted or flagged again (2026-11-30: chapter 8's 8057 was flagged
    in chapters 918-920 too, and 918's cards check failed on three sections of three chapters). Another chapter with
    more than MINOR_ITEMS still counts: something broke there."""
    own = os.environ.get('REZ_CHAPTER')
    if own and own.isdigit():
        by = collections.defaultdict(list)
        for it in items:
            by[chapter_of(it)].append(it)
        items = []
        for c, its in by.items():
            if c is None or c == int(own) or len(its) > MINOR_ITEMS:
                items += its
            else:
                for it in its:
                    print(f'note {check}: {it} (chapter {c}: flagged by its own check)')
    if not items:
        return True
    if len(items) > MINOR_ITEMS:
        return False
    for it in items:
        FLAGS.append(f'{check}: {it}')
        print(f'FLAG {check}: {it}')
    return True
MAX_SHARE = 0.4          # one act motion on more lines than this: the renders probably broke
MAX_IDLE = 0.7           # (no new motion is often right: only flag it when nearly universal)
MIN_SHARE_LINES = 12     # the shares need a sample: 920002 (6 lines, 3 smiles) is not broken renders (2026-11-30)
# motion_suspect (motions rendered alike) fails a section above 1% of its lines (at least 2):
# the 2026-11 breakage hit 1,142 lines; one glitched line in 249 is not the renders breaking
MIN_CARD = 0.6           # apply_detections.CARD_MIN
OPEN_SET_MIN = 0.8       # apply_detections.OPEN_SET_MIN: an open-set pick (outside the line's cast) under it is not applied
MIN_CONFIDENT = 0.3      # share of lines with a confident card: below it the renders don't match
                         # the recordings at all (2026-11-04: cards run before the backgrounds
                         # were applied, so characters were lit for the wrong scene: 0-20%)
SURE_SWITCH = 0.9
MAX_SWITCH_RATE = 0.25   # background changes per line


# sections whose motion share was checked against the scene by hand: real, not broken renders
CARDS_READ = {
    'ch008_s8057.json': 'ikaru 51%: a battle (the captain reported dead, shelling, a comrade killed, the men shouting at each other); read 2026-11-30',
    # event chapter 912 (2026-12-03): the speaking card's nod / sigh under AUTO typing; 913012, 915004/6, 916008/24 (same kind) were looked at as flags
    'ch912_s912006.json': 'unazuku 46%: the nod of a speaking card; read 2026-12-03',
    'ch912_s912011.json': 'unazuku 53%: the nod of a speaking card; read 2026-12-03',
    'ch912_s912021.json': 'tameiki 45%: a sigh card, not frame-checked; accepted 2026-12-03 (x6-event-manual.md)',
    'ch912_s912026.json': 'tameiki 54% of 32 lines: a sigh card, not frame-checked; accepted 2026-12-03 (x6-event-manual.md)',
    'ch911_s911007.json': 'unazuku 86% of 15 lines: a short event section with one or two speaking cards; accepted 2026-12-03 (x6-event-manual.md, 23)',
    'ch911_s911018.json': 'nayamu 60% of 18 lines: a short event section with one or two speaking cards; accepted 2026-12-03 (x6-event-manual.md, 23)',
    'ch911_s911085.json': 'unazuku 79% of 16 lines, 15 weak cards (a screen effect): a short event section with one or two speaking cards; accepted 2026-12-03 (x6-event-manual.md, 23)',
    'ch911_s911127.json': 'unazuku 45% of 37 lines: a short event section with one or two speaking cards; accepted 2026-12-03 (x6-event-manual.md, 23)',
    'ch911_s911128.json': 'nayamu 57% of 16 lines: a short event section with one or two speaking cards; accepted 2026-12-03 (x6-event-manual.md, 23)',
    'ch911_s911194.json': 'bikkuri 100% of 21 lines: a short event section with one or two speaking cards; accepted 2026-12-03 (x6-event-manual.md, 23)',
    'ch912_s912046.json': 'unazuku 41%: the nod of a speaking card; read 2026-12-03',
}


def motion_name(r):
    return 'idle' if r.get('idle') else re.sub(r'^ac_.*?_(act|face)_', '', r['motion'])


def check_cards(cards):
    """Per section: motion shares and suspects fail it. Confident cards (>= MIN_CARD) below MIN_CONFIDENT fail the run
    only over all its sections together: broken renders hit every section, while one section under a full-screen effect
    (4061: a white dream vignette, 91 of 94 weak) is real and harmless, since the apply ignores readings under
    CARD_MIN. Such a section is printed as `low`, to look at (2026-11-23)."""
    ok = True
    all_lines = all_weak = 0
    failing = []
    for f, rs in sorted(cards.items()):
        lines = [r for r in rs if not r.get('skipped')]
        moved = [r for r in lines if r.get('motion')]
        names = collections.Counter(motion_name(r) for r in moved)
        top, count = names.most_common(1)[0] if names else ('-', 0)
        share = count / len(moved) if moved else 0
        # only lines whose card the apply would take: a weak open-set guess is a card that is not there (2026-11-27,
        # 5041: typhon01 at 0.61 for an off-centre Subaru, on 5 lines; its motions score alike against a frame without it)
        kept = [r for r in moved if (r.get('card_score') or 0) >= (OPEN_SET_MIN if r.get('open_set') else MIN_CARD)]
        suspect = sum(1 for r in kept if r.get('motion_suspect'))
        dropped = sum(1 for r in moved if r.get('motion_suspect')) - suspect
        weak = sum(1 for r in lines if (r.get('card_score') or 0) < MIN_CARD)
        all_lines, all_weak = all_lines + len(lines), all_weak + weak
        bad = (len(moved) >= MIN_SHARE_LINES and share > (MAX_IDLE if top == 'idle' else MAX_SHARE)) or suspect > max(2, 0.01 * len(kept))
        low = bool(lines) and 1 - weak / len(lines) < MIN_CONFIDENT
        if bad and f not in CARDS_READ:
            failing.append(f'{f} (top motion {top} {share:.0%}, suspect {suspect})')
        print(f"{'FAIL' if bad else 'low ' if low else 'ok  '} {f:20s} {len(lines):4d} lines  top motion {top} {share:.0%}"
              f"  suspect {suspect}" + (f" (+{dropped} on unapplied cards)" if dropped else '') + f"  weak cards {weak}" + ('  (few confident cards: a screen effect, or broken renders?)' if low else ''))
    # (2026-11-29) broken renders show over several sections; a run of one or two sections (a rebuilt section's new
    # lines, 4061's dream vignette again: 7 of 150) is that section's own `low` above
    if all_lines and 1 - all_weak / all_lines < MIN_CONFIDENT and len(cards) >= 3:
        print(f'FAIL cards overall: {all_lines - all_weak} of {all_lines} lines with a confident card (renders broken?)')
        ok = False
    return minor('cards section', failing) and ok


def check_bg(bg):
    failing = []
    for f, rs in sorted(bg.items()):
        seen = [r for r in rs if r.get('t') is not None]
        none = sum(1 for r in seen if r.get('score') is None)
        # a switch to an event picture (adv_pic_*) is not counted: the client shows CG sequences one picture per line
        # (2026-11-20: section 2063, 28 real switches in 110 lines, 15% without its pictures; chapter 1-2 sections 10-17%)
        # a switch the matcher is sure of (score >= SURE_SWITCH on the new picture) is a scene change, not noise: the event
        # chapters' short sections change place every few lines (2026-12-03: 911's six 'failing' sections, scores 0.93-1.0)
        switches = sum(1 for a, b in zip(seen, seen[1:]) if a['best'] != b['best'] and not b['best'].startswith('adv_pic_')
                       and (b.get('score') or 0) < SURE_SWITCH)
        rate = switches / max(1, len(seen))
        bad = rate > MAX_SWITCH_RATE
        if bad:
            failing.append(f'{f} ({switches} background switches in {len(seen)} lines)')
        print(f"{'FAIL' if bad else 'ok  '} {f:20s} {len(seen):4d} lines  no evidence {none}  switches {switches} ({rate:.0%})")
    return minor('backgrounds section', failing)


def check_points(points):
    failing = []
    for f, rs in sorted(points.items()):
        rejected = sum(1 for r in rs if any(v is None or v > 9999 for v in r['points']))  # the bar's boxes hold four digits: 魅力 reaches 1020 in chapter 8 (2026-11-29; the limit was 999)
        bad = rs and rejected > len(rs) / 2
        if bad:
            failing.append(f'{f} ({rejected} of {len(rs)} readings rejected)')
        print(f"{'FAIL' if bad else 'ok  '} {f:20s} {len(rs):4d} readings  rejected {rejected}")
    return minor('points section', failing)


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
    # only sightings that can show the banner: the phone captures' client never draws it (detect_commands.is_phone)
    seen = lambda r: [s for s in r['sightings'] if not s.get('phone', s['video'].startswith('st_'))]
    phone_only = sum(1 for r in J['lines'].values() if r['has_choice_record'] and not seen(r))
    route = [r for r in J['lines'].values() if r['has_choice_record'] and r['route'] and seen(r)]
    dial = [r for r in J['lines'].values() if r['has_choice_record'] and not r['route'] and seen(r)]
    share = lambda rs: sum(all(s['banner'] for s in seen(r)) for r in rs) / max(1, len(rs))
    sights = [s for r in J['lines'].values() for s in r['sightings']]
    blips = sum(1 for s in sights if 0 < s['frames'] < 30) / max(1, len(sights))
    bad = share(route) < MIN_ROUTE_BANNER or share(dial) > MAX_DIALOGUE_BANNER or blips > MAX_BLIPS
    if bad and blips <= MAX_BLIPS:       # a few lines off: those lines, flagged
        off = [f"{r['section']}:{r['scenario_id']} (route choice without the banner)" for r in route if not all(s['banner'] for s in seen(r))] +               [f"{r['section']}:{r['scenario_id']} (dialogue choice with the banner)" for r in dial if all(s['banner'] for s in seen(r))]
        bad = not minor('setjunction line', off if share(route) < MIN_ROUTE_BANNER or share(dial) > MAX_DIALOGUE_BANNER else [])
    ok &= not bad
    print(f"{'FAIL' if bad else 'ok  '} setjunction: banner on {share(route):.0%} of {len(route)} route lines, {share(dial):.1%} of {len(dial)} dialogue choices, blips {blips:.1%} of {len(sights)} sightings"
          f"; {phone_only} choice lines seen on phone captures only (no banner there)")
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


MIN_CUTIN_SCORE = 0.85   # fx_cutin.json: a picture match this good (best on 20 of 20 sampled; negatives top out at 0.81)
MAX_CUTIN_SHARE = 0.02   # share of the measured sightings with a cut-in: 44 of 8,228 (0.5%) in the 2026-11-12 run
MAX_CUTIN_GAP = 0        # scores in [0.83, 0.88): the histogram has a clean gap between the pictures (>= 0.90) and the rest (<= 0.82)
MIN_CUTIN_ITEMS = 5      # distinct item pictures found: 7


# cut-in events read on the frames (2026-11-23): left out of the gap and ambiguity counts, each with what the frames show
CUTIN_READ = {
    'sb_36LevUGpk94|538.667#0': 'no cut-in in 537.6-541.2 s: Mimi under the white dream vignette, whose dark oval of night '
                                'scene matched the ghost ship (082) at 0.833, under MIN_CUTIN_SCORE (chapter 4, 第23話)',
    'st_8870kE6LxHE|758.167#0': 'the red book 034 under the sepia tint of the hallway: its cover shows 034s plate; the colour match picks the blue book 084 (0.962 / 0.913), the shape match 034 (gray 0.985 / 0.972); both choice paths of the line',
    'st_xNO5KvG9Oo8|777.833#0': 'the red book 034 under the sepia tint of the hallway: its cover shows 034s plate; the colour match picks the blue book 084 (0.962 / 0.913), the shape match 034 (gray 0.985 / 0.972); both choice paths of the line',
    'st_GZoX5YSvgJo|593.833#1': 'item 039 (the cat doll) on the strip, under the sepia tint of the library, which holds the colour match at 0.84 (grayscale lifts the false 082 / 054 matches as far, so it is no fix; chapter 6, 6061, both choice paths)',
    'st_wlCTyARtGSg|583.500#1': 'item 039 (the cat doll) on the strip, under the sepia tint of the library, which holds the colour match at 0.84 (grayscale lifts the false 082 / 054 matches as far, so it is no fix; chapter 6, 6061, both choice paths)',
    'st_EU9oB-HRu90|26.167#0': 'the letter 073, as matched: 33.6-34.4 s shows its tilt to the left and curled corner; the runner-up 090 (0.898) is a narrower letter leaning the other way (chapter 8, flagged 2026-11-29, read 2026-11-30)',
}


def same_pictures():
    """Pairs of item pictures the game ships twice with a border detail changed (010 / 042, the letter; 068 / 069): no
    match can tell them apart, so a runner-up from the pair is not an ambiguity. Measured on 64 px thumbnails."""
    import glob, itertools
    import numpy as np
    from PIL import Image
    ims = {re.search(r'item(\d+)', p)[1]: np.asarray(Image.open(p).convert('RGB').resize((64, 64))).astype(int)
           for p in sorted(glob.glob(os.path.join(ARCHIVE, '..', 'viewer', 'public', 'cutin', 'adv_cutin_item*.png')))}
    return {frozenset((a, b)) for a, b in itertools.combinations(ims, 2) if np.abs(ims[a] - ims[b]).mean() < 3}


def check_playfx(cut, events):
    """playfx cut-ins (detect_cutin.py): picture matches are a bimodal score, a small share of the sightings, several different
    items, never ambiguous (runner-up below the threshold) and never on the sightings of a black-fog line (a control)."""
    ok = True
    vs = [v for k, v in cut.items() if k not in CUTIN_READ]
    pos = [v for v in vs if v['score'] >= MIN_CUTIN_SCORE]
    same = same_pictures()
    # a positive in the band that another recording of the same line confirms (the same item, or its twin picture, at or
    # above the threshold) is a cut-in, not a doubtful score: on the phone captures a plain picture scores 0.85-0.88
    # (2026-11-28, chapter 7: the sealed letter at 0.875 on both choice paths). Scores under the threshold stay counted
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import detect_cutin
    lk = {k: v[0] for k, v in detect_cutin.line_keys().items()}
    by_line = collections.defaultdict(list)
    for v in pos:
        by_line[lk.get(v['key'])].append(v)
    twin = lambda a, b: a == b or frozenset((a, b)) in same
    confirmed = lambda v: v['score'] >= MIN_CUTIN_SCORE and lk.get(v['key']) is not None and any(
        w['key'] != v['key'] and twin(w['best'], v['best']) for w in by_line[lk[v['key']]])
    # flat: the score hardly drops at a scale well under the drawn size (detect_cutin.far_scores), so no picture is there
    flat = lambda v: v.get('far') is not None and v['far'] >= v['score'] - 0.05
    band_all = [v for v in vs if 0.83 <= v['score'] < 0.88]
    band = [v for v in band_all if not flat(v)]
    n_flat = len(band_all) - len(band)
    doubt = [v for v in band if not confirmed(v)]
    gap = len(doubt)
    n_conf = len(band) - gap
    amb_v = [v for v in pos if v['score2'] >= MIN_CUTIN_SCORE and frozenset((v['best'], v['second'])) not in same]
    amb = len(amb_v)
    measured = sum(1 for r in events['sightings'].values() if 'events' in r)
    items = {v['best'] for v in pos}
    fog = {k for k, m in events['sight_meta'].items() if any(a.startswith('fx:adv_ef_black_fog') for a in (m.get('anchors') or []))}
    on_fog = sum(1 for v in pos if v['key'] in fog)
    share = len({v['key'] for v in pos}) / max(1, measured)
    item = lambda v: f"{v['key']}#{v['event']} (item {v['best']} {v['score']:.3f}, runner-up {v['second']} {v['score2']:.3f})"
    flagged = {'gap': gap > MAX_CUTIN_GAP and minor('cut-in score in the doubtful band', [item(v) for v in doubt]),
               'ambiguous': amb > 0 and minor('cut-in with a close runner-up', [item(v) for v in amb_v])}
    for name, bad, msg in (
            ('gap', gap > MAX_CUTIN_GAP and not flagged['gap'], f'{gap} candidate events score in [0.83, 0.88)' + (f' (+{n_conf} confirmed by another recording of their line)' if n_conf else '') + (f' (+{n_flat} flat across scales: no picture)' if n_flat else '')),
            ('ambiguous', amb > 0 and not flagged['ambiguous'], f'{amb} positives with a runner-up >= {MIN_CUTIN_SCORE}'),
            ('share', share > MAX_CUTIN_SHARE, f'{share:.2%} of {measured} measured sightings show a cut-in (max {MAX_CUTIN_SHARE:.0%})'),
            ('items', len(items) < MIN_CUTIN_ITEMS, f'{len(items)} distinct item pictures among {len(pos)} positives (>= {MIN_CUTIN_ITEMS})'),
            ('fog', on_fog > 0, f'{on_fog} cut-ins on black-fog sightings (control: 0)')):
        ok &= not bad
        print(f"{'FAIL' if bad else 'ok  '} playfx cut-in {name}: {msg}")
    return ok


MIN_QUAKE_LIB = 0.9          # share of the library events that sit on quake lines (2026-11-16: 39/40, the other a cut-in)
MIN_QUAKE_ONESHOT = 12       # of the 14 one-shot quake lines (2026-11-16: 13, S,V missed)
MAX_QUAKE_LINE_SHARE = 0.08  # lines with an accepted quake among all rebuilt lines (2026-11-16: 262 of 6452)


def check_quake(ov, commands, open_ch=(), unapplied=()):
    """open_ch: chapters whose events may still lack a verdict (the chapter pipeline's reviews stage decides the band,
    the Haiku stage the rest; 2026-11-22). unapplied: chapters left out of the review / commands.json comparison
    (the commands stage runs before review_commands.py applies the chapter's verdicts)."""
    chap = lambda sec: int(str(sec)[2:5]) if str(sec).startswith('ch') else int(str(sec)) // 1000
    cal = ov['meta']['calibration']
    lib = cal['on_quake_lines'] / max(cal['library_events'], 1)
    neg = sum(cal['client_without_quakes'].values())
    events = [e for v in ov['lines'].values() for e in v['events']]
    left = sum(1 for v in ov['lines'].values() if chap(v['section']) in open_ch for e in v['events'] if not e['review'])
    none = sum(1 for v in ov['lines'].values() if chap(v['section']) not in open_ch for e in v['events'] if not e['review'])
    if left:
        print(f'note quake verdicts: {left} events of chapter(s) {sorted(open_ch)} left for review')
    acc = {k for k, v in ov['lines'].items() if v['command'] and chap(v['section']) not in unapplied}
    n_lines = sum(1 for f in os.listdir(os.path.join(ARCHIVE, 'rebuild', 'annotated')) if f.endswith('.json') and 'videos' not in f
                  for x in json.load(open(os.path.join(ARCHIVE, 'rebuild', 'annotated', f), encoding='utf-8')))
    have = {k for k, v in (commands or {}).get('lines', {}).items() if any(c['class'] == 'quake' for c in v['commands'])
            and chap(v['section']) not in unapplied}
    ok = True
    for name, bad, msg in (
            ('library', lib < MIN_QUAKE_LIB, f"{cal['on_quake_lines']}/{cal['library_events']} library events on quake lines (>= {MIN_QUAKE_LIB:.0%}); false: {cal['false']}"),
            ('one-shot', cal['one_shot_found'] < MIN_QUAKE_ONESHOT, f"{cal['one_shot_found']}/{cal['one_shot_quake_lines']} one-shot library quakes found (>= {MIN_QUAKE_ONESHOT}); missed {cal['missed']}"),
            ('negatives', neg > 0, f"{neg} events on client captures without quakes {cal['client_without_quakes']}"),
            ('verdicts', none > 0, f'{none} of {len(events)} events in line windows without a verdict; {ov["meta"]["verdicts"]}'),
            ('share', len(acc) > MAX_QUAKE_LINE_SHARE * n_lines, f'{len(acc)} of {n_lines} lines with a quake (max {MAX_QUAKE_LINE_SHARE:.0%})'),
            ('applied', acc != have, f'{len(acc & have)} lines in both the review and commands.json; only review {len(acc - have)}, only commands {len(have - acc)}')):
        ok &= not bad
        print(f"{'FAIL' if bad else 'ok  '} quake {name}: {msg}")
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
    cut = load(opt('--playfx', os.path.join(ARCHIVE, 'detect', 'fx_cutin.json')))
    fxev = load(os.path.join(ARCHIVE, 'detect', 'fx_events.json'))
    if cut and fxev:
        print('== playfx'); ok &= check_playfx(cut, fxev)
    quake = load(opt('--quake', os.path.join(ARCHIVE, 'detect', 'quake_review.json')))
    if quake:
        chs = lambda k: {int(a) for i, a in enumerate(args) if i and args[i - 1] == k}
        print('== quake'); ok &= check_quake(quake, load(os.path.join(ARCHIVE, 'detect', 'commands.json')),
                                             chs('--open'), chs('--unapplied'))
    arrows = load(opt('--arrows', os.path.join(ARCHIVE, 'detect', 'arrows.json')))
    if arrows:
        print('== arrows'); ok &= check_arrows(arrows)
    if ok and FLAGS:
        print(f'{len(FLAGS)} item(s) flagged for review, results kept (exit {FLAGGED})')
    sys.exit(1 if not ok else FLAGGED if FLAGS else 0)


if __name__ == '__main__':
    main()
