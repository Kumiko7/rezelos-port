# D4: playfx (effect prefabs): inventory, events, and the item cut-ins

Scripts: `viewer/tools/fx_inventory.py` (prefab inventory), `analysis/scripts/detect_fx.py` (`events`, `report`, `cluster`, `sheets`), `analysis/scripts/detect_cutin.py` (item cut-in matching; `commands` writes the overlay), `viewer/tools/extract_cutin.py` (pictures and clips for the viewer). Outputs: `archive/detect/fx_events.json` (every event, keyed `video|t` of the sighting), `fx_clusters.json`, `fx_cutin.json`, overlay `commands.json` (class `playfx_cutin`), sanity check `check_detect.py` (section `playfx`). Backup before the roll-out: `archive/backup/d4_before_playfx/`. Everything said about what a picture "shows" is my reading of a contact sheet: a candidate, not evidence; evidence is stated as scores.

## Result

| | |
| --- | --- |
| Recovered and applied | `playfx,adv_cutin_item<NNN>` in slot 2 on **37 lines** (7 high: 2 or 3 sightings agree on the item; 30 medium: one sighting). Items 002 (14 lines), 006 (7), 007 (6), 012 (3), 016 (3), 018 (3), 017 (1) |
| Not assigned | Every other effect (white flash, slashes, ice barrier, smoke, light bursts): the events are in `fx_events.json`, but the residual method could not separate them from card changes and UI, and no prefab was assigned by evidence. See "Unassigned" |
| Viewer | item cut-ins only (`commands.js`); `playfxstate` and `lensflare` were not found in the recordings and are not implemented |
| Checks | `check_structure` hard errors 2 before and after; `diff_fields`: only `command` (37 lines) and `_src.commands` / `_src.data_command` differ (annotated), `command` only (scenario) |

## 1. Prefab inventory (80 prefabs: 79 `adv_ef_*` + `lensflare01`)

`fx_inventory.py <assets> <out.json> <tex_dir> [names]` dumps the GameObject tree, transforms, every ParticleSystem (main / emission / shape / colour / size / sheet modules), renderers with material, shader and texture, Animators with controller states and clip lengths, MonoBehaviours with their script and fields, SortingGroup / Canvas placement. Dependencies are the names in the prefab's `AssetBundle.m_Dependencies`; textures go to `<tex_dir>/<prefab>/`. The full dump is 8.6 MB (scratch `fx/inventory.json`, regenerates in 12 s); `fx_inventory.py table inventory.json` prints the long table (adds textures with size and mean colour, scripts, root placement).

Facts read from it: all are Unity particle effects or animator quads. Most carry `ParticleAutoDestroy` (`m_keepTime` 0-6 s; `dump.cs` has its class, the code was not decompiled, so whether keepTime means "destroy after N s" or "N s after the particles end" is open); the fog, snow and tutorial ones are driven by `playfxstate` instead. Root `SortingGroup` order is 1001 for most (in front of the card), 2 for slash, attack and black fog, -1 / -10 for fairy and blizzard (behind). `lensflare01` has four animator states (`flare_in`, `flare_loop`, `flare_out`, `flare_off`) and no particles. `adv_cutin_item.prefab` (not among the 80): one Quad (scale 2) with material `ADV_cutin` (Unlit/Transparent), an Animator with `ADV_cutin_in` (0.833 s) and `ADV_cutin_out` (0.5 s), and an `EventReceiver` script; the picture is set at runtime.

