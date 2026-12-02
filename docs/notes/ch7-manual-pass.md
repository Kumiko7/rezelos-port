# Chapter 7: the manual pass and the lock (2026-12-02)

Chapter 7 (第5章, 12 sections 7011-7512, 26 story-channel phone captures). Locked (`ch00[0-7]`, 204 sections, `--relock`). Four forks and a few smaller items are left open (below).
Backup: `archive/backup/ch7_manual_20261202_0944` (annotated, scenario, overrides). Scratch: `archive/work/ch7_manual/`.
Logs: `archive/detect/batch/ch7/manual_*.log`. Override tags: `ch7-manual`, `ch7-box`, `ch7-bg`, `ch7-cutins`, `ch7-scene`,
`ch7-choice`, `voice-slot-ch7`.

Note for the next session: `bubble_cache.py` fails from the bash tool (ffmpeg: "Error opening input") but runs from PowerShell.

## Done

- Half-typed lines: `detect_partial.py 7` (21 partial, 11 twins; `partial_typed.json`).
- Hidden lines: 198 gap candidates (`line_gaps_ch7.json`), 139 bubbles read (127 short dash fits, 5 verified, 1 corrected). By hand
  (`hidden_lines.json`, status `by hand`): Wilhelm's 「――しぃっ！」 (7511, both recordings), the old gentleman's 「――ふ」 (7311);
  the old gentleman's name tab (read 老神士, イOPる, そOやる) set to 老紳士; a 0.2 s 「そうだ」 rejected (typing start of a held line).
  Not lines (frames): 7013 スバル 「発『魔』期？」 (held), an event picture (7411), a bubble-less 7311 エミリア.
  Chapter 7 went 1960 -> 1997 lines. Frame store `--add`, `match_new_lines.py --chapters 7` (61 lines), the apply.
- Voices: `place_slot_clips.py --chapter 7 --write`: 21 clips (same-speaker slots; the dry run's list was not compared line by line).
  Left: 5 clips played nowhere.
- Tint: `detect_tint.py 7`: 10 sepia lines (7011:7-9, 136; 7012:23-25; 7013:120-122), all looked at on frames; 7011:5-6 are a dark
  forest, not sepia.
- Narration with a speaker (`check_boxes.py 7`): 6 lines cleared (`ch7-box`).
- Backgrounds (`check_backgrounds.py 7`: 189 lines in 114 runs, each seen beside the proposed image): 46 line overrides
  (`ch7-bg`; forest in 7011, blizzard road / golden field in 7511-7512, night room in 7011, snow garden in 7014, ...).
  Open: 7016:137-144 show a deep-blue snowy night; no background fits (published: the grey castle). Inserted lines: 6 candidates
  in `bg_check_ch7_inserted.json`, not yet looked at.
- Item cards (`scan_cutins.py 7`): 9 command overrides (`ch7-cutins`): snowball item051 (7014:58), snow statue item055 (7014:161,
  189, 7015:22), corn potage item007 (7014:260, 207), snow aircraft item053 (7014:324), Subaru statue item056 (7015:59). 7014:188's
  cue moved to 189. Published ones left as they were (7011:94, 7014:63, 109, 165, 199, 334, 7013:265); their timings were not retuned.
- Structure: link 7013:209 -> 252 (the recording plays on to scene 2010's card); labelless fork 7013:1 -> 252 dropped; scene 6060
  前衛芸術……？ (banner 本編:姉妹・ペトラ共通Ver at U9AZ 467 s) was missing: five `scene_tags` entries (7014:85-128, 129-143,
  144-147, 311-320, 249-255). `check_structure.py --chapter 7`: 0 hard errors.
- 7311:20 is a route choice (ホーシン商会 / カルステン家; the banner line 136 removed); key 102601 locks ホーシン商会. Progression:
  0 issues.

## Choices, effects, text (later in the day)

- 14 `choices` overrides (`ch7-choice`; the server's labels were already in `msg_quote_subject`, the quotes in `msg_quote`: read
  the buttons off the frames of the recordings that take each option, left button first). 7013:133 やめる！ -> 215, いける！ -> 134
  and 7013:141 提案する -> 210 (route, banner Fルート:ラインハルトへ移行), 委任する -> 142 were decided by the story, because the
  selection animation is no guide (the bubble that stays on screen is the one *not* taken in 7013:141 but the one taken in 7013:133).
  7013:133's server label for the second option (この考えは物騒すぎる) is not on the buttons; the frames say いける！.
- Quakes: 64 events looked at on kymograph sheets: 29 accepted, 35 rejected (black or white cuts, fades; the second event 0.2-0.3 s
  after an accepted one on the same line is the same shake). Whites/sounds: white blinks between black screens and strategy-screen
  fades into a card picture = title transition (7011:2 flash02, 7013:60, 138, 209), 7011:3 duplicate of 7011:2 (none), 7211:34 yellow
  lightning on black left `unclear`, sounds 7511:2 and 7512:7 none. Verdict files `archive/review/quake_verdicts_ch7.json`,
  `effect_verdicts_ch7.json`; overlay backup `archive/backup/ch7_fx_overlays_20261202`. No fog was looked at.
- Held text fixes (17): 11 settled `visual:` (frame ends where the fixed text ends), 6 held (the fix would drop a 「！」 / 「？」 the
  frame shows, delete a 「〜」 instead of converting ~, or write はぁぁっ for はぁあっ).
- Scene 6060: unmatched cards (`manual_pass.py unmatched 7`): 7016:7 is Ram, Emilia, Rem (`ch7-cards`), 7014:42 is Beatrice as it was;
  7011:4, 5 (the dark forest and the three dogs) and 7011:9 (sepia villagers) were not decided.
- Inserted-line backgrounds: 6 candidates, all right as published except 7016:72647 (the blue night, see above).
- Checks: two applies give identical files (hash of chapter 7's annotated and scenario files); `diff_fields.py` against the backup
  (chapter 7 only) moved bg_picture 40, command 38, scene 80, the choice fields, msg_character 6, msg_text 6, character 1, voice 1,
  and 16 motions; `check_structure.py --chapter 7`: 0 hard errors; progression 0 issues.

## Left open

- Forks with no labels that are not choices but routes merged into one line: 7013:58 (59 / 76 / 228 / 242), 153 (154 / 205),
  340 (341 / 356: a half-typed duplicate), 7014:143 (144 / 249). The viewer shows them as choices with empty buttons. Fix like chapter
  2's twin / replay recipes: an `insert` of the line's second showing with `to`, and `drop` of the extra branch.
- Rewards: no option has gain points (`gains` against the popup under the points bar not looked at).
- 7016:137-144 background (deep blue snow night, no stored image fits); 7211:34 effect (yellow lightning); 7011:4, 5, 9 cards; fog.
- Published item cards 7014:109, 199 and others keep their old timings.
