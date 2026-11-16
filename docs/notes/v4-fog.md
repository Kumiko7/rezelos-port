# V4: the black fog's states, from the real client (2026-11-16)

Done-when: fog lines' residual in line with other lines. They were far off: on 1028:176–188 the recording reaches levels 0–8 against the viewer's 14–50. The scene correlation was no help on such frames, because on a near-black frame it is compression noise (exact 0 when the variance vanishes). So `compare.js` now also records each moment's scene brightness on both sides (`f.level`).

## What the client does

There were two new probes, `make_fx_probe.py state` / `state2` (`archive/calibration/probe/`, captured as `probe_state` and `probe_state2`). Scene-region level on the street background with subaru01; base 125.

The fog's controller has three triggers, each into a state that sets constant particle parameters:
- `_a` (trigger 0);
- `_b` (trigger 1): larger, longer-lived particles moving inward, with a wider ring;
- `_c` (trigger 2): emission 0.

| Sequence | Client |
| --- | --- |
| trigger 0, fresh | builds over about 4 s to about 90 (0.72); the centre (card) stays bright (160–163 against 163) |
| 0 then 1 | closes over the centre within the line: 85 → 37, then 22 / 23 / 11 / 6 on the next 1-line, card included |
| 1 again | stays closed (14–26) |
| 1 then 0 | reopens slowly (16 → 38 over a line) |
| fresh 1 (no fog yet) | builds like state 0; repeating 1 changes nothing |
| 0 then 2 | the fog lifts (92 → 122 over a line) |
| fresh 2 | nothing visible |

The data had trigger 0 on all 69 fog lines (`review_commands.py`, state "not established"). State 0 never darkens the centre. The recordings' fog lines mostly show the centre at 0.0–0.4 of the line before the episode, which only state 1 does.

## Changes

- **`analysis/scripts/fog_states.py` → `archive/detect/fog_states.json`.** Per fog line, it compares the centre's grey (median at +0.3, 1, 2 s) against the last line before the episode with the same card, from the same video.
  - **Rule:**
    - an episode's first line keeps 0 (a fresh 1 does not close);
    - otherwise ratio < 0.6 → 1;
    - after a closed line, it counts as open only at ≥ 0.8;
    - without a base, the previous state carries over.
  - **The thresholds come from the client probes,** not from the recordings: state 0 leaves the centre at 0.94–1.0, state 1 takes it under 0.3.
  - **Result:** state 1 on 59 lines, 0 on 3, 6 first lines at 0, 1 carried over. Four first lines are already dark in the recordings, which the client cannot do from a fresh fog. That is not reproduced; it may be a client version difference.
- **`review_commands.py`** writes `playfxstate,adv_ef_black_fog,<n>` from it.
- **Applied:**
  - backup `archive/backup/annotated_before_fog_states_20261116`;
  - `diff_fields`: `command` moved on 60 lines, `_src.commands` on the 69 fog lines (state evidence);
  - `check_structure`: hard errors unchanged at 2;
  - a second apply changes nothing.
- **Viewer, `stage.setEffect` / `BackgroundFx.setState`:**
  - A fog created by `playfxstate` starts in the default state.
  - A different trigger on a later line switches the running effect: new particles take the state's values and existing ones keep theirs. It no longer rebuilds the effect.
  - The same trigger again does nothing.
- **Fog size:** `FOG_UNITS` = 6.0 for the fog only; other screen effects keep 5.4.
  - Fitted on the client's state-0 plateau: 5.4 gave 100, 6.2 gave 86, client 90.
  - Checked on state 1: 6.0 gives about 35 against the client's about 18. The client's state 1 closes harder than the size explains, and that gap is open.

## Result (×1, mean |viewer − recording| scene level per line)

| Section | Fog lines, before → after | Other lines |
| --- | --- | --- |
| 1025:125-145 | 30.5 → 11.8 (9 lines) | 5.8 |
| 1028:170-190 | 20.9 → 9.8 (12 lines) | 11.9 |
| 1009:78-88 | 18.2 → 12.9 (5 lines) | 11.2 |

## Open

- **State 1 in the viewer** stays lighter than the client (about 35 against about 18 on the probe).
- **Dark night backgrounds** (stealshop c, ruins) render about 15 levels brighter in the viewer than in the recordings, without any fog (viewer 36–44 against 20–30). Bright scenes match (125 / 123). That is the "other lines" residual above, and it is a background lighting question, not the fog.
- **The four dark first lines** (1009:82, 1028:176, 1025:129, 1026:88).