| prefab | layers | duration (longest particle life; `keep` = ParticleAutoDestroy m_keepTime) | loop / one-shot | start colours | Animator states / clips |
| --- | --- | --- | --- | --- | --- |
| air_vibration | 7 | loop (+keep 4s) | loop | #ffffff #717171 #7b7b7b #000000 | - |
| attack_01 | 4 | 1.2s | one-shot | #ffffff #ff8b01 #f0c795 | - |
| attack_02 | 2 | loop | loop | #ffffff | - |
| attack_03 | 2 | loop | loop | #ffffff | - |
| barrier | 4 | 10.0s | one-shot | #ffffff | - |
| black_fade | 1 | - | one-shot | - | ADV_ef_black_fade0; ADV_ef_black_fade2; ADV_ef_black_fade1; ADV_ef_black_fade1 2.05s; ADV_ef_black_fade2 2.05s; ADV_ef_black_fade0 0.1333s |
| black_fog | 2 | loop | loop | #000000 | ADV_ef_black_fog_a; ADV_ef_black_fog_b; ADV_ef_black_fog_c; ADV_ef_black_fog_a 0.1333s; ADV_ef_black_fog_b 0.1333s; ADV_ef_black_fog_c 0.4667s |
| blizzard_wave | 8 | loop | loop | #ffffff #000000 #ccf7fd | - |
| blood01 | 3 | 10.1s (+keep 6s) | one-shot | #ffffff | - |
| crusch_windmagic01 | 6 | 6.5s (+keep 3s) | one-shot | #ffffff #7efffa | - |
| debris_flow | 10 | loop (+keep 3s) | loop | #ffffff #4a3429 #8b764c #574129 | - |
| electric_shock01_l | 10 | loop (+keep 3s) | loop | #ffffff #fff269 #9f9f86 #fffea7 | - |
| electric_shock01_s | 5 | loop (+keep 3s) | loop | #ffffff #fff269 #9f9f86 | - |
| elsaback | 1 | - | one-shot | - | - |
| explosion01 | 4 | 6.5s (+keep 3s) | one-shot | #ffffff #333333 #585858 #e1fd5f | - |
| fairy_01 | 9 | loop | loop | #ffffff #6497ff #9692ff #709dff | - |
| fire_ghost01 | 5 | loop | loop | #ffffff | - |
| firemagic02 | 7 | 6.5s (+keep 3s) | one-shot | #ffffff #ff7b40 #000000 #dcff00 | - |
| flash01 | 3 | 6.0s (+keep 2s) | one-shot | #ffffff #f3ffa9 | - |
| flash02 | 1 | 1.5s (+keep 1.5s) | one-shot | #ffffff | - |
| flash03 | 4 | 6.0s (+keep 2s) | one-shot | #ffffff #f3ffa9 #70764b | - |
| flower_wipe | 13 | loop | loop | #ffffff #fff2ff #ffc1ff #c441c8 | - |
| foot_attack_01 | 6 | 0.4s | one-shot | #ffbb10 #ffffff #ff8b01 | - |
| icebullet01 | 10 | loop (+keep 4s) | loop | #ffffff #000000 #c1f7ff | - |
| icebullet01_pack | 10 | loop (+keep 4s) | loop | #ffffff #000000 #c1f7ff | - |
| icebullet02 | 4 | 1.6s (+keep 4s) | one-shot | #ffffff #aec0ff | - |
| iceshield01 | 3 | 4.1s (+keep 3s) | one-shot | #ffffff #000000 | - |
| invisible_arm_left | 3 | 6.5s (+keep 2s) | one-shot | #ffffff | - |
| invisible_arm_right | 3 | 6.5s (+keep 2s) | one-shot | #ffffff | - |
| invisible_big_dark_smoke | 43 | loop | loop | #ffffff #9000ff #220022 #220020 | - |
| invisible_dark_smoke | 17 | loop | loop | #ffffff #9000ff #220022 #220020 | - |
| juliusspecial01 | 10 | 6.5s (+keep 3s) | one-shot | #ffffff #c5c8ff #d2ff69 #747bff | - |
| kirakirastar_01 | 1 | loop | loop | #ffffff | - |
| kyoshinha | 8 | loop (+keep 4s) | loop | #ffffff #cefbff #bfe8ff #a0f6ff | - |
| lilac_magic | 66 | 11.5s (+keep 3s) | one-shot | #ffffff #7b5d71 #6c4d76 #16003a | - |
| magic_light | 5 | loop (+keep 4s) | loop | #ffffff | - |
| magic_stone_buster | 27 | loop (+keep 5s) | loop | #ffffff #3b42ff #79a0ff #1658f8 | - |
| mimiexplosion01 | 4 | 6.5s (+keep 3s) | one-shot | #ffffff #333333 #585858 #ffc1ff | - |
| mimimagic01 | 2 | 6.5s (+keep 3s) | one-shot | #ffffff #ffd8ff | - |
| minya | 7 | 3.6s (+keep 4s) | one-shot | #ffffff #fe8dff #fd94ff #d849db | - |
| minya_preparation | 18 | loop (+keep 4s) | loop | #ffffff #ff86f6 #ffc2fe #973a8d | - |
| on_fire | 7 | loop | loop | #ffffff #ff2f00 | - |
| on_fire01 | 6 | loop | loop | #ffffff #ff2f00 | - |
| on_fire_parmanent01 | 10 | loop | loop | #ffffff #ff2f00 | ADV_ef_black_fog_a; ADV_ef_black_fog_b; ADV_ef_black_fog_c; ADV_ef_black_fog_a 0.1333s; ADV_ef_black_fog_b 0.1333s; ADV_ef_black_fog_c 0.4667s |
| premagic_enemy_l | 6 | loop (+keep 4s) | loop | #ffffff #000000 #878787 #d1d1d1 | - |
| premagic_enemy_s | 6 | loop (+keep 4s) | loop | #ffffff #878787 #d1d1d1 #000000 | - |
| premagic_normal_l | 6 | loop (+keep 4s) | loop | #ffffff #484848 | - |
| premagic_normal_s | 6 | loop (+keep 4s) | loop | #ffffff #484848 | - |
| protect01 | 7 | 6.0s (+keep 3s) | one-shot | #ffffff #e9ff81 #f3ffa9 #ebff70 | - |
| recovery01 | 6 | loop (+keep 4s) | loop | #ffffff | - |
| red_icebullet01 | 15 | loop (+keep 4s) | loop | #ffffff #ff0000 #ffc6c1 #ff3b3b | - |
| sg_big_flower_flow_d_w_p | 13 | loop | loop | #ffffff #ffd7ff #fa5fff #c441c8 | - |
| sg_big_flower_flow_yellow | 5 | loop | loop | #ffffff #fff200 | - |
| sg_flower_flow_d_w_p | 13 | loop | loop | #ffffff #c441c8 #1a001b #ff00ff | - |
| sg_flower_flow_yellow | 5 | loop | loop | #ffffff #fff200 | - |
| shion_magic | 49 | 11.5s (+keep 3s) | one-shot | #ffffff #fdffef #00ebff #4bffff | - |
| shuchusen | 7 | loop | loop | #ffffff #000000 | ADV_ef_black_fog_a; ADV_ef_black_fog_b; ADV_ef_black_fog_c; ADV_ef_black_fog_a 0.1333s; ADV_ef_black_fog_b 0.1333s; ADV_ef_black_fog_c 0.4667s |
| slash | 6 | 1.6s (+keep 4s) | one-shot | #ffffff | - |
| slash_01 | 5 | 1.1s (+keep 4s) | one-shot | #ffffff #ffe8d2 | - |
| smoke01 | 3 | 6.5s (+keep 3s) | one-shot | #ffffff #3c3c3c #696969 #bdbdbd | - |
| snow01 | 2 | loop | loop | #ffffff #000000 | ADV_ef_black_fog_a; ADV_ef_black_fog_b; ADV_ef_black_fog_c; ADV_ef_black_fog_a 0.1333s; ADV_ef_black_fog_b 0.1333s; ADV_ef_black_fog_c 0.4667s |
| snow02 | 9 | loop | loop | #ffffff | ADV_ef_black_fog_a; ADV_ef_black_fog_b; ADV_ef_black_fog_c; ADV_ef_black_fog_a 0.1333s; ADV_ef_black_fog_b 0.1333s; ADV_ef_black_fog_c 0.4667s |
| snow_attack | 7 | loop | loop | #ffffff #ccf7fd #000000 #c5d6d6 | - |
| snow_peony_snow | 7 | loop | loop | #ffffff #ccf7fd | - |
| snowflakes | 6 | loop | loop | #ffffff | - |
| snowstorm | 5 | loop | loop | #ffffff #ccf7fd #000000 | - |
| splashes | 20 | 10.1s (+keep 4s) | one-shot | #ffffff | - |
| surpriseattack01 | 5 | 6.5s (+keep 3s) | one-shot | #ffffff #c700ff #000000 | - |
| tut_charm | 2 | - | one-shot | - | ADV_ef_tut_arrow_updown; ADV_ef_tut_arrow_updown 1.0s |
| tut_intelli | 2 | - | one-shot | - | ADV_ef_tut_arrow_updown; ADV_ef_tut_arrow_updown 1.0s |
| tut_l | 2 | - | one-shot | - | ADV_ef_tut_arrow_L; ADV_ef_tut_arrow_L 1.0s |
| tut_r | 2 | - | one-shot | - | ADV_ef_tut_arrow_R; ADV_ef_tut_arrow_R 1.0s |
| white_fog01 | 4 | loop | loop | #ffffff | ADV_ef_black_fog_a; ADV_ef_black_fog_b; ADV_ef_black_fog_c; ADV_ef_black_fog_a 0.1333s; ADV_ef_black_fog_b 0.1333s; ADV_ef_black_fog_c 0.4667s |
| white_fog02 | 7 | loop | loop | #ffffff #000000 | ADV_ef_black_fog_a; ADV_ef_black_fog_b; ADV_ef_black_fog_c; ADV_ef_black_fog_a 0.1333s; ADV_ef_black_fog_b 0.1333s; ADV_ef_black_fog_c 0.4667s |
| white_fog03 | 4 | loop | loop | #ffffff | ADV_ef_black_fog_a; ADV_ef_black_fog_b; ADV_ef_black_fog_c; ADV_ef_black_fog_a 0.1333s; ADV_ef_black_fog_b 0.1333s; ADV_ef_black_fog_c 0.4667s |
| windmagic01 | 4 | 3.4s (+keep 3s) | one-shot | #ffffff | - |
| windmagic02 | 6 | 7.0s (+keep 3s) | one-shot | #ffffff #ac0000 #bbbbbb #3e1749 | - |
| zangeki01 | 6 | 6.5s (+keep 3s) | one-shot | #ffffff #c700ff | - |
| zangeki02 | 4 | 6.5s (+keep 3s) | one-shot | #ffffff #008fff | - |
| lensflare01 | 0 | - | one-shot | - | flare_in; flare_loop; flare_out; flare_off; flare_loop 12.0s; flare_in 2.0s; flare_out 2.0s; flare_off 0.0s |


