"""Synthetic calibration sections for client-vs-viewer matching (S4/V*, 2026-11-15).

Each set is a scenario file in the server's wire format, lines chained 1 -> 2 -> ... -> FINISH, section 99NN. The client
plays it from rz_local_server (client_capture.py), the viewer plays the same file, and the two captures are compared
line by line, so every difference is the viewer's. Each line's text starts with a tag naming what it tests.

The sets cover what the story data uses (histogram over archive/scenario, 2026-11-15): 0-4 characters (2 in 62% of
lines), ~120 motions, talk_chara 0/1 lists, narration and speech text, bg/bgm/se changes, loop SE + stopse, stopbgm,
plain wipeout/wipein, item cut-ins, setjunction, movies. `extra` holds commands the client supports but no story line
uses (quake, profileset, other playfx, lensflare); they matter only if data gains them.

  cards    character entry/exit/replacement/reordering, 1-4 cards, talk_chara patterns, bg changes with cards
  motions  every subaru01 act motion; the 12 commonest motions on emilia01
  text     narration/speech at fixed lengths (auto-mode timing), 1-3 rows, speaker names, system text
  flow     se, loop se + stopse, bgm change, stopbgm, wipes, setjunction, item cut-ins, movie, black bg
  extra    quake modes, profileset, lensflare, a few adv_ef_* prefabs
  cont     motion continuity: an act's aftermath on lines without motion, lip on/off, long idle lines, acts cut short
  mlong    D6 (2026-11-17): the motions set with 48-character lines, so each act plays out within its line at x1 and in
           speed mode (x5: about 1.2 s a line, like straightbet's tapped-through lines), and a line without a motion
           after every third act (the act's loop carrying on); captured at x1 and x5 as known truth for motion detection
  mlong5   the same lines as section 9908, for the x5 capture (client_capture.py --speed), so each capture has its section
  faces    (2026-11-20) the face layer: an act with a face_ motion in one entry (comma list), what a line without a motion
           leaves on, an act alone after a face, a face named alone, on a card that comes on (the wink of 1005:4) and on
           a card change (Elsa's lip-lick); 48-character lines at x1, so each face plays out

usage: make_calibration.py [set ...]      -> archive/calibration/cal_<set>.json
"""
import json, os, re, sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
OUT = os.path.join(ROOT, 'archive', 'calibration')
AB = os.path.join(ROOT, 'archive', 'files', 'AssetBundle', 'ab_list.txt')
BG, BG2, BGM, BGM2 = 'adv_bg012a_street', 'adv_bg003a_castletown', 'bgm_adv_every01_cd2_04', 'bgm_adv_fuon01_cd2_03'
SETS = ['cards', 'motions', 'text', 'flow', 'extra', 'cont', 'mlong', 'mlong5', 'faces']
NAMES = {'subaru01': 'スバル', 'emilia01': 'エミリア', 'ram01': 'ラム', 'felt01': 'フェルト'}
FILL = 'あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをん'


def assets():
    return sorted({l.split('\t')[0].rsplit('.', 1)[0] for l in open(AB, encoding='utf-8').read().splitlines()[1:]})


def L(text, chars=(), motions=None, talk=None, speaker=None, **kw):
    """One line. chars: card names in slot order; motions: per card ('' = none, default act_normal is not used:
    data leaves motion empty for most cards); talk: per card 0/1; speaker: msg_character."""
    chars = list(chars)
    motions = motions if motions is not None else [''] * len(chars)
    talk = talk if talk is not None else [0] * len(chars)
    x = {'uniq_id': 0, 'scenario_id': 0, 'scenario_type': 1, 'battle_stage_id': 0, 'is_root': 0, 'position': '',
         'bg_picture': BG, 'bg_music': '', 'se': '', 'character': '\n'.join(chars), 'character_image': '',
         'motion': '\n'.join(motions), 'voice': '', 'video': '', 'talk_chara': '\n'.join(map(str, talk)) or '0',
         'msg_text': text, 'msg_character': speaker or '', 'command': ['', '', ''], 'branch_list': []}
    x.update(kw)
    return x


def ac(char, m):
    return f'AC_{char}_{m}' if m else ''


