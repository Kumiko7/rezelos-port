# Chapter 3: the manual steps of X4, and the lock (2026-11-23)

The checklist in `x4-chapter-pipeline.md` ("What stays manual, per chapter"), steps 1-6, on chapter 3 (新章1, ギルモア監獄)
after its lane finished, its 第12話 scoped rebuild (7f46198) and the gown swap (00d2ba5). Chapter 3 is locked: `LOCKED`
in `apply_detections.py` covers `ch00[0-3]` (105 sections). Backup: `archive/backup/ch3_manual_20261123_0851`.

| Step | Before | After |
| --- | --- | --- |
| 1 Report | gaps 17, progression 4, hard errors 1 (3041's replay copy) | gaps 0 (7 route ENDs), progression 0, hard errors 0 |
| 2 Links, wrong lines | - | 19 links, 2 choices, 4 scene tags, 1 removal; 3 chapter-wide cast fixes |
| 3 Choices (wiki) | no wiki list | `choices_ch3.json` (58 choices), 56 matched, 70 options checked by arrows (70 agree), 67 gains applied |
| 4 Fog | 67 labels undecided | 3 episodes (6 labels), 61 black screens |
| 5 Locks | 3 keys locking nothing, 3042 never opens | every chapter 3 key locks its option; 0 stuck conditions |
| 6 Lock | - | applied twice (identical), structure, field diff, relocked |

Compare (headless, `--port 5191`): 3011:150-155, 3021:60-66, 3041:46-50: text 17/18, speaker 18/18; scene lower on the
choice screens and the known straightbet size.

## Step 1-2: dead ends and route choices

`find_dead_ends.py` now calls a FINISH in a scene the master data marks as an END (`is_end`) a route `end`, unless a
sibling branch holds its twin (a reply the recorder reloaded after, as 3041:69). That took 3011:207, 3021:164,
3041:97/170, 3051:164/369 and 3211:141 off the gap list: each is a route's own ending (3041's オットーver. scene 6030 is
an END although 8030 follows it in number).

The real gaps, each in the override's reason:

- twins: 3011:30, 108, 123; 3033:93; 3041:69; 3048:83; 3211:76 (its twin read 「……いったない」);
- 3021:118 and 220: the オットーver. and リカードver. paths (not END scenes in 3021) end on the twin of 137 and rejoin
  scene 40 (囚人番号231番, the END);
- the build lost a link: 3057:140 -> 141 (a second roar of the water dragon between them was read as a copy of 126,
  which made 126 a false fork; the roar is not a line of its own: open), 3212:88 -> 89.

Route choices the build read as plain lines (frames read):

- **3011:152**, the bald prisoner's 「へへへ……もう食っちまったよ」: 怒る (本編, 153) / 殴る (IFルート：監獄王, scene 2010,
  212). The IF recording takes 殴る at 17 s (ルートが変化した). The IF's two reply lines (「テメエ、殴りやがったな……！」,
  「ああ、殴ってやったぜ！」) are not in the build: open. 2010 had hung off line 1.
- **3021:63**: オットー (64) / リカードたち (167, which had hung off line 1).
- **3041:48** was a choice already, but both options led to 49; 牢名主を頼る now leads to 142 and on into scene 32
  (本編：True, which had hung off line 1). 140 ends リカードver.; 141, the replay copy of 48, is removed. `remove` now
  accepts a line whose branches all lead to one line (a choice copy).

