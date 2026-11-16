# D4: quakes, cardout, profileset, lensflare, wait (2026-11-16)

The rest of D4's command list after the wipes, junction banner and effects. Scripts:
- `analysis/scripts/detect_quake.py` (`scan`, `calib`, `review`), events `archive/detect/quake_events.json`, overlay
  `archive/detect/quake_review.json` (keyed by line key);
- `review_commands.py` (class `quake` into `commands.json`).

Kymograph sheets go to `archive/detect/fx_review_sheets/quake_*.jpg` (git-ignored). Everything said about what a
picture "shows" is my reading of a sheet: a candidate, not evidence.

## Quakes

**Result.**
- `quake,cardquake` on 262 lines of chapters 0-1: 201 in slot 1, 71 in slot 2. 10 lines have two quakes, so 272
  entries; class `quake`, confidence medium.
- 204 of these lines have only straightbet (×5) sightings.
- Only `command` moved, on those 262 lines (`diff_fields.py`; annotated: `_src.commands`, `_src.data_command`).
- check_structure: 2 hard errors before and after.
- A second `apply_detections.py` run changes no field. The scenario is byte-identical; the annotated files are
  byte-identical from the third run (the documented key reorder).

**Client** (`cl_lib_b06`, the effect library's quake lines, kymographs in `quake_ref.jpg`):
- `cardquake` is a damped horizontal oscillation of about 0.3 s, 6-10 frames at 30 fps.
- `cardquakemiddle` is the same for about 1 s (19-29 frames).
- `cardquakeloopon` is a smooth wobble with a period of about 1 s, slow enough per frame that the detector does not
  fire on it.
- The whole picture shakes, background included: every column of the kymograph zigzags. The UI bar stays.
- Peak-to-peak (70×90 px): S 8.3, M 9.5 and 5.5 (two M,H lines), L 14.0. Size cannot be read from one sighting, so
  the command keeps the defaults (M,H); the measured peak-to-peak is in the evidence.
- Every reviewed event is horizontal.

So the event survey's `shake_x` ("card and background oscillate together", 96 sightings, `d4-event-survey.md`) were
quakes. The survey's "Not found: a quake" rested on the assumption that only the card moves.

**Detector** (`detect_quake.py`, 30 fps; the 15 fps proxies alias the quake away). The card region (rows 60:240, cols
32:172 of the 1/4-scale panel, resized to 70×90) is phase-correlated frame to frame. An event needs, within 6 frames:
- at least 2 swings of |shift| ≥ 2 on one axis, of both signs, with response > 0.2;
- the picture back where it was before the window (|shift| < 1, response > 0.3) within 6 frames after the window.

The first version required the return on the very next frame. At ×5 the swings run about 9 frames, so that missed
straightbet quakes (sb_dPJL3kF3aGI 103.0); the 6-frame allowance fixed it.

**Calibration** (`calib`, stored in the overlay's meta):

| Set | Events | Result |
| --- | --- | --- |
| Library captures b00-b07 (435 effect lines) | 40 | 39 on quake lines; the 1 false is the item006 cut-in sliding in |
| One-shot library quakes (14 lines) | | 13 found; S,V missed |
| s1002 played by the real client without quakes (12.8 min) | 0 | |
| `cl_cal_cards` (39 card motions) | 0 | |

**Review** (`review`: kymograph sheets, one band of the panel per frame stacked in time, contrast-stretched for night
scenes). An event belongs to the latest sighting whose window holds it: from LEAD before the text to the line's body
(at most 8 s).
- LEAD is 1.0 s at ×1 and 0.45 s at ×5. Accepted events bunch up to 1.0 s before the next text at ×1 (none at
  1.0-1.2 s) and to 0.4 s at ×5: the same game time, the quake starting before the text box animates in (s1028:113 at
  −0.84 s in 07_, −0.17 s in sb_a6Bpg-wIB5k).
- Of 555 events in line windows: 466 accepted, 55 rejected, 34 held. The rejects are effect bursts, smoke, flashes,
  black or white transitions, light streaks, a water ripple, and a card swooping in.
- Held: s1014:10/11 (2-3 s of banded jitter and flicker in both recordings), s1009:87 (jitter under a fire effect),
  s1002:182 and 189 (a smooth wobble like the library's loop quake), and 2 dark, unclear events. The loop quake is
  not applied: its start and stop lines (`cardquakeloopon/off`) cannot be placed from two sightings.
- Per-sighting agreement: 57 accepted lines have more than one sighting. Of their 64 other sightings, 48 show the quake
  too (75%; the first detector, 22 of 53).

**Slot.** An onset before the line's text + 0.3 s goes to slot 1, a later one to slot 2 (as `review_commands.py` does
for effects). A second quake more than 0.5 s after the first, on the same sighting, goes to slot 2 when the first is
in slot 1. No `wait` is written.

**Checks.** `check_detect.py` → `== quake`:
- library ≥ 90% and one-shot ≥ 12 of 14;
- 0 events on the client negatives;
- every in-window event has a verdict;
- at most 8% of lines;
- review and `commands.json` hold the same lines.

## cardout

**Client.** A narration line (no `character`) takes the card off by itself (`probe_fog` line 5: the card is gone on the
narration line and comes back on the next card line). So `cardout` only shows where a card leaves while its own line's
text is still up. At x1 in auto mode, the next line's card change takes 1-2 s before its text (dim, out, in), so a
removal in the last 1-2 s of a line cannot be told from the next line's own change.

**Recordings.** For each card line of the くりあ x1 recordings with at least 3 s to the next sighting (1,258 lines), I compared
the card region of the proxy just before the text (t − 0.15 s) with the one at t + 1.5 s. Every line is still current
then, because the auto interval is at least 2.1 s. The comparison went against a bare-background frame of the same
scene, taken from a narration line in the same video (794 lines have one).

Results:
- No tail frame is near the bare background unless the start frame is too (3 lines, both bare: card data issues, not
  a removal).
- The 7 lines whose tail moved towards the bare background, and the 18 largest changes on the 464 lines without a
  reference, are all start-frame artefacts: a card fading in, black, a cut-in, the choice UI, a clip.
- A first pass that sampled at the next text minus 1 s found 12. All are the next line's card change.

**Result.** No `cardout` is visible in chapters 0-1 at x1. None is written.

## profileset

**Client** (`cl_lib_b07`, the profile lines on the street scene, side strips against the base line):

| Profiles | Side-strip change against the base line |
| --- | --- |
| battle, day, echidna, evening | per-channel ratios 1.02-1.05: below the scene-to-scene variation of a recording |
| gacha | about +10% brightness |
| heartbeat | about +10% brightness, plus a pulse: the panel dims about 13% for about 0.4 s every 2.0 s |
| negative, sepia | drastic; the grading then stuck through `off` and `default` (`lib_b07_sepia`) |

**Recordings.**
- The event survey found no sepia or negative picture in 43 recordings (`d4-event-survey.md`).
- The heartbeat rhythm has a clear signature: dips below 0.93 of the ±1 s median, at most 0.6 s long, and at least 3 of
  them 1.8-2.2 s apart. The first `lib_b07` capture, where the profile stuck, gives a run of 8 at depth 0.88. In the
  くりあ x1 recordings there are 2 runs, both of 3 dips at depth 0.49-0.61: card-change dims, not a pulse. Straightbet
  plays at x5, where the period would be different, so it was not used.
- The subtle profiles cannot be separated from scene lighting.

**Result.** No `profileset` is written.

## lensflare

`lensflare,lensflare01` draws nothing visible in the library capture: the frames of the flare lines differ from the
base line only by the text and blinks. It is one of the 19 effects with no onset at this framing
(`s4-fx-library.md`), and the event clusters (`d4-effects.md`) show no flare-like event. There is no reference to
detect against, and none is written.

## wait

**Client** (auto mode, the same as the くりあ recordings):
- On plain lines of the s1002 capture (published data, no waits; 68 same-card, non-choice lines), the interval is
  0.111 × chars + 2.07 s. Its residual against the recordings' model (0.101 × chars + 2.12 s) has median −0.22 s and
  MAD 0.08 s.
- On library lines whose only command is a slot-2 `wait,N`, the interval against the same model is:
  - −0.57 s for N = 1.5 (89 lines);
  - −0.08 s for N = 2.0 (4 lines);
  - +0.93 s for N = 3.0 (85 lines).

So a slot-2 wait replaces the auto margin: interval ≈ 0.101 × chars + N + 0.05 s. A x1 residual r would mean
`wait,N` with N ≈ r + 2.07 s.

**Recordings.** Of 1,536 consecutive くりあ sighting pairs, 287 have no known cause:
- no card or background change;
- no choice, clip, voice, effect or fog;
- the next line is the next id and not a section start.

Their residual is within ±0.5 s on 160. 35 are above +1 s.

The 14 lines with two x1 sightings agree (correlation 0.75, median difference 0.17 s), but on the frames the tail is
not waits:
- the next sighting is not the next line on screen: a line with another card is shown in between, but the sighting
  index has no sighting for it in that video (s1001:30, s1010:128, s1025:150);
- black screens (s1028:191, 8 s);
- a scene flowchart and title card (s1002:272);
- a choice (s1:49).

Only s1021:60 looks like a held pause. Most of the 35 also have the text box empty for 2-3 s before the next text,
which a slot-2 wait would not do (its text stays up).

**Result.** No `wait` is written. The residual becomes usable once each recording's line list is complete: a sighting
for every line on screen.
