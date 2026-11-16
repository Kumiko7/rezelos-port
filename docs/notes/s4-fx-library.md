# S4/D4: the effect library from the real client (2026-11-15)

The story data lacks most of its effect commands (the server dropped them; D4 recovered setjunction, wipes and item
cut-ins only). The first calibration sets (`make_calibration.py`, 9901–9905) followed what the data uses, so they could
not teach anything the data had lost. The library instead covers everything the client can play, so that

1. the viewer can be matched to the client effect by effect, and
2. recording events can be labelled with the command that causes them, recovering commands the data lacks.

## Building it

| Step | Script | Output |
| --- | --- | --- |
| Cases | `make_fx_library.py [--lines 60]` | `archive/calibration/library/batch_NN.json` (one section each, 9100+) and `batch_NN.cases.json` |
| Capture | `client_capture.py archive/calibration/library/batch_NN.json lib_bNN --minutes 14` | `archive/client_caps/lib_bNN/` |
| Lines | `client_lines.py lib_bNN`, `client_as_recording.py lib_bNN` | `lines.json`, `archive/recordings/cl_lib_bNN.mp4` |
| Events | `fx_library.py extract lib_bNN ...`, `report`, `sheet lib_bNN` | `archive/calibration/fx_library_events.json`, `effects_NN.jpg` per capture |
| Templates | `fx_library.py templates` (+ `extract cal_cards` for the card class) | `archive/calibration/fx_templates.npz` (git-ignored) |
| No-effect samples | `fx_library.py negatives` | `archive/calibration/fx_negatives.npz` (git-ignored) |
| Proxies (once) | `fx_proxy.py build`, `check <video>` | `archive/proxy/<video>.u8` + `.json` (git-ignored) |
| Recordings | `fx_library.py scan [--known-only] [--out F]`, `validate --file F` | `archive/detect/fx_residual_match.json` (git-ignored) |
| Dev set | `fx_library.py devset`, `validate` | `archive/calibration/fx_devset.npz` (git-ignored) |
| Review | `fx_review.py se`, `se --keys ...`, `rank`, `sounds` | `archive/detect/fx_se_cutin.json`, `fx_rank_cutin.json`, `fx_rank.json`, sheets in `fx_review_sheets/` |
| Persistent effects | `fx_level.py templates`, `validate`, `scan` | `archive/calibration/fx_level_templates.npz`, `archive/detect/fx_level_match.json` (git-ignored) |

Each case: a base line (the scene with no effect, 1.5 s), the effect line(s) held by `wait`, a `cardout` line, and an
after line (3 s; anything still on screen there is a leftover). Background adv_bg012a_street, card subaru01. Cases:
62 `fx_*` playfx prefabs, 14 `st_*` animator-driven prefabs (playfx then playfxstate 0/1/2), quake (every mode × scale ×
direction, defaults, loops), wipe (default, five fade_color textures, durations 250/1000/3000, two prefabs, wipeout
alone, `wipeout,off`), cutin (three items), misc (cardout, setjunction, stopbgm), wipe_bg (wipes with a background
change), profile (the 8 pps profiles, `off`, `default`; last in its batch). 8 batches, 435 lines, about 40 minutes of
capture.

## Client behaviour learned on the way

- `playfxstate,<prefab>,<state>`: the state is parsed as an integer. A state name (`ADV_ef_black_fog_b`) clears the
  effect and the next line never comes. Numeric 0/1/2 work; the black fog gets denser with each.
- `cardout` destroys effect objects created by playfxstate's prefab (the black fog went with the card).
- `playfx,adv_ef_flower_wipe` (a wipe prefab played as an effect) stops the next line mid-typing.
- A second section after `AdventureFinish` blocks on its first line in the tutorial-mode client: auto on, taps
  ignored. So one section per batch; the server's `queue` support stays for other uses.
- No wipe variant draws anything in this client mode. Tested: default, five textures, three durations, two prefabs,
  `wipeout` alone, and the same with a background change. The recordings do show sweep wipes (D4), so wipes stay with
  D4's detector.
