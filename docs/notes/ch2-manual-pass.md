# Chapter 2: the manual steps of X4, and the lock (2026-11-22)

The checklist in `x4-chapter-pipeline.md` ("What stays manual, per chapter"), run on chapter 2 after its batch
finished (motions redone at x1, e7623cb). Chapter 2 is locked: `LOCKED` in `apply_detections.py` now covers
`ch00[0-2]`, relocked (81 sections).

## What was done, step by step

| Step | State before | Done |
| --- | --- | --- |
| 1 Look | `find_dead_ends`: 1 gap (2013:185) | gap closed (below); compares 2063:95-112, 2031:100-110, 2041:26-34 |
| 2 Links | done in `x5-ch2-choices-links.md` | 2013's false line-1 fork dropped, 183 finished |
| 3 Text | `text_fix_ch2.json` built, never merged | merged; `tail_del_other` read on the sheets |
| 4 Choices | done in X5 | - |
| 5 Commands | no quake, fog, flash or sound review for chapter 2 | all four reviewed, merged, `review_commands.py` |
| 6 Audio | music stops and gaps read くりあ only | nothing to do (straightbet-only chapter) |
| 8 Locks | `viewer-locks-chart.md` "Chapter 2" | re-checked: 21 locked choices, no stuck conditions in chapters 0-2 |
| 9 Lock | - | applied twice (reproducible), structure, field diff, relocked |

### Text (step 3)

- 1,362 corrected lines.
  - 1,256 are in classes chapter 1 measured at >= 95%; applied.
  - 106 are held for review:
    - `tail_del_other` 44: all read on `archive/detect/text_review_ch2/tail_del_other_00..04`. 43 are right and
      applied. 1 is held: sb_9HMzB-KUAHo|12.5, whose deleted て is on screen (襲撃してくることを).
    - `dash` 40 and `weak_evidence` 22: left unapplied, as in chapter 1 (dashes cannot be told apart; weak evidence
      has no independent check).
- Result: `msg_text` changed on 1,299 lines.

### Fog and backgrounds (step 5)

- The background step had labelled 41 chapter 2 lines black fog (`_src.effect`). That replaces the black with the
  previous picture, so the viewer showed a village or an event picture.
- Frames read for each run:
  - **2025:188-190** is real fog: the corridor darkens to black. A new episode in `fog_episodes.py`.
  - **The other 39 are plain black screens** with a card or narration (Rem's nightmare and monologue 2063 / 2911,
    2041:20, 2061:101-106, 2064:71/100, 2514:34). They are `NOT_FOG` entries with a background (`BLACK`).
    `NOT_FOG` now takes an optional background, and the apply sets it on a no-fog line.
- With the background black, the shown-card fallback put `rem_childhood01` on 2063 / 2911:100-106, 110. The frames
  show maid Rem, so `rem01` is set by override (16 lines, tag `ch2-fog-review`).

### Quakes (step 5)

- 674 chapter 2 events.
- A band fitted on chapter 1's reviewed straightbet events (peak-to-peak <= 11 and 6-11 frames; 96% accepted in
  chapter 1) accepts 474 of them, labelled as a rule.
  - A random 24 from the band were read on kymograph sheets: 23 quakes; the one miss was a single-frame event, which
    is why the band needs 6 frames.
- The other 200 were read by eye: 117 accept, 69 reject (card changes, slides, anime clip footage), 14 hold.
- Every chapter 2 event has a verdict.

### Flashes, white sweeps, sound effects (step 5)

- `fx_library.py scan` on the chapter's 46 recordings (`archive/detect/fx_scan_ch2.json`, a few minutes).
- **Flash review:**
  - fx_flash02 class: 2 whole-panel flash02 (2911:38, 2057:143); 1 other.
  - fx_flash01 class: 19 other. 13 are starbursts in the wolf fights (flash01 or flash03, which nothing tells
    apart), so no call.
- **White sweeps:** 50 lines. 18 flash02, 27 scene-title transitions, 3 battle transitions, 2 unclear.
- **Sound effects:** 17 lines.
  - fx_magic_light ×4 (healing light);
  - fx_flash02 ×4;
  - fx_minya_preparation ×1 (Beatrice's ice crystals, 2513:39);
  - fx_on_fire ×1 (2912:236);
  - 1 known cut-in;
  - 6 rejected (3 starbursts, 3 nothing).
- `review_commands.py`: 449 chapter 2 lines with commands, merged into `commands.json`.

### Scene links (step 1)

- **2013:122-186 are 2012's 使用人の日々** (scene 51, after the エミリアたん option), all from 2012's recording
  sb_3qTrMqLyyAI 343-576 s. 2013's own recording never plays them. The build hung them off line 1 as a labelless
  fork, and they end in a replay of the 捗る妄想 choice.
- **Moved into 2012 by a rebuild (2026-11-22, the same day).** Two build rules were wrong:
  - `scene_cards.py` gave the second 使用人の日々 card (341 s) to 2013's 使用人の日々2. After 2012's scene 52 (not an
    END), 2012's scene 51 got no bonus (its number is lower), while 2013's got the next-section bonus.
    - Now the next section starts only after an END scene, and another scene of the current section gets +20 (less
      than a later scene's bonus; the current scene's own card counts too, for a reload).
    - Run on every chapter's cards: chapter 1 unchanged; chapter 2 the one card; chapter 3 two cards of the 第12話
      recordings, which move to the sections the recordings' titles name (3056 / 3058). Chapter 3 is not rebuilt yet.
  - `build_sections.py` (`replay_starts`) took the first showing of the 捗る妄想 choice (326.7 s) as a reload, because
    the card after it names a lower-numbered scene. The 64 lines after it became the backbone and the choice became
    line 1. A reload shows a choice line the recording showed earlier; a first showing is not a reload any more.
- Rebuilt staged (`archive/scenario_build_ch2_new`, the build, choice and voice steps). Only 2012 (128 -> 192 lines)
  and 2013 (186 -> 121) differ; placed, then:
  - `rekey_detections.py` (cards, faces, bg), `rekey_ids.py`, `rekey_line_overlays.py`;
  - `move_section_lines.py` (new): the moved lines' records from 2013 to 2012 (cards, bg, points, motions, barks,
    voices, commands, quakes, text fixes, wiki choices);
  - the moved lines' card and bg records, which `rekey_detections.py` drops as "line removed", put back from the
    backup through the same mover.
