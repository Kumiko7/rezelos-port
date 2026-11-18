# Completion plan: reproducing the Re:Zero LiM story mode

Written 2026-11-10. Based on the previous session's transcript ("Download first scenario to archive", 2026-10-27 to 11-05), `docs/findings.md`, and an audit of the repository at commit `affdf3a`. Nothing in this plan is implemented yet.

## Status (2026-11-17)

Per package: what happened and where the plan has not held. Notes in `docs/notes/`.

|Package|State|Note|
|-|-|-|
|F1 CLAUDE.md|done||
|F2 overlays / reproducible apply|done (2026-11-17)|`apply_detections.py` starts from `archive/scenario_build` every run; `reconcile_choices.py` reads `_src.pre_wiki`; deterministic ties. Two runs identical; an independent rebuild + apply equals the published data (`docs/notes/f2-f3-reproducible-publish.md`)|
|F3 driver, F4 frame store, F5 parallel runner|F4, F5 done; F3 status only (2026-11-17)|F4: `frame_store.py` (75k frames, 11 GB), card results match the seek path within noise; straightbet frames are stretched by the browser (SAR 405:407), reproduced. F5: `run.mjs --workers N`; chapter 1 cards in 13 min on 4 pages. F3: `pipeline.py status` (stale stages from stamps / times); no automatic re-run (`docs/notes/f4-f5-frame-store-shards.md`, `f2-f3-reproducible-publish.md`)|
|F6 golden set|**not started**|Every precision figure so far comes from samples read by a model: candidates, not evidence (see below)|
|F7 decompile, S1 spec|done / partial|`docs/client-spec.md`; open: `quote\_voice`, `position`, wipe units, prefab constants|
|S0 searches|done|No original scenario data anywhere; fan wiki gave chapter 1 choices and stats|
|S2 constants from prefabs|not started||
|S3 effect inventory|done|80 prefabs dumped|
|S4 / S5 real client|**in progress**|2026-11-15: the sim server is gone; a local stand-in server (`rz\_local\_server.py`) boots the real client into the ADV player, which plays any scenario file we serve (`play.json`). Captures, line timing, client-vs-recording and client-vs-viewer comparison: `docs/notes/s4-client-capture.md`. Calibration sections 9901-9905 (`make\_calibration.py`) Effect library: every effect the client has, captured in 8 batches (`docs/notes/s4-fx-library.md`); recording matcher finds item cut-ins on 46/51 lines with 8% false calls on plain card changes. Decode-once proxies (scan 5 min, dev-set validate 20 s), ranked review: 19 cut-in lines lacking their command found (overlays, not applied); level matcher for fog 4/16 at 2/500. Next: review the 75 darkenings and the flashes, apply the cut-ins, time-compressed templates for x5|
|D1 structure|done|hard errors 19 -> 2 (both checker false positives). 2026-11-16: lines whose body is only dashes, dots and punctuation (`――――。`, `…………`, `――ッ！`) were read as a speaker tab alone and never became lines: 246 runs in 222 gaps of 32 chapter-1 sections, read by `read_unread_lines.py` (validated 62/70, the misses not reader errors) into `archive/detect/unread_lines.json`. Applied 2026-11-16 by a line-set rebuild: 6477 -> 6723 lines, overlays re-keyed, backgrounds, commands, text and cards (with the V3 motion graph) detected for the new lines; hard errors still 2; reproducible (`docs/notes/d1-unread-lines.md`)|
|D2 text|**short of target**|69% verified, 1,045 lines corrected, 846 unresolved (424 dakuten ambiguity). The 99.5% automatic target is not reachable from the recordings alone|
|D3 choices, D8 rewards/faces|done for chapter 1|wiki points with signs confirmed by the arrow detector; faces by the client rule|
|D4 commands|**every type has a detector; golden-set precision waits on F6**|Applied: setjunction 24, wipes 8, item cut-ins 56, flash02 51, other playfx 63 (zangeki01/02, protect01, iceshield01, smoke01, ...), black fog on 69 lines (playfxstate), quake,cardquake on 262 lines (2026-11-16, `detect_quake.py`). Looked for and not found in chapters 0-1: mid-line cardout, profileset (heartbeat pulse, sepia, negative; the subtle profiles are within 5%), lensflare (draws nothing in the client); wait (the client rule is known, the x1 residual tail is index gaps). Held: loop quakes, 8 flash02 at a line change, 1 vignette (`docs/notes/d4-quake-cardout-profile-wait.md`). Precision is recorded against the library and real-client negatives, not a golden set|
|D5 characters, outfits|done for chapter 1 (2026-11-17)|outfits per scene, empty screens (`d5-outfits.md`); `character` = the one card on screen (`d5-shown-cards.md`): confident card, else empty / picture / narration, else the speaker (98–99% on read lines, out of sample), else the previous card. Golden-set precision waits on F6. 2026-11-18: cards scored against all 304 story models with the client's per-model placement (`AC_base_<id>` CH_top), picks from outside the cast at 0.8; confident readings 2,733 -> 3,451 (`docs/notes/cards-all-models.md`). Outfits as a path along each scene with every outfit's score, 319 -> 13 changes inside scenes; chapter 0-1 locked, hand corrections in `analysis/overrides/lines.json` (`docs/notes/ch1-lock.md`)|
|V1 commands in the player|done (2026-11-16)|follow-ups: client wipes (`wipe_side_l`), slot-2 waits on 18 lines, explosion01 order (`docs/notes/v1-followups.md`)|
|V4 fog|done|fog states from the real client (probe_state/state2): the data now has trigger 1 where the fog closed (60 lines, fog_states.py); the viewer switches the running fog's state; fog lines' level residual in line with other lines (1025 11.8 vs 5.8, 1028 9.8 vs 11.9, 1009 12.9 vs 11.2); docs/notes/v4-fog.md. 2026-11-16: the dark night backgrounds were the くりあ uploads' tone (mapped back in compare/fog_states); the fog's main system was never drawn (noise NaN in bgfx.js), fixed and the size refit on the client probe (5.4, shared with other effects): fog lines vs recordings 7.5 / 7.3 / 5.9 against 3-5 for other lines. Open: state 1's close-then-reopen movement; state 0 about 11 too dark|
|V2|done (timing)|Line-to-line timing against real-client captures of cal_cards / cal_text / cal_flow at ×1: 17/18, 10/15 and 9/14 intervals within 0.1 s; slot-2 advance rule, cut-in hold, background dissolve; docs/notes/v2-client-calibration.md. Placement / viewport not redone here|
|V3|done (layer 0)|Motion graph from each model's AnimatorController (default idle loop, 0.25 s act crossfade, exits at 0.9 to the named state); checked on real-client captures cal_motions / cal_cont and two recorded sections; docs/notes/v3-motion-continuity.md. Face/talk layers and blinks not modelled|
|D6 motions|done for chapter 1, short of the bar's coverage (2026-11-17)|trajectory matcher with speed mode (game time = 5 x recording time for straightbet), per-source offsets, every sighting of a line scored; real-client truth at x1 and x5 (`mlong_x1`, `mlong_x5`): 46/47 and 20/20 at the applied leads; held-out cross-source 72/76, whole chapter 86%; applied on 3,245 of 5,148 lines with the renderer-fidelity settings, variant groups and leads 0.006 (2026-11-18; real-client truth x1 82/83, x5 32/32); the other 1,903 take D6's best marked low (truth below the lead 10/16, 10/15). Re-run on the cards from every model with client placement (2026-11-18, `docs/notes/cards-all-models.md`): confident on 2,979 of 5,201 lines, the rest marked low; real-client truth x1 89/93, x5 37/38 at the lead, every pick 93/99 and 45/47. Golden-set agreement waits on F6 (`docs/notes/d6-motions.md`)|
|D7 audio, D9 gaps|D7 applied, criterion not met (2026-11-17, `docs/notes/d7-audio.md`); D9 dropped lines restored (2026-11-18, `docs/notes/d9-missing-lines.md`): +76 lines, the 46 "line missing" clips are movie voice-over (18) or lines the build had dropped; the two unrecorded scenes not started|Mixer and residual report built (`audio_mix.py`, `audio_report.py`). Applied to published data: 2,087 voice cues (`vo_adv_<bank>,<cue>`, a data layer the server never had), 22 of 136 grunts (every other one with a reason; 43 point at lines missing from the build, for D9), `quote_voice` cleared, 147 effects moved to slot 2 after the typing, `stopse` and loop-run fixes, 25 music stops. 2026-11-18 gap rules applied (`docs/notes/d7-audio-gaps.md`): 27 voice clips in voiced-scene gaps, music 7 vetoed / 3 moved / 3 stops. Residual criterion not met: 83.9% of くりあ line spans pass (95% needed; straightbet 77.0%). The rest is mostly data: music track runs that don't match, missing fight effects|

