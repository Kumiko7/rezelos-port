# Chapter 6: the manual steps of X4, the effect review, and the lock (2026-12-02)

Chapter 6 (第4章, 24 sections 6011-6263, 45 story-channel phone captures) through `ch6-onwards.md` and the checklist in
`x4-chapter-pipeline.md`. Backups: `archive/backup/ch6_manual_20261201_2047` (annotated, scenario, overlays),
`ch6_fx_overlays_20261201`, `ch6_manual_newlines`. Scratch results: `archive/work/ch6_manual/`. Logs:
`archive/detect/batch/ch6/manual_*.log`. Every override has its reason; tags `ch6-manual`, `ch6-dup`, `ch6-text`,
`ch6-cards`, `ch6-cutins`, `ch6-bg`, `ch6-bg2`, `ch6-fx`, `ch6-shown`, `ch6-voice`, `voice-slot-ch6`.

Result: 5140 lines (4422 at the backup; 718 hidden bubbles added, 234 half-typed or doubled lines removed), 0 hard
structure errors, progression 0 unresolved, two applies give identical files, `ch00[0-6]` locked (192 sections).
Chapters 0-5 did not change (git shows no diff in them).

## Structure, choices, text

- 38 choice entries (3 choices had no option marks), 11 removals, 17 links; a branch loop in 6061 and an unreachable line
  in 6261 (105 -> 159) mended. Narration split in two by AUTO's typing joined; 302 line text/speaker overrides: truncated
  or misread text, bracket and quote fixes (『』 pairs), name-tab speakers cleared on narration boxes, thought-line indent.
- Name misreads fixed in code for chapters 6 on (`NAME_FIXES_FROM6`: エルサ, スパル, ペアトリス, 三ミ, ペテルギウス,
  パトラッシコ ...). Locked chapter 1 still has 31 「エルサ」 lines and chapters 4-5 a few スハル / パトラッシコ / 三ミ:
  not touched (locked); they want a one-line fix each if anyone reopens them.
- 62 held text fixes marked settled in `text_fix.json`.

## Hidden bubbles

1675 bubbles on screen that no line held. First pass read one recording per gap (local Qwen, about 50 min), the second
only where nothing was read. 824 readings: 666 short dash fits, 83 read by hand on their frames (`by hand`), 22 rejected
(half-typed or already held from another recording, a bubble shaking read as several), 59 left unread (nothing legible).
708 lines inserted. Three more repairs: two readings repointed (6061:157 before the half-typed 156; 6064 after the second
showing of 107), a half-typed line the build kept as its own (6263:80, 「せめて」) kept after all because the voice clip
belongs to it, and `partial` on the removals whose bubble a reading's path runs through.
Frame store `--add`, `match_new_lines.py --chapters 6` (705 tags, 680 states), then the apply.

## Cards, backgrounds, cut-ins, tint

