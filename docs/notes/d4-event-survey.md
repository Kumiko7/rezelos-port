# D4 survey: what the recordings show of the dropped command channel

Survey only (work package D4, step 0). Nothing was written to `archive/scenario` or `archive/rebuild`, no overlay was changed, `apply_detections.py` and the viewer were not touched. Script: `analysis/scripts/survey_events.py` (`tracks`, `features`, `report`, `sheets`, `all`). Output: `archive/detect/events_survey.json` (per sighting, keyed `video|t`), `archive/detect/events_survey_report.json` (histograms, thresholds, agreement, anchors), `archive/detect/events_survey_sheets/` (585 contact sheets plus `index.json`). Everything below that says what an event "is" is my reading of a sheet, a candidate and not evidence; sheet paths are given so it can be checked.

## Method and cost

- 43 recordings in `archive/recordings/` (10.8 h, 1.17 M frames), decoded once each with ffmpeg (crop to the 814x1080 panel at x=552, scale to 204x270 = 1/4, BGR) and 27 per-frame signals stored in scratch (`tracks/<video>.npy`, not in the repo). CPU only; 8 processes, 19 minutes for all tracks (about 150 fps per process); features 15 s, report 20 s, 585 sheets about 3 minutes. The line stage is cheap, so thresholds can be changed and everything re-run in a minute.
- Sightings: 8,257 line sightings (every `_src.copies` entry, or `_src.video/t` when there are none; 6,452 lines). A sighting's display interval is its key `t` to the next sighting's `t` in the same recording (any line). 8,227 are measured as ADV card view (1,537 in the くりあ recordings `01`-`08`, 6,690 straightbet); 30 are not (no frames, or inside an anime clip).
- The key `t` is the first OCR read of the text, which is about the start of typing (checked on 03 at 637 s: text energy starts rising at 637.2). Commands in slots 0 and 1 run before it, so each line also owns the 3 s before `t` (bounded by the previous sighting): "pre". Events are searched in pre plus the first 6 s of the interval; the last second of the interval ("tail") is read separately for fades.
- Anime clips and the battle scene are not card view and must not count: matched clips (`movie_matches*.json`), lines with `video` or `scenario_type != 1`, and the following interval are masked. Without the mask the two strongest "shakes" in 01 were the battle clip at 157 s and 170 s and a library clip at 705 s (`q_*.jpg` in scratch). Unmatched clips still leak into long intervals (07 at 474 s is a fire clip), which is why the event window is capped at 6 s.

### Regions (panel pixels, 814x1080; at 1/4 divide by 4)

| Name | Region | Used for |
| --- | --- | --- |
| MID | x 200..614, y 250..950 | character card (Live2D idles, so it moves a little all the time) |
| STRIPS | x 0..190 and 624..814, y 250..950 | background the character normally does not cover (as in `detect_bg.py`) |
| UI | x 100..720, y 0..72 | memory-points bar; never shakes, so it is the still reference |
| BOX | x 150..700, y 90..225 | text bubble. **It is at the top** in this UI, not at the bottom |
| TEXT | x 175..640, y 135..215 | the two text rows; text energy = mean abs(gray - 5x5 blur); empty box about 3, full 2-line text about 24, typing rises linearly |
| PANEL | y 0..960 | everything above the bottom buttons (wipe colours, global energy) |
| TELOP | x 330..496, y 224..280 | search area of the 分岐発生 banner text; template cut from 03 at 307.5 s |

Per frame: phase-correlation shift (dx, dy, response) of MID, of the two strips (response-weighted) and of UI; mean BGR of strips and MID; panel / UI / BOX grey std; share of the panel near black, white, red, blue, yellow; shift-compensated frame-difference energy of strips and MID; raw whole-panel energy; text energy; telop template correlation; purple slider share. Shake is the longest run of 3+ alternating swings (zig-zag on the cumulated shift, swing >= 2 px at full resolution, turning points <= 10 frames apart) with per-frame steps capped at 6 px (1/4 scale) and response >= 0.5. A fade frame needs panel cover >= 85% **and** a flat UI bar (a dark scene with the UI visible is not a wipe).

## Findings in one table

Counts are sightings above the threshold (distinct lines, then k = くりあ / sb = straightbet). Agreement = both / either over the line's two sightings; k-sb is the main evidence because the same line is played at ×1 and at ×5. "Pairs" are all 2,061 two-sighting pairs (1,488 k-sb, 532 sb-sb, 41 k-k).

