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

## The open items, done afterwards (2026-12-02; applied with `--relock`)

- Route forks 7013:58, 153, 340 and 7014:143 were one line shown several times, not choices (`ch7-twin`). 58: Rem's
  「さすがはスバルくんです！」 comes after each of Subaru's four ideas (dead ends 74, 221, 241); the repeats (KhCC 375.2, GSld 744.0
  and 824.7) are inserted after them with `to` 76 / 228 / 242, and 58's three extra branches dropped. 153 (Roswaal, after 152 and
  after 214) and 7014:143 (after 142 and 320) got one twin each; 340's two branches were the half-typed copies 341 / 356 of 342
  (removed, and the second branch dropped). No fork with an empty label is left; dead ends are down to the 5 scene ends.
- Rewards: `detect_points.py` had not been run on chapter 7 with the phone-digit fix (the reads were all 0): rerun, then each option
  read off its popup (arrow numbers) in the recording that takes it, 10 choices, 17 options (`ch7-gains`; no popup in 30 s for
  7013:133, 141, 7014:66, 128, 7011:134's second option, 7016:86's first). The bar also moves by the recorder's 110 memory crystal on
  some rewards (not the same on every option), so bar differences are not the gains: 150 -> 50 + 110.
- Key 101004 (「強敵と書いて『トモダチ』作戦」の鍵) opens 7013:141's 委任する (scene 3060 is 20 lines on); keys 116301 and 102601 sit
  on いける！ (7013:133) and ホーシン商会 (7311:20), the options this note's mapping gave them. Progression: 0 issues.
- Cards: 7011:5 the three dog beasts (urugarumu01 x3), 7011:9 villager_man01 + citizen_oldwoman01 (`ch7-cards`).
- Backgrounds: 7016:137 starry sky (adv_bg174c_sky), 138-141 and the hidden 72647 the blue colonnade (adv_bg216c_roswaal) (`ch7-bg2`).
- Fog: no undecided fog label in chapter 7.

## Left open

- 7211:34 (yellow lightning streak and sparks on black after 「ひときわ高まる一刹那――！」): the library has no confirmed effect for it
  (`adv_ef_electric_shock01_l` is the colour guess in `d4-effects.md`, not evidence); left uncalled.
- Item cards published earlier (7014:109, 199, ...) keep their old timings; 7011:4 (a line the later build no longer has) was not
  rechecked.
- Chapter 7 was not played in the viewer end to end.
