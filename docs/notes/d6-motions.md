# D6: motions as trajectories, speed mode handled (2026-11-17)

## Why

Until D6, detection (`detect.js`) chose a line's motion from one frame, 1 s of *recording* time into the line, against
the act rendered at 1 s of game time. Two problems:
- **Speed mode.** straightbet played in speed mode, and the client then sets `Time.timeScale` to 5
  (`ADVPlayer.UpdateTimeScale`, client-spec "Speed mode"), so the Animator runs five times faster. 1 s of straightbet
  recording is 5 s of game time: the act (0.67–2.33 s long) has ended and its loop is showing. The renders were the
  act at 1 s. That covers 3,922 of 5,161 chapter-1 lines with a card (2,432 with a detected act).
- **One frame.** At ×1, one moment mostly measures where a gesture happens to be.

## Truth: the real client at ×1 and ×5

`make_calibration.py mlong` / `mlong5` (sections 9907 / 9908, the same 52 lines):
- every subaru01 act and the 12 common emilia01 acts, one per line;
- a line without a motion after every third act (the act's loop carrying on);
- 48-character lines, so an act plays out within its line at ×1 (about 6 s) and at ×5 (about 1.2 s, like straightbet's
  tapped-through lines).

`client_capture.py --speed` taps SPEED after AUTO.
- The first try tapped it before AUTO. Turning AUTO on resets speed mode (`UIController.ResetAutoSpeedMode`), so that
  capture played at ×1 and is kept as `mlong_x1`.
- The button is pink while on (BGR ~186,143,250) and grey-white while off.

## Method

- **Time model** (`viewer/src/motion_traj.js`): game time = speed × (recording time − line start); speed 5 for `sb_*`
  and `*_x5` captures, else 1.
- **Hypotheses** (a pose as a function of game time):
  - `act <a>`: the act starts at the line, then the controller's chain (exit at 0.9, 0.1 s blend, the named state's
    loop; V3 graph);
  - `carry`: the previous line's motion continuing, at the elapsed game time, when the card stays;
  - `idle`: the idle loop at any phase (a card that has just come on starts there);
  - `loop`: any act's loop at any phase, only where the previous line is unknown.
- **Moments:** 8, at game time 0.3–3.0 s while the line is up.
- **Score cache** (`detect.js` `motions=cache`): every act's chain rendered at 0..3.6 s in 0.1 s steps and every loop at
  each phase, correlated with the moments on the face and the card region, written once. `motion_traj.py score`
  evaluates offsets, regions and margins in seconds.

## Capturing at ×5 (what the client does)

- **Speed mode resets.** Turning AUTO on resets speed mode, so `--speed` taps SPEED afterwards. The tap landed during
  M02, so ×5 truth starts at M03.
- **The bubble barely shows.** At ×5 on auto, lines come every 0.467 s (14 frames) for 48 characters. Each line's
  bubble is up only about 0.1 s of that, with the text complete.
- **Segmentation.** `client_lines.py` found 2 lines at first: `MIN_LINE` 0.85 s is a ×1 animation length, and a speed
  capture is now cut on bubble appearance instead (`segment_speed`).
- **Ink polarity.** Without the bubble, the text region's median is dark, so `ink()` counts the bright background
  (~6,800 pixels); the glyphs on the bubble give ~1,500.
- **Alignment.** 48 lines were found, aligned with `--skip 1`. The evidence is the one long interval: the card switch to
  Emilia falls before found line 37, which is path line 38. The last 3 lines were cut at the section-end stop.

## Fit and checks

### The offset

The motion has run some game time at the line's reference time, the first visible text:
- ×1: best at +0.4 s;
- ×5: best at +0.8–0.9 s, i.e. 0.16 s of recording.

Calibration, card region, all lines (`motion_traj.py score`), by offset:

| Offset (game s) | cal_motions | mlong ×1 | mlong ×5 |
| --- | --- | --- | --- |
| 0 | 21/38 | 19/45 | 18/47 |
| +0.4 | 34/38 | 39/45 | 19/47 |
| +0.8 | 21/38 | 30/45 | 38/47 |

### Margins