| Signal (threshold) | Above | Agreement all / k-sb / sb-sb | My reading of the sheets | Verdict |
| --- | --- | --- | --- | --- |
| `shake_y`: card and strips swing together vertically, UI still (largest swing >= 6 px) | 35 (28 lines; k10/sb25) | 0.39 / 0.47 / 0.0 | Whole picture bobs at line start, 1.0-1.3 s long, 20-65 px; 20 of 35 cards are ricardo01 or rom01, the two widest characters, whose bodies fill the strips (ricardo01 8% of its lines, rom01 2%, subaru01 0.2%). Looks like the character's idle sway or card-in bounce, not a quake | not a quake detector as built |
| `shake_x` (same, horizontal, >= 6 px) | 96 (96) | 0.0 (0 of 27 pairs) | Pose changes (Subaru swinging his arms out, `shake_x/strongest_00_sb_dPJL3kF3aGI_1389.3.jpg`) and character fade-in/scale; the strips only move because the body reaches them | noise |
| `motion_y/x`: card swings, strips still (>= 8 px) | 205 / 55 | 0.16 / 0.10 | Live2D motions, card-in drop | not a command |
| `fade_black`: >= 0.7 s of near-black panel with the UI bar flat | 116 (109; k42/sb74) | 0.16 / 0.19 / 0.0 | Fade of the whole screen including UI to black, then the next scene or an anime clip; 84% of the lines that precede a clip (21 of 25) and 18% of scene-end lines carry it | real transition; cannot yet be told from the clip's own fade-in |
| `fade_white`: >= 0.6 s of white panel with flat UI | 35 (35; k1/sb34) | 0.0 (first k flagged 0, sb second 8) | White-out of the whole screen then black with a "Connecting" mark then a still (`fade_white/strongest_00_sb_xxjYXiJRYjQ_358.5.jpg`); black to white (`threshold_00_sb_xxjYXiJRYjQ_559.8.jpg`) | exists only in the newer straightbet client; not in the script |
| `fade_red/blue/yellow` (>= 10% of panel) | 0 | n/a | nothing | no evidence in ch 0-1 |
| `flash`: background strips luminance peak against frames 0.27 s either side (>= 40) | 373 (321; k58/sb315) | 0.59 / 0.67 / 0.33 | White flash then purple/magenta slash with sparkles on a dark library scene (`flash/strongest_01_08_WvmNEhkuZVs_1252.7.jpg`, `strongest_06_06_aoO02XVDRhw_942.5.jpg`); an ice-hexagon barrier covering the card (`sb__Stle9Fw5-c` 403 s); near the threshold a skip-confirm popup (player action, `threshold_00_sb_LrtYOP_uEaw_888.2.jpg`) | overlay/flash fx are visible and reproducible: best class found |
| `overlay_strip` (energy of strips 0.4-1.5 s, vs that background elsewhere, >= 32) | 284 (263) | 0.12 | white flash plus fade (`overlay_strip/strongest_02_08_WvmNEhkuZVs_1149.7.jpg`) | redundant with flash, low agreement |
| `overlay_mid` (card energy, >= 3) | 323 (303) | 0.09 | motion and card-in | noise |
| `profile_dE_z` (strip colour vs the same background elsewhere, z >= 5; choice and bg-change lines left out) | 288 (280) | 0.11 | Wrong or changing background labels, an anime still, scene wipes. No sepia / negative seen | not usable as built |
| `telop`: 分岐発生 banner (template >= 0.6) | 155 (113; k41/sb114) | 0.55 / 0.47 / 0.64 | The purple banner over the choice screen, then the screen blurs (`telop/strongest_00_05_XBX05ziMNiU_819.5.jpg`) | recoverable: 30 of 30 route choices, 5% of dialogue choices |
| `wait_gap`: longest empty-text run in pre (>= 1.5 s) | 2,121 (1,803) | 0.58 / 0.68 / 0.20 | The text hides while a card is switched (blur hold, `wait_gap/strongest_00_sb_yeVhNXSE5Fo_81.3.jpg`) | engine behaviour, not a wait |
| `dur_resid`: interval minus (0.101 x chars + 2.12 s), くりあ only (>= 1 s) | 193 (192) | 36 pairs only | Scene ends, loading, clips (strongest: 22.8 s at 05 764 s is a battle scene, WAVE 1/1, that follows the line; `dur_resid/strongest_00_05_XBX05ziMNiU_764.0.jpg`) | usable only after excluding scene ends |

Wait model on the 1,115 くりあ lines that are not voiced, choices, scene ends or before a clip: interval = 0.101 s x characters + 2.12 s, MAD 0.44 s; 513 of 1,115 are within 0.25 s of it. 193 are above +1 s (65 at +1..2 s, 85 at +2..4 s, 37 at +4..8 s, 6 above 8 s). Before excluding scene ends 97% of scene-end lines and 88% of lines before a clip were above +1 s, so the residual is dominated by scene structure.

## Anchors

Rate of each flag on lines with a known property (flag counted per sighting; base = all 8,227 measured).

| Anchor | n | shake_y | fade_black | fade_white | flash | telop | wait_gap | dur_resid |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| all lines | 8,227 | 0.004 | 0.014 | 0.004 | 0.045 | 0.019 | 0.258 | 0.173 |
| `choice:route` (setjunction expected) | 30 | 0.00 | 0.20 | 0.00 | 0.00 | **1.00** | 0.23 | - |
| `choice:dialogue` | 617 | 0.00 | 0.01 | 0.00 | 0.02 | 0.05 | 0.16 | - |
| lines before an anime clip | 25 | 0.00 | **0.84** | 0.00 | 0.04 | 0.08 | 0.52 | - |
| scene end | 170 | 0.01 | 0.18 | 0.02 | 0.19 | 0.15 | 0.20 | - |
| `adv_ef_black_fog` lines | 87 | 0.00 | 0.02 | 0.00 | 0.16 | 0.00 | 0.30 | 0.52 |
| `stopbgm` | 29 | 0.00 | 0.10 | 0.00 | 0.00 | 0.00 | 0.34 | 0.20 |
| `stopse` | 34 | 0.00 | 0.03 | 0.00 | 0.00 | 0.23 | 0.23 | 0.25 |

