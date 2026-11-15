"""Effect library for the real client: every effect the client can play, one small section per case (S4/D4, 2026-11-15).

The story data is missing most of its effects (the server dropped commands; D4 recovered only item cut-ins), so the
calibration covers everything the client can do, not what the data uses. The client plays each case (client_capture.py
with a queue); the captures are labelled examples: the viewer is matched against them effect by effect, and recording
events (archive/detect/fx_events.json) are matched against them to recover the commands the data lacks.

A batch is one section with its cases back to back. (One section per case, chained through the server's queue, does
not work: the tutorial-mode client blocks on the first line of the second section, auto on or not, taps ignored;
lib_test, 2026-11-15.) Each case:
  base    the scene with no effect (subaru01 on adv_bg012a_street), held 1.5 s: the baseline frames
  effect  the command(s) under test, each line held by `wait` so the effect can play out
  cardout the card leaves, which destroys effect objects tagged by playfxstate (the black fog went with it)
  after   the card back, held 3 s: anything still on screen here is a leftover (fx_library.py report counts them)
Line texts carry the case tag and the command, so a frame can be read by eye.

Cases (names from the asset list and fx_inventory.py; command grammar from docs/client-spec.md):
  fx_<prefab>      playfx in slot 1 for the 66 prefabs that are not animator-driven (held 5 s)
  st_<prefab>      the 14 animator-driven prefabs (fog, snow, fire, shuchusen, black_fade, tutorial arrows, lensflare01):
                   playfx, then playfxstate with states 0 / 1 / 2, then cardout (lensflare01: lensflare on / off)
  quake            every quake mode x scale x direction, the defaults, loop on/off
  wipe             wipeout/wipein: default, every fade_color texture, duration argument 250/1000/3000, prefabs
  cutin            three item cut-ins (timing)
  misc             cardout alone, setjunction, stopbgm
  wipe_bg          wipes with a background change, and the change without a wipe
  profile          profileset for each of the 8 pps profiles, then off, then default (last: a profile can stay on)

usage: make_fx_library.py [--lines N]   -> archive/calibration/library/batch_NN.json (a section) and
                                           batch_NN.cases.json ({scenario_id: case})
"""
import argparse, json, os, re, sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
OUT = os.path.join(ROOT, 'archive', 'calibration', 'library')
AB = os.path.join(ROOT, 'archive', 'files', 'AssetBundle', 'ab_list.txt')
BG, BGM, CHAR = 'adv_bg012a_street', 'bgm_adv_every01_cd2_04', 'subaru01'
BG2 = 'adv_bg010a_backstreet'
FIRST_SECTION = 9100
# cases re-captured after lib_b07 (profile left on) start their own batch, so batches 00-06 keep what was captured
BREAK_BEFORE = {'cutin'}
# animator-driven prefabs (fx_inventory.py: an Animator controller, no ParticleAutoDestroy) and a second state name each
STATEFUL = {'adv_ef_black_fade': 'ADV_ef_black_fade1', 'adv_ef_black_fog': 'ADV_ef_black_fog_b',
            'adv_ef_on_fire_parmanent01': 'ADV_ef_black_fog_b', 'adv_ef_shuchusen': 'ADV_ef_black_fog_b',
            'adv_ef_snow01': 'ADV_ef_black_fog_b', 'adv_ef_snow02': 'ADV_ef_black_fog_b',
            'adv_ef_white_fog01': 'ADV_ef_black_fog_b', 'adv_ef_white_fog02': 'ADV_ef_black_fog_b',
            'adv_ef_white_fog03': 'ADV_ef_black_fog_b', 'adv_ef_tut_charm': 'ADV_ef_tut_arrow_updown',
            'adv_ef_tut_intelli': 'ADV_ef_tut_arrow_updown', 'adv_ef_tut_l': 'ADV_ef_tut_arrow_L',
            'adv_ef_tut_r': 'ADV_ef_tut_arrow_R', 'lensflare01': 'flare_out'}


def prefabs():
    names = [l.split('\t')[0] for l in open(AB, encoding='utf-8').read().splitlines()[1:]]
    return sorted(n[:-7] for n in names if n.endswith('.prefab') and (n.startswith('adv_ef_') or n == 'lensflare01.prefab'))