- `profileset,off` left sepia on (lib_b07, first capture, kept as `lib_b07_sepia`). The cut-in and misc cases after
  it were graded, so they were recaptured with the profile case moved last and ending on `profileset,default`.
- The real profiles are the 9 `pps_profile_*.asset` names. `heartbeat_ac` and `heartbeat_anim` are animator files.
- Line timing (`client_lines.py`): a long word wrapping to the next row while it types reads as ink removal. Pieces
  whose box never empties (ink kept >= 0.7) are now joined. This also fixed s1002_r1, which went from 181 pieces to
  155/155 lines. Joins run before short pieces fold into the next line. The minimum line is 0.85 s: box animations
  run up to 0.80 s, and a bare `cardout` line lasts 0.87 s. All ten captures now give exactly their expected lines.
- 19 effect classes show no onset at this framing (faint, off-panel or invisible on the street background):
  `attack_02/03`, `electric_shock01_s`, `fairy_01`, `foot_attack_01`, `icebullet01`, `invisible_dark_smoke`,
  `kirakirastar_01`, `mimiexplosion01`, `premagic_normal_l`, `smoke01`, `snowflakes`, `snowstorm`,
  `lensflare01`, `on_fire_parmanent01`, `snow01`, plus the wipes. They need one look at their sheets
  (`archive/client_caps/lib_bNN/effects_NN.jpg`).

## Matching recordings

D4's global event features (hue, brightness, layout, profile; `fx_library.py match`) do not carry over from the
library's street to the story's scenes. Nearest library distance for recording events had a median of 7.0, against
0.92 between library cases. Cut-ins were right 0/107 and black fog 0/95.

The replacement compares residual image sequences. The residual is the frames from 0.2 s before an event's onset to
1.4 s after it, minus the median picture 0.8–0.35 s before the onset, at 51×68 and 15 fps, with the text bubble and
buttons masked. That is the effect's own contribution, which for additive effects is largely the same on any
background. A recording event is scored by cosine similarity against every template within ±0.2 s of its onset. Base,
cardout and after line events are kept as no-effect classes (a card leaving or arriving, a line change).

Onsets come from the matcher's own detector, not from D4. Within each line, a frame whose masked picture differs from
the one 0.33 s (or, scaled, 1 s) earlier by a mean of 3.0 starts a change. On lib_b00, line changes peak at 2.1 or
less and effects at 6–79. D4's events cannot be used for this: a cut-in appeared 2.5 s into a D4 run that began at
the line change.

Template classes (`label_of`): effect cases by name. No-effect classes:
- `(base)`, `(after)`, `(cardout)`, `(line)` (wipes, plain misc lines);
- `(bg change)` (wipe_bg);
- `(card)` (the cards calibration capture);
- `(rec)`: 307 onsets from plain card-change lines of every other recording, scored by its 3rd-best template.
  Samples matching a library effect at 0.75 or more were dropped. The first unscreened sample was itself a missed
  cut-in.

A call (`decide`) is the best effect class at or above `thr`, leading every no-effect class by `margin`.

## Results (2026-11-15)

Validation on lines with a known answer. Plain card changes come only from the recordings not used for `(rec)`:

| thr / margin | cut-ins (51) | black fog onsets (14) | plain card changes called an effect (2,272) |
| --- | --- | --- | --- |
| 0.5 / 0.05 | 47 | 0 | 190 (8%) |
| 0.5 / 0.10 | 40 | 0 | 113 (5%) |
| 0.6 / 0.10 | 34 | 0 | 97 (4%) |
| 0.7 / 0.10 | 27 | 0 | 62 (3%) |

How the matcher evolved:
- D4 features: 0 cut-ins.
- Residuals at D4 onsets: 5/40 lines.
- Own onsets: 47/53 by top label, but 1,017 of 5,109 card changes went to some effect.
- With no-effect classes and the margin: the table above.

By source at 0.5 / 0.1: cut-ins 11/11 in くりあ (×1, auto) and 29/40 in straightbet (×5, tapped). Card changes
called an effect: 34/519 in くりあ, 79/1,753 in straightbet. The library is ×1, so the ×5 footage loses recall.