- `setjunction` is the clearest: the banner is on every one of the 30 route-choice lines (first seen within -1..1 s of `t` on 20 of 30, 2-8 s after it on the other 10), on 5% of dialogue choices, and on 93 sightings of other lines, which are the neighbours of a route choice (the banner lasts 4-6 s). Cross-check against OCR (`archive/ocr_raw`, text 分岐発生): in 05, 08, 01 and sb_2t1DbGJ84E4 every OCR run of the word has a template run within 1 s (the banner pulses at about 1.2 s, so a run is a union of pulses with gaps up to 1.5 s).
- Black-fog lines are **not** fade_black (2%): fog keeps the UI bar visible and the middle faintly lit, which is the property `detect_bg.py` uses. They carry `flash` 16% (3x base) and long intervals (52% above the wait model).
- `stopbgm` and `stopse` leave no visual trace, as expected. The 23% telop on `stopse` lines is 8 lines and is the neighbour effect again.

## Two-sighting agreement: what belongs to the script

- Agreement is only a necessary check: an engine behaviour that is deterministic given the previous line (card-in bounce, card-switch text hold, "Connecting" loading) also repeats in both sightings. The one clean separation seen is `fade_white`, which never appears in くりあ and appears in 34 straightbet sightings: it belongs to the newer client, not to the scenario, even though its rank correlation is 0.98 within straightbet.
- Highest agreement: telop 0.55 (route-choice anchor 30 of 30), flash 0.59 (k-sb 0.67), wait_gap 0.58 (engine), shake_y 0.39 (see above). Low: black fade 0.16, profile 0.11, overlay 0.09-0.12, shake_x 0.0.
- Shake in straightbet is observed at ×5 game speed and 30 fps: a 0.5 s quake lasts 3 frames. The 60 fps originals (`archive/recordings_sb/`) should be used, and the くりあ recordings (×1) are the better source for quakes. The survey ran on the 30 fps normalised files as asked.

## What each class looks like (sheets)

Sheets: `archive/detect/events_survey_sheets/<signal>/{strongest,threshold,below}_NN_<video>_<t>.jpg`, 8 frames across the event, header gives score, section, scenario id and background. 15 strongest, 15 nearest the threshold (excluding the strongest), 15 random below, one sighting per line. `index.json` lists them with keys and scores. Looked at (current sets unless noted): shake_x 1, shake_y 1 (`strongest_03_sb_xxjYXiJRYjQ_376.5.jpg`: card fades in from a dark background while dropping) and an earlier-definition set of 4 plus the unmasked clips, fade_black 3, fade_white 2, flash 4, profile 2, overlay_strip 1, overlay_mid 1, dur_resid 1 (+1 before the scene-end exclusion), telop 1, wait_gap 1. Sheets not looked at: `motion_*`, the `below` sets except flash, and most `threshold` sets, so the precision of every threshold is unmeasured.

- **Default card change** (not a command): when a new character comes in the whole panel including the UI dims to black and comes back (about 0.1 s at ×5, 0.4-1 s at ×1); the character drops in with a bounce; the text bubble hides for about 0.5 s. It is on 70% of lines, so black fade <= 0.7 s, card-in bounce and text hold are baseline.
- **Long black / white fade** (>= 0.7 s, UI covered): fade of the whole screen then a new scene, a clip or a "Connecting" mark; `fade_black/strongest_02_01_72eR71cgL-o_534.3.jpg`, `strongest_00_sb_UuABn8FUQds_513.3.jpg` (3 s of black), `threshold_03_06_aoO02XVDRhw_1100.7.jpg`.
- **Moving wipe edge**: black sweeps across from the right with horizontal streaks (the sheet `profile_dE_z/strongest_01_sb_yeVhNXSE5Fo_81.3.jpg` was opened for a colour signal but shows it): the effect wipe (`wipe_adv_effect`, or `adv_ef_flower_wipe` in the bundle) rather than a flat fade. Not separately measured; the cover signal sees it as partial cover for a few frames.
- **Flash with fx**: full white frame, then magenta slash and sparkles; ice barrier; both on the card view space in front of the character. These are the `playfx` candidates.
- **Skip popup** and **choice slider** are UI states that change many signals; they are not effects.

## Which commands look recoverable