- **`rekey_ids.py` named every numeric section `ch001_s…`.** Chapter 2's ids under `{"sec": 2012}` were never
  translated (voices, barks, wiki choices). Fixed: `ch{N:03d}_s…`. Found when 7 voices of 2012 went missing after the
  re-key.
- Overrides for the rebuilt 2012:
  - removed: the 2012:71 finish and 2013's fork drop and 183 finish;
  - the ロズワール邸の面々 route choice (65): 職を優先 -> 使用人の日々 (67), 欲を優先 -> Roswaal's answer (66);
  - links 66 -> 捗る妄想 (131), 132 -> the 捗る妄想 choice (129), エミリアたん's 134 -> 使用人の日々 (67);
  - 128 finished (使用人の日々 ends 本編);
  - scene tags 66 -> 40, 129 -> 52;
  - 133 `talk_chara` 1 (Puck's own line; the rebuild donated no server metadata).
- Result: 2012 ends on 本編 (128) and IF：ロズワール (188), every line reachable but 130 (a reload reading). 2013 is
  2013's own recording only, all reachable.
  - Field diff against the backup (`ch2_rebuild_before_20261122_1713`), lines matched by sighting: 65 lines moved
    from 2013 to 2012. Fields changed: the choice fields of 65 and 129, the links, and one `bg_music` (the first line
    of IF：ロズワール now names its track, its predecessor in the file being another line).
  - The key lock 101001 stays on 129's ラムとレム.
  - Compare 2012:63-69, 126-136: text and speaker 9/9; scene lower at zoom 1 (best fit 1.111, as for every straightbet
    recording) and on long lines still typing.

## Checks

- `apply_detections.py` twice: the second run passes the lock with nothing to write.
- `check_structure.py`: 2 hard errors, the known chapter 1 replays (1002:562, 565), plus 2 known missing scenes.
- `find_dead_ends.py` on chapter 2: 7 route ends, 0 gaps.
- Field diff of chapters 0-2 against e7623cb: chapters 0-1 unchanged. Chapter 2 changed:
  - `msg_text` 1,299;
  - `command` 397;
  - `bg_picture` 40;
  - `character` 16;
  - `motion` 3 (carried with the character);
  - `_src` provenance.
- Compare (headless, `--port 5191`): 2063:95-112 scene 0.94 (16/16), 2041:26-34 9/9. 2031:100-110 scene 3/8,
  0.70: the known straightbet size difference (best fit at zoom 1.111) and the two choice lines.

## Gaps in the checklist this pass ran into

The X4 checklist's manual section is now updated with these.

1. **Re-running a review tool re-derives every chapter, and moves the locked ones.**
   - `fog_episodes.py` rebuilt chapter 1's episodes against today's lines: 9 lines gained fog and a new background.
   - `detect_quake.py review` re-attached chapter 1's events by today's line set: 7 quakes moved a line.
   - `fx_review.py flash / whites / sounds` rewrite their overlay with the current candidates only. Chapter 1's 22
     reviewed flashes were dropped.
   - `review_commands.py` stops on chapter 1's fog entries, which are stale against today's ids.
   - Here each was run with its overlay redirected, or merged afterwards: other chapters' entries kept as they
     were, the chapter's own taken. The tools still need the per-chapter merge the voice and command stages got in
     X4.
2. **Step 5 needs the chapter's effect scan** (`fx_library.py scan --videos <the chapter's> --out ...`). The flash,
   sound and rank reviews read it, not only the cut-in ranks. `whites` needs a proxy for every recording, so a
   later chapter's missing proxies stop it: limit it to the chapter's recordings.
3. **The background step reads black screens with a card as fog.** Every fog label needs the frames. A wrong label
   needs `NOT_FOG` with `BLACK`, and then the shown cards of those lines need a look (the speaker fallback picks a
   card the frame may not show).
4. **Lines in the wrong section** (2013 holding 2012's scene) are not covered by any step. A labelless line-1 fork
   whose branch comes from another section's recording is the sign.
5. **No review path for starburst flashes** (flash01 / flash03): seen 13 times in chapter 2's fights.
6. **Quake reviews at chapter scale**: 674 events. A band from the previous chapter's verdicts, sampled, plus the
   uncertain ones by eye, made it tractable. Worth a script option.
