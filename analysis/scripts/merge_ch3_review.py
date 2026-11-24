"""Merge the chapter 3 Haiku review (2026-11-23/24) into analysis/overrides/lines.json.

Sources: each archive/review/<sid>/overrides_proposed.json (the reviewers' accepted and approximate fixes), the lead's
follow-ups (archive/review/ch3_followups.md, entered below by hand), and chapter rules found during the review:
  - a motion belongs to the card at its place (3011:274 had chin01's act on chin_prison01);
  - every ヘータロー line takes hetaro_prison01 (3056:82: Tibby wears the monocle, Hetaro does not; reviews had put
    tibby_prison01 on about 40 Hetaro lines), except 3054:138 where the recording draws Subaru;
  - speaker OCR slips: 牢名羊 -> 牢名主, ゼルカ/ゼルナ -> ゼルガ, ゴドロブ -> ゴドロフ;
  - choice replies and labels read with 」 for the recording's ！ (all five chapter 3 cases checked on the recordings);
  - a roar seen several times merged into one line (3043, 3047, 3049, 3059): the later roars are inserted, the blank
    branches dropped and the self-links relinked.
Re-running replaces what an earlier run wrote (tags ch3-review*, ch3-rule-*, ch3-followup) and leaves every other
entry alone. 3022 was merged before (tag review) and is not touched.
"""
import glob
import json
import os
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import review_lines as R

OV = os.path.join(ROOT, 'analysis', 'overrides', 'lines.json')
LIVE2D = os.path.join(ROOT, 'viewer', 'public', 'live2d')
MINE = ('ch3-review', 'ch3-review-approx', 'ch3-rule-hetaro', 'ch3-rule-name', 'ch3-followup', 'ch3-collar')
SKIP_SECTIONS = {'3022'}
DATE = '2026-11-24'
PRE_MERGE = os.path.join(ROOT, 'archive', 'backup', 'ch3_review_merge_20261124', 'annotated')

sections = {}


def sec(sid):
    if sid not in sections:     # base values from before the first merge, never from what the merge published
        name = os.path.basename(glob.glob(os.path.join(PRE_MERGE, f'ch*_s{sid}.json'))[0])
        lines = json.load(open(os.path.join(PRE_MERGE, name), encoding='utf-8'))
        sections[sid] = (name, lines, {x['scenario_id']: x for x in lines})
    return sections[sid]


def key(x):
    s = x['_src']
    c = (s.get('copies') or [{'video': s.get('video'), 't': s.get('t')}])[0]
    return {'scenario_id': x['scenario_id'], 'video': c['video'], 't': round(c['t'], 3)}


def has_motion(model, name):
    return os.path.exists(os.path.join(LIVE2D, model, 'motions', name + '.motion3.json'))


def fix_owners(chars, motion):
    """Each motion part to the card at its place: the same act/face name on that model, else dropped (idle)."""
    if motion is None:
        return None, []
    out, notes = [], []
    entries = motion.split('\n')
    for k, entry in enumerate(entries):
        parts = []
        for m in [m.strip() for m in entry.split(',') if m.strip()]:
            mm = re.match(r'AC_(.+?)_((?:act|face)_.+)$', m)
            card = chars[k] if k < len(chars) else None
            if mm and card and mm.group(1) != card:
                alt = f'AC_{card}_{mm.group(2)}'
                if has_motion(card, alt):
                    parts.append(alt)
                    notes.append(f'{m} -> {alt}')
                else:
                    notes.append(f'{m} dropped (no {mm.group(2)} on {card})')
                continue
            parts.append(m)
        out.append(','.join(parts))
    return '\n'.join(out), notes


HETARO_FROM = re.compile(r'^(tibby01|tibby_prison01|citizen_girl01|ram_childhood01)$')
HETARO_EXCEPT = {('3054', 138)}       # the recording draws Subaru (stripes) while Hetaro speaks
NO_CARD_BG = re.compile(r'adv_(still_|bg001_)')
NAMES = {'牢名羊': '牢名主', 'ゼルカ': 'ゼルガ', 'ゼルナ': 'ゼルガ', 'ゴドロブ': 'ゴドロフ'}


