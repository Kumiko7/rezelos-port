# When a line's motion starts, and the speed mode's clock for new models (2026-11-20)

Two viewer timing changes, each tested against real-client captures and recordings before being made the default.

## What the client does

- `ADVPlayer.InitScenario` → `UIController.SetLive2DChara` → `ADVUtil.SetLive2D(character, motion, cb)`: the motion is
  passed together with the character, at line setup, before `Card_Init` brings the card in (client-spec, line setup and
  `character`). So the motion starts with the card, not after its dissolve.
- `ADVPlayer.UpdateTimeScale` writes the speed mode's scale (5) to `Time.timeScale`: every Animator runs five times
  faster, whichever model it belongs to.

## What the viewer did

- `player.show` awaited `stage.swapCharacter` (fade out 67 ms, hold 300 ms, set the cast, fade in 133 ms) and only then
  played the line's motion.
- `stage.setTimeScale` set `animator.timeScale` on the models loaded so far; a model loaded afterwards (`stage.model`)
  kept 1. In the speed mode most cards are loaded after the scale is set, so their acts ran at x1 while everything else ran
  at x5. Found with a probe on 1005:4: the face layer's fade advanced by real time under x5.

## Test

`run.mjs compare` with frames 0.3, 0.6, 1, 1.5, 2, 3 s, variants behind temporary URL switches, mean correlation per line
of the card and face regions (`v3_moments.py`-style). Run-to-run noise (two identical x1 runs): under 0.012 per line,
no line moved more than 0.02.

| Set | after (old) | + time scale | motion at card set | + both | motion advanced from line setup |
| --- | --- | --- | --- | --- | --- |
| 9901 cal_cards, client x1 (10 cards coming on with an act), card | 0.868 | 0.868 | 0.879 (+4/-0) | = | 0.887 (+5/-0) |
| 9901 face | 0.890 | 0.890 | 0.902 (+3/-0) | = | 0.912 (+4/-0) |
| 9906 cal_cont, client x1, face | 0.936 | 0.934 | 0.935 (0/0) | = | 0.930 (0/-2) |
| 1010:83-110 くりあ x1, card | 0.741 | 0.741 | 0.741 | = | 0.741 |
| 9908 mlong_x5, client x5, card | 0.703 | 0.810 (+31/-6) | 0.702 | 0.810 (+29/-6) | 0.820 (+31/-6) |
| 9908 face | 0.644 | 0.765 (+28/-7) | 0.644 | 0.765 (+29/-7) | 0.777 (+30/-5) |
| 1005:1-12 straightbet x5, card | 0.579 | 0.597 (+2/-0) | 0.587 | 0.598 (+2/-0) | 0.598 (+2/-0) |

(+n/-m: lines better / worse by more than 0.02 against the old viewer.)

- **Time scale:** large and one-sided on the x5 client capture, and on straightbet. Applied.
- **Motion at card set:** better on every card-change line of the x1 capture, nothing worse anywhere. Applied.
- **Advanced from line setup** (the motion counted as running since setup: first by wall time, which included asset
  loading, then by the dissolve before the card, 0.367 s): a little more on 9901 and 9908, but it costs 2-4 face lines
  of 9906 (lines without a motion that carry line 1's act on), and how long the client's motion runs before its card
  appears is not read from the code. Not applied.

## Code

- `stage.model`: a new model's animator takes `stage.timeScale`.
- `stage.swapCharacter(id, onSet)`: `onSet` is called once the new cast is set, before the fade-in; it returns whether it
  was called (an unchanged cast returns at once, and the player then starts the motions itself).
- `player.show`: each branch's motions go through `withMotions(swap, start)`.
- `compare.js`: `cl_mlong_x5` is compared at x5 moments, as straightbet is (it was compared at x1 moments before).

## Also settled: the wink on 1005:4

The earlier reading (findings, 7a765e2) took the recording's both-eyes close and later wink as face_doya at real speed.
With the client's x5 Animator that timing does not hold (face_doya's blink-to-wink is 0.16 s of recording at x5; the
recording shows 0.77 s). The wink's source on the four unmatched lines stays open.

## Final code, one confirmation run

9901 card 0.867 -> 0.878, face 0.890 -> 0.902 (4 better, none worse); 9908 card 0.703 -> 0.817, face 0.644 -> 0.775
(30 / 29 better, 5 worse); 1005:1-12 card 0.579 -> 0.597, face 0.518 -> 0.543 (none worse). 9906 face 0.937 -> 0.932:
two lines lower by about 0.02 at one moment each, lines whose motion did not change; another run of the same viewer put
the dip on a different line (#5 instead of #3 and #8), so it reads as the random blink timer, not the change.
Reports: `archive/detect/compare_<item>_ms_<variant>.json` (after, afterts, card, cardts, setup, setupts, setup2ts, final).

Note (same day): straightbet played at x1 (`docs/notes/straightbet-speed.md`), so the 1005:1-12 rows above were played and
compared at x5 against x1 footage; the client-capture rows (9901, 9906, 9908) are unaffected.
