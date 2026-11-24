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

### 3031:78: not a gap (corrected 2026-11-24)

- Sheet: `archive/review/3031/shots/line_78_fix4.png`. I first read this as the face layer dropping the act's arm. At
  full size, `AC_rem01_act_kangaeru` alone has no raised hand at the end of the line either: kangaeru's held pose
  simply is not the recording's. The act with the hand is the data's own `nayamu`, and
  `AC_rem01_act_nayamu,AC_rem01_face_egao03_w` gives the hand and the gentle smile (rendered:
  `archive/review/atlas/t78_nayamu_egao03w__held.png`). That makes it kind 3 (a combination nobody tried), not a
  viewer gap. Judging a face from the full three-column sheet is unreliable, for the reviewer and for me: compare
  crops at full size.

### Acts that move the body when the recording's body stays still (open: gap or timing)

- 3041:77/85/170 and 3048:143/178 (subaru_prison01): `ikaru`, `syosou`, `unazuku02` and `shinken` put the hands on
  the hips or lean the body. The recording has the face of the act with the arms down.
  3041:77 and 3048:143 were matched with `AC_subaru_prison01_face_shinken_w` alone (the face layer on the idle body).
- 3048:178 is the reverse: the recording has the hands on the hips (shinken's body) with a calm smile. That may be
  shinken's body plus a smiling face layer (untried).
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

## After the escape: nobody wears the collar (added 2026-11-24)

- From 3053 on (the forest and the lake after the escape), the recording shows the prisoners in the striped clothes
  without the leather collar: Subaru (3053:211), Hetaro (3057:102, `archive/review/3057/shots/line_102_fix1_face.png`),
  and by the 3057/2 reviewer's account the others too (prisoner01/02, Tibby, Ricardo).
- Only `subaru_prison01` has option layers: `AC_subaru_prison01_face_option05_off` removes his collar (checked on
  3053:211). `prisoner01`, `prisoner02`, `tibby_prison01`, `hetaro_prison01`, `ricardo_prison01`, `otto_prison01` and
  the others have no option motions.
- Open: how the client takes the collar off those models. Look for a part or parameter in their `.moc3` (a collar part
  whose opacity a motion or an expression `.exp3` could zero), another model version in the bundles that the viewer
  extraction skipped, or a different mechanism. Until then the prison cards stay (closest), with the collar drawn.