The commonest false calls are `st_tut_r` and the other tutorial dimmers (a non-speaking card dims at line start),
then `flash02`, `electric_shock01_l` and `black_fade`.

**A command the data lacks, found:** ch001_s1007 line 216 (sb_yeVhNXSE5Fo 739.3 s) shows the item002 cut-in. The
line has `se: cutin_item01` and no cut-in command. Joining that sound against the commands gives 12 such lines in
chapter 1, including this one:
- s1002:425;
- s1004:241, 366;
- s1006:23;
- s1007:216;
- s1010:16, 42, 225;
- s1026:34;
- s1029:186;
- s1042:56;
- s1047:148.

**Black fog is lost** (0/14; 9/11 with D4 onsets). It darkens slowly at the edges, and over a 1.6 s window it looks
like `black_fade` and like a line change. Persistent effects need a before/after level matcher, as the review below
says.

## Cost (review by a second session, `docs/completion-plan.md` "Iteration cost of the effect matcher")

Every scan re-decoded all 43 recordings (20–30 min on 6–8 processes), even when only templates, negatives or
thresholds changed. Five such scans ran before the review. Its first five points are done (next section); open:
- Speed mode: time-compressed templates for the ×5 footage before any recapture (straightbet cut-ins 35/42 against
  くりあ 11/11).
- V1 (the viewer against the library) needs no scans and can run beside this.

## Decode once, development set, ranked review, level matcher (2026-11-15, third session)

### Decode once (`fx_proxy.py`)

`fx_proxy.py build` writes a proxy of each of the 53 recordings (43 story recordings, the 9 library captures,
cl_cal_cards): the panel through the matcher's own resize path (`detect_fx.FrameStream` 204×270 area scale, then
`cv2.resize` INTER_AREA to 51×68), every 2nd source frame (15 fps; proxy frame k is source frame 2k), uint8, one raw
file plus a JSON sidecar per video under `archive/proxy/` (git-ignored, 6.4 GB). It took 8 minutes on 8 processes,
once. `fx_library.py` templates, negatives, scan and devset read the proxies (`fx_proxy.Proxy.window`).

Parity, checked before switching (the HEAD version of `fx_library.py`, run from the session scratchpad, scanning one
video with its own decode):
- `fx_proxy.py check`: proxy frames equal `FrameStream` + `_small` bit for bit (06_ first 300 s, sb_yeVhNXSE5Fo first
  120 s; max difference 0).
- Old against new scan of 06_aoO02XVDRhw (158 lines): 280 of 295 old onsets matched within 0.15 s (median shift 0,
  otherwise one source frame), class scores |Δ| median 0.000, p99 0.038; 4 onsets new only. 11 of the 15 old-only
  onsets sat on the window's first frame (−0.2 s, a change already under way) and none got a call. The top call per
  line differs on 3 of 158 lines (none known). Cause: the old `_small` took every 2nd frame from wherever a window
  began, so its phase varied from window to window; the proxy always uses even source frames.
- Cost: the old scan of that one video took 56 s; the new one 8 s.

Full scan from proxies (`fx_library.py scan`, one process, BLAS matrix products in batches of 24 onsets): 8,228 lines,
12,079 onsets, **5 minutes** (was 20–30). Its held-out validation repeats the earlier one: cut-ins 46/51 at
0.5 / 0.05 (was 47), card changes called an effect 8%. `fx_residual_match.json` (29 MB) is git-ignored now.

### Development set (`fx_library.py devset`, `validate`)

`devset` keeps the onset stacks of 569 lines: every sighting of a known cut-in line (53) or black-fog onset line (16),
and 500 plain card changes from the recordings the no-effect templates were not taken from (seeded sample), in
`archive/calibration/fx_devset.npz` (git-ignored; 9 s to build). `validate` scores them against the current templates
in memory: **20 s** (0.8 s load, 18 s scoring). `validate --file F` still reads a scan.

By source:

| thr / margin | くりあ cut-ins | くりあ cards called fx | straightbet cut-ins | straightbet cards called fx | fog |
| --- | --- | --- | --- | --- | --- |
| 0.5 / 0.05 | 11/11 | 11/108 (10%) | 35/42 | 27/392 (7%) | 0/16 |
| 0.5 / 0.10 | 11/11 | 8/108 (7%) | 31/42 | 15/392 (4%) | 0/16 |
| 0.6 / 0.10 | 11/11 | 7/108 (6%) | 26/42 | 12/392 (3%) | 0/16 |