def L(text, slots=('', '', ''), **kw):
    x = {'uniq_id': 0, 'scenario_id': 0, 'scenario_type': 1, 'battle_stage_id': 0, 'is_root': 0, 'position': '',
         'bg_picture': BG, 'bg_music': '', 'se': '', 'character': CHAR, 'character_image': '', 'motion': '',
         'voice': '', 'video': '', 'talk_chara': '0', 'msg_text': text, 'msg_character': '', 'command': list(slots),
         'branch_list': []}
    x.update(kw)
    return x


def held(text, cmd0='', cmd1='', ms=3000, **kw):
    """A line whose command runs in slot 0 or 1 and that holds `ms` after its text (slot 2 wait)."""
    return L(text, (cmd0, cmd1, f'wait,{ms}' if ms else ''), **kw)


def case(tag, body):
    if not any('cardout' in x['command'][2] for x in body):
        body = body + [held(f'{tag} cardout', ms=0, command=['', '', 'cardout'])]
    return [held(f'{tag} base', ms=1500)] + body + [held(f'{tag} after', ms=3000)]


def chain(section, lines):
    for i, x in enumerate(lines, 1):
        x['scenario_id'] = i
        x['uniq_id'] = section * 10**8 + 1 * 10**4 + i
        last = i == len(lines)
        x['branch_list'] = [{'uniq_id': 0, 'branch_id': 0, 'gain_points': [0, 0, 0, 0], 'quote_voice': '', 'type': 0,
                             'msg_quote': '', 'msg_quote_subject': '', 'transition_list': [
                                 {'uniq_id': 0, 'transition_id': 1, 'next_scenario_id': 0 if last else i + 1,
                                  'next_section_id': 0, 'next_scene_id': 0,
                                  'next_scenario_label': 'FINISH' if last else ''}]}]
    return lines


