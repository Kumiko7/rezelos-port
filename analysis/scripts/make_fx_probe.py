"""Client probes for questions the recordings cannot settle (D4, 2026-11-16): one small section per probe, played by
the real client (client_capture.py) like the effect library.

  fog     does a black fog started by `playfx` stay across later lines, a card change, a narration line (no card), a
          background change; does `cardout` remove it? The same after `playfxstate,..,0` (which tags it for cardout).
  flash   flash02 in slot 0 of a line whose card changes (the "white, then black at once" pattern of the x1
          recordings), in slot 1, and in slot 2 after a wait, for timing

Line texts carry the probe step, so a frame can be read by eye.

usage: make_fx_probe.py [name ...]   -> archive/calibration/probe/probe_<name>.json (section 92NN)
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_fx_library as M  # noqa: E402

OUT = os.path.join(M.ROOT, 'archive', 'calibration', 'probe')
FOG = 'adv_ef_black_fog'


def fog():
    h, L = M.held, M.L
    return [
        h('fog base', ms=1500),
        h('A playfx black_fog', cmd1=f'playfx,{FOG}', ms=3000),
        h('A plain line', ms=2000),
        h('A card change to emilia01', ms=2000, character='emilia01'),
        h('A narration, no card', ms=2000, character='', talk_chara=''),
        h('A card back subaru01', ms=2000),
        h('A bg change', ms=2000, bg_picture=M.BG2),
        h('A bg back', ms=2000),
        h('A cardout', ms=0, command=['', '', 'cardout']),
        h('A after cardout', ms=3000),
        h('B playfx black_fog then state 0', cmd1=f'playfx,{FOG}<br>playfxstate,{FOG},0', ms=3000),
        h('B plain line', ms=2000),
        h('B bg change', ms=2000, bg_picture=M.BG2),
        h('B bg back', ms=2000),
        h('B cardout', ms=0, command=['', '', 'cardout']),
        h('B after cardout', ms=3000),
    ]


def flash():
    h = M.held
    return [
        h('flash base', ms=1500),
        h('C flash02 slot 0, card changes to emilia01', cmd0='playfx,adv_ef_flash02', ms=2000, character='emilia01'),
        h('C flash02 slot 0, same card', cmd0='playfx,adv_ef_flash02', ms=2000, character='emilia01'),
        h('C flash02 slot 1', cmd1='playfx,adv_ef_flash02', ms=2000, character='emilia01'),
        h('C flash02 slot 2 after wait 1500', ms=0, character='emilia01',
          command=['', '', 'wait,1500<br>playfx,adv_ef_flash02<br>wait,2000']),
        h('C flash02 slot 2, no wait', ms=0, character='emilia01', command=['', '', 'playfx,adv_ef_flash02<br>wait,2000']),
        h('C after', ms=2000, character='subaru01'),
    ]


def keep():
    """probe_fog showed the fog gone at the next plain line (both after playfx and after playfxstate 0), while in the
    library it carried from a playfxstate 0 line into the next playfxstate 1 line: which next-line commands keep it?"""
    h = M.held
    st = f'playfxstate,{FOG}'
    return [
        h('keep base', ms=1500),
        h('D playfx fog', cmd1=f'playfx,{FOG}', ms=3000),
        h('D next: playfxstate 0', cmd1=f'{st},0', ms=3000),
        h('D next: playfxstate 0 again', cmd1=f'{st},0', ms=3000),
        h('D next: playfxstate 0 in slot 0', cmd0=f'{st},0', ms=3000),
        h('D next: playfxstate 1', cmd1=f'{st},1', ms=3000),
        h('D next: slot 1 wait 100 only', cmd1='wait,100', ms=3000),
        h('D next: plain', ms=2000),
        h('E playfx fog', cmd1=f'playfx,{FOG}', ms=3000),
        h('E next: playfx flash02 (another effect)', cmd1='playfx,adv_ef_flash02', ms=3000),
        h('E next: plain', ms=2000),
        h('F playfx fog', cmd1=f'playfx,{FOG}', ms=3000),
        h('F next: playfx fog again', cmd1=f'playfx,{FOG}', ms=3000),
        h('F next: plain', ms=2000),
    ] + flash()[1:]


def start():
    """probe_keep: a line without a fog command clears the fog; consecutive playfxstate lines keep it. How does an episode
    start: does playfxstate alone create the fog on a fresh line, and does playfx + playfxstate hold into the next?"""
    h = M.held
    st = f'playfxstate,{FOG}'
    return [
        h('start base', ms=1500),
        h('G playfxstate 0 alone, fresh', cmd1=f'{st},0', ms=3000),
        h('G next: playfxstate 0', cmd1=f'{st},0', ms=3000),
        h('G next: plain', ms=2000),
        h('H playfx fog + playfxstate 0', cmd1=f'playfx,{FOG}<br>{st},0', ms=3000),
        h('H next: playfxstate 0', cmd1=f'{st},0', ms=3000),
        h('H next: playfxstate 0, card change to emilia01', cmd1=f'{st},0', ms=3000, character='emilia01'),
        h('H next: playfxstate 0, narration', cmd1=f'{st},0', ms=3000, character='', talk_chara=''),
        h('H next: plain', ms=2000),
    ]


def state():
    """V4: how dark does each fog state get when held over several lines? probe_keep showed trigger 0 (state _a) levelling
    off at about 0.72 of the picture and trigger 1 (_b) going near black within 5 s; the recordings' fog lines reach black,
    and the data had trigger 0 on all of them. Trigger 2 (_c) was never captured."""
    h = M.held
    st = f'playfxstate,{FOG}'
    return [
        h('state base', ms=1500),
        h('S0 playfxstate 0', cmd1=f'{st},0', ms=4000),
        h('S0 next: playfxstate 0', cmd1=f'{st},0', ms=4000),
        h('S0 next: playfxstate 0', cmd1=f'{st},0', ms=4000),
        h('S0 next: plain', ms=2000),
        h('S1 playfxstate 1 fresh', cmd1=f'{st},1', ms=4000),
        h('S1 next: playfxstate 1', cmd1=f'{st},1', ms=4000),
        h('S1 next: playfxstate 1', cmd1=f'{st},1', ms=4000),
        h('S1 next: plain', ms=2000),
        h('S2 playfxstate 2 fresh', cmd1=f'{st},2', ms=4000),
        h('S2 next: playfxstate 2', cmd1=f'{st},2', ms=4000),
        h('S2 next: playfxstate 2', cmd1=f'{st},2', ms=4000),
        h('S2 next: plain', ms=2000),
        h('S02 playfxstate 0', cmd1=f'{st},0', ms=3000),
        h('S02 next: playfxstate 2', cmd1=f'{st},2', ms=4000),
        h('S02 next: playfxstate 2', cmd1=f'{st},2', ms=4000),
        h('S02 next: plain', ms=2000),
    ]


def state2():
    """V4: probe_state's fresh trigger 1 (three lines) never closed the fog, while probe_keep's 0, 0, 0, 1 did: does the
    close need a state-0 fog first, and does it keep closing over the following trigger-1 lines?"""
    h = M.held
    st = f'playfxstate,{FOG}'
    return [
        h('state2 base', ms=1500),
        h('T 0 fresh', cmd1=f'{st},0', ms=4000),
        h('T next: 1', cmd1=f'{st},1', ms=4000),
        h('T next: 1', cmd1=f'{st},1', ms=4000),
        h('T next: 1', cmd1=f'{st},1', ms=4000),
        h('T next: plain', ms=2000),
        h('U 0 fresh', cmd1=f'{st},0', ms=4000),
        h('U next: 0', cmd1=f'{st},0', ms=4000),
        h('U next: 1', cmd1=f'{st},1', ms=4000),
        h('U next: 0 again', cmd1=f'{st},0', ms=4000),
        h('U next: plain', ms=2000),
    ]


def main():
    os.makedirs(OUT, exist_ok=True)
    for i, (name, f) in enumerate((('fog', fog), ('flash', flash), ('keep', keep), ('start', start), ('state', state),
                                          ('state2', state2))):
        if sys.argv[1:] and name not in sys.argv[1:]:
            continue
        lines = M.chain(9200 + i, f())
        lines[0]['bg_music'] = M.BGM
        p = os.path.join(OUT, f'probe_{name}.json')
        json.dump(lines, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print(p, len(lines), 'lines')


if __name__ == '__main__':
    main()