Where the plan should be rethought (reported to the user 2026-11-15):

1. **Golden set before more detectors.** Precision claims rest on a model reading contact sheets. A 300-line human-labelled set (F6) is what the plan's "done when" checks need.
2. **The real client is the only route to several "done when" bars.** Unresolved text (dakuten in the くりあ footage), command parameters, effects at ×5, quakes and `wait` cannot be settled from the recordings. S4/S5 would let the client render our data and be compared frame by frame.
3. **D2's 99.5% and D4's "no residual cluster" bars** need either the real client or human review; from the recordings alone they cannot be met.

### Iteration cost of the effect matcher (review, 2026-11-15)

Status (2026-11-15, later): points 1-4 and 6 are done (proxies, dev set, ranked review with the se prior, level matcher); see `docs/notes/s4-fx-library.md`. Points 5 (labelled set), 7 (speed mode) and 8 (V1) are open. 2026-11-16: the three review queues (darkenings, white flashes, sound names) are reviewed and the 19 cut-ins applied; the other reviewed effects wait for a decision on how a model-reviewed effect without an independent check gets applied.

Written by a second session reviewing S4/D4 (`fx_library.py`, `docs/notes/s4-fx-library.md`). The effect library from the real client is the right direction and has already found a command the data lacks (ch001_s1007 line 216, item cut-in). The way it is being tuned is not: between 11:06 and 13:10 UTC five scans ran, each 20–30 minutes, and each re-decoded the recordings to test a change that only touched templates, negatives or thresholds. The last readings were cut-ins 47/51 with 1,323 of 4,795 plain card changes called an effect (thr 0.5), or 12–24/51 with negatives, and black fog 0/14.

Do these before another scan:

