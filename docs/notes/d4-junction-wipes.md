# D4: setjunction and wipeout/wipein (first commands recovered into the data)

Scripts: `analysis/scripts/detect_commands.py` (`detect`, `sheets`, `fit`; reads the survey's per-frame tracks, which are in the survey's scratch folder, not the repo), overlay `archive/detect/commands.json` (keyed `video|t` of `_src`), raw measurements `archive/detect/commands_detect.json`, sanity checks in `check_detect.py` (`--commands`). Applied by `apply_detections.py`, viewer in `viewer/src/commands.js` (+ `player.js`, `unityui.js`). Backup before the roll-out: `archive/backup/d4_before_commands/` (annotated and scenario). Everything said about what a picture "shows" is my reading of a contact sheet: a candidate, not evidence.

## Result

| Command | Lines applied | Slot | Confidence |
| --- | --- | --- | --- |
| `setjunction` | 24 | 2 | 16 high (2-4 sightings, all show the banner), 8 medium (single sighting) |
| `wipeout` | 8 | 0 | all medium: 7 lines with one sighting (4 at x1, 3 at x5), 1 with 2 of 3 sightings (the third shows no black) |
| `wipein` | 8 | 1 | same lines |

`stopbgm` 20 and `stopse` 19 unchanged. check_structure hard errors 2 before and after; diff_fields (annotated and scenario): only `command` (32 lines) and `_src.commands`/`_src.data_command` (annotated only) differ; per command 24 / 8 / 8.

## setjunction

**Detector.** Template of the banner text (survey), per frame; a run is the union of the 1.2 s pulses (gaps up to 1.5 s). A choice line has the banner when a run of at least 30 frames above 0.6 starts within -1..8 s of the line's key t. Histogram of the best run per sighting (647 sightings of 275 choice lines): 579 with 0 frames, 19 with 1-2, none from 3 to 59, 48 with 60 or more. The gap is clean.

**Slot.** Client (decompile, `View$$SetJunction`, `ShowUI`, `ShowTextPanel`, `HideUI`): `setjunction` only sets `View+0x1e5` (mIsShowJunction). `View.ShowUI` calls `ShowChoice` when the player is in choice mode and then `BranchTelop.Show` if the flag is set; `HideUI` / `ShowTextPanel` hide it. So the telop is drawn with the choice UI, not when the command runs. Recordings at x1 (13 clean sightings with the text plateau inside the window): banner start minus choice-UI opening (purple slider band) is -0.06..+0.27 s (median 0.0); banner start minus the end of typing is +0.30..+0.90 s (median 0.46). Five sightings are mismeasured by my plateau finder and left out. Consequence: timing cannot tell slots 0, 1 and 2 apart; I use slot 2 (after the text is set, closest to the wait where the choice UI opens). When the flag is cleared is not read from the code; the viewer clears it at the next line.