- 73 card overrides (マジーラ and the boss, Rom's thugs, the undead Petelgeuse, stills of Rem emptied, 18 lines of the
  puppet show's black silhouettes emptied: the viewer cannot draw them).
- 146 + 39 background overrides (every `check_backgrounds.py` run seen next to the proposed image, inserted lines too).
- 16 item-card commands (`ch6-cutins`), two silent ones. 185 tinted lines from `detect_tint.py 6` plus 4 the scan left
  out between sepia lines; every run seen on frames.
- **Viewer finding (not fixed in code):** a line with an empty `character`, no `_src.card` reading and no `_src.shown`
  draws its speaker's card (`player.js`, last branch). Matchers that say "nobody" leave `shown` unset, so stills, black
  screens and effects of hidden lines showed Beatrice, Ferris or Subaru over them. 42 lines of chapter 6 got an explicit
  `character` override (`ch6-shown`: nobody, or the card read off the frame). Chapters 4-5 have lines of the same kind
  (about 40 inserted lines each); a code fix (matcher_rules.py setting `shown`) would touch locked data, so it is open.
- Voices: 222 clips placed by `place_slot_clips.py` (list read; two wrong ones dropped), 6 by hand (`ch6-voice`).

## Fog and effects

- Fog: one `NOT_FOG` entry (6024, black screen). Quakes: 389 events looked at on kymograph sheets, then 12 more after the
  hidden lines; accepted ones include slash, burst and flash events whose background patches show the card quake's
  -17 / +30 / +17 px signature. 10 doubled late events (an effect on line i that is the shake of the hidden bubble after
  it, which only one recording holds) rejected.
- White sweeps (100 lines): flash02 42, fx_zangeki02 21, fx_zangeki01 21, zangeki02+01 4, battle 7, surprise attack
  1, duplicates 4. zangeki01 is the magenta diagonal slash, zangeki02 the blue arc. Sounds: magic_light 2, on_fire 2,
  mimimagic01 2, minya_preparation 1. Starbursts (flash01/03) left uncalled, as in the plan (6024:86, 6063:109-110, 6162:100).
- `fx_review.py whites` now gives a white that comes up to 1.8 s before a line's text to that line, and gives lines
  without survey metadata a window (the hidden lines); it was putting the effect on the previous line. The verdicts
  were carried over by physical event (`archive/work/ch6_manual/fx_physical.json`, `archive/review/*_verdicts_ch6.json`).
  Four overrides (`ch6-fx`): a flash on 6042:467 and the healing light on 6062:130, 6161:145, 6261:147.
- Order of the review stages matters (x4 note): quake, flash01, flash02, sounds, whites last, `review_commands.py`. The
  flash and sound reviews need `--file archive/detect/fx_scan_ch6.json`.

## Checks

`check_structure.py` 0 hard (chapters 0-6; 2 and 3 keep their known ones); `check_backgrounds.py 6 [--inserted]`,
`check_boxes.py 6` (one candidate: 6263:87 is a speech bubble), `manual_pass.py unmatched 6` (all handled). Viewer
compares of 6061:83-86, 6042:304-307, 6051:134-138, 6162:12-14, 6041:121-125, 6062:109-111, 6022:62-64: text 0.92-1.00,
bubbles right; the 6041 still lines match after the `ch6-shown` fix. Not played through in `run.bat`.

## Left open

- The yellow-white impact burst: `adv_ef_attack_01` (its texture ADV_ef_flash_add_03 is the burst; no library onset to confirm) on 6025:33, 6042:141, 6042:362, 6262:231 (tag `ch6-fx-burst`, seen on the frames at each line's opening; 6262:232 has none). Not rendered in the viewer.
- 59 unread hidden bubbles, all checked on frames (2026-12-02): 57 are not lines (typing start of the next published line, a dash or cultist line already held, a flowchart screen, the connection-error popup). Two were real and are inserted by hand in `hidden_lines.json`: 6263 フェリス 「――ッ！？」 and 6042 チンピラ 「――ヘッ！」.

## Resolved afterwards (2026-12-02)

- The purple lightning over Petelgeuse (6262:34936) is `adv_ef_invisible_big_dark_smoke`: the library capture cl_lib_b01
  226-231 s draws the same tendrils as st_wSvaVgkh4ng 1015.6-1017.2. The aura of the undead Petelgeuse (6163:89,
  st_41C-27Qo9xY 429-431 s) is `adv_ef_invisible_dark_smoke` (cl_lib_b01 250-256 s). Both are `playfx` command overrides
  (tag `ch6-fx-smoke`), applied with `--relock`; only `command` moved.
- Viewer bug (no card, no detection: the speaker's card was drawn): fixed in code. `apply_shown_cards` marks such lines
  `_src.shown='empty'`; `matcher_rules` marks settled "nobody" lines `shown='tags'`. 41 lines in chapters 4-5 had to be
  emptied by `nobody-unshown` overrides. Published data moved only in `msg_character`, `talk_chara` and the cards' `character`/`motion`.
- Names: 38 `name-fix-locked` overrides (エルサ in chapter 1; スハル, パトラッシコ, 三ミ in chapters 4-5).
- Chapter 6 was not played in the viewer end to end.