| Command | Visible in the recordings | Recoverable by a cheap detector? |
| --- | --- | --- |
| `setjunction` | 分岐発生 banner, 30 of 30 route choices | Yes. Template, 4-6 s long; slot cannot be told (it lies before the choice UI), put it on the route-choice line (`choice.route`). Precision on route lines is the anchor itself; the 93 neighbour hits must be removed by keeping only the banner run that starts within -1..8 s of the route-choice line's `t` and attributing it to that line |
| `wipeout` / `wipein` (black, white) | Black: 116 sightings, 84% of pre-clip lines; white only in the newer client | Partly. Black needs the next line (clip or scene end) to separate a wipe from the clip's own fade; white is a client feature. Red, blue, yellow: none found. Wipe prefab and texture are not distinguishable from flat fades by colour alone; the moving-edge wipe needs the streak shape |
| `playfx` (flash, slash, ice barrier, fog) | 373 flash sightings, agreement 0.6 | Detection of an effect, yes; its name needs render-and-match against the 79 prefabs (as `adv_ef_black_fog` was) |
| `quake` / `cardquake*` | Not established. All large synchronous card+background oscillations found sit on the widest characters or on card-in | Not with strips as the reference. Use a rendered, known background as the reference (bg and framing are already known per line) and fit its per-frame translation on the strips; use 60 fps; restrict to lines without card change |
| `profileset` | No sepia / negative / heartbeat seen in the sampled sheets | No, with the current colour reference (bg labels are wrong on too many lines; the choice bar and fades recolour the strips). Needs the render-and-fit of the colour transfer in 4.2 on mid-line frames only |
| `lensflare` | not looked for (needs a template; `lensflare01.prefab` is the only one) | Template match on residual |
| `cardout` | not measured separately (card leaving before the next line is hidden by the default card change) | Unknown |
| `wait` | Only in くりあ (skipped in speed mode). 193 lines above +1 s; after excluding scene ends and clips about 150 are candidates | Weak: needs the interval model per line, with chars, voice and following-scene context. Two-sighting pairs of くりあ are only 36 |
| `tap` | same problem as `wait`, the player's tap time is also in the interval | No |
| `stopbgm`, `stopse` | audio only | Already in data |

## Proposed detector design per command

1. `setjunction` (slot 1 or 2 of the route-choice line; the banner shows when the choice slider opens): telop template run, kept when its first frame is within -1..8 s of the line's `t` and the line is a route choice. Write as an overlay keyed `(video, t)`.
2. `wipeout`/`wipein` (slot 0 on the line after the fade, or slot 2 of the last line before it): per-frame flat-cover run with flat UI, length >= 0.7 s, colour from the cover channel; label the class (clip lead-in, scene end, other) from the neighbours; the prefab (flower wipe, black fade, wipe_adv_effect) only where a moving edge is seen (partial cover with a swept edge: track the edge column). A fade from or to black that starts at a line boundary belongs to slot 0 of the new line.
3. `playfx` (slot 1 or 2): effect present = strips-flash peak or card-overlay region not explained by a rendered line; name by rendering the 79 `adv_ef_*` prefabs onto the card view space and correlating on the residual, as for the fog. Start with the flash class (373 sightings, 321 lines) because its two-sighting agreement is 0.6.
4. `quake`: reference-based translation fit of the strips against the rendered background; run on くりあ ×1 and the 60 fps files; judge by synchronous strips and card translation with UI still and no card change; axis and size from the swing, loop from run length.
5. `profileset`: colour-transfer fit against the rendered line with the eight profiles as candidates, on mid-line frames, after backgrounds are verified; nothing to build on from this survey.
6. `wait`: only as a per-line timing residual in the くりあ recordings, with scene ends and clips excluded; it can never be placed in a slot better than "before the text" or "after the text" from timing alone.

## Prefabs in the asset bundle (listed, not rendered)

`archive/files/AssetBundle/assets/`. Wipes (`wipeout`/`wipein` arguments): `adv_ef_flower_wipe.prefab` (flower-petal wipe), `adv_ef_black_fade.prefab` (black fade), `adv_ef_black_wipe.psd` (a texture, not a prefab). `wipe_adv_effect` is loaded from `Resources/Prefabs/Transition/` inside the client, not from the bundle, so there is no file for it here. Fade textures (`args[2]`): `fade_color_black/white/red/blue/yellow.png` (default black). Lens flare: `lensflare01.prefab` only. Profiles (`profileset`): `pps_profile_default/day/evening/battle/sepia/negative/heartbeat/echidna/gacha` (`.asset`; `sepia`, `negative`, `heartbeat` also have `.prefab`, `heartbeat` an animation and controller), colour tables `clut_evening/evening02/evening03/night/snow/echidna/nop/silhouette/ghost/gacha/base_a..c/reproducer`.

`playfx` candidates (79 `adv_ef_*.prefab`):

- fire / burning: `on_fire`, `on_fire01`, `on_fire_parmanent01`, `fire_ghost01`, `firemagic02`, `explosion01`, `mimiexplosion01`
- ice / snow / cold: `icebullet01`, `icebullet01_pack`, `icebullet02`, `red_icebullet01`, `iceshield01`, `blizzard_wave`, `snow01`, `snow02`, `snow_attack`, `snow_peony_snow`, `snowflakes`, `snowstorm`
- light and flash: `flash01`, `flash02`, `flash03`, `kirakirastar_01`, `magic_light`, `shuchusen` (speed lines), `air_vibration` (screen shimmer), `kyoshinha`
- attacks and slashes: `attack_01`, `attack_02`, `attack_03`, `slash`, `slash_01`, `foot_attack_01`, `surpriseattack01`, `juliusspecial01`, `crusch_windmagic01`, `magic_stone_buster`, `electric_shock01_l`, `electric_shock01_s`
- magic and casting: `barrier`, `protect01`, `recovery01`, `lilac_magic`, `shion_magic`, `mimimagic01`, `fairy_01`, `premagic_enemy_l/_s`, `premagic_normal_l/_s`, `elsaback`, `minya`, `minya_preparation`
- fog and smoke: `black_fog` (the one the viewer has), `white_fog01/02/03`, `smoke01`, `invisible_dark_smoke`, `invisible_big_dark_smoke`, `invisible_arm_left/right` (the invisible hands)
- water, blood, debris: `splashes`, `blood01`, `debris_flow`, `sg_flower_flow_d_w_p`, `sg_flower_flow_yellow`, `sg_big_flower_flow_d_w_p`, `sg_big_flower_flow_yellow`
- tutorial markers: `tut_charm`, `tut_intelli`, `tut_l`, `tut_r`
- other: `black_wipe`/`black_fade`/`flower_wipe` (see wipes), `adv_cutin_item.prefab` (item cut-in, sets a cut-in flag in `PlayFX`), `_adv_ef_dark_magic.prefab`, `___ef_btl_atk01_rem`, `___ef_btl_atk02_rem`, `ef_btl_flash_emilia_queen01(_b)` (battle effects that share the folder).