Scene tags: the リカード reply lines 3041:98, 3051:168 and 3021:167, and 3041:142 (牢名主を頼る's reply), were tagged
with the next route's scene, so the keys' option search saw both options enter the same scene.

## Chapter-wide cast fixes (the step 2 rule)

Each counted by speaker, checked on a sheet with a frame (1 s in) of every line, fixed by one rule-like override:

- **痩せた囚人 (prisoner02) read as subaru_prison01**, 75 lines: 54 show him, 18 no card or a fade, 3 another card
  (3048:189 Zelga and 3049:114 the bald prisoner, set by line; 3057:229 a crossfade, left). `outfit_swaps` takes an
  optional `speaker` now.
- **Tibby (tibby_prison01) read as ram01 / ram_childhood01 / citizen_girl01**, 64 lines: every card shown is Tibby in
  stripes. Her 23 tibby01 lines are left to the Haiku stage.
- **3033 scene 60 (Godorof's cell)**: Subaru voted subaru_winter01 on 18 lines; every frame shows the stripes. A
  `scenes` override.

## Step 3: the wiki list

The Gamerch 新章1 pages (index entry/187395), read by a web-reading model into `archive/external/choices_ch3.json`
(candidates; the recordings decide). `EPISODE_SECTIONS_CH3` maps episodes to sections by name. Two pages list options in
another order than the rebuild (本編11 リカード/オットー, 監獄王2 俺の出所/事件の解決); the reconciler matches by label.
2 wiki choices found no fork, 6 forks no wiki choice.

## Step 4: fog

- **Episodes** (the scene darkens to black and stays dark to its end, the cards too): 3012:124-127 (the punishment
  cell, Subaru's death), 3022:91-97 (the guard), 3033:233-237 (Godorof).
- **Black screens** (`NOT_FOG`, BLACK), 61 lines: the sewer crawl and the swim under the lake (3043, 3047, 3049, 3056,
  3058). Two unlabelled lines of 3043's swim (171-172) had the Roswaal mansion: set black by line.
- Two lines of 3033's episode lost their cast to the fog; set by line (Subaru, Godorof).

## Step 5: locks

- **Clearing on a route.** 3042 asks for 3021 cleared on 本編：True. The True path (じっとしてる -> scene 31,
  本編：True) runs into scene 40 (本編), the END. The route a path is cleared on is now the END scene's route, or a more
  specific one of it the path passed (`refine_route` in `build_data.py`; `progress.js` `endRoute` from the scenes of
  the play, `main.js`). Inferred: the condition can be met no other way. In chapters 0-2 it changes 1010:212 and
  1019:151 (now cleared on a Ver. route), which no condition asks for on a route; nothing changes in play.
- **A key name matching two scenes.** 102001 「脱獄の相談相手は……」 names 3041's scene 31 (本編) and 32 (本編：True). The
  key now targets the scene on a route other than its source scene's, as every other key in chapters 0-3 does, so it
  locks 牢名主を頼る, not 友を頼る (the only way on, on a first play).
- Locks now: 3011:152 殴る (102301), 3021:58 じっとしてる (103501), 3041:48 牢名主を頼る (102001), 3041:52 both
  (100902, 101002), 3051:47 重大な質問 (105901), 3051:54 both (101201, 101101), 3211:135 俺の出所 (105601, 勇気110).
- Not checked in play mode (`run.bat`).

## Checks

- `apply_detections.py --relock`, then a second apply: chapter 3's files identical. Chapters 0-2 pass the lock.
- `check_structure.py --chapter 3`: 0 hard errors. Chapters 0-1: the 2 known. Chapter 2: 1, not touched here (its
  published files are unchanged under the lock).
- Field diff of chapter 3 against the backup (by sighting): one line removed (3041:141); `character` 161 (75 + 64 + 18 +
  4), `motion` 38 (with them), `bg_picture` 72 (fog), `command` 16 (fog onsets), branches (links, choices), gains 34
  (wiki).
- Report: `archive/detect/batch/ch3/report.txt`. Left to the Haiku stage: 158 items (was 225; quakes 105, fog 0, text 38,
  flashes, sweeps, sounds).

## Follow-up (same day)

- **Hints for the Haiku stage.** `archive/detect/review_hints.json` lists 60 chapter 3 lines this pass left for a
  per-line look (Tibby's 23 tibby01 lines, the lines whose sampled frame showed no card or a fade, 3057:229, the guard
  cards 3058:79, 3059:180, 3212:101). `review_lines.py prefill` turns each into a flag ("manual pass: ...").
- **Motions named for another model.** 406 motion parts in chapters 1-3 (302 lines) named a model other than the one
  they play on: outfits chosen after the motion stage (scene votes, swaps, overrides) kept the old outfit's acts, and a
  swap whose act the new model lacks left the old act in place. The viewer looks the name up on the shown model, so
  those cards stood frozen. `match_motions` (the apply's last step) maps each to the shown model's act of the same
  name (265) or drops it (141). Relocked; the diff of chapters 0-3 moved `motion` only.

- **Story clips played nowhere** (79 of 1,037). The build's voice step lists what it could not place
  (`voice_report_ch3.json`), but nothing read that list. `place_slot_clips.py` (new) places by the clip numbering:
  `voice_skeleton.py` bounds each clip by its placed neighbours; one free line of the clip's speaker in that slot
  (a `mob` clip: an unnamed speaker) takes it when the line is a short exclamation or reads like the clip, several are
  decided by text; a text pass over the whole section catches second takes (`…_01`) on the other option's path.
  28 placed (grunts on 「がぁっ！」 / 「ぎゃーす！！」, the exercise count 「いち、に」..., 3022:99's 「全身善良の塊…」), as
  `lines` overrides tagged `voice-slot-ch3`; the diff of chapters 0-3 moved `voice` on 28 lines only. 51 left: 38 have
  no line of their speaker in their slot (breaths under another speaker's line, or a lost line), 14 are ambiguous, and
  the rest have no reading. The chapter report now counts them.
- **Lines the build lost**, found through their clips: the bald prisoner's 「へへへ……今度の新入りはなよっちぃのが二人か……」
  (3011, sb_Mn2kOAt8syE 488.5 s) and Ricardo's 「アレやと？、何のこっちゃ」 (3033, sb_GG1vfxC0szc 172.5 s) were read by
  the OCR but dropped by `assemble.good_unit`: a junk row in the reading (「ヘAりA..」, the name tab and 「at」) put the
  Japanese share under 0.9. The IF entry's two replies (3011) come before the recording's first scene card.
  Put back by `insert` overrides (new; tag `lost-lines`), not a rule and rebuild: across every recording only 8 units
  fail that way, 6 of them real lost lines (the junk row is sometimes a misread first row of the text, which a strip
  rule would lose). Inserted: the taunt (3011, with its clip), Ricardo's line (3033, with its clip), Subaru's
  「へへ……。監房の合鍵のほうはどうだ？」 (3056) and 「へへ、どいつもこいつも浮かれちゃってまぁ」 (3054), the IF entry's two
  lines on 152's 殴る option, and Krusch's 「では、励んでくれ、ナツキ・スバル」 (chapter 1, 1015). Relocked; the diff of
  chapters 0-3: 7 lines added, 6 anchor transitions moved. `find_dropped_units.py` still reads chapters 0-1 only.

## Open

- Missing line: the dragon's second roar (3057; a roar read as a copy of 126, not a lost unit).
- Tibby's tibby01 lines, 3057:229, and the lines whose frame showed no card: Haiku stage.
- Play-mode check of the locks.
