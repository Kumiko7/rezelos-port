# X4: a chapter's automated heavy stages, and what stays manual (2026-11-19, updated 2026-11-29)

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
| tags (GPU, 2026-11-25) | `detect_tags.py`: the card and outfit per line by the tagger (docs/notes/match-algorithms.md); wins over cards where it decides | `card_tags.json` | yes |
| states (GPU, 2026-11-25) | `detect_states.py`: face, motion, act + face combinations, options (a collar off); wins over motions where it decides | `states.json` | yes |
| audio | `audio_cache.py` every kind (recordings, and the voice and anime clips the residuals subtract); `detect_bgm.py` and `detect_sfx.py` on the chapter's recordings; `detect_sfx_residual.py`; `score_voice_gaps.py cache` | `bgm_music.json`, `sfx_hits.json` (merged per recording), `sfx_residual.json`, `archive/audio_cache/` | music and effects yes; the rest feeds the manual D7 steps |
| effects | `survey_events.py tracks` and `features` (the per-line survey `detect_fx.py` reads its sightings from); `fx_proxy.py build`; `detect_fx.py events`; `detect_quake.py scan`, `fx_library.py scan` on the chapter's recordings | `archive/detect/tracks` / survey files, `archive/proxy/`, `fx_events.json`, `quake_events.json`, `fx_scan_chN.json` | no: inputs of the reviews |
| voices | D7, decided by measured thresholds: `detect_barks.py` on the chapter's recordings and `decide --chapter N`; `locate_grunts.py`, `score_voice_gaps.py score` and `decide` with `VOICE_CHAPTER=N` | `barks.json`, `voice_cues.json`, `voice_grunts.json`, `voice_gap_scores.json`, `voice_gaps.json` (other chapters' entries kept) | yes |
| commands | D4 detectors that decide by their own validated thresholds: `detect_commands.py detect` (setjunction, wipes), `detect_cutin.py commands` (item cut-ins), `review_commands.py`, `check_detect.py`; missing survey tracks and the cut-in textures are made first | `commands_detect.json`, `commands.json`, `fx_cutin.json` | yes |
| text | `verify_text.py run --sections … --native`; `text_fix.py build` with `archive/detect/text_precision.json` (chapter 1's measured table); `text_fix.py sheets`; `text_fix.py merge` into `text_fix.json` (reviewed entries kept) | `text_verify_chN.json`, `text_fix_chN.json`, `archive/detect/text_review_chN/`, `text_fix.json` | yes; the held lines are decided in the manual pass (step 6) |
| reviews (2026-11-22) | per chapter, other chapters' entries kept: `detect_quake.py review --band`, `fx_review.py flash --auto` (fx_flash02, fx_flash01), `whites --auto`, `sounds --review`, `fog_episodes.py`, `fog_states.py`, `review_commands.py` | `quake_review.json`, `fx_flash_review.json`, `fx_white_review.json`, `fx_sound_review.json`, `fog.json`, `commands.json` | the measured rules yes; the rest is decided in the manual pass (step 6) |
| textq (GPU, 2026-11-25) | `verify_choices.py` (choice labels and replies), then `text_qwen.py run` on the flagged lines and `choices` on the choices (docs/notes/text-qwen.md) | `choice_verify_chN.json`, `text_qwen.json`, `choice_text.json` | what passes the comparator, yes; the rest stays flagged |
| final | `apply_detections.py`; `build_data.py`; `check_structure.py`; `diff_fields.py` against the backup; `chapter_report.py N` | `structure_chN.json`; the summary in `final.log`; `batch/chN/report.txt` | — |

**Where to look.**
- State and logs: `archive/detect/batch/chN/` (`<stage>.done`, `<stage>.log`, `now`, `backup` = the backup folder).
- `batch.sh status` (or `batch.bat status` from a Windows shell) shows each lane and chapter.
- **Minor failures are flagged, not fatal (2026-11-29).** A `check_detect.py` check that fails on at most `MINOR_ITEMS` (2)
  single items flags them: one to two sections (cards, backgrounds, points), cut-in events (doubtful band, close runner-up)
  or setjunction lines. The results are kept, the items print as `FLAG` lines, and the exit status is 3. `run.mjs` passes it
  through, and `chapter_pipeline.run()` counts it as success, appending the items to `chN/flags.txt` (`batch.sh status`
  shows the count). More items, or a run-wide check (overall card confidence, quake calibration, arrows, wipes), still fail.
- **A failed stage stops only what needs it.** Inside the chapter every stage that does not depend on it keeps running.
  Then the chapter is recorded as stopped, and the lane goes on with the next chapter. A failed build, rematch, retext or
  unread recordings do the same. The lane ends with `finished … with stopped chapters: chN …`.
  - Read the end of its log (`<stage>.log`), fix the cause, then run `batch.sh start chapters` (or `batch.bat`): finished
    chapters are skipped, and the stopped one carries on from its failed stage.
  - Stages already done are skipped. The backgrounds, cards and motions stages keep a `.detected` mark, so a failed check
    reruns only the check.
  - A motions run that dies partway (2026-11-27, chapter 5: two of the four pages failed with "Failed to fetch" after
    about 70 minutes; their sections ran clean on their own) leaves `motions_chN.shard*.json`. Each page saves after
    every section, so the next start keeps those sections and detects only the missing ones. It then merges them and
    runs `motion_traj.py check` on the whole chapter.
  - A failing check may be about another chapter's data (see Safety).
- `chapter_pipeline.py status N` lists the stages.

**Order and parallel work.** Three chains run in parallel after publish:
- GPU chain: backgrounds, frame store, cards, tags, variants, motions, states;
- CPU chain 1: audio, then voices;
- CPU chain 2: effects, then text and commands (commands also waits for cards), then reviews.

`final` waits for all of them. Applies and the writers of applied files hold one lock, and GPU stages run one at a time.
The reading lane's OCR waits while a chapter's Whisper or detection runs, so the chapter goes first.

**Variants come before motions, and motions run once.** The variant groups (acts whose renders the matcher cannot
tell apart) are read only by `apply_detections.py` (`d6_class`: a motion's lead is measured against the best act of
another group). The detection run does not use them. So the groups are computed right after cards, before the motions'
apply, and a chapter with new models never needs its motions run again.

**Safety.**
- `apply_detections.py` refuses any change to a locked chapter (`LOCKED`: chapters 0-4 since 2026-11-29).
- The quake verdict checks (`check_detect.py` in the backgrounds, commands and reviews stages) allow open events in
  their own chapter and in every chapter whose lane finished its reviews stage, whose leftovers wait for the manual pass
  (`open_quakes`). On 2026-11-23 chapter 4's backgrounds check had failed on chapter 3's 105 open events.
- Results are merged into the applied files per section or per recording, so another chapter's entries stay as they
  were.
- The publish backup restores everything: `chapter_pipeline.py restore <backup dir>`.

## What stays manual, per chapter

The worked examples are the chapters' notes: `ch4-manual-pass.md` (the latest: the `manual_pass.py` tools, the missing
lines, the effect review in the pass), `ch3-manual-pass.md`, `ch2-manual-pass.md`. In order, after the chapter's lane
shows `finished`. Back up `archive/rebuild/annotated`, `archive/scenario` and `analysis/overrides/lines.json` first
(`archive/backup/chN_manual_<stamp>/`). Override scripts that name lines read ids and sightings from that backup, since
a `remove` takes a line out of the current files.