The seen classes map as: purple/magenta slash with sparkles on a dark scene -> `adv_ef_slash*`/`adv_ef_juliusspecial01`/`adv_ef_electric_shock*` (the colour decides; not matched), ice hexagon barrier -> `adv_ef_iceshield01`, the small purple star that appears at the right edge of the text bubble in many sheets is the "next line" sparkle of the UI, not an effect.

## Reproduce

`.venv/Scripts/python.exe -I -X utf8 analysis/scripts/survey_events.py all` (`tracks` is skipped for videos that already have a track). Thresholds are `THRESH` in the script; change them and run `report` then `sheets --signals a,b`. Side effects to know: `report` writes `sig` and `flags` into `events_survey.json`. Two empty directories `C:\c\Users\...` were created by a mistyped path during the run and could not be removed by the tool (protected path); they hold no files.

## Open questions for the next step

- The key `t` quantisation (OCR at 6 fps): effects 0.2 s either side of `t` can go to the wrong slot; slot assignment needs the typing-start time from the text energy track, which is stored.
- Whether quake moves the background layer at all (client: `CardQuakeController` moves `mImg` and `mImgBack` only). If the background does not move, the strips are the wrong reference for the card and the right one for the camera: this survey cannot say.
- Whether the black fade before a clip is the clip's or a `wipeout` before it: the 25 clip lines (21 with a fade) could be settled from the clip's first frames in `archive/movies`.

## Appendix: histograms and agreement as printed by `report`

