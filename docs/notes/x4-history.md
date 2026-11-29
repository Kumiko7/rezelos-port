# X4: how the chapter pipeline was set up and tested (2026-11-19 to 2026-11-25)

History moved out of `x4-chapter-pipeline.md` (2026-11-29), which keeps only what a chapter's pass needs.

## The one-off rematch of chapters 0-4 (2026-11-25)

**Chapters finished before the matchers (0-4).** The chapters lane first runs `chapter_pipeline.py rematch 01`, and `rematch N` when a
finished chapter's turn comes: backup (`archive/backup/chN_rematch_<stamp>/`), frame store, tags, states, publish, `check_structure.py`,
`diff_fields.py`, `states_report.py`. Once each (`rematch.done`). Locked chapters open by themselves for characters and motions only:
`apply_detections.py` records the matchers' overlays in the lock (`matchers`), and when they differ from the recorded ones and nothing but
character and motion moved, it takes the lock again. Any other change still stops the apply. To redo a chapter: delete its `tags.*`,
`states.*` and `rematch*` marks in `archive/detect/batch/chN/`.

Then `chapter_pipeline.py retext 01` / `retext N`, once each (`textq.done`): the `textq` stage of a chapter finished before it existed.

## Choices from the wiki (chapters 1-3)

**Choices (wiki).** Chapters 1-3 only: the wiki has no pages from 第3章前編 (chapter 4) on; its indexes stop at 新章1
   (checked 2026-11-29). For chapter 4 and later skip this step: the gains come from the points bar (`apply_rewards`).
   - **The list:** the chapter's Gamerch episode pages. The series index is linked from
     https://gamerch.com/re-zero-rezelos/entry/185359; 新章1's index is entry/187395. A web-reading agent transcribes
     them into `archive/external/choices_chN.json` in chapter 2's schema:
     - `episode`, `section` (the scene name), `choice`, `left`, `right`;
     - gains as [知力,勇気,ノリ,魅力], or null;
     - `mapping`, `note`, `source`.

     Its output is a candidate list; the arrows decide.
   - **`EPISODE_SECTIONS_CHN`** in `reconcile_choices.py`: episode key -> sections, from the master data's section names
     (route + 第N話). Add the chapter to the `--chapter` map.
   - **The run:**
     1. `reconcile_choices.py --chapter N --requests archive/detect/arrow_requests_chN.json --out <scratch>` (a dry run).
     2. `detect_arrows.py archive/detect/arrow_requests_chN.json archive/detect/arrows_chN.json` (a few minutes).
     3. `reconcile_choices.py --chapter N --arrows archive/detect/arrows_chN.json`, which replaces the chapter's entries
        in `choices_wiki.json`.

     Then read `arrows_check` (chapter 3: 70 match, 0 conflicts) and the wiki-only and ours-only counts.

## Chapter-1-only code found while setting this up

