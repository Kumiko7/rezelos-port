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

## Done-when

"Golden agreement ≥ 95%" cannot be scored: F6 (the golden set) does not exist. In its place:
- **Real-client truth**, at the applied lead: ×1 48/49, ×5 16/16.
- **Story footage, held-out cross-source agreement** at the applied lead: 57/60 (95%), covering 59% of くりあ and 36%
  of straightbet sightings. Two sightings agreeing is not truth, but they are independent recordings at different
  speeds.

## Open

- **Below the lead (2,892 lines)** keep the old one-frame decision. For straightbet lines that is the wrong-time
  decision. On the client captures, D6's own below-lead decisions are right only about 60% of the time, no better.
- **More discriminating scores.** Every hypothesis scores ~0.8, because the static body dominates. Weighting the pixels
  where the hypotheses' renders differ, or summing both sightings of a line (1,113 lines have both), would raise
  coverage.
- **The viewer's own motion timing.** Whether the viewer starts a motion where the client does, relative to the first
  text (the offsets above say the sources differ by ~0.7 s at ×1), was not checked.
- **`subaru_butler02`:** link butler01's motions in the viewer data (91 lines).
- **The ×5 client.** On auto it shows each line's bubble for only ~0.1 s, and lines come every 0.467 s whatever their
  length. That is unexplained; straightbet tapped through instead.
