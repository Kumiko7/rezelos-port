"""Black-fog episodes from the review (D4, 2026-11-16) -> archive/detect/fog.json.

The fog labels came from the background detection (detect_bg.py: a near-black picture with the scene faintly there,
`_src.effect = adv_ef_black_fog:a`, set per line by apply_detections.py). The review (`fx_review.py level` and
`foglabels`, `fx_level_review.json`, `fx_foglabel_review.json`) and a per-line sheet of every line from two before each
labelled run to two after showed:
  - the fog enters one line before the labelled run in s1009, s1024 and s1029 (the level matcher's darkening);
  - inside a run, lines where the card fills the middle read as the scene background, so they lost the label, though
    the sides stay black (edge grey 0-11 against 20-25 before the fog);
  - each fog lasts until its scene ends (black screen, clip or a new scene);
  - s1029:210 shows no fog (smoke bursts and a light effect).

EPISODES lists them as (section, first line, last line, extra lines, reason), each line given by its line key
("video|t" of _src), so an episode survives a rebuild that renumbers the lines: it covers every line of the section from
the first key's line to the last key's (lines a rebuild adds inside, such as the D1 unread lines, join it). The line
numbers in the reasons are those of the line set the review was made on (2026-11-16, before the D1 unread lines). The
overlay carries the current scenario ids, so it applies to the line set it was made against (apply_detections.py
checks the scenario id).

Inside an episode the background detection read 11 lines as plain black (adv_bg001_black): the card stands in a
black-sided picture, which it cannot tell from black. Those lines keep the episode's scene background (`bg`, the most
common non-black background of the episode).

The overlay: {"meta", "lines": {line key: {section, scenario_id, fog: true|false, bg, onset: bool, episode, reason}}}.
apply_detections.py applies it after the background step (fog: true -> the fog and the scene background, false -> no
fog);
review_commands.py writes `playfx,adv_ef_black_fog` on each onset line (class playfx_fog).

usage: fog_episodes.py
"""
import collections, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fx_review  # noqa: E402

OUT = os.path.join(fx_review.ROOT, 'archive', 'detect', 'fog.json')
BLACK = 'adv_bg001_black'
EPISODES = [
    ('ch001_s1009.json', '05_XBX05ziMNiU|480.0', '05_XBX05ziMNiU|504.833', (), 'enters on 82 (level event sb_5fbYcBgnE9Q|512.1; 05_ shows it 3 s before 83); a clip follows 86'),
    ('ch001_s1024.json', 'sb_xxjYXiJRYjQ|437.667', 'sb_xxjYXiJRYjQ|498.333', (), 'enters on 123 (level event sb_xxjYXiJRYjQ|439.5); 128-129 and 132-134 keep black sides; '
                                       '140 still shows the card faintly (middle grey 8)'),
    ('ch001_s1025.json', '08_WvmNEhkuZVs|1258.667', '08_WvmNEhkuZVs|1321.667', (), 'comes in from black with the scene on 129 (127-128 are black); 140 is black (middle grey 3). '
                                       'Starts on the black line 128 (2026-11-16): 129 shows the sides fully black 0.2 s in, and the '
                                       'client builds a fresh fog over about 4 s, so the trigger is on the line before, unseen on black'),
    ('ch001_s1026.json', 'sb_byZulHjXgp4|555.5', 'sb_byZulHjXgp4|608.0', (), 'returns from a 4 s black with the fog on 88; 89 and 99 keep black sides; a new scene on 102'),
    ('ch001_s1028.json', '07_E4zK5O4jaoc|1751.0', '07_E4zK5O4jaoc|1820.667', (), 'the ruins darken from the sides on 176 (label and level event agree); 189 is black '
                                       '(middle grey 3), a new scene on 190'),
    ('ch001_s1029.json', '06_aoO02XVDRhw|954.833', '06_aoO02XVDRhw|985.5', ('sb_dPJL3kF3aGI|610.667',), 'enters on 75 (level events 06_ 958.9, sb_dPJL3kF3aGI 593.9); 82 is a clip. 99 is '
                                        'played inside this episode in the recordings (its sighting 610.7 s lies between 76 '
                                        'at 595.7 s and the clip) and shows the fog'),
]
# black lines an episode starts on, before its first picture: the fog is triggered there unseen, and the line keeps its
# black background (not the episode's scene background, which the black-read lines inside an episode get)
LEAD_IN = {'08_WvmNEhkuZVs|1258.667': '1025:128, black throughout in 08_'}
NOT_FOG = [('ch001_s1029.json', 'sb_dPJL3kF3aGI|1247.667', '210: no fog in either sighting: smoke bursts, Emilia, a blue light effect, a bright street')]


def main():
    lines = fx_review.line_index()
    pos = {(l['section'], l['scenario_id']): l for l in lines}
    by_key = {(l['section'], l['key']): l['scenario_id'] for l in lines}
    out = {}
    for n, (sec, ka, kb, extra, why) in enumerate(EPISODES):
        a, b = by_key[(sec, ka)], by_key[(sec, kb)]
        ids = [i for i in range(a, b + 1)] + [by_key[(sec, k)] for k in extra]
        eps = [pos[(sec, i)] for i in ids if (sec, i) in pos]   # a missing id: a route not recorded
        bg = collections.Counter(l['bg'] for l in eps if l['bg'] != BLACK).most_common(1)[0][0]
        lead = {l['scenario_id'] for l in eps if l['key'] in LEAD_IN}
        for l in eps:
            i = l['scenario_id']
            out[l['key']] = {'section': sec, 'scenario_id': i, 'fog': True, 'bg': None if i in lead else bg, 'onset': i == a,
                             'episode': n, 'had_label': 'fog' in l['effect'], 'reason': why,
                             **({'lead_in': 'black line before the picture: keeps its black background'} if i in lead else {})}
    for sec, k, why in NOT_FOG:
        i = by_key[(sec, k)]
        l = pos[(sec, i)]
        out[l['key']] = {'section': sec, 'scenario_id': i, 'fog': False, 'bg': None, 'onset': False, 'episode': None,
                         'had_label': 'fog' in l['effect'], 'reason': why}
    json.dump({'meta': {'script': 'analysis/scripts/fog_episodes.py', 'effect': 'adv_ef_black_fog:a',
                        'reviews': ['archive/detect/fx_level_review.json', 'archive/detect/fx_foglabel_review.json'],
                        'note': 'keyed by line key; reviewed by the model on contact sheets (candidates)'}, 'lines': out},
              open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    on = [v for v in out.values() if v['fog']]
    print('wrote', OUT, len(on), 'fog lines in', len(EPISODES), 'episodes;', sum(not v['had_label'] for v in on),
          'gain the label;', sum(1 for v in out.values() if not v['fog'] and v['had_label']), 'lose it')


if __name__ == '__main__':
    main()
