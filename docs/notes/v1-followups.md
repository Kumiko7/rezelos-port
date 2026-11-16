# V1 follow-ups: draw order, wipes, slot-2 waits, `tap`, fog (2026-11-16)

These are the items left open in `v1-effects.md`, settled against the real client: two new probes on the local stand-in server, plus the asset files.

## explosion01 draw order

- **Client** (`cl_lib_b00`, 243.27–243.60 s):
  1. a yellow wash;
  2. black smoke balls over the wash;
  3. yellow-green puffs over the smoke.
- **The asset says otherwise.** Its sorting fudges (wash −30, black smoke −10, puffs −20) give the reverse order under the rule the viewer uses ("lower is drawn on top"). That rule is right for zangeki01.
- **Override:** `analysis/overrides/fx_draw_order.json` sets the wash's fudge to 0, with its reason. `extract_bg_fx.py` applies it and keeps the asset value as `sortingFudgeAsset`.
- **Viewer after the fix:**
  - wash 0.13–0.20 s;
  - dark balls at 0.23 s;
  - puffs 0.27–0.5 s;
  - dark smoke until about 0.8 s.
- **Open:** why the engine orders the systems this way was not read.

## Wipes

Disassembly of `CommandUtil.Wipe` (0x17072a0–0x17075f8) and `WipeMediator.Play` (0x1e6c544):

- **`args[1] == wipe_adv_effect`:**
  - With an empty `args[2]`, the callback fires at once.
  - Otherwise `Resources/Prefabs/Transition/wipe_adv_effect` is instantiated under CardViewSpace.
  - Its `WipeMediator.Play(is_wipeout, args[2], cb)` loads `args[2].prefab` from the bundles and plays that prefab's `IWipeObj`.
  - `adv_ef_flower_wipe` has `WipeViaParticle` (`wipeInSec` 4, `wipeOutSec` 6).
  - `adv_ef_black_fade` has none.
- **Any other `args[1]`:** `WipeAPI.Play(args[1], <texture>.png, order, …)` builds the built-in transition `Resources/Prefabs/Transition/<args[1]>`. The order is 2001 while a Skit is playing, else −2.

**Probe `probe_wipe`** (`archive/calibration/probe/probe_wipe.json`):

| Line | Commands | Client |
| --- | --- | --- |
| W1 | `wipeout,wipe_adv_effect,adv_ef_flower_wipe` / `wipein,…` | Pink petal wipe: petals 1.5 s, pink fill about 1.5 s, cleared in about 1 s |
| W3 | `wipe_adv_effect,adv_ef_black_fade` | Nothing |
| W5 / W6 | Flower `wipeout` alone, then `wipein` alone on the next line | Pink stays across the line change; the next line's `wipein` clears it |
| W7 | `wipeout,wipe_side_l,fade_color_black` / `wipein,…` | Black sweep in from the right (0.65 s), 0.3 s black, then out to the right (0.65 s) |
| W8 | `wipe_adv_effect,adv_ef_black_wipe` (a texture, not a prefab) | Nothing |

The 2026-11-15 library tests drew nothing because none of them named a prefab that loads. Tutorial mode was not the cause.

**`wipe_side_l` from the APK.** It is in `Resources` (globalgamemanagers ResourceManager → `b71f9fd1…`):
- a full-screen RawImage;
- a Canvas with sort order 5000;
- a CanvasScaler with reference size 640×1136;
- material `UI-Fade-Texture`, with `_Scale` 5 and `_Range` 1;
- rule texture `wipe_side_L`, 450×600, with the gradient in its alpha.

The formula `cover(x) = clamp((rule(x) − 1 + 1.2·p) × 5, 0, 1)` fits every frame of W7 within a mean error of 0.08. Here `p` is the per-frame fit: it eases 0 → 1 over 0.65 s, and the wipe-in runs it backwards. The asset gives the rule and the softness; the clock comes from the capture.