**The 5% of dialogue choices.** (a) Of 246 choice lines with a read choice record that are not routes, 0 show a banner of 30+ frames; the survey's 5% are 1-2 frame template blips (19 sightings, listed by the histogram). (b) The survey's "choice:dialogue" also counted lines that have `_src.choices` but no `choice` record: 18 lines, of which 13 show a sustained banner (12 with a single branch in the data, 1 with two). They are real route choices that the rebuild did not mark: 24 lines in all get the command (11 route + 13). The other 5 choices-only lines show none. (c) The 93 neighbour hits were banner runs of the next route choice (the run starts more than 8 s after the neighbour's t). One banner run (sb_wSUBxqpD8pI 259.5 s) belongs to no line.

**Sample check.** 20 random positive sightings and the 20 non-positive sightings with the most template evidence (sheets in the scratch folder): I judged 20/20 positives to show the banner on the choice UI and 20/20 negatives to show a choice UI without it. `apply: true` for the class.

## Black wipes

**Cover and runs.** Full cover = 85% of the panel near black with the points bar flat; a run is 0.7 s or more (histogram of all black runs: x1 bimodal, below 0.5 s the card change's own dim, 1.0-2.0 s a long mode; 0.5-0.9 s is 16% of runs of 0.2 s or more at x1, 22% at x5).

**Attribution.** A run belongs to line B when it starts between 0.5 s after A's t and 0.3 s after B's t (A, B consecutive sightings of one recording; gap at most 20 s at x1, 15 s at x5, the 99.5th percentile of normal gaps; longer gaps hide a missed line: 62 x1 and 82 x5 long runs stay unattributed, mostly after the last line). Evidence for the slot: in the x1 recordings the wipe starts when the auto interval of A (0.1015 s x characters + 2.11 s, fitted on 1104 lines) has elapsed: start minus model is 0.0, 0.0, -0.05, -0.06, +0.01 s on five lines. That is the moment B starts, so the wipe-out is `command[0]` of B and not command[2] of A (that would start at A's text). The old picture and the old bubble stay up during the wipe-out (sheets), which fits: the card view only changes with the card, so command[0] covers the previous picture. The picture comes back with B's card already in place and before B's text (new card static at the reveal; Card_in is 0.5 s): `wipein` is `command[1]`. This part is inferred, medium.

**Engine or command.** Contexts (boundaries with a run, x1 / x5): before a clip 12 of 14 / 9 of 11; scene or section change 6 of 33 / 18 of 129 (many are the section transition: black, "Connecting", title card; the one in-section exception I opened, 06 at 591 s, shows the Connecting mark and the next scene's title card); after a clip 1 of 11 / 0 of 5; mid-scene 9 of 1471 / 22 of 6481. Clip lead-ins and scene changes are engine (the clip is not a line in the x5 timeline, so the x5 fade before a line that follows a clip is the clip's: such lines are classed `after_clip` in every sighting). Not applied; only mid-scene context counts. Among the 24 mid-scene black runs of 0.7 s or more: 3 (x1) + 5 (x5) are hard cuts to black (no ramp; the prologue's anime pictures; not a wipe), 7 have a ramp but take the text bubble and UI along (card change, bg changes to dark scenes, loading marks: not separable from the engine's fades; kept as unapplied class `fade_mid_other`), and 9 sightings (8 lines) have a ramp of 0.3 s or more **and the text bubble stays drawn while the card view is black for 0.18 s or more** (0.2-0.63 s; the engine's fades 0.0-0.17 s). These are the applied class `wipe_mid`.

**Moving-edge wipe.** 8 of the 9 wipe sightings (6 lines of 8: 01|567, 02|63.5, 02|76, 02|180, three on sb_vg9Hak9cjxA) show a black edge with streaks sweeping in from the right (wipe-out) and the picture revealed from the left (wipe-in); detector: median std over columns of the black share, in frames with 25-75% cover, at least 0.3 (a step is 0.5). The 9th (02 at 406 s) shows random grey polygons (crystal-like). Prefab: not assigned. In the bundle `adv_ef_black_fade` is an animator fade (clips 0.13 s, 2.05 s), `adv_ef_flower_wipe` pink flower particles (wipeIn 4 s, wipeOut 6 s), `adv_ef_black_wipe` is a soft blob texture, `fade_color_*` are 32x32 colour swatches; none looks like the sweep or the polygons. `wipe_adv_effect` (Resources, not in the bundle) is the candidate by the client's code path, unverified. The commands are therefore bare `wipeout` / `wipein` (default texture fade_color_black); provenance says so.

**Length (fitted).** Ramp from first change to full cover: fitted on 02 (3 lines): out 0.57, 0.53, 0.53 s, in 0.53, 0.57, 0.50 s, mean 0.54. Validated on 01 at 564 s (0.57 / 0.50) and on the four x5 sightings (0.57 / 0.57 s; the wipe is not sped up by speed mode). Viewer: 0.55 s each, real time. The unit of args[3] is still unknown, so the argument is not written. Full black lasts 1.0-2.6 s in the recordings (loading the new card under it); the viewer's black lasts only as long as its card swap.

**Sample check.** All 9 wipe sightings judged wipes (8 sweep, 1 polygons). 20 negatives (the non-wipe long runs by bubble-held first, then runs of 0.2-0.7 s): judged 20/20 not wipes (hard cuts, whole-screen fades with the bubble, loading marks, card-change dims). Only 9 positives exist, so no 20-sample. `apply: true` for `wipe_mid` only; `fade_mid_other` stays false.

## Plumbing

`apply_detections.py` is the only writer: `strip_commands` removes what an earlier run put in `_src.commands`, `apply_bgm/apply_sfx` run as before, `apply_commands` joins after what the slot holds (`<br>`), writes `_src.commands` (slot, command, class, confidence, evidence) and `_src.data_command`. Re-running leaves the same state (checked). `transplant_metadata.py` restores `command` from the old files and then joins the `_src.commands` back in, so lines with detected commands keep them (it printed `command: 1` restored, a line with stopbgm/bg_music as before).

## Viewer

`commands.js`: parse as spec 1.1 (lower-case, `<br>` to newline, quotes deleted, split on commas), run slot 0 after the setup and before the card, slot 1 after the card swap and before the text (movie lines before the clip), slot 2 while the text types and before the wait; sequential, blocking commands block; unknown names are ignored. `stopbgm`/`stopse` moved there (slot 0; the old `command.includes` would miss `a<br>b`). `setjunction` sets the flag; the choice UI draws the banner when it opens (entry, loop_entry, loop pulse until the press, then out; sections without `_src` keep the old inference from the branches). `wipeout` / `wipein`: a sweep overlay between the card view and the GUI in the texture's colour, 0.55 s, edge from the right going out and from the left coming back; the previous line's bubble and old card stay until the wipe-out has finished (the next line's wipeout is looked up before the line ends). Not drawn: prefab shapes (polygons, flower), `n`, the points bar stays above the overlay (the recordings cover it).

## Compare (headless, before = HEAD viewer with the old data, after = now)

| Range | before | after |
| --- | --- | --- |
| 1001:28-31 (two wipes) | scene 3/4 0.73, bubble 0.88, timing 3/4 | scene 3/4 0.77, bubble 0.91, timing 3/4 |
| 1002:11-13 (route banner) | scene 2/3 0.82, bubble 0.93 | same (the banner shows later than the sampled moments) |
| 1010:83-90 (unchanged) | scene 6/8 0.72, bubble 0.85, text 7/8 | identical |

Console: only the two 404s that were there before. In the browser pane: line 1002/12 shows the banner from the choice opening to the press; 1001/28 the held bubble, the wipe layer and its end.

## Open items

- Wipe prefab (`wipe_adv_effect`) and the unit of args[3]; the polygon look.
- 7 mid-scene ramp fades that take the bubble along and 8 hard cuts to black are unexplained (a wipe on a different layer, or engine).
- Seven of the 8 wipe lines have a single sighting (no two-sighting agreement possible); one has a dissenting sighting. Eight setjunction lines are single-sighting.
- Whether wipein is slot 1 (inferred) and when the junction flag is cleared (not read).
- Quake and profile remain unseparable (survey).
