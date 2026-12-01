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

usage: fog_episodes.py --chapter N [--chapter M ...]   only those chapters' entries are rebuilt; every other entry of
                                                     fog.json stays as it was (2026-11-22: a full rebuild re-derived
                                                     chapter 1's episodes against today's lines and moved 9 locked lines)
       fog_episodes.py --all                         rebuild every chapter
       fog_episodes.py --review <fog_verdicts.json>  (stronger model, after checking them) merge the Haiku stage's fog
                                                     decisions (review_lines.py export) into archive/detect/fog_review.json;
                                                     then run with --chapter N

fog_review.json (2026-11-22): per-line fog decisions on labels no episode or NOT_FOG entry covers, {"lines": {line key:
{section, scenario_id, fog, reason}}}. fog: false -> a black screen with a card (no fog, black background, as NOT_FOG);
fog: true -> the label stays (the background step's fog). A rule "no level event on the label's first line or the one
before -> black screen" was tried and dropped: chapter 1's 1025 and 1026 fogs come in from black with no level event,
and chapter 2's recordings were never level-matched (docs/findings.md, 2026-11-22).
"""
import collections, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fx_review  # noqa: E402

OUT = os.path.join(fx_review.ROOT, 'archive', 'detect', 'fog.json')
REVIEW = os.path.join(fx_review.ROOT, 'archive', 'detect', 'fog_review.json')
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
    ('ch002_s2025.json', 'sb_WkwSa3YWUgY|665.667', 'sb_WkwSa3YWUgY|675.5', (), 'chapter 2 review 2026-11-22: the corridor '
                                       'darkens from 188 (666.5 s, still faintly there, read as black) through 190; 191-192 are '
                                       'black narration, then the section ends'),
    ('ch003_s3012.json', 'sb_kfYW5yl4rZA|552.667', 'sb_kfYW5yl4rZA|569.0', (), "chapter 3 review 2026-11-23: the punishment cell darkens on 124 (552.7 s; 123 at 551 s is still lit) and is black from 125 to the scene's end (127, Subaru's death)"),
    ('ch003_s3022.json', 'sb_L9NDcSTNFYU|474.333', 'sb_L9NDcSTNFYU|518.0', (), "chapter 3 review 2026-11-23: the cell and both cards darken from 91 (474 s; 90 lit), black on 94-96, and 97 (the guard, the scene's last line) stands on black"),
    ('ch003_s3033.json', 'sb_GG1vfxC0szc|934.0', 'sb_GG1vfxC0szc|969.833', (), "chapter 3 review 2026-11-23: Godorof's cell darkens from 233 (934 s), the cell faint behind Subaru on 236, Godorof on black on 237, the scene's last line"),
]
# black lines an episode starts on, before its first picture: the fog is triggered there unseen, and the line keeps its
# black background (not the episode's scene background, which the black-read lines inside an episode get)
LEAD_IN = {'08_WvmNEhkuZVs|1258.667': '1025:128, black throughout in 08_'}
# (section, line key, reason[, background]): no fog; a background given replaces the scene picture the fog label put on
# the line (chapter 2: black screens with a card, which the background step read as fog over the previous picture)
NOT_FOG = [('ch001_s1029.json', 'sb_dPJL3kF3aGI|1247.667', '210: no fog in either sighting: smoke bursts, Emilia, a blue light effect, a bright street'),
    ('ch002_s2041.json', 'sb_w7GPxyjLluo|89.333', '20: Subaru on a plain black screen after the anime clip (89.4-92.8 s); no scene shows through', BLACK),
    ('ch002_s2061.json', 'sb_QDam-VU6RaI|493.667', "101, 102, 106: Rem's remembered voice on a plain black screen between white flashes (495.3, 514.8-516.2 s)", BLACK),
    ('ch002_s2061.json', 'sb_QDam-VU6RaI|495.5', "101, 102, 106: Rem's remembered voice on a plain black screen between white flashes (495.3, 514.8-516.2 s)", BLACK),
    ('ch002_s2061.json', 'sb_QDam-VU6RaI|515.0', "101, 102, 106: Rem's remembered voice on a plain black screen between white flashes (495.3, 514.8-516.2 s)", BLACK),
    ('ch002_s2063.json', 'sb_96qNzQMnb-M|216.833', "Rem's nightmare (59-71) and monologue (100-106, 110): the cards on a plain black screen (210-241 s, 371-391 s, 409-412 s), no scene showing through", BLACK),
    ('ch002_s2063.json', 'sb_96qNzQMnb-M|223.167', "Rem's nightmare (59-71) and monologue (100-106, 110): the cards on a plain black screen (210-241 s, 371-391 s, 409-412 s), no scene showing through", BLACK),
    ('ch002_s2063.json', 'sb_96qNzQMnb-M|229.167', "Rem's nightmare (59-71) and monologue (100-106, 110): the cards on a plain black screen (210-241 s, 371-391 s, 409-412 s), no scene showing through", BLACK),
    ('ch002_s2063.json', 'sb_96qNzQMnb-M|231.667', "Rem's nightmare (59-71) and monologue (100-106, 110): the cards on a plain black screen (210-241 s, 371-391 s, 409-412 s), no scene showing through", BLACK),
    ('ch002_s2063.json', 'sb_96qNzQMnb-M|233.667', "Rem's nightmare (59-71) and monologue (100-106, 110): the cards on a plain black screen (210-241 s, 371-391 s, 409-412 s), no scene showing through", BLACK),
    ('ch002_s2063.json', 'sb_96qNzQMnb-M|236.0', "Rem's nightmare (59-71) and monologue (100-106, 110): the cards on a plain black screen (210-241 s, 371-391 s, 409-412 s), no scene showing through", BLACK),
    ('ch002_s2063.json', 'sb_96qNzQMnb-M|239.0', "Rem's nightmare (59-71) and monologue (100-106, 110): the cards on a plain black screen (210-241 s, 371-391 s, 409-412 s), no scene showing through", BLACK),
    ('ch002_s2063.json', 'sb_96qNzQMnb-M|372.667', "Rem's nightmare (59-71) and monologue (100-106, 110): the cards on a plain black screen (210-241 s, 371-391 s, 409-412 s), no scene showing through", BLACK),
    ('ch002_s2063.json', 'sb_96qNzQMnb-M|375.0', "Rem's nightmare (59-71) and monologue (100-106, 110): the cards on a plain black screen (210-241 s, 371-391 s, 409-412 s), no scene showing through", BLACK),
    ('ch002_s2063.json', 'sb_96qNzQMnb-M|377.333', "Rem's nightmare (59-71) and monologue (100-106, 110): the cards on a plain black screen (210-241 s, 371-391 s, 409-412 s), no scene showing through", BLACK),
    ('ch002_s2063.json', 'sb_96qNzQMnb-M|379.833', "Rem's nightmare (59-71) and monologue (100-106, 110): the cards on a plain black screen (210-241 s, 371-391 s, 409-412 s), no scene showing through", BLACK),
    ('ch002_s2063.json', 'sb_96qNzQMnb-M|383.0', "Rem's nightmare (59-71) and monologue (100-106, 110): the cards on a plain black screen (210-241 s, 371-391 s, 409-412 s), no scene showing through", BLACK),
    ('ch002_s2063.json', 'sb_96qNzQMnb-M|386.333', "Rem's nightmare (59-71) and monologue (100-106, 110): the cards on a plain black screen (210-241 s, 371-391 s, 409-412 s), no scene showing through", BLACK),
    ('ch002_s2063.json', 'sb_96qNzQMnb-M|390.0', "Rem's nightmare (59-71) and monologue (100-106, 110): the cards on a plain black screen (210-241 s, 371-391 s, 409-412 s), no scene showing through", BLACK),
    ('ch002_s2063.json', 'sb_96qNzQMnb-M|408.5', "Rem's nightmare (59-71) and monologue (100-106, 110): the cards on a plain black screen (210-241 s, 371-391 s, 409-412 s), no scene showing through", BLACK),
    ('ch002_s2064.json', 'sb_FAP9j-fK6mI|259.5', "71: Subaru in シャマク's darkness, plain black (257-264 s); 100: the scene's narration on black before the room fades in (434-440 s)", BLACK),
    ('ch002_s2064.json', 'sb_FAP9j-fK6mI|433.833', "71: Subaru in シャマク's darkness, plain black (257-264 s); 100: the scene's narration on black before the room fades in (434-440 s)", BLACK),
    ('ch002_s2514.json', 'sb_qmCiKlU5G-k|156.167', '34: Subaru on a plain black screen (154.8-159.6 s)', BLACK),
    ('ch002_s2911.json', 'sb_iMoatX3Lgys|205.0', "2063's nightmare and monologue on the 姉妹 route: plain black (200-229 s), as in 2063", BLACK),
    ('ch002_s2911.json', 'sb_iMoatX3Lgys|210.0', "2063's nightmare and monologue on the 姉妹 route: plain black (200-229 s), as in 2063", BLACK),
    ('ch002_s2911.json', 'sb_iMoatX3Lgys|211.167', "2063's nightmare and monologue on the 姉妹 route: plain black (200-229 s), as in 2063", BLACK),
    ('ch002_s2911.json', 'sb_iMoatX3Lgys|217.0', "2063's nightmare and monologue on the 姉妹 route: plain black (200-229 s), as in 2063", BLACK),
    ('ch002_s2911.json', 'sb_iMoatX3Lgys|219.667', "2063's nightmare and monologue on the 姉妹 route: plain black (200-229 s), as in 2063", BLACK),
    ('ch002_s2911.json', 'sb_iMoatX3Lgys|221.5', "2063's nightmare and monologue on the 姉妹 route: plain black (200-229 s), as in 2063", BLACK),
    ('ch002_s2911.json', 'sb_iMoatX3Lgys|223.833', "2063's nightmare and monologue on the 姉妹 route: plain black (200-229 s), as in 2063", BLACK),
    ('ch002_s2911.json', 'sb_iMoatX3Lgys|226.833', "2063's nightmare and monologue on the 姉妹 route: plain black (200-229 s), as in 2063", BLACK),
    ('ch002_s2911.json', 'sb_iMoatX3Lgys|331.833', "2063's nightmare and monologue on the 姉妹 route: plain black (200-229 s), as in 2063", BLACK),
    ('ch002_s2911.json', 'sb_iMoatX3Lgys|357.0', "2063's nightmare and monologue on the 姉妹 route: plain black (200-229 s), as in 2063", BLACK),
    ('ch002_s2911.json', 'sb_iMoatX3Lgys|359.833', "2063's nightmare and monologue on the 姉妹 route: plain black (200-229 s), as in 2063", BLACK),
    ('ch002_s2911.json', 'sb_iMoatX3Lgys|362.5', "2063's nightmare and monologue on the 姉妹 route: plain black (200-229 s), as in 2063", BLACK),
    ('ch002_s2911.json', 'sb_iMoatX3Lgys|365.167', "2063's nightmare and monologue on the 姉妹 route: plain black (200-229 s), as in 2063", BLACK),
    ('ch002_s2911.json', 'sb_iMoatX3Lgys|367.833', "2063's nightmare and monologue on the 姉妹 route: plain black (200-229 s), as in 2063", BLACK),
    ('ch002_s2911.json', 'sb_iMoatX3Lgys|371.167', "2063's nightmare and monologue on the 姉妹 route: plain black (200-229 s), as in 2063", BLACK),
    ('ch002_s2911.json', 'sb_iMoatX3Lgys|373.833', "2063's nightmare and monologue on the 姉妹 route: plain black (200-229 s), as in 2063", BLACK),
    ('ch002_s2911.json', 'sb_iMoatX3Lgys|389.0', "2063's nightmare and monologue on the 姉妹 route: plain black (200-229 s), as in 2063", BLACK),
    ('ch003_s3043.json', 'sb_qmkygf8Bi3Y|305.167', '81: the sewer crawl (300-400 s) and the swim under the lake (570-600 s): the cards on a plain black screen, no scene showing through', BLACK),
    ('ch003_s3043.json', 'sb_qmkygf8Bi3Y|314.333', '85: the sewer crawl (300-400 s) and the swim under the lake (570-600 s): the cards on a plain black screen, no scene showing through', BLACK),
    ('ch003_s3043.json', 'sb_qmkygf8Bi3Y|321.667', '87: the sewer crawl (300-400 s) and the swim under the lake (570-600 s): the cards on a plain black screen, no scene showing through', BLACK),
    ('ch003_s3043.json', 'sb_qmkygf8Bi3Y|323.667', '88: the sewer crawl (300-400 s) and the swim under the lake (570-600 s): the cards on a plain black screen, no scene showing through', BLACK),
    ('ch003_s3043.json', 'sb_qmkygf8Bi3Y|329.0', '90: the sewer crawl (300-400 s) and the swim under the lake (570-600 s): the cards on a plain black screen, no scene showing through', BLACK),
    ('ch003_s3043.json', 'sb_qmkygf8Bi3Y|348.167', '98: the sewer crawl (300-400 s) and the swim under the lake (570-600 s): the cards on a plain black screen, no scene showing through', BLACK),
    ('ch003_s3043.json', 'sb_qmkygf8Bi3Y|351.667', '99: the sewer crawl (300-400 s) and the swim under the lake (570-600 s): the cards on a plain black screen, no scene showing through', BLACK),
    ('ch003_s3043.json', 'sb_qmkygf8Bi3Y|361.333', '101: the sewer crawl (300-400 s) and the swim under the lake (570-600 s): the cards on a plain black screen, no scene showing through', BLACK),
    ('ch003_s3043.json', 'sb_qmkygf8Bi3Y|393.333', '108: the sewer crawl (300-400 s) and the swim under the lake (570-600 s): the cards on a plain black screen, no scene showing through', BLACK),
    ('ch003_s3043.json', 'sb_qmkygf8Bi3Y|582.333', '174: the sewer crawl (300-400 s) and the swim under the lake (570-600 s): the cards on a plain black screen, no scene showing through', BLACK),
    ('ch003_s3043.json', 'sb_qmkygf8Bi3Y|588.833', '177: the sewer crawl (300-400 s) and the swim under the lake (570-600 s): the cards on a plain black screen, no scene showing through', BLACK),
    ('ch003_s3043.json', 'sb_qmkygf8Bi3Y|592.333', '178: the sewer crawl (300-400 s) and the swim under the lake (570-600 s): the cards on a plain black screen, no scene showing through', BLACK),
    ('ch003_s3043.json', 'sb_qmkygf8Bi3Y|594.167', '179: the sewer crawl (300-400 s) and the swim under the lake (570-600 s): the cards on a plain black screen, no scene showing through', BLACK),
    ('ch003_s3043.json', 'sb_qmkygf8Bi3Y|377.667', '189: the sewer crawl (300-400 s) and the swim under the lake (570-600 s): the cards on a plain black screen, no scene showing through', BLACK),
    ('ch003_s3047.json', 'sb_jRfiPRH_CQs|103.0', '40: the sewer crawl (100-160 s), the swim (505-561 s) and 184-186 s: the cards on a plain black screen', BLACK),
    ('ch003_s3047.json', 'sb_jRfiPRH_CQs|105.833', '42: the sewer crawl (100-160 s), the swim (505-561 s) and 184-186 s: the cards on a plain black screen', BLACK),
    ('ch003_s3047.json', 'sb_jRfiPRH_CQs|107.167', '43: the sewer crawl (100-160 s), the swim (505-561 s) and 184-186 s: the cards on a plain black screen', BLACK),
    ('ch003_s3047.json', 'sb_jRfiPRH_CQs|109.833', '44: the sewer crawl (100-160 s), the swim (505-561 s) and 184-186 s: the cards on a plain black screen', BLACK),
    ('ch003_s3047.json', 'sb_jRfiPRH_CQs|114.167', '46: the sewer crawl (100-160 s), the swim (505-561 s) and 184-186 s: the cards on a plain black screen', BLACK),
    ('ch003_s3047.json', 'sb_jRfiPRH_CQs|116.167', '47: the sewer crawl (100-160 s), the swim (505-561 s) and 184-186 s: the cards on a plain black screen', BLACK),
    ('ch003_s3047.json', 'sb_jRfiPRH_CQs|120.667', '49: the sewer crawl (100-160 s), the swim (505-561 s) and 184-186 s: the cards on a plain black screen', BLACK),
    ('ch003_s3047.json', 'sb_jRfiPRH_CQs|132.0', '54: the sewer crawl (100-160 s), the swim (505-561 s) and 184-186 s: the cards on a plain black screen', BLACK),
    ('ch003_s3047.json', 'sb_jRfiPRH_CQs|133.333', '55: the sewer crawl (100-160 s), the swim (505-561 s) and 184-186 s: the cards on a plain black screen', BLACK),
    ('ch003_s3047.json', 'sb_jRfiPRH_CQs|136.0', '56: the sewer crawl (100-160 s), the swim (505-561 s) and 184-186 s: the cards on a plain black screen', BLACK),
    ('ch003_s3047.json', 'sb_jRfiPRH_CQs|142.833', '58: the sewer crawl (100-160 s), the swim (505-561 s) and 184-186 s: the cards on a plain black screen', BLACK),
    ('ch003_s3047.json', 'sb_jRfiPRH_CQs|145.667', '59: the sewer crawl (100-160 s), the swim (505-561 s) and 184-186 s: the cards on a plain black screen', BLACK),
    ('ch003_s3047.json', 'sb_jRfiPRH_CQs|157.667', '64: the sewer crawl (100-160 s), the swim (505-561 s) and 184-186 s: the cards on a plain black screen', BLACK),
    ('ch003_s3047.json', 'sb_jRfiPRH_CQs|517.667', '143: the sewer crawl (100-160 s), the swim (505-561 s) and 184-186 s: the cards on a plain black screen', BLACK),
    ('ch003_s3047.json', 'sb_jRfiPRH_CQs|526.333', '145: the sewer crawl (100-160 s), the swim (505-561 s) and 184-186 s: the cards on a plain black screen', BLACK),
    ('ch003_s3047.json', 'sb_jRfiPRH_CQs|541.167', '148: the sewer crawl (100-160 s), the swim (505-561 s) and 184-186 s: the cards on a plain black screen', BLACK),
    ('ch003_s3047.json', 'sb_jRfiPRH_CQs|552.333', '149: the sewer crawl (100-160 s), the swim (505-561 s) and 184-186 s: the cards on a plain black screen', BLACK),
    ('ch003_s3047.json', 'sb_jRfiPRH_CQs|560.667', '150: the sewer crawl (100-160 s), the swim (505-561 s) and 184-186 s: the cards on a plain black screen', BLACK),
    ('ch003_s3047.json', 'sb_jRfiPRH_CQs|183.667', '160: the sewer crawl (100-160 s), the swim (505-561 s) and 184-186 s: the cards on a plain black screen', BLACK),
    ('ch003_s3047.json', 'sb_jRfiPRH_CQs|186.167', '161: the sewer crawl (100-160 s), the swim (505-561 s) and 184-186 s: the cards on a plain black screen', BLACK),
    ('ch003_s3049.json', 'sb_VMp5eEqWXHo|103.667', '42: the sewer crawl (100-160 s), the swim (526-555 s) and 189 s: the cards on a plain black screen', BLACK),
    ('ch003_s3049.json', 'sb_VMp5eEqWXHo|106.167', '43: the sewer crawl (100-160 s), the swim (526-555 s) and 189 s: the cards on a plain black screen', BLACK),
    ('ch003_s3049.json', 'sb_VMp5eEqWXHo|111.5', '45: the sewer crawl (100-160 s), the swim (526-555 s) and 189 s: the cards on a plain black screen', BLACK),
    ('ch003_s3049.json', 'sb_VMp5eEqWXHo|113.833', '46: the sewer crawl (100-160 s), the swim (526-555 s) and 189 s: the cards on a plain black screen', BLACK),
    ('ch003_s3049.json', 'sb_VMp5eEqWXHo|124.333', '52: the sewer crawl (100-160 s), the swim (526-555 s) and 189 s: the cards on a plain black screen', BLACK),
    ('ch003_s3049.json', 'sb_VMp5eEqWXHo|130.0', '54: the sewer crawl (100-160 s), the swim (526-555 s) and 189 s: the cards on a plain black screen', BLACK),
    ('ch003_s3049.json', 'sb_VMp5eEqWXHo|131.833', '55: the sewer crawl (100-160 s), the swim (526-555 s) and 189 s: the cards on a plain black screen', BLACK),
    ('ch003_s3049.json', 'sb_VMp5eEqWXHo|134.5', '56: the sewer crawl (100-160 s), the swim (526-555 s) and 189 s: the cards on a plain black screen', BLACK),
    ('ch003_s3049.json', 'sb_VMp5eEqWXHo|141.167', '58: the sewer crawl (100-160 s), the swim (526-555 s) and 189 s: the cards on a plain black screen', BLACK),
    ('ch003_s3049.json', 'sb_VMp5eEqWXHo|147.0', '60: the sewer crawl (100-160 s), the swim (526-555 s) and 189 s: the cards on a plain black screen', BLACK),
    ('ch003_s3049.json', 'sb_VMp5eEqWXHo|154.167', '63: the sewer crawl (100-160 s), the swim (526-555 s) and 189 s: the cards on a plain black screen', BLACK),
    ('ch003_s3049.json', 'sb_VMp5eEqWXHo|157.5', '65: the sewer crawl (100-160 s), the swim (526-555 s) and 189 s: the cards on a plain black screen', BLACK),
    ('ch003_s3049.json', 'sb_VMp5eEqWXHo|526.167', '160: the sewer crawl (100-160 s), the swim (526-555 s) and 189 s: the cards on a plain black screen', BLACK),
    ('ch003_s3049.json', 'sb_VMp5eEqWXHo|531.667', '161: the sewer crawl (100-160 s), the swim (526-555 s) and 189 s: the cards on a plain black screen', BLACK),
    ('ch003_s3049.json', 'sb_VMp5eEqWXHo|539.333', '162: the sewer crawl (100-160 s), the swim (526-555 s) and 189 s: the cards on a plain black screen', BLACK),
    ('ch003_s3049.json', 'sb_VMp5eEqWXHo|547.833', '163: the sewer crawl (100-160 s), the swim (526-555 s) and 189 s: the cards on a plain black screen', BLACK),
    ('ch003_s3049.json', 'sb_VMp5eEqWXHo|554.833', '164: the sewer crawl (100-160 s), the swim (526-555 s) and 189 s: the cards on a plain black screen', BLACK),
    ('ch003_s3049.json', 'sb_VMp5eEqWXHo|188.833', '174: the sewer crawl (100-160 s), the swim (526-555 s) and 189 s: the cards on a plain black screen', BLACK),
    ('ch003_s3056.json', 'sb_aQ54liTopQQ|250.5', '80: the sewer (247-265 s): Tibby on a plain black screen', BLACK),
    ('ch003_s3056.json', 'sb_aQ54liTopQQ|258.5', '83: the sewer (247-265 s): Tibby on a plain black screen', BLACK),
    ('ch003_s3056.json', 'sb_aQ54liTopQQ|260.5', '84: the sewer (247-265 s): Tibby on a plain black screen', BLACK),
    ('ch003_s3056.json', 'sb_aQ54liTopQQ|265.167', '86: the sewer (247-265 s): Tibby on a plain black screen', BLACK),
    ('ch003_s3058.json', 'sb_Qn50m3tMPn8|242.667', '83: the sewer (243-264 s): Tibby on a plain black screen', BLACK),
    ('ch003_s3058.json', 'sb_Qn50m3tMPn8|246.833', '86: the sewer (243-264 s): Tibby on a plain black screen', BLACK),
    ('ch003_s3058.json', 'sb_Qn50m3tMPn8|255.333', '89: the sewer (243-264 s): Tibby on a plain black screen', BLACK),
    ('ch003_s3058.json', 'sb_Qn50m3tMPn8|259.667', '91: the sewer (243-264 s): Tibby on a plain black screen', BLACK),
    ('ch003_s3058.json', 'sb_Qn50m3tMPn8|264.167', '93: the sewer (243-264 s): Tibby on a plain black screen', BLACK),
    # chapter 4 manual pass (2026-11-29): every label a black screen, no fog episode
    ('ch004_s4033.json', 'sb_1n5207LWJ2I|64.833', "18: Rem's letter (レムからの手紙, 17-21, 61-100 s): Rem's card on a plain black screen", BLACK),
    ('ch004_s4033.json', 'sb_1n5207LWJ2I|74.333', "19: Rem's letter: Rem's card on a plain black screen", BLACK),
    ('ch004_s4033.json', 'sb_1n5207LWJ2I|82.833', "20: Rem's letter: Rem's card on a plain black screen", BLACK),
    ('ch004_s4033.json', 'sb_1n5207LWJ2I|91.833', "21: Rem's letter: Rem's card on a plain black screen", BLACK),
    ('ch004_s4062.json', 'sb_fHmOcujvgqs|427.833', "99: Rem's remembered words, her card dimmed on a plain black screen between the lit corridor (98, 100)", BLACK),
    ('ch004_s4092.json', 'sb_36LevUGpk94|425.5', '96: narration on a plain black screen (95-96), no card, before the field (97)', BLACK),
    ('ch004_s4061.json', 'sb_oLN1bqsr-5k|255.167', "50 (4061's rebuilt scene 10): Rem's card on a plain black screen as Subaru passes out (49-52 black)", BLACK),
    ('ch004_s4311.json', 'sb_4sC-tgbXzXo|282.5', "85: Subaru's card on a plain black screen (83-85, Bosch's lines black too), the barn after (86)", BLACK),
    ('ch005_s5042.json', 'st_4pYcMUl_hPI|670.667', "5042:111-115: Emilia's card on a plain black screen as the narration turns to her life (116-117 black, no card)", BLACK),
    ('ch005_s5042.json', 'st_4pYcMUl_hPI|674.333', "5042:111-115: Emilia's card on a plain black screen as the narration turns to her life (116-117 black, no card)", BLACK),
    ('ch005_s5042.json', 'st_4pYcMUl_hPI|680.167', "5042:111-115: Emilia's card on a plain black screen as the narration turns to her life (116-117 black, no card)", BLACK),
    ('ch005_s5042.json', 'st_4pYcMUl_hPI|684.833', "5042:111-115: Emilia's card on a plain black screen as the narration turns to her life (116-117 black, no card)", BLACK),
    ('ch005_s5042.json', 'st_4pYcMUl_hPI|690.167', "5042:111-115: Emilia's card on a plain black screen as the narration turns to her life (116-117 black, no card)", BLACK),
    ('ch006_s6024.json', 'st_ZyZISdW6EHk|115.0', "18: a cultist's card on the plain black screen of the fight in the dark (17-35 all black)", BLACK),
]


def chapters_arg(argv):
    """--chapter N (repeatable) -> {N, ...}; --all -> None (every chapter). Neither: an error, so that no run rewrites
    a locked chapter by accident."""
    if '--all' in argv:
        return None
    ch = {int(argv[i + 1]) for i, a in enumerate(argv) if a == '--chapter'}
    if not ch:
        sys.exit('give --chapter N (or --all to rebuild every chapter)')
    return ch


def chapter_of(section):
    return int(section[2:5])


def merge_review(path):
    new = json.load(open(path, encoding='utf-8'))['lines']
    old = json.load(open(REVIEW, encoding='utf-8')) if os.path.exists(REVIEW) else {'meta': {
        'note': "fog decisions on single labels (review_lines.py verdict ... fog|black, checked by a stronger model); "
                "read by fog_episodes.py"}, 'lines': {}}
    old['lines'].update(new)
    json.dump(old, open(REVIEW, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('merged', len(new), 'decisions into', REVIEW, '(now', len(old['lines']), ')')


def main():
    if '--review' in sys.argv:
        return merge_review(sys.argv[sys.argv.index('--review') + 1])
    chapters = chapters_arg(sys.argv[1:])
    mine = (lambda sec: True) if chapters is None else (lambda sec: chapter_of(sec) in chapters)
    lines = fx_review.line_index()
    pos = {(l['section'], l['scenario_id']): l for l in lines}
    by_key = {(l['section'], l['key']): l['scenario_id'] for l in lines}
    out = {}
    for n, (sec, ka, kb, extra, why) in enumerate(EPISODES):
        if not mine(sec):
            continue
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
    for sec, k, why, *bg in NOT_FOG:
        if not mine(sec):
            continue
        i = by_key[(sec, k)]
        l = pos[(sec, i)]
        out[l['key']] = {'section': sec, 'scenario_id': i, 'fog': False, 'bg': bg[0] if bg else None, 'onset': False, 'episode': None,
                         'had_label': 'fog' in l['effect'], 'reason': why}
    reviewed = json.load(open(REVIEW, encoding='utf-8'))['lines'] if os.path.exists(REVIEW) else {}
    for k, v in reviewed.items():
        if not mine(v['section']) or v['fog'] or k in out:
            continue
        i = by_key.get((v['section'], k))
        if i is None:
            print('fog_review: no line', v['section'], k, '(a rebuild moved it?)')
            continue
        out[k] = {'section': v['section'], 'scenario_id': i, 'fog': False, 'bg': BLACK, 'onset': False, 'episode': None,
                  'had_label': 'fog' in pos[(v['section'], i)]['effect'], 'reason': v['reason'], 'by': 'fog_review.json'}
    if chapters is not None and os.path.exists(OUT):          # the other chapters' entries, as they were
        kept = {k: v for k, v in json.load(open(OUT, encoding='utf-8'))['lines'].items() if not mine(v['section'])}
        print('kept', len(kept), 'entries of other chapters')
        out = {**kept, **out}
    json.dump({'meta': {'script': 'analysis/scripts/fog_episodes.py', 'effect': 'adv_ef_black_fog:a',
                        'reviews': ['archive/detect/fx_level_review.json', 'archive/detect/fx_foglabel_review.json'],
                        'note': 'keyed by line key; reviewed by the model on contact sheets (candidates)'}, 'lines': out},
              open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    on = [v for v in out.values() if v['fog']]
    print('wrote', OUT, len(on), 'fog lines in', len(EPISODES), 'episodes;', sum(not v['had_label'] for v in on),
          'gain the label;', sum(1 for v in out.values() if not v['fog'] and v['had_label']), 'lose it')


if __name__ == '__main__':
    main()
