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

## Second test: a face / motion matcher that is fast and knows when it is wrong (2026-11-25)

**Design** (`state_prep.py`, `state_match.py`, `state_widen.py`, `state_eval.py`):

1. **One atlas per model, no background.** Gradients of the log luminance, inside the card's own eroded mask. Slow light gains
   drop out, so one render per model serves every background. All acts on a 0.1 s grid, every loop (`_w`) and the face layers on
   the idle body: 20k poses for 43 models in 4.4 min.
2. **First pass.** Up to 10 frames of the line; one shift for the line; GMSD on the card + GMSD on the face. Hypotheses are
   trajectories: an act from its start (+-0.8 s), a loop at any phase and its own length, a face layer. States whose settled
   pictures coincide (atlas correlation > 0.9) count as one. Accepted: lead >= 0.015 over the next different-looking state and fit > -0.45.
3. **Widening, rejected lines only.** Each pose's face at its own best position (FFT, +-12 px at half scale), up to 4 settled
   frames, masked gradient correlation. Accepted: >= 0.93 with a lead >= 0.01.
4. What is left: a good fit with a tie (look-alikes), nobody on screen (score < 0.35), or no render fits: review.

**Objective checks**

- Client captures: the state on screen is right on 82/82 lines with an act (first pass), 81/82 (widening alone). The act's
  name or "none": 90/99; every one of the 72 with a label lead > 0.01 right.
- The same chapter 1 line in both recordings (くりあ, straightbet), both accepted, look-alikes merged:

| | pairs accepted of 212 | agree |
| --- | --- | --- |
| tuning half, first pass | 101 | 90 |
| tuning half, with widening | 136 | 120 |
| held-out half, first pass | 116 | 109 (94%) |
| held-out half, with widening | 153 | 143 (93%) |
| D6 today (motions_ch01, lead >= 0.015), held-out, of 203 | 68 | 58 (85%) |

  D6's number is for its act-or-none label, look-alikes not merged, so it is not the same measure. Agreement cannot reach 100%:
  on several disagreements the two recordings really show different faces (Subaru punpun / odoroku, Felt with eyes closed /
  open, Emilia smiling / calm), judged on `adj_cross*.png`. The plain cuts (0.015, -0.45) were read on both halves' tables, the
  widening's on the tuning half and the sheet below.
- Fresh chapter 3 sections (3033, 3054), judged by eye, absolute (does the render show the recording's face?): first-pass accepted 45 right,
  1 wrong (3033:77, fit -0.44), 2 unsure of 48. Widened picks at >= 0.93 with a lead >= 0.01 on the 36-tile sheet: no
  clearly wrong one seen. The rejected tiles hold most of the wrong picks.

**Fresh lines (356), where they end up:** accepted in the first pass 207 (58%), by widening 39 (11%), a good fit but a look-alike tie 20 (6%), nobody on
screen 12 (3%: 3033:10, 15, 19, 88, 184, 186, 194, 201-203, 3054:187, 193, the published card is not shown), review 78 (22%;
42 of them subaru_prison01, 12 zelga01). On the 246 accepted, the published data names the same or a look-alike state on 70,
another on 44, and no motion on 132 (part of these are a carried pose, not errors).

**What was tried and did not help:** an atlas with the mouth open (lip-sync): 160 -> 160 of 212 (in the widening alone it rescues 4 more fresh lines, 138 pairs / 122 agree, 156 / 144); free time per frame
(no trajectory): 146 against 160; dropping early frames: the act name fails (label 90 -> 30-60 of 99); other loop penalties.

**Cost:** 0.27 s a line for the first pass (0.39 with the unused mouth atlas), 0.04 s for a widened line; most of the first pass is a
shift search that the FFT could replace. A chapter of 4,600 lines: about 22 min of GPU; the full game's atlas, about 30 min once.

**Open:** faces built from an act and another act's face layer on a moving body (Subaru's stern smile, 3054:70, 3054:198:
no render fits); choice screens and item cut-ins inside the line (frames to drop); the act's name from the early frames where the
lead is small, then D6's rule. Nothing was applied.