def hetaro_cards(sid, x, chars):
    """The Hetaro rule on a cast list: Tibby's or a stand-in's card on a Hetaro line becomes hetaro_prison01."""
    if x['msg_character'] != 'ヘータロー' or (sid, x['scenario_id']) in HETARO_EXCEPT or len(chars) != 1:
        return None
    if HETARO_FROM.match(chars[0]) and not NO_CARD_BG.match(x.get('bg_picture') or ''):
        return ['hetaro_prison01']
    return None


# The collar (2026-11-24, docs/notes/face-gaps-investigation.md, collar-map-3056-3059.md): the prisoners' leather collar
# comes off in the story (Zelga unlocks it at 3053:131, Otto at 3057:92) and every prison model has an option layer that
# hides it. Per section: the line ids from which (and up to which) the recordings show it off; None = open end.
COLLAR_OFF = {'3053': [(132, None)], '3054': [(None, None)], '3057': [(94, None)], '3059': [(87, None)]}  # 3056, 3058: on throughout


def collar_option(model):
    if model == 'subaru_prison01':
        return 'AC_subaru_prison01_face_option05_off'
    # only the prison models: option01 is the collar there (collar_options.png); other models' option01 is something else
    # (zelga01, rem_pokerface01 have one too)
    if not re.search(r'prison', model):
        return None
    return f'AC_{model}_option01_off' if has_motion(model, f'AC_{model}_option01_off') else None


def collar_pass(ov, stats):
    """Each line in a collar-off range: every card with a collar option gets it appended to its motion entry (on every
    line: a card shown again is a new model, so the option is not assumed to carry over). The line's cards and motions
    are the pre-merge snapshot's with this merge's entries replayed in order, never the published ones."""
    mine = [e for e in ov['lines'] if e.get('tag') in MINE]
    n = 0
    for sid, ranges in COLLAR_OFF.items():
        name, lines, by = sec(sid)
        for x in lines:
            i = x['scenario_id']
            if not any((a is None or i >= a) and (b is None or i <= b) for a, b in ranges):
                continue
            cur = {'character': x['character'], 'motion': x.get('motion') or ''}
            for e in mine:
                if e['section'] == name and e['scenario_id'] == i:
                    cur.update({k: v for k, v in e['set'].items() if k in cur})
            chars = [c.strip() for c in cur['character'].split('\n') if c.strip()]
            opts = [collar_option(c) for c in chars]
            if not any(opts):
                continue
            mots = cur['motion'].split('\n') if cur['motion'] else []
            mots += [''] * (len(chars) - len(mots))
            out = []
            for k, c in enumerate(chars):
                parts = [p.strip() for p in mots[k].split(',') if p.strip() and 'option' not in p]
                if opts[k]:
                    parts.append(opts[k])
                out.append(','.join(parts))
            ov['lines'].append({'section': name, **key(x), 'set': {'motion': '\n'.join(out)}, 'tag': 'ch3-collar',
                                'reason': f'{DATE} the collar is off here (the recordings; Zelga unlocks it at 3053:131, '
                                          'Otto at 3057:92): the option layer that hides it, on each prison card'})
            n += 1
    stats['collar'] = n


