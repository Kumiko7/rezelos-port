# Face gaps and the prison collar: investigation (2026-11-24)

Scope (after the coordinator's change): the handover's examples plus a few representative `ch3-review-approx` lines, not
all 36. Nothing published, no override and no viewer source was changed. Evidence and scratch scripts are in
`archive/review/face_gaps/`. The emulator client (BlueStacks) was **not** used: nothing here needed it badly enough to
justify the cost, but case 5 below is the one a capture would settle.

## Summary

| Class | Count (cases examined) |
| --- | --- |
| A data miss the viewer already supports | 5 groups (3041:77, 3048:178, 3021:12, 3057:41/43/46/50, 3211:42) |
| B viewer vs client gap, proven | 0 |
| C nothing reproduces it | 0 |
| D blink / timing / lip sync only | 3 groups (3041:170, prisoner02 unazuku 3057:131/159 + 3059:86, 3059:186) |

Collar: class A (the client has the switch, the viewer has the motions, the data never uses them). Details below.

## Table

Confidence is how many of the recording's frames agree with the candidate (frames were looked at across the whole
line, not only 1 s and the end). A model's reading of an image is a candidate, not evidence.

| Line | Model | What differs | Class | Evidence | Proposed fix |
| --- | --- | --- | --- | --- | --- |
| 3041:77 | subaru_prison01 | data has `kandou_kuzu` (sad, eyes shut); recording is stern, brows angled, mouth flat (opens a little later: lip sync) | A | `cmp_hips.png` row 1: act_shinken, face_shinken_w and idle all match the flat stern face in 3 of 3 frames; the three are nearly identical in the face | `AC_subaru_prison01_face_shinken_w` (or `act_shinken`; the body, hands on the hips, was not compared at body scale) |
| 3048:178 | subaru_prison01 | recording: wide eyes, raised brows, small smile; the reviewers tried shinken (stern) and nayamu (frown) | A | `cmp_178.png`: `face_oioi` has the raised brows and the smiling mouth; matches brows and eyes in 3 of 3 frames, the recording's mouth is smaller (lip sync). Moderate confidence | `AC_subaru_prison01_face_oioi`; for the recording's hands on the hips try `AC_subaru_prison01_act_shinken,AC_subaru_prison01_face_oioi` (rendered, `cmp_178.png` third pair shows the body is not visible in the crop) |
| 3041:170 | subaru_prison01 | recording stern, mouth opens (talks); viewer idle is calm | D (face); body question open | `cmp_hips.png` row 3: idle/act_shinken match the stern face, only the mouth differs | keep or use `act_shinken`; whether the act's hands-on-hips body appears in the recording is not settled (face crops only) |
| 3021:12 | prisonguard02 | eyes shut, brows lowered | A | `cmp_misc.png` row 1: recording eyes closed in frames 1 and 3, open and talking in frame 2; `act_tameiki` 1 s shows the closed squint with a flat mouth; the idle has open eyes. 2 of 3 frames, the third is lip sync/reopening | `AC_prisonguard02_act_tameiki` (the handover's guess was right) |
| 3057:41, 43, 46, 50 | prisonguard01 | data `act_unazuku`; the viewer's unazuku always shows clenched teeth, the recording shows a flat closed mouth, lips parting at the start | A (moderate, see "viewer variance") | `rec_guard41.png` (recording 92.5-95.1 s) vs `strip_guard_unazuku.png` (teeth in every phase) vs `strip_guard_ikaru.png` (parted lips, then eyes shut with head dip, then glare with a flat closed mouth held). The recording's head dips at 93.25 and 94.4 s (about 1.2 s apart): `ikaru` loops in 1.33 s, `unazuku` in 2.0 s. Matches in about 7 of 9 frames | `AC_prisonguard01_act_ikaru` on 41, 43, 46, 50 (check each line's frames; same family: any other prisonguard01 `unazuku` line) |
| 3211:42 (also 40, 55, 66 by the same note) | chin_prison01 | recording: closed mouth, sly frown; viewer idle shows the tongue | A (low-moderate) | `cmp_misc.png` row 2: `act_ikaru` held has a closed wavy mouth, half-lidded eye and slanted brows like the recording; idle, tameiki and nayamu show tongue or open mouth. Ch1's chin01 idle does show the tongue in the recording (`idle_mouth_cmp.png`), so the viewer's idle is right and these lines carry another act | `AC_chin_prison01_act_ikaru` (try on 40/42/55; 66 is `unazuku` with narrowed eyes, mouth closed: also try ikaru) |
| 3057:131, 3057:159, 3059:86 | prisoner02 | smirk in the recording, teeth in the viewer's end frame | D | `rec_p2_86.png` vs `strip_p2_unazuku.png`: the viewer's unazuku is a closed smirk for the first 1.25 s, then clenched teeth for the rest of the loop. The recording line lasts only ~1.2 s (203.3-204.5) and shows the grin then the smirk. The act is right; the viewer's "end" sample is taken later than the recording's line | keep `unazuku` |
| 3059:186 | tibby_prison01 | eyes shut in the recording, mouth open | D (low confidence) | `cmp_misc.png` row 3: the face crop cuts the head; the reviewer's note says unazuku matches the eyes and the open mouth is lip sync | keep |

### Other approx lines, by pattern (not examined one by one)

- **Closed eyes held vs a sigh act that reopens**: `tameiki`/`tameiki02` lines (3056:32, 3056:34, 3057:67, 3057:249,
  3058:79, 3059:... ) all say "act closes the eyes at 1 s, the recording keeps them closed (or the reverse)". 3021:12
  settled one of them as A (tameiki). The others likely share case 3021:12's reading (look at frames across the line
  before judging) or are D.
- **A loop act's mouth/head phase**: 3057:41-50 (done), 3211:66, 3057:131/159, 3059:86. Looping acts (Loop true: ikaru
  1.33 s, unazuku 2 s, nayamu 1.33 s) change face within the line; judge them on a strip, not on 1 s and the end.