## Third test: act + face combinations and the collar (2026-11-25)

The second test's review pile (78 of 356 fresh lines, 42 of them subaru_prison01). Two things were missing from the renders:

1. **An act's body under another face layer.** The raw server data elsewhere (chapters other than 0-3) has 145 such motions, 83 different, the
   face almost never the act's own (act == face 1%). Every act x face layer at its settled pose (21k renders for the 43 models, 2.9 min,
   `md_X`, `state_combo.py`): face at its own position, the body's act by the whole card at the line's shift. Accepted where it beats every
   single motion by > 0.015, fit > 0.93, lead > 0.01. 0.18 s a line, only needed on the lines the first two passes reject.
2. **The collar.** In 3054 the prisoners wear none (option05_off / option01_off), and the collar lies in the compared face box. Both
   states are rendered and the better one kept (`SUF=_off`, `md_O`): 3033 keeps the collar on 141 of 147 lines (5 of the other 6 show
   nobody); 3054 drops it on 49 of 50 (the other is 3054:138, which shows hetaro).

| 356 fresh lines | second test | + combinations | + collar |
| --- | --- | --- | --- |
| accepted, first pass | 207 | 207 | 213 |
| accepted, widened | 39 | 33 | 37 |
| accepted, act + face | - | 29 | 30 |
| look-alike tie, good fit | 20 | 19 | 24 |
| nobody on screen | 12 | 12 | 12 |
| review | 78 | 56 | **40 (11%)** |

(The second test's widened 39 / 20 / 78 and this one's 33 / 19 differ because a better-fitting combination takes the line over.)

**Is it selective?** Combinations beat every single motion by > 0.02 on 38 of the 87 lines a stricter cut left unresolved, on 3 of 207
accepted lines and on 0 of 99 client lines (none of which has a face layer). The two recordings: 13 of the 15 pairs it adds agree
(tuning half 134/118 -> 143/125, held-out 152/142 -> 158/148, pairs / agree). By eye, accepted combinations: 22 right, 1 wrong
(3033:227), 3 unsure of 26; accepted collar-off lines: 25 right, 1 wrong (3054:70), 1 unsure of 27.

**What the remaining 40 are:** subaru_prison01 22 (moving heads, a fit just under the cut such as 3033:111 punpun 0.93, choice screens), zelga01 6,
ricardo_prison01 4, and eight others. Not tried: combinations in motion, dropping choice and cut-in frames, the cut at 0.93.

**A published gap seen:** no line of chapter 3's data takes zelga01's collar off, and 3054 shows him without it on 25 lines
(`AC_zelga01_option01_off` exists; the collar pass covered the prison cards only).

## Production (2026-11-25): in the chapter pipeline

| Step | Script | Output |
| --- | --- | --- |
| cards and outfits | `detect_tags.py` (venv; the tagger) | `archive/detect/card_tags.json` |
| faces, motions, options | `detect_states.py` (global python, torch) | `archive/detect/states.json` |
| publishing | `matcher_rules.py`, called by `apply_detections.py` after the overrides, inserts and removals | character, motion |
| what is left | `states_report.py N` | `archive/detect/batch/chN/states_report.txt` |

**Cards.** Every model on one neutral background, the empty background's logits subtracted on both sides, gives a shortlist (the right
model in the first 5 of 303 on every test line); the first 8 and the published one are then rendered on the line's own background. Decided:
lead >= 0.10 and score >= 0.5; a tie between outfits of one family by the scene's mean (within 0.03 the published outfit stays, else the
base model); nobody on screen at score >= 0.85, lead >= 0.15. Everything else is `open` and keeps the older detectors' answer. Renders are
cached per background (`E:/Projects/rezelos/match_cache/tags`).