- **Calibration errors are near-ties.** The true motion ranks 2nd, with a lead under 0.025, mostly under 0.005. Every
  hypothesis scores about 0.8, because the static body dominates the correlation.
- **Story footage.** On the tuning half (212 lines, both sources), the くりあ and straightbet sightings of the same line
  agree on 58–63% of lines at any offset. Most disagreements are act against no act (59 of 88).
- **What the frames show.** Many story lines show hardly any visible movement in either source. On some straightbet
  lines the choice buttons cover the card's lower half from game time 0.5 s, since the choice comes up within the
  moments at ×5.

Agreement where both sightings lead by L (tuning half), per region and ×5 offset:

| Region, ×5 offset | L = 0.006 | 0.01 | 0.015 | 0.02 |
| --- | --- | --- | --- | --- |
| card, +0.8 | 67/88 | 49/56 | 30/32 | 20/20 |
| face + card, +0.4 | 80/110 | 62/70 | 49/52 | 36/38 |
| face + card, +0.8 | 67/95 | 52/55 (cov 0.36) | 37/38 (cov 0.30) | 26/26 (cov 0.21) |

### First design, and why it changed

- **The first design:** face + card mean, offsets ×1 +0.4 and ×5 +0.8, lead ≥ 0.01. It was overfit:
  - on the held-out half, confident pairs agreed on 56/73 (77%) only;
  - applied (2,714 lines), it made the くりあ ranges of the viewer comparison worse (1010:83-110 card score per moment
    −0.02 to −0.03; 1025:80-95 −0.01 to −0.06).
- **The cause.** The ×1 offset belongs to how a source's line time was taken, not to the speed:
  - client captures: first ink (`client_lines.py`);
  - くりあ recordings: the OCR's first sighting.
- **The ×1 offset on story footage**, from the cross-source halves at ×5 +0.8:

| ×1 offset | All lines (tuning / held-out) | Confident at 0.01 (tuning / held-out) |
| --- | --- | --- |
| −0.2 | 145 / 149 of 212 | 82/88 / 80/88 |
| +0.4 | 117 / 119 of 212 | 52/55 / 56/73 |

### Chosen design

- face + card mean;
- per-source offsets (`motion_traj.js` `offsetOf`):
  - straightbet and ×5 captures: +0.8;
  - ×1 client captures: +0.4;
  - くりあ: −0.3, the middle of the tuning half's plateau (−0.4 to −0.2 with ×5 0.4–0.8, all within 88–92%
    confident agreement).
- applied at lead ≥ 0.015 (`apply_detections.py` `D6_LEAD`).

Held-out half (212 lines, nothing re-tuned):

| Lead | Agreement of both sightings | Coverage くりあ | Coverage straightbet |
| --- | --- | --- | --- |
| all | 149/212 (70%) | 1.00 | 1.00 |
| 0.01 | 81/90 (90%) | 0.72 | 0.51 |
| 0.015 | 57/60 (95%) | 0.59 | 0.36 |
| 0.02 | 41/44 (93%) | 0.50 | 0.28 |

Real-client truth (offsets ×1 +0.4, ×5 +0.8, as in production for `cl_` captures):

| Lead | ×1 (cal_motions, cal_cont, cal_cards, cal_flow, mlong_x1) | ×5 (mlong_x5) |
| --- | --- | --- |
| all | 81/99 (acts 65/82, none 16/17) | 35/47 (acts 26/36, none 9/11) |
| ≥ 0.01 | 52/54 (96%; acts 40/42, none 12/12) | 18/18 (acts 15/15, none 3/3) |
| ≥ 0.015 | 48/49 (98%; acts 37/38, none 11/11) | 16/16 (acts 13/13, none 3/3) |

## Production run and roll-out

**The run.** `run.mjs detect "motions=traj&placement=keep&out=motions_d6.json" --workers 4` (`viewer/src/motion_run.js`):
- 24.7 minutes, every frame from the frame store;
- the store gained the motion moments (`frame_store.py`, `MOTION_G` per line), now 20 GB;
- the run is decided in scenario order, with every hypothesis's score kept;
- `motion_traj.py check` passed.

Decisions on 5,148 lines:

| Decision | Lines |
| --- | --- |
| act | 2,570 (top act nayamu, 412) |
| idle | 2,348 |
| loop | 143 |
| carry | 87 |

