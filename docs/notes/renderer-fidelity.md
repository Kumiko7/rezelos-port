# Renderer fidelity against the real client (2026-11-17)

Question: rendering our own synthetic scenarios, does the viewer match the emulator client close to 100%? The
calibration captures (`cl_cal_*`, `cl_mlong_x1/x5`) play scenarios we wrote, so every line's card, background and
motion are known. Whatever differs between the viewer and the capture belongs to the renderer, framing or timing, not
to the scenario data.

## Tool

`viewer/src/fidelity.js`, run as `node viewer/tools/run.mjs detect "fidelity=1&ss=1&placement=keep&out=fidelity.json"`.

- **Default mode.** For every capture line whose truth is an act, the act's chain is rendered at its first 8 moments.
  - A ±0.4 s time shift is searched, so timing error does not count against the renderer.
  - Scores are correlations at half the panel (407×540) on these regions: scene, card, face, and the outer strips (background only).
  - It also records mean colours and the score with the client's talk layer.
  - `&imgs=N` saves composites (recording | render | difference); `&full=1` also saves the render at 1080×1440.
- **`&fit=1`.** Fits the client framing (background zoom and shift, card-layer zoom and shift) by coordinate descent, on frames held in memory.
- **`&pfit=1`.** Fits additive Live2D parameter offsets per frame (`override.add`). Parameters that need the same offset on every frame are systematic differences.
- **`&mouth=1`.** Scores the face with ParamMouthOpenY forced to a grid of values.
- **`&ss=1`.** Renders as the client does: the emulator draws the game at 1080×1440 at the top of its 1080×1920 screen, which is the stage's own size. The render is then scaled down smoothly.

## Ceiling

The original emulator capture (`archive/client_caps/mlong_x1/part_00.mp4`, 1080×1920) against the normalised recording
(`cl_mlong_x1`, panel 814×1080) at the same moments, both brought to 407×540: scene, card, face and side strips all
reach 0.998. Two of seven moments came out lower (0.94–0.98) where the two files' clocks differ by a frame mid-motion.
So the normalisation costs about 0.002, and anything below 0.998 is ours.

## What was wrong, and the fixes

Each step's median on cl_cal_motions (304 moments) and on the held-out cl_mlong_x1 (272):

| step | scene | card | face |
| --- | --- | --- | --- |
| renders straight at compare size, old framing (start) | 0.951 | 0.942 | 0.881 |
| `ss=1`: render at 1080×1440, then scale down | 0.963 | 0.957 | 0.910 |
| + framing refit (fit on cal_motions) | 0.974 | 0.969 | 0.928 |
| held-out cl_mlong_x1 with that framing | 0.976 | 0.971 | 0.932 |
| + motions rebuilt with the clips' eased curves | 0.974 | 0.970 | 0.929 |

1. **Aliasing.** Drawing the model straight into a small render target minifies its textures without filtering. Outlines came out dotted and jagged where the client's are smooth.
   - The client renders at 1080×1440, and the capture is scaled afterwards.
   - Rendering at full size and scaling down smoothly fixes it.
   - Detection (`detect.js`, `motion_run.js`) still renders at 204×272 and has the same aliasing: not changed yet.
2. **Framing.** Refitted on 32 frames of cl_cal_motions:
   - background zoom 1.1096 (was 1/0.9);
   - card layer zoom 1.002, 1 px right and 5 px up.

   The refit validates on cl_mlong_x1 (scene 0.976), and these are now `CLIENT_FRAME`'s defaults. `stage.js` gained layer shifts (`bgx`, `bgy`, `cardx`, `cardy`). No whole-pixel shift improves the full-resolution comparison any further.
3. **Motion curves.** UnityLive2DExtractor joined each curve's keys with straight lines.
   - The game's clips are Mecanim streamed clips, where every key carries a cubic. The act keys have flat tangents, so every move eases in and out.
   - Every keyed curve was off by up to 9.6% of its range: the largest gap between a smoothstep and a line.
   - `viewer/tools/rebuild_motions.py` rebuilds all 5,801 clips from the bundles. Each cubic becomes an exact restricted Bézier, dense curves become linear and constants are held.
   - Each curve is checked against the clip's own evaluation (error < 1e-3 of its range). Model-opacity curves the reader cannot name are carried over unchanged.
   - One clip fails the check and keeps its old file: anastasia01 act_nayamu.
   - The old files are in `archive/backup/motions_linear/`. `viewer/public` is generated, so `rebuild_motions.py` has to run after `extract_live2d.py`.
   - The scores barely moved, because the time search already absorbs most of a curve-shape error. The curves are now right anyway, and D6's timing fits were made on the old curves.
