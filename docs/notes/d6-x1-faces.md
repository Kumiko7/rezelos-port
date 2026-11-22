# D6 at x1 for straightbet, a card-on offset, and face motions (2026-11-20)

straightbet played at x1, not in the speed mode (`docs/notes/straightbet-speed.md`). D6 had read its recordings as x5:
moments at game time / 5 (0.06-0.6 s of real time for moments meant to span 0.3-3.0 s). Fixed here, and D6 gains face
motions (the face layer the client turns on only for a `face_` name in a line's motion entry).

## Changes

- **Time model.** `motion_traj.js` `speedOf`: x5 only for `*_x5` real-client captures (`?sbspeed=5` brings back the old
  reading for evaluations). The client framing comes from the source (`clientFramed`: `sb_*`, `cl_*`), not from the
  speed. Same rule in `motion_traj.py`, `motion_eval_runs.py`, `frame_store.py` (moments; compare offsets), `compare.js`
  (`SPEEDUP`), `review_lines.py` (`SPEED`), `fidelity.js`, `detect.js` (framing), `apply_detections.py` (`D6_LEAD` key).
- **straightbet's offset**: −0.3 (was +0.8 at x5), the same as くりあ's; both take a line's time from the OCR's first
  sighting.
- **Card on** (`CARD_ON` = 0.3, `motion_traj.js`; `Scorer.card_on`): a card that has just come on has run 0.3 s more
  at the line's reference time (its motion starts as the card is set, before the fade-in and the wait to the text;
  motion-start.md).
