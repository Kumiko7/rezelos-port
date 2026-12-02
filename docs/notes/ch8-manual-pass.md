# Chapter 8: the manual pass and the lock (2026-12-02)

Chapter 8 (第3章 犬鬼挽歌, sections 8011-8062 and 8311-8314, 36 sections, built from story-channel phone captures). Locked
(`ch00[0-8]`, `--relock`). Open items are listed at the end.
Backups: `archive/backup/ch8_manual_20261202_1741` (annotated, scenario, overrides: the field diff's "before"),
`archive/backup/ch8_fx_overlays_20261202` (effect overlays and `text_fix.json`). Scratch: `archive/work/ch8_manual/`.
Logs: `archive/detect/batch/ch8/manual_*.log`. Override tags: `ch8-manual`, `voice-slot-ch8`, `ch8-tint`, `ch8-box`, `ch8-bg`,
`ch8-bg2`, `ch8-cutins`, `ch8-twin`, `ch8-fork`, `ch8-choice`, `ch8-gains`, `ch8-text`.

Notes for the next session:
- `bubble_cache.py` fails from the bash tool but runs from PowerShell.
- `fx_review.py flash` and `sounds` need `--file archive/detect/fx_scan_chN.json`; without it they wipe the chapter's entries
  (it happened here: 12 flash and 30 sound entries, restored from the backup above).
- `fog_verdicts` merge under `['lines']`.
- A twin only works after a dead-end pred; path-dependent forks need another model (below).

## Done

- Hidden lines, tint (`detect_tint.py 8`), narration with a speaker (`check_boxes.py 8`), voices (`place_slot_clips.py`),
  item cut-ins (`scan_cutins.py 8`), backgrounds (`check_backgrounds.py 8`).
- White-fog vignette backgrounds in 8032-8034: `detect_bg` compared absolute colours and picked the Crusch garden for ~320
  lines. `bg_vignette.py` compares high-passed, contrast-normalised side strips instead and gives a candidate list; decided on
  frames (`ch8-bg`, `ch8-bg2`).
- Structure: 13 twins (`ch8-twin`, 13 inserts + 13 branch drops) for lines shown on several paths; `ch8-fork`: link drops with a
  `branch` index (new in `apply_links`: `drop` + `branch`), 8061:91 -> 92, copies 148/162/165/166/228 removed, the 8053 parallel
  chain 128-136 + 19504 removed, twins 8053:35 and 8015:51. 20 real choices; 8013:78 and 8014:121 got `ch8-choice`.
- Rewards: 18 gains read off the popups (`ch8-gains`).
- Effects: quakes, flashes, sounds, whites looked at on sheets (`quake_review.json`, `fx_flash_review.json`,
  `fx_sound_review.json`, `fx_white_review.json`); fog labels (`fog_review.json`, 7 entries).
- Text: 28 `text_fix` entries applied (`visual:`), 14 + 67 held with notes, 7 line overrides (`ch8-text`).
- Unmatched cards (`manual_pass.py unmatched 8`, 26 lines): the beast Tarco (tarco01, matcher tried tarco_beast01) in 8024 /
  8042 / 8057 / 8313, 8031:153 (a spell effect frame, no card), 8045:141 (white bear with red eyes, madara01). No frame
  contradicts the published card, so they stay as published; whether the beast form should be `tarco_beast01` is undecided.
- Checks: two applies give identical files (hash of chapter 8's annotated + scenario files); `diff_fields.py` against the backup
  (chapter 8 only) moved bg_picture 546, command 190, branch_list (count 56, gain_points 18, transition_list 705), motion 38,
  msg_character 134, msg_text 35, se 11, voice 31, and the `_src` provenance fields; `check_structure.py --chapter 8`:
  0 hard errors (+1 known missing scene 2010), one genuine dead end (the chapter end).

## Left open

- 8013:106: a path-dependent fork (shared prefix, diverging replies, no choice screen); twins cannot model it.
- Four fog:true labels (8045:172-174, 8052:53) still count as undecided in `chapter_report`; 9 whites `unclear`.
- Key 104001 (剣聖讃歌 key) locks nothing (no scene found); progression has that one issue.
- The real choices' replies and quotes are partly read; 8312/8313 choices may lack `msg_quote`.
- 78 of 1558 voice clips play nowhere.
- Backgrounds: 3 uncertain (8314:42389, 8314:63423, 8058:94); about 270 weak candidates not looked at.
- The white fog vignette in 8032-8034 is not drawable by the viewer.
- 14 text fixes held; item card 8062:79 and the tagger-open cards were not reviewed.
- Chapter 8 was not played in the viewer end to end.