- **Lead quartiles:** 0.004, 0.012, 0.024.
- **Skipped:** 91 lines, all `subaru_butler02`. Its motion folder is empty: its controller is
  `AC_subaru_butler01_ver2`, and the viewer's extraction does not link butler01's motions. The old detector could not
  score it either.

**Apply** (`apply_detections.py`, backup `archive/backup/d6_before/`):
- applied on 2,256 lines (lead ≥ 0.015), of which 1,136 changed;
- 2,892 lines below the lead keep the card step's one-frame decision;
- `check_structure.py`: hard errors 2, as before;
- `diff_fields.py` (key-matched): only `motion` (1,110 lines) and `_src.card_motion` / `card_idle` / `data_motion` /
  `motion_d6` moved;
- two apply runs give identical files.

**The old decisions.** On the 109 lines of the cross sets where both sightings lead by 0.01 and agree, the published
one-frame decision (all くりあ references there) matched on 69 (63%).

### Viewer comparison before and after

`run.mjs compare`, tags `d6pre` and `d6post2`. Mean card correlation per moment at 0.5 / 1 / 1.5 / 2 s:

| Range | Source | Before | After | Lines better / worse (card) |
| --- | --- | --- | --- | --- |
| 1010:83-110 | くりあ | .642 .674 .703 .720 | .644 .665 .697 .725 | 2 / 4 |
| 1025:80-95 | くりあ | .673 .672 .775 .719 | .671 .673 .773 .721 | 0 / 0 |
| 1042:1-40 | straightbet | .694 .648 .648 .648 | .683 .650 .649 .659 | 3 / 2 |
| 1013:100-140 | straightbet | .618 .598 .618 .611 | .620 .608 .626 .619 | 3 / 0 |

The first design (×1 +0.4, lead 0.01) had made the くりあ ranges worse; see above. This comparison is a coarse check for
motions: the scene and card regions are mostly background and body.

## Raising coverage (2026-11-17, second pass)

### Scoring variants: no gain

`motion_run.js` computes four variants from the same renders. The set mode scores the evaluation sets
(`viewer/public/data/mtraj_eval.json`: the calibration captures and both cross halves, 994 sightings), and
`motion_traj.py evalsets` reports them:
- `v0`: face + card correlation, as before;
- `w`: the card region at half resolution, each pixel weighted by the candidates' spread there at that moment;
- `d`: correlation of the deviations from the candidates' mean render;
- `dw`: `d` with the weights.

| Variant, lead | Held-out agreement | Coverage くりあ / straightbet | Real-client ×1 |
| --- | --- | --- | --- |
| `v0`, 0.015 | 57/61 | 0.60 / 0.38 | 46/47 |
| `w`, 0.035 | 34/38 | 0.62 / 0.25 | 33/34 |
| `dw`, 0.02 | 91/127 (72%) | 0.87 / 0.69 | 60/62 |

- `w` widens the lead scale but gives no more coverage at the same agreement.
- `d` and `dw` are the best on the clean captures but disagree across sources on story footage, so their confidence
  does not carry over.
- The straightbet client's background framing (1/0.9; `CLIENT_FRAME`, now used for `sb_` and `cl_` sightings) moved
  every variant by a line or two.

`v0` stays.

### Per-source thresholds

Straightbet sightings leading by 0.01–0.015 agree with confident くりあ sightings of the same line on 15/17 (tuning)
and 15/15 (held-out); the client at ×5 is 20/20 at 0.01. Below 0.01 they agree on 55–62%, no better than the old
decisions.

くりあ sightings leading by 0.01–0.015 agree with confident straightbet sightings on 5/5 and 6/8. Too few lines, so
くりあ stays at 0.015.

So `D6_LEAD` = {×1: 0.015, ×5: 0.01}.

### Every sighting of a line

The production run now scores every sighting (`sightings=all`):
- the previous line comes from each recording's timeline, at most 3 entries back;
- a line's decision is the class all its confident sightings agree on;
- confident sightings that disagree (4–8% of two-sighting lines in the cross halves) keep the old decision.

