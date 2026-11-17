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
