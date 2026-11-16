# V2: line timing calibrated against the real client (2026-11-16)

The reference is not a hand-made golden set. It is the real client playing calibration scenes on the stand-in server, captured and compared line by line with the viewer:
- `cal_cards` (9901);
- `cal_text` (9903);
- `cal_flow` (9904).

The quantity compared is the **start-to-start interval**: one line's first ink to the next line's first ink.

## Tools

- **`client_lines.py`** now finds each line's first ink.
  - The old "start" was the end of the boundary cluster. On a card or background change that comes well before the new box, because blur and dimming read as ink removed and added (up to 0.9 s early).
  - First ink is the first frame after the previous line's end where ink matching the line's settled text appears, with little ink anywhere else.
  - It also handles a capture that starts inside a line. That piece is marked `partial`, and the path is aligned by duration: `cal_text` missed T04n during boot, and every line had been paired with the line before it. That misalignment is what made speech lines look 0.8–1.4 s long in the earlier analysis.
  - It also handles a stall. In `cal_flow` the movie line F17 never loads (black screen with SKIP), so F18–F20 are not captured.
- **`client_reference.py`** dates reference lines by first ink. It leaves out the partial line and accepts a stalled capture.
- **`compare.js`:**
  - `&play=1` plays at ×1. At ×5 every frame the player waits on costs 5 frames of game time, which put about 0.2 s on each line.
  - Each row gets `start` (the viewer's text start in game seconds, less the time the player waited on the checks) and `refStart`.
- **`analysis/scripts/v2_intervals.py <section>…`** prints the intervals per line with what the next line changes, plus the median and spread of the differences.

## What the client does between lines

Times run from a line's last settled frame to the next line's first ink, frame by frame (`cal_cards`, `cal_text`, `cal_flow`):

| Next line | Client | Phases |
| --- | --- | --- |
| no cards on either line | 0.37 s | box out, then about 0.2 s |
| same cast | 0.50 s | bubble out about 0.1 s, nothing for 0.24 s, bubble entry, ink |
| card change: in, out or another cast | 0.95–1.0 s | blur in 0.1 s (card gone), hold 0.35 s, the new card in as the blur clears (0.17 s), about 0.3 s, then the box entry |
| background change (cast same or none) | 0.93–1.07 s | the same dissolve: dim and blur, hold, the new background comes back with the cards |

The text runs typing (0.1 s per character) + 1.5 s − 0.05 s on plain lines.

**Slot 2:**

| `command[2]` | In-line time | Source |
| --- | --- | --- |
| `wait,N` | typing + N + 0.17 (N = 1500–5000, 361 library lines) | library |
| lone `cardout` | typing + 0.3 (next line 0.53 s after typing; 88 lines) | library |
| item cut-in (`playfx,adv_cutin_item…`) | about typing + 4.3 | `cal_flow` F14/F15 |
| `setjunction` | typing + 1.72 = plain + 0.27 | `cal_flow` F12 |

- **Cut-in:** it slides in 0.43 s after the typing (emulator load), stays its in clip (0.833 s) plus `CutinManager.AUTO_OUT_TIME` = 3 s (dump.cs), and goes with the line. There is no out clip. Library batch 07 (cut-in + `wait,3000`) runs typing + 7.1 s: the wait comes after the cut-in.
- **`setjunction`:** the 0.27 s matches the telop's entry clip (`adv_appearance_branch_entry`, 0.267 s), with the auto margin after it.

So `wait`, `cardout` and an item cut-in advance the line themselves, 0.05 s after the slot ends. Any other slot-2 command only delays the auto wait: at least the 1.5 s margin follows the end of slot 2.

## Viewer changes

- **`player.js`:**
  - The card step (`CARD_IN` = 0.2 s, before `command[1]`) now runs on every line. Fitted on 9901.
  - The first character shows with the bubble's entry.
  - New auto-wait rule: `wait` / `cardout` / item cut-in in slot 2 advance 0.05 s after the slot ends. Otherwise the wait is max(base + margin − elapsed, margin).
  - A background change after the first is deferred into the card dissolve.
- **`stage.js`:**
  - `deferBackground()`: `swapCharacter` sets the new background during its hold, and dissolves even when the cast stays.
  - The background-change path preloaded a multi-card cast as one joined model name (404). It now loads each card.
- **`commands.js`:**
  - An item cut-in blocks for its in clip + 3 s, and its slide follows the time scale.
  - `setjunction` holds its 0.267 s entry clip.

## Result (×1, viewer minus client, start to start)

| Scene | Intervals | Median | Range | Within 0.1 s |
| --- | --- | --- | --- | --- |
| 9901 cards (fitted) | 18 | −0.02 s | −0.14..+0.03 | 17 |
| 9903 text (check) | 15 | −0.07 s | −0.33..+0.03 | 10 |
| 9904 flow (check) | 14 | −0.03 s | −0.44..+0.16 | 9 |

Before this work, at ×1 with the old `CARD_IN` 0.35 s on card lines only:
- 9901: +0.13 s median, with background lines out by up to −1.0 s;
- 9904: F12 was −1.56 s.

**Left as they are:**
- **The cut-in lines (−0.43, −0.30).** The emulator loads the cut-in for 0.43 s before it slides in. The viewer has no load time, and that latency belongs to the device.
- **F10 → F11 (−0.44).** A bare `wipeout` / `wipein` with a background change and a cast change. A bare wipe draws nothing. Whatever time it takes in WipeAPI was not read, and the data has one such line.
- **9903's longest lines (47 characters: −0.31 and −0.03).** These are noise.

**Recorded sections at ×1** (`compare 1010:83-110,1025:80-95 --query play=1`):
- Against the ×5 run of the committed viewer:
  - 1010: scene 0.74 vs 0.69, fit 22/28 vs 14/28;
  - 1025: bubble_full 16/16 vs 13/16.
  - The committed `compare.js` has no ×1 option, so the baseline ran at ×5. It is not a like-for-like baseline.
- Against the 2019 recordings, the viewer's intervals run 0.22 s (1010) and 0.44 s (1025) shorter per line (median). Plain recorded lines already show 0.72 s beyond the client's auto wait (`slot2_waits.py`). That is the recordings' device and the OCR's 1/6 s line dating, and it is not fitted.

## Data change: cut-in lines

`slot2_waits.py` now subtracts what a held effect holds by itself (`HOLD`: item cut-in 3.83 s) from the `after` wait.
- When the bubble is already down as the hold ends, the line ended with the hold. Example: 07_ 1558.5, cut-in up 2.0–5.1 s, bubble gone at 5.2 s, next line at 9.5 s.
- **Result:** `after` drops to 0 on the three cut-in lines. 06_ 120.8 and 08_ 713.5 had 2.8 s and 3.1 s.
- **Applied:**
  - backup `archive/backup/annotated_before_cutin_hold_20261116`;
  - `diff_fields`: `command` moved on 2 lines, `_src.commands` on 3;
  - `check_structure`: hard errors unchanged at 2;
  - a second `apply_detections.py` run changes nothing.

In the recordings a cut-in stays up 3.0–3.2 s from when it appears. In the emulator it stays 3.85 s. The viewer follows the client.

## Open

- The 157 slot-2 effect lines seen only at ×5 have no measured waits. The viewer gives them the auto wait, which is what the client does for a non-advancing slot-2 command.
- Why `cardout` advances the line (the callback chain) was not read. The behaviour is from the library captures.
