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
| effects | `survey_events.py tracks` and `features` (the per-line survey `detect_fx.py` reads its sightings from); `fx_proxy.py build`; `detect_fx.py events`; `detect_quake.py scan`, `fx_library.py scan` on the chapter's recordings | `archive/detect/tracks` / survey files, `archive/proxy/`, `fx_events.json`, `quake_events.json`, `fx_scan_chN.json` | no: inputs of the reviews |
| voices | D7, decided by measured thresholds: `detect_barks.py` on the chapter's recordings and `decide --chapter N`; `locate_grunts.py`, `score_voice_gaps.py score` and `decide` with `VOICE_CHAPTER=N` | `barks.json`, `voice_cues.json`, `voice_grunts.json`, `voice_gap_scores.json`, `voice_gaps.json` (other chapters' entries kept) | yes |
| commands | D4 detectors that decide by their own validated thresholds: `detect_commands.py detect` (setjunction, wipes), `detect_cutin.py commands` (item cut-ins), `review_commands.py`, `check_detect.py`; missing survey tracks and the cut-in textures are made first | `commands_detect.json`, `commands.json`, `fx_cutin.json` | yes |
| text | `verify_text.py run --sections … --native`; `text_fix.py build` with `archive/detect/text_precision.json` (chapter 1's measured table); `text_fix.py sheets`; `text_fix.py merge` into `text_fix.json` (reviewed entries kept) | `text_verify_chN.json`, `text_fix_chN.json`, `archive/detect/text_review_chN/`, `text_fix.json` | yes; the held lines go to the Haiku stage |
| reviews (2026-11-22) | per chapter, other chapters' entries kept: `detect_quake.py review --band`, `fx_review.py flash --auto` (fx_flash02, fx_flash01), `whites --auto`, `sounds --review`, `fog_episodes.py`, `fog_states.py`, `review_commands.py` | `quake_review.json`, `fx_flash_review.json`, `fx_white_review.json`, `fx_sound_review.json`, `fog.json`, `commands.json` | the measured rules yes; the rest goes to the Haiku stage |
| final | `apply_detections.py`; `build_data.py`; `check_structure.py`; `diff_fields.py` against the backup; `chapter_report.py N` | `structure_chN.json`; the summary in `final.log`; `batch/chN/report.txt` | — |

**Where to look.**
- State and logs: `archive/detect/batch/chN/` (`<stage>.done`, `<stage>.log`, `now`, `backup` = the backup folder).
- `batch.bat status` shows the current chapter's line.
- A failed stage stops the lane at that chapter. Read its log, fix, then run `batch.bat` again: stages already done
  are skipped.
- `chapter_pipeline.py status N` lists the stages.

**Order and parallel work.** Three chains run in parallel after publish:
- GPU chain: backgrounds, frame store, cards, variants, motions;
- CPU chain 1: audio, then voices;
- CPU chain 2: effects, then text and commands (commands also waits for cards), then reviews.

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

Rewritten 2026-11-22 after the triage (`x4-manual-triage-plan.md`): the merges, the measured review rules and the
report are now pipeline stages, and the open review items go to the Haiku stage after the lock. In order, after the
chapter's lane shows `finished`:

1. **Read the report.** The final stage writes `archive/detect/batch/chN/report.txt` (`chapter_report.py N`):
   - `structure`: check_structure's hard errors;
   - `dead ends`: gaps (a FINISH no recording carried on) and unreachable lines, from `find_dead_ends.py`; a FINISH in an
     END scene (`is_end`) counts as a route's ending unless a sibling branch has its twin;
   - `progression`: route conditions no reachable END meets, choice keys that lock nothing (step 5);
   - `wrong section`: lines whose every sighting comes from recordings titled as another section (playlist title →
     section). The fix is a rebuild (`scene_cards.py`, the build rules), not an override. Chapter 3's first run lists
     187 lines of 第12話 filed under 3046-3049;
   - `left to review`: what the Haiku stage gets (step 6).
   - Also `run.mjs compare` on a few scenes per section (`--port` if 5182 is taken).
2. **Scene connections and wrong lines:** overrides in `analysis/overrides/lines.json`, as `docs/notes/manual-overrides.md`
   describes (links for gaps, twins and parallel replies, `drop`, line text, cards). Route ends before a reload are a
   build rule now (`build_sections.py`, 2026-11-22): the reloaded choice joins its first showing and the route's last
   line ends. Route choices read as plain lines are still found by hand: a `setjunction` line with one branch, option
   labels in `_src.choices`, a later copy of the line followed by another path; the fix is a `choices` override.
   - **Chapter-wide problems are fixed once, here, not left to the per-line Haiku stage.** When the same wrong value
     shows up across many scenes (an outfit look-alike, a background the detector keeps picking), count it by scene,
     look at a contact sheet with a frame or two per scene, and fix it with one rule-like override: `outfit_swaps`
     (a model for another over a glob of sections) or `scenes` (an outfit for a scene). Exceptions the sample missed
     are rare and the Haiku stage still finds them line by line. Chapter 3: subaru_gown01 -> subaru_prison01 on
     1,261 lines (57 scenes sampled, all stripes). Also count each speaker's cast across the chapter: a speaker shown as
     several models is usually one look-alike (chapter 3: 痩せた囚人 as Subaru, Tibby as Ram; `outfit_swaps` with
     `speaker`).
3. **Choices (wiki).**
   - The wiki list: `archive/external/choices_chN.json` (the chapter's Gamerch episode pages; chapter 2's in
     `docs/notes/x5-ch2-choices-links.md`), and the episode-to-section map in `reconcile_choices.py`
     (`EPISODE_SECTIONS_CHN`, from label votes).
   - `reconcile_choices.py --chapter N --requests archive/detect/arrow_requests_chN.json`, then
     `detect_arrows.py archive/detect/arrow_requests_chN.json archive/detect/arrows_chN.json`, then
     `reconcile_choices.py --chapter N --arrows archive/detect/arrows_chN.json` (replaces the chapter's entries in
     `choices_wiki.json`, keeps the others').
4. **Fog episodes.** Real fog episodes (the fog darkening over a scene, lasting to its end) are `EPISODES` entries in
   `fog_episodes.py`, read on the frames. Single labels that are black screens with a card are decided in the Haiku
   stage (`fog_review.json`). A rule "no level event → black screen" was tried and dropped (1025 and 1026 fog in from
   black with no level event).
5. **Viewer locks (play mode).** `build_data.py` writes `data/progression.json` from the master data for every chapter
   (`docs/notes/viewer-locks-chart.md`). The report's `progression` lines must be empty for the chapter:
   - **`no END on the route: S asks for R cleared on X`.** No reachable END of section R is in a scene of route X, so S
     stays locked for good. Usual causes:
     - a route choice the build read as a plain line (step 2): a `choices` override, a `finish` on the last line of
       the route that ends there, and `remove` for the choice's replay copy;
     - lines tagged with the wrong scene, because the scene card was not read: a `scene_tags` override.
   - **`key locks nothing: K`.** The key's choice is missing or not a choice in the rebuild, or the option's path does not
     enter the key's target scene within 8 lines. The key's `source` and `target` (scene ids) and the wiki's route notes
     (「route: A / B」) say which option it is. A path the recordings never played cannot be locked; list it.
   - **Stat locks** (unlock_type 2, 「ノリ 75以上で選択可能」) name no scene. Where the recording shows an option locked
     (lock icon, 開放条件が未達成です), give that option `"key": <id>` in its `choices` override.
   - Then rebuild the viewer data and, in play mode (`run.bat`), check that each locked option shows its lock and that
     clearing a section on each route opens what the chart says.
6. **Check, lock and commit.**
   - The review tools now take `--chapter N` and keep every other chapter's entries; no merge by hand.
   - `apply_detections.py` twice; the second run changes nothing. `check_structure.py`; `diff_fields.py` against the
     publish backup.
   - Extend the lock to the chapter: `LOCKED` in `apply_detections.py`, then `--relock`. Commit.
7. **Haiku stage (after the lock), per section** (`docs/notes/override-review.md`, `review_brief.md`): `review_lines.py
   prefill` flags the held text fixes (with the proposed text) and the undecided fog labels; `events` and `effects`
   draw the open quake, flash, white-sweep, sound and fog items; `verdict` decides them. `export` writes the line
   overrides and `quake_verdicts.json`, `effect_verdicts.json`, `fog_verdicts.json`, which a stronger model checks and
   feeds to `detect_quake.py review --verdicts`, `fx_review.py ... --verdicts`, `fog_episodes.py --review`, then
   `review_commands.py --chapter N`, the apply and `--relock`.

Now automatic (for reference): the text merge (`text` stage, `text_fix.py merge`; `dash` lines stay unapplied), the
effect library scan (`effects` stage), and the `reviews` stage: quake band and clip-line rejects, whole-panel flash02,
white runs before a scene card as title transitions, sound candidates, `fog_episodes.py` / `fog_states.py` /
`review_commands.py` for the chapter. Music stops and gaps read the くりあ recordings only, so they have nothing to do
for a straightbet-only chapter; motion variant groups are the `variants` stage.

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