**States.** As tested above, with the shift by FFT. The atlas is cached per model (about 100 KB a pose, 250,000 poses if every story model is
rendered). Options are generic: every option clip that changes the picture is compared with the plain card where the two differ, and
decided along a section's lines (Viterbi); the model's whole atlas is then rendered in that state. In 3054 Zelga's collar is off on his 25
lines (evidence +0.25 to +0.87), in 3046 on none (-0.9 to -0.01, two outliers at +0.25 the run overrules). The viewer's option layer divided by a fade of 0 (NaN: on and
off looked the same in the dumps); fixed in `live2d_motion.js`.

**Publishing.** A line the matchers decided gets their card and motion; the others keep what they had. `act_x` when the act's start is seen on
the line or the state is new, `act_x_w` when only the held loop fits, `face_x` for a face layer on the idle body, `act_b,face_f` for a
combination, nothing while the picture stays the same. Options go on every line of a scene that uses them (off / on). A card is refused
where no pose of it has its face there (`empty`).

**Tests** (raw decisions, before any hand work):

| | lines | accepted | look-alike tie | empty | review |
| --- | --- | --- | --- | --- | --- |
| 3046 + 3054, states | 369 | 279 (76%) | 43 | 1 | 46 (12%) |
| 1010 + 1028 + 4011, states | 606 | 545 (90%) | 17 | 17 | 27 (4%) |
| story channel, ch. 5 (45 lines of one video, states) | 42 | 35 | 5 | 0 | 2 |

Cards against the published data: 3046 / 3054 differ on 29 decided lines, all of them the published data's error as far as looked at (20 lines of
ルダール without or with another's card). 1010, 1028 and 4011: the 27 lines of 4011's carriage driver are wilhelm01 (the published data had
roswaal_yukata01). Motions by eye, new against published where they differ: 30 of 30 the new one fits the frames better or as well
(3046 / 3054: 14, 1010 / 1028 / 4011: 16). Two applies give the same files.

**Speed.** Cards 0.6 s a line on new backgrounds (less once they are cached), states 0.35 s a line, atlas 80 poses a second.

### After the first run over chapters 0-4 (2026-11-25, second pass)

Changed cards by eye: outfits 40 / 40, emptied 40 / 40, another character 39 / 40 (a Ram / Rem as children mix-up). Changes made after it:

- **Unsure cards take the likeliest** (`best`): the speaker's own card within 0.15 of another character's, the scene's sure cards when the frames
  are poor, else the top by score. Open: 1,864 -> 250 of 25,044. Nothing reads the published card any more.
- **Unsure faces take the likeliest** (`tie`, and `review` at fit >= 0.7, or >= 0.5 with lead >= 0.03), unless the state already shown is as likely.
  Of 60 such lines by eye the old answer was rarely better. Of 24 taken after the change about 18 are right.
- **Frames no pose fits** (a reply bubble, a wipe, a flash) are left out, for cards and for faces: they caused most low fits (choice lines).
- **Option variants in the tagger**: the beaten Subaru (`face_option01_on` / `03_on`) was read as subaru_petelgeuse01, collarless
  subaru_prison01 as subaru_tshirt01. `card_tags.json` `opt` passes the bruises to detect_states.py.
- `detect_states.py --redo` (only lines not accepted), `--redo --changed` (only lines whose card or options changed: 2 minutes for chapters 0-4).
- **Overrides**: the character and motion of 954 entries went (`analysis/overrides/retired_lines.json` has them; not read by anything). Of the hand ones, two
  named cards were wrong where the matcher was right (3048:189, 3049:114). Kept: the three thugs together (1001), three empty or
  fogged lines, every other field. New entries work as before and win over the matchers.

- **Undecided cards, the scene's own (third pass)**: a choice's overlay pulls the score to about 0.3. Such a line takes the speaker's card among those
  decided in its scene (outfit ties included; within 0.12 of the top), then in its section (0.06). Before, 2025:68 kept the old emilia01.

## Proposed design (built: see above)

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
