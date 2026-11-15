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
| Recordings | `fx_library.py scan [--known-only] [--out F]`, `validate --file F` | `archive/detect/fx_residual_match.json` |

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

## Cost, and what comes next (review by a second session, `docs/completion-plan.md` "Iteration cost of the effect matcher")

Every scan re-decodes all 43 recordings (20–30 min on 6–8 processes), even when only templates, negatives or
thresholds changed. Five such scans ran here. Next, in order:
1. Decode once: a 51×68, 15 fps proxy of every recording and library capture through one resize path (FrameStream,
   then `_small`). Onsets, templates and thresholds then re-score in seconds.
2. A fixed development set in memory: cut-in lines, fog lines, ~500 card changes. A full scan only per accepted design,
   on held-out recordings.
3. Rank per effect class for review (contact sheets, accepted through an overlay with evidence) instead of tuning
   the classifier to zero false calls.
4. Use `se` as the prior: the 12 cut-in lines above, then the other 39 sound names (241 lines).
5. One matcher per kind: onset residuals (short additive effects), before/after level (fog, profiles, snow), motion
   (quakes), D4 (wipes).
6. Speed mode: time-compressed templates for the ×5 footage before any recapture.
7. V1 (the viewer against the library) needs no scans and can run beside this.
