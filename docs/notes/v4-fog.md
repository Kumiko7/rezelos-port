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
- **Fog size (first fit, superseded):** `FOG_UNITS` = 6.0 for the fog only. It was fitted on the client's state-0 plateau (5.4 gave 100, 6.2 gave 86, client 90) and left state 1 at about 35 against the client's about 18. Both numbers came from a fog whose main system was never drawn (next section).

## The noise bug and the refit (2026-11-16)

- **Bug:** `bgfx.js` multiplied the noise module's `positionAmount` and `scrollSpeed` as numbers, but they are MinMaxCurve objects. Every particle position of a system with a noise module became NaN, so the fog's main system ("Particle System", a donut with noise) was never drawn. Only "around" (a donut without noise) was drawn, and every fit before this one was a fit of that half fog.
  - Fixed: both go through `minMax`, as `fx.js` already did. Only the black fog is affected: the other three prefabs with a noise module (`adv_ef_juliusspecial01`, `adv_ef_zangeki01/02`) are only played by `playfx`, through `fx.js`.
- **Probe:** section 9205 (`archive/calibration/cal_fogstate.json`) replays `probe_state2` against its client capture `cl_probe_state2`. `analysis/scripts/fog_series.py <tags> [--pool]` prints the viewer/client scene level per line and moment, and the absolute and signed mean by state.
- **The fog is random:** four runs of the same code gave state 0 at −5.4 to −16.2 levels (viewer − client). Single-run differences under about 10 levels mean nothing. `--pool` averages runs.
- **Size scan** (one run each, signed mean viewer − client):

  | world units / screen height | state 0 | state 1 |
  | --- | --- | --- |
  | 4.6 | +2.5 | +28.4 |
  | 5.0 | +1.7 | +21.4 |
  | 5.4 | −5.4 | +9.0 |
  | 7 | −23.9 | −11.0 |
  | 9 | −42.7 | −18.2 |

  A smaller fog (more units) darkens the centre: it is a black ring closing inward. No size fits both states: state 0 wants about 5.0 and state 1 about 5.4–6.
- **Chosen: 5.4, the value the other screen effects use** (one `EFFECT_UNITS` in `stage.js`; `FOG_UNITS` is gone).
  - Fitted on state 1, because 65 of the 73 published fog lines are in state 1. Four runs pooled give state 1 +0.6 on average.
  - Checked on state 0: −11.2 pooled, so the 8 state-0 lines are too dark.
- **Tried after the fix, not kept:** noise strength divided by frequency under damping (`noisedamp`), and the emission direction through the shape scale (`shapedir`). Both put state 0 at −25 to −27. They and the earlier `noisek` / `donut=radial` flags were removed from `bgfx.js`.

## Result (×1, mean |viewer − recording| scene level per line)

| Section | Fog lines, before → after | Other lines |
| --- | --- | --- |
| 1025:125-145 | 30.5 → 11.8 (9 lines) | 5.8 |
| 1028:170-190 | 20.9 → 9.8 (12 lines) | 11.9 |
| 1009:78-88 | 18.2 → 12.9 (5 lines) | 11.2 |

After the noise fix, with the くりあ tone mapped back (2026-11-16, tag `v4c`). Before = the `v4b` runs above, re-read with the tone mapping. Frames where either side shows a white flash (over 200) are left out: one moment each on 1025:133 (`flash02`) and 1009:87 (`zangeki01`) catches the viewer's flash and the recording's fog.

| Section | Fog lines, before → after | Other lines (before, tone mapped) |
| --- | --- | --- |
| 1025 | 10.0 → 7.5 (12 lines) | 3.6 |
| 1028 | 7.8 → 7.3 (13) | 2.9 |
| 1009 | 8.4 → 5.9 (7) | 4.8 |

The viewer is darker than the recordings on most fog lines (−5 to −12 levels), as on the probe's state 0. The other lines' 3–5 confirm the tone finding: unmapped they read 6–12.

## Open

- **State 1's movement** (after the noise fix, 2026-11-16). On average state 1 now matches the client. But the client closes the centre to about 7 and then partly reopens it (7 → 27 in a few seconds), while the viewer holds flat at about 30. The particle dynamics differ (noise, size over lifetime, or the state switch), not the size.
- **State 0 is about 11 levels too dark** at the chosen size (8 published lines).
- ~~Dark night backgrounds~~ (2026-11-16): the くりあ recordings' tone, not the viewer.
  - Their uploads hold full-range values under a limited-range flag, so decoded the darks come out about 15 under the texture: (x − 16) · 255/219, the same in all 8 videos.
  - straightbet and the client captures follow the texture.
  - `compare.js` and `fog_states.py` now map 0N_ levels back (`docs/findings.md`, V4).
  - The "other lines" residual of 1025 / 1028 above was measured against 08_ / 07_ unmapped.
- **The four dark first lines** (2026-11-16). These were 1009:82, 1028:176, 1025:129 and 1026:88 in the line set of the time; they are now 85, 180, 129 and 94. Each opens on black or near-black frames, and `fog_states` measured those:
  - **1028:180** is black for its first 6 s, and the scene comes up with the fog already built. A fresh trigger 0 has those 6 s to build behind the black.
  - **1009:85** opens on the near-black frames of the two lines before it. Its card comes in at +5.5 s at the base's level, so the fog there is open.
  - **1025:129** shows the sides fully black 0.2 s in, after an all-black line 128. A fresh fog needs about 4 s, so the trigger is on 128. The episode now starts there (`fog_episodes.py`), and 129 takes its measured state.
  - **1026:94** shows the same, after 11 s of black at the end of 93. 93's visible part has no fog, so the data has no line to put the trigger on. It stays at 0.
  - `fog_states.py` now measures an episode's first line at its first moments with the scene up (black frames skipped). It does not do this on later lines, where a closed fog is near black too.
