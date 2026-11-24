# Handover: faces the review could not match (viewer gaps, blinks) and the prison options

From the chapter 3 Haiku review (2026-11-23/24, `docs/notes/override-review.md`). 44 face escalations are left
across 3011-3054 (`archive/review/<sec>/state.json`, decision `escalate`; `review_lines.py status <sec>` prints each
note). They are not all the same problem. Sort them before fixing anything.

## The three kinds

1. **A blink or a moment, not a face.** The sheet samples 1 s into the line and the end of the line. A frame
   that catches a blink, or an act half-way, reads as "eyes closed" or "eyes half-lidded", and nothing matches it.
   Candidates (eyes closed in one frame only): 3033:152 (calm with closed eyes at 1 s, stern at the end), 3041:46
   ("eyes closing to closed by the end"), 3051:155 (the end frame was a blink: accepted after the reviewer noticed),
   3051:59 (the face changes inside the line: stern at 1 s, wide-eyed at the end).
   Check: `review_lines.py frames <video> <t0> <t1> 12` over the whole line. A face that holds across most frames is
   the expression; one or two closed-eye frames are a blink.
2. **A real viewer gap.** The recording shows a pose the client makes and the viewer does not.
3. **The reviewer was too strict.** A face it rejected is in fact right (half the "nothing matches" notes describe
   small differences in the mouth).

## Detailed examples

### 3031:78: act plus face layer drops the act's arm (viewer gap, the clearest one)

- Sheet: `archive/review/3031/shots/line_78_fix4.png` (`sb_` recording on the left).
- Recording: Rem, a gentle closed-mouth smile, eyes open, right hand raised to her chest, at 1 s and at the end.
- `AC_rem01_act_kangaeru` alone gives the hand (fix 2). `AC_rem01_act_kangaeru,AC_rem01_face_egao03_w` (fix 4)
  gives the smile, but the hand drops to the idle arm. The current data
  (`AC_rem01_act_nayamu,AC_rem01_face_ikaru03`) keeps a hand at the chin in the viewer, so the result depends on
  which layer motion it is.
- Hypothesis: the viewer plays the face motion over the act on the same parameters (the face clip's curves include
  arm or body parameters, or the viewer resets what the face clip does not animate). In the client, the face layer
  is its own AnimatorController layer (`face_*` states; `viewer/tools/extract_motion_graph.py`,
  docs/notes/v3-motion-continuity.md). Its weight and blending mode decide what survives, and maybe only face
  parameters are animated there.
- To check: the face clips' curve ids (`viewer/public/live2d/rem01/motions/AC_rem01_face_egao03_w.motion3.json`)
  against the act's. The controller's layer settings (weight, blending, avatar mask) in `ac_rem01.prefab`. How
  `viewer/src` applies a second motion.

### Acts that move the body when the recording's body stays still (likely the same family)

- 3041:77/85/170 and 3048:143/178 (subaru_prison01): `ikaru`, `syosou`, `unazuku02` and `shinken` put the hands on
  the hips or lean the body. The recording has the face of the act with the arms down.
  3041:77 and 3048:143 were matched with `AC_subaru_prison01_face_shinken_w` alone (the face layer on the idle body).
- 3048:178 is the reverse: the recording has the hands on the hips (shinken's body) with a calm smile. That is
  shinken's body plus a smiling face layer, which the viewer cannot show if the layer drops the arms (as on 3031:78).
- Sheets: `archive/review/3041/shots/line_170_fix*.png`, `archive/review/3048/shots/line_178_fix*.png`.
- Question for the client: does the data hold act plus face for these (the server's own lines would show it; chapter
  1's rebuilt data has 367 motions with a face layer), or does the client blend the act's body out? A real-client
  capture of one act plus face pair (`archive/client_caps`, the S4/S5 setup) would settle it.

### 3021:12: closed eyes held, the reviewer too strict

- Sheet: `archive/review/3021/shots/line_12.png`. The thin guard (prisonguard02) has his eyes shut and a flat mouth at
  1 s and at the end, so this is the expression, not a blink. Tried: `act_tameiki`, rejected as "eyes shut but mouth
  flat". The recording's mouth is flat too. Look at fix 2's sheet (`line_12_fix2.png`): tameiki is probably right.
- Same family: 3049:53 and 3051:53 (Subaru, eyes closed, brows lowered).

### Smaller mouth or eye differences (decide per line, likely kind 3)

3042:249 / 3048:124 (half-lidded, `punpun` close but the mouth opens at the end), 3046:154 (`face_odoroku_w`: eyes and
brows right, mouth too open), 3052:177 (`face_talk_large` close). Here the picture is the held pose while the
recording catches speech. A mouth that is open in the recording while the character talks is lip sync, not the face.

## The prison options: Subaru without the collar

- 3053:160/200/211 (the forest after the escape): the recording has Subaru in the striped shirt **without** the collar.
  `subaru_prison01` has the collar; `subaru_prison02` is shirtless with the collar; no other model has the stripes.
  Sheet: `archive/review/3053/shots/line_211_fix1.png`. The review accepted `subaru_prison01` (closer than the
  `subaru_nude01` the data had).
- `subaru_prison01` has `AC_subaru_prison01_face_option01..05_on/off`. On rem01 an option layer is the horn
  (`face_option01_on`), so one of these may be the collar. Render each on the idle body (`review_lines.render_atlas`;
  `R facelayers` leaves `option*` out on purpose) and compare.
- If one hides the collar, the motion is `AC_subaru_prison01_act_<x>,AC_subaru_prison01_face_option0N_off` (or
  `_on`, depending on the default). Check how the data elsewhere uses option layers (grep `_option0` in
  `archive/scenario`) and whether an option state persists across lines in the client (a toggle) or must be repeated
  on every line. The persistence decides whether the override goes on one line or on all of 3053's forest lines.
- Other prison models with options are worth the same look (`tibby_prison01` showed a choker the recording lacks:
  3054:137).

## Deliverables

- For each kind 2 gap: the client rule (from the controller/prefab or a capture), the viewer fix, and a re-render of
  the example sheets showing it.
- For kind 1 and 3: a short list of lines whose current face should stay as it is, and the ones a re-review with
  frames would fix.
- The collar: which option, its persistence, and the override for 3053.