- **Idle where the recording smirks/frowns closed-mouthed** on models whose idle mouth is open: `chin_prison01`,
  `prisonguard01` (idle `ParamMouthOpenY` 1.0; 8 models: buron01, chin01, chin_prison01, octopus01, petelgeuse01,
  prisonguard01, yubisaki_man01/02). 3211:40/42/55/63/78, 3212:18, 3059:29, 3058:37/43/84 (hetaro idle neutral vs soft
  smile, a different model) belong here or to D.
- **Smaller mouth differences while the character talks** (3042:249, 3048:124, 3046:154, 3052:177 in the handover, 3059:64,
  3057:186/215): lip sync, D, unless a strip shows the eyes/brows differ.

## Findings that matter more than the individual lines

1. **No proven B (viewer vs client) gap.** Every face examined has a candidate in the data's own motion set (A) or is
   timing (D). The handover's "acts that move the body" (3041/3048 shinken) is not shown to be a gap: the faces match
   shinken/idle; the body (hands on hips) was not compared at body scale and should be checked once before it is called
   a gap (`R shots` full sheets, not the face crops used here).
2. **Looping acts change within the line.** `Meta.Loop` is true for most acts. Frame sheets at 1 s and the end sample
   two phases of a 1.3-2 s loop. `unazuku` of prisoner02 is a closed smirk for 1.25 s and then a held teeth pose; the
   recording's short line only shows the first. Reviewers should use `R frames` strips or compare to the motion over its
   loop.
3. **The atlas "held" tile is not stable.** `AC_prisonguard01_act_ikaru` rendered three times in the same viewer gave a
   flat closed mouth with the head lowered (atlas, 2026-11-23), clenched teeth (atlas, my run 2026-11-24, as 1 s and 4 s
   shots) and the flat mouth again at 1.25-4 s when sampled every 250 ms (`strip_guard_ikaru.png`).
   `archive/review/atlas/AC_prisonguard01_act_ikaru__held.png` vs `fgc2_prisonguard01__ikaru__held.png`
   (`ikaru_held_pair.png`). I did not find the cause (a state carried between items, or timing); it affects any
   reviewer decision made from `R faces` on a looping act. This is a viewer-side question, not a client gap. A fresh
   timed render per motion (`timed.py`, `shots_timed.mjs` here) was consistent.
4. The reviewers' "face layer drops the act's arm" claim (3031:78) was already corrected; I did not re-open it.

## The collar

Conclusion (class A): the handover's premise was wrong. **Every prison model has an option layer that hides the collar**,
the viewer already carries those motions, and the scenario data never names them.

- Motion names: `AC_<model>_option01_on` / `_off` (no `_face_`) for `chin_prison01`, `hetaro_prison01`, `kan_prison01`,
  `otto_prison01`, `prisoner01`, `prisoner02`, `ricardo_prison01`, `tibby_prison01`, `ton_prison01`, `subaru_prison02`;
  Subaru has `AC_subaru_prison01_face_option01..05_on/off` (only 05 matters here). The handover and `R options` looked
  only for `_face_option`, so the others looked absent. Source: the bundle `ac_<model>_option01_off.anim` (31k-file
  listing) and `viewer/public/live2d/<model>/motions/AC_<model>_option01_*.motion3.json` (all present).