4. **Talk layer** (`docs/findings.md`, Live2D layers):
   - The viewer now uses the client's `CalcTalkTime` divided by the speed mode's time scale.
   - The mouth crossfades in from closed over 0.25 s.
   - Detection renders can switch it on (`override.talk`).

## What is left (card 0.97, face 0.93, against a 0.998 ceiling)

Full-resolution comparison of six cl_mlong_x1 moments with the original capture: card 0.961, the card region below the
flag rows 0.961, face 0.928. By sub-region: eyes 0.92, mouth 0.86, body 0.977. Background strips: 0.993 on the left,
0.98 on the right.

- **The flag.** The street background (`adv_bg012a_street`, the background of every capture) has a flow-distorted flag quad over the bunting, animated on the shader clock. Its phase is the client's time since start-up and cannot be known. Its rows cost about 0.002 on the card region and explain most of the weaker right strip.
- **Parameters.** The per-frame parameter fit (12 frames) is consistent only for the mouth, which the client shows smaller (ParamMouthOpenY −0.17 of its range, MouthScaleY −0.3), plus small eye and head offsets (EyeBallY −0.03, AngleY +0.03). Brows scatter both ways (timing). But fitting every face parameter raises card + face only from 0.957 to 0.965. Forcing the mouth to its best opening gains +0.0003 on the face. Parameter values are not the main gap.
- **Not explained yet.** About 0.03 on the card and 0.07 on the face, in fine detail around the eyes and mouth. Candidates:
  - Unity's texture sampling (mipmaps, trilinear filtering) against WebGL's bilinear;
  - the Cubism core version and the client's drawing order and masks;
  - eye blinks (`CubismAutoEyeBlinkInput`, random, so some moments catch a half-closed eye);
  - the 0.25 s crossfade from the previous line's pose, which `poseAt` leaves out.

## Emulator vs the story recordings (2026-11-17, `fidelity.js &xcheck=1`, `analysis/scripts/xcheck_list.py`)

Is the face gap ours, or a difference between the recordings and the emulator? The test uses 264 straightbet frames
(the emulator's client version, framing as the emulator) where Subaru is the card on the street background, which is
also the background of the calibration captures. Each frame's best match is taken among 272 emulator frames (cl_mlong_x1
moments, every act), and among the viewer's renders of exactly those poses.

| region | emulator best | viewer best | emulator ahead |
| --- | --- | --- | --- |
| face | 0.903 | 0.862 | +0.042 median, on 253/264 frames |
| card | 0.916 | 0.912 | +0.006 median, on 220/264 frames |

The client renders faces closer to the recordings than the viewer does, so the face gap is ours. Ruled out so far:

- **The talk state.** With the emulator's talk layer rendered on its talking candidates, the viewer reaches 0.863 (+0.041 remains). All the candidates are inside talk windows.
- **The clipping-mask resolution.** pixi-live2d-display uses 256; at 1024 or 2048 the gap is unchanged. `?masksize=` stays in `stage.js`.
- **The textures.** The client draws the same 1500×1500 ETC2 texture we decode: no mipmaps, bilinear.
- **The model format.** The models are moc3 v1 (Cubism 3.0), so there are no newer drawing features for our runtime to miss.
- **Parameter values, the mouth opening and softness.** All were tested earlier.

The next candidates are in the shading pipeline, where fine overlapping detail such as eye lines, brows and the mouth would suffer most:

- **Colour space.** The client renders in linear colour space (findings: Shader.SetGlobalColor values are linearised), so its alpha blending of anti-aliased edges and translucent layers happens in linear light. The viewer blends sRGB values.
- **Light and colour lookup.** The game applies the light and the colour lookup (CLUT) per drawable before blending, and the light per vertex. The viewer applies both once, to the composited card layer.

## Finding the face gap (2026-11-17, continued)