Start colours that matter below: magenta `#c700ff` in `zangeki01` and `surpriseattack01`, blue `#008fff` `zangeki02`, yellow `#fff269` electric shock, cyan `#ccf7fd` snow and ice bullets, red `#ff2f00` fire.

## 2. Events from the recordings

`detect_fx.py events`: for each of the 8,257 line sightings (43 recordings; 25 movie and 4 non-ADV sightings skipped) one sequential ffmpeg decode of the recording (panel crop at 1/4 scale, 204x270, 30 fps) feeds a window from 1.5 s before the key `t` to the next sighting (at most 8 s) + 0.3 s. Per window:

- steady appearance = median of the settled frames (key + max(1.2 s, 40% of the body) to the end; the second half of the interval for fast lines), with the points bar, the text bubble and the bottom buttons masked; the previous line's steady frame likewise;
- a frame is unexplained when more than 2% of the valid pixels differ by more than 36 (max channel) from **both** steady frames, so the card change, which looks like the old or the new line, is partly explained away and only its dim and drop frames remain;
- an event is a run of unexplained frames (gap 5 frames, at least 2). Per event: start / end / peak relative to `t`, duration, area profile (12 points), area at the peak, bright / dark share of the changed pixels, white share, 12-bin hue histogram of the brightened pixels, mean colour, 6x8 layout grid, centroid, bounding box, and a 5-frame strip (start, thirds, peak, end; scratch `fx/strips/`);
- ownership: an event belongs to the line whose window it starts in (from 1.0 s before a line's `t` to 1.0 s before the next); overlaps are kept once (17,795 raw, 8,264 owned).

The 30 fps normalised recordings were used for detection. Decoding the 60 fps straightbet originals for every window was not done. Cost: 23 minutes on 8 processes; a first version that seeked per window (`-ss`) was about 10x slower.

Histograms (`detect_fx.py report`, 8,228 measured sightings, 8,264 owned events): events per sighting 0: 2,653; 1: 3,937; 2: 1,082; 3 or more: 556. Duration 0.1-0.35 s 1,581, 0.35-1 s 2,462, 1-2 s 2,010, over 2 s 2,057. Area at peak below 6%: 3,166 (blinks, mouth, arm: Live2D motion crosses the 2% line), above 90%: 461 (whole-screen fades). Start relative to `t`: -1..-0.5 s 3,072 and -0.5..0 s 1,919 (the card change), 0-1 s 894, 1-4 s 1,469, over 4 s 910.

**Controls.** Plain card-change sightings (5,067 with a card change and nothing else known): 67% carry an event, 2,850 of them one of area >= 12%. The card change is the baseline and dominates every cluster. Black-fog lines (88 sightings; the fog loops, so it is already in the steady frame): 33 without any event, 30 with one, 19 with an event of area >= 12%; the fog's start and stop show but are not distinguishable from card changes.

## 3. Clusters

K-means (OpenCV; standardised hue, white / dark / bright share, log duration, peak area, centroid, layout, profile).

- **All 8,264 events, k = 30** (sheets `cluster_NN.jpg`, 12 random members each, in scratch `fx/sheets/`): the largest clusters are blink / mouth / arm motion of the card (area 2-3%, 1,112 + 707 events, start +0.8..+1.9 s), card-change dims and drops (area 9-90%, start -0.7..-0.3 s), choice-UI slider and arrow fades, and whole-screen white fades (one cluster, area 100%, 140 events, nearly all straightbet: the newer client's `fade_white`). Two-sighting agreement per cluster could not be computed: members of one line differ in timing between sightings.
- **Overlay subset, k = 16** (events brighter than the steady frame over at least 70% of the changed area, area 1-70%, not a choice line or scene end, saturated or white or >= 0.3 s: 1,051 events; n / lines / k-recordings): 5 238/160/104 small bright flecks (UI star at the bubble edge, bubble sparkle); 6, 14, 0, 10, 1, 9, 12, 4, 3 card fade-ins from black and choice banners (the sheets show a card fading in, often with a choice slider); 13 52/32/38 the next-line sparkle; 7 and 2 a 0.2 s brightening of the card; 15, 11 card-in; and **8: 25 events, 25 lines, 6 k-recordings, the item cut-in** (white-framed square picture in the middle, 2.1 s, starts 2.3 s after `t`, always the same place). Cluster 8 is the only cluster that is one named thing; every other cluster mixes the card change with something else.
- In the mixed clusters single events look like effects (my reading): a white flash then a magenta slash with sparkles on a dark library (08, 1252 s, the survey's strongest flash); a blue arc with blue sparkles (sb `_Stle9Fw5-c` 421.8 s and 424.2 s); a vertical yellow lightning streak with sparks (sb `byZulHjXgp4` 576.7 s); an ice / blue-white burst (05 796.3 s); a ring of light and a smoke puff (sb `xxjYXiJRYjQ` 354.5 s); a gold light burst with speed lines (sb `dHJ7DsjagwE` 639.2 s). Each is one or two lines in a cluster of hundreds.

## 4. Mapping to prefabs

Item cut-in: **assigned by exact picture match**, not by name. For each candidate event (area 8-50%, at least 0.8 s: 2,820 events) the peak frame of its strip is matched (TM_CCOEFF_NORMED, scales 0.10-0.12 of the 1024 px picture, centre crop 824 px) against all 90 `adv_cutin_item<NNN>.png`.

- Scores: 44 events score 0.90-0.98 for their best item; the runner-up item is below 0.80 for all 44. Every other event's best score is at most 0.82. Histogram of the best score, bins [0,.5,.6,.7,.8,.85,.9,.95,1]: 35, 800, 1,309, 489, 134, 10, 0, 17, 26 (the 44 include one cut-in caught mid-slide at 0.81, rescored with all five strip frames to 0.978). `check_detect.py` asserts: nothing in [0.83, 0.88), no runner-up >= 0.85, under 2% of the sightings, at least 5 items, none on black-fog sightings.
- Position and size (all 44 events): centred at (0.50, 0.50) of the panel, 0.10-0.11 of the picture at 1/4 scale, which is 450 px wide on the 814 px panel; in the first frames it is at x = 53-67 of 204 (sliding in from the left), as `ADV_cutin_in` says (x from -4 to 0 world units in 0.5 s, cubic). One world unit = 225 recording px (fitted).
- Two-sighting agreement: 12 lines have two or more measured sightings; 7 are positive in at least two and all 7 agree on the item (pairs `04|308`-`sb_2t1|238` 007, `05|1083`-`sb_67a3|474` 007, `06|120`-`sb_oPKA|76` 006, `06|483`-`sb_dPJL|33` 006, `07|1558`-`sb_a6Bp|482` 006, `08|385`-`sb_67a3|1396` 007, `08|713`-`sb_voYB|160` 006); 5 are positive in only one (a candidate-filter miss or a line that plays differently; not inspected). 25 lines have one measured sighting.
- Slot, from the k (x1) sightings: the picture starts 0.108 s x characters + 1.5 s after the line's key `t` (6 chars 2.0 s, 35 chars 5.3 / 5.4 s, 37 chars 5.6 s, 43 chars 6.3 s, 51 chars 7.0 s; the 21-char line of 04 at 0.03 s is the exception), about 1.1 s after the typing ends, always after the text. So `command[2]` (after the text is set), with something waiting before it (a `wait`, or the slot runs when the typing is done; not read from the client). The command is written without a wait. The recordings cut the picture at the window end (every x1 event ends at t + 8.3 s), so its on-screen length is not measured; the viewer keeps it until the next line starts.
- Sample check (20 random of the 44 and the 20 best non-positives; scratch `fx/sheets/cutin_pos.jpg`, `cutin_neg.jpg`): 20 of 20 positives show a cut-in with the picture of the named item (as I read them: pizza-like slice 002, phone 006, chips 007, bag 012, paper 016, jar 018, flowers 017). Of the 20 negatives 18 are card changes (best scores 0.78-0.81), one is the mid-slide cut-in above (kept) and one is a light burst with speed lines (not a cut-in).
- Command text: `playfx,adv_cutin_item<NNN>`. The client's preload tries `<name>.prefab`, then `<name>.png`, and names containing `adv_cutin_item` set the cut-in flag, so the picture is the png named in the command. Whether the real script writes the generic prefab name and passes the picture some other way (args[2..4] are integers) is not established.

Other effects: **unassigned**. The candidates in section 3 were compared with the inventory by colour and layering only (magenta slash vs `zangeki01` / `surpriseattack01` `#c700ff`, blue arc vs `zangeki02` `#008fff`, ice burst vs `iceshield01` / `icebullet*`, yellow streak vs `electric_shock01_*`): a name-level guess, not evidence. The prefabs share textures (`ef_adv_01_sega`, `Default-Particle`), so texture matching does not separate them, and a render-and-compare needs a particle renderer with bursts, sheet animation and stretched billboards, which `bgfx.js` lacks. No best / second-best scores exist for them.

## 5. Written to the data

`detect_cutin.py commands` adds class `playfx_cutin` entries (slot 2, apply true; evidence: the sightings, scores, runner-up, measured count) to `commands.json`; a re-run replaces its own entries. `apply_detections.py` joined them into `command[2]` of 37 lines, `transplant_metadata.py` kept them (fields put back: command 1, bg_music 3, as before), `build_data.py`, `check_structure.py` (2 hard errors, as before), `diff_fields.py` as in the Result table.

## 6. Viewer

`commands.js`: `playfx` draws `adv_cutin_item<NNN>` (picture from `public/cutin/`, extracted by `viewer/tools/extract_cutin.py` together with the `ADV_cutin_in` cubic read from the prefab's streamed clip) centred on the effect layer, sliding in from x = -4 units over 0.5 s; delayed by 0.108 s per character + 1.5 s (fitted on 5 recordings; it does not block the line); removed when the next line starts. Other `playfx` names are ignored. Fitted constants: 450 px and 225 px per unit (recording px), the delay. Not implemented: `ADV_cutin_out`, `playfxstate`, `lensflare`, every other prefab.

Compare (headless; `frames=1,2,3,6` for the cut-in range, where the picture is at 3-6 s):

| Range | before | after |
| --- | --- | --- |
| 1021:20-23 (cut-ins 002 at line 20, 006 at line 23) | scene 2/4 0.73, bubble 4/4 0.98 | first version (no delay, drawn when slot 2 starts) scene 1/4 0.57, bubble 0.95, the picture about 4 s early; with the delay scene 3/4 0.75, bubble 0.97 |
| 1010:83-90 (no playfx) | scene 6/8 0.72, bubble 0.85, text 7/8 (d4-junction-wipes) | scene 6/8 0.74, bubble 8/8 0.85, text 7/8 |

Console: only the two 404s that were already there.

## Unassigned / open

- Every effect other than the item cut-in: sightings exist (`fx_events.json`, the strips), but the residual method cannot separate them from the card change at the line start, where slot 0 / 1 effects also begin. Next: render the candidate prefabs with an extended particle renderer (bursts, sheet animation, stretched billboards, `startDelay`) and compare with the 6-10 strongest sightings listed in section 3; or detect saturated additive overlays against the rendered line (background and card are known) so the card change drops out.
- Recall of the cut-in detector: candidates were area 8-50% and at least 0.8 s; 5 of 12 multi-sighting lines have a sighting without a hit.
- The wait before the cut-in, its length, and whether it leaves by `playfxstate` / `ADV_cutin_out`: not measured.
- 60 fps originals were not used; short flashes (a few frames) were not tested for.
- `adv_ef_black_fog` stays in `_src.effect` (the viewer's existing path); it was not turned into a `playfx` command.