1. **Decode once, score many.** Split `scan` into a decode stage and a scoring stage. Preferred form: a proxy of every recording and library capture (panel crop, 51×68, 15 fps, lossless, git-ignored), which is F4 in miniature; then onset, window, template and threshold changes all cost seconds. Minimum form: cache each line's onset stacks per video and re-score from the cache. Templates and recordings must go through the same resize path.
2. **A fixed development set held in memory**: the 51 cut-in lines, the 14 fog lines and about 500 plain card changes. Tune on it in seconds. Run the full scan once per accepted design, on held-out recordings.
3. **Rank for review instead of classifying.** Effect lines in chapters 0–1 number in the hundreds, not thousands. Per effect class, put the top recording onsets on a contact sheet and accept them through an overlay with evidence. A false-call rate on card changes then costs review time, not correctness, and does not have to be tuned to zero.
4. **Use the `se` field as the prior.** 241 lines carry one of 40 sound names (`weapon_stab01`, `explosion_l01`, `magic_*` …), and that is where effects are most likely. `cutin_item01` is on 32 lines, of which 20 have a cut-in command: the other 12 are candidates by a join, with no scan. Review SE lines and D4's unexplained event clusters first.
5. **More truth than two classes.** Thresholds are tuned on cut-ins and black fog only. The reviewed sheets from 3 and 4 become the labelled set (and the start of F6). Until then, composite library residuals onto plain recording lines to test every class on story backgrounds.
6. **One matcher per kind of effect.** Onset residuals suit short additive effects. Persistent ones (fog, profiles, snow) need a before/after level difference, which is what found the fog originally; quakes need motion; wipes stay with D4's detector, since this client mode does not render them. The onset matcher losing the fog (9/11 to 0/14) is that mismatch, not a threshold problem.
7. **Speed mode.** 4,914 of 6,477 lines are seen only in the ×5 footage, and the library is captured at ×1. Report validation per source (くりあ against straightbet). If recall differs, add time-compressed copies of the templates before considering a recapture.
8. **Order.** Matching the viewer to the library (V1) needs no scans and unlocks render-and-match (4.2). Timebox the recording matcher and do V1 beside it. Do not recapture library batches to fix matcher problems; the 19 cases with no onset need one look at their sheets (invisible, or wrong framing).

Read `docs/findings.md` first. This plan does not repeat it; it says what is left, in what order, and how to check each piece.

## 1\. Summary

