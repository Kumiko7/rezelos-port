# V3: motion continuity from the client's AnimatorController (2026-11-16)

V3 is checked against real-client captures, not a golden set:
- `cal_motions` (9902): every subaru01 act and 10 emilia01 acts, one per line;
- a new continuity scene, `cal_cont` (9906, `make_calibration.py cont`). It covers:
  - an act and what it leaves on later lines without a motion, with and without lip;
  - a long idle line (blinks);
  - an act without lip;
  - a short line under a long act;
  - a new act interrupting;
  - narration with the card up;
  - two cards with the lip moving between them.

## What the client does

`ac_<id>.prefab` holds the model's AnimatorController (subaru01: `AC_subaru01_ver2`). It has 10 layers:
- `motion`;
- `face` (weight 0);
- `add_motion`;
- `cheek`;
- `talk` (`face_talk_off/large/small/normal`);
- `option` 01–05.

Layer 0 plays the scenario's act motions:
- **Default state:** `act_normal_w`, the idle loop, in all 93 models. A model hidden and shown again starts over, because the Animator does not keep its state on disable.
- **Entering an act:** every act comes in from Any State on its trigger, with a fixed 0.25 s crossfade (all 93 models).
- **Leaving an act:** at exit time 0.9, with a fixed 0.1 s blend, into the state the controller names. That is usually `act_<x>_w`, but in 240 cases over the 93 models it is another state. Examples for subaru01:
  - `act_unazuku` and `act_tameiki` → `act_normal_w`;
  - `act_tameiki02` and `act_unazuku02` → `act_ikaru_w`.

Seen in the capture (`cal_cont`):
- An act's loop carries over lines without a motion: K01's egao, still open-mouthed through K03.
- The talk layer moves the mouth over it for the typing time (K02).
- After `act_unazuku` the card stands upright and still (K07). The viewer kept nodding, because it looped `act_unazuku_w`, a motion file no state uses.

## Viewer changes

- **`viewer/tools/extract_motion_graph.py <assets> viewer/public/live2d`** writes `motion_graph.json`: per model, the controller, the default state, the Any State fade and each state's exit (destination, exit time, blend). It reads the prefabs in place.
- **`live2d_motion.js`, Animator:**
  - `play()` crossfades from the current pose over 0.25 s, and both states advance during the blend.
  - The next state comes from the graph (`nextState`). A missing entry falls back to `<name>_w`.
  - It leaves at 0.9 with that state's blend.
  - `idle()` sets `act_normal_w`.
  - A sequence counter stops a late load from overwriting a newer motion.
  - `instant` keeps detection renders as they were (no blends, exit at the act's end).
- **`stage.js`:** a card that comes on starts in its idle loop; a card that stays keeps its motion.
- **`detect.js`:** renders a motion's next state from the graph. Detection was not re-run.
- **`compare.js`:** new regions `card` and `face`. The scene region is mostly background and did not move: 0.93 for every variant. `&keep=1` stores small card crops of both sides per moment.
- **`analysis/scripts/v3_moments.py <section> <tag a> <tag b> [scene|card|face]`:** two runs side by side, per moment and per line.

## Result (×1, mean card correlation, committed viewer → V3)

| Scene | Better (> 0.02) | Worse | Notes |
| --- | --- | --- | --- |
| 9902 motions | 5 | 0 | 38 lines; one act per line from a card that stays, so little to gain |
| 9906 continuity | 5 | 0 | 10 lines; details below |
| 1010:83-110 (くりあ ×1 recording) | 5 | 1 | 28 lines; details below |
| 1025:80-95 | 0 | 1 | 16 lines; the worse line drops 0.02 |

On 9906:
- K07 (narration after a nod): 0.865 → 0.917, face 0.72 → 0.81;
- K08: 0.875 → 0.917;
- the two-card lines: 0.82 → 0.90 and 0.85 → 0.93 (the entering card was unposed).

On 1010:83-110: scene 0.71 → 0.73 at 0.5 s and 0.75 → 0.81 at 2 s; fit 27/28 against 22/28. Five lines gain 0.2–0.3.

Nothing here is fitted: the values are the controller's.

## Not done

- **The face and talk layers.** The viewer applies `face_talk_normal`'s mouth over the act, as before. The talk layer's weight and blend (0.25 s Any State) were not modelled, and neither was the face layer.
- **Blinks** keep the viewer's random timer (`CubismAutoEyeBlinkInput`, mean 2.5 s). Their phase cannot match a capture.
- ~~**Card detection.**~~ Re-run with the motion graph during the D1 rebuild (2026-11-16, `docs/notes/d1-unread-lines.md`). 117 motions changed on lines whose card stayed, and 18 confident cards changed, all corrections.