- Mechanism: each clip is a single `PartOpacity` curve (value 0 for `_off`, 1 for `_on`) on one anonymous part
  (`Part9` hetaro, `Part27` prisoner01, `Part17` prisoner02, `Part5` tibby, `Part10` ricardo/otto/subaru_prison02,
  `Part18` kan, `Part4` ton, `Part10`+`Part11` chin_prison01, `Part10` subaru_prison01 `face_option05_off`). The .moc3
  part ids are generic (`PartN`), so no name tells "collar"; a render does.
- Render proof: `archive/review/face_gaps/collar_options.png` (idle vs `option01_off` for 10 models plus Subaru's
  option05_off): the leather collar disappears on all of them and nothing else changes (chin's off also removes the
  neck tone; ton's the neck band). Confidence high.
- Client rule (read from `analysis/decomp/Stella.Live2DMotion.Motion.c`, `findings.md` "Live2D layers"): a motion name
  containing `option` goes to the `option` layer; the exact names `option01_on`/`option01_off` are triggered directly.
  `ClearLayerWeight` resets only face, cheek and add_motion, so the option layer is **not** cleared between lines; its
  weight fades over 0.25 s. So the state persists while the model object lives (argued from code, not captured).
- The scenario data names an option motion nowhere (`grep option0 archive/scenario`: none), and `findings.md` says the story
  never uses the option layers. The recordings contradict that for the collar: it comes off in the story.
- When the collar is off in the recordings (1 s frame per line; `scan_*.png`, `collar_zoom.png`):
  - **3053**: collared up to 3053:130; Zelga unlocks it at 3053:131 ("ふっ、今外してやる……そら") and Subaru says 132
    "おお、ようやく首が自由に……". Collarless from 132 on (Subaru 132/135/160/183/188/211, Ricardo 133-220, prisoner01 149/151,
    Hetaro 217).
  - **3054**: collarless throughout (Subaru 70-198, Otto 131, Ricardo 135, Hetaro 138).
  - **3057**: collared through 3057:91; Otto "今外しますから" at 3057:92, Ricardo "スッキリしたわ" at 93. Collarless from 94/99
    (Otto 99-212, prisoner02 117, prisoner01 185, Hetaro 102, Subaru 109-267). Hetaro 3057:102 is therefore collarless
    because it is after 92.
  - **3058** and **3059**: collared in every sampled line (Subaru, Hetaro, Tibby, Ricardo, Otto, prisoners). 3056 not
    checked beyond a glance.
  So "nobody wears the collar after 3053" in the handover is wrong: it is story-timed, per section, and the sections
  after it that are in other routes show it again.
- Proposed data (not applied): on each line where a prison model is drawn from the removal point on (3053:132-end,
  3054 all, 3057:94-end), append `AC_<model>_option01_off` to that model's motion slot (comma-separated per character;
  `AC_subaru_prison01_face_option05_off` for Subaru). Whether it must be repeated on every line depends on whether the
  client keeps the model object between lines (it hides unlisted characters rather than destroying them, per
  `findings.md` "Characters"; not verified), so repeating it on every line is the safe choice. The viewer's play of
  `act,option` pairs through the data path was not tested here; the renders were of the option motion alone.
  Also check `review_shots.mjs motionFor()`, which only passes `act_`/`face_` names through on a cast change.
- Cleanest follow-up: an override per model per section on the first collarless line, then a compare of 3053:132-136
  and 3057:94-103 with the viewer and, if the persistence matters, one client capture of 3057:92-96.

## Method

- Frames: normalised recordings (`archive/recordings`, panel x=552, 814x1080), cropped with ffmpeg at the line's time
  from `review_lines.rec_times` and, for loops, every 0.375 s through the line; the viewer side from my own timed
  renders (`timed.py` + `shots_timed.mjs`, a copy of `review_shots.mjs` whose atlas takes a list of times) and the
  atlas (`R faces`, `R facelayers`), all at the same 414x470 head crop.
- Collar: moc3 part ids parsed by `moc_parts.py` (anonymous), the option clips read as JSON, `collar_atlas.py` rendered
  every `option01_off` against idle, then one frame per prison-model line in 3053/3054/3057/3058/3059 (`collar_scan.py`,
  `scan2.py`).
- Not done: `R fix`/decide/export (nothing written to `archive/review/<sid>`); BlueStacks capture; the full 36.
- Side effects: scratch atlas renders `fgc_*`, `fgc2_*`, `fgi_*` in `archive/review/atlas/` (shared folder; safe to
  delete) and a rebuild of `viewer/dist-review` by the render tool.