Averaging the sightings' scores was tried first. It lowered coverage: 123 lines confident against 135 for the くりあ
sighting alone, on the tuning half.

### The old decisions

Where D6 is confident (reference sightings, first production run), the old one-frame decision matched it on 466/687
くりあ lines (68%) and 867/1,528 straightbet lines (57%).

### A bias filter

One act winning a character's lines throughout a recording looks like a bias, not a reading. Example: straightbet's
Elsa wins act_nayamu with a lead of ~0.08 on 9 of 12 confident lines of `sb_voYBV1xjY`, including lines where the くりあ
sighting confidently shows ikaru. The viewer comparison showed the two such lines in 1025 getting worse (−0.11, −0.13).

Over the chapter:
- 13 recording-and-card groups have one act taking at least half of five or more confident decisions;
- the straightbet decisions in those groups agree with the くりあ sightings of the same lines on 7/12, against 356/414
  for the others;
- they no longer count as confident (`d6_dominance`, 54 lines).

### Result

The run over every sighting:
- `sightings=all`, 48.9 minutes on 4 pages;
- 1,309 lines have 2–5 sightings;
- `motion_traj.py check` passed.

Applied on 2,753 of 5,148 lines (54%; was 2,256, 44%):

| Applied from | Lines |
| --- | --- |
| 1 sighting | 1,917 |
| 2 sightings | 720 |
| 3–5 sightings | 116 |

- 1,481 lines changed.
- Below the lead: 2,329.
- Confident sightings disagreeing: 66.
- `check_structure.py`: 2 hard errors, as before.
- `diff_fields.py` against `archive/backup/d6_before`: only `motion` (1,459 lines) and the motion `_src` keys moved.
- Two apply runs are identical.

**Full-chapter cross-source agreement.** Lines whose くりあ and straightbet sightings are both confident (excluding
dominated decisions) agree on 356/414 (86%). That is lower than the 91–95% of the cross halves, which were runs of clean
consecutive lines. It implies roughly 93% per confident sighting on story footage.

Viewer comparison against `d6pre`, mean card correlation per moment at 0.5 / 1 / 1.5 / 2 s:

| Range | After | Lines better / worse |
| --- | --- | --- |
| 1010:83-110 | .657 .660 .700 .730 | 3 / 2 |
| 1025:80-95 | .672 .675 .777 .718 | 0 / 0 |
| 1042:1-40 | .678 .637 .640 .651 | 5 / 5 |
| 1013:100-140 | .617 .607 .627 .618 | 3 / 1 |

## Noise compensation (2026-11-17, third pass)

### Variants

The idea tested: reduce what differs between recordings and renders, so that the right motion stands out. Variants in
`motion_run.js` set mode, compared at matched coverage (`motion_traj.py evalnoise`: per speed, the threshold reaching a
target share of confident sightings on the tuning half):
- `b`: frame and render both blurred (5×5 box at compare size), against compression;
- `cn`: each colour channel normalised on its own, against per-recording tone and white balance;
- `n`: each candidate also rendered with the eyes closed and the mouth open, the best state per moment, against blinks
  and lip-sync;
- `a`: the recording's crop aligned per sighting, shift ±11 px and zoom ±3%;
- `all`: everything together;
- `+u`: the late moments of choice lines dropped (choice overlay).

### First half of the evaluation set

482 sightings, tuning half only; the run was stopped there. At 60% coverage:

| Variant | Tuning-half agreement | Real-client ×1 | Real-client ×5 |
| --- | --- | --- | --- |
| `v0` | 54/63 | 45/46 | 25/25 |
| `b` | 57/67 | 44/45 | 20/20 |
| `cn` | 55/62 | 46/47 | 26/26 |
| `n` | 54/63 | 45/46 | 22/23 |
| `a` | 49/60 | 53/55 | 26/27 |
| `all` | 49/58 | 43/44 | 20/20 |

`+u` changed nothing beyond a line or two. Blur, channel normalisation and eye/mouth states are within noise of the plain
score: they are not adopted.

### The alignment, per recording

Medians of the per-sighting shifts, in panel pixels:
- the real-client captures: 0 (spread ≤ 1 px), the check that the method is sound;
- くりあ 03, 04, 02: near 0;
- several straightbet videos: −3;
- くりあ 06, 07, 08 and straightbet `sb_a6Bp…`, `sb_dPJL…`: −11 vertically, at the edge of the search, often with a zoom
  change.

