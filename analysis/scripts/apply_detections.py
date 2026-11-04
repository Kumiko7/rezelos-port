"""Apply what was detected from the recordings to the rebuilt sections.

  archive/detect/bg.json         (detect_bg.py)    -> bg_picture, _src.effect (black fog)
  archive/detect/cards.json      (viewer ?detect)  -> who is on screen, outfit, act motion
  archive/detect/placement.json  (viewer ?detect)  -> viewer/public/live2d/placement.json
  archive/detect/points.json     (detect_points.py) -> _src.points, the bar's values per line
  NAME_FIXES                                       -> speaker labels the OCR misread

Cards: _src.card is the model on screen (null = nobody) and _src.card_motion the
act motion started on that line, or _src.card_idle when it shows the idle loop;
the viewer follows these. In the game data an
outfit variant replaces its family's id in the cast (emilia01 -> emilia_hood01)
and a newly started motion goes into that character's motion slot. Only
confident results are applied (CARD_MARGIN / MOTION_MARGIN over the runner-up /
the data's own motion; a near-certain empty screen needs no margin).

Edits archive/rebuild/annotated in place (old values kept in _src.data_*), then
rewrites the clean copies in archive/scenario.
usage: apply_detections.py
"""
import collections, glob, json, os, re, shutil

ARCHIVE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'archive')
ANN = os.path.join(ARCHIVE, 'rebuild', 'annotated')
LIVE2D = os.path.join(ARCHIVE, '..', 'viewer', 'public', 'live2d')
CARD_MIN, CARD_MARGIN = 0.6, 0.03
EMPTY_MIN = 0.9
OUTFIT_TIE = 0.005
MOTION_MARGIN = 0.02
SPEAKER_TIE = 0.05                      # a runner-up this close that is the speaker wins
BLACK, FOG, FOG_MIN = 'adv_bg001_black', 'adv_ef_black_fog:a', 0.005
# speaker labels OCR misread (each next to the correct label, which is far more frequent)
NAME_FIXES = {'コリウス': 'ユリウス', '巨大な体躯の老': '巨大な体躯の老人', '巨大な体躯の老ノ': '巨大な体躯の老人',
              '巨大な体躯の老〉': '巨大な体躯の老人'}
NL = '\n'
# outfits share a family (emilia_hood01 -> emilia); generic NPCs are their own (citizen_girl01 -> citizen_girl)
family = lambda cid: re.sub(r'\d+$', '', cid) if re.match(r'(citizen|villager|yubisaki)_', cid) else re.match(r'[a-z]+', cid).group()


def load(name):
    p = os.path.join(ARCHIVE, 'detect', name)
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}


def speaker_families(cards):
    """Who each speaker label usually is on screen, from the clear-cut detections
    (ユリウス -> julius): breaks near-ties between look-alikes (Julius without his
    mantle wears a jacket much like Subaru's tracksuit)."""
    seen = {}
    for name, recs in cards.items():
        p = os.path.join(ANN, name)
        if not os.path.exists(p):
            continue
        by_id = {x['scenario_id']: x['msg_character'] for x in json.load(open(p, encoding='utf-8'))}
        for r in recs:
            runner = (r.get('runner_up') or [None, -1])[1]
            if r.get('card') and r['card_score'] >= 0.7 and r['card_score'] - runner >= SPEAKER_TIE and by_id.get(r['scenario_id']):
                seen.setdefault(by_id[r['scenario_id']], collections.Counter())[family(r['card'])] += 1
    return {who: c.most_common(1)[0][0] for who, c in seen.items() if c.most_common(1)[0][1] >= 0.5 * sum(c.values())}


