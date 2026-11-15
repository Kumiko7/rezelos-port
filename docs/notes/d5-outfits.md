# D5: outfits per scene, empty screens, and the end of transplant_metadata (2026-11-15)

## Why

The baseline triage (`v-baseline-triage.md`) found Subaru shown in his jacket where the straightbet recordings show the
butler suit (sections 1015–1020), and characters left on screen where the recording shows nobody. Both turned out to be
apply rules, not the detector:

- **Outfit tie rule.** `cards.json` already read `subaru_butler01` on those lines (1016/29: butler01 0.834, butler02
  0.833). `apply_detections.py` treated a near-tie between two outfits by keeping *the cast's id* (subaru01, from the server
  data) even though it was neither of the two tied outfits. `transplant_metadata.py` then restored the older published
  values on top.
- **Empty screens.** An empty reading (`card: null`, confident) only set `_src.card`; the cast stayed, although the client
  hides every character when `character` is empty (`View.ShowLive2D`, client-spec §3).

## Outfits are decided per scene

A character keeps one outfit through a scene. `apply_detections.py` now collects, per (scene, family), the outfit of every
confident card reading and applies the scene's vote to every line of that scene that lists the family:

- decisive when one outfit group holds `OUTFIT_SHARE` = 75% of at least `OUTFIT_VOTES` = 4 votes; otherwise the data's
  outfit stays;
- **look-alike groups** (`outfit_groups`): outfits within `OUTFIT_TIE` of each other on at least `TIE_GROUP` = 15% of the
  lines where either wins, joined transitively, are one group. The detector cannot tell them apart. Measured tie ratios:
  subaru_butler01/02 0.89, emilia01/02 0.81, emilia01/nemaki03 0.18, nemaki01/pink01 0.49, felt01/felt_beast01 0.37;
  separable pairs tie rarely (subaru01/tshirt01 0.08). Groups found: Emilia's five outfits, Subaru's gown/prison/robe/shirt,
  butler01/02, felt01/beast01, ram01/winter02, shion01/previous01, kan01/prison01, wilhelm_weapon01/02, crusch armor/nemaki;
- in a decided group the cast's id stays when it is a member; otherwise the base model `<family>01` if it is a member, else
  the most-voted member;
- motions are detected on one outfit's model and renamed to the line's final outfit (`motion_for`: same `act_*` name on the
  other model, empty if it has none).

Why per scene: Subaru's votes are clean per scene (butler scenes vote butler on nearly every line, T-shirt scenes T-shirt),
Emilia's scatter within a scene (one scene: emilia02 9, emilia01 8, nemaki03 4). Applying the per-line best of a tie, the
first fix tried, put Emilia in her nightgown in street scenes: 6 of 6 sampled frames showed emilia01.

## Checks by eye (frames at t + 1.0 s; my reading, a candidate)

Only tiles where the changed character is on screen count. Sheets: scratchpad `d5/outfits.jpg`, `changes1.jpg`, `changes2.jpg`.

| Change | Right / judged |
| --- | --- |
| subaru01 → butler01/02 | 11 / 11 |
| subaru01 ↔ tshirt01 | 3 / 3 |
| subaru01 → gown01 (robe) | 2 / 2 |
| ram_hood01 / ram_nemaki01 → ram01 (maid) | 6 / 6 |
| ferris01 → ferris_dress01 | consistent: every frame with Ferris shows the dress; ferris01 never wins a reading (0 of 138) |
| julius jersey / mantle | 4 / 6 |
| Emilia (after grouping) | no change except emilia_hood01 → emilia01 (8 lines, not seen on screen) |
| elsa01 → elsa_nomantle01 (75), wilhelm01 → weapon02 (8) | not seen on screen in the samples: unverified |

Applied counts (first run from the published state): butler01 371, tshirt01 127, ferris_dress01 94, elsa_nomantle01 75,
butler02 39, subaru_shirt01 28, julius_jersey01 25, subaru_prison02 23, wilhelm_weapon02 8, emilia_hood01 → emilia01 8,
and 30 smaller ones. 799 `character` fields changed in all.

## Empty screens

`check_empty_settled.py` (new) takes every confident empty reading (`card_score >= 0.9` or `>= 0.15` ahead of the best
character) and compares the grey card region at the reading's moment (t + 1.0 s) with a later frame of the same line
(0.7 of the way to the next line, at least 1.5 s in). Correlation histogram over 501 readings: 254 at 1.0, 48 at 0.9, the
rest spread from -0.2 to 0.8: bimodal. Settled = corr >= 0.9 and the later frame at least 0.2 s after the first: 216.
`archive/detect/empty_settled.json`.

A settled empty reading clears the line's `character` and `motion` (`_src.empty_settled`, `data_character` keeps the old
value): 98 lines. 12 of 12 sampled show an empty screen in both frames (`d5/empty_settled.jpg`). Of an unfiltered sample of
21 empty readings, about 9 were frames in the card-switch hold (dim, blurred), which the settled test exists to exclude.
Narration alone does not mean an empty screen: in the server data 65% of narration lines list characters.

## transplant_metadata.py is retired

After these rules, one `apply_detections.py` run from the published state gives the result and a second run changes nothing
(checked with `diff_fields.py`; two order bugs found on the way: motions were tested against the pre-vote outfit, and an
empty `motion_for` result matched an empty slot). The other differences from the old published values are overlay outputs
the transplant used to hide: music now reaching three merged reload lines (1029/33, 1029/150, 1049/3) and `stopbgm` on the
1004/31 route choice.

Backup: `archive/backup/d5_before_outfits/`. `check_structure.py`: hard errors 2 (+2 known missing scenes). `check_detect.py` passes.

## Measured (viewer against the recordings, `compare_<s>_d5.json`)

Scene check, lines passing / mean. Measured after the outfit rule, before the empty-screen rule (98 lines, not yet compared).

| Section | Reference | Before (2026-11-13) | After outfits |
| --- | --- | --- | --- |
| 1016 | straightbet | 12/79, 0.47 | 30/79, 0.63 |
| 1017 | straightbet | 32/89, 0.64 | 55/89, 0.72 |
| 1015 | straightbet | 50/172, 0.56 | 56/172, 0.60 |
| 1003 | straightbet | 12/50, 0.60 | 11/50, 0.59 |
| 1025 | くりあ | 140/156, 0.81 | 133/156, 0.81 |
| 1019 | くりあ | 142/147, 0.84 | 140/147, 0.83 |

The くりあ dips are threshold noise: of the 9 lines that flipped from pass to warn in 1025 and 1019, 4 had no data change
(1019/61, 62, 1025/103, 141, a few hundredths around 0.7), and 4 are Felt lines in 1025 whose off-screen Subaru became
subaru_tshirt01 (0.71 -> 0.68, Felt correctly on screen). 1003 had 5 lines improve and 2 drop.

## Open

- Elsa's mantle and Wilhelm's sword variant are applied but were not seen on screen in the samples.
- Felt's cloak (felt_beast01) is in a look-alike group with felt01, so it is never applied; the triage saw one line.
- The framing fitter (`run.mjs framing`, `framing_fit.js`) hung in its first test before writing anything; not debugged.