- **The client agrees with itself.** The same act at the same moment in two emulator captures (cl_cal_motions against cl_mlong_x1, 224 moment pairs over 28 acts, best of ±2 stored frames) scores face 0.979, card 0.978, scene 0.983. Blinks, the talk phase and a frame of jitter cost little. Against that floor:
  - the card is at about 0.97: within about 0.005;
  - the face is at about 0.93–0.94: a real gap of about 0.04, confirmed by the recordings check above (+0.042 on 253/264 frames).
- **Linear-light blending.** The client shader, Rigel-Unlit read from `rigelunlit.shader`, does this per drawable: texture read as linear, converted to sRGB, colour lookup, back to linear, × vertex light, premultiplied linear out. Blending therefore happens in linear light.
  - `?l2dlinear=1` reproduces that: `vite.config.js` patches the three pixi-live2d-display drawing shaders, the card layer goes into a half-float buffer, and `stage.js` converts it back.
  - It gains only +0.0015 on the face. It stays an opt-in switch, off by default.
- **Sub-pixel placement.** The card layer shifted by ±0.5 px at full size leaves the face at 0.929–0.933. The card and scene scores prefer cardy −5.5 (the edge of the grid; it may go lower). Not adopted yet.
- **Components.** The model prefab carries only Cubism's standard components: eye blink (multiply, mean 2.5 s, deviation 2.0 s), the mouth controller (multiply), the mask controller and the render controller (back-to-front by draw order). There is no look, harmonic motion, physics or pose component. The controller's transitions are in seconds, as the viewer models them (0.25 s Any State, 0.1 s exits at 0.9). Nothing drives face parameters that the viewer lacks.
- **Pose against drawing.** Fitting all 110 parameters to the emulator's face (6 frames) raises it from 0.941 to 0.955 only. So pose is about a third of the gap; the rest is in the drawing. The pose part is systematic:
  - the mouth is smaller (ParamMouthOpenY −0.2 of its range);
  - the hair and collar sit higher (HairBack02 +0.4, HairFront01 +0.2, the small front strands +0.1 to +0.2, collar +0.1).
- **The mouth.** `LipMotion.Stop` (disassembly) sets the talk layer to weight 0 and then re-enables the model's `CubismMouthController` (multiply, MouthOpening from the voice lip-sync). On a silent line that value is likely near 0, so once a character has talked, its mouth stays nearly closed outside the talk window. This fits the mouth scan, but it is worth only about +0.0003 on the face region.
- **Per-drawable attribution** (`&attrib=1`, 8 frames):
  - the large pieces render a little dark in red and green (−4 to −8; blue about 0);
  - thin pieces have large errors of both signs (+25 to +35 and −25 to −100): misplaced edges, not colour.
- **Open:** the remaining drawing difference (about 0.025 on the face), and why the client's hair parameters run higher than the clips give.

## Old vs new settings on the D6 evaluation set (2026-11-17, `analysis/scripts/motion_eval_runs.py`)

