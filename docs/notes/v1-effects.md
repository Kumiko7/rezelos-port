# V1: the commands in the data, played by the viewer (2026-11-16)

Every command the published chapters 0-1 now carry is played:
- `quake,cardquake` (272 entries);
- `playfx` with the nine effect prefabs (flash02 51, zangeki01 31, protect01 13, zangeki02 8, iceshield01 6, smoke01 2,
  juliusspecial01, shion_magic and explosion01 1 each) and the 56 cut-ins;
- `playfxstate,adv_ef_black_fog,0` (69 lines);
- `wait` (library and calibration sections only).

Wipes, `setjunction`, `stopbgm` and `stopse` were already played.

The same session also answered why some library commands drew nothing in the client.

## What changed

| File | Change |
| --- | --- |
| `viewer/tools/extract_bg_fx.py` | Effect prefabs resolve materials and textures through their dependency bundles (`fx_inventory.Bundles`). Per system it writes `group` (nearest SortingGroup order), and on the renderer `alignment`, `pivot` and the particle `mesh`. Meshes go to `bgfx/mesh/<name>.json`. Infinite curve slopes (Unity's stepped keys) are written as `null`; before, they made `adv_ef_shion_magic.json` invalid JSON. |
| `viewer/tools/extract_ui_anims.py` | Also samples `QuakeParam` / `QuakeParamSub` (the `CardQuake_*` clips, `viewer/public/ui/anims/`). |
| `viewer/src/fx.js` (new) | The one-shot effect simulator (below). |
| `viewer/src/bgfx.js` | Exports its curve helpers. `evalCurve` treats a null slope as a step. |
| `viewer/src/stage.js` | Adds `playFx`, `clearFx`, `quake` / `updateQuake` / `stopQuake`. playfx effects and quakes run on real time. |
| `viewer/src/commands.js` | Adds handlers `quake`, `playfxstate`, `wait`. `playfx` plays any extracted prefab, starts the fog for `adv_ef_black_fog`, and draws cut-ins when the command runs. |
| `viewer/src/player.js` | Slot 2 runs when typing ends. A slot-2 `wait` replaces the auto margin. The fog is cleared on a line without `playfxstate`; it no longer comes from `_src.effect`. |

Regenerate the effect data with:

```
extract_bg_fx.py archive/files/AssetBundle/assets viewer/public/bgfx            (backgrounds)
extract_bg_fx.py archive/files/AssetBundle/assets viewer/public/bgfx adv_ef_flash02 adv_ef_zangeki01 adv_ef_zangeki02 adv_ef_protect01 adv_ef_iceshield01 adv_ef_smoke01 adv_ef_juliusspecial01 adv_ef_shion_magic adv_ef_explosion01 adv_ef_black_fog adv_ef_invisible_big_dark_smoke adv_ef_invisible_dark_smoke adv_ef_flash01 adv_ef_flash03 adv_ef_attack_01 adv_ef_foot_attack_01 adv_ef_electric_shock01_l adv_ef_electric_shock01_s
```

The full background run changes the 25 background files in two ways only:
- they gain `group`, `alignment` and `pivot`;
- curve slopes are rounded to 5 decimals.

## Slot 2 runs when the typing ends

The viewer used to start `command[2]` together with the text. The client starts it when the typing is done:
- **Library cut-in.** In `cl_lib_b00`, case `cutin|2`, the slot-2 `playfx,adv_cutin_item002` shows at 1.37 s on a
  13-character line. That is the end of the typing at 10 characters/s.
- **Slot-2 waits.** On 178 library lines the auto interval with a slot-2 `wait,N` is 0.101 × chars + N + 0.05 s
  (`d4-quake-cardout-profile-wait.md`). If the slot ran with the text, a 1.5 s wait would end inside the typing of
  long lines.

So a slot-2 `wait` follows the typing. The line then advances 0.05 s after the wait, instead of after the auto margin.

**Consequence for the data.** In the recordings (x1), the slot-2 effects start some time after the typing ends:

| Effect | Median start after typing ends |
| --- | --- |
| flash02 (29) | 1.4 s |
| other effects (42) | 0.9 s |
| quakes (8) | 2.0 s |
| cut-ins | about 1.5 s |

In the client, that delay can only come from a `wait` before the command. The published data has none, so the
viewer now shows these effects earlier than the recordings do.

The cut-in's fitted delay (0.108 × chars + 1.5 s) was a stand-in for that missing wait. It is removed. The cut-in
comparison (1021:20-23) scores the same as before: scene 3/4 0.74, bubble 4/4 0.98.

**Follow-up:** each slot-2 effect needs a `wait` with the delay measured from the recording, written through the
overlays.

## Quake

`CardQuakeController` (values from `adv_in_game_ui.prefab`) moves the card view; the UI stays.

| Direction | Offset (canvas units, 1080 wide) |
| --- | --- |
| H | (QuakeParam × 100, QuakeParamSub × 60) × scale |
| V | (QuakeParamSub × 100, QuakeParam × 60) × scale |

- **Scale:** S 0.6, M 1.0, L 1.5. The default is M.
- **Direction:** the default is V for `cardquakemiddle`, otherwise H.
- **What moves:** the viewer offsets the background, card and effect layers.
- **Clips:** `normal` 0.33 s, `middle` 1.83 s, `loop_in` then `loop` until `loop_out`.
- **Clock:** real time. At ×5 the recordings show a quake as long as at ×1.

**Check (s1002:34, playback).** The offset swings 0 → −49 → +92 → −89 → +48 → 0 over 0.33 s, a damped oscillation like
the library's `cardquake`.

## The effect simulator (`fx.js`)

Each prefab's Shuriken systems are simulated in 3D and projected along z, as the client's orthographic card camera
sees them. The scale is 5.4 world units to the screen's height, fitted on the black fog. The effects sit under the UI
in the card view, so they shake with a quake.

Supported:

| Area | Supported |
| --- | --- |
| Timing | start delay; bursts (count, cycles, interval, probability); rate emission; one-shot durations |
| Shapes | sphere and hemisphere, cone, circle, edge, box; radius thickness and arc |
| Start values | size and rotation in 3D; `randomizeRotationDirection`, which flips the start rotation and the spin |
| Motion | gravity; limit velocity (`dampen` per 30 fps frame); velocity and force over lifetime; the background noise stand-in |
| Over lifetime | size (separate axes), rotation, colour |
| Texture sheet | single row or whole sheet; flip U |
| Rendering | billboards and mesh particles; render alignment Local uses the system's rotation; Additive and Alpha Blended |
| Draw order | sorting order, then sorting fudge (lower on top), then distance |

The dissolve shader (`Custom/efs_dissolve_02`, iceshield01 and shion_magic's shields) is a stand-in. Its texture
packs the outline in R, a noise in G and the shape mask in B:
- the colour runs `_ColorA` → `_ColorB` along the outline, times `_Level`;
- the coverage comes from the mask;
- a pixel is cut where the noise is below 1 − the particle's alpha.

The opacity (0.65) is read from the capture, not from the shader.

**Check.** Every effect was rendered frame by frame (a 30 fps sheet, in the browser) beside the library capture of the
real client:

| Effect | Client (cl_lib) | Viewer |
| --- | --- | --- |
| zangeki01 | white → black backdrop, diagonal magenta slash, then a shallow one, sparks; about 0.25 s | same; the slash was hidden under its own black backdrop until the sorting fudge was used |
| zangeki02 | cyan arc from bottom left to top right, bulging up, sparks | same, after the spin flip (it was mirrored) |
| protect01 | yellow beam from the top, white flash, starburst, sparks | same; the white phase of the backdrop lasts under one frame (gradient white → black at 9-12% of 0.3 s) |
| flash02 | whole panel white about 0.1 s, fading | same |
| smoke01 | grey cloud over the panel, clearing in about 1 s | same |
| iceshield01 | pale snowflake shields in a cross, dissolving after 1.1-1.3 s | same, dissolving at 1.4-1.5 s; the shields render black without the dissolve stand-in |
| juliusspecial01 | purple sphere, coloured rings, then a long white-out | same |
| shion_magic | cyan wash, hexagon shields, shatter at 1.34 s | same, shatter at about 1.4 s |
| explosion01 | yellow wash, yellow-green puffs ringed by **black** smoke | same since 2026-11-16: the client draws the wash under the black smoke and the puffs over it, against the asset fudges (wash −30, smoke −10, puffs −20). `analysis/overrides/fx_draw_order.json` sets the wash's fudge to 0 (from `cl_lib_b00` 243.27-243.60 s); viewer: wash 0.13-0.20 s, dark balls at 0.23 s, puffs 0.27-0.5 s, dark smoke to 0.8 s. Why the engine orders them so is not read |

**flash02 is under the UI.** In `cl_lib_b01` the LOG and SKIP buttons, and the next line's bubble, stay drawn over
the white. The earlier note that flash02 whitens the bubble and bars reads correctly as the translucent bubble
brightening over the white underneath. The viewer draws every effect under the UI.

**Comparison.** `run.mjs compare 1009:83-90,1021:20-23,1002:32-36,1025:127-139 --query tag=v1`, reports
`compare_*_v1.json`. Text, speaker and timing hold on every line that has them:

| Section | Lines | Timing | Scene | Bubble |
| --- | --- | --- | --- | --- |
| 1009 | 8 | 8/8 | 4/8 (0.47) | 7/8 (0.85) |
| 1021 | 4 | 2/3 | 3/4 (0.74) | 4/4 (0.98) |
| 1002 | 5 | 5/5 | 4/5 (0.80) | 4/5 (0.88) |
| 1025 | 13 | 8/12 | 9/13 (0.70) | 10/13 (0.79) |

The comparison samples each line once, so it hardly sees short effects. The frame sheets are the check for those.

## The black fog

`playfxstate,adv_ef_black_fog,<n>` fires the Animator trigger `"<n>"` (`PlayAnimFXState`). The viewer takes trigger n
to the n-th state: 0 → `ADV_ef_black_fog_a`, the state whose fog matches the recordings. The controller confirms it
(read 2026-11-16): Any State transitions on triggers "0" → `_a` (0.25 s), "1" → `_b` (0.019 s), "2" → `_c` (0.005 s);
default state `_a`.

A line without `playfxstate` clears the fog at the line change (`probe_fog`, `probe_keep`).

**Check (s1009:83-89, playback).** The fog is on for 84-86, each of which repeats the command, and gone from 87.

## Why some commands drew nothing in the client

**`lensflare,lensflare01`: never drawn, by construction.**
- The prefab's root `LensFlare01` is saved inactive.
- Its MonoBehaviour points at a stripped script (`m_Script` PathID 0).
- The flare is Unity's legacy `LensFlare` component (`flare_sun`; colour and element alpha 0, which the clips
  animate), which only a camera with a `FlareLayer` draws.
- `CommandUtil.<LensFlare>b__0` (trace 0x170994c) only calls `ScriptManager.InstantiateGameObject` into
  `CardViewSpace`. That method (traced, 0x15a1524) instantiates, parents, positions and names the object, and never
  activates it.
- `lensflare,off` only calls back.

**The 19 "no onset" classes: most do draw.** The list mixed detector misses with real blanks:
- smoke01 is on it, yet draws plainly.
- icebullet01, invisible_dark_smoke, premagic_normal_l and snowstorm are loops. Their library event spans the whole
  8-9 s window, so no onset was found. icebullet01 was checked on its sheet: a clear cyan ring and star.
- **attack_02 and attack_03 never start.** Every particle system has `playOnAwake` off, and `PlayFX` only
  instantiates. Their sheet shows nothing.
- fairy_01 (SortingGroup −1) and invisible_dark_smoke (0) sit behind the card.
- on_fire_parmanent01 and snow01 have no library case.

None of these are in the published data.

**`profileset,off` leaving sepia (`SetPPS`, disassembled 0x17082c4).**
- With `off` the client calls `ADVPlayer.SetPPS("off")` and `SetCLUT("off")` with the literal name.
- Otherwise it calls `pps_profile_<name>` and `CLUT_<name>`.
- No `off`, `clut_off`, `clut_default`, `clut_sepia` or `clut_negative` asset exists. So the PPS falls back to
  `PPS_Profile_default.asset`, and the CLUT is never reset (`SetCLUT` needs the asset).
- `sepia`, `negative` and `heartbeat` are prefabs: global PostProcess volumes (layer 20, weight 1). heartbeat also
  plays `se_adv/beat01`.
- `UIController.SetPPSProfile` calls `Object.Destroy` on a stored object before loading the next profile. Which
  object that is was not traced. The capture says the sepia volume survived `off` and `default`, so it is likely not
  the instantiated volume (I).

**Wipes (`CommandUtil.Wipe` trace 0x17070a8).**
- The prefab comes from `Resources.Load("Prefabs/Transition/<name>")`, the APK's built-in resources, not the bundles.
  The default name is `wipe_adv_effect`, the default texture `fade_color_black.png`.
- The APK's ResourceManager lists 20 transitions: `fade`, `fade_red`, `wipe_adv_effect`, `wipe_blood`,
  `wipe_circle(_rev)`, `wipe_clock(_rev)`, `wipe_cloud`, `wipe_crystal`, `wipe_eyeblink`, `wipe_shutter_h/v(_rev)`,
  `wipe_side_l/r`, `wipe_warp(_rev)`, `wipe_x`.
- `adv_ef_flower_wipe` and `adv_ef_black_fade` are not among them, so as wipe names they never load. The client then
  just calls back.
- With a prefab: when a Skit is playing it calls `WipeAPI.Play(…, 2001)`. Otherwise it instantiates under
  `CardViewSpace` and plays its `WipeMediator`.
- Why `wipe_adv_effect` and the default wipes drew nothing in the tutorial-mode capture is not settled. The next step
  is `WipeMediator.Play` / `WipeAPI.Play`.

## Not done

- The x, y, z offsets of `playfx` (no line uses them).
- `playfxstate` on effects other than the fog.
- Stretched billboards (shion_magic, 3 systems) are drawn as billboards. Sub-emitters are not simulated: the child
  systems play from their own transforms.
- Waits before slot-2 effects in the data (follow-up above).