So framing differs per recording, partly beyond the per-line search's reach. That is why per-line alignment helped the
clean captures and not story footage.

### One calibration per recording

`motions=traj&calib=fit` fits each recording's shift and zoom on 16 confident non-choice lines that are not in the
evaluation set: a coarse-to-fine search (16 px down to 1 px; zoom ±4%), taking the median. It ran in 6.4 minutes and
calibrated 43 recordings (`archive/detect/motion_calib.json`):
- くりあ 01–05: within 2 px;
- くりあ 06, 07, 08: −7 px vertically;
- about half the straightbet videos: −8 to −12 px vertically with zoom 0.98–0.99;
- the rest of straightbet: within 3 px;
- spread within a recording typically 2–6 px; a few videos are noisy (horizontal spread ~20 px).

Variant `c` scores with the calibrated crop. Both halves at matched coverage (`vs=v0,c`):

| Coverage | Plain, tuning | Calibrated, tuning | Plain, held-out | Calibrated, held-out |
| --- | --- | --- | --- | --- |
| 0.4 | 34/38 | 40/43 | 36/38 | 46/49 |
| 0.5 | 61/66 | 62/67 | 66/70 | 64/68 |
| 0.6 | 78/91 | 77/89 | 80/86 | 74/84 |
| 0.7 | 93/116 | 98/115 | 95/107 | 94/112 |

Real-client truth is the same for both (×1 46/47, ×5 25–26 at 0.6). Not adopted: no gain on the held-out half, slightly
worse at 0.6–0.7.

### Why compensation does not help

The real-client captures settle it:
- they need no alignment (offset 0);
- they have the least compression and no second client;
- their errors are still near-ties: the true motion ranks 2nd by under 0.005, and every hypothesis scores ~0.8.

So the limit is not recording noise. Two causes remain:
- **The motions are alike.** Several acts look nearly the same over the first seconds.
- **The renderer differs from the client.** The talk layer, the face and cheek layers, and lighting details differ from
  what the client draws.

Compensating the recordings cannot separate what the renders themselves do not separate. What could:
- **Renderer fidelity:** the client's talk layer and the cheek layer;
- **More frames over the motion:** at ×1 the line lasts long enough for later moments;
- **Region-specific matching:** where two acts differ (an arm against a head tilt).

The tooling stays in place: the variants in `motion_run.js` (`vs=`), the calibration (`calib=fit` / `calib=use`), and
`motion_traj.py evalnoise`.

## Done-when

"Golden agreement ≥ 95%" cannot be scored: F6 (the golden set) does not exist. In its place:

| Check | Result |
| --- | --- |
| Real client ×1, lead 0.015 | 46/47 |
| Real client ×5, lead 0.01 | 20/20 |
| Story footage, held-out cross halves, くりあ 0.015 / straightbet 0.01 | 72/76 (tuning half 77/85) |
| Story footage, whole chapter, both sources confident | 356/414 (86%) |

Two sightings agreeing is not truth, but they are independent recordings at different speeds.

## Open

- **Below the lead (2,329 lines)** keep the old one-frame decision.
  - For straightbet that is the wrong-time decision.
  - D6's below-lead straightbet decisions agree with confident くりあ sightings on only 55–62%, no better.
- **More discriminating scores.**
  - Pixel weighting and deviation scores did not help on story footage (above).
  - What separates hypotheses on story lines is still open. Candidates: a matcher per body region (head tilt, arms);
    the talk layer and blinks rendered.
- **The viewer's own motion timing.** Whether the viewer starts a motion where the client does, relative to the first
  text (the offsets above say the sources differ by ~0.7 s at ×1), was not checked.
- **`subaru_butler02`:** link butler01's motions in the viewer data (91 lines).
- **The ×5 client.** On auto it shows each line's bubble for only ~0.1 s, and lines come every 0.467 s whatever their
  length. That is unexplained; straightbet tapped through instead.

## Production run with the renderer-fidelity settings (2026-11-18)