- **Faces** (`motion_run.js`): the best act of each variant is also rendered with each face motion no act covers
  (`extraFaces`: `face_<x>` with no `act_<x>`, not talk / cheek / option; median 1 per model, subaru01 14), the face
  layer from the act's start (weight over 0.25 s, the `_w` loop from 0.9 of the clip). `out[v].face = {act, name, gain,
  mixed}`: gain on the face region alone (the face layer changes only the face), mixed on face + card.
- **Apply** (`apply_detections.py` `d6_face`): on a confident act, the face every sighting that chose that act agrees on,
  each with gain ≥ `D6_FACE_LEAD` 0.02, is appended to the motion entry (`AC_x_act_y,AC_x_face_z`; `_src.motion_face`).
  The viewer's face layer plays it.
- **Frame store** `build`: a store counts as up to date only if it holds every frame the moments want now (95 of 106
  straightbet stores lack the x1 moments and are rebuilt by the next frame_store stage, about 47 s each).
- `motion_traj.py` `Scorer` offsets can be keyed by source (`kr`, `sb`, `cl`, `x5`; `source_of`).
- `review_shots.mjs`: `job.query` (compare options, e.g. `play=1&mscale=1`).

## Subset checks

**Speed and offset**: cross-source halves (chapter-1 lines seen by both くりあ and straightbet; no truth, agreement of the
two sightings), score caches rebuilt with today's renders (`mc_cross{0,1}_{x1,x5}.shard*.bin`), face + card, くりあ −0.3:

| | x5 reading (+0.8) | x1, sb −0.3 | x1, sb −0.3, card on +0.3 |
| --- | --- | --- | --- |
| tuning half, all lines | 112/159 (cache partial) | 175/212 | 178/212 |
| tuning half, both lead ≥ 0.015 | 54/59 | 121/123 | 127/130 |
| held-out half, all lines | 149/212 (d6-motions.md) | 169/212 | 178/212 |
| held-out half, both lead ≥ 0.015 | 57/60 (d6-motions.md) | 109/109 | 116/118 |

The x1 sb offset sweep on the tuning half (all lines): +0.8 144, +0.4 115, 0.0 162, −0.2 177, −0.3 175, −0.4 177;
card on +0.2..+0.4 best (178-181).

**Faces** (`faces_eval3.shard*.json`: the evaluation set; `faces_pos3.json`: lines around the known winks):
- Real-client captures (145 lines, scenarios with no face motions): face-region gain ≥ 0.02 on 0 lines (≥ 0.01: 2).
- Story footage (724 sightings): fires on 92 at 0.02; where both sightings of a line fire, they name the same face on
  18 of 23 (at 0.03: 7/10). Most frequent: Elsa's `face_shitanamezuri` (both sources, many lines).
- 1028:93 (Elsa) looked at at x1 (`archive/review/faceat/elsa/elsa.png`): the recording shows half-lidded eyes and a
  smile; the data's act_nayamu closes her eyes; with face_shitanamezuri the face matches.
- **Winks are not detected.** On 1005:4 face_doya is the best face but gains 0.008; on 1005:99 and 1012:114 other faces
  win narrowly. One closed eye is a few pixels at detection's compare size, and the acts of these lines are not
  confidently read. The three known wink lines need overrides (`motion: AC_subaru01_act_<x>,AC_subaru01_face_doya`).

**Apply** with the new code over the current overlays: every published file unchanged (the D6 outputs held hold no
faces yet; chapters 0-1 locked, check passed). Backup `archive/backup/d6x1_before_1120_2258/`.

## Batch reset

Chapters 2 and 3 (`archive/detect/batch/ch2`, `ch3`): `frame_store`, `motions` and `final` cleared; the next `batch.bat`
rebuilds the straightbet frame stores, runs the motions at x1 with faces, applies, and runs `final` again. Card detection
reads at 1 s of recording time and is not affected.

## Not done

- **Chapters 0-1**: redone by the batch's chapters lane first (`chapter_pipeline.py motions01`), with the lock open for
  motions only (ch1-lock.md, "Motions only"); relocked by hand after reading the diff.
- **Act variant tables** (`motion_variants.shard*.json`, `motion_groups.json`) were rendered with straightbet's old
  offset (+0.8 at x5 moments); the variants stage only renders cards with no table. Regrouping changes chapter 1's apply,
  so it waits with chapters 0-1.
- Eye-level face detection (winks): a crop of the eyes at a higher resolution would be needed.

## Checked against the real client (2026-11-20, capture `faces_x1`)

Calibration set `faces` (`make_calibration.py faces`, section 9909, 48-character lines, x1 auto) captured in the
emulator client (`client_capture.py archive/calibration/cal_faces.json faces_x1`; reference `cl_faces_x1`), and the
viewer rendered on the same file at x1 (`review_shots.mjs`, `query: play=1&mscale=1`; `run: true` plays lines 1-7 on
in one item, so what a line leaves on carries). Sheets: `archive/review/faces_x1/faces_sheet.png` (each line alone),
`carry_sheet.png` (played on).

| Line | Motion | Client | Viewer | card / face correlation |
| --- | --- | --- | --- | --- |
| F01 | act_zuboshi,face_doya, card comes on | wink held | wink from ~0.8 s, held | (no reference time: the capture starts after line 1's text) |
| F02 | none | the wink stays | stays (played on) | 0.95 / 0.93 |
| F03 | act_egao alone | the face cleared, egao | the same | 0.91 / 0.87 |
| F04 | act_hohoemu,face_kanrui | blush, tears | the same | 0.93 / 0.90 |
| F05 | face_konwaku alone | sweat, wide eyes, no act | the same | 0.96 / 0.94 |
| F06 | elsa act_nayamu,face_shitanamezuri, card change | half-lidded smile | the same | 0.90 / 0.88 |
| F07 | none | the face stays | stays | 0.89 / 0.90 |

The viewer's face layer does what the client does: a face named with an act (or alone) shows at once and holds through
its `_w` loop, a line without a motion keeps it, the next motion call clears it. The scores sit at the renderer's
measured fidelity on client captures (renderer-fidelity.md: face 0.93, card 0.97 held out). Blinks keep their random
timer (one viewer blink on F07 at 0.8 s).

## No motion evidence (2026-11-22)

The first chapter 0-1 run failed its check on one sighting: 1006:58 in `sb_62yh94R-XpI` at 187.5 s scored every act
0.3827. The line was up 0.5 s; at x1 only one moment fits (0.3 s), and straightbet's offset −0.3 puts it at game time
0.0, where every act's chain is on its first frame, so every act renders the same pose (at x5 the same half second had 6
moments). `motion_run.js` now skips a sighting whose acts all score the same (as one without frames); its line takes its
other sightings' decision. Section 1006 was rerun and spliced into `motions_ch01.json` (lines 58 and 135 skipped, 136's
previous-line context changed; nothing else), which then passed the check. Of 5,421 straightbet sightings in chapters
0-1, 61 have one moment and 165 two; ties among acts are rare on them (2 of 45, 9 of 83 act decisions).
