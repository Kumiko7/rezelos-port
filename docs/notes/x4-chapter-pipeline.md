# X4: a chapter's automated heavy stages, and what stays manual (2026-11-19, updated 2026-11-23)

`batch.bat` runs chapters 2-8 through the machine-heavy part of the pipeline, one chapter at a time, in order. A
chapter is finished before the next one starts. This note is the checklist for each chapter: what the batch has done,
and what a session still has to do by hand.

## What the batch does (automated)

**Chapters finished before the matchers (0-4).** The chapters lane first runs `chapter_pipeline.py rematch 01`, and `rematch N` when a
finished chapter's turn comes: backup (`archive/backup/chN_rematch_<stamp>/`), frame store, tags, states, publish, `check_structure.py`,
`diff_fields.py`, `states_report.py`. Once each (`rematch.done`). Locked chapters open by themselves for characters and motions only:
`apply_detections.py` records the matchers' overlays in the lock (`matchers`), and when they differ from the recorded ones and nothing but
character and motion moved, it takes the lock again. Any other change still stops the apply. To redo a chapter: delete its `tags.*`,
`states.*` and `rematch*` marks in `archive/detect/batch/chN/`.

Then `chapter_pipeline.py retext 01` / `retext N`, once each (`textq.done`): the `textq` stage of a chapter finished before it existed.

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
| text | `verify_text.py run --sections … --native`; `text_fix.py build` with `archive/detect/text_precision.json` (chapter 1's measured table); `text_fix.py sheets`; `text_fix.py merge` into `text_fix.json` (reviewed entries kept) | `text_verify_chN.json`, `text_fix_chN.json`, `archive/detect/text_review_chN/`, `text_fix.json` | yes; the held lines go to the Haiku stage |
| reviews (2026-11-22) | per chapter, other chapters' entries kept: `detect_quake.py review --band`, `fx_review.py flash --auto` (fx_flash02, fx_flash01), `whites --auto`, `sounds --review`, `fog_episodes.py`, `fog_states.py`, `review_commands.py` | `quake_review.json`, `fx_flash_review.json`, `fx_white_review.json`, `fx_sound_review.json`, `fog.json`, `commands.json` | the measured rules yes; the rest goes to the Haiku stage |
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
apply, and a chapter with new models never needs its motions run again (the old step 7 said it did; it was wrong).

**Safety.**
- `apply_detections.py` refuses any change to a locked chapter (`LOCKED`: chapters 0-3 since 2026-11-23).
- The quake verdict checks (`check_detect.py` in the backgrounds, commands and reviews stages) allow open events in
  their own chapter and in every chapter whose lane finished its reviews stage, whose leftovers wait for the Haiku stage
  (`open_quakes`). On 2026-11-23 chapter 4's backgrounds check had failed on chapter 3's 105 open events.
- Results are merged into the applied files per section or per recording, so another chapter's entries stay as they
  were.
- The publish backup restores everything: `chapter_pipeline.py restore <backup dir>`.

## What stays manual, per chapter

Rewritten 2026-11-22 after the triage (`x4-manual-triage-plan.md`) and again 2026-11-23 after chapter 3's pass
(`ch3-manual-pass.md` is the worked example; chapter 2's is `ch2-manual-pass.md`). In order, after the chapter's lane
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
- `stack` and `verdicts`: step 7's review sheets five at a time, and its verdicts from a text file.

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
   - `left to review`: what the Haiku stage gets (step 7).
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
   - **Lines with no recording** (`no recording`): lines `build_sections.py` restored from the server data, with no
     sighting. Do not trust them, and do not look for missing lines by hand: `bubble_cache.py` on the chapter's
     recordings, then `find_line_gaps.py --chapter N` and `read_hidden_lines.py` (docs/notes/line-gaps.md). The
     detector's `restored` list says which restored lines are on screen (`seen`: keep; `unseen`: a `remove` entry with
     `video: null` and the text, tag `dash-lines-unseen`); its `bubble` and `unheld` candidates are the lines the reader
     missed, which the reader reads and the apply inserts (`hidden_lines.json`). Check a sheet of the readings
     (`manual_pass.py sheet`) before the apply: chapters 0-4 had 10 restored lines that were never on screen and about
     a thousand bubbles no line held.
   - **Lines the sheet leaves undecided** (no card at 1 s, a fade, an outfit that may be right in places) go into
     `archive/detect/review_hints.json` ({line key: {section, scenario_id, kind, why}}). The Haiku stage's `prefill`
     flags them. A note alone does not reach it.
   - **Voices:** the report's `story voice clips played nowhere`. Run `voice_skeleton.py` (system Python), then
     `place_slot_clips.py --chapter N` (dry run), read what it places, then `--write`, the apply and a `voice`-only diff.
     Its lines are cut in the dry run's output: compare each clip's reading with its line's text, and drop what does not
     fit after `--write` (4092:10: a grunt on the time caption 「また、別の日――」).
     Look at what is left with a reading: a clip whose line is missing points at a line the build dropped. Such a line
     is usually still in the OCR units (`archive/ocr_units/<video>.json`); read it on the frame and put it back with an
     `insert` override.
   - **Acts follow the cast by themselves:** the apply's last step (`match_motions`) maps every motion part to the
     shown model's act of the same name, or drops it.
3. **Choices (wiki).** Chapters 1-3 only: the wiki has no pages from 第3章前編 (chapter 4) on; its indexes stop at 新章1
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
4. **Fog.** Put every fog label with no decision on one sheet (one frame per line; `manual_pass.py fog N` draws it
   with two lines either side). Put the runs that may be real fog
   on a second sheet, with the lines around them. Decide all of them here; it is cheaper than the Haiku stage.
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
6. **Check, lock and commit.**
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
7. **Effects, in the manual pass** (2026-11-29: chapter 4's 186 items in about an hour, no Haiku stage). Before the
   lock, so the relock happens once:
   - `review_lines.py events <section>` for every section, then `manual_pass.py stack` five sheets at a time. A quake is
     the whole picture zigzagging across the band at the tick; reject cuts through black, fades, pans, a moving event
     picture between black sides, flat screens. A second event on the same line 0.2-0.3 s after an accepted one is the
     same shake: reject it as a duplicate.
   - `review_lines.py effects <section>`: whole-panel white that returns to the scene = `flash02`; white into a skill
     cut-in or a battle = `battle`; a blue slash arc with an impact = `fx_zangeki02`; a strip that shows nothing = `none`.
   - Decide with `manual_pass.py verdicts <file>`, then `review_lines.py export <section>` for each, merge the
     sections' `quake_verdicts.json` and `effect_verdicts.json`, and feed them in this order:
     `detect_quake.py review --chapter N --verdicts`, `fx_review.py flash --chapter N --cls fx_flash01 --verdicts` (and
     `--cls fx_flash02`), `fx_review.py sounds --chapter N --review --verdicts` (without `--review` it writes nothing),
     `fx_review.py whites --chapter N --verdicts` last: a line the whites give an effect stops being a flash or sound
     candidate, and its flash / sound verdict is lost (chapter 4: 4041:112's flash01, three sounds). Then
     `review_commands.py --chapter N` and the apply.
8. **Haiku stage (after the lock), per section** (`docs/notes/override-review.md`, `review_brief.md`): what step 7
   leaves, and the held text fixes.
   - `review_lines.py prefill` flags the held text fixes (with the proposed text), the undecided fog labels and the
     manual pass's hints.
   - `events` and `effects` draw the open quake, flash, white-sweep, sound and fog items; `verdict` decides them.
   - `export` writes the line overrides and `quake_verdicts.json`, `effect_verdicts.json` and `fog_verdicts.json`.
   - A stronger model checks those and feeds them to `detect_quake.py review --verdicts`,
     `fx_review.py ... --verdicts` and `fog_episodes.py --review`; then `review_commands.py --chapter N`, the apply and
     `--relock`.

Automatic, for reference:
- the text merge (the `text` stage; `dash` lines stay unapplied);
- the effect library scan (`effects`);
- the `reviews` stage: quake band and clip-line rejects, whole-panel flash02, white runs before a scene card as title
  transitions, sound candidates, and `fog_episodes.py` / `fog_states.py` / `review_commands.py` for the chapter;
- motion variant groups (`variants`);
- `match_motions`, in every apply.

Music stops and gaps read the くりあ recordings only, so a straightbet-only chapter has nothing to do there.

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
