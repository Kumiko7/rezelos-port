# straightbet played at x1, not in the speed mode (2026-11-20)

## The finding

straightbet's recordings (`sb_*`) were taken to be in the speed mode (x5: `Time.timeScale` 5, so every animation runs
five times faster). They are not.

- **The SPEED button.** In the client it is pink while on and white while off (`cl_mlong_x5` pink, `cl_mlong_x1` white;
  d6-motions.md). Over the keyframes of all 243 `sb_*` videos, the button is white in 17,458 and pink in 19. Those 19
  are spread over 5 videos, 1-9 frames each, among dozens of white ones: misreads where scenery behind the button is pink,
  not the mode switching on. AUTO is never on either: straightbet taps through. (Survey: a 30×24 patch inside each button
  ring, pink = R > 190, G < 140, B > 110; checked on both captures first: x5 5 pink / 2 white, x1 0 / 41.)
- **The bubble's fade-in** (`adv_tell_chara_entry`, 0.167 s of game time). Brightness of an empty patch of the bubble
  per frame at line start: on the x5 capture it jumps from 130 to 220 in one frame; on the x1 capture it takes 2-3
  intermediate frames; on straightbet 1005:4, 28 → 47 → 92 → 147 → 191 → 209. Over 119 straightbet lines the rise (last
  frame under 10 % to first over 90 %) is 3-4 frames on 98, the x1 shape (x1 capture: 3 on 34 of 45); a x5 rise (1 frame)
  appears once.
- **The card's fade-in** on 1005:4 takes 11.03-11.17 s, the 133 ms the client takes at x1.
- **The animations.** On 1005:4, act/face timings read at real speed fit the clips (below); at x5 they fit nothing.

The text appears whole (the instant text option) and lines are short because straightbet taps through, which read as a
speed mode.

## The wink, explained

1005:4, 1005:99 and 1012:114 show the same thing at real speed, timed from the card's appearance:
- the card fades in; both eyes close about 0.2-0.4 s later and open again;
- about 1.1 s after the card, one eye closes in one frame and stays closed to the line's end.

That is `AC_subaru01_face_doya` from its start: both eyes closed at 0.33 s of the clip and open by 0.87 s, the wink
closing at 1.1-1.23 s, then `face_doya_w` holding it. On 1005:4: card 11.03-11.17, eyes closed 11.23-11.43, wink 12.1,
so the clip started at about 10.97, as the card was set (the client passes the motion with the card; motion-start.md).
The three lines carry three different acts (zuboshi, shinken, kessin).

In the viewer at x1 (`review_shots.mjs` job `query: play=1&mscale=1`), 1005:4 with `act_zuboshi,face_doya` winks at
1.0, 1.5 and 2.5 s of the line as the recording does; with `act_zuboshi` alone it never does
(`archive/review/faceat/x1_doya.png`).

## Where face motions come from

Read from the client (Motion.c, decompiled):
- `Motion.PlayMotion` first sets the face, cheek and add_motion layers to weight 0 (`ClearLayerWeight`).
- For each name of the line's motion entry (comma-separated), `PlayAnim` sets its trigger. While the face layer's weight
  is 0, an `act_<x>` name also triggers `face_<x>` on the face layer (or one of two fallback triggers), but leaves the
  weight at 0: invisible.
- The face layer gets weight 1 only for a name that is itself a `face_` motion (`SetLayerWeight(1.0)` in the trigger path).
- No other ADV code raises it: ADV2.View fades only `add_motion` (the choice screen, 0.2 s), LipMotion the talk layer,
  `SetAnimParameters` calls set `CharaN` flags on `UI_CharaPosition`.

So a visible face motion means the line's motion entry named it: the original chapter-1 data named `face_doya` on these
lines. Our chapter 0-1 data is rebuilt from the recordings and names only acts. No published scenario file and no cached
server response names a `face_` motion (chapters 2+ are raw server data), so how often the original story used them is
not known.

## What this changes (not done here)

Everything that took straightbet as x5:
- **D6 motions** (`motion_traj.js` / `motion_traj.py` `speedOf`: `sb_*` → 5). Recording moments were read at game time
  / 5, i.e. 0.06-0.6 s of real time for moments meant to span 0.3-3.0 s; the act choices on straightbet sightings
  (most of chapter 1) were made on a compressed timeline. Chapters 0-1 are locked: a re-run needs a decision.
- **compare** (`SPEEDUP sb_: 5`, x5 playback): straightbet lines should be compared with `play=1&mscale=1`.
- **review_lines.py** `rec_times` (`SPEED`): the "1 s into the line" recording frame is taken at 0.2 s. The review's
  "faces that match no act" may partly be this.
- **The unmatched faces** (1005:4, 1005:99, 1012:114: face_doya; 1012:179 and 1019:154 not looked at yet) can be
  corrected with overrides naming the face (`motion: AC_subaru01_act_<x>,AC_subaru01_face_doya`), which the viewer's
  face layer plays.