`run.mjs detect "motions=traj&placement=keep&sightings=all&ss=1&ssres=0.5&smooth=high&out=motions_d6.json" --workers 4`:
eased motion curves, refitted client framing, renders at half the stage size (540×720) scaled down smoothly. The
per-source compensation is unchanged: offsets ×5 +0.8, くりあ −0.3 (refit checked flat under the new settings,
`docs/notes/renderer-fidelity.md`), `CLIENT_FRAME` for straightbet, `KR_FRAME` for くりあ; leads ×1 0.015, ×5 0.01;
the dominance filter.

- 113.6 minutes (the previous run 48.9); `motion_traj.py check` passed. A test on ch001_s1017 (64 sightings, 2.4 min) came first.
- Decisions on 5,148 lines: act 2,460, idle 2,208, loop 403, carry 77. Lead quartiles 0.0031, 0.0097, 0.0204.
- Confident sightings: くりあ 758/1,340 (was 751), straightbet 2,201/5,303 (was 2,703; 51% → 41.5%). The straightbet drop is spread over every video, both those the calibration found framed higher and the rest, so it is not framing. Margins on straightbet story footage are narrower under the new renders, while on the ×5 emulator truth they widened (confident 20 → 26 of 47).
- Applied (`apply_detections.py`, backup `archive/backup/d6ss_before/`): 2,321 lines (was 2,753), 1,253 of them changed from the card step's decision; 2,771 below the lead; 56 conflicting.
- `check_structure.py`: 2 hard errors, as before. `diff_fields.py` against the backup: only `motion` (895 lines) and the motion `_src` keys moved. Two apply runs are identical.

**The leads under the new settings.** Single-source truth accuracy by lead (evaluation set, half-size renders; old settings in brackets):

| lead | ×1 (99) | ×5 (47) |
| --- | --- | --- |
| 0.004 | 77/78 (67/72) | 31/32 (28/31) |
| 0.006 | 75/76 (62/65) | 29/29 (26/27) |
| 0.008 | 72/73 (58/60) | 27/27 (20/20) |
| 0.01 | 69/70 (54/56) | 26/26 (20/20) |
| 0.015 | 59/60 (46/47) | 23/23 (17/17) |

The leads were chosen under the old settings. On truth, the new renders hold their accuracy down to about 0.006 at both speeds. The truth captures are cleaner than story footage, though (no second client, little compression), so a lower lead there is not proven on story lines. Not changed yet.

## Variant groups and lower leads (2026-11-18)

**The misses first.** The 17 misses on real-client truth (half-size run, every sighting):
- 8 were a variant of the true act: Subaru odoroku2 → odoroku (2), Emilia hohoemu → hohoemu03 (3), Emilia bikkuri → odoroku (3).
- 8 were an act against no new act (loop or carry).
- 1 was a bad frame (zuboshi, the truth scoring 0.66).

The variants also cost coverage. An exact twin (Subaru odoroku/odoroku2, Emilia odoroku/odoroku02) scores the same on every sighting, so a line showing either act leads by 0.0000 and never clears any threshold.

**Measuring alike.** `run.mjs detect "motions=traj&variants=1&ss=1&ssres=0.5&smooth=high&out=motion_variants.json" --workers 4` (0.8 min): per card, every act's chain rendered at the production moments, in each source's framing and offset over the card's most frequent background, and every pair's render similarity in the matcher's feature space. Pairs by 1 − similarity, at the worst of the first 8 moments, worse source:

| Band | Pairs | What they are |
| --- | --- | --- |
| < 0.002 | 46 | exact twins: odoroku/odoroku2, odoroku/odoroku02, egao/egao02/egao03, hohoemu/hohoemu02, uru/uru02, shinitakunai/02 |
| 0.002–0.01 | 27 | named variants (hohoemu03, egao on other outfits, emilia_dress01 odoroku02) and look-alikes (hood nayamu/normal03, nemaki03 and hood shinken02/tameiki, Ram kanashimu/kangaeru) |
| 0.01–0.03 | 31 | acts that differ in the face: bikkuri/odoroku, shinken/tameiki, kanashimu/tameiki |
| ≥ 0.03 | 6,838 | everything else |