def cases():
    fx = prefabs()
    out = []
    for p in fx:
        # adv_ef_flower_wipe is a wipe prefab: as a playfx it stopped the next line mid-typing (lib_b01, 2026-11-15);
        # it is tested as a wipeout argument in the wipe case
        if p in STATEFUL or p == 'adv_ef_flower_wipe':
            continue
        out.append((f'fx_{p[7:]}', case(p[7:], [held(f'playfx {p}', cmd1=f'playfx,{p}', ms=5000)])))
    for p, second in STATEFUL.items():
        if p == 'lensflare01':
            body = [held('lensflare lensflare01', cmd1='lensflare,lensflare01', ms=4000),
                    held('flare still on', ms=2000),
                    held('lensflare off', cmd1='lensflare,off', ms=3000)]
        else:
            body = [held(f'playfx {p}', cmd1=f'playfx,{p}', ms=3000)]
            # numeric states only: a state name hangs the client (2026-11-15, lib_test: playfxstate,adv_ef_black_fog,
            # ADV_ef_black_fog_b cleared the fog and the next line never came; PlayAnimFXState parses the state as Int32)
            body += [held(f'playfxstate {p} {s}', cmd1=f'playfxstate,{p},{s}', ms=3000) for s in ('0', '1', '2')]
            body.append(held(f'{p} cardout', ms=0, command=['', '', 'cardout']))
        out.append((f'st_{p.replace("adv_ef_", "")}', case(p.replace('adv_ef_', ''), body)))
    q = [held(f'quake {m} {s} {d}', cmd1=f'quake,{m},{s},{d}', ms=2000)
         for m in ('cardquake', 'cardquakemiddle') for s in 'SML' for d in 'HV']
    q += [held('quake cardquake (defaults)', cmd1='quake,cardquake', ms=2000),
          held('quake cardquakemiddle (defaults)', cmd1='quake,cardquakemiddle', ms=2000)]
    for s in 'SML':
        q += [held(f'quake loop on {s}', cmd1=f'quake,cardquakeloopon,{s},H', ms=3000), held('loop still on', ms=2000),
              held('quake loop off', cmd1='quake,cardquakeloopoff', ms=2000)]
    out.append(('quake', case('quake', q)))
    w = [held('wipeout / wipein (default)', cmd0='wipeout', cmd1='wipein', ms=1500)]
    for c in ('black', 'white', 'red', 'blue', 'yellow'):
        w.append(held(f'wipe fade_color_{c}', cmd0=f'wipeout,,fade_color_{c}', cmd1='wipein', ms=1500))
    for n in (250, 1000, 3000):
        w.append(held(f'wipe arg {n}', cmd0=f'wipeout,,fade_color_black,{n}', cmd1=f'wipein,,fade_color_black,{n}', ms=1500))
    w += [held('wipe adv_ef_flower_wipe', cmd0='wipeout,adv_ef_flower_wipe,fade_color_black', cmd1='wipein', ms=1500),
          held('wipe wipe_adv_effect', cmd0='wipeout,wipe_adv_effect,fade_color_black', cmd1='wipein', ms=1500),
          held('wipeout only', cmd0='wipeout', ms=1500), held('after wipeout only', cmd0='wipein', ms=1500),
          held('wipeout off', cmd0='wipeout,off', ms=1500)]
    out.append(('wipe', case('wipe', w)))
    out.append(('cutin', case('cutin', [held(f'cutin item{n}', ms=3000, se='cutin_item01',
                                              command=['', '', f'playfx,adv_cutin_item{n}<br>wait,3000'])
                                         for n in ('002', '006', '017')])))
    out.append(('misc', case('misc', [held('cardout', ms=0, command=['', '', 'cardout']),
                                      held('card back', ms=1500),
                                      held('setjunction', ms=2000, command=['', '', 'setjunction<br>wait,2000']),
                                      held('after setjunction', ms=1500),
                                      held('stopbgm', cmd0='stopbgm', ms=1500)])))
    # wipes with a scene change, as the story uses them (lib_b06: on an unchanged scene no wipe variant showed anything)
    out.append(('wipe_bg', case('wipe_bg', [
        held('bg change, no wipe', ms=1500, bg_picture=BG2),
        held('bg back, no wipe', ms=1500),
        held('wipeout + bg change', cmd0='wipeout', cmd1='wipein', ms=1500, bg_picture=BG2),
        held('wipeout fade_color_black + bg back', cmd0='wipeout,,fade_color_black,1000',
             cmd1='wipein,,fade_color_black,1000', ms=1500),
        held('wipeout flower_wipe + bg change', cmd0='wipeout,adv_ef_flower_wipe,fade_color_black', cmd1='wipein',
             ms=1500, bg_picture=BG2),
        held('wipe bg back', cmd0='wipeout', cmd1='wipein', ms=1500)])))
    # last: a profile stays on (lib_b07: 'profileset,off' did not clear sepia; the cut-in case after it was graded)
    profiles = sorted({l.split('	')[0][len('pps_profile_'):].rsplit('.', 1)[0]
                       for l in open(AB, encoding='utf-8').read().splitlines()[1:]
                       if l.startswith('pps_profile_') and l.split('	')[0].endswith('.asset')} - {'default'})
    pr = [held(f'profileset {p}', cmd0=f'profileset,{p}', ms=1500) for p in profiles]
    pr += [held('profileset off', cmd0='profileset,off', ms=1500), held('profileset default', cmd0='profileset,default', ms=1500)]
    out.append(('profile', case('profile', pr)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--lines', type=int, default=60, help='lines per batch section (about 5 minutes on auto)')
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        if f.endswith('.json'):
            os.remove(os.path.join(OUT, f))
    batches, cur = [], []
    for name, lines in cases():
        if cur and (sum(len(l) for _, l in cur) + len(lines) > a.lines or name in BREAK_BEFORE):
            batches.append(cur)
            cur = []
        cur.append((name, lines))
    batches.append(cur)
    for b, members in enumerate(batches):
        lines, owner = [], {}
        for name, ls in members:
            for x in ls:
                lines.append(x)
                owner[len(lines)] = name
        chain(FIRST_SECTION + b, lines)
        lines[0]['bg_music'] = BGM
        json.dump(lines, open(os.path.join(OUT, f'batch_{b:02d}.json'), 'w', encoding='utf-8'), ensure_ascii=False,
                  indent=1)
        json.dump(owner, open(os.path.join(OUT, f'batch_{b:02d}.cases.json'), 'w', encoding='utf-8'), indent=1)
        print(f'batch_{b:02d}: {len(members)} cases, {len(lines)} lines')


if __name__ == '__main__':
    main()
