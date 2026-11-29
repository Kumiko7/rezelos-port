# Chapter 4: the manual steps of X4, the effect review, and the lock (2026-11-29)

The checklist in `x4-chapter-pipeline.md` ("What stays manual, per chapter"), steps 1-6, on chapter 4 (第3章前編
失墜と迷走の王都, 38 sections) after its lane finished; then step 7's effect items (quakes, flashes, white sweeps,
sounds), decided here on the sheets. Chapter 4 is locked: `LOCKED` in
`apply_detections.py` covers `ch00[0-4]` (143 sections). Backup: `archive/backup/ch4_manual_20261129_1732` (annotated,
scenario, `lines.json`, the lock, and the review overlays before step 7).

| Step | Before | After |
| --- | --- | --- |
| 1 Report | gaps 15, progression 1, hard errors 3 (two replay copies, 4061's missing scene) | gaps 0 (4 route ends), progression 0, hard errors 1 (4061 scene 10, open) |
| 2 Links, wrong lines | - | 11 links, 4 false forks dropped, 4 lost lines inserted, 6 lines removed, 2 replayed choices, 25 unmatched cards, 1 dash line placed, 25 story clips placed |
| 3 Choices (wiki) | - | no wiki list: Gamerch has no 第3章前編 pages (its chapter indexes stop at 新章1, last updated 2020-10) |
| 4 Fog | 7 labels undecided | 7 black screens (`NOT_FOG`), 0 fog episodes |
| 5 Locks | key 108301 locked nothing | 4012:329's IF option carries 108301 |
| 6 Lock | - | applied twice (identical), structure, field diff, relocked |
| 7 Effects | 154 quakes, 22 white sweeps, 4 flashes, 3 sounds | 0 quakes (4071 #4 and 14 later events decided, below), 3 sounds left |

## Step 2: dead ends, lost lines, junk lines

Each entry's reason has the recording and the times; tag `ch4-manual`.

- **Twins** (A's last line repeats a line on B's path): 4012:288 -> 297, 4012:358 -> 364, 4013:9 -> 18, 4062:46 -> 51,
  4082:22 -> 25.
- **Parallel replies** (inferred: the recorder reloads the choice): 4012:66 -> 67 (both options end scene 40 on
  「エミリアたん……」), 4012:109 -> 114, 4012:193 -> 200, 4024:41 -> 51 (the sand option; the other goes through the duel's
  battle to the guard's report), 4041:28 -> 30.
- **The recording plays straight on**: 4032:274 -> 147 (the second path of scene 40 ends on 「ベー！」, then scene 50's card).
- **Readings the build merged into an earlier copy**, which left a false fork and lost the line at its own time: Wilhelm's
  second 「そろそろ、終わりにいたしますかな？」 (4031, 115 s; the fork 4 -> 22), Ram's 「ラムに、妹なんて、いないわ」 (4062,
  383.8 s; the fork 67 -> 91), the crowd's chant twice more (4211, 334.2 and 340.3 s; the forks 73 -> 82, 83). Inserted,
  with the forks dropped. `insert` takes an optional `to` now (the line the new one leads to): a `links` entry could not
  name the inserted line, because its sighting is also the merged copy's.
- **Replayed choices** (both options of the first showing led to the first option's line): 4012:6 (恥ずかしい / 超嬉しい; 12
  is the twin of 19) and 4052:84 (舐める / 迷う; 100 is the twin of 116). `choices` overrides, the twin links, the replay
  copies 4012:13 and 4052:101 removed. These were the two `c3a_replay` hard errors.
- **Not lines**: 4024:50 (a skill name on the duel's battle screen, speaker 「X.0」), 4032:146 (the flow chart screen,
  「クルシュとの対話」 under 「Complete」), 4512:126-127 (a battle callout read twice, speaker 「X25」). Removed.
- **Junk speakers on narration** (a rule, `clean_speakers` in the apply): the reader takes the points bar or the speed
  badge above a narration box for a name tab (「0000000」 ×7, 「431」, 「KAL」, 「X.5」, 「白鯨2」, ...; every frame checked
  shows no tab). A name mostly not Japanese, or ending in an ASCII digit, is cleared; the read name stays in
  `_src.data_speaker`. 17 lines in chapter 4, 73 in chapters 4-8; chapters 0-3 unchanged (their `Complete` lines are
  left: that line is a banner, not a line). Two by hand: 4053:70 (「スパル」), 4092:10 (「ヴィルヘルム」 on 「また、別の日――」).
- **The rest by hand**: 4112:318 「ご壮健で」 (read 汁健); Rem's letter 4033:18-21 (Rem's card, not subaru01; tab
  レムからの手紙, read 手細).

**Cards the matchers never ran on** (26, tag `unmatched-cards`): the three thugs together on 4012:90/102/117 (kan, chin,
ton, as 1001:69); Subaru's cave card subaru_petelgeuse01 on eight 4042 lines (the scene's other Subaru lines, checked on
11 frames); Puck's true form (4041:43, a black silhouette); Petelgeuse (4041:126); Hetaro and Mimi side by side
(4092:120, by their textures); nobody on 4042:125/147/151 and 4061:60; seven right as they were.

**The dash line** 4053:69 (「……？」, server data, no reading): Subaru's card at 252.0-253.9 s between 68 and 70.

**Voices**: `place_slot_clips.py --chapter 4` placed 26; 4092:10 was dropped (a grunt matched to the time caption
「また、別の日――」). 126 clips still play nowhere.

**Key 108301** (「前奏曲」の鍵, scene 40121010 -> 40125010): 4012:329's first option, as the recording shows it, is
留守番を続ける (reply 「このまま留守番を続けろってことだろ！？…」, then 330 and the 本編 END); the second is 今のうちにってことか……
(banner IFルート：フェルトへ移行, then 365 and scene 5010). The build had the labels and the reply crossed. The IF path
reaches 5010 after 10 lines, past the key search's 8, so the option carries the key in a `choices` override.

## 4061's first scene (rebuilt)

4061's recording (sb_oLN1bqsr-5k) opens with scene 10 霧 (5-274 s: the white whale's attack, Rem's farewell). Its title
card is one character, read 「家」 with no route row, so `scene_cards.py` found no card, no section took the lines, and
the section started at scene 20 (`c6_missing`). Fixed by a hand card in `analysis/overrides/scene_cards.json` (3.5-4.67
s, scene 10), which `scene_cards.py` appends to what it reads; then a rebuild of 4061 alone (95 -> 151 lines), placed in
`archive/scenario_build` and `archive/rebuild/annotated`, and its per-line stages run in the test mode of
`chapter_pipeline.py run 4 --sections 4061` (state `archive/detect/batch/ch4_test`; needs the backup marker and a
`manifest.json` in the backup). Two checks were too strict for a 150-line dream section and are relaxed:
`check_detect.py` judges the cards' overall share only with 3+ sections, `motion_traj.py` the top act's share only with
20+ acts. 4061:50 (255.2 s) is a cut to black, not fog (`fog_episodes.py` NOT_FOG). The rekey of the overlays
(`rekey_ids.py`) moved only 4061's ids.

## Step 7: effects

Quake kymograph sheets (`review_lines.py events`) and effect frame strips (`effects`), decided with `verdict`, exported
and fed through `detect_quake.py review --chapter 4 --verdicts`, `fx_review.py whites|flash --chapter 4 --verdicts`,
then `review_commands.py --chapter 4` (reviewer: Claude (Opus), 2026-11-29).

- Quakes: 153 decided. Accept when the whole picture zigzags across the band at the tick; reject cuts through black,
  fades, a moving event picture between black sides, pans, flat screens. A second event on the same line 0.2-0.3 s after
  an accepted one is the same shake (rejected as a duplicate). 4071 #4 (sparks over an orange scene) was left open, then rejected (no zigzag of the whole picture).
- White sweeps (22) and flashes: a whole-panel white that returns to the scene is `flash02`; white into a skill cut-in or
  a battle is `battle`; a blue slash arc with an impact is `fx_zangeki02` (4513:145's sound wilhelm_attack01 matched that
  effect in the library, and the arc is the same). Two flash candidates showed nothing (`none`).
- 4041:112's star burst was decided `flash01`, but `fx_review.py flash --cls fx_flash01` no longer lists it as a
  candidate (its line now has a known effect), so the verdict did not land. One effect, open.
- The three sounds (crowd05_joy, crowd04_cheer, wilhelm_attack01) are decided on their strips, but `fx_review.py sounds`
  takes verdicts only with `--review`, and by then the white sweeps had given their lines an effect, so they were no
  longer candidates: open. Decide sounds and flash01 before the whites (the x4 note's step 6 has the order).

### Held text fixes and the later quake events (2026-11-29, after the missing lines)

- All 118 held text fixes decided on their sheets (`archive/detect/text_review_ch4/`): `tail_del_other` 43,
  `weak_evidence` 11, `dash` 64. The dash class is judged by the language (一 in 一大 / 一刻 / 一礼, ー in でーも / すごー,
  ― at a line's end) with the frame for the glyph. 41 applied (6 with ― doubled to ―― as the bubbles show; 2 corrected:
  4412's 『怠惰』 bracket, 4081's hiragana へ); 77 held, because a later reading had already settled the published
  line and the fix would have undone it (doubled dashes, 「気安く」).
- 14 quake events no one had decided: 8 in 4061's rebuilt first scene, 6 where an inserted line made a new line window
  (4013, 4041, 4091, 4102). 7 accepted, 7 rejected (two duplicates 0.2 s after an accepted shake, a picture between
  black sides, a bright arc, a sliding panel, a sweeping shape). `detect_quake.py review --chapter N --band --verdicts` takes the
  whole chapter's verdicts: feed it every section's `quake_verdicts.json` merged (`archive/review/quake_verdicts_ch4.json`);
  one section's file alone leaves the others open.

### Leftovers (2026-11-29, after the matchers ran on the new lines)

- Unplaced voice clips with a reading pointed at four lines the build had lost: 4082's Hetaro line (the OCR misread it
  so badly no line held it), 4012's 「――？／エミリアたん？」, 4072:167 (the name tab read as the text), and Mimi's chant
  in 4312, shown four times and merged into line 6 (7, 9 and 17 ended in FINISH, 6 forked to where each showing led).
  Inserts with `to`, line 6's extra branches dropped, its text as the bubble shows it (「は〜、」, ♪); the chant clips in
  numbering order (010101 on the first showing). Tag `ch4-leftovers`. Played in the viewer: 6 -> 7 -> the second
  showing -> 8. Unplaced clips 61 -> 55; the rest are grunts with no free line and second takes.
- The two effects whose verdicts never landed are line overrides: 4041:112 flash01, 4513:145 fx_zangeki02 with
  se,wilhelm_attack01 (as 1026:75 writes the same slash). The two 4091 crowd sounds were decided `none`: nothing to add.
- 45 more hidden bubbles read (plain 「……」 at a lower fit, っ/ッ ties by the model's reading; read_hidden_lines.py
  SHORT_NCC_RUN, KANA), checked on a sheet of 30. Unread now 85: multi-line dash bubbles, mixed ones (「……あ。」,
  「――……」), menus and anime pictures.
- Hidden lines now keep their ids (from their sighting, 10000+): a second pass had shifted 114 ids and the voice
  overrides naming them missed. `rekey_ids.py` moved the references once.

## Checks

- Applied twice: chapter 4's published and annotated files identical (one hash over all of them).
- `check_structure.py --chapter 4`: 1 hard error (4061's scene, above).
- Field diff of chapter 4 against the backup (by sighting): 4 lines added, 6 removed; `character` 22, `voice` 25,
  `msg_character` 23, `command` 80 (quakes and effects), `bg_picture` 6 (black screens), `msg_text` 1, branches (links,
  choices). `video` shows 4 lines in 4082 only because two clips sit on lines with one sighting; nothing moved there.
- `--relock`: 143 sections; the apply after it passes the lock.
- Not checked in play mode (`run.bat`).