`motion_variants.py groups` (cut 0.01, complete linkage) gives 43 groups on 19 cards (`archive/detect/motion_groups.json`). The face-differing band stays split, since the face is where a wrong pick shows.

**On truth** (`motion_variants.py eval mtraj_ss05`; a pick inside the truth's group counts as right):

| Lead | ×1 acts | ×1 groups | ×5 acts | ×5 groups |
| --- | --- | --- | --- | --- |
| 0 | 89/99 | 92/99 | 40/47 | 42/47 |
| 0.004 | 77/78 | 85/87 | 31/32 | 34/35 |
| 0.006 | 75/76 | 82/83 | 29/29 | 32/32 |
| 0.01 | 69/70 | 74/75 | 26/26 | 28/28 |
| 0.015 | 59/60 | 63/64 | 23/23 | 25/25 |

**Applied** (`apply_detections.py`: a group is one class for the lead and the dominance filter; the line gets the group's act scoring best over its confident sightings; `D6_LEAD` = 0.006 at both speeds; backup `archive/backup/d6grp_before/`):
- 3,245 of 5,148 lines (63%; was 2,321 with the old leads and 2,753 before the new renders).
- Below the lead: 1,757. Confident sightings disagreeing: 146.
- Decisions: no new act 1,833; top acts nayamu 251, bikkuri 206, odoroku 185. 166 lines took a grouped act. 26 recording-and-card classes are held back by the dominance filter.
- `check_structure.py`: 2 hard errors, as before. `diff_fields.py` against the backup: only `motion` (763 lines) and the motion `_src` keys moved. Two apply runs are identical.

The truth captures are cleaner than story footage, so 0.006 is proven on the client's own frames only. What is left is mostly act against no new act, which the leads cannot separate.

## Every line takes a D6 decision (2026-11-18)

Until now the 1,903 lines without a confident decision (1,757 below the lead, 146 with confident sightings disagreeing) kept the card step's one-frame decision. For straightbet references (1,601 of them) that decision compared the act at 1 s with a frame 1 s into the recording, which is 5 s of game time in speed mode. D6's own best agreed with it on 27% of those lines (くりあ: 43%).

On real-client truth, below the lead (groups, lead 0.006):

| Pick | ×1 | ×5 |
| --- | --- | --- |
| D6 trajectory (8 moments) | 10/16 | 10/15 |
| one moment (game 1.1 s, as close to one-frame as the scores allow) | 9/16 | 5/15 |

So these lines now take D6's decision too: the sighting leading most, skipping one the dominance filter flags unless it is the only one. It is marked `_src.motion_d6[1]` = `low: below lead` / `low: conflict`.
- 5,148 lines take a D6 decision: 3,245 confident, 1,903 low. The 91 `subaru_butler02` lines still have no motions to score.
- Low picks: no new act 845 (44%), then nayamu 106, unazuku 98, tameiki 85; no act dominates.
- `diff_fields.py` against `archive/backup/d6low_before/`: only `motion` (1,436 lines) and the motion `_src` keys moved. `check_structure.py`: 2 hard errors, as before. Two apply runs are identical.

## A look at low-confidence lines (2026-11-18)

`run.mjs detect "motions=traj&sheet=motion_sheet_low.json&ss=1&ssres=0.5&smooth=high&out=motion_sheet_low_out.json"` renders each listed line's pick and runner-up next to the recording; `motion_sheet.py` draws the sheet (`archive/detect/motion_sheet_low.png`, 24 random low-confidence lines, 14 straightbet, 10 くりあ).

The motions mostly look plausible at this size. Four of the 24 are the wrong character or outfit, so no motion choice could be right there:
- 1002:26 (くりあ 07): a bald thug in a headband (大柄なチンピラ) read as wilhelm_weapon02, card score 0.80;
- 1003:27 (straightbet): a grey-haired thug with a chain collar (痩せぎすなチンピラ) read as subaru_tshirt01, 0.79;
- 1007:14: a hooded figure (the speaker is フェルト) read as subaru_winter_hunter01;
- 1029:192: Emilia in her usual dress read as emilia_nemaki03 (nightwear).

The first two passed the card step as confident readings. The thugs are likely characters with no model among the candidates, so the closest model wins.
