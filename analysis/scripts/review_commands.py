"""Reviewed effect commands -> archive/detect/commands.json (D4, 2026-11-16).

The fx_review.py overlays carry a verdict per line. This writes the accepted ones as command entries, replacing the
classes it owns on every run (detect_commands.py and detect_cutin.py own the others; run this after them):

  fx_flash_review.json  verdict flash02                  -> class playfx_flash,  playfx,adv_ef_flash02
  fx_sound_review.json  verdict accepted / fx_<name>     -> class playfx_effect, playfx,adv_ef_<name>
                        (lines whose command a flash entry already gives are skipped)
  fog.json              every line of a reviewed fog episode -> class playfx_fog, playfxstate,adv_ef_black_fog,<n>
                        (n from fog_states.json: 0 on an episode's first line, 1 where the fog has closed)
                        (the client keeps the fog only across lines that repeat it: make_fx_probe.py keep / start)
  fx_white_review.json  verdict flash02 / fx_<name>, several joined by '+' (the flash02 sweep; commands the two
                        reviews above already give are skipped)
  quake_review.json     accepted quake events (detect_quake.py)  -> class quake, quake,cardquake; a second quake on
                        the same sighting (more than 0.5 s after the first) goes to slot 2 when the first is in slot 1

Slot: the client runs command[1] after the card comes in and before the text, command[2] after the text panel is set
(docs/client-spec.md section 2). An effect whose onset is before t + SLOT2_FROM (t = the line's text) goes to slot 1,
later ones to slot 2. The delay inside the line (often 1-8 s after the text) is kept in the evidence; no `wait` is
written, as for the cut-ins.

Confidence: flash02 entries are 'medium' when the whole panel whitened (top bar and UI bar included: only flash02 does
that in the client's library), else 'low'; other effects 'low' (a sheet verdict with no independent check).

usage: review_commands.py --chapter N [--chapter M ...]   only those chapters' lines: their entries of the classes this
                                                       owns are rebuilt from the reviews, every other line of
                                                       commands.json stays as it was (2026-11-22: a full run reads a
                                                       locked chapter's reviews against today's lines and stops on, or
                                                       moves, its stale ids)
       review_commands.py --all                        every chapter
"""
import collections, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import detect_fx  # noqa: E402

D = detect_fx.DETECT
OWN = ('playfx_flash', 'playfx_effect', 'playfx_fog', 'quake')
SLOT2_FROM = 0.3
FOG_CMD = 'playfxstate,adv_ef_black_fog,0'


def entry(cls, command, slot, conf, evidence):
    return dict(slot=slot, command=command, **{'class': cls}, evidence=evidence, confidence=conf, apply=True)


