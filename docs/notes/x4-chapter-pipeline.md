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
| variants (GPU) | the act variant tables of the chapter's cards that no table has yet (`run.mjs detect motions=traj&variants=1&only=…`), then `motion_variants.py groups` | `motion_variants.shard_chN.json`, `motion_groups.json` | yes (through the motions' apply) |
| motions (GPU) | `run.mjs detect motions=traj&placement=keep&sightings=all&ss=1&ssres=0.5&smooth=high` (`motion_traj.py check` inside); merged into `motions_d6.json` | `motions_chN.json`, `motions_d6.json` | yes |
| audio | `audio_cache.py` every kind (recordings, and the voice and anime clips the residuals subtract); `detect_bgm.py` and `detect_sfx.py` on the chapter's recordings; `detect_sfx_residual.py`; `score_voice_gaps.py cache` | `bgm_music.json`, `sfx_hits.json` (merged per recording), `sfx_residual.json`, `archive/audio_cache/` | music and effects yes; the rest feeds the manual D7 steps |
| effects | `survey_events.py tracks` and `features` (the per-line survey `detect_fx.py` reads its sightings from); `fx_proxy.py build`; `detect_fx.py events`; `detect_quake.py scan` on the chapter's recordings | `archive/detect/tracks` / survey files, `archive/proxy/`, `fx_events.json`, `quake_events.json` | no: inputs of the manual D4 reviews |
| voices | D7, decided by measured thresholds: `detect_barks.py` on the chapter's recordings and `decide --chapter N`; `locate_grunts.py`, `score_voice_gaps.py score` and `decide` with `VOICE_CHAPTER=N` | `barks.json`, `voice_cues.json`, `voice_grunts.json`, `voice_gap_scores.json`, `voice_gaps.json` (other chapters' entries kept) | yes |
| commands | D4 detectors that decide by their own validated thresholds: `detect_commands.py detect` (setjunction, wipes), `detect_cutin.py commands` (item cut-ins), `review_commands.py`, `check_detect.py`; missing survey tracks and the cut-in textures are made first | `commands_detect.json`, `commands.json`, `fx_cutin.json` | yes |
| text | `verify_text.py run --sections … --native`; `text_fix.py build` with `archive/detect/text_precision.json` (chapter 1's measured table); `text_fix.py sheets` | `text_verify_chN.json`, `text_fix_chN.json`, `archive/detect/text_review_chN/` | no: merging into `text_fix.json` is manual |
| final | `apply_detections.py`; `build_data.py`; `check_structure.py`; `diff_fields.py` against the backup | `structure_chN.json`; the summary in `final.log` | — |

**Where to look.**
- State and logs: `archive/detect/batch/chN/` (`<stage>.done`, `<stage>.log`, `now`, `backup` = the backup folder).
- `batch.bat status` shows the current chapter's line.
- A failed stage stops the lane at that chapter. Read its log, fix, then run `batch.bat` again: stages already done
  are skipped.
- `chapter_pipeline.py status N` lists the stages.

**Order and parallel work.** Three chains run in parallel after publish:
- GPU chain: backgrounds, frame store, cards, variants, motions;
- CPU chain 1: audio, then voices;
- CPU chain 2: effects, then text and commands (commands also waits for cards).

`final` waits for all of them. Applies and the writers of applied files hold one lock, and GPU stages run one at a time.
The reading lane's OCR waits while a chapter's Whisper or detection runs, so the chapter goes first.

**Variants come before motions, and motions run once.** The variant groups (acts whose renders the matcher cannot
tell apart) are read only by `apply_detections.py` (`d6_class`: a motion's lead is measured against the best act of
another group). The detection run does not use them. So the groups are computed right after cards, before the motions'
apply, and a chapter with new models never needs its motions run again (the old step 7 said it did; it was wrong).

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
   - `run.mjs compare` on a few scenes per section (`--port` if 5182 is taken).
   - Lines in the wrong section: a labelless line-1 fork whose branch comes from another section's recording
     (2013 held 2012's 使用人の日々). No step moves them; it needs a rebuild.
2. **Scene connections and wrong lines:** overrides in `analysis/overrides/lines.json`, as `docs/notes/manual-overrides.md`
   describes (links for dead ends, `drop`, line text, cards).
3. **Text fixes.**
   1. Review the sheets in `archive/detect/text_review_chN/`.
   2. Merge `text_fix_chN.json`'s `lines` into `text_fix.json`; `--hold` any that are wrong.
      - `tail_del_other` lines read right on the sheets can be applied, with the sheet as the evidence.
      - `dash` and `weak_evidence` stay unapplied, as in chapters 1-2.
   3. `apply_detections.py`.
4. **Choices.**
   - The wiki list: `archive/external/choices_chN.json` (the chapter's Gamerch episode pages; chapter 2's in
     `docs/notes/x5-ch2-choices-links.md`), and the episode-to-section map in `reconcile_choices.py`
     (`EPISODE_SECTIONS_CHN`, from label votes).
   - `reconcile_choices.py --chapter N --requests archive/detect/arrow_requests_chN.json`, then
     `detect_arrows.py archive/detect/arrow_requests_chN.json archive/detect/arrows_chN.json`, then
     `reconcile_choices.py --chapter N --arrows archive/detect/arrows_chN.json` (replaces the chapter's entries in
     `choices_wiki.json`, keeps the others').
5. **Commands (D4), the reviewed part.** The automatic detectors run in the `commands` stage. Left for review:
   - **Quakes.** `detect_quake.py review --unreviewed`, then verdicts (`check_detect` wants a verdict on every event
     in a line window).
     - The sheets mix every chapter's unreviewed events. Draw the chapter's own with `detect_quake._sheet`.
     - A chapter has hundreds of events. Chapter 2 accepted those in a band fitted on chapter 1's verdicts
       (peak-to-peak <= 11, 6-11 frames, a sample read), and read the rest by eye.
     - The review re-attaches every chapter's events to today's lines: keep the other chapters' entries.
   - **Fog.** `fog_episodes.py` lists the episodes by hand.
     - Read every fog-labelled run on the frames. The background step also labels black screens with a card as fog.
     - A real fog is an `EPISODES` entry. A black screen is a `NOT_FOG` entry with `BLACK`, after which the lines'
       shown cards need a look.
     - Then `fog_states.py`. The script rebuilds every chapter's episodes: keep the other chapters' entries.
   - **Flashes, white sweeps, sound effects.**
     - First `fx_library.py scan --videos <the chapter's recordings> --out archive/detect/fx_scan_chN.json`.
     - Then `fx_review.py flash` (fx_flash02 and fx_flash01), `whites` and `sounds --review`, each with
       `--file` set to that scan. `whites` needs every recording's proxies: limit it to the chapter's.
     - These rewrite their whole overlay. Run them redirected and merge the chapter's lines in
       (`ch2-manual-pass.md`).
     - Starbursts (flash01 or flash03) have no call.
   - **Then** `review_commands.py`, keeping the other chapters' entries of `commands.json`, and `apply_detections.py`.
6. **Audio (D7), the reviewed part.** Voice cues, grunts and gap clips run in the `voices` stage. Music stops and gaps
   (`music_stops.py`, `music_gaps.py`) read the くりあ recordings only, so they have nothing to do for a straightbet-only
   chapter.
7. (Motion variant groups: now the `variants` stage.)
8. **Viewer locks (play mode).** `build_data.py` writes `data/progression.json` from the master data for every chapter
   (`docs/notes/viewer-locks-chart.md`): section conditions, choice keys, chapter conditions. Whether they work depends
   on the rebuild, so check the chapter after steps 2-4. Its `progression:` line must show nothing for the chapter:
   - **`no END on the route: S asks for R cleared on X`.** No reachable END of section R is in a scene of route X, so S
     stays locked for good. Usual causes:
     - a route choice the build read as a plain line, its path running straight into the other route's scene (a
       `setjunction` line with one branch; the frames show 分岐発生 and the banner 「…へ移行」 after the pick). Fix: a
       `choices` override, a `finish` on the last line of the route that ends there, and `remove` for the choice's
       replay copy;
     - lines tagged with the wrong scene, because the scene card was not read: a `scene_tags` override.
   - **`key locks nothing: K`.** The key's choice is missing or not a choice in the rebuild, or the option's path does not
     enter the key's target scene within 8 lines. The key's `source` and `target` (scene ids) and the wiki's route notes
     (「route: A / B」) say which option it is. The same fixes apply. A path the recordings never played cannot be
     locked; list it.
   - **Stat locks** (unlock_type 2, 「ノリ 75以上で選択可能」) name no scene. Where the recording shows an option locked
     (lock icon, 開放条件が未達成です), give that option `"key": <id>` in its `choices` override.
   - Then rebuild the viewer data. In play mode (`run.bat`, story locks on), check the chapter's chart:
     - each locked option shows its lock and panel;
     - clearing a section on each route opens the sections the chart says.

   Chapter 2's pass is in `viewer-locks-chart.md` ("Chapter 2").
9. **Check, lock and commit.**
   - Before applying, make sure no review tool rewrote another chapter. `fog_episodes.py`, `detect_quake.py review`,
     `fx_review.py flash / whites / sounds` and `review_commands.py` re-derive or drop every chapter's entries. Keep
     the other chapters' entries from the backup and take the chapter's own: `ch2-manual-pass.md`, "Gaps". The lock
     catches it, but only at the apply.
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