The rebuild covers chapters 0–1 (6,474 lines, about 10% of the game's \~60,800 story lines) and gets speaker, line order, backgrounds, most characters, voices and music right. It is not yet "perfect", and the gap is larger than the findings doc suggests, for four reasons the audit turned up:

1. **The command channel is almost entirely missing.** The client's `Stella.Scenes.ADV2.CommandUtil` defines 19 scenario commands (wipes, quakes, effects, post-processing profiles, lens flare, card out, waits). The rebuild writes two of them (`stopbgm`, `stopse`) and the viewer plays one effect of about 80 (`adv\_ef\_black\_fog`).
2. **Text has never been verified against anything but its own OCR.** The "text 93%" figure compares the viewer with the OCR the text came from. 76% of lines were seen only in the downscaled straightbet recordings, once. Visible errors remain in lines, choice labels and replies.
3. **Many values are fitted to YouTube frames instead of read from the client**, and the viewer has never been compared with the real client, which is running in BlueStacks on this machine.
4. **Everything after chapter 1 is still raw server data.**

The plan has six phases: foundations (tooling), client specification (reverse engineering), chapter 0–1 data, viewer fidelity, chapter 0–1 acceptance, then scale-out to the other chapters. Section 4 lists the changes of approach that matter most; section 5 has the work packages.

## 2\. Where things stand

### 2.1 Audit of the chapter 0–1 rebuild (measured 2026-11-10 on `archive/rebuild/annotated`)

|Indicator|Count|What it means|
|-|-|-|
|Lines|6,474||
|Seen only in straightbet recordings|4,936 (76%)|No auto-mode timing reference; OCR ran on frames downscaled from 1080×1440 to 814×1080|
|Seen in exactly one sighting|4,864 (75%)|No second witness for the text|
|No sighting at all|16|Presumably the lines restored from server data (dash-only bubbles, battle triggers); unverified. 2026-11-16: the screen disagrees with 6 of these restores' text (`――――。` shown, `――` published)|
|Lines with unbalanced 「」|136|Stray or dropped brackets (`ん？　「それが何だってんだよ`)|
|Lines with 一 where ー is likely|26|`冗談じゃね一つつの！`|
|Lines with a choice (2+ branches)|311||
|…with an empty label|44|Mostly route choices; triage whether the label is really blank in the game|
|…with an option missing its reply|70|Triage: missing vs. really none|
|…with a visibly garbage label|12+|`コノコノT`, `SWIPE`, `A`, two labels fused (`記憶の確認時間がない`), tutorial popup text|
|…whose replies use half-width `!` `?`|189|Reply bubbles were OCR'd separately; punctuation width is unverified|
|Duplicate choice lines within a section|16|Reload replays that were not merged (pattern in `REPORT.md`: choice X, common line, choice X again)|
|Cards scoring ≥ 0.7 / < 0.5|4,212 / 143 of 5,588||
|Lines with a motion|3,909|Verified on a 41-line sample only|
|Commands written|21 `stopbgm`, 19 `stopse`|Every other command type: 0|
|`position`, `character\_image`|empty on every line of every chapter|Meaning unknown; never investigated|
|`quote\_voice` (reply voice)|7||

Other examples of text errors that are in the published files: `スハル、話か聞けたわ。`, `こうしちやいらんねー`, `兄ちやん`, `ひよっとすると`, `サデラ\\n手掛かりとは…` (a name tab read as text), `十分のーとか`, `聖金背の価値`, `インバクトで`, `不前実だ`.

### 2.2 The client's scenario format (from `analysis/dump.cs`)

`HttpRequest.ADV.ScenarioData`: `uniq\_id, scenario\_id, scenario\_type, battle\_stage\_id, is\_root, position, bg\_picture, bg\_music, se, character, character\_image, motion, voice, video, talk\_chara, msg\_text, msg\_character, command\[3], branch\_list`. `BranchData`: `gain\_points\[4], quote\_voice, type, msg\_quote, msg\_quote\_subject, transition\_list`. `TransitionData`: `next\_scenario\_id, next\_section\_id, next\_scene\_id, next\_scenario\_label`.

`CommandUtil` command names: `wait`, `tap`, `se`, `wipein`, `wipeout` (default `fade\_color\_black`), `stopbgm`, `stopse`, `playfx`, `playfxstate`, `quake`, `cardquake`, `cardquakemiddle`, `cardquakeloopon`, `cardquakeloopoff`, `profileset` (assets `pps\_profile\_\*`; `off`), `cardout`, `lensflare`, `setjunction`. It also references `CLUT\_` script assets. Movie commands: `Subtitle`, `Interval`.

Matching assets in `archive/files/AssetBundle/assets`: about 80 `adv\_ef\_\*.prefab` (slash, attack, flash, explosion, ice, fire, smoke, snow, white fog, wind magic, shuchusen focus lines, blood, flower wipe, black fade…), `fade\_color\_{black,white,red,blue,yellow}.png`, `pps\_profile\_{default,day,evening,battle,sepia,negative,heartbeat,echidna,gacha}.asset`, `lensflare01.prefab`. Motions in the data are all `\_act\_` motions; there is no separate expression field.

### 2.3 Open items the previous session left

* 1029's main route has never been compared (its reference recording takes the short branch).
* Pose differences on some lines (Felt, hands on hips, 1025 and 1042).
* One background change known wrong (a fade to black at a line's start now reads as the stealshop); one dark forest unsure.
* Fog density unexplained; dark scenes score poorly; the card's shrink and fall are fitted, not decoded.
* Face-icon detection unreliable (courage\_up almost never read).
* 146 voice clips unplaced; 10 heard clips match no line (lines missing from the build).
* Scenes in no recording: 1001 scene 20, 1026 scene 24.
* `stopbgm` argument syntax unknown.
* The last full comparison (v4, 1,354 lines) predates most of the work.
* The rebuilt data has never been loaded by the real client.

## 3\. Definition of done

"Perfect" is defined per layer, each with a check that does not depend on the detector that produced the data.

|Layer|Done when|Independent check|
|-|-|-|
|Structure|Every scene in the master data (`GetBaseData type=Adv`) is present or listed as unrecoverable with a reason; no duplicate replay lines; every transition resolves; section links match `next\_section\_id`|`check\_structure.py` (new) passes on all sections|
|Text (lines, names, labels, replies)|Every string is render-verified (section 4.4) in at least one sighting, or hand-verified and recorded in the overrides file|300 random lines read by a reviewer against native-resolution crops: 0 errors|
|Background, character, outfit|Golden set (section 5, F6) precision ≥ 99%; every line below the confidence bar reviewed on a sheet|Golden set + review sheets|
|Motion|Golden set agreement ≥ 95% on "which motion started on this line"|Golden set, judged on 5-frame strips|
|Commands and effects|Every command type has a detector or a documented reason it cannot be observed; unexplained-residual report (4.2) has no cluster left|Residual report; real-client playback|
|Voices|Every clip of every covered scene is placed or listed with a reason; placements respect the clip sequence|Sequence check; ASR agreement ≥ 98.5% (current)|
|Music, sound effects|Audio residual (4.6) below threshold on ≥ 95% of line spans in the くりあ recordings|Residual report|
|Choices|Labels, replies, both targets, `gain\_points`, faces for every choice|Cross-check against the reward detection and any external choice list (S0)|
|Viewer|Pixel comparison with lossless real-client captures within tolerance on the calibration set|Real-client captures|
|Whole|The real client plays every rebuilt section from our data, and its recording matches the YouTube recording|Phase 4|

## 4\. Changes of approach (ranked by leverage)

### 4.1 Decompile the client instead of fitting to video

The previous session read fields and constants with ad-hoc disassembly (`disasm\_arm64.py`, `emu2.py`) and fitted the rest to compressed video: the lighting viewport, character placement per family, the card's shrink and fall, fog scale, background blend. Two of those fits were later found wrong (the viewport, and the background light blend, which the game does not apply at all).

`analysis/script.json` and `il2cpp.h` (Il2CppDumper output) are already there. Load `libil2cpp.so` into Ghidra headless with Il2CppDumper's `ghidra\_with\_struct.py`, and export pseudo-C for whole classes: `CommandUtil`, `ADVPlayer` (and its `Control` / `Model` / `View`), `UIController`, `CardBehaviour`, `ColorShiftSetter`, `ADVChoice\*`, `ADVSlider\*`, `CutinManager`, `ADVAssetsLoader`. Java is installed; Ghidra is not (about 400 MB download). To keep it fast, skip full auto-analysis: create functions only at the addresses `script.json` lists for those classes and decompile those.

This settles in one pass: command syntax and arguments, what the three `command` slots mean, `position` and `character\_image`, `scenario\_type` and `is\_root`, `quote\_voice` playback, the face-icon rule (`SetFaceIcon`), wait and text-speed constants, card and wipe timings, quake amplitudes, how the CLUT and PPS profile are chosen.

### 4.2 Recover the command channel

Commands are the largest missing feature class. After 4.1 gives the syntax, each type gets a detector. Signatures:

|Command|What it looks like in a recording|Detector|
|-|-|-|
|`wipeout` / `wipein` (5 colours, maybe effect wipes)|Frame goes to a flat colour between lines|Per-recording timeline of mean colour and variance between line units; distinguish from `adv\_bg001\_black` lines by duration and by the bubble being hidden|
|`quake`|Whole screen oscillates|Phase correlation between consecutive frames on the background side strips, first second of a line (use the 60 fps native straightbet files)|
|`cardquake\*`|Only the card oscillates|Same, on the card region, with the side strips still|
|`playfx` / `playfxstate`|Overlay effect|Render-and-match against the effect list, on the residual (frame minus the render without effects)|
|`profileset` / `off`|Global colour change (sepia, negative, heartbeat pulse)|Fit the colour transfer between render and frame on the side strips; compare with each profile's predicted transfer|
|`lensflare`|Flare overlay|Template on residual|
|`cardout`|Card leaves mid-line|Card presence over the line's frames, not just one frame|
|`wait`, `tap`|Extra time before the next line|Timing residual in the くりあ auto-mode recordings: observed duration minus the timing model|
|`se` (command) vs `se` (field)|Same sound, different moment|From the decompile, then the audio offset within the line|

General tool behind all of them: an **unexplained-residual report**. For every line, subtract the viewer's best render from the recording frames and keep the residual energy outside known-noisy areas. Cluster the high-residual lines. Each cluster is a feature the model lacks. This finds what nobody knew to look for, and it is the stopping rule: done when no cluster is left.

Because several command strings can produce the same picture, the goal is behavioural equivalence, not the original strings.

### 4.3 Use the real client as the oracle

The game runs in BlueStacks with adb enabled; screenshots work (tested 2026-10-28). Two stages:

* **Stage 1, no network change.** The client already renders whatever the sim server sends. Play a server section in the client, capture lossless frames (`adb exec-out screencap -p`), and play the same server data in the viewer (`archive/backup/scenario\_20261028` for chapter 1, `archive/scenario` for chapters still on server data). Every difference is a viewer error, with no YouTube compression and no data uncertainty. This replaces the fitted placement, viewport, bubble layout, motion playback, blink and lip-sync behaviour, transition timings and choice animation with measured ones. Limit: server data has no commands and uses 36 backgrounds.
* **Stage 2, redirect scenario requests to a local proxy** that answers `AdventureSceneProgress` from our files and passes everything else through. Then the client can play (a) calibration scenarios: one line per command, effect, profile, wipe colour, quake type, background × character × motion; and (b) the rebuilt sections, for final acceptance. Redirect options, cheapest first:

  1. Patch the server address inside `librzshim.so` of `rezelos\_prefetch.apk` to `10.0.2.2`, re-sign, and install it in a **new** BlueStacks instance. The existing instance and its data are untouched. Needs the user to create the instance, and a check that the sim server accepts a fresh player ID.
  2. One Administrator approval per run for a Windows-side redirect (WinDivert or `netsh portproxy` plus a loopback alias).
  3. Working root in BlueStacks (`su` and `adb root` both refused last time).

Set the capture instance to a 3:4 resolution (1080×1440) so the SafeFrame layout equals the recordings'.

### 4.4 Verify text by rendering it

The viewer already lays text out like the game (TextMeshPro metrics, auto-size) to within a pixel, with the game's font. Use that as a verifier instead of trusting OCR:

1. For each sighting of a line, take the frame where the text is fully typed, at **native** resolution (`archive/recordings\_sb/\*.mp4` are 1080×1440; the normalised copies lose a quarter of the glyph height).
2. Render the candidate string with the game font into the same geometry; get one box per glyph.
3. Score each glyph: correlation between the rendered glyph and the frame's ink inside its box (±1 px). Score leftover ink outside all boxes (catches dropped characters).
4. For a failing glyph, try substitutes: the other sightings' readings, the server's text (an independent OCR of other footage), the voice transcript, a confusion table (ー/一/―, っ/つ, ゃ/や, ば/ぱ, 徽/徴, 。/、), a second OCR engine, and a vision-model reading of the crop. Keep the best-scoring string. A model's suggestion is only ever a candidate; the image decides.
5. A line is `verified` when every glyph passes and no ink is left over.

The same check covers name tabs, choice labels (read from the two fixed label rects in the open state, one rect at a time, which fixes the fused and garbage labels) and reply bubbles (which settles `!` against `！`). Text accuracy becomes a number: the share of verified strings.

### 4.5 Detection engineering

* **Frame store.** Extract every frame detection and comparison need once with ffmpeg (per line: several moments; plus short 60 fps strips at line starts) into an indexed store. The browser then loads images instead of seeking video. This removes the stale-frame bug class, the range-request `EMFILE` crashes and the seek cost, and makes runs deterministic.
* **Parallel workers.** One headless Chrome does about 1.5 s per line. Shard by section across several instances (the RTX 4070 SUPER has room; measure 2, 4, 6 workers). `run.mjs` needs a `--shard i/n` option and per-shard output files.
* **Two-stage scoring.** Identity is matched at 204×272 (a quarter of the panel). Keep that for "who", then re-score the winner's outfit, motion and face at full resolution on the head and upper-body crops, where look-alikes actually differ.
* **Motion as a trajectory.** A motion starts at the line start and plays once. Compare 5–8 frames over its duration with the motion rendered at the same phases, instead of one frame at 1 s. In straightbet's ×5 speed mode the motion runs five times faster in recording time: render at game time = 5 × recording time and use the 60 fps native frames. Check first whether `detect.js` accounts for this at all (`AT = 1.0` is recording time).
* **Geometry as data.** Panel geometry is hard-coded in seven places, which forced the downscaling normalisation. Move it into one per-source geometry table so OCR and text verification can run at native resolution, and new sources (SEGA's channel) need a table entry instead of a re-encode.

### 4.6 Verify audio by synthesis and subtraction

There is a frame comparison but no audio comparison. Build one: for each recording, mix the timeline the data predicts (music, voices, effects at the recording's own line times), align, and subtract it spectrally from the recording's audio.

* Low residual confirms music, voices and effects together.
* A burst in the residual is something unplaced: one of the 146 unplaced grunts (search only the clips the scene's sequence still expects there, a handful of candidates, so short clips become decidable), a missed effect, or a wrong track.
* Sound-effect detection runs on the residual after music and voice are removed, which should lift it above the current 79% cross-source agreement.

### 4.7 Stable line keys, overlays and one pipeline driver

Three past failures share a cause: results were keyed by line index and baked into files that later steps rewrite. (Recovered lines shifted every id and orphaned card results; a republish dropped the detected backgrounds; cards were detected before backgrounds were applied.)

* **Line key:** `(recording id, first-seen time)` of the line's reference sighting, already present as `\_src.video` / `\_src.t`. Every detection output is keyed by it.
* **Overlays:** detections live in `archive/detect/\*.json` only; `finalize` composes skeleton + overlays + overrides into `archive/scenario`. Nothing detected is ever written back into the skeleton.
* **Overrides:** `archive/overrides/<section>.json`, applied last. Each entry names the line key, the field, the value and the evidence (recording, time, who checked). This is where the last fraction of a percent goes. Rule: if an error class has more than about five instances, fix the detector instead.
* **Driver:** one `pipeline.py` with the stages as a dependency graph and content hashes, runnable per section (`pipeline.py run 1042 --from detect\_bg`). It refuses to run a stage whose inputs are stale. This replaces the eight-step manual order in the findings doc.

### 4.8 Measure per feature, with a golden set and review sheets

One scene-correlation number mixes data errors, viewer errors, pose phase and video noise. Replace it as the acceptance measure:

* **Golden set:** about 300 lines, stratified by section, source, darkness, and whether a choice, clip or effect is involved, each labelled by a reviewer from the frames: background, who is on screen, outfit, motion started (yes/no/which), effects, text. Stored in `analysis/golden/`. Every detector reports precision against it. Keep 100 of them held out and never tune on those.
* **Review sheets:** `compare\_sheet.py` already draws recording and viewer side by side. Generate sheets for every line under the confidence bar and have agents with vision review them, one section per agent, writing findings as override proposals. Reviewing the roughly 2,000 uncertain lines is a few hundred images.

### 4.9 Cheap searches for data that already exists

Before more inference, spend a bounded effort (half a session) on:

* **Original scenario data inside the game files.** Search the APK and every asset bundle's TextAssets and MonoBehaviours for `playfx`, `wipeout`, `profileset`, `msg\_text` and for known line text in UTF-8 and UTF-16. The tutorial flags in `ADVPlayer` and the `ADVTest` class suggest test or tutorial scenarios may ship locally. One original file would show real command strings.
* **Choice lists on strategy sites** (GameWith, AppMedia, Altema, wikis, via the Wayback Machine): pages listing each choice and which stat it raises. That would cross-check labels, `gain\_points` and faces, which image detection does poorly.
* **Fan transcripts and other recordings** (YouTube, niconico, bilibili) for the two unrecorded scenes and as second witnesses for text.

### 4.10 Voice packs as a skeleton where there is no video

Clip names give scene and order (`advs\_<speaker>\_<ch><route>\_<EESS><n>`), and transcripts exist or are cheap. For any section without a recording, the pack yields the ordered voiced lines with speakers, which can correct and order the server's OCR text. Mark such sections as a lower tier.

## 5\. Work packages

Sizes: S = part of a session, M = one session, L = several sessions. "Par" = can run in parallel with its siblings.

### Phase 0 — Foundations

|ID|Package|Steps|Done when|Size|
|-|-|-|-|-|
|F1|`CLAUDE.md` at the repo root|Rules from section 7, the commands (`run.mjs`, pipeline), where data lives, pointers to `docs/`. Keep under 100 lines|A fresh agent can run a scene compare from it alone|S|
|F2|Line keys and overlays (4.7)|Key every `archive/detect/\*.json` by line key; make `apply\_detections.py` + `finalize\_rebuild.py` compose instead of patch; add overrides|Rebuilding the skeleton twice gives identical published files; inserting a line orphans nothing|M|
|F3|`pipeline.py` driver (4.7)|Wrap the existing scripts as stages; content hashes; per-section runs|`pipeline.py status` shows every section's stale stages; a full no-op run does nothing|M|
|F4|Frame store (4.5)|ffmpeg extraction script; index file; viewer middleware route; switch `detect.js` and `compare.js` `Recording.frame` to it|Card results on 3 sections identical to the video-seek path except the known stale-frame lines|M|
|F5|Parallel runner (4.5)|`--shard`; merge step; worker-count benchmark|Full chapter 1 card run in under an hour|S|
|F6|Golden set and review sheets (4.8)|Sampling script; labelling sheet format; `score\_golden.py`|300 labelled lines; baseline precision per feature recorded in `docs/findings.md`|M|
|F7|Decompiler setup (4.1)|Ghidra + Il2CppDumper script; export script taking class names|Pseudo-C for the classes in 4.1 under `analysis/decomp/` (git-ignored)|M|

F4 → F5. F2 → F3. F1, F6, F7 are independent. Do F2 before any new detector is written.

### Phase 1 — Client specification

|ID|Package|Steps|Done when|Size|
|-|-|-|-|-|
|S0|Cheap searches (4.9)|As listed|A short note per search: found or not, where|S, Par|
|S1|`docs/client-spec.md`|From the decompile: every `ScenarioData` / `BranchData` / `TransitionData` field with its domain and effect; every command with syntax, arguments, defaults and timing; the three command slots; movie commands|Every field and command has an entry and a code reference; no "unknown" left except ones marked untestable|M|
|S2|Constants|Text speed, auto wait, voice wait margin, speed-mode scale, card press/drop/return curves (`CardBehaviour`), dissolve, wipe durations, quake parameters, `ColorShiftSetter` viewport, how CLUT and PPS profile are selected per line|Table in the spec; each fitted constant in the viewer replaced or confirmed|M|
|S3|Effect assets|Extract all `adv\_ef\_\*` prefabs (extend `extract\_bg\_fx.py`), PPS profiles (bloom, colour grading, vignette settings), wipe textures, `lensflare01`, cut-ins|An index of effects with their particle systems, animator states and textures|M, Par|
|S4|Real-client capture, stage 1 (4.3)|adb driver: start a section, auto on, capture frames with timestamps, detect line changes by OCR; viewer plays the same server file; diff tool|A diff report for 3 server sections; list of viewer discrepancies|M|
|S5|Proxy, stage 2 (4.3)|Pass-through proxy with response cache; scenario override; chosen redirect; calibration scenario generator|The client plays a calibration scenario from our files; captures stored under `archive/client\_caps/` (git-ignored)|M–L, needs the user|

S1 and S2 need F7. S4 needs only adb. S5 needs a user decision (section 9).

### Phase 2 — Chapter 0–1 data

Each package ends with: rerun the affected stages through the driver, score against the golden set, review sheets for what changed, update `docs/findings.md`, commit.

|ID|Package|Steps|Done when|Size|
|-|-|-|-|-|
|D1|Structure|`check\_structure.py`: duplicates, unreachable lines, dangling transitions, scenes vs master data, choices with empty label / missing reply / identical labels. Fix the reload-replay merge in `build\_sections.py` for the 16 duplicates. Triage the 44 empty labels and 70 missing replies against the frames. Remove tutorial popup text. Resolve the 16 no-sighting lines|Checker passes; every exception listed with a reason|M|
|D2|Text verification (4.4)|`verify\_text.py` + a viewer render endpoint that returns glyph boxes; run on all lines; substitute search; review of the remainder|≥ 99.5% of strings verified automatically, the rest hand-verified into overrides; 300-line read finds 0 errors|L|
|D3|Choices|Labels and replies through D2's verifier, from fixed rects; both targets; external list from S0 if found; faces from `gain\_points` using the rule from S1|Every choice complete; the 12+ garbage labels gone|M|
|D4|Commands (4.2)|One detector per command type, in the order: wipes, quakes, cardout, playfx, profileset, lensflare, wait. Residual report after each|Residual report has no remaining cluster in chapter 0–1; each detector's precision on the golden set recorded|L|
|D5|Characters and outfits|Two-stage scoring; rerun on lines < 0.7; review sheets for the rest; confirm `position` / multi-character behaviour from S1 (37,993 lines of the server data list two cast members)|Golden precision ≥ 99%; no unreviewed line under the bar|M|
|D6|Motions|Trajectory matching (4.5), ×5 handling for straightbet; "previous loop continues" kept as a candidate|Golden agreement ≥ 95%|M–L|
|D7|Audio (4.6)|Timeline mixer; residual report; grunt placement from residual + sequence; sound effects on residual; `quote\_voice` per S1|Unplaced clips each have a reason; residual criterion met|L|
|D8|Rewards and faces|Rewards already detected; faces by rule; verify against S0's list if found|Every option has `gain\_points` or a reason|S|
|D9|Missing content|The two unrecorded scenes (1001 scene 20, 1026 scene 24; deferred 2026-11-19, `docs/notes/manual-overrides.md` "Open") and the 10 "heard but no line" clips: other recordings (S0), else voice-pack skeleton (4.10), marked as lower tier. Dropped lines restored (2026-11-18: brackets and dots; 2026-11-19: digits and capital Latin); mid-section dead ends linked by override (31)|Each gap closed or documented|S|

D1 first (it changes line sets). D2, D3 next (text feeds nothing downstream visually, but labels feed D8). D4 before D5/D6 if S3 shows effects cover the card; otherwise parallel. D7 is independent of D4–D6.

### Phase 3 — Viewer fidelity

|ID|Package|Steps|Done when|Size|
|-|-|-|-|-|
|V1|Commands and effects in the player|Implement every command per the spec; effects via the existing particle simulator (`bgfx.js`); PPS profiles as filters; wipes; quakes; lens flare|Calibration captures (S5) match within tolerance per effect; without S5, matches the recordings on the lines D4 found|L|

V1 status (2026-11-16, `docs/notes/v1-effects.md`):
- **Done:** every command in the published data plays: quake, the nine playfx prefabs (checked frame by frame against the client library), the fog by `playfxstate`, and `wait`. Slot 2 now starts when the typing ends, as the client does.
- **Open:** explosion01's smoke order; prefab wipe shapes; PPS profiles (none in the data); `playfx` offsets.
- **Data follow-up:** the waits before slot-2 effects.
|V2|Calibrate against the client|Replace fitted placement, viewport, card curves with values from S2 / S4; fix what the stage-1 diff lists|Stage-1 diff under tolerance on the 3 sections|M|
|V3|Continuity|Previous motion's loop carrying across lines, idle, blink, lip-sync, per S1/S4|Motion strips on the golden set match|M|
|V4|Fog and dark scenes|Re-examine fog with the PPS profile and decompiled `playfxstate` in hand|Fog lines' residual in line with other lines|S|

### Phase 4 — Chapter 0–1 acceptance

1. Full comparison of all 35 sections, every route (drive each branch explicitly; a run follows only one). With F4/F5 this is under an hour.
2. Golden-set scores for every feature, including the held-out 100.
3. Residual reports (visual, audio) clean.
4. Real client plays each rebuilt section from the proxy on auto at ×1; its capture goes through the same OCR and comparison against the くりあ recordings (and line by line against straightbet for the sections only it covers). Without S5, this step is replaced by the viewer comparison and marked as not done.
5. Freeze: tag the commit, record the numbers in `docs/findings.md`.

### Phase 5 — Scale-out to the other chapters

|ID|Package|Steps|Done when|Size|
|-|-|-|-|-|
|X1|Coverage audit|For all 787 sections: map to recordings on straightbet8095 (第2章, 第3章前編, 新章1, quests, events), SEGA's channel (追憶郷 節1–8, 新章1–3, events) and any others found; write `archive/sources.json` **Done 2026-11-19** (`docs/notes/x1-coverage.md`): `map_sources.py` -> `archive/sources.json` + playlists; straightbet8095 and リゼロス　ストーリーなど cover every section but chapter 0's internals, OVA 7311 and 新章4 (28, no recording, no voice pack)|Every section has a source list or "none"; the user sees the uncovered list|M|
|X2|Generalise|Remove chapter-1 assumptions: picture filter by clip range, outfit extraction list, placement per family, `sb\_sections.json` built by hand, route filters in `scene\_cards.py`, per-source geometry and UI differences (SEGA's footage)|Chapter 2 runs end to end through the driver with no code edits specific to it|M–L|
|X3|Acquire and process|Download, OCR, segment per chapter. Budget: OCR ran about three times faster than real time on the GPU (a 9-minute video in 3 minutes), plus normalising|All covered sections have skeletons|L (mostly machine time)|
|X4|Per-chapter runs|One agent per chapter: driver run, golden sample for that chapter (50 lines), review sheets, overrides|Chapter passes the section 3 bars|L per chapter, Par|
|X5|No-video tier|Voice-pack skeleton + server text (4.10)|Each such section built and marked tier 2|M|

Rough machine budget for cards alone: \~55,000 lines × 1.5 s ≈ 23 h on one worker, about 6 h on four.

### Phase 6 — Packaging

* Publish format: the server's wire format in `archive/scenario` (already so), plus `.videos.json`.
* `docs/client-spec.md`, `docs/findings.md`, per-chapter reports with tier and verification numbers.
* Optional, user's call: offer the data to the sim server's operators.

## 6\. Order and parallelism

```
F1  F6  F7 ──► S1, S2 ──► D3, D4, V1, V2
F2 ► F3 ─────► (all D packages run through the driver)
F4 ► F5 ─────► D4, D5, D6, Phase 4
S0 (any time)      S3 ──► D4, V1
S4 ──► V2          S5 ──► V1 calibration, Phase 4 step 4
D1 ► D2, D3 ► D8   D7 independent   D9 after S0
Phase 4 ► X1, X2 ► X3 ► X4 (one agent per chapter)
```

Sensible first three sessions: (1) F1 + F2 + F3; (2) F7 + S1 + S0; (3) F4 + F5 + F6. After those, D1–D3, D4 + S3 + V1, D7 and S4 + V2 can run as four parallel tracks, because they touch different files: `build\_sections.py` / text, `detect.js` + player effects, audio scripts, and the capture tooling.

Rules for parallel agents: one writer per file; detectors write only their own overlay file; data fixes go to the section's overrides file; shared code (`stage.js`, `player.js`, `detect.js`, the driver) has one owning session at a time; GPU-heavy runs are queued, not overlapped (two runs halve each other).

## 7\. Working rules (from the previous session's mistakes)

* Run Python with `python -I -X utf8`; never name a script after a standard-library module.
* Test on fresh samples before any run longer than a few minutes; long runs only after the sample looks right.
* Every detection run must pass `check\_detect.py`; never apply results that failed it. Add a check for each new detector (distribution of results, load failures, share confident).
* Count what a detector outputs before trusting it. The `bikkuri` motion bug (1,142 of 1,366 lines) would have been caught by one histogram.
* Backgrounds must be applied before cards are detected (lighting depends on the background). The driver should enforce this.
* Check changes per scene (`run.mjs compare 1028@3`), not with full runs.
* Media is not sped up by speed mode; only the game clock is.
* Prefer reading the client (decompile, assets, real-client capture) over fitting to video. When fitting is unavoidable, fit on one set and validate on another.
* A model's reading of text or an image is a candidate, never evidence. Evidence is the frame, the audio, or the client's code.
* Record each finding in `docs/findings.md` as it is made, and commit after each verified step, without attribution lines.

## 8\. Making the work easier

* **Shorter sessions with file handoffs.** The previous session grew to 171 MB and four compactions. One work package per session, ending with a findings update and a commit, loses less and costs less.
* **`CLAUDE.md`** (F1) so no session re-derives the rules.
* **Machine time off the critical path.** Frame extraction, OCR and card runs go in the background or overnight with the driver; agents work on review and code meanwhile.
* **Vision review in bulk.** Review sheets split by section are an ideal fan-out task for cheaper models; only disagreements go to a stronger one.
* **Clean `archive/detect`.** It still holds `cards\_v1…v7`, `cards\_redo\*`, `cards\_motion\*`, `bg\_v1…v3` and dozens of partial compare reports. Git history replaces them; delete after F2.
* **Benchmark before scaling.** Worker count, frame-store format (JPEG quality against PNG size), and OCR at native against normalised resolution should each be measured once on one section.

## 9\. Decisions needed from the user

1. **Scope.** All 787 sections, or main chapters first (0–8) and the 9xx chapters later?
2. **Real-client redirect** (4.3 stage 2): a new BlueStacks instance with a patched shim, an Administrator approval per run, or neither. Stage 1 needs nothing.
3. **Downloads:** Ghidra; more recordings for the other chapters (tens of GB).
4. **Overrides:** is a hand-verified overrides file acceptable for the last fraction of a percent, with evidence recorded per entry?
5. **Tier 2 sections** (no video): include them, marked, or leave them as server data?

## 10\. Risks

|Risk|Mitigation|
|-|-|
|Glyph verification is weaker than expected on compressed frames|Native-resolution frames; multiple sightings; fall back to reviewer reads for failures only|
|Some commands leave no visible trace (`tap`, `setjunction`)|Document as unobservable; use the client default|
|Decompiled code is hard to read for coroutines (`MoveNext` state machines)|Start from the small classes (`CommandUtil`); use stage-1 captures to confirm timings|
|The sim server rejects a new player ID or changes|Cache every response in the proxy; stage 1 and all video work do not depend on it|
|Other chapters have worse or no video|X1 first; tier 2 path (4.10)|
|Scale-out multiplies review work|Golden sample per chapter (50 lines) and review only below-bar lines|



