# The second pass over chapters 1-5 (2026-12-01)

Follows `ch5-manual-pass.md`: its open items, and faults no report listed that turned up while looking for them.
Backups: `archive/backup/ch5_fix_20261201_1720` (before the override and hidden-line writes),
`archive/backup/ch5_apply_20261201_2021` (published data before the apply).

## State

Applied, relocked and committed. Two applies give identical files; `check_structure.py` has 0 hard errors in chapters
0 and 3-5 (chapter 1's 2 and chapter 2's 1 are older: the diff moves no link there); every changed field against the
backup is an override of this pass, a tint, a link to one of the five new bubbles, three matcher motions on hand-added
lines, or one background a new neighbour changed back (5214:49794). Not tested in the viewer.

## What changed

| Item | What | Where |
| --- | --- | --- |
| Sepia / negative screens | 421 lines (chapter 2: 56 sepia, 8 negative; 3: 3; 4: 99; 5: 235 sepia, 20 negative; chapter 1 none) plus 5043:81 and 5114:58023 by override. New detector and apply rule; the viewer grades the scene as the client does | `detect_tint.py` -> `tint.json`, `apply_detections.py` `apply_tint`, `viewer/src/stage.js` `setProfile`, `commands.js` `profileOf`, `player.js` |
| Narration that kept a speaker | 197 lines in chapters 1-4 (4, 55, 6, 132), 35 in chapter 5 | overrides `narr-speaker`, `ch5-fix` |
| Carried-over backgrounds | 216 fields in chapters 1-4 (8, 17, 6, 185; 4061:20 also gets the white whale's card), 93 in chapter 5, 4 on inserted bubbles; each checked on a frame against the art | overrides `bg-carried`, `ch5-fix`, `ch5-fix2` |
| Item cards | `command` and `se` overrides in chapter 5; found by the card's picture and the cue's waveform. 5041:156's card belonged to 158 | overrides `ch5-fix` |
| 5033:24's red burst | `adv_ef_attack_01`, frame for frame | override `ch5-fix` |
| Voices | 5013:157 (wilhelm 010521), 5212:81819 (villagers 010443), the new 5114 bubble (petelgeuse 010747) | overrides `ch5-fix`, `ch5-fix2` |
| Missed bubbles | 5 dash and cry bubbles: 5114 (st_7Vzk1OX5Wck 899.4), 5042 (st_4pYcMUl_hPI 773.2, 1104.9, 1203.8), 5012 (st_ptb-VYygNvY 1352.4) | `hidden_lines.json`, status `by hand` |
| Possessed Subaru | 4042's cave and 2513:125 are `subaru01` with tear and hollow-eye motions (28 lines; replaces 8 earlier `subaru_petelgeuse01` overrides of chapter 4's pass), not the model with the blood: the "For the other chapters" guess in `ch5-manual-pass.md` was wrong | overrides `cave-subaru` |
| Matchers on hand-added lines | 14 lines of chapter 5 never scored | `match_new_lines.py --chapters 5` |

## Text of the added lines

`verify_text.py run --keys` on the 278 inserted lines of chapter 5 (`text_verify_ch5_added.json`): it cannot check 209
(no OCR unit: the comparator needs one for its timing), 35 it saw no text on, 17 verified, 15 unresolved and 2
"corrected". The 17 listed were read on their frames: all published texts stand, and both corrections were wrong. So
the 209 rest on the hidden-line reader's own comparison or on the frame they were typed from. Nothing was changed.

## Sepia: what the first rules got wrong

The full scan of chapters 1-5 (about 35 minutes a chapter) gave 469 lines. Frame sheets of every run in chapters 1-4
showed false hits: all 7 of chapter 1's, about 30 in chapter 3's prison, and a few elsewhere. Causes and rule changes:

- Dim warm rooms and black screens pass the sepia share (0.985+) although a plain background fits better. The share now
  counts only when the plain error is 25 or more, or sepia beats it by 4.5.
- Samples ran past the line into the next one. They now stop before the next line start in the recording, and the first
  sample plus at least half of them must agree.
- The matcher's cache was shared between recording kinds (a crash when one process went from straightbet to phone
  captures). Keyed by the reference set now.

`detect_tint.py <chapters> --recheck` reads again only the listed lines and their neighbours (about 6 minutes for
chapters 1-5). It does not find a tint on a new line far from any listed one: the new 5114 bubble is negative and went
in by hand.

Real hits seen on frames: the Arlam village flashbacks (2062, 2512-2517), the clairvoyance negative (2041, 2912:19),
the anime stills shown in sepia (2032:45, 2064:24-26), Wilhelm's past (4092, 4102), the royal selection recollections
(4031, 4033, 4081, 4112), 3032:62 (bg157c's blue stone shows brown), chapter 5's runs.

## Not done

- **Viewer test of chapter 5 in play mode**: left out at the user's request. The colour profiles were seen working on
  one scene in the developer view (`window.viewer.stage.setProfile`), not on applied lines.
- Item-card and missed-bubble scans of chapters 1-4 (long runs; not asked for).
- `check_backgrounds.py` over whole chapters. The earlier "far" candidate sheets of chapters 1-3 and a few chapter 5
  hits (5013:95, 5031:58, 5032:13, 5312:134-200) were not looked at. Its `--inserted` mode was run on chapter 5
  only (11 candidates, all right but the next item).
- 5033:17121 and 67174: a blue-white glittering screen behind Julius, published as the plain bg102a. No background
  or profile matches; probably an effect that is not in the data.
- The whole-recording bubble finder for chapter 5 never ran to the end, so more unlisted bubbles may exist.
- The white fog vignette over the white whale scenes and the village-road lines (5021) is not in the data.
- `advs_rem_005party_010453` plays nowhere because the clip is silent.
- The detection files modified by earlier lane runs (mostly chapters 0-3) stay uncommitted; only the ones this pass
  wrote or the apply needs for its changes went in.