| Where | What | Fixed? |
| --- | --- | --- |
| `viewer/tools/build_data.py` | reference timelines from `playlist_sb.txt` and `scene_cards_sb.json` only: later chapters' recordings had no timeline, so no frame store, detection or comparison | yes: every `playlist_sb_ch*.txt`, `scene_cards_sb_ch*.json` |
| `analysis/scripts/audio_cache.py` | recordings from `ch00*` sections only (events `ch910`+ missed) | yes: `ch*` |
| `analysis/scripts/verify_text.py` | native originals only in `archive/recordings_sb` (chapter 1's 35) | yes: falls back to `E:/Projects/rezelos/recordings_sb` |
| `reconcile_choices.py`, `fog_episodes.py`, `apply_detections.py` (wiki by section) | chapter 1's wiki list and hand-listed fog episodes | partly: per chapter (`--chapter`); the wiki list and real fog episodes stay manual |
| `motion_traj.py` `section_lines` | `ch001_*` | no: used by the evaluation sets only, not by `check` |
| `detect_points.py` | re-read every rebuilt section: 8.7 min, and its chapter-1 readings drift a little, so the lock stopped the apply (sections 1002, 1003, 1045) | yes: given section files, it reads those only and merges |
| `check_empty_settled.py` | re-checked every section; its OpenCV seeks vary slightly, so chapter 1 moved (1003, 1009) | yes: given section files, those only, merged |
| `apply_detections.py` | publishes only the sections that have an annotated copy (`finalize_rebuild.py` made it) | `chapter_pipeline.py` places the annotated copy at publish |
| `audio_fp.py` users (`detect_bgm`, `detect_sfx`, `detect_sfx_residual`, `score_voice_gaps`, `locate_voices`) | need scipy, which the venv lacks | run on the system Python |

## Test on section 2512 (2026-11-20)

Run as `chapter_pipeline.py run 2 --sections 2512 --verbose`, then restored from its backup. The runs stopped twice
on chapter-1 drift (above) and resumed after each fix, the finished stages skipped.

**Time per stage** (65 lines, one recording):

| Stage | Time |
| --- | --- |
| publish | 12 s |
| backgrounds and points | 1.1 min |
| frame store | 6 s |
| cards | 0.4 min |
| motions | 3.3 min |
| audio | under 1 min |
| effects | 18 s |
| text | 34 s |
| final | 6 s |

`diff_fields.py` showed the 6,784 chapter 0-1 lines unchanged.

**Results.**
- Backgrounds: every line has one.
- Points: 50/67 sightings read.
- Text: 45 verified, 10 corrected (9 to apply, 1 for review).
- Music: 2 segments.
- Effects: 3 confirmed hits.
- Cards:
  - a card on 89% of lines (chapter 1: 86%); median score 0.84 (0.89);
  - median margin over the runner-up 0.004 (0.038). The margin is low mostly between near-identical models: subaru01 /
    subaru_petelgeuse01 and beatrice01 / beatrice_after20y01.
- Motions: median lead 0.0044 (chapter 1: 0.0082). A single ×5 sighting per line, where chapter 1 also has the
  くりあ ×1 recordings.

**Compared with the recording** (`run.mjs compare 2512:1-40`, contact sheet looked at line by line):
- Backgrounds, characters, outfits, text and bubbles match.
- Same differences as chapter 1's straightbet scenes:
  - poses (the recording's act pose against the viewer's);
  - the character slightly larger in the recording;
  - a sepia flashback filter not drawn (line 13).
- Scores against chapter 1's straightbet reports:

| Report | scene | card | face | bubble | text |
| --- | --- | --- | --- | --- | --- |
| 2512 1-40 | 0.61 | 0.68 | 0.68 | 0.81 | 0.99 |
| 1003 | 0.66 | 0.63 | 0.50 | 0.79 | 0.98 |
| 1004 (578 lines) | 0.60 | - | - | 0.79 | 0.99 |
| 1006 | 0.40 | 0.33 | 0.30 | 0.84 | 0.98 |

  The best-fitting zoom is 1.111, as for chapter 1's straightbet recordings.

## Chapter 2, full run (2026-11-20)

46 sections, 7,467 lines, 46 recordings. The run began at 09:30 and finished at 15:06. One stop: the background check failed on section
2063. Its switches were real (an event-picture sequence, one picture per line), so the check no longer counts switches
to `adv_pic_*` (0f7d170). After the restart the stages already done were skipped.

| Stage | Time |
| --- | --- |
| publish | 0.7 min |
| effects | 21 min |
| audio | 71 min |
| text | 89 min |
| frame store | 24 min (134,049 frames, 0 failed) |
| cards | 24 min |
| motions | 152 min |
| final | 0.1 min |

| Measure | Chapter 2 | Chapter 1 |
| --- | --- | --- |
| cards: median score | 0.861 | 0.889 |
| cards: median margin over the runner-up | 0.025 | 0.038 |
| cards: lines below 0.8 | 30% | 24% |
| cards: `check_detect --cards` | 138/138 ok | 102/102 ok |
| motions: lead quartiles | 0.0013 / 0.0038 / 0.0090 | 0.0032 / 0.0091 / 0.0224 |
| motions: lines given an act | 66% | 52% |
| text: verified / corrected / unresolved | 73% / 18% / 9% | 69% / 17% / 13% (straightbet 9%) |
| points: readings rejected | 0 | 0 |
| `check_structure` hard errors | 0 | 2 |

- Cards are a little weaker than chapter 1's, as the 2512 test showed. Near-identical outfit models are the usual
  runner-up.
- Motion leads are about half of chapter 1's. Every line has a single ×5 sighting; chapter 1 also has the くりあ ×1
  recordings. 5,509 of the motions applied are marked "low: below lead", so they are the first candidates for review.
- Lines given an act are up from 52% to 66%. Some of that may be weak sightings picking an act over idle. A compare
  of a few scenes will show it.
- The cards log's "motion failed to load …__default" warnings are known. Chapter 1's run had 451, and the strict render
  skips those candidates.
- In `diff_fields`, chapter 1 lines moved since the publish backup: 16 lines removed and about 65 overrides. These are
  the override reviews committed at the same time by another session (1005, 1012, 1019, 1020 and partial-copy
  removals), not this pipeline.

## Making the voices, commands and variants stages automatic (2026-11-20)

Problems found while running them on chapter 2, and the fixes:
- **A full re-decide would move chapter 1.** `barks.json`, `commands.json` and the voice overlays name lines by
  (section, scenario id), and the overrides' `remove` shifts a locked chapter's ids. A full `detect_barks.py decide`
  moved 627 chapter-1 cues. A full `detect_commands.py` and `detect_cutin.py` rewrite left 94 of chapter 1's 514
  command entries, and `review_commands.py` stopped on the id mismatch.
  - Fix: every one of these stages takes only its chapter's entries and keeps the rest (`decide --chapter N`,
    `VOICE_CHAPTER=N`, the commands merge in `chapter_pipeline.py`).
  - `review_commands.py` (the reviewed classes) is part of the manual review.
- **Pipeline data in old sessions' temp folders.** The survey tracks, the effect strips and the cut-in textures were
  kept there, and the 8 くりあ tracks and the textures were already gone. All three now live in `archive/work/`
  (git-ignored), and the commands stage remakes missing tracks and textures.
- **Steps the batch never ran.**
  - `survey_events.py features` was missing, so chapter 2 got no effect events.
  - The voice clips were not cached (`audio_cache.py rec` only), so the residuals kept the story voices. 9,392 clips
    were decoded; the residuals of all 106 straightbet recordings were rebuilt.
- **`detect_cutin.py` dropped what it could not re-score.** It re-scored every event and lost those whose strips were
  gone. It now keeps earlier scores.
- **Chapter 1 only:** `locate_grunts.py` and `voice_skeleton.py` read `asr_ch01.json` and `voice_report.json` only.
  They now read every chapter's (`all_asr`, `all_reports`).
