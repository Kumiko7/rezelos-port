# X4: a chapter's automated heavy stages, and what stays manual (2026-11-19)

`batch.bat` runs chapters 2-8 through the machine-heavy part of the pipeline, one chapter at a time, in order. A
chapter is finished before the next one starts. This note is the checklist for each chapter: what the batch has done,
and what a session still has to do by hand.

## What the batch does (automated)

The **chapters** lane (`analysis/scripts/batch.sh`):
1. Waits until all of the chapter's straightbet recordings are read. The reading lane reads them in parallel.
2. Builds the chapter, staged: `build_chapter.sh N`, into `archive/scenario_build_chN`.
3. Runs `analysis/scripts/chapter_pipeline.py run N`.

| Stage | What runs | Writes | Applied? |
| --- | --- | --- | --- |
| publish | backup to `archive/backup/chN_publish_<stamp>/`; the staged build copied into `archive/scenario_build`; `apply_detections.py`; `build_data.py`; `check_structure.py` | `archive/scenario`, `archive/rebuild/annotated`, the viewer's data; `structure_chN_published.json` | the chapter becomes "rebuilt" in the viewer |
| backgrounds | `detect_bg.py` on the chapter's sections; `detect_points.py`; `check_detect.py --bg --points` | `bg.json`, `points.json` | yes |
| frame_store | `frame_store.py build <the chapter's recordings>` | `archive/frames/` | (cache) |
| cards (GPU) | `run.mjs detect placement=keep` (`check_detect.py` inside); merged into `cards.json`; `check_empty_settled.py` | `cards_chN.json`, `cards.json`, `empty_settled.json` | yes |
| motions (GPU) | `run.mjs detect motions=traj&placement=keep&sightings=all&ss=1&ssres=0.5&smooth=high` (`motion_traj.py check` inside); merged into `motions_d6.json` | `motions_chN.json`, `motions_d6.json` | yes |
| audio | `audio_cache.py rec`; `detect_bgm.py` and `detect_sfx.py` on the chapter's recordings; `detect_sfx_residual.py`; `score_voice_gaps.py cache` | `bgm_music.json`, `sfx_hits.json` (merged per recording), `sfx_residual.json`, `archive/audio_cache/` | music and effects yes; the rest feeds the manual D7 steps |
| effects | `survey_events.py tracks`; `fx_proxy.py build`; `detect_fx.py events`; `detect_quake.py scan` on the chapter's recordings | `archive/detect/tracks` / survey files, `archive/proxy/`, `fx_events.json`, `quake_events.json` | no: inputs of the manual D4 reviews |
| text | `verify_text.py run --sections … --native`; `text_fix.py build` with `archive/detect/text_precision.json` (chapter 1's measured table); `text_fix.py sheets` | `text_verify_chN.json`, `text_fix_chN.json`, `archive/detect/text_review_chN/` | no: merging into `text_fix.json` is manual |
| final | `apply_detections.py`; `build_data.py`; `check_structure.py`; `diff_fields.py` against the backup | `structure_chN.json`; the summary in `final.log` | — |

**Where to look.**
- State and logs: `archive/detect/batch/chN/` (`<stage>.done`, `<stage>.log`, `now`, `backup` = the backup folder).
- `batch.bat status` shows the current chapter's line.
- A failed stage stops the lane at that chapter. Read its log, fix, then run `batch.bat` again: stages already done
  are skipped.
- `chapter_pipeline.py status N` lists the stages.

**Order and parallel work.** Three chains run in parallel after publish:
- GPU chain: backgrounds, frame store, cards, motions;
- CPU chain 1: audio;
- CPU chain 2: effects, then text.

`final` waits for all three. Applies and the writers of applied files hold one lock, and GPU stages run one at a time.
The reading lane's OCR waits while a chapter's Whisper or detection runs, so the chapter goes first.

**Safety.**
- `apply_detections.py` refuses any change to chapters 0-1 (the lock).
- Results are merged into the applied files per section or per recording, so another chapter's entries stay as they
  were.
- The publish backup restores everything: `chapter_pipeline.py restore <backup dir>`.

## What stays manual, per chapter

In roughly this order, after the chapter's lane stage shows `finished`:

1. **Look at the chapter.**
   - `check_structure.py archive/scenario --chapter N` (or `structure_chN.json`);
   - `find_dead_ends.py --sections …`;
   - `run.mjs compare` on a few scenes per section.
2. **Scene connections and wrong lines:** overrides in `analysis/overrides/lines.json`, as `docs/notes/manual-overrides.md`
   describes (links for dead ends, `drop`, line text, cards).
3. **Text fixes.**
   1. Review the sheets in `archive/detect/text_review_chN/`.
   2. Merge `text_fix_chN.json`'s `lines` into `text_fix.json`; `--hold` any that are wrong.
   3. `apply_detections.py`.
4. **Choices.**
   - `reconcile_choices.py` and the wiki choice list: chapter 1 only so far (it globs `ch001_s*`, and the wiki list
     covers chapter 1). A later chapter needs its wiki list in `archive/external/` and the section map in
     `reconcile_choices.py`.
   - `detect_arrows.py` from its requests.
5. **Commands (D4).**
   - `detect_commands.py detect`; `detect_cutin.py commands`;
   - `fog_episodes.py`: its episodes are chapter 1's, listed by hand; a new chapter's fog needs adding;
   - `detect_quake.py review` (`--unreviewed`, then verdicts);
   - `fog_states.py`; `review_commands.py`;
   - `fx_library.py scan` and `fx_review.py` for cut-ins and ranks.

   Then `apply_detections.py`. The order is in `docs/findings.md` ("Re-running the pipeline", step 7).
6. **Audio (D7).**
   - Voice cues: `detect_barks.py`, then `decide`.
   - Grunts: `locate_grunts.py`.
   - Unplaced clips: `score_voice_gaps.py score` / `decide`.
   - Music stops and gaps: `music_stops.py`, `music_gaps.py`.

   Each has a review in `docs/notes/d7-audio*.md`.
7. **Motion variant groups**, if the chapter brings new models: `run.mjs detect "motions=traj&variants=1&…"` and
   `motion_variants.py groups`. Then re-run motions for the chapter (delete `motions.done`, run the batch).
8. **Check, lock and commit.**
   - `apply_detections.py` twice; the second run changes nothing.
   - `check_structure.py`.
   - `diff_fields.py` against the publish backup.
   - Extend the lock to the chapter if wanted: `LOCKED` in `apply_detections.py`, then `--relock`.
   - Commit.

## Chapter-1-only code found while setting this up

| Where | What | Fixed? |
| --- | --- | --- |
| `viewer/tools/build_data.py` | reference timelines from `playlist_sb.txt` and `scene_cards_sb.json` only: later chapters' recordings had no timeline, so no frame store, detection or comparison | yes: every `playlist_sb_ch*.txt`, `scene_cards_sb_ch*.json` |
| `analysis/scripts/audio_cache.py` | recordings from `ch00*` sections only (events `ch910`+ missed) | yes: `ch*` |
| `analysis/scripts/verify_text.py` | native originals only in `archive/recordings_sb` (chapter 1's 35) | yes: falls back to `E:/Projects/rezelos/recordings_sb` |
| `reconcile_choices.py`, `fog_episodes.py`, `apply_detections.py` (wiki by section) | chapter 1's wiki list and hand-listed fog episodes | no: manual steps above |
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