The runs are motion_run.js set mode on `mtraj_eval.json` (994 sightings), v0, each decided on its first 8 moments:
- **old:** `?mroot=live2d_linear` (the extractor's straight-line motions), old framing, renders at compare size; 4.5 min on 4 pages;
- **new:** eased motions, refitted framing, `&ss=1&smooth=high`; 45 min;
- **new at x5 offsets +0.5 and +1.1:** straightbet sightings only (`mtraj_sbonly.json`); their x1 sightings come from the new run.

| | old @+0.8 | new @+0.8 | new @+0.5 | new @+1.1 |
| --- | --- | --- | --- | --- |
| client truth x1, production lead 0.015 | 46/47 | 59/60 | 59/60 | 59/60 |
| client truth x1, every sighting | 82/99 | 89/99 | 89/99 | 89/99 |
| client truth x5 (mlong_x5), production lead 0.01 | 20/20 | 26/26 | 15/35 | 23/25 |
| client truth x5, every sighting | 38/47 | 41/47 | 20/47 | 36/47 |
| くりあ vs straightbet, cross0, production leads | 75/83 | 57/75 | 65/82 | 35/47 |
| くりあ vs straightbet, held-out cross1, production leads | 68/72 | 64/72 | 73/83 | 41/52 |

- **Real client.** Against the real client's known motions, the new settings are better at both speeds: more lines decided confidently, with the same or better accuracy, and more right overall (x1 82 → 89 of 99, x5 38 → 41 of 47).
- **Straightbet offset.** +0.8 stays: +0.5 and +1.1 are both worse on the x5 truth.
- **Cross-source agreement** fell, on cross0 most (75/83 → 57/75). The x5 side is confirmed against the x1 and x5 truth, which points at the くりあ side. Its offset (−0.3) was fitted on the old straight-line curves, and くりあ is an older client than the emulator, so no capture gives truth for it. Next: refit the くりあ offset under the new settings, on cross0, and check it on cross1.
- **Cost.** The full-size renders make a motion run about 10× slower (4.5 → 45 min for the evaluation set).

## Where the accuracy comes from, and what it costs (2026-11-17)

These runs measure each source alone against known motions: the real-client captures (x1, and x5 standing in for straightbet). There is no truth for くりあ, an older client. Each sighting is decided on its first 8 moments; the evaluation set takes 4 pages.

| setting | time | x1 every line | x1 confident (0.015) | x5 every line | x5 confident (0.01) |
| --- | --- | --- | --- | --- | --- |
| old: straight curves, old framing, renders at 204×272 | 4.5 min | 82/99 (83%) | 46/47 | 38/47 (81%) | 20/20 |
| eased curves + refitted framing, same renders | 4.6 min | 84/99 (85%) | 59/60 | 37/47 (79%) | 27/27 |
| + renders at half size, 540×720 (`&ss=1&ssres=0.5&smooth=high`) | 12.2 min | 89/99 (90%) | 59/60 | 40/47 (85%) | 26/26 |
| + renders at full size, 1080×1440 (`&ss=1&smooth=high`) | 45.2 min | 89/99 (90%) | 59/60 | 41/47 (87%) | 26/26 |

- **Curves and framing** cost nothing. They make a quarter more lines confident (x1 47 → 60) at the same accuracy.
- **Anti-aliased renders** add the overall accuracy. Half size gets all of it at x1 and all but one line at x5, for about a quarter of full size's cost (2.7× the old run instead of 10×).

**What the misses are** (new settings, 10 at x1, 6 at x5). All but one are near-ties: margins 0.000–0.004 on scores around 0.95. The exception is one x5 line where something else was on screen (truth 0.66). The later-frame tiebreak changes none of them.

- **Near-duplicate variants.** Subaru's odoroku2 is odoroku plus the sweat drop (ParamAse; nothing else differs). Emilia's hohoemu03 differs from hohoemu in 8% of its parameters (sleeve, arms, brow position), and her bikkuri from odoroku in 14% (breath, ribbon, hair). Clearly different acts differ in over half. A miss here barely changes the replay.
- **Acts that differ mostly in the face.** Subaru's bikkuri vs odoroku differ in brow shape, teeth and eye wrinkles. Emilia's tameiki vs shinken02 differ in eye and mouth openness. This is the region where the viewer is still about 0.04 behind the client.
- **An act or no new act** (carry, loop): 4 of 10 at x1, 3 of 6 at x5.

**The floor.** The client against itself (same act, same moment, two captures) reaches 0.978 on the card. Acts whose renders differ by less than about 0.02 cannot be told apart reliably from one recording, whatever the renderer.

## Before the production run: offsets and framing under the new settings (2026-11-18)

Measured per source against known motions where there is truth. Cross-source agreement is shown only as a diagnostic: later chapters have one source.

- **くりあ offset.** No capture gives truth for くりあ, an older client. Runs on its cross-half sightings (`mtraj_kronly.json`, half-size renders, `analysis/scripts/motion_offset_refit.py`) at −0.6, −0.3 and 0.0 come out within a few lines of each other: every-line agreement with straightbet 133/134/128 of 212 on cross0, at matched coverage the same. Nothing justifies moving it, so it stays at −0.3. (`motion_run.js` wrapped a loop phase index negative at offsets below −0.3; fixed.)
- **Straightbet framing.** Cross-source agreement at the production leads fell with the new settings (cross0 75/83 → 57/75). Pairing old and new runs side by side puts the change on the straightbet side (new くりあ with old straightbet: 75/83, 72/77). It appears with the eased curves and the framing refit. Against the ×5 emulator truth, the refitted framing is right: 40/47 (26/26 confident) against 36/47 (19/19) with the pre-refit card framing (`mtraj_sb_oldframe`). So the refit stays, and the per-source compensation is as documented: offsets ×5 +0.8, くりあ −0.3, `CLIENT_FRAME` for straightbet, `KR_FRAME` for くりあ.