def sized(tag, n, rows=1):
    """Text of exactly n characters (tag included), split into `rows` rows."""
    s = (tag + ' ' + FILL * 4)[:n]
    k = -(-len(s) // rows)
    return '\n'.join(s[i:i + k] for i in range(0, len(s), k))


def chain(section, lines):
    for i, x in enumerate(lines, 1):
        x['scenario_id'] = i
        x['uniq_id'] = section * 10**8 + 1 * 10**4 + i
        last = i == len(lines)
        nxt = {'uniq_id': 0, 'transition_id': 1, 'next_scenario_id': 0 if last else i + 1, 'next_section_id': 0,
               'next_scene_id': 0, 'next_scenario_label': 'FINISH' if last else ''}
        x['branch_list'] = [{'uniq_id': 0, 'branch_id': 0, 'gain_points': [0, 0, 0, 0], 'quote_voice': '', 'type': 0,
                             'msg_quote': '', 'msg_quote_subject': '', 'transition_list': [nxt]}]
    lines[0]['bg_music'] = lines[0]['bg_music'] or BGM
    return lines


def make(name, names):
    S, E, R, M, F = 'subaru01', 'emilia01', 'ram01', 'reinhard01', 'felt01'
    if name == 'cards':
        return [
            L('C01 ナレーション、カードなし'),
            L('C02 スバル登場、話す', [S], ['AC_subaru01_act_egao'], [1], 'スバル'),
            L('C03 スバル続投、モーション変化', [S], ['AC_subaru01_act_bikkuri'], [1], 'スバル'),
            L('C04 スバル続投、モーションなし、ナレーション', [S]),
            L('C05 エミリア追加（右）', [S, E], ['', 'AC_emilia01_act_hohoemu'], [0, 1], 'エミリア'),
            L('C06 二人、スバルが話す', [S, E], ['AC_subaru01_act_unazuku', ''], [1, 0], 'スバル'),
            L('C07 二人、話者なし（0/0）', [S, E], speaker='スバル'),
            L('C08 二人の並び替え', [E, S], ['AC_emilia01_act_egao', ''], [1, 0], 'エミリア'),
            L('C09 一人入れ替え（エミリア→ラム）', [R, S], ['AC_ram01_act_nayamu', ''], [1, 0], 'ラム'),
            L('C10 三人', [R, S, M], ['', '', 'AC_reinhard01_act_egao'], [0, 0, 1], 'ラインハルト'),
            L('C11 四人', [R, S, M, F], ['', '', '', 'AC_felt01_act_ikaru'], [0, 0, 0, 1], 'フェルト'),
            L('C12 一人に戻る（ラインハルト）', [M], ['AC_reinhard01_act_unazuku'], [1], 'ラインハルト'),
            L('C13 カードなし'),
            L('C14 背景変更、カードなし', bg_picture=BG2),
            L('C15 背景そのまま、スバル登場', [S], ['AC_subaru01_act_oioi'], [1], 'スバル', bg_picture=BG2),
            L('C16 背景変更、スバル続投', [S], ['AC_subaru01_act_nayamu'], [1], 'スバル'),
            L('C17 背景変更と同時に二人', [E, R], ['AC_emilia01_act_bikkuri', 'AC_ram01_act_tameiki'], [1, 0],
              'エミリア', bg_picture=BG2),
            L('C18 黒背景、カードなし', bg_picture='adv_bg001_black'),
            L('C19 黒背景から二人', [S, E], ['AC_subaru01_act_egao', ''], [1, 0], 'スバル'),
            L('C20 終わり'),
        ]
    if name == 'motions':
        sub = sorted(a[len('ac_subaru01_'):] for a in names
                     if re.fullmatch(r'ac_subaru01_act_[a-z0-9_]+', a) and not a.endswith('_w'))
        common = ['act_egao', 'act_unazuku', 'act_hohoemu', 'act_bikkuri', 'act_nayamu', 'act_odoroku', 'act_ikaru',
                  'act_tameiki', 'act_oioi', 'act_punpun', 'act_shinken', 'act_kangaeru']
        lines = [L(f'M{k:02d} subaru01 {m}', [S], [ac(S, m)], [1], 'スバル') for k, m in enumerate(sub, 1)]
        lines += [L(f'N{k:02d} emilia01 {m}', [E], [ac(E, m)], [1], 'エミリア') for k, m in enumerate(common, 1)
                  if f'ac_emilia01_{m}' in names]
        return lines
    if name in ('mlong', 'mlong5'):
        sub = sorted(a[len('ac_subaru01_'):] for a in names
                     if re.fullmatch(r'ac_subaru01_act_[a-z0-9_]+', a) and not a.endswith('_w'))
        common = [m for m in ['act_egao', 'act_unazuku', 'act_hohoemu', 'act_bikkuri', 'act_nayamu', 'act_odoroku',
                              'act_ikaru', 'act_tameiki', 'act_oioi', 'act_punpun', 'act_shinken', 'act_kangaeru']
                  if f'ac_emilia01_{m}' in names]
        lines = []
        for tag, c, spk, acts in (('M', S, 'スバル', sub), ('N', E, 'エミリア', common)):
            for k, m in enumerate(acts, 1):
                lines.append(L(sized(f'{tag}{k:02d} {m}', 48, 3), [c], [ac(c, m)], [1], spk))
                if k % 3 == 0:
                    lines.append(L(sized(f'{tag}{k:02d}c carry', 48, 3), [c], [''], [1], spk))
        lines.append(L('X 終わり'))
        return lines
    if name == 'text':
        lines = []
        for n in [4, 8, 16, 24, 36, 48]:
            lines.append(L(sized(f'T{n:02d}n', n, 1 + (n > 18) + (n > 36))))
            lines.append(L(sized(f'T{n:02d}s', n, 1 + (n > 18) + (n > 36)), [S], talk=[1], speaker='スバル'))
        lines += [L('T三行のナレーション\n二行目\n三行目'),
                  L('T句読点、テスト。……そして！？', [S], talk=[1], speaker='スバル'),
                  L('T長い名前の話者', [S], talk=[1], speaker='ヴィルヘルム・ヴァン・アストレア'),
                  L('T話者名あり、カードなし', speaker='？？？'),
                  L('Tシステムテキスト', speaker='未設定'),
                  L('T「かぎかっこ」の台詞', [S], talk=[1], speaker='スバル')]
        return lines
    if name == 'flow':
        return [
            L('F01 BGM開始'),
            L('F02 SE単発（ドア）', se='door_open01'),
            L('F03 ループSE開始', se='crowd01_loop'),
            L('F04 ループSE継続'),
            L('F05 stopse', command=['stopse', '', '']),
            L('F06 BGM変更', bg_music=BGM2),
            L('F07 stopbgm', command=['stopbgm', '', '']),
            L('F08 無音'),
            L('F09 BGM再開', bg_music=BGM),
            L('F10 ワイプ（背景変更なし）', [S], ['AC_subaru01_act_egao'], [1], 'スバル', command=['wipeout', 'wipein', '']),
            L('F11 ワイプと背景変更', bg_picture=BG2, command=['wipeout', 'wipein', '']),
            L('F12 分岐発生', [S], talk=[1], speaker='スバル', bg_picture=BG2, command=['', '', 'setjunction']),
            L('F13 分岐発生の次', bg_picture=BG2),
            L('F14 カットイン item002', [S], ['AC_subaru01_act_bikkuri'], [1], 'スバル', bg_picture=BG2,
              se='cutin_item01', command=['', '', 'playfx,adv_cutin_item002']),
            L('F15 カットイン item006', bg_picture=BG2, se='cutin_item01', command=['', '', 'playfx,adv_cutin_item006']),
            L('F16 カットインの次', bg_picture=BG2),
            L('F17 ムービー', bg_picture=BG2, video='adv_movie_10202'),
            L('F18 ムービーの次', bg_picture=BG2),
            L('F19 黒背景', bg_picture='adv_bg001_black'),
            L('F20 終わり'),
        ]
    if name == 'extra':
        lines = []
        for mode, sc, d in [('cardquake', 'S', 'H'), ('cardquake', 'M', 'H'), ('cardquake', 'L', 'V'),
                            ('cardquakemiddle', 'M', 'V')]:
            lines.append(L(f'X quake {mode} {sc} {d}', [S], talk=[1], speaker='スバル',
                           command=['', f'quake,{mode},{sc},{d}', '']))
        lines += [L('X quake loop on', [S], command=['', 'quake,cardquakeloopon,M,H', '']),
                  L('X quake loop off', [S], command=['', 'quake,cardquakeloopoff', '']),
                  L('X lensflare', command=['', 'lensflare,lensflare01', '']),
                  L('X lensflare off', command=['', 'lensflare,off', ''])]
        profiles = sorted(a[len('pps_profile_'):] for a in names if a.startswith('pps_profile_'))
        lines += [L(f'X profileset {p}', [S], command=[f'profileset,{p}', '', '']) for p in profiles[:4]]
        lines.append(L('X profileset off', [S], command=['profileset,off', '', '']))
        fx = [a for a in names if a.startswith('adv_ef_')]
        lines += [L(f'X playfx {f}', command=['', f'playfx,{f}', '']) for f in fx[:6]]
        lines.append(L('X 終わり'))
        return lines
    if name == 'cont':
        # motion continuity (V3): what an act leaves behind on the next lines (no motion, lip on/off), idle and blink over
        # long lines, an act cut short by the next line, a new act interrupting, the lip moving between two cards
        return [
            L(sized('K01 act_egao lip', 30, 2), [S], [ac(S, 'act_egao')], [1], 'スバル'),
            L(sized('K02 none lip', 24, 2), [S], [''], [1], 'スバル'),
            L(sized('K03 none nolip', 48, 3), [S], [''], [0], 'スバル'),
            L(sized('K04 act_bikkuri nolip', 16), [S], [ac(S, 'act_bikkuri')], [0], 'スバル'),
            L(sized('K05 ikaru', 10), [S], [ac(S, 'act_ikaru')], [1], 'スバル'),
            L(sized('K06 act_unazuku lip', 20), [S], [ac(S, 'act_unazuku')], [1], 'スバル'),
            L(sized('K07 narration card', 24, 2), [S]),
            L(sized('K08 none lip long', 48, 3), [S], [''], [1], 'スバル'),
            L(sized('K09 two oioi', 24, 2), [S, E], [ac(S, 'act_oioi'), ''], [1, 0], 'スバル'),
            L(sized('K10 two lip E', 24, 2), [S, E], ['', ''], [0, 1], 'エミリア'),
            L('K11 終わり'),
        ]
    if name == 'faces':
        EL = 'elsa01'
        both = lambda c, a, f: f'{ac(c, a)},{ac(c, f)}'
        return [
            L(sized('F01 zuboshi+doya on', 48, 3), [S], [both(S, 'act_zuboshi', 'face_doya')], [1], 'スバル'),
            L(sized('F02 none', 48, 3), [S], [''], [1], 'スバル'),
            L(sized('F03 egao alone', 48, 3), [S], [ac(S, 'act_egao')], [1], 'スバル'),
            L(sized('F04 hohoemu+kanrui', 48, 3), [S], [both(S, 'act_hohoemu', 'face_kanrui')], [1], 'スバル'),
            L(sized('F05 face konwaku alone', 48, 3), [S], [ac(S, 'face_konwaku')], [1], 'スバル'),
            L(sized('F06 elsa nayamu+shitanamezuri', 48, 3), [EL], [both(EL, 'act_nayamu', 'face_shitanamezuri')], [1], 'エルザ'),
            L(sized('F07 elsa none', 48, 3), [EL], [''], [1], 'エルザ'),
            L('F08 終わり'),
        ]
    raise SystemExit(f'unknown set {name}')


def main():
    names = set(assets())
    os.makedirs(OUT, exist_ok=True)
    for s in sys.argv[1:] or SETS:
        section = 9901 + SETS.index(s)
        lines = chain(section, make(s, names))
        missing = sorted({v for x in lines for e in x['motion'].split('\n') for v in e.split(',') if v and v.lower() not in names})
        json.dump(lines, open(os.path.join(OUT, f'cal_{s}.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print(f'{s}: {len(lines)} lines, section {section}' + (f'; MISSING motions {missing}' if missing else ''))


if __name__ == '__main__':
    main()