**Cheap checks first.** Everything here is decided on contact sheets of frames (`review_lines.py frames <video> <t0>
<t1>`, or `rl.grab(video, t, path)` for one frame per line, 1 s in). A sheet of every line in question takes a minute;
nothing here needs a detector rerun.

**`manual_pass.py`** (2026-11-29, from chapter 4's pass) does the repetitive part:
- `units <video> <t0> <t1>`: the OCR units in a span. Read this before any frame: it shows the recorder's reloads (a
  choice line's text again), Complete screens, battles (speaker 「X.0」 / 「X25」, WAVE, VICTORY) and lines the build
  lost, in seconds;
- `ends N`: every dead end with its lines and the units from the line to the next one the recording plays;
- `sheet <out> <section>:<a>-<b> | label|video|t ...`: a frame per line;
- `fog N`, `unmatched N`: the sheets of steps 4 and 2 (undecided fog labels with two lines either side; the cards
  the matchers never ran on);
- `junk N`: battle screens, Complete / flow chart screens, empty texts, cleared junk speakers;
- `stack` and `verdicts`: step 6's review sheets five at a time, and its verdicts from a text file.

1. **Read the report.** `chapter_report.py N` (the final stage writes `archive/detect/batch/chN/report.txt`; run it
   again after each step). The report does not list the items a check flagged instead of failing: those are in
   `archive/detect/batch/chN/flags.txt`, one line each with its stage. Check each on the frames, and fix it by
   override or as a detector fix, or note it as right.
   - `structure`: check_structure's hard errors (`check_structure.py --chapter N`; without `--chapter` it reads
     chapters 0-1 only);
   - `dead ends` (`find_dead_ends.py --sections …`): `gap` = a FINISH no recording carried on; `end` = a FINISH in an
     END scene (`is_end`), a route's own ending even when later-numbered scenes follow, unless a sibling branch holds
     its twin; `jump` = the route goes on in another section;
   - `progression`: route conditions no reachable END meets, keys that lock nothing (step 5);
   - `wrong section`: lines whose every sighting is in recordings titled as another section. The fix is a rebuild
     (`scene_cards.py`, the build rules), placing only the sections that change (chapter 3's 第12話: 7 of 25);
   - `left to review`: what step 6 decides.
   - The report's `structure` line reads `archive/detect/structure_chN.json`, which only the final stage writes: run
     `check_structure.py --chapter N --json archive/detect/structure_chN.json` after a change, or the report shows the
     lane's old count.
   - **A whole scene missing** (`c6_missing` with no detail, "scene 10 霧"): its title card was not read, so no section
     took its lines (4061: a one-character title read 「家」, no route row). Check the recording's first seconds with
     `manual_pass.py units`. Fix: the card in `analysis/overrides/scene_cards.json`, `scene_cards.py` for the chapter
     (only that recording may change), a staged build, and the one section placed (`ch4-manual-pass.md`, "4061").
   - A section outline helps: one row per linear run, with scene, route, END, branches and option labels (a dozen
     lines of script over the annotated file and `AdventureScene`).
2. **Scene connections and wrong lines:** overrides in `analysis/overrides/lines.json` (`manual-overrides.md`).
   - **Phone captures first (chapter 5 on, 2026-12-01):** `detect_partial.py N` (lines caught while they typed; the
     apply removes them; not a pipeline stage) before reading gaps and forks.
   - **Gaps:** a twin on the sibling branch (link to the line after it); parallel replies; a lost link (the recording
     plays straight on: link it, and `drop` the false fork the build made). A route path that is not an END scene
     rejoins where its last line's twin is (3021's オットー / リカード paths -> scene 40).
     - A path that ends in a Complete screen ends its scene: link it to the next scene's card line (4012:66).
     - Parallel replies: link A's last line to the first line that answers either option. The finder's
       `recording next` names where the recording went: a lower line id there is the recorder's reload.
   - **A repeated reading merged into its earlier copy** (2026-11-29). A line said twice in a scene (4031's
     「そろそろ…」, 4062's 「ラムに妹なんていないわ」, a crowd chant three times) keeps one line: the second showing's
     sighting goes into the first's copies, and the first gets a labelless branch to where the second led. Signs: a
     labelless fork whose far branch's line plays right after a dead end (`recording next`). Fix: an `insert` of the
     second showing after the dead end with `to` (the line it leads to), and `drop` the fork.
   - **A replayed choice read as one** (`c3a_replay` hard error: "same as N"): the first showing's options all lead to
     the first option's line, and the replay copy (after the first option's path) leads to the second. Fix: a `choices`
     override on the first with both targets, a twin link for the first path's end (`"branch": 0`), `remove` the copy.
   - **Not lines**: battle callouts and skill names (speaker 「X.0」 / 「X25」), the flow chart screen (「Complete」 with
     an episode name). `manual_pass.py junk N` lists them; `remove`. Junk speakers on narration boxes are cleared by a
     rule in the apply (`clean_speakers`); a real-looking wrong name (「スパル」, a name on a time caption) by line.
   - **Route choice labels**: read the first option's reply on its frame (`review_lines.py choice <sec> <id>`); 4012:329
     had both labels and the reply crossed, which hid its key (step 5).
   - **Route choices read as plain lines.** Signs: a labelless fork hung off line 1 (a route's first scene, often from
     another recording of the section: 3011's IF：監獄王, 3021's リカードたち reply); a choice whose options all lead to
     one line (3041:48); option labels in `_src.choices`; a later copy of the line. Read the options, the replies and
     the 分岐発生 / ルートが変化した banners on the frames; an IF recording often shows its own entry in its first 30 s.
     Fix: a `choices` override, `finish` on the route's last line, `remove` for the replay copy (accepted when all its
     branches lead to one line), and `drop` for the line-1 fork.
   - **Scene tags of reply lines.** A choice's reply line is often tagged with the next route's scene. Both options
     then seem to enter the same scene, so a key locks the wrong option or none (step 5). Fix: `scene_tags` to the
     choice's scene.
   - **Cards the matchers never ran on** (2026-11-26): `archive/detect/batch/chN/states_report.txt`, last section
     (`states_report.py N`; chapters 0-1: `01`). These keep the older detectors' or the build's card and motion,
     which is often wrong, mostly because nobody is on screen:
     - `no face of any card there`: the tagger's best card has no face in the frames, so the old card stays. Usually
       an empty room, a dark or black screen, or an effect over the frame (1003:48 shows an empty storeroom, the old
       card Subaru);
     - `no matcher reading`: no frame was read, or the card is not a model the matchers know;
     - `several cards`: cards standing together (1001's three thugs). A one-card line in such a scene cannot show
       them (1002:275);
     - `anime picture or still`, `no recording`: nothing to match.

     Check each on a frame sheet (`manual_pass.py unmatched N`). Look-alikes (Mimi, Tibby and Hetaro; outfits) are told
     apart by the model's texture (`viewer/public/live2d/<model>/textures/texture_00.png`). A scene's other lines
     usually show its card already: their cast is the answer (4042's eight subaru_petelgeuse01). Fix by `lines` override: `character` and `motion` set to `''` for an empty screen,
     or the right card; a line that is right as it is gets an override with its own values, so the list empties. Group
     shots are several cards on one line (Chara2 / Chara3 layout, left to right). Lines with an override setting
     `character` leave the list.

     Chapters 0-4 had 141 such lines (78 in 0-1, 33 in 2, 4 in 3, 26 in 4). Chapters 1-3 were checked on 2026-11-26
     (tag `unmatched-cards`, 92 entries): 30 empty screens, 22 the hooded Felt (citizen_hood01), group shots (the
     thugs, Ram and Rem, Otto and Ricardo, the two guards, Puck beside Subaru, Ram beside Emilia), 3 big Puck, 13 right
     as they were. Chapter 4's 26 on 2026-11-29 (`ch4-manual-pass.md`).
     The three dog beasts side by side in 2055, 2062 and 2912 are `urugarumu01` three times (Chara3); the viewer
     loads one model instance per repeat (`stage.js` `model(id, copy)`). The game's data never names a model twice
     on a line, so this follows the frames, not the client.
   - **Lines with no recording** (`no recording`): lines `build_sections.py` restored from the server data. Do not
     trust them, and do not look for missing lines by hand: step 2a decides both.
   - **Lines the sheet leaves undecided** (no card at 1 s, a fade, an outfit that may be right in places): list them in
     `archive/detect/review_hints.json` ({line key: {section, scenario_id, kind, why}}) and decide them in step 6 on
     a closer sheet (more frames, `review_lines.py frames`). A note alone gets lost.
   - **Voices:** the report's `story voice clips played nowhere`. Run `voice_skeleton.py` (system Python), then
     `place_slot_clips.py --chapter N` (dry run), read what it places, then `--write`, the apply and a `voice`-only diff.
     Its lines are cut in the dry run's output: compare each clip's reading with its line's text, and drop what does not
     fit after `--write` (4092:10: a grunt on the time caption 「また、別の日――」).
     Look at what is left with a reading: a clip whose line is missing points at a line the build dropped. Such a line
     is usually still in the OCR units (`archive/ocr_units/<video>.json`); read it on the frame and put it back with an
     `insert` override.
   - **Acts follow the cast by themselves:** the apply's last step (`match_motions`) maps every motion part to the
     shown model's act of the same name, or drops it.
2a. **Lines the reader missed** (2026-11-29, `docs/notes/line-gaps.md`; chapters 0-4 gained 838). After step 2's links
   (the detector reads which lines lead to which), before the fog and effects:
   1. `bubble_cache.py <the chapter's recordings> --workers 4` (GPU ffmpeg; about 25 s a recording; the story channel's
      normalised recordings have the same layout).
   2. `find_line_gaps.py --chapter N` -> `archive/detect/line_gaps_chN.json`. Its `restored` list: `unseen` restored
      lines get a `remove` entry (`video: null`, the text, tag `dash-lines-unseen`).
   3. `read_hidden_lines.py archive/detect/line_gaps_chN.json --workers 4 --tries 2` (local Qwen; about 5 s a bubble,
      saved every 50; `report` counts them). Check a sheet of 30 accepted readings on their bubbles, and look at the
      unread ones that are long lines: where the OCR and the model agree but the comparator called it ambiguous, an
      `insert` override (tag `line-gaps`; 2064:201).
   4. The apply puts them in (`hidden_inserts`); diff (only new lines and their branches) and `check_structure.py`.
   5. Their frames and matchers: `build_data.py` (the bubbles go into the reference timelines), `frame_store.py build
      <their recordings> --add --workers 4` (only the missing moments), `match_new_lines.py --chapters N` (tagger and
      state matcher on the sections with new lines; only the new lines' entries are written back), the apply.
   6. Their voices: `voice_skeleton.py` (system Python), `place_slot_clips.py --chapter N` (dry run: most of the grunts
      and breaths no line played land on these bubbles; Whisper's 「ご視聴ありがとうございました」 on a breath is expected,
      a clip whose reading is a word on a dash line is not: drop it after `--write`), the apply, a `voice` diff. A
      closed slot (both neighbour clips placed, one line between them) places its clip whatever the text when Whisper
      heard nothing (4012's 「ぬぐぐぐぐぐぐぐぐ……」); with a reading that differs it is left for you (3047:80's scream,
      Whisper's 「うわあああ」 on 「うおおおおっ！」, went in by hand, tag `voice-hand-ch3`).
2b. **What no report lists** (2026-12-01, from the second pass over chapters 1-5; `ch6-onwards.md` has the details).
   After the hidden lines, before the effects:
   - `detect_tint.py N` (sepia and negative screens -> `tint.json`; the apply writes `profileset`);
   - `check_backgrounds.py N` (carried-over backgrounds), `check_boxes.py N` (narration with a speaker),
     `scan_cutins.py N` (item cards and their cue): candidate lists, each decided on frames, fixed by override.
3. **Choices (wiki).** Skip from chapter 4 on: the Gamerch wiki has no pages from 第3章前編 on (checked 2026-11-29); the
   gains come from the points bar (`apply_rewards`). Chapters 1-3's run is in `x4-history.md`. On phone captures,
   check every option against the reward popup under the bar and correct with `gains` overrides (chapter 5: 25 of 103
   wrong from the bar; `ch5-manual-pass.md`).
4. **Fog.** Put every fog label with no decision on one sheet (one frame per line; `manual_pass.py fog N` draws it
   with two lines either side). Put the runs that may be real fog
   on a second sheet, with the lines around them. Decide all of them here.
   - **Real fog** (the scene darkens and stays dark to the scene's end): an `EPISODES` entry in `fog_episodes.py`
     (first and last line key, reason).
   - **A plain black screen with a card** (sewers, underwater, nightmares): `NOT_FOG` with `BLACK`. Check the
     unlabelled lines of the same runs for a stray background (3043:171-172 had the Roswaal mansion: `lines` overrides).
   - **Then:** `fog_episodes.py --chapter N`, `review_commands.py --chapter N` (the onsets) and the apply. Look at the
     field diff's `character`: a fog episode can leave a line with no card (3033:236-237); set it by line.
5. **Viewer locks.** `build_data.py` writes `data/progression.json` (`viewer-locks-chart.md`). The report's
   `progression` lines must be empty for the chapter, and every key of the chapter should lock an option. Check each
   in `progression.json` `locks` against the wiki's route notes.
   - **`no END on the route: S asks for R cleared on X`.** Usually a route choice read as a plain line, or lines tagged
     with the wrong scene (step 2). A path is cleared on its END scene's route, or on a more specific route it passed
     (`refine_route`): 3021's 本編：True scene runs into its 本編 END.
   - **`key locks nothing: K`.** Either the key's choice is missing, or the option's path does not enter the key's
     target scene within 8 lines. The second is often a reply line tagged with another scene (step 2).
     - A key whose name matches two scenes targets the one on a route other than its source scene's.
     - A path the recordings never played cannot be locked; list it.
   - **Stat locks** (「ノリ 75以上で選択可能」, `unlock_type` 2) name no scene. Where the recording shows the lock, give
     the option `"key": <id>` in its `choices` override.
   - **Then play mode** (`run.bat`): each locked option shows its lock, and clearing a section on each route opens
     what the chart says.
6. **Effects and what the sheets left open** (2026-11-29: chapter 4's 186 items in about an hour). Before the
   lock, so the relock happens once:
   - **Cards the tagger left `open`** (`card_tags.json` how `open`: the apply keeps the card it had, often the old card
     detector's `_src.card`). Re-decide the chapter's open entries from the saved scores (`detect_tags.decide` in
     memory, write back only the open keys that change; a stale entry can sit on scores that now read `clear`:
     4011:148-152's Wilhelm, 2026-11-30), then sheet the lines still publishing `_src.card` and override the wrong ones
     (4092:35/37: conwood01 was not among the tagger's scores under night light).
   - `review_lines.py events <section>` for every section, then `manual_pass.py stack` five sheets at a time. A quake is
     the whole picture zigzagging across the band at the tick; reject cuts through black, fades, pans, a moving event
     picture between black sides, flat screens. A second event on the same line 0.2-0.3 s after an accepted one is the
     same shake: reject it as a duplicate.
   - `review_lines.py effects <section>`: whole-panel white that returns to the scene = `flash02`; white into a skill
     cut-in or a battle = `battle`; a blue slash arc with an impact = `fx_zangeki02`; a strip that shows nothing = `none`.
   - Decide with `manual_pass.py verdicts <file>` (or `review_lines.py verdict <section> #n accept|reject "<why>"`), then `review_lines.py export <section>` for each, merge the
     sections' `quake_verdicts.json` and `effect_verdicts.json` (all of the chapter's: a review run takes the whole
     chapter's verdicts from the file it is given, so one section's file leaves the others open), and feed them in this order:
     `detect_quake.py review --chapter N --band --verdicts <merged>` (`--band` as the pipeline runs it: without it the band rule's accepts are dropped), `fx_review.py flash --chapter N --cls fx_flash01 --verdicts` (and
     `--cls fx_flash02`), `fx_review.py sounds --chapter N --review --verdicts` (without `--review` it writes nothing),
     `fx_review.py whites --chapter N --verdicts` last: a line the whites give an effect stops being a flash or sound
     candidate, and its flash / sound verdict is lost (chapter 4: 4041:112's flash01, three sounds). Then
     `review_commands.py --chapter N` and the apply.
   - **Held text fixes** (the text stage's lines its class table did not apply: `tail_del_other`, `weak_evidence`,
     `dash`; chapter 4 had 118): decide them on their sheets (`archive/detect/text_review_chN/`, `text_fix.py sheets`).
     A fix may apply only where the published line still reads as its starting `text`: a later reading (text_qwen,
     its dash rule doubling ― to ――) often settled the line already, and the fix, built from the OCR reading, would
     undo it (chapter 4: 77 of 118 so; 「気安く」 back to the OCR's 「気安に」). Of the rest, a `dash` fix writes single ―
     where the bubble shows ――: double them. In `text_fix.json`, a fix the frame shows gets `apply: true` and a
     `review` note `visual: ...`; a superseded or wrong one a note `held: ...` (a re-merge keeps both). Then the apply
     and a `msg_text` diff.
   - **Fog labels the sheet left open and review hints** (`review_hints.json`) are decided here too, on the same
     sheets: there is no later review stage.
7. **Check, lock and commit.**
   - **Reproducible:** `apply_detections.py` twice, and the chapter's files are identical (hash them).
     `check_structure.py --chapter N`: 0 hard errors.
   - **Field diff:** `diff_fields.py <backup>/annotated archive/rebuild/annotated --renumbered`. If another chapter's
     lane has written overlays since the backup, restrict it to this chapter's files (copy them to two scratch
     folders); otherwise the diff mixes in that lane's changes. Only the fields this pass set may move.
   - **Lock:** extend `LOCKED` in `apply_detections.py`, then run `--relock`; it must report every locked section.
     Edit that line with the Edit tool: a sed through bash once ate the regex's backslashes and locked nothing.
   - **Commit** this pass's files only, never another lane's overlays.
   - **Write up:** the chapter's `report.txt` numbers and what was left open go into
     `docs/notes/chN-manual-pass.md`.

Automatic, for reference:
- the text merge (the `text` stage; `dash` lines stay unapplied);
- the effect library scan (`effects`);
- the `reviews` stage: quake band and clip-line rejects, whole-panel flash02, white runs before a scene card as title
  transitions, sound candidates, and `fog_episodes.py` / `fog_states.py` / `review_commands.py` for the chapter;
- motion variant groups (`variants`);
- `match_motions`, in every apply.

Music stops and gaps read the くりあ recordings only, so a straightbet-only chapter has nothing to do there.

How this was set up and tested (chapter-1-only code, the 2512 test, chapter 2's first run, the stages made
automatic, the one-off rematch of chapters 0-4): `x4-history.md`.