```
sightings measured as ADV card view: 8227 of 8257 (rest: anime clips / battle / no frames)
by recording family: {'k': 1537, 'sb': 6690}
wait model on the auto-mode recordings: dur = 0.101 * chars + 2.12 s (MAD 0.44, 1115 lines)

== shake_x: card AND background strips oscillate together horizontally (3+ alternating swings, overlapping runs), UI bar still; score = largest swing px
   n=8227  threshold 6.0  above: 96 sightings (96 distinct lines), by family {'k': 7, 'sb': 89}
  [       0,    0.001)    8131  ########################################
  [   0.001,        4)       0  
  [       4,        6)       0  
  [       6,        8)      17  #############
  [       8,       12)      50  #################
  [      12,       16)       1  ###
  [      16,       24)      17  #############
  [      24,       32)       8  ##########
  [      32,       48)       3  ######
  [      48,      100)       0  
   two sightings (all): 2061 pairs, flagged first 7 second 20 both 0, agreement (both/either) 0.0, P(other flagged | one flagged) 0.0
   two sightings (k-sb): 1488 pairs, flagged first 7 second 19 both 0, agreement (both/either) 0.0, P(other flagged | one flagged) 0.0
   two sightings (sb-sb): 532 pairs, flagged first 0 second 1 both 0, agreement (both/either) 0.0, P(other flagged | one flagged) 0.0
   score rank correlation between the two sightings: 0.941

== shake_y: same, vertical
   n=8227  threshold 6.0  above: 35 sightings (28 distinct lines), by family {'k': 10, 'sb': 25}
  [       0,    0.001)    8191  ########################################
  [   0.001,        4)       0  
  [       4,        6)       1  ###
  [       6,        8)       1  ###
  [       8,       12)       1  ###
  [      12,       16)       7  #########
  [      16,       24)       5  ########
  [      24,       32)       1  ###
  [      32,       48)      10  ###########
  [      48,      100)      10  ###########
   two sightings (all): 2061 pairs, flagged first 13 second 12 both 7, agreement (both/either) 0.389, P(other flagged | one flagged) 0.56
   two sightings (k-sb): 1488 pairs, flagged first 11 second 11 both 7, agreement (both/either) 0.467, P(other flagged | one flagged) 0.636
   two sightings (sb-sb): 532 pairs, flagged first 2 second 1 both 0, agreement (both/either) 0.0, P(other flagged | one flagged) 0.0
   score rank correlation between the two sightings: 0.979

== motion_x: card oscillates horizontally while the background strips stay still (character motion, card-in)
   n=8227  threshold 8.0  above: 55 sightings (53 distinct lines), by family {'k': 5, 'sb': 50}
  [       0,    0.001)    8165  ########################################
  [   0.001,        4)       1  ###
  [       4,        6)       5  ########
  [       6,        8)       1  ###
  [       8,       12)       7  #########
  [      12,       16)       4  #######
  [      16,       24)       7  #########
  [      24,       32)      14  ############
  [      32,       48)      11  ###########
  [      48,      100)      12  ###########
   two sightings (all): 2061 pairs, flagged first 6 second 15 both 2, agreement (both/either) 0.105, P(other flagged | one flagged) 0.19
   two sightings (k-sb): 1488 pairs, flagged first 3 second 9 both 0, agreement (both/either) 0.0, P(other flagged | one flagged) 0.0
   two sightings (sb-sb): 532 pairs, flagged first 3 second 6 both 2, agreement (both/either) 0.286, P(other flagged | one flagged) 0.444
   score rank correlation between the two sightings: 0.98

== motion_y: same, vertical
   n=8227  threshold 8.0  above: 205 sightings (195 distinct lines), by family {'k': 28, 'sb': 177}
  [       0,    0.001)    7971  ########################################
  [   0.001,        4)       8  ##########
  [       4,        6)      22  ##############
  [       6,        8)      21  ##############
  [       8,       12)      60  ##################
  [      12,       16)      46  #################
  [      16,       24)      65  ###################
  [      24,       32)      22  ##############
  [      32,       48)       5  ########
  [      48,      100)       7  #########
   two sightings (all): 2061 pairs, flagged first 41 second 41 both 11, agreement (both/either) 0.155, P(other flagged | one flagged) 0.268
   two sightings (k-sb): 1488 pairs, flagged first 27 second 30 both 8, agreement (both/either) 0.163, P(other flagged | one flagged) 0.281
   two sightings (sb-sb): 532 pairs, flagged first 14 second 11 both 3, agreement (both/either) 0.136, P(other flagged | one flagged) 0.24
   score rank correlation between the two sightings: 0.942

== fade_black: share of panel near black in the 1.5 s before / after the key t or the last second (not whole-body black)
   n=8227  threshold 0.7  above: 116 sightings (109 distinct lines), by family {'k': 42, 'sb': 74}
  [       0,    0.001)    7245  ########################################
  [   0.001,     0.05)      26  ###############
  [    0.05,      0.1)     187  ########################
  [     0.1,     0.15)     347  ##########################
  [    0.15,      0.2)      69  ###################
  [     0.2,      0.4)     153  #######################
  [     0.4,      0.7)      84  ####################
  [     0.7,        1)      25  ###############
  [       1,        2)      79  ####################
  [       2,        4)      12  ############
  [       4,       10)       0  
   two sightings (all): 2061 pairs, flagged first 29 second 23 both 7, agreement (both/either) 0.156, P(other flagged | one flagged) 0.269
   two sightings (k-sb): 1488 pairs, flagged first 27 second 16 both 7, agreement (both/either) 0.194, P(other flagged | one flagged) 0.326
   two sightings (sb-sb): 532 pairs, flagged first 2 second 7 both 0, agreement (both/either) 0.0, P(other flagged | one flagged) 0.0
   score rank correlation between the two sightings: 0.408

== fade_white: same, white
   n=8227  threshold 0.6  above: 35 sightings (35 distinct lines), by family {'k': 1, 'sb': 34}
  [       0,    0.001)    8097  ########################################
  [   0.001,      0.1)      87  ####################
  [     0.1,      0.2)       5  ########
  [     0.2,      0.4)       3  ######
  [     0.4,      0.6)       0  
  [     0.6,      0.7)       0  
  [     0.7,        1)      32  ################
  [       1,        2)       3  ######
  [       2,        5)       0  
   two sightings (all): 2061 pairs, flagged first 0 second 11 both 0, agreement (both/either) 0.0, P(other flagged | one flagged) 0.0
   two sightings (k-sb): 1488 pairs, flagged first 0 second 8 both 0, agreement (both/either) 0.0, P(other flagged | one flagged) 0.0
   two sightings (sb-sb): 532 pairs, flagged first 0 second 3 both 0, agreement (both/either) 0.0, P(other flagged | one flagged) 0.0
   score rank correlation between the two sightings: 0.978

== fade_red: same, red
   n=8227  threshold 0.1  above: 0 sightings (0 distinct lines), by family {}
  [       0,    0.001)    8227  ########################################
  [   0.001,      0.1)       0  
  [     0.1,        1)       0  
   two sightings (all): 2061 pairs, flagged first 0 second 0 both 0, agreement (both/either) None, P(other flagged | one flagged) None
   two sightings (k-sb): 1488 pairs, flagged first 0 second 0 both 0, agreement (both/either) None, P(other flagged | one flagged) None
   two sightings (sb-sb): 532 pairs, flagged first 0 second 0 both 0, agreement (both/either) None, P(other flagged | one flagged) None
   score rank correlation between the two sightings: 1.0

== fade_blue: same, blue
   n=8227  threshold 0.1  above: 0 sightings (0 distinct lines), by family {}
  [       0,    0.001)    8227  ########################################
  [   0.001,      0.1)       0  
  [     0.1,        1)       0  
   two sightings (all): 2061 pairs, flagged first 0 second 0 both 0, agreement (both/either) None, P(other flagged | one flagged) None
   two sightings (k-sb): 1488 pairs, flagged first 0 second 0 both 0, agreement (both/either) None, P(other flagged | one flagged) None
   two sightings (sb-sb): 532 pairs, flagged first 0 second 0 both 0, agreement (both/either) None, P(other flagged | one flagged) None
   score rank correlation between the two sightings: 1.0

== fade_yellow: same, yellow
   n=8227  threshold 0.1  above: 0 sightings (0 distinct lines), by family {}
  [       0,    0.001)    8227  ########################################
  [   0.001,      0.1)       0  
  [     0.1,        1)       0  
   two sightings (all): 2061 pairs, flagged first 0 second 0 both 0, agreement (both/either) None, P(other flagged | one flagged) None
   two sightings (k-sb): 1488 pairs, flagged first 0 second 0 both 0, agreement (both/either) None, P(other flagged | one flagged) None
   two sightings (sb-sb): 532 pairs, flagged first 0 second 0 both 0, agreement (both/either) None, P(other flagged | one flagged) None
   score rank correlation between the two sightings: 1.0

== profile_dE_z: colour of the background strips against the same background in other lines (robust z of CIELAB distance); choice lines and lines that change background are left out (the choice bar and the fade recolour the strips)
   n=7180  threshold 5.0  above: 288 sightings (280 distinct lines), by family {'k': 69, 'sb': 219}
  [      -5,        0)    3409  ########################################
  [       0,        1)    2145  ######################################
  [       1,        2)     587  ###############################
  [       2,        3)     320  ############################
  [       3,        5)     431  ##############################
  [       5,        8)     156  #########################
  [       8,       13)      86  ######################
  [      13,       20)      34  #################
  [      20,       50)      12  #############
   two sightings (all): 1455 pairs, flagged first 71 second 9 both 8, agreement (both/either) 0.111, P(other flagged | one flagged) 0.2
   two sightings (k-sb): 1222 pairs, flagged first 70 second 8 both 7, agreement (both/either) 0.099, P(other flagged | one flagged) 0.179
   two sightings (sb-sb): 201 pairs, flagged first 1 second 1 both 1, agreement (both/either) 1.0, P(other flagged | one flagged) 1.0
   score rank correlation between the two sightings: 0.846

== flash: brightest short peak of the background strips luminance against the frames 0.27 s either side (card-only peaks are character lighting and are kept in the raw flash field)
   n=8227  threshold 40.0  above: 373 sightings (321 distinct lines), by family {'k': 58, 'sb': 315}
  [       0,        2)    2850  ########################################
  [       2,        5)    1793  #####################################
  [       5,       10)    3066  ########################################
  [      10,       20)     100  #######################
  [      20,       40)      45  ###################
  [      40,       80)      82  ######################
  [      80,      160)     150  #########################
  [     160,      300)     141  #########################
   two sightings (all): 2061 pairs, flagged first 60 second 83 both 53, agreement (both/either) 0.589, P(other flagged | one flagged) 0.741
   two sightings (k-sb): 1488 pairs, flagged first 51 second 64 both 46, agreement (both/either) 0.667, P(other flagged | one flagged) 0.8
   two sightings (sb-sb): 532 pairs, flagged first 9 second 19 both 7, agreement (both/either) 0.333, P(other flagged | one flagged) 0.5
   score rank correlation between the two sightings: 0.134

== overlay_strip: frame-difference energy of the background strips 0.4-1.5 s into the line, against that background elsewhere
   n=8218  threshold 32.0  above: 284 sightings (263 distinct lines), by family {'k': 35, 'sb': 249}
  [       0,      0.5)    1789  #######################################
  [     0.5,        1)    2296  ########################################
  [       1,        2)    1011  ####################################
  [       2,        4)     620  #################################
  [       4,        8)     750  ##################################
  [       8,       16)     989  ####################################
  [      16,       32)     479  ################################
  [      32,       64)     177  ###########################
  [      64,      400)     107  ########################
   two sightings (all): 2057 pairs, flagged first 90 second 114 both 21, agreement (both/either) 0.115, P(other flagged | one flagged) 0.206
   two sightings (k-sb): 1484 pairs, flagged first 32 second 52 both 9, agreement (both/either) 0.12, P(other flagged | one flagged) 0.214
   two sightings (sb-sb): 532 pairs, flagged first 58 second 62 both 12, agreement (both/either) 0.111, P(other flagged | one flagged) 0.2
   score rank correlation between the two sightings: 0.444

== overlay_mid: frame-difference energy of the card region over the line, against all lines
   n=8218  threshold 3.0  above: 323 sightings (303 distinct lines), by family {'k': 172, 'sb': 151}
  [       0,      0.5)    2057  ########################################
  [     0.5,      0.8)     972  ####################################
  [     0.8,      1.2)    2115  ########################################
  [     1.2,      1.6)    1395  ######################################
  [     1.6,        2)     586  #################################
  [       2,        3)     770  ###################################
  [       3,        5)     246  #############################
  [       5,       16)      77  #######################
   two sightings (all): 2057 pairs, flagged first 179 second 65 both 21, agreement (both/either) 0.094, P(other flagged | one flagged) 0.172
   two sightings (k-sb): 1484 pairs, flagged first 154 second 29 both 14, agreement (both/either) 0.083, P(other flagged | one flagged) 0.153
   two sightings (sb-sb): 532 pairs, flagged first 25 second 36 both 7, agreement (both/either) 0.13, P(other flagged | one flagged) 0.23
   score rank correlation between the two sightings: 0.605

== telop: template match of the 分岐発生 banner text
   n=8227  threshold 0.6  above: 155 sightings (113 distinct lines), by family {'k': 41, 'sb': 114}
  [      -1,      0.3)    5678  ########################################
  [     0.3,      0.5)    2240  ####################################
  [     0.5,      0.6)     154  #######################
  [     0.6,      0.7)      63  ###################
  [     0.7,      0.8)       0  
  [     0.8,      0.9)       0  
  [     0.9,     1.01)      92  #####################
   two sightings (all): 2061 pairs, flagged first 67 second 89 both 55, agreement (both/either) 0.545, P(other flagged | one flagged) 0.705
   two sightings (k-sb): 1488 pairs, flagged first 43 second 60 both 33, agreement (both/either) 0.471, P(other flagged | one flagged) 0.641
   two sightings (sb-sb): 532 pairs, flagged first 18 second 23 both 16, agreement (both/either) 0.64, P(other flagged | one flagged) 0.78
   score rank correlation between the two sightings: 0.782

== wait_gap: longest run (s) without any text in the bubble, 3 s before to 1.5 s after the key t
   n=8227  threshold 1.5  above: 2121 sightings (1803 distinct lines), by family {'k': 390, 'sb': 1731}
  [       0,     0.05)     297  #############################
  [    0.05,      0.1)      14  ##############
  [     0.1,      0.2)     191  ###########################
  [     0.2,      0.4)    1379  #####################################
  [     0.4,      0.7)    2719  ########################################
  [     0.7,        1)     918  ###################################
  [       1,      1.5)     588  ################################
  [     1.5,        2)     436  ###############################
  [       2,        3)    1049  ###################################
  [       3,     3.01)      87  #######################
   two sightings (all): 2061 pairs, flagged first 465 second 426 both 327, agreement (both/either) 0.58, P(other flagged | one flagged) 0.734
   two sightings (k-sb): 1488 pairs, flagged first 382 second 364 both 303, agreement (both/either) 0.684, P(other flagged | one flagged) 0.812
   two sightings (sb-sb): 532 pairs, flagged first 83 second 62 both 24, agreement (both/either) 0.198, P(other flagged | one flagged) 0.331
   score rank correlation between the two sightings: 0.675

== dur_resid: sighting duration minus the text-length model (auto-mode recordings only), s
   n=1115  threshold 1.0  above: 193 sightings (192 distinct lines), by family {'k': 193}
  [     -30,       -2)       8  ##############
  [      -2,       -1)      18  ###################
  [      -1,     -0.5)      91  #############################
  [    -0.5,    -0.25)     156  ################################
  [   -0.25,     0.25)     513  ########################################
  [    0.25,      0.5)      95  #############################
  [     0.5,        1)      41  ########################
  [       1,        2)      65  ###########################
  [       2,        4)      85  #############################
  [       4,        8)      37  #######################
  [       8,       40)       6  ############
   two sightings (all): 36 pairs, flagged first 4 second 1 both 1, agreement (both/either) 0.25, P(other flagged | one flagged) 0.4
   score rank correlation between the two sightings: 0.955

== anchors (rate of each flag on lines with the known command or effect, against all lines)
   anchor                          n      shake_x      shake_y     motion_x     motion_y   fade_black   fade_white     fade_red    fade_blue  fade_yellow  profile_dE_        flash  overlay_str  overlay_mid        telop     wait_gap    dur_resid
   all measured lines              8227        0.012        0.004        0.007        0.025        0.014        0.004        0.000        0.000        0.000        0.040        0.045        0.035        0.039        0.019        0.258        0.173
   before_movie                      25        0.000        0.000        0.000        0.000        0.840        0.000        0.000        0.000        0.000        0.000        0.040        0.040        0.040        0.080        0.520          nan
   choice                           647        0.002        0.002        0.005        0.015        0.022        0.003        0.000        0.000        0.000          nan        0.019        0.104        0.107        0.096        0.159          nan
   choice:dialogue                  617        0.002        0.002        0.005        0.015        0.013        0.003        0.000        0.000        0.000          nan        0.019        0.102        0.112        0.052        0.156          nan
   choice:route                      30        0.000        0.000        0.000        0.033        0.200        0.000        0.000        0.000        0.000          nan        0.000        0.133        0.000        1.000        0.233          nan
   cmd:stopbgm                       29        0.000        0.000        0.000        0.000        0.103        0.000        0.000        0.000        0.000        0.040        0.000        0.034        0.138        0.000        0.345        0.200
   cmd:stopse                        34        0.029        0.000        0.000        0.000        0.029        0.000        0.000        0.000        0.000        0.000        0.000        0.000        0.000        0.235        0.235        0.250
   fx:adv_ef_black_fog:a             87        0.000        0.000        0.011        0.000        0.023        0.000        0.000        0.000        0.000        0.000        0.161        0.023        0.057        0.000        0.299        0.522
   scene_end                        170        0.006        0.006        0.006        0.012        0.176        0.018        0.000        0.000        0.000        0.147        0.194        0.041        0.053        0.147        0.200          nan
```
