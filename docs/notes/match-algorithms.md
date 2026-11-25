# Alternative matchers for cards, outfits, motions and faces (test, 2026-11-25)

Question: does another algorithm than colour correlation (D5/D6) match moving Live2D cards better, and can its score tell
a wrong match? Tested: GMSD, SSIM, gradient correlation, robust colour error (pixel), SmilingWolf/wd-eva02-large-tagger-v3
(tag logits as a feature). Sections 3011, 3046, real-client captures (cal_motions, mlong_x1), and 3054 as a fresh section
for cards. Nothing was applied to published data.

## Result in short

- **Cards / outfits: the tagger is usable.** Open set (about 300 models), three in-line frames per line, nearest render by
  standardised tag logits.
- **Faces / motions: the tagger is not** (57% on client truth). GMSD on the card's own mask is (82/83).
- **The metric was the smaller problem.** Sampling (frames outside the line, default pose only) and a candidate set that
  lacked the shown pose cost more than correlation did.

## Cards (exact outfit)

Truth: the published data, corrected where the frames of a matcher-data disagreement were looked at.

| | 3011 (272) | 3046 (223) |
| --- | --- | --- |
| raw detector (cards_ch3) | 0.408 | 0.422 |
| automatic publish (f366dbb) | 0.500 | 0.601 |
| published now (manual + review) | 0.971 | 0.978 |
| correlation, in-line frames, pose and shift search | 0.952 | 0.946 |
| GMSD, same | 0.960 | 0.946 |
| SSIM, same | 0.960 | 0.951 |
| wd-eva02 | 1.000 | 1.000 |

Two lines (3046:46, 3046:196) were left out as undecidable. Lines where the tagger and the data agree were not checked one
by one, so 1.000 means "no error found". The light calibration used the published cards.

3054 (156 lines on the castle, fresh, no light calibration): raw detector 0.51, published 0.86, tagger 0.98. Of 25
disagreements with the published data the tagger is right on 22; the other 3 are emilia01/emilia02 (undecided).

- **Confidence.** The tagger picks confirmed against the data lead by 0.16 or more (Ledhal 0.39-0.47). Look-alike ties lead by <= 0.01
  (Emilia) and 0.01-0.04 (Rem); Tibby/Hetaro 0.07-0.24. Ties go to the scene vote.
- **Why the raw detector fails:** one frame at t + 1.0 s (101 of the 700 test lines are shorter than 1.1 s, so it falls into the next
  transition), and the default pose only. Correlation reaches 0.95 with both fixed.
- **Pixel shortlists miss cards:** the correlation top 16 lacks the right one on 3.6% of lines.
- **Published data errors seen:** nobody on screen 3011:142, 155, 232, 295, 3046:2; prisonguard01 3011:233, 253;
  kan_prison01 3011:330; chin_prison01 3011:331; subaru_prison01 3046:113, 225; prisoner02 3046:179; zelga01 3046:180;
  ledhal01 3054:8, 10-12, 32, 35, 37, 39, 52, 56, 58, 73, 95, 99, 108, 109, 111, 124, 126-128; hetaro_prison01 3054:138.

## Motions and faces

Real-client truth (83 lines, all hypotheses including loops and face layers):

| metric | top-1 | coverage at 99% precision |
| --- | --- | --- |
| correlation, face + card (as D6, at twice its scale) | 0.940 | 0.80 |
| GMSD on the card's mask | 0.988 | 0.98 |
| GMSD + SSIM of the face | 0.988 | 0.99 |
| gradient correlation | 0.976 | 0.83 |
| SSIM of the face | 0.964 | 0.81 |
| wd-eva02 | 0.566 | 0.28 |

78 against 82 of 83 is four lines: suggestive, not conclusive. 14 metric variants were compared on the same set.

On story lines the published motions come from D6, so agreeing with them proves nothing. Judged by eye with the order hidden:

1. Fixed act timing, new metric (GMSD + robust colour): 12 of 21 decidable disagreements for the new matcher, 9 for the
   published state. No gain.
2. **Widened search** (every act at any time, loop-only acts, face layers on the idle body, +-4 px; SSIM + gradient
   correlation of the face, two frames): **25 of 28**. Both sides drawn at their best-fitting pose; 12 more sheets
   were not decidable. The new state differs from the published one on 338 of 444 lines, many of them small differences
   (published "no motion", shown as a face of another state).

What the widening recovers: expressions that exist only as loops (`act_odoroku_w`, `act_hohoemu_w`, `face_shinken_w`:
detection skips `_w` motions), face layers on an idle body, unknown phase, and a 1-3 px vertical offset of the cards.

**Confidence.** The best fit's absolute score separates most lines: median 0.957 where it differs from the data and 0.978 where
it agrees. Of the judged lines at >= 0.95 the new matcher won 17 of 17, below that 8 of 11. The lines where no render
matched scored 0.70, 0.74 and 0.82, but three others scored 0.96-0.98 while still only partly right (a wound layer, a
half-closed eye: 3011:335, 3011:290, 3011:148). The cut-offs were read on these sheets and need a fresh validation.

Settled frames cannot name the act (any time: 57/72 client acts; most misses are poses that coincide): the early frames
and the act timing are still needed for that.

## Found on the way: card lighting in the viewer

Backgrounds match the recordings (0.98-1.02), the cards do not, per background: adv_bg154a_prison 0.67x, 156a 0.75x,
159a 1.10x (more at the bottom), 011c 1.2x; 153a, 155a about 1.0. The same for every model there. 154a, 156a and 011c use
`clut_evening02`. The matchers were calibrated for it; the viewer was not changed.

## Proposed design (not built)

1. Cards: the tagger on three in-line frames (about 80 s of renders per background and framing, then 0.17 s a line); lead
   >= 0.1 decides, else the scene vote among the tied outfits.
2. Faces: state search (acts, `_w`, face layers, shift) with GMSD + face SSIM on the card's mask; the act is named from the early
   frames among the states that tie.
3. Fit under about 0.85: widen (other card, other frames), then a review flag.

## Reproduce

`viewer/src/match_dump.js` (`run.mjs detect matchdump=<job>.json`) renders cards on transparent. `match_frames.py`,
`match_cards.py`, `match_cards2.py`, `match_motions.py`, `match_wide.py` (global python, torch); `match_wd.py`,
`match_cards_fresh.py` (venv, onnxruntime); `match_cards_eval2.py`, `match_motions_eval.py`. Model and caches:
`E:/Projects/rezelos/match_test`. Job builders, the sheets and the blind key: `archive/review/match_test`. The render dumps
(about 25 GB) were deleted; making them takes about 4 minutes each.