def main():
    argv = sys.argv[1:]
    if '--all' in argv:
        chapters = None
    else:
        chapters = {int(argv[i + 1]) for i, x in enumerate(argv) if x == '--chapter'}
        if not chapters:
            sys.exit('give --chapter N (or --all to rebuild every chapter)')
    mine = lambda sec: chapters is None or int(str(sec)[2:5]) in chapters
    path = os.path.join(D, 'commands.json')
    ov = json.load(open(path, encoding='utf-8'))
    for l in list(ov['lines']):                            # a re-run replaces its own entries (of its chapters)
        if not mine(ov['lines'][l]['section']):
            continue
        ov['lines'][l]['commands'] = [c for c in ov['lines'][l]['commands'] if c['class'] not in OWN]
        if not ov['lines'][l]['commands']:
            del ov['lines'][l]
    add = {}
    pick = lambda d: {k: v for k, v in d.items() if mine(v['section'])}
    fl = pick(json.load(open(os.path.join(D, 'fx_flash_review.json'), encoding='utf-8'))['lines'])
    for lk, v in fl.items():
        acc = [o for o in v['evidence']['onsets'] if o['review'] and o['review']['verdict'] == 'flash02']
        if not acc:
            continue
        first = min(acc, key=lambda o: o['start'])
        whole = all(o['whole_panel'] for o in acc)
        add[lk] = (v, entry('playfx_flash', 'playfx,adv_ef_flash02', 1 if first['start'] < SLOT2_FROM else 2,
                            'medium' if whole else 'low',
                            dict(note=f"whole-panel white flash on {len(acc)} sighting(s), {first['start']:+.1f} s from the "
                                      f"line's text (earliest); reviewed: {first['review']['by']}",
                                 overlay='archive/detect/fx_flash_review.json',
                                 onsets=[dict(sighting=o['sighting'], start=o['start'], lead=o['lead'], levels=o['levels'],
                                              whole_panel=o['whole_panel']) for o in acc],
                                 timing='no wait written; the flash comes this long after the text in the recordings')))
    so = pick(json.load(open(os.path.join(D, 'fx_sound_review.json'), encoding='utf-8'))['lines'])
    skipped = []
    for lk, v in so.items():
        if not v['command']:
            continue
        if lk in add and add[lk][1]['command'] == v['command']:
            skipped.append(lk)
            continue
        e = v['evidence']
        add[lk + '#se'] = (v, entry('playfx_effect', v['command'], 1 if e['start'] < SLOT2_FROM else 2, 'low',
                                    dict(note=f"{v['command'].split(',')[1]} seen on the sheet ({v['review']['reason']}); "
                                              f"matcher {e['top'][0][0]} {e['score']:.2f} lead {e['lead']:+.2f}, onset "
                                              f"{e['start']:+.1f} s; se {v['se']}; reviewed: {v['review']['by']}",
                                         overlay='archive/detect/fx_sound_review.json', sighting=e['sighting'],
                                         start=e['start'])))
    wh = pick(json.load(open(os.path.join(D, 'fx_white_review.json'), encoding='utf-8'))['lines'])
    dup = 0
    for lk, v in wh.items():
        verdict = (v['review'] or {}).get('verdict', '')
        toks = [t for t in verdict.split('+') if t == 'flash02' or t.startswith('fx_')]
        if not toks:
            continue
        run = min(v['evidence']['runs'], key=lambda r: r['start'])
        have = {c['command'] for kk, (vv, c) in add.items() if kk.split('#')[0] == lk}
        for j, tok in enumerate(toks):
            cmd = 'playfx,adv_ef_' + ('flash02' if tok == 'flash02' else tok[3:])
            if cmd in have:
                dup += 1
                continue
            flash = tok == 'flash02'
            add[f'{lk}#white{j}'] = (v, entry(
                'playfx_flash' if flash else 'playfx_effect', cmd, 1 if run['start'] < SLOT2_FROM else 2,
                'medium' if flash else 'low',
                dict(note=f"{tok} on the sweep sheet ({v['review']['reason']}); white run {run['start']:+.1f} s from the "
                          f"line's text; reviewed: {v['review']['by']}", overlay='archive/detect/fx_white_review.json',
                     runs=v['evidence']['runs'])))
    fog = pick(json.load(open(os.path.join(D, 'fog.json'), encoding='utf-8'))['lines'])
    states = json.load(open(os.path.join(D, 'fog_states.json'), encoding='utf-8'))['lines']    # fog_states.py (V4)
    for lk, v in fog.items():
        if v['fog']:
            st = states.get(lk) or {}
            n = st.get('state') if st.get('state') is not None else 0
            add[lk + '#fog'] = (v, entry('playfx_fog', f'{FOG_CMD[:-1]}{n}', 1, 'medium', dict(
                note=('black fog enters on this line' if v['onset'] else 'black fog continues on this line') +
                     f": {v['reason']}", overlay='archive/detect/fog.json', episode=v['episode'],
                client='probe_keep / probe_start (2026-11-16): playfxstate alone starts the fog on a fresh line (it builds '
                       'over about 4 s); repeated on the next lines it keeps the fog through card changes and narration; '
                       'the first line without it clears the fog at once',
                state=f"{n}: {st.get('reason', 'no measurement (fog_states.py): 0')}",
                state_source='archive/detect/fog_states.json')))
    qk = json.load(open(os.path.join(D, 'quake_review.json'), encoding='utf-8'))
    cal = qk['meta']['calibration']
    for lk, v in pick(qk['lines']).items():
        if not v['command']:
            continue
        acc = [e for e in v['events'] if (e['review'] or {}).get('verdict') == 'accept']
        by_s = collections.defaultdict(list)
        for e in acc:
            by_s[e['sighting']].append(e)
        sk, evs = max(by_s.items(), key=lambda x: (len(x[1]), -x[1][0]['t']))
        evs.sort(key=lambda e: e['t'])
        quakes = [evs[0]]
        for e in evs[1:]:
            if e['t'] - quakes[-1]['t'] > 0.5:
                quakes.append(e)
        slots = [1 if quakes[0]['start'] < SLOT2_FROM else 2] + ([2] if len(quakes) > 1 and quakes[0]['start'] < SLOT2_FROM else [])
        for j, (q, slot) in enumerate(zip(quakes, slots)):
            add[f'{lk}#quake{j}'] = (v, entry('quake', v['command'], slot, 'medium', dict(
                note=f"card quake (horizontal, {q['nframes']} frames, peak-to-peak {q['p2p']}) {q['start']:+.1f} s from the "
                     f"line's text on {q['sighting']}; {len(acc)} accepted event(s) on {len(by_s)} sighting(s); reviewed: "
                     f"{q['review']['by']}", overlay='archive/detect/quake_review.json',
                events=[e['event'] for e in acc],
                size='defaults (M,H): the library peak-to-peak of S/M/L overlaps within one sighting',
                calibration=f"library {cal['on_quake_lines']}/{cal['library_events']} events on quake lines; client "
                            f"without quakes: {cal['client_without_quakes']}")))
    n = collections.Counter()
    for k, (v, c) in add.items():
        lk = k.split('#')[0]
        e = ov['lines'].setdefault(lk, dict(scenario_id=v['scenario_id'], section=v['section'], commands=[]))
        if e['scenario_id'] != v['scenario_id']:
            sys.exit(f'{lk}: commands.json has scenario {e["scenario_id"]}, the review {v["scenario_id"]}')
        e['commands'].append(c)
        n[(c['class'], c['slot'], c['confidence'])] += 1
    ov['meta']['review_commands'] = dict(script='analysis/scripts/review_commands.py', classes=list(OWN),
                                         lines=len(add), skipped_same_as_flash=skipped)
    json.dump(ov, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('entries', sum(n.values()), dict(n), 'skipped (flash already gives them)', skipped,
          '; sweep entries already given by the flash / sound reviews', dup)


if __name__ == '__main__':
    main()
