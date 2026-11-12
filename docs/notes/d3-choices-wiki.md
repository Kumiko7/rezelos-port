# D3: reconcile our choices with the wiki list (overlay applied, see "Applied")

Inputs: `archive/external/choices_ch1.json` (182 wiki choices), `archive/rebuild/annotated/` (275 lines with 2+ branches, 256 of them with `_src.choice`), `archive/detect/points.json`, `faces.json`, `archive/ocr_raw`, the recordings. No fetch, no GPU, no model OCR; jobs ran with 3 processes. Nothing in `archive/scenario`, `archive/rebuild`, the other `archive/detect/*.json`, `apply_detections.py` or `minor_choices.py` was changed.

Outputs: `analysis/scripts/reconcile_choices.py` (matching, classes, overlay), `detect_arrows.py` (new detector, below), `check_route_conditions.py`, `choice_sheet.py` (contact sheets), overlay `archive/detect/choices_wiki.json` (171 choices, 342 options, keyed `video@t` of the line's `_src`), sheets in `archive/detect/choices_wiki_sheets/`.

Re-run: `detect_arrows.py <requests> <out>` (requests from `reconcile_choices.py --requests`), then `reconcile_choices.py --arrows <out>`, then `check_route_conditions.py archive/detect/choices_wiki.json`.

## 1. Mapping and matching

Wiki episode to our section, from the video titles in `archive/sb_sections.json`, then confirmed by label votes (every wiki choice of an episode matched lines of that section only):

| Wiki | Section | Wiki | Section | Wiki | Section |
| --- | --- | --- | --- | --- | --- |
| 1 | 1001 | 7前 | 1021 | ヴィルヘルム7 / 10 | 1026 / 1046 |
| 2 | 1014 | 7後 | 1029 | ラム7 / 10 | 1028 / 1048 |
| 3 | 1019 | 8 | 1003 | ユリウス7 / 10 | 1025 / 1045 |
| 4 | 1010 | 9 | 1004 | ミミ7前 / 7後 / 10 | 1027 / 1024 / 1047 |
| 5 | 1009 | 10 | 1041 | 11 / 12 / 13 | 1042 / 1043 / 1049 |
| 6 | 1002 | | | | |

Sections 1005-1007 (IF Felt), 1011-1013 (IF Otto), 1015-1018, 1020 (IF Crusch) have no wiki pages in the extract. Matching: label pair similarity (difflib, punctuation and lock digits ignored), either orientation, one-to-one, threshold 0.62, inside the episode's section. 4 matches had equal-score rivals (identical choices of another route play in the same section: 1002/206 vs 308 and 549, 1002/295 vs 533, 1002/311 vs 552, 1009/35 vs 108); the earliest line won, the others are listed as duplicates.

| | Count |
| --- | --- |
| wiki choices | 182 |
| matched | 171 (169 by labels, 1004/37 whose two labels are fused into one string, 1048/210 paired by elimination: its labels are empty in ours and the wiki supplies `サテラ(？)に / ラムに`) |
| 10 matched pairs are in the other left/right order than the wiki | 1019/83, 1010/15, 1010/196, 1009/9, 1002/311, 1029/33, 1029/61, 1004/31, 33, 35 |
| **wiki-only** | 11 |
| **ours-only** (of 275 lines) | 104 |

Wiki-only (missed or not recorded): 3 徽章を探しに 3 路上へ/酒場へ; 4 ハーフエルフ 3 現場が大事/他人に頼る; 9 エルザへの対処法 6 あの子を探す/同じ道をたどる (our 1004/37 is this choice with fused labels and was matched, so only the labels are wrong; the first two are route choices without `_src.choice` labels); 9 正義の騎士参上 1 乗っかる/安心する (1004/62 is choice 2 only); ヴィルヘルム7 交渉 1-3 話を急ぐ/ツッコむ, 穏便にいく/脅迫もアリ, 自分の財布/連れの財布 (not found in any of our lines, a real gap in 1026 or 1019); the single-option 君の名前は？ prompts of 13, ヴィルヘルム10, ラム10, ユリウス10, ミミ10 (one branch, not choices in our data); ラム10 君の名前は.

Ours-only: 36 in the IF sections with no wiki page; 15 forks with no labels (the 19 empty-label lines of `d1-build-fixes.md` minus the 4 recovered or matched); 5 duplicates of a matched choice in another route play (1002/308, 533, 549, 552; 1009/108); 48 lines in covered sections without a counterpart (1002: 20, 1004: 18 and 1029: 10 are the other routes' versions, whose wiki pages were not extracted; 1001/3 探索する/聞き込みする; 1001/19 is the tutorial gacha popup, a false choice; 1003/65; 1004/492 `A` is garbage). They are not evidence that those choices are false: the wiki extract has no pages for them. Full lists: `reconcile_choices.py --report` (`wiki_only`, `ours_only`).

## 2. Differences (342 matched options)

Gains (ours = `gain_points` in the annotated copy):

| Class | Options |
| --- | --- |
| agree, nonzero | 92 |
| agree, both zero (route choices, 足止め etc.) | 17 |
| points missing in ours (ours all zero, wiki nonzero) | 197 |
| ours is part of the wiki's value (the wiki adds a penalty or a second stat) | 13 |
| conflicting (both nonzero, different) | 9 |
| wiki ambiguous (null, one stat line for two options) | 14 |
| left/right gain swap (our gains equal the wiki's for the other option) | 0 |

Labels: 324 identical; 15 OCR misreads (小猫を見て, 屈理屈をこねる, 聖金背の価値, 誹り返す, 不前実だ, カづけられる, 引き止める vs 引き留める, 前半に答える, 種の災害, インバクトで, 感期, エリスに, 俺以タ, plus one fused); 2 empty (1048/210); 1 other (1004/33 `時間がない` vs `時間の確認`, a fused-label route line). Of the 15 misreads, 12 wiki spellings occur verbatim in raw OCR readings at the buttons' height in a sighting of the line (`apply_label=true`, hits 1 to 42 per option: 屁理屈, 聖金貨, 謝り返す, 一種の災害, インパクト, 感謝, フェリス, 俺以外, 力づけられる, サテラ(？)に, ラムに, 同じ道をたどる); the first pick of `pick_labels` was a wrong reading. 子猫を見て, 引き留める (vs 引き止める, a spelling variant), 不誠実だ, 前半に応える are not in any raw reading: `wiki_only_unverified`. Check of 不誠実だ and 力づけられる on the frame: 1004/62 sheet below.

Order: our branch order is not always the screen order. In 4 lines the OCR of the buttons says so (1002/250, 1004/31, 1010/196, 1029/33), so the face icon lists are indexed by screen side here. The wiki's order was only ever used to pair by label; no line needed its gains moved.

## 3. Evidence

### 3.1 Face icons: no evidence

The client rule (largest |value|, ties to the lowest index, zero or negative = down) was applied to every wiki value and compared with `_src.choice.faces`. 132 options have a detected face (210 have none). They agree on 35 (27%). Shuffling the wiki faces over the same options gives 34.3 on average (max 50 in 2000 shuffles): the detector carries no information about these options. Among 38 options whose gain the points bar confirmed exactly, the detected face is right on 8. Per face, precision against bar-confirmed options: int_up 5 of 21, nori_up 4 of 14, charm_up 0 of 8, courage_up 1 of 1. `FACE_PRECISION=0.7`, `FACE_MIN_N=5` select the faces allowed to confirm: none qualifies, so **`confirmed_by_face_icon` is 0**. This agrees with findings ("not reliable"); it is not a defect of the wiki. An alignment error was excluded (comparing with the other option's face gives 27, also chance).

### 3.2 New detector: the bar's direction arrows (`detect_arrows.py`)

While a choice is open the points bar shows, for the option under the slider (and the taken option during the hold after it), a teal up arrow over every stat the option raises and a purple down arrow over every stat it lowers (`adv_point_ui_entry_arrow_up/down`); a 2-point loss on a stat standing at 0 still shows its arrow, which the numbers cannot. Pattern per frame over [知力, 勇気, ノリ, 魅力] of u/d/-, from colour (hue teal 75-100, purple 125-150, S>110, V>150, at least 250 px in a 48 px column), every 0.2 s from the line's first frame to the next choice (at most 20 s), in every sighting. A pattern counts at 2+ frames of a sighting. Sanity: 37,563 frames, 0 with an up and a down arrow on one stat; histogram: 433 sightings with no arrow, then `--u-` 133, `-u--` 66, `---u` 61, `u---` 53, `-uu-` 52 and so on down to 2-4 each (single arrows of every stat, doubles, and `d` patterns in 25 kinds). Hand check on 1014 (呼び止める `-u--`, 期待する `--ud`: ノリ up, 魅力 down) agrees with the wiki's [0,10,0,0] and [0,0,10,-2] (`missing_1014_3_yobitomeru.png`).

It carries signs only, not magnitudes. Tests on the 301 options with a nonzero wiki value:
- the option's wiki sign pattern is seen at its choice: 297 of 301 testable (the arrows were read at 304 options; 31 had a zero wiki value);
- chance level, the same test against the arrows of another choice: 52 of 301 (17%);
- attribution: for sightings that took one option (by `next`), the dominant pattern equals the wiki's pattern for that option in 287 of 300 (96%).

This confirms the wiki's signs, including every −2/−5: of the 60 applied options with a negative component all show the down arrow.

### 3.3 Reward from the bar (existing `points.json`)

`reconcile_choices.py` also reads `points.json` over a wider window than `apply_rewards` (40 s before, 45 s after; stable change; floor at 0). 108 options match their wiki value exactly (92 equal ours already plus 16 recovered); 6 had no reading. These are the only options with magnitudes verified (`magnitude_verified`). The bar floors at 0: the 13 options whose ours is only part of the wiki's value are all of that kind (呼び止める side: 期待する ours [0,0,10,0], wiki [0,0,10,−2]; the −2 cannot show in a bar at 0).

### 3.4 Status per option

| Status | Options |
| --- | --- |
| `confirmed_by_frame` | 296 (108 by bar change, 188 by arrow signs) |
| `confirmed_by_face_icon` | 0 |
| `conflict` | 8 |
| `wiki_only_unverified` | 38 (17 zero route options, 14 ambiguous, 7 with no usable frame) |
| `apply=true` | 204 (confirmed and different from ours); 12 more `apply_label=true` |

Of the 204, magnitude is confirmed for 16; for the rest the frame confirms which stats go up or down, and the numbers are the wiki's. A reviewer who wants magnitudes only should apply `magnitude_verified`. Ambiguous wiki entries stay unverified; the arrows show which stats the two options raise (1046/16: 知力 and 勇気, one each; 1046/96: ノリ, 魅力; 1046/131: ノリ, 勇気; 1045/87: ノリ, 魅力; 1043/17: 知力, ノリ; 1003/59: 知力, ノリ; 1003/69: ノリ, 魅力) so each page's single stat line is consistent with one stat per option, not both on one option; which option has which stat is not read (`arrows_taken` holds it for some).

### 3.5 Conflicts (8) and where the wiki is contradicted

| Line | Option | Wiki | Ours | Arrows |
| --- | --- | --- | --- | --- |
| 1002/206 | もったいつける | [0,0,8,6] | [10,0,0,10] | `--uu` never seen; `u--u` and `u-u-` seen: ours' patterns |
| 1002/206 | プライドを煽る | [10,0,0,5] | [10,0,10,0] | attributed `u-u-`, the wiki's `u--u` belongs to the other option |
| 1004/49 | 大声を出す | [4,0,2,0] | [0,20,0,0] | `-u--` and `-uu-` only: wiki's `u-u-` absent |
| 1004/62 | 力づけられる | [0,4,4,0] | none | attributed `-u--` (wiki `-uu-`) |
| 1004/287 | 守りたい | [0,5,0,0] | [0,-10,0,5] | `-u-u` seen, `-u--` absent |
| 1026/32 | 公正さを求める | [0,0,5,0] | none | `--uu` seen, `--u-` absent |
| 1024/11 | 恩返し | [0,0,30,10] | none | `--u-` seen, `--uu` absent |
| 1001/108 | 正直に認める | [0,10,0,0] | none | arrows disagree (prologue, noisy) |

In 6 of these the wiki value looks wrong for that option (the episodes 6, 9 and the 7 variants share these labels with other values). Look at `conflict_*.png`. 5 more options where ours had a nonzero value contradicting the wiki are resolved for the wiki by the arrows (the stored reward is a reload artefact: 1014/65 ours [−10,−10,3,5], 1021/41 ours ノリ −20, 1003/16 ours 勇気 −40, 1004/244, 1027/67). 1021/41 on the frame: 不誠実だ shows a teal arrow and a "15" under 勇気 (10 to 25), matching the wiki's [0,15,0,0]; 欲張りだ's ノリ +15 arrow (wiki) rather than ours −20.

Other contradictions of the wiki:
- Wiki 8 またもチンピラと 2 and 7後 最悪の失言 3 call 助けを願う and 理由は言わない unimplemented/unselectable. The recordings take 助けを願う (1003/32 → 51, IF Crusch sections 1015-1020 exist) and the straightbet videos record IF Felt sections 1005-1007. 1029/33 does show 理由は言わない locked in the 06 recording.
- The wiki's value for プライドを煽る / もったいつける (ep6) and the ep6 and ep9 values behind the conflicts are probably other versions of the pages (comments dispute some per the s0 note).

## 4. Samples looked at (my reading is a candidate; the arrows and the bar are the evidence)

Sheets, panel at 0.5x, offsets 0.5 s to 10 s from the line: all in `C:\Projects\rezelos\archive\detect\choices_wiki_sheets\`.
- points missing: `missing_1014_3_yobitomeru.png` (viewed: 勇気 0 to 10 after 呼び止める; arrows ノリ up and 魅力 down while 期待する is selected).
- ours part of the wiki's value (−2): `partial_minus2_1014_21.png`, `_1009_12.png`, `_1042_8.png` (generated, arrow detector agrees; not viewed).
- conflict: `conflict_1021_41.png` (viewed, above), `conflict_1003_16.png`, `_1004_49.png`, `_1002_206.png`, `_1024_11.png` (not viewed).
- order swapped: `order_swapped_1010_196.png`, `_1029_61.png` (not viewed).
- label: `label_recovery_1048_210.png`, `label_misread_1004_62.png` (not viewed).
- locked: `locked_1041_51_first_sighting.png`, `locked_1041_51.png`, `locked_1041_51_bar_before.png` (viewed), `locked_1029_33.png` (not viewed).

## 5. Route conditions and locked options

`check_route_conditions.py`. The bar starts at 0 in every section (first reading of all 12 sections of the recordings 01 to 08 is [0,0,0,0]), so the threshold is tested against the largest sum along a path from the section's first line to the choice.

- IF Otto, ep10, 魅力 >= 40 for 引き留める: largest 魅力 reachable before 1041/51: 5 from our stored gains, 28 from the wiki's values, 30 along any path of our graph; summing every wiki value of the episode before the choice gives 35. **The threshold is not reachable from the gains** in either data set. Frames: in the first sighting (`locked_1041_51_first_sighting.png`, sb_IP058TxVCCQ 254.7 s) the bar reads 知力 10, 勇気 18, ノリ 30, 魅力 0 and 引き止める carries the lock; in the second (268.8 s) the bar reads 12, 16, 15 and **385** and the option is taken ("IFルート：オットーへ移行"). So the lock is real and gated by 魅力, but 385 is no sum of choices: the recording's player reached it some other way (account points, a challenge, edited state). Whether the game compares the section's running bar or a larger counter is open; the pages' "40" does not follow from the sum of the gains.
- Locked options in our data: only 2 (`_src.choice.locked`): 1041/51 引き止める (matches wiki 遭遇 4 引き留める, whose page gives the 魅力 40 condition under 足止め) and 1029/33 理由は言わない (matches wiki 7後 最悪の失言 3: IF Felt, a key, not a stat). Both agree with the wiki. A defect for D1: in 1029/33 the locked branch 0 points to line 34, the line the unlocked option's sightings reach (06 @673 and sb @191), and branch 1 points to 105; a locked option cannot be taken in a recording, so its target is a guess.
- Not testable here: IF Reinhard (ch2, ノリ 75), IF 監獄王 (new chapter, 勇気 15, 110), IF Crusch and IF Felt (keys), the 本編別Ver routes (keys). The largest per-section totals are in the `check_route_conditions.py` output (e.g. 1003: [80,120,80,40], 1041: [30,20,65,40] with the wiki's values).

## 6. How to apply (done, see Applied)

1. `minor_choices.py` (or a new step after `apply_detections.py` rewards): read `archive/detect/choices_wiki.json`; for each entry find the line by `(video, t)` in `_src`, for each option with `apply: true` set `branch_list[index]['gain_points'] = gain_points`. Branch `index` is the branch of our line (screen order may differ from it in the 4 lines named above; labels pair them, so index is already ours).
2. For `apply_label: true` options write the wiki label into `msg_quote_subject` (and `_src.choice.labels[index]`), or add `{first-sighting video@t: [labels]}` to `analysis/overrides/choice_labels.json`, which `override_labels` already applies (same length, one character off or ratio 80; for 引き止める/引き留める and empty labels it needs the ratio rule loosened or the direct write).
3. `apply_faces` should derive the face from the applied gains with the client rule (`face_of` in `reconcile_choices.py`) for the options the overlay covers, since the detected face has no information.
4. Entries with status `conflict` or `wiki_only_unverified` stay as they are. The 1004/37 and 1048/210 entries (`label_fused`, `label_by_elimination`) are for the labels only.
Idempotent: the overlay replaces values, so re-applying changes nothing.

Not done: reply texts of the 53 options without a reply (the wiki has none), the 7 garbage labels outside the matched lines (1001/19, 1004/492, 1007/76), the wiki-only choices (need recordings), magnitudes of the arrow-confirmed options, the frames of the unviewed sheets.

## Applied (2026-11-12)

Backups first: `archive/backup/d3_before_wiki/` (annotated, scenario, the old `apply_detections.py`, `check_detect.py`, `player.js`, `faces.json`, the overlay).

Changes:
- `apply_detections.py`: new `apply_wiki` (reads `archive/detect/choices_wiki.json`; `apply` sets `gain_points`, `apply_label` sets `msg_quote_subject` and `_src.choice.labels`; skipped where `arrows_check` is `absent` or `attribution_disagrees`, stale where the line no longer holds the overlay's "ours"; provenance in `_src.wiki_choice[index]`: source URL, status, evidence, magnitude_verified, ours_gain_points/ours_label), and `apply_faces` now derives `_src.choice.faces` from `gain_points` by the client rule. `faces.json` is no longer read (still on disk). The apply is idempotent (second run, 0 differences).
- `viewer/src/player.js` `faceOf`: client rule (>= 1 up else down, all zero is `int_down`, no gain `int_up`), no fallback to detected faces. The published scenario stores no face; the viewer derives it.
- `archive/detect/arrows.json`: the `detect_arrows.py` output (keyed `video@t` of the line, per sighting), checked by `check_detect.py --arrows`: 37,563 frames, 0 with up and down on one stat, 403 of 433 sightings with an arrow, histogram of patterns printed.
- `analysis/scripts/diff_fields.py`: key-matched field diff.
- `transplant_metadata.py` restores only METADATA fields and detection fields of `_src`; branches are not among them, so it does not undo the choice changes. Needed because a re-run of `apply_detections.py` changes `bg_music` on 3 lines and `command` on 1 (not related to choices); it put them back.

Key-matched before/after, annotated (6,452 lines, none missing) and published scenario (60,759 lines):

| Field | annotated | scenario |
| --- | --- | --- |
| `branch_list.gain_points` | 204 | 204 |
| `branch_list.msg_quote_subject` | 12 | 12 |
| `_src.choice.faces` (derived) | 252 | not stored |
| `_src.choice.labels` | 8 | not stored |
| `_src.wiki_choice` (new provenance) | 134 lines | not stored |
| every other field | 0 | 0 |

Checks: `check_structure.py archive/scenario` hard errors 2 (+2 known missing scenes); c4 empty label 36 to 34 (not attributed per line), c4 garbage 7 to 6; no other column moved. `viewer/tools/build_data.py` ran. `node viewer/tools/run.mjs compare 1014:10-24` (lines 12 and 21 are changed choices) ran headless: text 13/14, speaker 14/14, timing 13/13, scene 11/15, bubble 14/15; the choice faces are not part of that comparison, so the face change is checked by the data diff only, not against frames.

Left as it was, for review: the 8 conflicts (table in 3.5), 38 unverified options (17 zero route options, 14 ambiguous, 7 without a usable frame), the 1048/210 and 1004/37 pairing by elimination or fusion (labels only: 1048/210 gets `サテラ(？)に / ラムに` but no gains and no `_src.choice` record, because its labels were never read as a choice), and the `_01`/`_03` icon suffixes.