The ×5 footage loses cut-in recall; the ×1 library fits くりあ. Time-compressed templates are the next lever.

### Ranked review (`fx_review.py`) and the commands found

Review replaces tuning to zero false calls. `fx_review.py` writes contact sheets to `archive/detect/fx_review_sheets/`
(git-ignored) and overlays keyed by line key (`video|t` of `_src`) to `archive/detect/`. Nothing is applied.

**The `se` prior** (`fx_review.py se`): the 12 lines whose `se` is `cutin_item01` with no cut-in command. Each sighting's
line window (t − 0.3 s to its end + 1.5 s, 1/4-scale frames) is matched on every 2nd frame against all 90 cut-in item
pictures (`detect_cutin.py`'s measure, TM_CCOEFF_NORMED at 3 scales), and the residual matcher's cut-in score is added.
**All 12 show an item picture** (best 0.96–0.99; runner-up item at most 0.82, the coins item005 / item033 being the
closest pair). Items: 002 ×5, 007 ×4, 005, 012, 016. The sheet (`se_cutin_item01_00/01.jpg`) shows the picture on
every line. On s1026:34 one copy is misaligned (262.3 s shows a choice screen); its other two sightings show the
picture. The residual matcher called 10 of these 16 sightings at 0.5 / 0.05; the item picture is the evidence.
Overlay: `archive/detect/fx_se_cutin.json`, 12 accepted (sheet review by the model, so candidates until a human looks).

The rule's ambiguity bound is `check_detect.py`'s 0.85 (a runner-up item that good would make the call ambiguous).
The first run used 0.80 from `detect_cutin.py`'s docstring and rejected the coin line (runner-up 0.82).

**Ranking per class** (`fx_review.py rank`): onsets of the full scan on lines with no known effect, ranked by lead
over the best no-effect class (`fx_rank.json`; sheets for the 6 classes with most onsets at lead >= 0.1: `st_tut_r`
147, `st_black_fade` 109, cut-in 33, `fx_flash02` 26, `fx_premagic_enemy_s` 24, `fx_electric_shock01_l` 23).
- Cut-in: of the 33 onsets, 14 are on the `se` lines above, 11 are the picture sliding out at the start of the line
  after a known cut-in (the picture stays until the next line), and 8 are on other lines. The item check on those 8
  found **7 more lines with a cut-in, with no `se` and no command**: s1004:390, 449, 528 and s1048:188 (item006, the
  phone), s1016:207, s1020:31, s1029:120 (item002). s1006:208 shows none (rejected). s1004:528 also has a misaligned
  copy (776.0 s). Overlay: `archive/detect/fx_rank_cutin.json`.
- `fx_flash02`: the top onsets are whole-panel white flashes, UI included, in both sources (07_, 08_ and sb_). Not
  reviewed further; the survey's 373 flash sightings are likely this class.
- `st_tut_r` and `st_black_fade` lead by count: card dims and darkenings the no-effect classes do not fully cover.
  Not reviewed.

So chapter 1 has at least **19 cut-in lines without a command** (12 with the sound, 7 without), against 37 with one.

**Other sound names** (`fx_review.py sounds`): per `se` name, the best onset of each line by lead
(`fx_review_sheets/sounds.json`, `sounds_NN.jpg`, 2 lines per name). Most names have no onset leading a no-effect class
by 0.1. The one `julius01_special01` line's best onset is `fx_juliusspecial01`; `wilhelm_attack01` and `elsa_attack01`
lines go to `fx_flash02`. These sheets are not reviewed yet.

### Level matcher for persistent effects (`fx_level.py`)

The fog labels are unreliable as onsets. On a sheet of the 12 black-fog runs (`_src.effect`), the darkening often
starts with the card change of the line before the labelled one (06_ 961.2: the panel's mean luminance falls from 27 to
1–2 from 2.7 s before t). Two labelled runs show no fog entering (s1029:99, whose copies jump in time; s1029:210, a
black frame). A fixed before / after pair around t therefore measured brightening on 7 of 16 fog sightings.

`fx_level.py` searches for the split instead. Per line, over [t − 3 s, t + body]: the split where the masked mean
luminance of the 2 s after (0.4–2.4 s; longer than a ×1 card-change dim) falls most below the 0.7 s before. At that
split, the per-pixel, per-channel log ratio of the after and before pictures is compared (cosine) with the same map of
every library line: persistent effect lines against their case's base line (`st_*`, the 10 profiles), and the
no-effect lines (cards, card-outs, after lines, plain lines) at their own split. Short `playfx` effects are left out
(they are over when the after picture is taken). The map keeps the 14 outer columns on each side (of 51): the card
stands in the middle, the fog darkens the sides. The whole panel and 10 columns did worse.

Validation (`fx_level.py validate`, 516 lines, 21 s). The levels alone do not tell `black_fog` from `black_fade` or the
tutorial dimmers (`st_tut_*`), so the call is that darkening family: best family map >= 0.5, leading the no-effect
classes by 0.05, picture at least 0.5 darker (log). That gives **fog 4/16 sightings (くりあ 1/4, straightbet 3/12), card
changes 2/500**. As a ranking, 3 fog sightings rank above every card change and 5 within the top 22; the other 11
rank below 120 card changes. Window variants (after 0.4–1.4 s or 0.6–3.0 s, look-back 1.5 s) did no better.

Over all 8,228 lines (`fx_level.py scan`, 172 s, `fx_level_match.json`, git-ignored): 107 sightings called, 75
distinct darkenings (the look-back puts one darkening on two neighbouring lines), 4 on fog onset lines, 11 with a
background change. They are the fog's review queue; not reviewed.

### Next

1. Review the 75 darkenings (a sheet per event: fog, fade, or a card or scene change), then the `fx_flash02` flashes
   and the sounds sheets.
2. Apply the 19 cut-ins through the pipeline (`commands.json` class `playfx_cutin`, slot 2) after a human looks at
   the two sheets, with a backup, `check_structure.py` and `diff_fields.py`.
3. Time-compressed templates for ×5.
4. The item check costs about 70 s per sighting (90 items × 3 scales on every 2nd frame). Restrict it to the frames
   around the matcher's onsets before running it over more lines. It reads the item pictures from
   `detect_cutin.TEX`, another session's scratchpad; `detect_cutin.py --extract` rebuilds them.

(Items 1 and 2 are done: see the next section.)

## Review round 2: cut-ins applied, darkenings, flashes, sound names (2026-11-16, fourth session)

All sheets are under `archive/detect/fx_review_sheets/` (git-ignored); every overlay is keyed by line key and carries
its evidence and a verdict per event with reason and reviewer. Verdicts other than the cut-ins are the model's reading
of a sheet: candidates.

### The 19 cut-ins, applied

The user looked at `se_cutin_item01_00/01.jpg` and `rank_cutin_lines_00.jpg` and accepted them; their verdicts are in
`fx_se_cutin.json` / `fx_rank_cutin.json` (`by: user, contact sheet review 2026-11-16`). The bottom row of
`se_cutin_item01_00.jpg` is s1026:34's misaligned copy (262.3 s, a choice screen, item score 0.66, not counted); the
line's other copies show item002 at 0.98. That copy is the line's own `_src.t`, so the line key points at the wrong
moment (a D1 timing issue, not fixed here).

`detect_cutin.py commands` now also adds the accepted lines of both review overlays to `commands.json` (class
`playfx_cutin`, slot 2, confidence high when a user reviewed them), after its own fx_cutin.json lines, so a re-run of
`detect_commands.py detect` followed by `detect_cutin.py commands` restores them. Roll-out: backup
`archive/backup/d4_before_cutin_review/`, `apply_detections.py`, `check_structure.py` (hard errors 2, the known false
positives), `diff_fields.py` (annotated: `command`, `_src.commands`, `_src.data_command` on 19 lines; scenario:
`command` on 19 lines), `build_data.py`, `check_detect.py` (all pass; its cut-in checks read fx_cutin.json only).
Reproducibility: the published scenario files are identical after a second run; the annotated files change key order in
`_src` on the second run (`data_command` moves before the card fields; same JSON value) and are stable from the third.

### A. Darkenings (`fx_review.py level`, `fx_level_review.json`)

107 called sightings form **70 events** when calls within 0.5 s in one video are merged (75 by the handover's
rounding to 0.1 s; 5 pairs were 0.2–0.3 s apart). 7 fall before the first line of their video and go to the calling
sighting's line; one line can carry two events (copies), so 64 lines. Each row has frames at −1.0 … +3.5 s from the
split and the log level change of the UI bar, the sides and the middle; four library reference rows (cl_lib_b04: fade
and fog, playfx and state 1) close the last sheet. In the library both are vignettes; the fade dims the middle too
(state 1: middle −0.43), the fog keeps it lit (−0.17).

| verdict | events |
| --- | --- |
| scene change (title card, black between scenes, fade to black, event still ending) | 39 |
| card change (a card leaves; the dim or short black between cards) | 16 |
| choice screen closing | 7 |
| **fog** | 5 (4 lines; s1029:75 in two recordings) |
| vignette, class not settled | 1 (s1003:35: a dark oval over a blurred picture, middle dims −0.49; no label) |
| unclear | 2 (a white flash into a special-attack picture; a 2 s dim without a vignette) |

The fog: s1028:176 matches its label; on s1009:82, s1024:123 and s1029:75 the fog enters one line **before** the
labelled run starts. No fog without any label nearby was found. So at these thresholds the level matcher is a fog
detector with a precision of about 5/70 and the labels' main fault is their start.

The 12 labelled runs (`fx_review.py foglabels`, `fx_foglabel_review.json`, frames −3 … +3.5 s around each run's
first line): **3 on time** (s1025:129 and s1026:88 come in from black with the fog; s1028:176), **3 late** by one line
(s1009:83, s1024:124, s1029:76: the three above), **5 continuations** (s1024:130, 135, s1026:90, 100, s1029:99: the
fog is already on screen; the runs are split by unlabelled lines in between, so lines inside a fog are missing the
label), **1 wrong** (s1029:210: smoke bursts and a blue light effect, no fog). None early.

### B. White flashes (`fx_review.py flash`, `fx_flash_review.json`)

The client settles what the flash is. In `cl_lib_b01` the line with `playfx,adv_ef_flash02` turns the **whole panel
white**, top bar, bubble and UI bar included (top 143 → 235, UI bar 148 → 218, bubble 72 → 235), at the line's start,
for 0.1–0.2 s, fading in about 0.4 s. flash01 and flash03 are a starburst over the middle that leaves the bars as they
were. So the recordings' whole-panel flashes are flash02, in both sources (くりあ ×1 and straightbet ×5).

The 26 `fx_flash02` onsets with lead >= 0.1 (lines with no known effect): **24 flash02 on 20 lines** (s1018:21,
s1024:60, 90, s1025:86, 87, 88, 97, 131, 133, s1026:64, 93, s1028:112, 129, 172, s1045:70, s1046:58, s1048:104, 130,
175, 177; four seen in both sources), 2 other (s1029:39: a grey haze, the library's smoke01; s1014:49: a cyan burst,
like icebullet01). Every region rose by >= 30 grey levels on all 24. In the recordings the flash comes 1–8 s into the
line with the text already shown (once, s1024:90, at the line start): `command[2]`, likely after a `wait`, so the
overlay says slot 2 and leaves the command unapplied. The sounds `wilhelm_attack01` and `elsa_attack01` sit on two of
these lines.

The ranking sees only part of them. An exploration over the proxies (whole-panel white: every region >= 200 grey;
scratch script, not kept) found 424 white runs, 231 short ones (<= 5 frames at 15 fps after a darker picture) on 162
lines, and 23 of the 24 reviewed onsets among them. A sample of 16 short runs not reviewed: about 6 flash02 on story
lines, 3 a white flash opening a magenta slash, 7 battle-start, CLEAR and title screens (not scenario commands). A
whiteness detector with the battle screens excluded is the next step for flash02.

### C. Sound names (`fx_review.py sounds --review`, `fx_sound_review.json`)

Lines whose best onset is a short effect class (not `st_*`: queue A shows those darkenings are card and scene changes)
leading the no-effect classes by >= 0.1: 21 lines over 15 sound names. Checked against library reference rows:

| se | line | verdict |
| --- | --- | --- |
| julius01_special01 | s1025:113 | juliusspecial01 (ring, purple sphere, arcs, white), as matched |
| magic_shion01 | ch000_s1:19 | **shion_magic** (hexagons), not the matched minya_preparation |
| explosion_l01 | s1018:47 | **smoke01** (grey cloud over the panel), not the matched electric_shock01_l |
| wilhelm_attack01 | s1025:87 / s1029:39 | flash02 / smoke01 |
| elsa_attack01 | s1028:129 | flash02 |
| weapon_clash01 | s1018:8 | zangeki02 shape on a white panel |
| weapon_pose01 | s1018:6, s1024:65 | zangeki01 shape on a white panel |
| vinyl_shake01, weapon_attack01 | s1019:89, 95, s1016:56 | cut-ins the lines already have |
| cloth_cape01, crowd01_loop, door_open01, run01, magic_iceshield01 | 9 lines | nothing (card or scene change, no effect, or a movie) |

The slash lines show the panel white under the slash, which the library zangeki01/02 do not: a flash02 with them is
likely (the proxy white runs show the same: a white flash that opens a magenta slash). Most sound names have
no onset leading a no-effect class by 0.1 (21 of 39 have none at all); the sound alone is not evidence of an effect.

### Counts

Cut-ins applied 19 (56 cut-in lines in chapter 1). Reviewed, not applied: fog onsets 4 (all near a label), flash02
20 lines, other effects 8 lines (juliusspecial01 1, shion_magic 1, smoke01 2, zangeki01 2, zangeki02 1, plus one
unsettled vignette). Labels: 3 late, 1 wrong, 5 continuations hiding unlabelled fog lines.

### Next

1. Decide how a reviewed effect without an independent check gets applied (the cut-ins had the item pictures). For
   flash02 the whiteness of the top and UI bars is such a check (nothing else in the library whitens them); the
   overlay's `whole_panel` field records it.
2. A flash02 sweep over all lines from the proxies (white runs), excluding battle and title screens, then review.
3. Fog labels: move the three late starts one line earlier and fill the continuations (lines inside a fog), drop
   s1029:210; the state number (0/1/2) is still open.
4. Fix s1026:34's `_src.t` (its main sighting is a misaligned copy).

(Items 1-3 are done the same day: see the next section.)

## Applying the effects, the flash02 sweep, fog episodes (2026-11-16, same session, continued)

### Applied effects (`review_commands.py`)

The user's instruction was to apply and fix discrepancies later, so reviewed effects are applied with their confidence
recorded instead of waiting for a human look. `review_commands.py` writes the accepted verdicts of
`fx_flash_review.json`, `fx_sound_review.json` and `fx_white_review.json` into `commands.json` (classes
`playfx_flash` and `playfx_effect`; it replaces its own classes on every run, so it runs after `detect_commands.py`
and `detect_cutin.py`). Slot 1 when the effect starts before the line's text (onset < 0.3 s), else slot 2; no `wait`
is written (as for the cut-ins), the measured delay stays in the evidence. Confidence: flash02 `medium` (the whole
panel whitened, top and UI bars included, which only flash02 does in the client's library), other effects `low`.

### The flash02 sweep (`fx_review.py whites`, `fx_white_review.json`)

Whole-panel white in the proxies: every region (top bar, bubble, UI bar, middle, sides) >= 200 grey for at most 5
frames at 15 fps after a darker picture (median < 150), inside [t - 0.3, t + dur + 0.2] of a non-movie sighting. 424
white runs in all (histogram printed by the command: 129 runs of 8+ frames are fades, title cards and battle screens);
36 short runs fall outside any line; 157 lines remain. The 21 lines already reviewed came back with the same verdict.

| verdict | lines |
| --- | --- |
| flash02 | 50 |
| zangeki01 (magenta slash) | 29 |
| zangeki02 (cyan arc) | 7 |
| protect01 ("yellow beam") | 7, plus 6 with iceshield01 |
| zangeki01 + zangeki02 | 1 |
| explosion01 | 1 |
| title transition (straightbet client, not script) | 30 |
| battle start or battle special (not script) | 12 |
| flash02 at line change (not applied) | 8 |
| other / unclear | 6 |

Two corrections on the way:
- **The slash's first frame whitens (or darkens) the whole panel.** The same zangeki01 comes over a dark panel in some
  sightings and over a white one in others, for one frame. So the slash lines need no separate flash02 (the earlier
  guess in the sound review).
- **The "yellow beam" is `adv_ef_protect01`.** Frame by frame against `cl_lib_b02` 288.9 s: a yellow vertical beam,
  a black frame with a dark blast, gold sparks. Two of its lines carry `weapon_clash01`. The residual matcher had
  called one of them protect01 too.

"flash02 at line change": in the x1 recordings 8 lines show white for 1-2 frames, then black at once and the next
card. That fits a flash fired as the line changes, cut by the card-change dim, but which line and slot is not settled
from video (a client probe follows).

After the sweep chapter 1 has 170 playfx commands on 162 lines: cut-ins 56, flash02 51, zangeki01 31, protect01 13,
zangeki02 8, iceshield01 6, smoke01 2, juliusspecial01, shion_magic, explosion01.

### Fog episodes (`fog_episodes.py`, `fog.json`)

A per-line sheet of every line from two before each labelled fog run to two after shows six episodes in the Elsa
fight (stealshop backgrounds). Each starts on its onset line and lasts until the scene ends (black screen, clip or a
new scene); lines inside an episode where the card fills the middle had lost the label (the sides stay black, edge
grey 0-11 against 20-25 before the fog), and 9 of them had been read as the plain black background.

| section | fog lines | onset |
| --- | --- | --- |
| s1009 | 82-86 | 82 (label on 83) |
| s1024 | 123-140 | 123 (label on 124) |
| s1025 | 129-139 | 129, from black |
| s1026 | 88-101 | 88, from black |
| s1028 | 176-188 | 176 |
| s1029 | 75-81, 99 | 75 (label on 76); 99 is played inside this episode in the recordings |

`fog.json` lists every episode line (69) with the episode's scene background, and s1029:210 as no fog.
`apply_detections.py` applies it after the background step: the fog label (`_src.effect`) and the scene background
on every episode line, no fog on s1029:210. Diff: `_src.effect` on 13 lines (12 gained, 1 removed), `bg_picture` on 9
(black to the episode's stealshop).

Client probes (`make_fx_probe.py`, sections 9200-9203, captures `probe_fog`, `probe_keep`, `probe_start`; side
brightness per line on the street background, 105 without fog):

| lines | sides |
| --- | --- |
| `playfx` fog, then a plain line | 105 → 54 (builds over ~4 s), then 105 at once |
| `playfx` + `playfxstate 0` in one line, then a plain line | → 39, then 105 |
| `playfx`, then `playfxstate 0` ×2, slot-0 `playfxstate 0`, `playfxstate 1`, then `wait,100` only | 54; 105 → 44 (rebuilt); 40 kept; 35 kept; 1; 105 |
| `playfx`, then `playfx flash02` | 54, then 105 (cleared) |
| `playfx`, then `playfx` fog again | 54, then 105 → 40 (rebuilt) |
| `playfxstate 0` alone on a fresh line, then `playfxstate 0`, then plain | 105 → 40; 36 kept; 105 |
| `playfx` + `playfxstate 0`, then `playfxstate 0` with the same card, a card change, narration, then plain | 40; 37; 35; 30 (kept); 105 |

So a fog lasts while every line repeats `playfxstate`. The episodes got `playfxstate,adv_ef_black_fog,0` in slot 1 on
every line (`review_commands.py`, class `playfx_fog`, confidence medium). The same probe answered the flash question:
flash02 in slot 0 of a line whose card changes shows nothing, so the 8 "flash02 at line change" lines are not that;
they stay unapplied.
