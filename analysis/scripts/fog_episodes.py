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

EPISODES lists them as (section, first line, last line, extra lines, reason). Line keys come from the annotated files,
so the overlay applies to the line set it was made against (apply_detections.py checks the scenario id).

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
    ('ch001_s1009.json', 82, 86, (), 'enters on 82 (level event sb_5fbYcBgnE9Q|512.1; 05_ shows it 3 s before 83); a clip follows 86'),
    ('ch001_s1024.json', 123, 140, (), 'enters on 123 (level event sb_xxjYXiJRYjQ|439.5); 128-129 and 132-134 keep black sides; '
                                       '140 still shows the card faintly (middle grey 8)'),
    ('ch001_s1025.json', 129, 139, (), 'comes in from black with the scene on 129 (127-128 are black); 140 is black (middle grey 3)'),
    ('ch001_s1026.json', 88, 101, (), 'returns from a 4 s black with the fog on 88; 89 and 99 keep black sides; a new scene on 102'),
    ('ch001_s1028.json', 176, 188, (), 'the ruins darken from the sides on 176 (label and level event agree); 189 is black '
                                       '(middle grey 3), a new scene on 190'),
    ('ch001_s1029.json', 75, 81, (99,), 'enters on 75 (level events 06_ 958.9, sb_dPJL3kF3aGI 593.9); 82 is a clip. 99 is '
                                        'played inside this episode in the recordings (its sighting 610.7 s lies between 76 '
                                        'at 595.7 s and the clip) and shows the fog'),
]
NOT_FOG = [('ch001_s1029.json', 210, 'no fog in either sighting: smoke bursts, Emilia, a blue light effect, a bright street')]


def main():
    lines = fx_review.line_index()
    pos = {(l['section'], l['scenario_id']): l for l in lines}
    out = {}
    for n, (sec, a, b, extra, why) in enumerate(EPISODES):
        ids = [i for i in range(a, b + 1)] + list(extra)
        eps = [pos[(sec, i)] for i in ids if (sec, i) in pos]   # a missing id: a route not recorded
        bg = collections.Counter(l['bg'] for l in eps if l['bg'] != BLACK).most_common(1)[0][0]
        for l in eps:
            i = l['scenario_id']
            out[l['key']] = {'section': sec, 'scenario_id': i, 'fog': True, 'bg': bg, 'onset': i == a, 'episode': n,
                             'had_label': 'fog' in l['effect'], 'reason': why}
    for sec, i, why in NOT_FOG:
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