def main():
    ov = json.load(open(OV, encoding='utf-8'))
    for k in ('lines', 'links', 'insert', 'choices'):
        ov[k] = [e for e in ov[k] if e.get('tag') not in MINE]
    stats = {'proposed': 0, 'owner_fixed': 0, 'hetaro': 0, 'names': 0}
    covered = set()          # (sid, id, field) a proposal sets

    # ---- 1. the reviewers' fixes ----
    # the first review, then the second pass with the script's !! marks (2026-11-24, archive/review_test: 3011/3), whose
    # entries come later and so win on the lines both touched
    for p in (sorted(glob.glob(os.path.join(ROOT, 'archive', 'review', '3*', 'overrides_proposed.json'))) +
              sorted(glob.glob(os.path.join(ROOT, 'archive', 'review_test', '3*', 'overrides_proposed.json')))):
        sid = os.path.basename(os.path.dirname(p))
        if sid in SKIP_SECTIONS or not sid.isdigit():
            continue
        name, lines, by = sec(sid)
        for e in json.load(open(p, encoding='utf-8')):
            x = by.get(e['scenario_id'])
            if not x:
                print('missing line', sid, e['scenario_id'])
                continue
            st = dict(e['set'])
            chars = [c.strip() for c in st.get('character', x['character']).split('\n') if c.strip()]
            new = hetaro_cards(sid, x, chars)
            why = e['reason']
            if new:
                chars = new
                st['character'] = new[0]
                st.setdefault('talk_chara', '1')
                stats['hetaro'] += 1
                why += '; Hetaro rule: hetaro_prison01 (Tibby wears the monocle, 3056:82)'
            if 'motion' in st or new:
                mot = st.get('motion', x.get('motion') or '')
                fixed, notes = fix_owners(chars, mot)
                if notes or new:
                    st['motion'] = fixed
                if notes:
                    stats['owner_fixed'] += 1
                    why += '; motion moved to its card: ' + ', '.join(notes)
            if st.get('msg_character') in NAMES:
                st['msg_character'] = NAMES[st['msg_character']]
            tag = 'ch3-review-approx' if e.get('tag') == 'review-approx' else 'ch3-review'
            ov['lines'].append({'section': name, **key(x), 'set': st, 'tag': tag, 'reason': why})
            covered |= {(sid, x['scenario_id'], f) for f in st}
            stats['proposed'] += 1

    # the fog's state (export_items writes them as lines entries already)
    for p in sorted(glob.glob(os.path.join(ROOT, 'archive', 'review', '3*', 'fog_state_overrides.json'))):
        sid = os.path.basename(os.path.dirname(p))
        if sid in SKIP_SECTIONS:
            continue
        for e in json.load(open(p, encoding='utf-8')):
            ov['lines'].append({**e, 'tag': 'ch3-review'})
            stats['fogstate'] = stats.get('fogstate', 0) + 1

    # ---- 2. chapter rules on lines no reviewer touched ----
    # read from the snapshot taken before the first merge: the published files already carry these fixes, and a
    # rule computed from them finds nothing and reverts itself (2026-11-24, the second merge lost 25 rule lines)
    for f in sorted(glob.glob(os.path.join(PRE_MERGE, 'ch003_s3*.json'))):
        sid = re.search(r'_s(\d+)', f).group(1)
        name = os.path.basename(f)
        lines = json.load(open(f, encoding='utf-8'))
        for x in lines:
            chars = [c.strip() for c in x['character'].split('\n') if c.strip()]
            new = hetaro_cards(sid, x, chars)
            if new and (sid, x['scenario_id'], 'character') not in covered:
                mot, _ = fix_owners(new, x.get('motion') or '')
                ov['lines'].append({'section': name, **key(x), 'set': {'character': new[0], 'motion': mot, 'talk_chara': '1'},
                                    'tag': 'ch3-rule-hetaro', 'reason': f'{DATE} chapter 3 review: a ヘータロー line takes '
                                    f'hetaro_prison01 (the data drew {chars[0]}; Tibby wears the monocle, Hetaro does not: '
                                    '3056:82, 3057:102, the reviews of 3047/3053/3058/3059)'})
                stats['hetaro'] += 1
            if x['msg_character'] in NAMES and (sid, x['scenario_id'], 'msg_character') not in covered:
                ov['lines'].append({'section': name, **key(x), 'set': {'msg_character': NAMES[x['msg_character']]},
                                    'tag': 'ch3-rule-name', 'reason': f'{DATE} chapter 3 review: speaker OCR slip '
                                    f'{x["msg_character"]} for {NAMES[x["msg_character"]]} (the reviews read the name tab)'})
                stats['names'] += 1

    # ---- 3. the lead's follow-ups ----
    def line(sid, i, why, **st):
        name, lines, by = sec(sid)
        ov['lines'].append({'section': name, **key(by[i]), 'set': st, 'tag': 'ch3-followup',
                            'reason': f'{DATE} chapter 3 review, lead: {why}'})

    def cmd(sid, i, slot, value, why):
        name, lines, by = sec(sid)
        c = list(by[i]['command'])
        c[slot] = value if not c[slot] else c[slot] + '<br>' + value
        line(sid, i, why, command=c)

    line('3011', 90, 'a title card carries no voice (matched with nothing heard)', voice='')
    line('3011', 245, 'a 0.81 cue match of a Subaru grunt on an unvoiced prisoner', voice='')
    line('3059', 49, 'a 0.80 cue match of a Subaru grunt on an unvoiced prisoner (as 3011:245)', voice='')
    line('3049', 144, "voices follow the script's numbering (040708 #143, 040711 #146): Subaru's 040709 is this line's",
         voice='advs_subaru_101ric_040709')
    line('3049', 145, "the governor's 040710 belongs here (the data had it on #144)", voice='advs_governor_101ric_040710')
    name, lines, by = sec('3011')
    c = list(by[311]['command'])
    c[0], c[1] = 'wipeout,wipe_side_l', 'wipein,wipe_side_l'
    line('3011', 311, 'a mid-scene sweep wipe (sb_EcQVxTX1ato 397.7-402.8: black from the right, held, back)', command=c)
    name, lines, by = sec('3211')
    c = list(by[79]['command'])
    c[0], c[1] = 'wipeout,wipe_side_l', 'wipein,wipe_side_l'
    line('3211', 79, 'a mid-scene sweep wipe after #78 (sb_4gQNTkzA4oQ 227.2-228.6)', command=c)
    cmd('3033', 216, 2, 'playfx,adv_cutin_item023', 'the baton cut-in after the bubble (sb_GG1vfxC0szc 846.2), as #197 has its crossbow')
    cmd('3047', 115, 2, 'playfx,adv_cutin_item023', 'the baton cut-in after the bubble (sb_jRfiPRH_CQs 343.8)')
    cmd('3057', 63, 2, 'playfx,adv_cutin_item023', "the baton cut-in after the guard's bubble (the 3057/1 reviewer's sheet)")
    # library effects the flash review named (review_commands only turns that review's flash02 verdicts into commands)
    cmd('3033', 228, 2, 'playfx,adv_ef_electric_shock01_l', 'yellow sparks over the body 3.5 s into the text '
        '(the flash review verdict fx_electric_shock01_l, sb_GG1vfxC0szc 891.667)')
    cmd('3059', 150, 2, 'playfx,adv_ef_flash01', "a burst on Godorov 0.7 s into the text (the flash review verdict "
        "fx_flash01, sb_ECd8ieYJB4Q 472.0)")
    line('3041', 20, "the corridor of #19 and nobody drawn (the recording keeps it until the white wash into #21's flashback)",
         bg_picture='adv_bg156a_prison', character='', motion='', talk_chara='')
    line('3052', 225, 'the torch-lit cell (the data had 155a)', bg_picture='adv_bg154a_prison')
    line('3058', 31, 'the dark prison hall with the torch (the data had the battle still adv_still_006)', bg_picture='adv_bg154a_prison')
    line('3033', 3, 'the thought brackets and the indent as the bubble shows them (read by the lead; the text check '
         'fails on every version here, the portraits behind the bubble)',
         msg_text='（とうとう、七日目だ。\n　前回も前々回も、この日に殺された……）')
    line('3048', 107, 'a title box: no trailing 、', msg_text='――スバルの監房・夜', msg_character='')
    line('3051', 135, 'a title box: no trailing ――', msg_text='――スバルの監房・夜')
    line('3211', 182, 'the bubble starts with a doubled ん (the three review fixes dropped it)',
         msg_text='んん？　何？　二人とも知り合いなの？\nまぁいいや')
    line('3031', 78, "the data's own act holds the hand at the chin; the face layer gives the gentle smile (checked at full size)",
         motion='AC_rem01_act_nayamu,AC_rem01_face_egao03_w')
    line('3054', 138, 'the recording draws Subaru in the stripes while Hetaro speaks (sb_lIcIsuNGyxU 602)',
         character='subaru_prison01', motion='', talk_chara='0')

    # ---- 4. choices ----
    def choice(sid, i, why, label_fix=None, reply_fix=(), new=None, route=False):
        name, lines, by = sec(sid)
        x = by[i]
        if new is None:
            opts = []
            for k, b in enumerate(x['branch_list']):
                t = by[b['transition_list'][0]['next_scenario_id']]
                lab = b.get('msg_quote_subject') or ''
                rep = b.get('msg_quote') or ''
                if label_fix and k in label_fix:
                    lab = label_fix[k]
                if k in reply_fix and rep.endswith('」') and '「' not in rep:
                    rep = rep[:-1] + '！'
                opts.append({'label': lab, 'reply': rep, 'gain': b.get('gain_points'), 'to': key(t)})
            taken = (x['_src'].get('choice') or {}).get('taken', 0)
        else:
            opts, taken = new, 0
        ov['choices'].append({'section': name, **key(x), 'route': route, 'taken': taken, 'options': opts,
                              'tag': 'ch3-followup', 'reason': f'{DATE} chapter 3 review, lead: {why}'})

    by11 = sec('3011')[2]
    old = by11[278]['branch_list']
    choice('3011', 278, "the recording's choice screen and reply bubbles (sb_EcQVxTX1ato 230.85 and 247.6-249.7, the "
           "second-pass review with R choice): the data had 「お前らは、SWIPE」 (the slider's hint read into the label) and "
           "option 1's reply read as option 2's label", route=False,
           new=[{'label': 'お前らは！', 'reply': 'おおー。いつも一緒の団体行動、\n仲良しトンチンカンじゃねぇか',
                 'gain': old[0].get('gain_points'), 'to': key(by11[279])},
                {'label': '誰だっけ？', 'reply': 'えーっと、どちら様でしたっけ？',
                 'gain': old[1].get('gain_points'), 'to': key(by11[385])}])
    choice('3042', 110, 'option 2 reply ends in ！ (sb_ale16Bq97FE 338-339.5; read as 」)', reply_fix=(1,))
    choice('3048', 193, 'option 2 reply ends in ！ (sb_cO2YHSH6Sss 654-655; read as 」)', reply_fix=(1,))
    choice('3051', 89, 'option 1 reply ends in ！ (sb_m8Z4GhWTXSI 339.4-340.6; read as 」)', reply_fix=(0,))
    choice('3052', 98, 'option 2 reply ends in ！ (sb_z9g2xaQtDDs 341.6-342.9; read as 」)', reply_fix=(1,))
    choice('3211', 73, 'option 2 reply ends in ……！ (sb_4gQNTkzA4oQ 219.7; read as 」)', reply_fix=(1,))
    choice('3212', 103, "option 1's label ends in ！ (read as 」; the 3212 reviewer)", label_fix={0: '気合いだ！'})
    name, lines, by = sec('3021')
    choice('3021', 146, 'a choice the build missed: the recording plays it twice (sb_4M0_bUcwicY 599.5-612.6); いつ監獄に？ '
           'gives ノリ +200, 仕事は何を？ 魅力 +200; both lead to #147', route=False,
           new=[{'label': 'いつ監獄に？', 'reply': 'ここに入って、長いのか？', 'gain': [0, 0, 200, 0], 'to': key(by[147])},
                {'label': '仕事は何を？', 'reply': 'ここに入る前は、何やってたんだ？', 'gain': [0, 0, 0, 200], 'to': key(by[147])}])

    # ---- 5. inserts and links ----
    def insert(sid, after, branch, t, why, **fields):
        name, lines, by = sec(sid)
        v = key(by[after])['video']
        ov['insert'].append({'section': name, 'after': key(by[after]), 'branch': branch,
                             'line': {'video': v, 't': t, **fields}, 'tag': 'ch3-followup',
                             'reason': f'{DATE} chapter 3 review, lead: {why}'})
        return {'video': v, 't': t}

    def link(sid, frm, why, to=None, drop=None, branch=None):
        name, lines, by = sec(sid)
        src = frm if isinstance(frm, dict) else key(by[frm])
        e = {'section': name, **src}
        if to is not None:
            e['to'] = key(by[to])
            if branch is not None:
                e['branch'] = branch
        if drop is not None:
            e['drop'] = key(by[drop])
        ov['links'].append({**e, 'tag': 'ch3-followup', 'reason': f'{DATE} chapter 3 review, lead: {why}'})

    ROAR2 = 'オ' * 12 + '\nオッ！'
    for sid, before, prev_roar, nxt, t, text, who in (
            ('3047', 153, 152, 154, 578.82, ROAR2, '???'),
            ('3043', 182, 181, 183, 610.82, ROAR2, '???'),
            ('3049', 166, 165, 167, 570.5, 'オ' * 12 + 'ッ！', '???'),
            ('3059', 130, 126, 131, 380.6, 'オ' * 11 + 'ッ！', '水竜'),
            ('3059', 182, 126, 183, 633.1, 'グ' + 'オ' * 10 + '\nオッ！', '水竜'),
            ('3059', 196, 126, 197, 660.7, 'グ' + 'オ' * 9 + 'ッ！！', '水竜')):
        why = (f'the second roar (seen at {t}) was merged into #{prev_roar}: #{before} linked to itself and #{nxt} hung '
               f'off #{prev_roar} as a blank-label branch')
        ins = insert(sid, before, 0, t, why, msg_character=who, msg_text=text, character='', motion='')
        name, lines, by = sec(sid)
        ov['links'].append({'section': name, **ins, 'to': key(by[nxt]), 'branch': 0, 'tag': 'ch3-followup',
                            'reason': f'{DATE} chapter 3 review, lead: the inserted roar continues at #{nxt}'})
        link(sid, prev_roar, f'the blank-label branch to #{nxt} was the later roar\'s successor', drop=nxt)

    name, lines, by = sec('3043')
    ins = insert('3043', 100, 1, 375.0, 'option 2 (感心する) has its own Otto reply (sb_qmkygf8Bi3Y 375-376.5); the build '
                 'merged it into #101 and hung #189 off #101', msg_character='オットー',
                 msg_text='冗談でも言ってないと、\nやってられない状況なんですよ', character=by[101]['character'],
                 motion=by[101].get('motion') or '')
    ov['links'].append({'section': name, **ins, 'to': key(by[189]), 'branch': 0, 'tag': 'ch3-followup',
                        'reason': f'{DATE} chapter 3 review, lead: option 2\'s Otto line continues with Subaru\'s #189'})
    link('3043', 101, "#189 follows option 2's own Otto line, not #101", drop=189)

    # 2026-11-24, the mid-section self-links: six are route ends in END scenes (3041:97/140/170, 3051:164/262,
    # 3211:141: a hub talk's last line); 3022:39 is a gap: reply A of #38's choice, parallel to B's #40, which goes on
    link('3022', 39, "reply A (#39) is parallel to reply B (#40 本当か？ ちょっとこっちにこい), which continues at #41 "
         "へ……？; the recorder played A, reloaded and played B, so A's path stopped in FINISH", to=41)

    collar_pass(ov, stats)

    json.dump(ov, open(OV, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(stats, {k: len(ov[k]) for k in ('lines', 'links', 'insert', 'choices')})


if __name__ == '__main__':
    main()