def main():
    bg, cards, points = load('bg.json'), load('cards.json'), load('points.json')
    speaker_fam = speaker_families(cards)
    if load('placement.json'):
        shutil.copy2(os.path.join(ARCHIVE, 'detect', 'placement.json'), os.path.join(LIVE2D, 'placement.json'))
    for p in sorted(glob.glob(os.path.join(ANN, 'ch*_s*.json'))):
        name = os.path.basename(p)
        if name.endswith('.videos.json'):
            continue
        lines = json.load(open(p, encoding='utf-8'))
        # detections are matched by the recording time of the line, which survives a rebuild
        # that renumbers lines (scenario ids shift when the OCR finds or merges a line)
        # (a section spanning two recordings can repeat a time: then the id decides)
        by_t = {}
        for x in lines:
            if x.get('_src', {}).get('t') is not None:
                by_t.setdefault(round(x['_src']['t'], 2), []).append(x)

        def line_of(r):
            same = by_t.get(round(r['t'], 2), []) if r.get('t') is not None else []
            return same[0] if len(same) == 1 else next((x for x in same if x['scenario_id'] == r.get('scenario_id')), None)
        n_bg = n_card = 0
        flat = set()                    # lines whose frame is plain (no card can be seen against it)
        scene_bg = None                 # the last real background: what a black fog darkens
        for x in lines:
            if x['msg_character'] in NAME_FIXES:
                x.setdefault('_src', {}).setdefault('data_msg_character', x['msg_character'])
                x['msg_character'] = NAME_FIXES[x['msg_character']]
        # memory points on screen per line (detect_points.py): a new value counts once two
        # readings in a row agree (one misread digit must not flash a wrong value)
        reads = [r for r in points.get(name, []) if all(v is not None and v <= 999 for v in r['points'])]
        shown = None
        for prev, r in zip([None] + reads, reads):
            if shown is None or (prev and prev['points'] == r['points'] and r['points'] != shown):
                shown = r['points']
            x = line_of(r)
            if x:
                x.setdefault('_src', {})['points'] = shown
        for r in bg.get(name, []):
            x = line_of(r)
            if not x:
                continue
            src = x.setdefault('_src', {})
            src.setdefault('data_bg', x['bg_picture'])          # first value the rebuild had
            src['bg_score'] = r['score']
            best = r['best']
            src.pop('effect', None)
            if 'flat' in r:
                flat.add(id(x))
            # near-black with the scene still faintly there: the previous background under the fog
            if best == BLACK and r.get('fog', 0) >= FOG_MIN and scene_bg:
                best, src['effect'] = scene_bg, FOG
            elif best != BLACK:
                scene_bg = best
            if x['bg_picture'] != best:
                x['bg_picture'] = best
                n_bg += 1
        for r in cards.get(name, []):
            x = line_of(r)
            if not x or r.get('skipped'):
                continue
            src = x.setdefault('_src', {})
            for k in ('card', 'card_score', 'card_motion', 'card_idle'):   # nothing stale from an earlier run
                src.pop(k, None)
            cid = r['card']
            runner_id, runner = r.get('runner_up') or [None, -1]
            spk = speaker_fam.get(x['msg_character'])
            by_speaker = bool(cid and runner_id and spk and family(runner_id) == spk != family(cid) and r['card_score'] - runner < SPEAKER_TIE)
            if by_speaker:
                r = {**r, 'card': runner_id, 'card_score': runner, 'runner_up': [cid, r['card_score']], 'motion': None}
                cid, (runner_id, runner) = runner_id, r['runner_up']
            same_family = cid and runner_id and family(runner_id) == family(cid)
            # the margin is about *who*: a runner-up outfit of the same character doesn't count against it
            # (a near-perfect empty screen needs no margin: a runner-up that close renders next to nothing)
            empty = not cid and r['card_score'] >= EMPTY_MIN
            favoured = bool(cid and spk and family(cid) == spk)    # the speaker: a near-tie goes their way
            if r['card_score'] < CARD_MIN or (not empty and not same_family and not favoured and r['card_score'] - runner < CARD_MARGIN):
                # a plain frame where no card scores: nobody is on screen (the speaker is off in the dark)
                if id(x) in flat and r['card_score'] < CARD_MIN:
                    src['card'], src['card_score'] = None, r['card_score']
                continue
            cast = x['character'].split(NL) if x['character'] else []
            if same_family and r['card_score'] - runner < OUTFIT_TIE:
                # outfits that render alike (emilia01 / emilia02): keep the cast's id, else the base model
                in_cast = [c.strip() for c in cast if c.strip() and family(c.strip()) == family(cid)]
                cid = in_cast[0] if in_cast else family(cid) + '01'
            src['card'], src['card_score'] = cid, r['card_score']
            if not cid:
                continue
            slot = next((i for i, c in enumerate(cast) if family(c.strip()) == family(cid)), None)
            if slot is None:
                cast.append(cid)
                slot = len(cast) - 1
            if cast[slot] != cid:
                src.setdefault('data_character', x['character'])
                cast[slot] = cid
                n_card += 1
            x['character'] = NL.join(cast)
            beats_data = r.get('motion_score', -1) - r.get('data_motion_score', -1) >= MOTION_MARGIN
            if r.get('idle') and not r.get('carry') and beats_data:
                src['card_idle'] = True         # no act motion: the idle loop (not a game motion name)
            elif (r.get('motion') or '').startswith(f'ac_{cid}_') and not r.get('carry') and (beats_data or r['motion'] == r.get('data_motion')):
                # the motion that starts on this line (confirming the data's own, or replacing it)
                src['card_motion'] = r['motion']
                motions = (x['motion'].split(NL) if x['motion'] else []) + [''] * len(cast)
                motions = motions[:len(cast)]
                game_name = 'AC_' + r['motion'][3:]
                if motions[slot].strip().lower() != r['motion']:
                    src.setdefault('data_motion', x['motion'])
                    motions[slot] = game_name
                    n_card += 1
                x['motion'] = NL.join(motions)
        # a dialogue choice's reward: what the points bar gained across it (same recording)
        # The bar counts up during the following line, so the reward is the first change
        # within the next few lines (before another choice).
        by_id = {x['scenario_id']: x for x in lines}
        for x in lines:
            src = x.get('_src', {})
            c = src.get('choice')
            if not c or not src.get('points'):
                continue
            nid = x['branch_list'][0]['transition_list'][0]['next_scenario_id']
            for _ in range(3):
                nxt = by_id.get(nid)
                after = nxt and nxt.get('_src', {})
                if not after or after.get('video') != src.get('video'):
                    break
                if after.get('points') and after['points'] != src['points']:
                    gain = [b - a for a, b in zip(src['points'], after['points'])]
                    if all(0 <= g <= 50 for g in gain):
                        x['branch_list'][c['taken']]['gain_points'] = gain
                    break
                if after.get('choice'):
                    break
                nid = nxt['branch_list'][0]['transition_list'][0]['next_scenario_id']
        json.dump(lines, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
        for x in lines:
            x.pop('_src', None)
        json.dump(lines, open(os.path.join(ARCHIVE, 'scenario', name), 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
        print(f'{name:24s} bg changed {n_bg:4d}, card fields changed {n_card:4d}')


if __name__ == '__main__':
    main()