**Changes:**
- `viewer/tools/extract_wipes.py` writes `viewer/public/ui/wipes.json`: both rules, plus the `p` curve.
- `commands.js`:
  - draws side wipes from that file;
  - draws nothing for empty or unknown names, as the client does;
  - does not draw `wipe_adv_effect` (no line uses it).
- **Data:** the recordings' sweep is `wipe_side_l`. `detect_commands.py` now writes `wipeout,wipe_side_l` / `wipein,wipe_side_l` for the "sweep" wipes: 7 of the 8 lines. The 8th (1001/81, look "other") stays bare.

## Slot-2 effects: `wait`, not `tap`

At ×1, slot-2 effects come 1–3 s after the typing with the bubble still up. Their lines run typing + 4.13 s (median, 59 sightings), against typing + 2.22 s for plain lines (1,460).

At ×5 the delays are just as long in real seconds. That first suggested `tap`, which waits for a real tap.

**Probe `probe_tap`** rules `tap` out:
- In auto mode the client hid the bubble after typing T1 (`tap<br>playfx,adv_ef_flash02`).
- It then waited for minutes: auto mode never releases a `tap`.
- A ×1 slot-2 cut-in (07_ 1560.5 s) keeps its bubble through the effect.

So the client needs `wait,<before><br><effects><br>wait,<after>`. The ×5 delays are the player's tapping.

**`analysis/scripts/slot2_waits.py` → `archive/detect/slot2_waits.json`** works from ×1 sightings only.

The bubble test: a sighting counts only if the body area is at least 150 grey just before the onset.

| Value | Rule |
| --- | --- |
| before | median(onset − 0.1 × chars) |
| after | median(T − typing) − before − 0.05 − 0.72 (0.72 s = what plain ×1 lines show beyond the client's 1.5 s auto wait) |

Values are rounded to 100 ms. An `after` over 4 s is not written.

**Result:**
- Waits on 18 lines. Before: 0.3–4.1 s, mostly 1.4–1.9 s. After: 0–3.1 s.
- 157 slot-2 effect lines were seen only at ×5: no waits written.
- 15 lines show the effect only after the bubble has gone (grey 15–42), e.g. the zangeki01 at 07_ 1565.1 s. Those effects belong to the next line's start (slot 0/1, before its text). They are listed under `not_on_this_line` and not moved.

**Applied:** `apply_detections.py` wraps command[2] on those 18 lines. It records the waits in `_src.commands` (class `wait_slot2`), so a second run is a fixpoint.

**Checks:**
- `diff_fields`: `command` moved on 25 lines (18 waits, 7 wipes), nothing else.
- `check_structure`: hard errors unchanged at 2.
- A second `apply_detections.py` run changes nothing.

**Viewer check, s1025:87:**
- The flash fires 1.3 s after typing, and the line advances 0.7 s later.
- In the ×1 recording, the flash comes 2.9 s after the text and the next line at 4.33 s.

## Fog (V4)

- **Controller.** The Any State transitions confirm the viewer's mapping:
  - "0" → `ADV_ef_black_fog_a` (0.25 s blend);
  - "1" → `_b`;
  - "2" → `_c`.
- **Client** (`cl_probe_fog`, line 2, `playfx,adv_ef_black_fog`):
  - a vignette that builds over about 4 s;
  - the top and right side go black, the centre stays clear;
  - the bubble and buttons stay over the fog;
  - it clears at once on the next line.
- **Viewer** (`setEffect('adv_ef_black_fog:a')`):
  - Same shape: an 8×6 grid of brightness ratios, with the right side darker in both.
  - It builds a little slower: about 0.2 lighter at the top after 2 s, about 0.1 after 4 s.
  - It clears at the line change, as the client does.
- **Recordings.** Their darker sides (0.12) come from fog that keeps building over several lines repeating `playfxstate`.

## Not done

- **Moving the 15 (×1) misattributed effects** to the next line's slot 1. The ×5-only lines need the same bubble test before anything moves.
- **Drawing `wipe_adv_effect` + `adv_ef_flower_wipe`** in the viewer. No line uses it.
- **The fog's build speed** in the viewer (about 0.1–0.2 lighter for the first seconds).
